#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Venure.com.br - Tecnologia
r"""
VOICESTUDIO — Integração 100% local de Voz, Clonagem e Transcrição (ElevenLabs Open-Source)

Conecta o Bigode IA ao VoiceStudio (https://github.com/debpalash/voicestudio · https://voicestudio.sh),
rodando localmente em http://127.0.0.1:3900 (sem custo de API, sem nuvem obrigatória, 646 idiomas,
suporte nativo a Português do Brasil, clonagem de voz zero-shot em 5–15 segundos com OmniVoice /
OmniVoice GGUF / CosyVoice 3 / VoxCPM2 e transcrição via Whisper local).

Ordem de prioridade no Bigode IA:
  1. Fala (botão Ouvir / /api/falar):
     VoiceStudio local (127.0.0.1:3900) -> Modal (fala_modal) -> aviso de instalação
  2. Audição (microfone / /api/transcrever):
     whisper.cpp em disco -> VoiceStudio local (127.0.0.1:3900) -> Modal (voz_modal) -> Chrome

Segurança:
  - Apenas conexões loopback (127.0.0.1 / localhost) por padrão; nenhum token hardcoded.
  - Clonagem de voz a partir de arquivo passa obrigatoriamente pela cerca `ferramentas._permitido()`.
  - Zero `shell=True`, zero dependências externas além da biblioteca padrão do Python.

Venure - venure.com.br
"""

import base64
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTA_PRODUCAO_VOZ = BASE / "producao_voz"

PORTA_PADRAO = 3900
URL_PADRAO = "http://127.0.0.1:%d" % PORTA_PADRAO


def _config():
    try:
        return json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def _cfg_voicestudio():
    cfg = _config().get("voicestudio")
    if not isinstance(cfg, dict):
        cfg = {}
    url = str(cfg.get("url") or os.environ.get("OMNIVOICE_URL") or URL_PADRAO).strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = URL_PADRAO
    return {
        "ativo": bool(cfg.get("ativo", True)),
        "url": url,
        "voz_padrao": str(cfg.get("voz_padrao") or "").strip(),
        "motor_tts": str(cfg.get("motor_tts") or "omnivoice").strip(),
        "motor_asr": str(cfg.get("motor_asr") or "faster-whisper").strip(),
        "idioma": str(cfg.get("idioma") or "pt-BR").strip(),
        "velocidade": float(cfg.get("velocidade") or 1.0),
        "client_id": str(cfg.get("client_id") or "bigode-ia").strip(),
        "chave": str(cfg.get("chave") or os.environ.get("OMNIVOICE_API_KEY") or "").strip(),
    }


def _cabecalhos(extras=None):
    c = _cfg_voicestudio()
    h = {
        "User-Agent": "BigodeIA-Venure/1.0",
        "X-OmniVoice-Client-Id": c["client_id"],
    }
    if c["chave"]:
        h["Authorization"] = "Bearer " + c["chave"]
    if extras:
        h.update(extras)
    return h


