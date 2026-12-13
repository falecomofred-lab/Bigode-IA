#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A PLACA DE VIDEO AJUDA OU NAO? — medindo, nao opinando
Venure · venure.com.br · 04/10/2026

    MEDIR_PLACA.bat

O QUE ESTA EM JOGO

    O `modelos.py` manda `-ngl 0` para o motor -- "nenhuma camada na placa"
    -- sempre, sem excecao. Nao ha no codigo nenhuma medicao justificando
    isso; parece herdado de uma epoca em que nao havia placa utilizavel.

    Enquanto isso, o seu motor.log mostra:

        - CPU     : CPU (32158 MiB free)
        - Vulkan0 : AMD Radeon (TM) Graphics (15518 MiB free)

    O llama.cpp VE a placa, com 15,5 GB livres, e nao usa nenhum deles.

    O preco esta no mesmo log: 322 segundos (5 min 22 s) para ler um prompt
    de 6.775 tokens, a 21 tokens por segundo.

POR QUE MEDIR EM VEZ DE SO LIGAR

    A Radeon da sua maquina e INTEGRADA: ela nao tem memoria propria, usa um
    pedaco da RAM do sistema. Isso muda tudo. Numa placa dedicada o ganho e
    de 10x ou mais; numa integrada pode ser 3x, pode ser nada, e em alguns
    casos pode ficar PIOR -- porque o dado vai e volta pela mesma memoria.

    Ligar sem medir seria exatamente o que eu venho apontando: trocar uma
    certeza por outra sem olhar o numero.

O QUE ELE FAZ

    Sobe o mesmo modelo DUAS vezes, com o mesmo prompt:

        1. como esta hoje  (-ngl 0, tudo no processador)
        2. com a placa     (-ngl 99, tudo que couber na Radeon)

    Mede quantos tokens por segundo cada um le, e diz qual ganhou e por
    quanto. Nao altera nada: so mede e conta.

    Leva uns 5 minutos. Vale os 5 minutos.
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

PORTA = 8099          # porta propria: nao atrapalha o Bigode se ele estiver no ar
JANELA = 8192

# Um prompt grande o bastante para a leitura dominar o tempo. Texto repetido
# de proposito: o que se mede aqui e velocidade de leitura, nao qualidade.
RECHEIO = ("O Bigode IA e o assistente da Venure que roda na maquina do Fred. "
           "Ele le pastas, roda comandos, desenha pela Pipi e guarda memoria "
           "no ChromaDB. ") * 90


def achar_executavel():
    """O llama-server/llamafile, procurado em todo lugar plausivel.

    A PRIMEIRA VERSAO DESTA FUNCAO ERA UM `except: return None`  (04/10)

        Ela pedia ao `modelos.PROVEDOR.executavel()` e, se qualquer coisa
        desse errado, devolvia None -- e a tela dizia "Nao achei o motor".
        Mas o motor EXISTE: o seu motor.log mostra o llama-server rodando.
        O que falhou foi o meu import, e eu transformei "quebrou" em
        "nao existe" com uma linha. E o defeito que eu venho apontando no
        seu codigo o dia inteiro.

        Agora: tenta pelo modelos.py, DIZ o motivo se falhar, e procura
        por conta propria em todos os lugares conhecidos.
    """
    tentados = []

    try:
        import modelos
        achado = modelos.PROVEDOR.executavel()
        if achado:
            return achado
        tentados.append("modelos.py procurou e nao achou")
    except Exception as erro:
        tentados.append("modelos.py falhou: %s: %s"
                        % (type(erro).__name__, str(erro)[:120]))

    import os
    locais = [
        BASE,
        BASE.parent,
        BASE / "motor",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Bigode",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Bigode" / "motor",
        Path(r"G:\Outros computadores\USB e dispositivos externos\Pen IA"),
        Path(r"G:\Outros computadores\USB e dispositivos externos\Pen IA\Cerebro"),
        Path(r"G:\Meu Drive\projetos"),
        Path(r"G:\Meu Drive\projetos\Cerebro"),
    ]
    padroes = ("llama-server*.exe", "llamafile*.exe", "llamafile*",
               "*llama-server*", "*.llamafile")

    for pasta in locais:
        try:
            if not pasta.is_dir():
                continue
        except OSError:
            continue
        for padrao in padroes:
            for achado in sorted(pasta.glob(padrao)):
                if achado.is_file():
                    return achado
        tentados.append(str(pasta))

    print()
    print("  Procurei e nao achei. O que tentei:")
    for t in tentados:
        print("    . %s" % t)
    print()
    print("  O motor EXISTE -- o seu motor.log mostra o llama-server rodando.")
    print("  Ele so nao esta em nenhum destes lugares. Descubra onde com:")
    print()
    print('    Get-Process | Where-Object { $_.Name -like "*llama*" } |')
    print("      Select-Object Name, Path")
    print()
    print("  (com o Bigode aberto). Me mande o caminho que eu acrescento.")
    return None


def achar_modelo():
    """O modelo em uso hoje, do config.json."""
    try:
        cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
        caminho = Path(str(cfg.get("modelo_atual") or ""))
        if caminho.is_file():
            return caminho
    except Exception:
        pass
    # Sem config utilizavel: o primeiro .gguf de texto da pasta de modelos.
    for p in sorted((BASE / "modelos").glob("*.gguf")):
        n = p.name.lower()
        if "mmproj" in n or "moondream" in n or "minicpm" in n:
            continue        # projetores e multimodais nao servem para este teste
        return p
    return None


