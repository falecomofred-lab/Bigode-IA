#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Venure.com.br - Tecnologia
r"""
VOZ - transcricao local de audio (Whisper + VoiceStudio + Modal)

Mesma ideia do ModelProvider: o resto do sistema so pede "transcreva este audio".
Ordem de prioridade:
  1. whisper.cpp no disco (D:\voz\whisper-cli.exe + ggml-*.bin) — 100% offline
  2. VoiceStudio local (http://127.0.0.1:3900/v1/audio/transcriptions) — 100% local e gratuito
  3. Whisper large-v3 na Modal (voz_modal) — nuvem
  4. Ditado do proprio navegador — ultimo recurso

Venure - venure.com.br
"""

import subprocess
import tempfile
import time
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent
RAIZ = APP_ROOT.parent

NOMES_EXE = ("whisper-cli.exe", "whisper-cli", "main.exe",
             "whisper.exe", "whisper-cpp.exe")


def _pastas():
    return [RAIZ / "voz", APP_ROOT / "voz", RAIZ, APP_ROOT]


def executavel():
    for pasta in _pastas():
        if not pasta.exists():
            continue
        for nome in NOMES_EXE:
            alvo = pasta / nome
            if alvo.exists():
                return alvo
    return None


def modelo():
    melhor, tamanho = None, -1
    for pasta in _pastas():
        if not pasta.exists():
            continue
        for arquivo in pasta.glob("ggml-*.bin"):
            # prefere o maior modelo disponivel (mais preciso)
            if arquivo.stat().st_size > tamanho:
                melhor, tamanho = arquivo, arquivo.stat().st_size
    return melhor


def _config():
    """Le o config.json do Cerebro. Sem travar nada se ele nao existir."""
    import json
    try:
        return json.loads((APP_ROOT / "config.json").read_text(
            encoding="utf-8-sig"))
    except Exception:
        return {}


def modal_ligado():
    """(url, token) do endpoint de voz na Modal, ou (None, None)."""
    alvo = _config().get("voz_modal") or {}
    url = str(alvo.get("url") or "").strip()
    token = str(alvo.get("token") or "").strip()
    return (url, token) if url.startswith("https://") else (None, None)


def _transcrever_modal(wav_bytes, idioma, url, token):
    import base64
    import json
    import urllib.request

    corpo = json.dumps({
        "token": token,
        "idioma": idioma,
        "wav": base64.b64encode(wav_bytes).decode("ascii"),
    }).encode("utf-8")
    pedido = urllib.request.Request(
        url, data=corpo, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=180) as resposta:
            return json.loads(resposta.read().decode("utf-8"))
    except Exception as erro:
        return {"ok": False, "erro": "Modal: %s" % str(erro)[:200]}


def _voicestudio_online():
    try:
        import voicestudio
        return voicestudio.online()
    except Exception:
        return False


def status():
    exe, mod = executavel(), modelo()
    if exe and mod:
        return {
            "motor": "whisper",
            "disponivel": True,
            "modelo": mod.stem.replace("ggml-", ""),
            "gb": round(mod.stat().st_size / 1e9, 2),
        }
    if _voicestudio_online():
        return {
            "motor": "voicestudio",
            "disponivel": True,
            "modelo": "VoiceStudio Local (porta 3900)",
        }
    url, _ = modal_ligado()
    if url:
        return {
            "motor": "modal",
            "disponivel": True,
            "modelo": "large-v3 (Modal)",
        }
    return {
        "motor": "navegador",
        "disponivel": False,
        "motivo": ("Sem Whisper local. Abra o VoiceStudio (INSTALAR_VOICESTUDIO.bat), "
                   "instale o whisper.cpp ou publique o modal_voz.py — "
                   "enquanto isso, usa o ditado do Chrome."),
    }


def transcrever(wav_bytes, idioma="pt"):
    exe, mod = executavel(), modelo()
    if not (exe and mod):
        if _voicestudio_online():
            try:
                import voicestudio
                res_vs = voicestudio.transcrever(wav_bytes, idioma=idioma)
                if res_vs.get("ok"):
                    return res_vs
            except Exception:
                pass
        url, token = modal_ligado()
        if url:
            return _transcrever_modal(wav_bytes, idioma, url, token)
        return {"ok": False, "erro": "whisper_ausente"}

    temporario = Path(tempfile.gettempdir()) / ("cerebro_voz_%d.wav" % int(time.time() * 1000))
    try:
        temporario.write_bytes(wav_bytes)
        comando = [
            str(exe), "-m", str(mod), "-f", str(temporario),
            "-l", idioma, "-nt", "-np", "-t", "4",
        ]
        resultado = subprocess.run(comando, capture_output=True, text=True,
                                   encoding="utf-8", errors="ignore", timeout=180)
        texto = (resultado.stdout or "").strip()
        if not texto and resultado.returncode != 0:
            return {"ok": False, "erro": (resultado.stderr or "")[-300:]}

        linhas = []
        for linha in texto.splitlines():
            limpa = linha.strip()
            if not limpa or limpa.startswith("[") or limpa.startswith("whisper_"):
                continue
            linhas.append(limpa)
        return {"ok": True, "texto": " ".join(linhas).strip()}
    except subprocess.TimeoutExpired:
        return {"ok": False, "erro": "tempo esgotado"}
    except Exception as erro:
        return {"ok": False, "erro": str(erro)}
    finally:
        try:
            temporario.unlink()
        except Exception:
            pass
