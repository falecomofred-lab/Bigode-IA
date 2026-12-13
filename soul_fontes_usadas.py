"""LIVRO-CAIXA DE FONTES — cada fonte serve a um artigo só
Venure · venure.com.br

A REGRA, NAS PALAVRAS DO FRED                                (27/11/2026)

    "não pode repetir fonte em artigo. Cada fonte fazer um artigo, fonte
     nova fazer outro artigo."

POR QUE ELA RESOLVE MAIS DO QUE PARECE

    A auditoria dos artigos publicados mostrou que seis deles foram
    escritos a partir das MESMAS duas fontes de preenchimento -- a
    regulamentação genérica da ANVISA e um estudo genérico do SciELO --
    que o `coletar_fontes` injeta quando a busca real não acha nada.

    Um artigo sobre a história do proibicionismo e outro sobre manejo
    agronômico saíram do mesmo par de resumos, nenhum deles sobre o
    assunto. O modelo não tinha matéria-prima: inventou porque foi posto
    numa situação em que inventar era a única saída.

    A regra de não repetir fonte mata isso pela raiz. Na segunda vez que
    o preenchimento tentar sustentar um artigo, ele já estará gasto — e
    em vez de um texto inventado, sai um aviso de que não há material.

O QUE CONTA COMO "MESMA FONTE"

    A URL, normalizada: sem esquema, sem "www.", sem barra final, sem
    parâmetros de rastreio. `https://doi.org/10.1/x` e
    `http://www.doi.org/10.1/x/` são a mesma fonte. Comparar a string
    crua deixaria passar a mesma referência quatro vezes.

O QUE NÃO ENTRA NA TRAVA

    Norma jurídica (lei, RDC, decisão de tribunal) é REFERÊNCIA, não
    evidência. Dois artigos sobre regulação citarem a mesma RDC não é
    repetição: é correção. Proibir isso obrigaria o segundo artigo a
    descrever a lei errada, ou a não citar lei nenhuma.

    Por isso as fontes marcadas como jurídicas ficam de fora da trava.
    Se o Fred quiser travar também essas, basta `JURIDICAS_LIVRES = False`.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
from pathlib import Path
from typing import Any

# Norma jurídica pode repetir entre artigos. Ver o cabeçalho.
JURIDICAS_LIVRES = True

_FONTES_DE_NORMA = ("anvisa", "stj", "stf", "presidência da república",
                    "presidencia da republica", "planalto", "legislação",
                    "legislacao")

_TRAVA = threading.RLock()


def _arquivo(base: Path) -> Path:
    return Path(base) / "_fontes_usadas.json"


def chave(url: str) -> str:
    """A mesma fonte escrita de jeitos diferentes vira a mesma chave."""
    try:
        p = urllib.parse.urlsplit(str(url or "").strip().lower())
        host = (p.netloc or "").replace("www.", "")
        caminho = (p.path or "").rstrip("/")
        # Parâmetro de rastreio não identifica a fonte.
        limpo = [kv for kv in urllib.parse.parse_qsl(p.query or "")
                 if not kv[0].startswith(("utm_", "fbclid", "gclid", "ref"))]
        q = urllib.parse.urlencode(sorted(limpo))
        return host + caminho + (("?" + q) if q else "")
    except Exception:
        return re.sub(r"\s+", "", str(url or "").lower())


def _e_norma(f: dict[str, Any]) -> bool:
    nome = str(f.get("fonte") or "").lower()
    return any(m in nome for m in _FONTES_DE_NORMA)


def carregar(base: Path) -> dict[str, Any]:
    try:
        with open(_arquivo(base), "r", encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ja_usadas(base: Path) -> set[str]:
    """Todas as chaves já gastas em artigos anteriores."""
    return set((carregar(base).get("usadas") or {}).keys())


def filtrar(fontes: list[dict[str, Any]], base: Path) -> tuple[list, list]:
    """Devolve (inéditas, repetidas). Não grava nada.

    Separar em vez de simplesmente remover é de propósito: quem chama
    precisa poder DIZER ao Fred quantas fontes foram descartadas e por
    quê. Filtro silencioso é como o artigo acabou com duas fontes sem
    ninguém perceber.
    """
    gastas = ja_usadas(base)
    ineditas, repetidas = [], []
    vistas_agora: set[str] = set()
    for f in fontes or []:
        if not isinstance(f, dict):
            continue
        if JURIDICAS_LIVRES and _e_norma(f):
            ineditas.append(f)
            continue
        k = chave(f.get("url"))
        if not k or k in gastas or k in vistas_agora:
            repetidas.append(f)
        else:
            vistas_agora.add(k)
            ineditas.append(f)
    return ineditas, repetidas


def registrar(fontes: list[dict[str, Any]], base: Path,
              slug: str = "", titulo: str = "") -> int:
    """Marca as fontes como gastas. Chamar DEPOIS do artigo existir.

    Registrar antes de o artigo existir queimaria a fonte num artigo que
    talvez não saia -- e aí o assunto ficaria sem material para sempre.
    """
    with _TRAVA:
        d = carregar(base)
        usadas = d.get("usadas") or {}
        novas = 0
        for f in fontes or []:
            if not isinstance(f, dict):
                continue
            if JURIDICAS_LIVRES and _e_norma(f):
                continue
            k = chave(f.get("url"))
            if not k or k in usadas:
                continue
            usadas[k] = {"artigo": slug or titulo,
                         "titulo_fonte": str(f.get("titulo") or "")[:160]}
            novas += 1
        d["usadas"] = usadas
        try:
            Path(base).mkdir(parents=True, exist_ok=True)
            tmp = _arquivo(base).with_suffix(".json.parte")
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1),
                           encoding="utf-8")
            tmp.replace(_arquivo(base))
        except OSError:
            # Não conseguir gravar não pode derrubar o artigo pronto.
            return 0
        return novas


def liberar(urls: list[str], base: Path) -> int:
    """Devolve fontes ao estoque. Para quando um artigo é descartado."""
    with _TRAVA:
        d = carregar(base)
        usadas = d.get("usadas") or {}
        n = 0
        for u in urls or []:
            if usadas.pop(chave(u), None) is not None:
                n += 1
        d["usadas"] = usadas
        try:
            _arquivo(base).write_text(json.dumps(d, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
        except OSError:
            return 0
        return n