def _http_json(caminho, metodo="GET", corpo=None, timeout=15):
    c = _cfg_voicestudio()
    url = c["url"] + (caminho if caminho.startswith("/") else "/" + caminho)
    dados = None
    cab = _cabecalhos({"Accept": "application/json"})
    if corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        cab["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        bruto = resp.read().decode("utf-8", "ignore")
        return json.loads(bruto) if bruto.strip() else {}


def _multipart_body(campos, arquivos=None):
    limite = "----BigodeVoiceStudio" + uuid.uuid4().hex
    partes = []
    for k, v in (campos or {}).items():
        if v is None or str(v) == "":
            continue
        partes.append(
            ("--%s\r\n"
             'Content-Disposition: form-data; name="%s"\r\n\r\n'
             "%s\r\n" % (limite, k, str(v))).encode("utf-8")
        )
    for campo, info in (arquivos or {}).items():
        nome_arq, bytes_arq, mime = info
        cab = (
            "--%s\r\n"
            'Content-Disposition: form-data; name="%s"; filename="%s"\r\n'
            "Content-Type: %s\r\n\r\n" % (limite, campo, nome_arq, mime)
        ).encode("utf-8")
        partes.append(cab + bytes_arq + b"\r\n")
    partes.append(("--%s--\r\n" % limite).encode("utf-8"))
    return b"".join(partes), "multipart/form-data; boundary=" + limite


def _mcp_call(ferramenta, argumentos, timeout=180):
    """Chama o servidor MCP embutido do VoiceStudio em /mcp/ (Streamable HTTP JSON-RPC)."""
    c = _cfg_voicestudio()
    url = c["url"] + "/mcp/"
    payload = {
        "jsonrpc": "2.0",
        "id": uuid.uuid4().hex[:8],
        "method": "tools/call",
        "params": {
            "name": ferramenta,
            "arguments": argumentos or {},
        },
    }
    cab = _cabecalhos({
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    })
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=cab, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        texto = resp.read().decode("utf-8", "ignore").strip()
    # Streamable HTTP pode responder JSON direto ou SSE ("data: {...}")
    for linha in reversed(texto.splitlines()):
        limpa = linha.strip()
        if limpa.startswith("data:"):
            limpa = limpa[5:].strip()
        if limpa.startswith("{") and limpa.endswith("}"):
            try:
                envelope = json.loads(limpa)
                res = envelope.get("result") or {}
                conteudos = res.get("content") or []
                for item in conteudos:
                    if isinstance(item, dict) and item.get("type") == "text":
                        txt = item.get("text") or ""
                        try:
                            return json.loads(txt)
                        except Exception:
                            return {"texto": txt}
                    if isinstance(item, dict) and item.get("data"):
                        return {"wav_base64": item.get("data")}
                return res
            except Exception:
                continue
    return {}


# Cache curto de status online (evita testar socket várias vezes no mesmo segundo)
_CACHE_ONLINE = {"ts": 0.0, "ok": False}


def online(timeout=1.2):
    """Retorna True se o VoiceStudio estiver aberto e respondendo em 127.0.0.1:3900."""
    c = _cfg_voicestudio()
    if not c["ativo"]:
        return False
    agora = time.time()
    if agora - _CACHE_ONLINE["ts"] < 2.0:
        return _CACHE_ONLINE["ok"]
    try:
        dados = _http_json("/health", timeout=timeout)
        ok = isinstance(dados, dict) and dados.get("status", "ok") not in ("error", "down")
    except Exception:
        ok = False
    _CACHE_ONLINE["ts"] = agora
    _CACHE_ONLINE["ok"] = ok
    return ok


def listar_vozes(timeout=8):
    """Devolve a lista de vozes salvas/clonadas no VoiceStudio."""
    if not online():
        return []
    for rota in ("/voices", "/api/voices", "/v1/voices"):
        try:
            dados = _http_json(rota, timeout=timeout)
            if isinstance(dados, list):
                return dados
            if isinstance(dados, dict):
                for chave in ("voices", "profiles", "items", "data"):
                    if isinstance(dados.get(chave), list):
                        return dados[chave]
        except Exception:
            continue
    try:
        res = _mcp_call("list_voices", {}, timeout=timeout)
        if isinstance(res, list):
            return res
        if isinstance(res, dict):
            return res.get("voices") or res.get("profiles") or []
    except Exception:
        pass
    return []


def status():
    """Resumo completo do VoiceStudio para diagnóstico e interface."""
    c = _cfg_voicestudio()
    if not online():
        return {
            "ok": False,
            "online": False,
            "url": c["url"],
            "instrucao": (
                "VoiceStudio desligado em %s. Rode INSTALAR_VOICESTUDIO.bat na pasta do Cerebro "
                "ou abra o aplicativo VoiceStudio para ativar voz e clonagem 100%% locais." % c["url"]
            ),
        }
    info_health = {}
    try:
        info_health = _http_json("/health", timeout=3)
    except Exception:
        pass
    vozes = listar_vozes(timeout=4)
    return {
        "ok": True,
        "online": True,
        "url": c["url"],
        "motor_tts": c["motor_tts"],
        "motor_asr": c["motor_asr"],
        "voz_padrao": c["voz_padrao"],
        "total_vozes": len(vozes),
        "vozes": [
            {
                "id": str(v.get("id") or v.get("profile_id") or v.get("voice_id") or v.get("name") or ""),
                "nome": str(v.get("name") or v.get("label") or v.get("id") or "Voz"),
                "idioma": str(v.get("language") or v.get("lang") or "pt-BR"),
            }
            for v in vozes[:30]
            if isinstance(v, dict)
        ],
        "health": info_health,
    }


def _resolver_voz(voz_pedida=""):
    """Escolhe o ID ou nome da voz a partir do pedido, do config.json ou das vozes salvas."""
    c = _cfg_voicestudio()
    alvo = str(voz_pedida or c["voz_padrao"] or "").strip()
    vozes = listar_vozes(timeout=4)
    if alvo and vozes:
        baixo = alvo.lower()
        for v in vozes:
            if not isinstance(v, dict):
                continue
            vid = str(v.get("id") or v.get("profile_id") or v.get("voice_id") or "").strip()
            vnome = str(v.get("name") or v.get("label") or "").strip()
            if baixo in (vid.lower(), vnome.lower()) or baixo in vnome.lower():
                return vid or vnome
    if alvo:
        return alvo
    if vozes and isinstance(vozes[0], dict):
        primeiro = vozes[0]
        return str(
            primeiro.get("id")
            or primeiro.get("profile_id")
            or primeiro.get("voice_id")
            or primeiro.get("name")
            or "alloy"
        )
    return "alloy"


def _salvar_wav_producao(wav_bytes, prefixo="fala"):
    try:
        PASTA_PRODUCAO_VOZ.mkdir(parents=True, exist_ok=True)
        limpo = re.sub(r"[^a-zA-Z0-9_-]", "_", prefixo or "fala")[:40]
        nome = "%s_%d.wav" % (limpo, int(time.time()))
        destino = PASTA_PRODUCAO_VOZ / nome
        destino.write_bytes(wav_bytes)
        return str(destino)
    except Exception:
        return ""


def _baixar_audio_relativo(audio_url, timeout=30):
    c = _cfg_voicestudio()
    url = audio_url if audio_url.startswith("http") else (c["url"] + ("/" + audio_url.lstrip("/")))
    req = urllib.request.Request(url, headers=_cabecalhos())
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def falar(texto, voz="", idioma="", velocidade=None, instrucao="", motor="", salvar_arquivo=False, nome_arquivo=""):
    """Gera fala em WAV a partir de texto usando o VoiceStudio local (127.0.0.1:3900).

    Retorna:
      {"ok": True, "wav": "<base64>", "motor": "voicestudio", "voz": "...", "arquivo": "..."}
    """
    texto = str(texto or "").strip()
    if not texto:
        return {"ok": False, "erro": "sem texto"}
    if not online():
        return {"ok": False, "desligado": True, "erro": "VoiceStudio não está aberto em 127.0.0.1:3900."}

    c = _cfg_voicestudio()
    idioma_uso = str(idioma or c["idioma"] or "pt-BR").strip()
    motor_uso = str(motor or c["motor_tts"] or "omnivoice").strip()
    voz_uso = _resolver_voz(voz)
    try:
        vel = float(velocidade) if velocidade is not None else float(c["velocidade"] or 1.0)
    except Exception:
        vel = 1.0
    vel = max(0.5, min(2.0, vel))

    if len(texto) > 4000:
        texto = texto[:3990] + " …"

    erros = []

    # 1º Caminho: POST /generate (endpoint principal nativo do VoiceStudio com suporte a clonagem/instruct)
    try:
        campos = {
            "text": texto,
            "language": idioma_uso,
            "speed": str(vel),
            "engine": motor_uso,
        }
        if voz_uso and voz_uso != "alloy":
            campos["profile_id"] = voz_uso
            campos["voice_id"] = voz_uso
        if instrucao:
            campos["instruct"] = str(instrucao).strip()
        corpo_mp, content_type = _multipart_body(campos)
        req = urllib.request.Request(
            c["url"] + "/generate",
            data=corpo_mp,
            headers=_cabecalhos({"Content-Type": content_type}),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            bruto = resp.read()
            if "audio/" in ctype or bruto[:4] == b"RIFF":
                caminho = _salvar_wav_producao(bruto, nome_arquivo or "bigode_voz") if salvar_arquivo else ""
                return {
                    "ok": True,
                    "wav": base64.b64encode(bruto).decode("ascii"),
                    "motor": "voicestudio",
                    "voz": voz_uso,
                    "arquivo": caminho,
                }
            dados = json.loads(bruto.decode("utf-8", "ignore") or "{}")
            if dados.get("wav_base64") or dados.get("audio_base64") or dados.get("wav"):
                b64 = dados.get("wav_base64") or dados.get("audio_base64") or dados.get("wav")
                wav_bytes = base64.b64decode(b64)
                caminho = _salvar_wav_producao(wav_bytes, nome_arquivo or "bigode_voz") if salvar_arquivo else ""
                return {"ok": True, "wav": b64, "motor": "voicestudio", "voz": voz_uso, "arquivo": caminho}
            if dados.get("audio_url") or dados.get("url"):
                wav_bytes = _baixar_audio_relativo(dados.get("audio_url") or dados.get("url"))
                caminho = _salvar_wav_producao(wav_bytes, nome_arquivo or "bigode_voz") if salvar_arquivo else ""
                return {
                    "ok": True,
                    "wav": base64.b64encode(wav_bytes).decode("ascii"),
                    "motor": "voicestudio",
                    "voz": voz_uso,
                    "arquivo": caminho,
                }
    except Exception as exc:
        erros.append("generate: %s" % str(exc)[:140])

    # 2º Caminho: POST /v1/audio/speech (compatível com OpenAI Audio Speech API do VoiceStudio)
    try:
        corpo_json = json.dumps({
            "model": motor_uso,
            "voice": voz_uso or "alloy",
            "input": texto,
            "response_format": "wav",
            "speed": vel,
        }).encode("utf-8")
        req = urllib.request.Request(
            c["url"] + "/v1/audio/speech",
            data=corpo_json,
            headers=_cabecalhos({"Content-Type": "application/json"}),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            bruto = resp.read()
            if bruto[:4] == b"RIFF" or len(bruto) > 256:
                caminho = _salvar_wav_producao(bruto, nome_arquivo or "bigode_voz") if salvar_arquivo else ""
                return {
                    "ok": True,
                    "wav": base64.b64encode(bruto).decode("ascii"),
                    "motor": "voicestudio",
                    "voz": voz_uso,
                    "arquivo": caminho,
                }
    except Exception as exc:
        erros.append("v1/audio/speech: %s" % str(exc)[:140])

    # 3º Caminho: MCP embutido (/mcp/ -> generate_speech)
    try:
        args_mcp = {"text": texto, "format": "wav", "speed": vel}
        if voz_uso and voz_uso != "alloy":
            args_mcp["profile_id"] = voz_uso
        if idioma_uso:
            args_mcp["language"] = idioma_uso
        res = _mcp_call("generate_speech", args_mcp, timeout=180)
        if isinstance(res, dict):
            b64 = res.get("wav_base64") or res.get("audio_base64")
            if b64:
                wav_bytes = base64.b64decode(b64)
                caminho = _salvar_wav_producao(wav_bytes, nome_arquivo or "bigode_voz") if salvar_arquivo else ""
                return {"ok": True, "wav": b64, "motor": "voicestudio", "voz": voz_uso, "arquivo": caminho}
            if res.get("audio_url"):
                wav_bytes = _baixar_audio_relativo(res["audio_url"])
                caminho = _salvar_wav_producao(wav_bytes, nome_arquivo or "bigode_voz") if salvar_arquivo else ""
                return {
                    "ok": True,
                    "wav": base64.b64encode(wav_bytes).decode("ascii"),
                    "motor": "voicestudio",
                    "voz": voz_uso,
                    "arquivo": caminho,
                }
    except Exception as exc:
        erros.append("mcp: %s" % str(exc)[:140])

    return {
        "ok": False,
        "erro": "VoiceStudio não conseguiu sintetizar a fala (%s). Verifique no VoiceStudio se um modelo TTS (como OmniVoice ou KittenTTS) já foi baixado e se há uma voz selecionada."
        % "; ".join(erros),
    }


def clonar_voz(nome, arquivo_audio, idioma="pt-BR", transcricao=""):
    """Clona uma voz no VoiceStudio a partir de um arquivo de áudio de referência (5–15s limpos)."""
    import ferramentas

    nome = str(nome or "").strip()
    if not nome:
        return {"ok": False, "erro": "Informe um nome para a voz clonada (ex: 'Fred')."}
    caminho_bruto = str(arquivo_audio or "").strip()
    if not caminho_bruto:
        return {"ok": False, "erro": "Informe o caminho do arquivo de áudio de referência (.wav ou .mp3)."}

    caminho_arrumado = ferramentas.arrumar_caminho(caminho_bruto)
    if not ferramentas._permitido(caminho_arrumado):
        return {"ok": False, "erro": ferramentas._negado(caminho_bruto)}
    if ferramentas._sensivel(caminho_arrumado):
        return {"ok": False, "erro": "NEGADO: arquivo protegido."}

    alvo = Path(caminho_arrumado)
    if not alvo.exists() or not alvo.is_file():
        return {"ok": False, "erro": "Arquivo de áudio não encontrado: %s" % alvo}
    if alvo.stat().st_size > 25 * 1024 * 1024:
        return {"ok": False, "erro": "Arquivo de áudio muito grande (máximo 25 MB; recomendado 5 a 15 segundos)."}

    if not online():
        return {"ok": False, "erro": "VoiceStudio não está aberto em 127.0.0.1:3900."}

    bytes_audio = alvo.read_bytes()
    mime = mimetypes.guess_type(alvo.name)[0] or "audio/wav"
    c = _cfg_voicestudio()
    erros = []

    # 1º Caminho: MCP clone_voice (aceita base64 diretamente sem depender de OMNIVOICE_MCP_BASE_PATH)
    try:
        args_mcp = {
            "name": nome,
            "language": str(idioma or "pt-BR"),
            "ref_audio_base64": base64.b64encode(bytes_audio).decode("ascii"),
            "audio_base64": base64.b64encode(bytes_audio).decode("ascii"),
        }
        if transcricao:
            args_mcp["transcript"] = str(transcricao).strip()
        res = _mcp_call("clone_voice", args_mcp, timeout=180)
        if isinstance(res, dict) and (res.get("profile_id") or res.get("id") or res.get("voice_id")):
            pid = res.get("profile_id") or res.get("id") or res.get("voice_id")
            return {
                "ok": True,
                "profile_id": pid,
                "nome": nome,
                "mensagem": "Voz '%s' clonada com sucesso no VoiceStudio (profile_id: %s)." % (nome, pid),
            }
    except Exception as exc:
        erros.append("mcp: %s" % str(exc)[:140])

    # 2º Caminho: Multipart POST /voices ou /voices/clone
    for rota in ("/voices", "/voices/clone", "/api/voices"):
        try:
            campos = {"name": nome, "language": str(idioma or "pt-BR")}
            if transcricao:
                campos["transcript"] = str(transcricao).strip()
            arquivos = {"file": (alvo.name, bytes_audio, mime), "ref_audio": (alvo.name, bytes_audio, mime)}
            corpo_mp, content_type = _multipart_body(campos, arquivos)
            req = urllib.request.Request(
                c["url"] + rota,
                data=corpo_mp,
                headers=_cabecalhos({"Content-Type": content_type}),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180) as resp:
                dados = json.loads(resp.read().decode("utf-8", "ignore") or "{}")
                pid = dados.get("profile_id") or dados.get("id") or dados.get("voice_id") or nome
                return {
                    "ok": True,
                    "profile_id": pid,
                    "nome": nome,
                    "mensagem": "Voz '%s' clonada com sucesso no VoiceStudio (profile_id: %s)." % (nome, pid),
                }
        except Exception as exc:
            erros.append("%s: %s" % (rota, str(exc)[:120]))

    return {
        "ok": False,
        "erro": "Não foi possível registrar o clone via API (%s). Você também pode importar '%s' na aba Voice Cloning do VoiceStudio."
        % ("; ".join(erros), alvo),
    }


def criar_voz(nome, descricao, idioma="pt-BR"):
    """Cria uma voz sintética inédita a partir de descrição de atributos (Voice Design)."""
    nome = str(nome or "").strip() or "Voz Bigode"
    descricao = str(descricao or "").strip()
    if not descricao:
        return {"ok": False, "erro": "Descreva a voz desejada (ex: 'male, warm, middle-aged, calm narrator')."}
    if not online():
        return {"ok": False, "erro": "VoiceStudio não está aberto em 127.0.0.1:3900."}

    erros = []
    try:
        res = _mcp_call(
            "design_voice",
            {"name": nome, "description": descricao, "instruct": descricao, "language": str(idioma or "pt-BR")},
            timeout=180,
        )
        if isinstance(res, dict) and (res.get("profile_id") or res.get("id")):
            pid = res.get("profile_id") or res.get("id")
            return {
                "ok": True,
                "profile_id": pid,
                "nome": nome,
                "mensagem": "Voz '%s' projetada no VoiceStudio (profile_id: %s)." % (nome, pid),
            }
    except Exception as exc:
        erros.append("mcp: %s" % str(exc)[:140])

    for rota in ("/voices/design", "/design"):
        try:
            dados = _http_json(
                rota,
                metodo="POST",
                corpo={"name": nome, "description": descricao, "instruct": descricao, "language": idioma},
                timeout=180,
            )
            if isinstance(dados, dict) and (dados.get("profile_id") or dados.get("id")):
                pid = dados.get("profile_id") or dados.get("id")
                return {
                    "ok": True,
                    "profile_id": pid,
                    "nome": nome,
                    "mensagem": "Voz '%s' projetada no VoiceStudio (profile_id: %s)." % (nome, pid),
                }
        except Exception as exc:
            erros.append("%s: %s" % (rota, str(exc)[:120]))

    return {"ok": False, "erro": "Falha ao criar voz por descrição (%s)." % "; ".join(erros)}


def transcrever(wav_bytes, idioma="pt"):
    """Transcreve áudio WAV localmente usando o Whisper embutido no VoiceStudio (127.0.0.1:3900)."""
    if not wav_bytes or not online():
        return {"ok": False, "erro": "voicestudio_offline"}
    c = _cfg_voicestudio()
    erros = []

    # 1º Caminho: POST /v1/audio/transcriptions (multipart compatível com OpenAI Whisper)
    try:
        campos = {"model": c["motor_asr"], "language": str(idioma or "pt")}
        arquivos = {"file": ("audio.wav", wav_bytes, "audio/wav")}
        corpo_mp, content_type = _multipart_body(campos, arquivos)
        req = urllib.request.Request(
            c["url"] + "/v1/audio/transcriptions",
            data=corpo_mp,
            headers=_cabecalhos({"Content-Type": content_type}),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            dados = json.loads(resp.read().decode("utf-8", "ignore") or "{}")
            texto = str(dados.get("text") or dados.get("texto") or "").strip()
            if texto:
                return {"ok": True, "texto": texto, "motor": "voicestudio"}
    except Exception as exc:
        erros.append("v1/audio/transcriptions: %s" % str(exc)[:120])

    # 2º Caminho: MCP transcribe com base64
    try:
        res = _mcp_call(
            "transcribe",
            {"audio": base64.b64encode(wav_bytes).decode("ascii"), "language": str(idioma or "pt")},
            timeout=180,
        )
        if isinstance(res, dict):
            texto = str(res.get("text") or res.get("texto") or "").strip()
            if texto:
                return {"ok": True, "texto": texto, "motor": "voicestudio"}
    except Exception as exc:
        erros.append("mcp: %s" % str(exc)[:120])

    return {"ok": False, "erro": "VoiceStudio ASR: %s" % "; ".join(erros)}