def esperar(porta, segundos=300):
    """True quando o motor comeca a responder."""
    fim = time.time() + segundos
    while time.time() < fim:
        try:
            with urllib.request.urlopen(
                    "http://127.0.0.1:%d/health" % porta, timeout=3) as r:
                if r.status == 200:
                    return True
        except urllib.error.HTTPError as e:
            # 503 = carregando. E resposta: o servidor esta de pe.
            if e.code == 503:
                time.sleep(2)
                continue
        except Exception:
            pass
        time.sleep(2)
    return False


def medir(exe, modelo, camadas):
    """Sobe o motor com N camadas na placa e devolve tokens/s de leitura."""
    rotulo = "no processador (-ngl 0)" if camadas == 0 else \
             "na placa (-ngl %d)" % camadas
    print()
    print("  " + "-" * 64)
    print("  MEDINDO %s" % rotulo)
    print("  " + "-" * 64)

    cmd = [str(exe), "-m", str(modelo), "--port", str(PORTA),
           "-c", str(JANELA), "-ngl", str(camadas),
           "--no-warmup", "-t", "6", "-tb", "12"]

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    try:
        print("       subindo o motor…")
        if not esperar(PORTA):
            print("       [x] nao respondeu em 5 minutos")
            return None

        corpo = json.dumps({
            "messages": [{"role": "user", "content": RECHEIO + "\n\nResponda só: ok"}],
            "max_tokens": 4, "temperature": 0,
        }).encode("utf-8")

        print("       mandando o prompt de teste…")
        inicio = time.time()
        pedido = urllib.request.Request(
            "http://127.0.0.1:%d/v1/chat/completions" % PORTA,
            data=corpo, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(pedido, timeout=900) as r:
            saida = json.loads(r.read().decode("utf-8", "ignore"))
        levou = time.time() - inicio

        # O llama-server devolve a contagem real de tokens lidos. Usar o
        # numero DELE, e nao uma estimativa minha, e o que torna esta
        # medicao comparavel entre as duas rodadas.
        lidos = int((saida.get("usage") or {}).get("prompt_tokens") or 0)
        if not lidos:
            print("       [!] o motor nao informou prompt_tokens")
            return None

        velocidade = lidos / levou
        print("       leu %d tokens em %.1fs  ->  %.1f tokens/s"
              % (lidos, levou, velocidade))
        return {"tokens": lidos, "segundos": levou, "velocidade": velocidade}
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=20)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        time.sleep(3)      # dar tempo de a porta e a memoria serem liberadas


def main():
    print()
    print("=" * 68)
    print("  A PLACA DE VIDEO AJUDA? — medindo")
    print("=" * 68)

    exe = achar_executavel()
    if not exe:
        print("\n  [x] Nao achei o motor (llama-server/llamafile).")
        return 1
    modelo = achar_modelo()
    if not modelo:
        print("\n  [x] Nao achei um .gguf de texto para testar.")
        return 1

    print()
    print("  motor .....: %s" % exe.name)
    print("  modelo ....: %s" % modelo.name)
    print("  janela ....: %d tokens" % JANELA)
    print()
    print("  Vou subir o motor duas vezes. Leva uns 5 minutos.")
    print("  Se o Bigode estiver aberto, pode deixar: uso outra porta.")

    sem = medir(exe, modelo, 0)
    com = medir(exe, modelo, 99)

    print()
    print("=" * 68)
    if not sem or not com:
        print("  MEDICAO INCOMPLETA — nao da para concluir nada.")
        print("  Mande esta tela inteira para eu ver o que faltou.")
        print("=" * 68)
        return 1

    ganho = com["velocidade"] / sem["velocidade"]
    print("  RESULTADO")
    print("=" * 68)
    print("    processador ..: %6.1f tokens/s" % sem["velocidade"])
    print("    placa ........: %6.1f tokens/s" % com["velocidade"])
    print()

    # O CORTE E 1,5x, E TEM MOTIVO
    #   Ligar a placa custa alguma coisa: memoria compartilhada com o
    #   sistema, risco de instabilidade do driver Vulkan, e um caminho novo
    #   para dar errado. Um ganho de 10% nao paga isso. 1,5x paga.
    if ganho >= 1.5:
        print("    A PLACA GANHA: %.1fx mais rapido." % ganho)
        print()
        print("    Um prompt de 6.775 tokens, que hoje leva 5min22s,")
        print("    passaria para cerca de %.0f segundos."
              % (6775 / com["velocidade"]))
        print()
        print("    -> Vale ligar. Me mande esta tela que eu faco a troca")
        print("       no modelos.py, com este numero no comentario.")
    elif ganho >= 1.05:
        print("    A placa ganha pouco: %.1fx." % ganho)
        print()
        print("    Nao vale o risco. A Radeon e integrada e divide a memoria")
        print("    com o sistema; por um ganho destes, ligar so acrescenta")
        print("    um jeito novo de quebrar.")
        print("    -> Deixar como esta. O `-ngl 0` passa a ter uma medicao")
        print("       atras dele, que e mais do que tinha antes.")
    else:
        print("    A PLACA PERDE ou empata (%.2fx)." % ganho)
        print()
        print("    Acontece em placa integrada: o dado vai e volta pela mesma")
        print("    memoria, e o caminho extra custa mais do que economiza.")
        print("    -> O `-ngl 0` estava certo. Agora com prova.")
    print("=" * 68)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
