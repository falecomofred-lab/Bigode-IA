#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Venure.com.br - Tecnologia
"""
HABILIDADES (Skills) - conhecimento sob demanda

Cada habilidade e uma pasta com um HABILIDADE.md dentro:

  habilidades/
    contrato-locacao/
      HABILIDADE.md      <- instrucoes completas
      modelo.docx        <- arquivos de apoio (opcional)
    api-rest-node/
      HABILIDADE.md

O HABILIDADE.md comeca com um cabecalho simples:

  ---
  nome: Contrato de locacao
  quando: contrato, locacao, aluguel, imobiliaria
  ---

  (instrucoes detalhadas aqui)

Only o cabecalho entra no prompt do sistema (barato). O corpo inteiro so e
carregado quando a habilidade e acionada - igual ao Claude.

Venure - venure.com.br
"""

import re
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent
PASTA = BASE / "habilidades"


def _cabecalho(texto):
    meta, corpo = {}, texto
    if texto.lstrip().startswith("---"):
        partes = texto.split("---", 2)
        if len(partes) >= 3:
            for linha in partes[1].strip().splitlines():
                if ":" in linha:
                    chave, valor = linha.split(":", 1)
                    meta[chave.strip().lower()] = valor.strip()
            corpo = partes[2].strip()
    return meta, corpo


# SKILL.md (padrao Agent Skills, o mesmo do Claude Cowork)          (29/09)
#
#   Alem do HABILIDADE.md de sempre, a pasta pode ter um SKILL.md no formato
#   aberto (github.com/agentskills/agentskills):
#
#     ---
#     name: analista-de-documentos
#     description: Le uma pasta de documentos e entrega um relatorio.
#     allowed-tools: listar_documentos, ler_documento, web_buscar
#     ---
#     (instrucoes)
#
#   Assim da para copiar skills prontas de github.com/anthropics/skills e
#   usar aqui. `allowed-tools` (ou `ferramentas`) limita o que uma TAREFA com
#   esta skill pode usar -- menos ferramenta, menos prompt, menos risco.

NOMES_ARQUIVO = ("HABILIDADE.md", "SKILL.md")


def _arquivo_de(pasta):
    for nome in NOMES_ARQUIVO:
        if (pasta / nome).exists():
            return pasta / nome
    return None


def _lista_ferramentas(meta):
    bruto = meta.get("allowed-tools") or meta.get("ferramentas") or ""
    return [f for f in re.split(r"[,\s]+", bruto.strip("[]")) if re.fullmatch(r"[a-z_0-9]+", f)]


def listar():
    """Todas as habilidades instaladas, so com o resumo."""
    if not PASTA.exists():
        return []
    saida = []
    for pasta in sorted(PASTA.iterdir()):
        if not pasta.is_dir():
            continue
        arquivo = _arquivo_de(pasta)
        if not arquivo:
            continue
        try:
            texto = arquivo.read_text(encoding="utf-8-sig", errors="ignore")
        except Exception:
            continue
        meta, corpo = _cabecalho(texto)
        saida.append({
            "id": pasta.name,
            "nome": meta.get("nome") or meta.get("name") or pasta.name.replace("-", " ").title(),
            "quando": meta.get("quando", ""),
            "descricao": meta.get("descricao") or meta.get("description", ""),
            "formato": arquivo.name,
            "ferramentas": _lista_ferramentas(meta),
            "ativa": meta.get("ativa", "sim").lower() not in ("nao", "não", "false", "0"),
            "linhas": len(corpo.splitlines()),
            "arquivos": [a.name for a in pasta.iterdir()
                         if a.is_file() and a.name not in NOMES_ARQUIVO],
        })
    return saida


