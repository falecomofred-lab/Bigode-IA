"""DIÁRIO DE BORDO DO PROJETO SOUL — o que o agente está fazendo, ao vivo
Venure · venure.com.br

POR QUE ESTE ARQUIVO EXISTE                                  (27/11/2026)

    Pedido do Fred: "o andamento da criação do artigo tem que estar
    aparecendo para mim ali conforme o agente for mexendo, e o agente tem
    que estar ciente de tudo que está acontecendo, para mitigar erros".

    Os dois lados do pedido são o mesmo problema. Hoje a tela mostra
    cinco fases acesas ou apagadas, e nada entre elas. Quando um artigo
    saiu escrito a partir de duas fontes de preenchimento, a tela disse
    "✓ Sucesso: 2 fontes científicas e regulatórias verificadas!" -- em
    verde, com um visto. Ninguém tinha como desconfiar.

    O diário resolve isso sem inteligência nenhuma: cada etapa ANOTA o
    que fez e com que números. Quem lê a tela vê a decisão acontecendo,
    não só o resultado dela. É mais difícil um erro passar quando ele
    precisa passar na frente de alguém.

O QUE ELE NÃO É

    Não é log de depuração. Entra aqui o que o FRED precisa entender:
    quantas fontes vieram, quantas foram barradas e por quê, o que o
    revisor achou. Caminho de arquivo e exceção de rede vão para o
    erros.log, como sempre.

NÍVEIS

    ok      — correu bem
    aviso   — passou, mas merece o olho
    erro    — não passou
    nota    — informação neutra
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

# Quantos eventos ficam na memória. Um artigo inteiro gera ~20; 400 cobre
# as últimas dezenas de execuções sem a tela nunca ficar pesada.
LIMITE = 400

_TRAVA = threading.RLock()
_EVENTOS: deque = deque(maxlen=LIMITE)
_SEQ = [0]

BASE = Path(__file__).resolve().parent
ARQUIVO = BASE / "memoria" / "soul" / "_diario.json"


def anotar(passo: str, detalhe: str = "", nivel: str = "nota",
           dados: dict[str, Any] | None = None) -> dict[str, Any]:
    """Registra um acontecimento. Nunca levanta exceção.

    Um diário que quebra derruba a geração do artigo que ele deveria
    apenas narrar. Por isso tudo aqui está envolvido em try.
    """
    try:
        with _TRAVA:
            _SEQ[0] += 1
            ev = {"n": _SEQ[0], "quando": time.time(),
                  "hora": time.strftime("%H:%M:%S"),
                  "passo": str(passo)[:80],
                  "detalhe": str(detalhe)[:400],
                  "nivel": nivel if nivel in ("ok", "aviso", "erro", "nota") else "nota"}
            if dados:
                ev["dados"] = {k: v for k, v in list(dados.items())[:12]}
            _EVENTOS.append(ev)
        # Grava também em disco: se o Bigode cair no meio, o diário do que
        # aconteceu até ali sobrevive -- é justamente quando ele importa.
        try:
            ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
            with open(ARQUIVO, "w", encoding="utf-8") as fh:
                json.dump(list(_EVENTOS)[-120:], fh, ensure_ascii=False, indent=1)
        except OSError:
            pass
        print("   [soul] %-26s %s" % (passo[:26], detalhe[:90]))
        return ev
    except Exception:
        return {}


def desde(n: int = 0) -> list[dict[str, Any]]:
    """Eventos com número maior que `n`. A tela pede só o que falta."""
    try:
        with _TRAVA:
            return [e for e in _EVENTOS if e.get("n", 0) > int(n or 0)]
    except Exception:
        return []


def limpar() -> None:
    """Zera o diário. Chamado quando um artigo novo começa."""
    try:
        with _TRAVA:
            _EVENTOS.clear()
    except Exception:
        pass


def ultimo_numero() -> int:
    return _SEQ[0]
