"""Visão local do Bigode via llama.cpp + Moondream GGUF.
Venure.com.br - Tecnologia

O serviço escuta somente em loopback, na porta 8083. Se já existir um VLM
compatível, ele é reutilizado; caso contrário, inicia-se o Moondream local sob
demanda, sem tocar no motor de texto da porta 8082. Só encerra o processo que
este módulo iniciou, e apenas depois que todas as sessões de clonagem terminarem.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
MODELO = BASE / "modelos" / "moondream2-text-model-Q4_K_M.gguf"
PROJETOR = BASE / "modelos" / "moondream2-mmproj-f16-20250414.gguf"
PORTA = 8083
URL_PADRAO = "http://127.0.0.1:8083/completions"

_LOCK = threading.RLock()
_PROCESSO = None
_LOG = None
_INICIADO_POR_NOS = False
_USUARIOS = 0


def _config():
    try:
        return json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def _url():
    valor = (os.environ.get("BLENDER_VLM_URL") or
             ((_config().get("visao_local") or {}).get("url")) or URL_PADRAO)
    valor = str(valor).strip()
    p = urllib.parse.urlsplit(valor)
    if (p.scheme != "http" or p.hostname not in {"127.0.0.1", "localhost", "::1"}
            or p.username or p.password or p.query or p.fragment):
        raise RuntimeError("VLM local deve apontar somente para loopback HTTP")
    sufixo = next((s for s in ("/completions", "/chat/completions")
                   if p.path.rstrip("/").endswith(s)), None)
    if not sufixo:
        raise RuntimeError("BLENDER_VLM_URL deve terminar em /completions")
    base = p.path.rstrip("/")[:-len(sufixo)]
    origem = urllib.parse.urlunsplit((p.scheme, p.netloc, base, "", ""))
    return valor, origem


def _headers():
    cabecalhos = {"Content-Type": "application/json"}
    token = str(os.environ.get("BLENDER_VLM_TOKEN") or
                ((_config().get("visao_local") or {}).get("token")) or "").strip()
    if token:
        cabecalhos["Authorization"] = "Bearer " + token
    return cabecalhos


def _props(timeout=3):
    _, origem = _url()
    cabecalhos = _headers()
    cabecalhos["Accept"] = "application/json"
    req = urllib.request.Request(origem + "/props", headers=cabecalhos)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        dados = json.loads(resp.read().decode("utf-8", "replace"))
    marcador = dados.get("media_marker") if isinstance(dados, dict) else None
    if not isinstance(marcador, str) or not marcador.startswith("<") or len(marcador) > 128:
        raise RuntimeError("llama-server /props não informou media_marker válido")
    return marcador


def comando_local(executavel, modelo=MODELO, projetor=PROJETOR, porta=PORTA):
    """Montar comando local testável; não inicia nem encerra qualquer processo."""
    exe = Path(executavel)
    mdl, mmproj = Path(modelo), Path(projetor)
    if not exe.is_file():
        raise RuntimeError("executável llama.cpp/llamafile não encontrado")
    if not mdl.is_file() or not mmproj.is_file():
        raise RuntimeError("GGUF Moondream ou mmproj correspondente não encontrado")
    nome = exe.name.lower()
    if "llamafile" in nome:
        args = [str(exe), "-m", str(mdl), "--server", "--host", "127.0.0.1",
                "--port", str(int(porta)), "--gpu", "disable"]
    else:
        args = [str(exe), "-m", str(mdl), "--host", "127.0.0.1",
                "--port", str(int(porta)), "-ngl", "0"]
    args.extend(["-c", "2048", "-t", str(max(1, min(4, os.cpu_count() or 1))),
                 "--parallel", "1", "--no-warmup", "--no-mmproj-offload",
                 "--override-kv", "tokenizer.ggml.pre=str:gpt-2",
                 "--mmproj", str(mmproj)])
    return args


def _executavel():
    # O app já tem um resolvedor central de runtimes e pastas autorizadas.
    # Importá-lo sob demanda evita ciclo durante a inicialização do cerebro.py.
    try:
        import cerebro
        provedor = getattr(cerebro, "PROVEDOR", None)
        return provedor.executavel() if provedor else None
    except Exception:
        return None


def _aguardar(timeout):
    limite = time.monotonic() + max(1, float(timeout))
    ultimo = "VLM local ainda não respondeu"
    while time.monotonic() < limite:
        processo = _PROCESSO
        if processo is not None and processo.poll() is not None:
            return False, "llama.cpp encerrou durante a carga; confira visao_local.log"
        try:
            _props(timeout=3)
            return True, ""
        except urllib.error.HTTPError as exc:
            ultimo = "VLM local respondeu HTTP %d" % exc.code
        except Exception as exc:
            ultimo = type(exc).__name__
        time.sleep(2)
    return False, "%s após %d s" % (ultimo, int(timeout))


def preparar(timeout=180):
    """Reutilizar serviço VLM local ou iniciá-lo em 127.0.0.1:8083.

    Retorna (sessão_adquirida, mensagem). O motor textual não é interrompido.
    """
    global _PROCESSO, _LOG, _INICIADO_POR_NOS, _USUARIOS
    with _LOCK:
        try:
            _props(timeout=3)
            _USUARIOS += 1
            return True, ""
        except Exception:
            pass

        if _PROCESSO is not None and _PROCESSO.poll() is not None:
            _PROCESSO = None
            _INICIADO_POR_NOS = False
            if _LOG:
                try:
                    _LOG.close()
                except Exception:
                    pass
                _LOG = None

        if _PROCESSO is None:
            executavel = _executavel()
            if not executavel:
                return False, "runtime llama.cpp/llamafile local não encontrado"
            try:
                args = comando_local(executavel)
                caminho_log = BASE / "visao_local.log"
                _LOG = caminho_log.open("a", encoding="utf-8", errors="replace")
                _LOG.write("\n--- iniciar VLM local %s ---\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                _LOG.flush()
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
                _PROCESSO = subprocess.Popen(
                    args, cwd=str(BASE), stdin=subprocess.DEVNULL,
                    stdout=_LOG, stderr=subprocess.STDOUT, shell=False,
                    creationflags=flags)
                _INICIADO_POR_NOS = True
            except Exception as exc:
                _PROCESSO = None
                if _LOG:
                    try:
                        _LOG.close()
                    except Exception:
                        pass
                    _LOG = None
                return False, "não consegui iniciar o VLM local (%s)" % type(exc).__name__

    ok, erro = _aguardar(timeout)
    if not ok:
        encerrar_se_nos_iniciamos()
        return False, erro
    with _LOCK:
        _USUARIOS += 1
    return True, ""


def encerrar_se_nos_iniciamos():
    """Libera uma sessão; encerra apenas o processo próprio quando ocioso."""
    global _PROCESSO, _LOG, _INICIADO_POR_NOS, _USUARIOS
    with _LOCK:
        _USUARIOS = max(0, _USUARIOS - 1)
        if _USUARIOS or not _INICIADO_POR_NOS or _PROCESSO is None:
            return
        processo = _PROCESSO
        try:
            processo.terminate()
            processo.wait(timeout=8)
        except Exception:
            try:
                processo.kill()
                processo.wait(timeout=4)
            except Exception:
                pass
        _PROCESSO = None
        _INICIADO_POR_NOS = False
        if _LOG:
            try:
                _LOG.close()
            except Exception:
                pass
            _LOG = None


def olhar_png(imagem_png, pergunta, limite=900, timeout=180):
    """Enviar PNG ao endpoint local Moondream; nunca faz fallback externo."""
    try:
        url, _ = _url()
        marcador = _props(timeout=4)
        dados = base64.b64encode(bytes(imagem_png)).decode("ascii")
        limite = max(64, min(1600, int(limite or 900)))
        prompt = "USER: %s\n%s\nASSISTANT:" % (marcador, str(pergunta or "Describe this image accurately."))
        corpo = {"prompt": {"prompt_string": prompt, "multimodal_data": [dados]},
                 "temperature": 0.1, "top_k": 1, "n_predict": limite,
                 "stop": ["</s>"], "stream": False}
        req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"),
                                    headers=_headers(), method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resultado = json.loads(resp.read().decode("utf-8", "replace"))
        texto = resultado.get("content", "") if isinstance(resultado, dict) else ""
        if not texto and isinstance(resultado, dict):
            choices = resultado.get("choices") or []
            if choices:
                texto = (choices[0].get("text") or
                         (choices[0].get("message") or {}).get("content") or "")
        if isinstance(texto, list):
            texto = " ".join(str(x.get("text", "")) for x in texto if isinstance(x, dict))
        texto = str(texto or "").strip()
        if not texto:
            return {"ok": False, "erro": "VLM local não devolveu texto"}
        return {"ok": True, "texto": texto, "modelo": "Moondream 2 GGUF (local)"}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "erro": "VLM local respondeu HTTP %d" % exc.code}
    except Exception as exc:
        return {"ok": False, "erro": "%s" % type(exc).__name__}