def abrir(ident):
    """Conteudo completo de uma habilidade, para injetar no contexto."""
    arquivo = _arquivo_de(PASTA / ident) if _ident_ok(ident) else None
    if not arquivo:
        disponiveis = ", ".join(h["id"] for h in listar()) or "nenhuma"
        return "Habilidade '%s' nao existe. Disponiveis: %s" % (ident, disponiveis)
    try:
        meta, corpo = _cabecalho(arquivo.read_text(encoding="utf-8-sig", errors="ignore"))
    except Exception as erro:
        return "Erro ao ler a habilidade: %s" % erro

    extras = [a.name for a in (PASTA / ident).iterdir()
              if a.is_file() and a.name not in NOMES_ARQUIVO]
    cabeca = "# HABILIDADE: %s\n\n" % (meta.get("nome") or meta.get("name") or ident)
    if extras:
        cabeca += ("Arquivos de apoio nesta habilidade (use ler_arquivo com o caminho "
                   "completo se precisar):\n%s\n\n"
                   % "\n".join("- %s" % (PASTA / ident / e) for e in extras))
    return cabeca + corpo[:14000]


# ══════════════════════════════════════════════════════════════════════
# O FRED PERGUNTA EM PORTUGUES                             (02/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   O casamento de skill baixada (SKILL.md, sem "quando") usava SO as
#   palavras do nome da pasta. Com as 23 skills do GSAP e do Emil
#   instaladas hoje, isso significa:
#
#     "como faco uma animacao de dropdown?"  -> nao casa `animate`,
#        porque "animate" nao esta em "animacao".
#     "um scroll que revela as secoes"       -> nao casa
#        `gsap-scrolltrigger`, porque "scrolltrigger" nao esta na frase.
#
#   Ou seja: ficariam 23 skills instaladas e caladas. E esse e
#   exatamente o modo de falhar que custa mais caro -- a ferramenta
#   parece pronta e nunca entra.
#
#   Agora o casamento olha tambem a DESCRICAO da skill (que no formato
#   Agent Skills e escrita justamente para isso) e atravessa a ponte
#   portugues-ingles do vocabulario que se repete aqui.
_PONTE_PT_EN = {
    "animacao": ("animation", "animate", "motion"),
    "animacoes": ("animation", "animate", "motion"),
    "animar": ("animate", "animation", "motion"),
    "transicao": ("transition", "animate"),
    "transicoes": ("transition", "animate"),
    "rolagem": ("scroll", "scrolltrigger"),
    "rolar": ("scroll", "scrolltrigger"),
    "desempenho": ("performance",),
    "fluidez": ("performance", "frame"),
    "travando": ("performance", "frame", "jank"),
    "gesto": ("gesture", "drag", "swipe"),
    "gestos": ("gesture", "drag", "swipe"),
    "arrastar": ("drag", "gesture"),
    "linha do tempo": ("timeline",),
    "cronograma": ("timeline",),
    "biblioteca": ("library",),
    "protótipo": ("prototype",), "prototipo": ("prototype",),
    "celular": ("mobile", "native"),
    "telefone": ("mobile", "native"),
    "aplicativo": ("mobile", "native", "app"),
    "acessibilidade": ("accessibility", "reduced motion"),
    "interface": ("ui", "interface", "design"),
    "tela": ("ui", "screen", "interface"),
    "botao": ("button",), "menu": ("dropdown", "menu"),
    "modal": ("modal", "dialog"), "gaveta": ("drawer", "sheet"),
    "aviso": ("toast", "notification"),
    "notificacao": ("toast", "notification"),
    "revisar": ("review", "audit"),
    "revisao": ("review", "audit"),
    "quebrar": ("break", "edge case"),
    "duracao": ("duration",), "curva": ("easing", "curve"),
    "suavizacao": ("easing",),
}


