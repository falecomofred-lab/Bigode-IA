#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BIGODE IA — SERVIÇO DE ESCUTA ATIVA & WAKE WORD (ASSISTENTE AMBIENTE)
Venure Tecnologia · venure.com.br · Outubro 2026

Braço de Voz e Assistência Contínua do Bigode IA (Estilo Alexa / Echo Dot).
Permanece em escuta passiva com baixo consumo. Ao ouvir a palavra de ativação
"BIGODE", acorda, ouve o comando por voz, processa o raciocínio no Cerebro
e responde audivelmente através de síntese de voz (TTS).

Arquitetura:
  1. Captura de Áudio (Microfone 16kHz Mono)
  2. VAD & RMS (Detecção de voz e corte de silêncio)
  3. Wake Word ("Bigode" / "Ei Bigode")
  4. Transcrição STT (Whisper via voz.py)
  5. Raciocínio & Ferramentas (Cerebro via /api/chat ou /api/tarefa)
  6. Síntese e Fala TTS (Voz Neural Modal / Windows SAPI nativo)
"""

import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

# Ajuste de caminho para importar voz.py e modulos do Cerebro
BASE = Path(__file__).resolve().parent
for p in [BASE, BASE.parent / "Cerebro", BASE / "Cerebro"]:
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import voz
except ImportError:
    voz = None

# Driver de Áudio: sounddevice (preferencial) ou pyaudio
DRIVER_AUDIO = None
try:
    import sounddevice as sd
    import numpy as np
    DRIVER_AUDIO = "sounddevice"
except ImportError:
    try:
        import pyaudio
        import numpy as np
        DRIVER_AUDIO = "pyaudio"
    except ImportError:
        DRIVER_AUDIO = None


# --------------------------------------------------------------------------
# CONFIGURAÇÕES E PARÂMETROS
# --------------------------------------------------------------------------
TAXA_AMOSTRAGEM = 16000          # 16 kHz padrão Whisper
CANAIS = 1                       # Mono
BLOCO_MS = 200                   # Chunk de 200 ms para verificação contínua
BLOCO_FRAMES = int(TAXA_AMOSTRAGEM * (BLOCO_MS / 1000.0))
WAKE_WORD = "bigode"
SILENCIO_POS_FALA_S = 1.3        # Segundos de silêncio para encerrar a frase
TEMPO_MAXIMO_FALA_S = 25.0       # Limite para evitar gravação infinita
URL_CEREBRO = os.environ.get("BIGODE_URL", "http://127.0.0.1:7000")


def imprimir_cabecalho():
    print("=" * 72)
    print(" VENURE · BIGODE IA — SERVIÇO DE ESCUTA ATIVA & WAKE WORD")
    print("=" * 72)
    print(f" Palavra de Despertar : \"{WAKE_WORD.upper()}\" (ex: \"Bigode, que horas são?\")")
    print(f" Driver de Áudio      : {DRIVER_AUDIO or 'Aguardando instalação (sounddevice/pyaudio)'}")
    if voz:
        st = voz.status()
        print(f" Transcrição (STT)    : {st.get('motor', 'Whisper')} ({st.get('modelo', 'pronto')})")
    else:
        print(" Transcrição (STT)    : voz.py não localizado")
    print(f" Conexão com Cerebro  : {URL_CEREBRO}")
    print("=" * 72)
    print(" Dica: Pressione Ctrl+C para encerrar o ouvinte.\n")


# --------------------------------------------------------------------------
# FEEDBACK SONORO (CHIME DE ATIVAÇÃO)
# --------------------------------------------------------------------------
def emitir_bip_despertar():
    """Toca um sinal sonoro suave indicando que o Bigode acordou e está ouvindo."""
    def _tocar():
        if os.name == "nt":
            try:
                import winsound
                # Acorde harmônico ascendente estilo smart speaker
                winsound.Beep(988, 80)   # Si4
                time.sleep(0.02)
                winsound.Beep(1318, 120) # Mi5
                return
            except Exception:
                pass
        # Fallback terminal beep
        sys.stdout.write("\a")
        sys.stdout.flush()

    threading.Thread(target=_tocar, daemon=True).start()


def emitir_bip_conclusao():
    """Toca um sinal sonoro curto indicando fim da captação."""
    def _tocar():
        if os.name == "nt":
            try:
                import winsound
                winsound.Beep(1318, 60)
                time.sleep(0.01)
                winsound.Beep(988, 80)
                return
            except Exception:
                pass
    threading.Thread(target=_tocar, daemon=True).start()


# --------------------------------------------------------------------------
# SÍNTESE DE VOZ (TTS)
# --------------------------------------------------------------------------
def falar(texto: str):
    """Fala a resposta do Bigode. Tenta nuvem (Modal) -> SAPI nativo Windows."""
    texto = (texto or "").strip()
    if not texto:
        return

    # Limpa tags Markdown, asteriscos e links para não ler URLs em voz alta
    fala_limpa = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", texto)
    fala_limpa = re.sub(r"[*_`#~]", "", fala_limpa)
    fala_limpa = re.sub(r"https?://\S+", "link", fala_limpa)
    if len(fala_limpa) > 800:
        fala_limpa = fala_limpa[:790] + "... e mais alguns detalhes."

    # 1. Tenta sintetizador nativo via PowerShell (Windows SAPI - Instantâneo e offline)
    if os.name == "nt":
        try:
            fala_escapada = fala_limpa.replace("'", " ")
            ps_cmd = f"Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = 1; $s.Speak('{fala_escapada}');"
            cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=40)
            return
        except Exception:
            pass

    # 2. Fallback via /api/falar do Cerebro (Modal / TTS neural)
    try:
        corpo = json.dumps({"texto": fala_limpa}).encode("utf-8")
        req = urllib.request.Request(
            f"{URL_CEREBRO}/api/falar", data=corpo,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read().decode("utf-8"))
            if res.get("ok") and res.get("wav"):
                import base64
                wav_bytes = base64.b64decode(res["wav"])
                if os.name == "nt":
                    import winsound
                    winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
    except Exception:
        pass


# --------------------------------------------------------------------------
# CAPTURA DE MICROFONE E DETECÇÃO DE VOZ
# --------------------------------------------------------------------------
class GravadorMicrofone:
    """Gerencia a captura contínua e medição de energia do microfone."""

    def __init__(self, taxa=TAXA_AMOSTRAGEM):
        self.taxa = taxa
        self.aberto = False
        self.limiar_ruido = 450.0  # RMS mínimo para considerar fala humana

    def calcular_rms(self, dados_bytes: bytes) -> float:
        if not dados_bytes or len(dados_bytes) < 2:
            return 0.0
        try:
            import numpy as np
            amostras = np.frombuffer(dados_bytes, dtype=np.int16)
            if len(amostras) == 0:
                return 0.0
            return float(np.sqrt(np.mean(amostras.astype(np.float64)**2)))
        except Exception:
            return 0.0

    def gravar_bloco(self, segundos: float) -> bytes:
        """Grava uma fatia de áudio de N segundos no formato raw int16."""
        if DRIVER_AUDIO == "sounddevice":
            frames = int(self.taxa * segundos)
            audio = sd.rec(frames, samplerate=self.taxa, channels=1, dtype='int16', blocking=True)
            return audio.tobytes()
        elif DRIVER_AUDIO == "pyaudio":
            import pyaudio
            p = pyaudio.PyAudio()
            stream = p.open(format=pyaudio.paInt16, channels=1, rate=self.taxa, input=True, frames_per_buffer=1024)
            frames_to_read = int(self.taxa * segundos)
            raw = stream.read(frames_to_read, exception_on_overflow=False)
            stream.stop_stream()
            stream.close()
            p.terminate()
            return raw
        else:
            time.sleep(segundos)
            return b""

    def montar_wav(self, dados_bytes: bytes) -> bytes:
        """Encapsula dados PCM 16-bit mono em cabeçalho WAV padrão."""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(CANAIS)
            wf.setsampwidth(2)
            wf.setframerate(self.taxa)
            wf.writeframes(dados_bytes)
        return buf.getvalue()

    def calibrar_ruido_ambiente(self, duracao_s=1.0):
        print(" [•] Calibrando microfone com o ruído ambiente...", end="", flush=True)
        amostras = []
        passos = int(duracao_s / 0.2)
        for _ in range(max(1, passos)):
            bloco = self.gravar_bloco(0.2)
            rms = self.calcular_rms(bloco)
            if rms > 0:
                amostras.append(rms)
        media = sum(amostras) / len(amostras) if amostras else 200.0
        # Define o limiar em 2.2x o ruído ambiente ou no mínimo 380
        self.limiar_ruido = max(380.0, media * 2.2)
        print(f" OK (Limiar: {self.limiar_ruido:.0f} RMS)")


# --------------------------------------------------------------------------
# MOTOR PRINCIPAL DO ASSISTENTE
# --------------------------------------------------------------------------
def extrair_comando(texto: str, wake_word: str = WAKE_WORD) -> tuple[bool, str]:
    """Identifica se a wake word foi dita e separa o comando, se houver."""
    padrao = rf"\b{wake_word}\b[\s,;:\.?!]*(.*)"
    match = re.search(padrao, texto, re.IGNORECASE)
    if match:
        comando = match.group(1).strip()
        return True, comando
    return False, ""


def consultar_cerebro(pergunta: str) -> str:
    """Envia o comando de voz para o Bigode IA e retorna a resposta."""
    payload = {
        "pergunta": pergunta,
        "contexto": "Comando recebido por voz no serviço ambiente do Bigode IA."
    }
    corpo = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{URL_CEREBRO}/api/tarefa",
        data=corpo,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            res = json.loads(r.read().decode("utf-8"))
            if res.get("ok"):
                return res.get("texto", "")
            return res.get("erro", "Não consegui processar o pedido.")
    except Exception as exc:
        return f"Desculpe, o Cerebro do Bigode não respondeu na porta 7000: {exc}"


def iniciar_ouvinte():
    imprimir_cabecalho()

    if not DRIVER_AUDIO:
        print(" [!] AVISO: Driver de captura não encontrado.")
        print("     Instale com o comando no seu terminal:")
        print("     pip install sounddevice numpy\n")
        return

    gravador = GravadorMicrofone()
    gravador.calibrar_ruido_ambiente()

    print("\n [✓] Bigode está ouvindo o ambiente...")
    print("     Diga \"BIGODE\" a qualquer momento para falar.\n")

    # Buffer rolante de escuta passiva (~2.4 segundos)
    buffer_rolante = bytearray()
    tamanho_buffer = int(TAXA_AMOSTRAGEM * 2 * 2.4)  # 2.4s de audio 16-bit (2 bytes/amostra)

    while True:
        try:
            # 1. Escuta passiva em blocos de 200ms
            bloco = gravador.gravar_bloco(0.25)
            rms = gravador.calcular_rms(bloco)

            buffer_rolante.extend(bloco)
            if len(buffer_rolante) > tamanho_buffer:
                del buffer_rolante[:-tamanho_buffer]

            # 2. Somente analisa se a energia de voz superar o limiar ambiente
            if rms > gravador.limiar_ruido:
                # Transcreve o buffer recente para conferir wake word
                wav_chunk = gravador.montar_wav(bytes(buffer_rolante))
                if not voz:
                    continue

                res_stt = voz.transcrever(wav_chunk)
                if not res_stt.get("ok") or not res_stt.get("texto"):
                    continue

                texto_detectado = res_stt["texto"].strip()
                ativou, comando_imediato = extrair_comando(texto_detectado)

                if ativou:
                    emitir_bip_despertar()
                    print(f"\n [⚡] Wake Word detectada! (Áudio: \"{texto_detectado}\")")
                    buffer_rolante.clear()

                    comando_final = comando_imediato

                    # Se o usuário só falou "Bigode", grava o comando que vem a seguir
                    if not comando_final:
                        print(" [🎤] Ouvindo comando... (fale agora)")
                        blocos_comando = bytearray()
                        inicio_fala = time.time()
                        ultimo_som = time.time()

                        while time.time() - inicio_fala < TEMPO_MAXIMO_FALA_S:
                            fatia = gravador.gravar_bloco(0.2)
                            fatia_rms = gravador.calcular_rms(fatia)
                            blocos_comando.extend(fatia)

                            if fatia_rms > gravador.limiar_ruido * 0.8:
                                ultimo_som = time.time()

                            # Se ficou em silêncio por SILENCIO_POS_FALA_S, finaliza a captura
                            if (time.time() - ultimo_som) > SILENCIO_POS_FALA_S and len(blocos_comando) > TAXA_AMOSTRAGEM * 0.8 * 2:
                                break

                        emitir_bip_conclusao()
                        wav_comando = gravador.montar_wav(bytes(blocos_comando))
                        stt_cmd = voz.transcrever(wav_comando)
                        comando_final = stt_cmd.get("texto", "").strip()

                    if comando_final:
                        print(f" [👤] Você   : \"{comando_final}\"")
                        print(" [🧠] Bigode pensando...", end="", flush=True)
                        resposta = consultar_cerebro(comando_final)
                        print(" Concluído.")
                        print(f" [🤖] Bigode : \"{resposta}\"\n")

                        # Responde por voz
                        falar(resposta)
                    else:
                        print(" [!] Nenhum comando identificado após a chamada.")

                    print(" [✓] Bigode voltou para escuta passiva...")

        except KeyboardInterrupt:
            print("\n [!] Serviço de escuta encerrado pelo usuário.")
            break
        except Exception as e:
            # Tolerância a falhas para manter o daemon sempre vivo
            time.sleep(0.5)


if __name__ == "__main__":
    iniciar_ouvinte()