def _sem_acento(t) -> str:
    """"animação" -> "animacao".

    A ponte acima e escrita sem acento, e a pergunta do Fred vem COM
    acento. Sem esta normalizacao, `"animacao" in "animação"` e falso e
    a ponte inteira nunca dispara -- foi o que aconteceu no primeiro
    teste de hoje: "quero fazer uma animação de dropdown" nao casou
    nenhuma das skills de animacao. O mesmo descuido de acento que
    custou tempo no auditor do Soul ("revogad" nao casava "revogou").
    """
    t = unicodedata.normalize("NFKD", str(t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _expandir(alvo: str) -> str:
    """Acrescenta ao alvo os termos em ingles equivalentes."""
    alvo = _sem_acento(alvo)
    extra = []
    for pt, ens in _PONTE_PT_EN.items():
        if _sem_acento(pt) in alvo:
            extra.extend(ens)
    return alvo + " " + " ".join(extra) if extra else alvo


def _casa(habilidade, pergunta):
    """A pergunta encosta nos assuntos desta habilidade?"""
    alvo = (pergunta or "").lower()
    if not alvo:
        return True                     # sem pergunta, mostra tudo
    palavras = [p.strip().lower() for p in (habilidade.get("quando") or "").split(",")]
    palavras = [p for p in palavras if len(p) >= 3]
    if palavras:
        return any(p in alvo for p in palavras)

    # ── Skill baixada: sem "quando" declarado ──
    #   Se entrasse sempre, as 23 skills iriam em TODA mensagem e o
    #   prompt dobraria de tamanho. Entao o criterio e: alguma palavra
    #   de peso da pergunta aparece no nome ou na descricao da skill?
    alvo = _expandir(alvo)
    feno = _sem_acento(" ".join([
        str(habilidade.get("id") or "").replace("-", " "),
        str(habilidade.get("descricao") or ""),
    ]))
    if not feno.strip():
        return False
    # Palavra com 4 letras ou mais; "gsap", "css" e companhia entram por
    # excecao porque sao curtas e muito especificas.
    termos = [w for w in re.split(r"[^a-z0-9]+", alvo)
              if len(w) >= 4 or w in ("gsap", "css", "svg", "ios", "app")]
    return any(t in feno for t in termos)


def _pontos(habilidade, pergunta) -> int:
    """Quao perto esta habilidade esta da pergunta.

    Peso 3 para palavra que aparece no NOME da pasta e peso 1 na
    descricao: nome e escolha deliberada, descricao e prosa. Gatilho
    declarado em "quando" vale 5, porque e a skill dizendo de si mesma
    quando deve entrar -- a informacao mais confiavel das tres."""
    alvo = _expandir((pergunta or "").lower())
    termos = {w for w in re.split(r"[^a-z0-9]+", alvo)
              if len(w) >= 4 or w in ("gsap", "css", "svg", "ios", "app")}
    if not termos:
        return 0
    ident = _sem_acento(str(habilidade.get("id") or "").replace("-", " "))
    desc = _sem_acento(habilidade.get("descricao") or "")
    quando = _sem_acento(habilidade.get("quando") or "")
    pontos = 0
    for t in termos:
        if quando and t in quando:
            pontos += 5
        if t in ident:
            pontos += 3
        elif t in desc:
            pontos += 1
    return pontos


def resumo_para_prompt(pergunta=""):
    """Lista curta que entra no prompt do sistema.

    MEDIDO em 24/08: esta lista custava 524 tokens em TODA mensagem -- nove
    manuais, cada um com nome mais a lista inteira de assuntos que o aciona.
    A 68 tokens/s de leitura, sao ~8 segundos por pergunta gastos oferecendo
    oito manuais que nao tem nada a ver com o que foi perguntado.

    Agora a lista e filtrada pelo assunto da pergunta, do mesmo jeito que o
    catalogo de ferramentas. Os manuais que casam vao COM os assuntos (que e
    o que ajuda o modelo a decidir); os demais viram so uma linha de nomes,
    para ele saber que existem e poder pedir se precisar.

    Sem pergunta (aquecimento, telas de ajuste) a lista completa volta -- e o
    comportamento antigo, e nesses casos ninguem esta esperando resposta.
    """
    ativas = [h for h in listar() if h["ativa"]]
    if not ativas:
        return ""

    combinam = [h for h in ativas if _casa(h, pergunta)]
    resto = [h for h in ativas if h not in combinam]
    # ORDEM POR RELEVANCIA, NAO ALFABETICA                 (02/12/2026)
    #   O `listar()` devolve em ordem de pasta. Com o teto de oito logo
    #   abaixo, isso punia justamente a skill certa: em "revisar as
    #   animações que eu fiz" casavam 21 habilidades, e `review-animations`
    #   caía fora das oito detalhadas porque começa com R -- enquanto
    #   `animate-expo` e `apple-design` entravam por começarem com A.
    #   Um teto sem ordem de merito e um sorteio.
    if pergunta:
        combinam.sort(key=lambda x: _pontos(x, pergunta), reverse=True)

    linhas = ["# HABILIDADES DISPONIVEIS", "",
              "Voce tem manuais especializados. Quando o pedido do Fred cair em um",
              "destes assuntos, chame usar_habilidade ANTES de responder:", ""]
    # TETO DE OITO                                         (02/12/2026)
    #   Com 49 habilidades instaladas, uma pergunta larga ("quero
    #   melhorar a interface") casava uma duzia e o prompt crescia sem
    #   limite. Oito e o que cabe sem empurrar a conversa para fora da
    #   janela; as demais seguem na linha de nomes logo abaixo, e o
    #   modelo pede se precisar.
    if len(combinam) > 8:
        resto = resto + combinam[8:]
        combinam = combinam[:8]

    for h in combinam:
        # A SKILL BAIXADA SE EXPLICA PELA DESCRICAO        (02/12/2026)
        #   Era '- gsap-core: "gsap-core"' -- o nome duas vezes, e nada
        #   dizendo para que serve. O modelo tinha de escolher entre
        #   gsap-core, gsap-plugins e gsap-utils pelo nome.
        #   No formato Agent Skills a `description` existe exatamente
        #   para essa decisao; ela estava sendo lida e jogada fora.
        #   Cortada em 200 caracteres para o prompt nao inflar.
        if h["quando"]:
            detalhe = " (assuntos: %s)" % h["quando"]
        elif h["descricao"]:
            d = " ".join(str(h["descricao"]).split())
            detalhe = " — %s" % (d[:150] + ("..." if len(d) > 150 else ""))
        else:
            detalhe = ""
        rotulo = h["nome"] if h["nome"].lower() != h["id"].lower() else ""
        linhas.append("- %s%s%s" % (h["id"],
                                    (': "%s"' % rotulo) if rotulo else "",
                                    detalhe))

    if resto:
        linhas.append("")
        linhas.append("Tambem existem, se o assunto virar para elas: "
                      + ", ".join(h["id"] for h in resto) + ".")

    linhas.append("")
    linhas.append("Nao invente habilidade que nao esteja nesta lista.")
    return "\n".join(linhas)


def criar(nome, quando="", conteudo=""):
    """Cria uma habilidade nova pela interface."""
    ident = re.sub(r"[^a-z0-9]+", "-", (nome or "").lower()).strip("-")[:50]
    if not ident:
        return {"ok": False, "msg": "nome invalido"}
    destino = PASTA / ident
    if destino.exists():
        return {"ok": False, "msg": "ja existe uma habilidade com esse nome"}
    destino.mkdir(parents=True, exist_ok=True)
    texto = ("---\nnome: %s\nquando: %s\nativa: sim\n---\n\n%s\n"
             % (nome, quando, conteudo or "Escreva aqui as instrucoes detalhadas."))
    (destino / "HABILIDADE.md").write_text(texto, encoding="utf-8")
    return {"ok": True, "id": ident}


def _ident_ok(ident):
    """Nome de pasta de habilidade: so a-z, 0-9 e hifen.            (29/09)

    Sem esta trava, apagar com id ".." rodava shutil.rmtree na pasta do
    projeto inteiro, e id vazio apagava todas as habilidades.
    """
    ident = str(ident or "").strip()
    return ident if re.fullmatch(r"[a-z0-9][a-z0-9\-]{0,63}", ident) else ""


def salvar(ident, texto):
    ident = _ident_ok(ident)
    if not ident:
        return {"ok": False, "msg": "habilidade nao existe"}
    arquivo = _arquivo_de(PASTA / ident) or (PASTA / ident / "HABILIDADE.md")
    if not arquivo.parent.exists():
        return {"ok": False, "msg": "habilidade nao existe"}
    arquivo.write_text(texto, encoding="utf-8")
    return {"ok": True}


def texto_bruto(ident):
    arquivo = _arquivo_de(PASTA / ident) if _ident_ok(ident) else None
    if not arquivo:
        return ""
    try:
        return arquivo.read_text(encoding="utf-8-sig", errors="ignore")
    except Exception:
        return ""


def apagar(ident):
    import shutil
    ident = _ident_ok(ident)
    if not ident:
        return {"ok": False}
    destino = PASTA / ident
    if destino.exists():
        shutil.rmtree(destino)
        return {"ok": True}
    return {"ok": False}
