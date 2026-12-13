"""O CRÍTICO DO PROJETO SOUL — audita o artigo antes de virar rascunho
Venure · venure.com.br

POR QUE ESTE ARQUIVO EXISTE                                  (27/11/2026)

    Um artigo do hub saiu em 26/11 e recebeu uma crítica técnica dura e,
    na maior parte, correta: "hempcrete com adubos", "fibra de celulose em
    croissants", "bastão (floema)" (tradução errada de bast fiber),
    "Regulamento Decreto Complementar 327/2019" (RDC é Resolução da
    Diretoria Colegiada) e a RDC 327 tratada como vigente — ela foi
    revogada pela RDC 1.015/2026 em 04/05/2026.

    O diagnóstico é o que importa, e ele tem três camadas:

    1. O PROMPT MANDAVA INVENTAR. A estrutura era fixa: todo artigo tinha
       de ter "Mecanismo Biológico", "Evidências Clínicas" e "Marco
       Regulatório". Num texto sobre fibra e construção civil essas
       seções não existem — e o modelo foi OBRIGADO a entregá-las.
       Corrigido no soul_wordpress.py.

    2. A FONTE JURÍDICA ESTAVA VELHA. A `FONTES_JURIDICAS` é uma lista
       escrita à mão. Eu a escrevi em 04/10/2026 apresentando a RDC 327
       como regra em vigor. O erro jurídico publicado não veio do modelo:
       veio do meu código. O modelo obedeceu — usou só as fontes dadas.

    3. FALTAVA UM REVISOR. O rodapé do artigo prometia "7 fontes
       verificadas... não há como aparecer aqui um estudo que não exista".
       Verdade, e insuficiente: o sistema garantia que o LINK existe, não
       que o TEXTO respeita o que está no link. Essa promessa, sem
       revisão, é o que a crítica chamou de armadilha de credibilidade.

O QUE ESTE MÓDULO FAZ, E O QUE ELE NÃO FAZ

    FAZ: lê o artigo pronto e as fontes que o alimentaram, e procura
    afirmações que as fontes não sustentam — números órfãos, normas
    jurídicas citadas sem respaldo, norma revogada tratada como vigente,
    termos que denunciam tradução automática, contradições internas.
    Devolve um veredito e a lista de problemas.

    NÃO FAZ: revisão técnica humana. Um conferidor automático não
    substitui alguém que entende de agronomia ou de direito sanitário
    lendo o texto. Este módulo reduz o volume de erro bobo que chega ao
    revisor humano; ele não autoriza publicar sem revisor.

    Essa distinção está escrita aqui porque a tentação de tratá-lo como
    selo de qualidade é exatamente o erro que produziu o artigo de 26/11.

COMO O VEREDITO É USADO

    BLOQUEADO  -> o rascunho NÃO é criado. Há erro que não se discute:
                  número inventado, norma revogada como vigente.
    CORRIGIR   -> o rascunho é criado, mas marcado, com a lista no topo.
    APROVADO   -> segue o fluxo normal. Continua precisando de olho humano.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

VERSAO = "1.0 (27/11/2026)"


# ── NORMAS QUE NÃO PODEM SER TRATADAS COMO VIGENTES ──────────────────
#
#   Lista curta e conferida à mão, com a data em que foi conferida. Ela
#   vai envelhecer -- toda lista assim envelhece. Por isso cada entrada
#   carrega a data: quando alguém reler, sabe o quanto confiar.
#
#   Conferido em 27/11/2026 contra o Diário Oficial / base da ANVISA.
#   As chaves são EXPRESSÕES REGULARES, não texto cru: o artigo criticado
#   escreveu "Regulamento Decreto Complementar 327/2019" — sem a sigla
#   "RDC" em lugar nenhum. Procurar por "rdc 327" não acharia nada, e a
#   norma revogada passaria batida pelo teste feito para ela.
REVOGADAS: dict[str, str] = {
    r"\b327\s*/\s*2019\b|\brdc\s*n?o?\.?\s*327\b":
        "A RDC nº 327/2019 foi REVOGADA pela RDC nº 1.015/2026, "
        "em vigor desde 04/05/2026. Só cabe citá-la no passado.",
}

# Sigla e por extenso. Erro de expansão de sigla em texto jurídico é o
# tipo de coisa que destrói a autoridade do texto inteiro num parágrafo.
SIGLAS_ERRADAS: dict[str, str] = {
    "regulamento decreto complementar": "RDC é Resolução da Diretoria Colegiada (ANVISA).",
    "resolucao de diretoria colegiada": "O nome correto é Resolução da Diretoria Colegiada.",
    "lista c1 da convencao": "A Lista C1 é da Portaria SVS/MS nº 344/1998 (Brasil). "
                             "A Convenção Única de 1961 usa Listas/Schedules I a IV.",
}

# Marcas de tradução automática de termo técnico. Cada uma apareceu de
# verdade no artigo criticado, ou é vizinha direta de uma que apareceu.
TRADUCAO_SUSPEITA: dict[str, str] = {
    "bastao": "'bastão' costuma ser tradução errada de 'bast fiber' — em português, fibra liberiana ou entrecasca.",
    "bagunca": "'bagunças' costuma ser tradução errada de 'bags' (sacos) ou 'burlap' (aniagem).",
    "polpacao": "'polpação' (pulping) é processo da indústria de papel; não se aplica a hempcrete.",
    "carbono negativo reduz": "o hempcrete É carbono negativo (sequestra mais CO2 do que emite); não se 'reduz o carbono negativo'.",
}


def _simples(texto: Any) -> str:
    t = unicodedata.normalize("NFKD", str(texto or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t.lower()).strip()


# ══════════════════════════════════════════════════════════════════════
# O QUE BLOQUEIA SEMPRE                                     (13/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   A análise do redator Soul (ordem 4) pediu um auditor que BLOQUEIE o
#   essencial, e não só aconselhe. Estas regras só olham o texto, então
#   servem aos dois conferidores: o `soul_antialucinacao.auditar_codigo`
#   (rascunho com {T3}) e o `auditar` deste arquivo (artigo final com
#   [3]). Uma regra só, escrita uma vez, para os dois não divergirem.
#
#   Cada achado volta como (regra, trecho), porque o relatório precisa
#   mostrar o trecho que motivou a decisão.
_CITA = re.compile(r"\[\d{1,3}\]|\{[A-Za-z0-9_,\s]+\}")

# A RDC define requisitos (fabricação, importação, comercialização,
# prescrição). Ela não "autoriza o uso" de nada, e escrever isso é o erro
# jurídico mais comum em texto de cannabis no Brasil.
_NORMA_AUTORIZA = re.compile(
    r"\b(rdc|resolucao|anvisa|portaria|norma|regra)\b(?:[^.]|\.(?=\d)){0,120}?"
    r"\b(autoriz\w*|liber\w*|legaliz\w*|permit\w*|aprov\w*)\s+(?:(?:o|a|os|as)\s+)?"
    r"(?:(?:produtos?|derivados?|medicamentos?)\s+(?:de\s+|da\s+)?(?:cannabis\s+)?)?"
    r"(?:para\s+(?:o\s+)?)?(uso|consumo|plantio|cultivo caseiro|autocultivo)\b"
    r"|\b(uso|consumo)\s+(medicinal\s+|recreativo\s+)?(da\s+cannabis\s+|de\s+cannabis\s+|da\s+maconha\s+)?"
    r"(foi\s+|esta\s+|e\s+)?(liberad\w*|legalizad\w*|autorizad\w*)\b(?:[^.]|\.(?=\d)){0,60}\b(rdc|anvisa|resolucao)\b")

# Recomendação de conduta. O Soul é educação: não orienta médico nem
# prescreve. A chamada ao leitor para procurar um profissional é a
# exceção, e é obrigatória.
_RECOMENDA = re.compile(
    r"\b(recomenda-se|recomendamos|e recomendad[oa]|e recomendavel|sugere-se|sugerimos"
    r"|deve(m)?\s+(ser\s+)?(prescrit\w*|indicad\w*|usad\w*|adotad\w*|considerad\w*|incluid\w*|ofereci\w*)"
    r"|deveria(m)?\s+(prescrever|considerar|adotar|indicar|usar|oferecer))\b")
_RECOMENDA_A_MEDICOS = re.compile(
    r"\b(comunidade medica|medicos|medicas|profissionais de saude|prescritores|clinicos|sistema de saude)\b"
    r"[^.]{0,60}\b(deve|devem|deveria|deveriam|precisa|precisam|e preciso que|cabe a)\b")
_CHAMADA_AO_LEITOR = re.compile(
    r"\b(procure|converse|consulte|fale com|busque)\b[^.]{0,60}\b(medic\w*|profission\w*|especialista)"
    r"|\borientacao (medica|profissional)|\bacompanhamento (medico|profissional)")

# Via de administração que no Brasil não existe como produto regulado.
# Ela pode aparecer — o estudo é de fora —, mas o parágrafo tem de dizer
# onde, senão o leitor entende que é prática daqui.
_VIA_DE_FORA = re.compile(
    r"\b(fumad\w*|fumar|fumav\w*|fumando|baseados?|cigarros? de (maconha|cannabis)"
    r"|comestive\w*|edibles?|brownies?|gomas? de)\b")
# (13/12) Vaporizar/inalar saiu da lista: a RDC 1.015/2026 incluiu a via
# inalatória entre as permitidas (base legal, pontos-chave). Barrar seria
# acusar como "de fora" uma via que é daqui.
_CONTEXTO_PAIS = re.compile(
    r"\b(brasil\w*|eua|estados unidos|norte-american\w*|canad\w*|europ\w*|exterior"
    r"|outros paises|fora do brasil|reino unido|britanic\w*|israel\w*|holand\w*|alem\w*"
    r"|australi\w*|uruguai\w*|mexic\w*|colombi\w*|portug\w*|espanh\w*|chin\w*|japon\w*"
    r"|internacional\w*|paises onde|pais onde|no pais do estudo)\b")

# ── O QUE A ANÁLISE DO ARTIGO DE PROIBICIONISMO PEDIU ──── (13/12/2026)
#   Opinião e 1ª pessoa do plural ("urgente necessidade de promovermos")
#   quebram o "Ciência, sem venda". O Soul descreve; não milita.
_OPINIAO = re.compile(
    r"\b(promovermos|devemos|precisamos|temos que|lutemos|defendemos|nossa sociedade|nosso pais"
    r"|nossas? politicas?|urgente necessidade|e urgente|faz-se necessari\w*|revela-se a necessidade"
    r"|inadmissivel|absurd\w*|retrograd\w*|injust\w*|cruel\w*"
    r"|necessidade de (promover|mudar|rever|alterar|aprimorar|reformar|superar)"
    r"|(precisa|precisam|deve|devem|deveria|deveriam) (mudar|ser revist\w*|ser alterad\w*|ser reformad\w*|acabar))\b")
# "A legislação proíbe a cannabis" sem a exceção medicinal é meia verdade:
# a Lei 11.343/2006, art. 2º, parágrafo único, já prevê o uso medicinal.
_PROIBE = re.compile(
    r"\b(legislacao|lei|estado|brasil)\b[^.]{0,40}\bproib\w*\b[^.]{0,30}\b(cannabis|maconha|planta)\b"
    r"|\b(cannabis|maconha|planta)\b[^.]{0,20}\b(e|esta|continua|segue|permanece)\s+(totalmente\s+|ainda\s+)?proibid")
_EXCECAO = re.compile(r"\b(exceto|exceca\w*|salvo|ressalva|autoriza\w*|permit\w*"
                      r"|paragrafo unico|art\.? ?2|mediante|com prescricao)\b")
_PROMULGADA = re.compile(r"\b(rdc|resolucao|portaria)\b(?:[^.]|\.(?=\d)){0,60}\bpromulgad\w*")
_TERMO_IMPRECISO = re.compile(r"\b(legalizacao|descriminalizacao|liberacao) parcial\b")

# Título que promete mais do que a evidência entrega.
_TITULO_BRASIL = re.compile(r"\b(brasil\w*|no pais|nacional)\b")
_TITULO_ABSOLUTO = re.compile(
    r"\b(cura\w*|comprova\w*|prova que|provado|funciona|garant\w*|definitiv\w*|milagr\w*)\b")


def _paragrafos(md: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", md or "")
            if p.strip() and not p.strip().startswith("#")]


def _sentencas(paragrafo: str) -> list[str]:
    prot = re.sub(r"(\d)\.(\d)", r"\1§\2", paragrafo)
    prot = re.sub(r"\b(n|nº|Dr|Dra|et al|ex|p|vs)\.",
                  lambda m: m.group(0).replace(".", "¤"), prot)
    return [f.replace("§", ".").replace("¤", ".").strip()
            for f in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ“\"(])", prot) if f.strip()]


def fontes_tem_brasil(fontes: list[dict[str, Any]] | None) -> bool:
    """Alguma fonte de ESTUDO (norma não conta) foi feita no Brasil?"""
    for f in fontes or []:
        if not isinstance(f, dict) or f.get("vigencia") or f.get("fonte") == "ANVISA":
            continue
        t = _simples(" ".join(str(f.get(k) or "") for k in ("titulo", "resumo", "periodico")))
        if re.search(r"\b(brazil\w*|brasil\w*)\b", t):
            return True
    return False


def essenciais(titulo: str, md: str, tem_brasil: bool) -> list[tuple[str, str]]:
    """Os erros que nenhuma revisão humana deveria precisar pegar.
    Devolve [(regra, trecho)]. Lista vazia = nada encontrado."""
    achados: list[tuple[str, str]] = []
    tit = _simples(titulo)
    if tit and _TITULO_BRASIL.search(tit) and not tem_brasil:
        achados.append(("titulo maior que a evidencia",
                        "O título fala do Brasil, mas nenhum estudo usado foi feito no "
                        "Brasil. Reescreva o título no tamanho da evidência (ex.: 'o que "
                        "estudos de fora mostram') — «%s»" % titulo[:120]))
    if tit and _OPINIAO.search(tit):
        achados.append(("tom opinativo", "O título defende uma causa — «%s»" % titulo[:120]))
    if tit and _TITULO_ABSOLUTO.search(tit):
        achados.append(("titulo maior que a evidencia",
                        "O título promete cura, prova ou garantia — «%s»" % titulo[:120]))
    for par in _paragrafos(md):
        par_s = _simples(_CITA.sub(" ", par))
        contexto_no_paragrafo = bool(_CONTEXTO_PAIS.search(par_s))
        for fr in _sentencas(par):
            s = _simples(_CITA.sub(" ", fr))
            citada = bool(_CITA.search(fr))
            if _NORMA_AUTORIZA.search(s):
                achados.append(("norma imprecisa",
                                "A norma foi descrita como se autorizasse o uso. A RDC define "
                                "requisitos de fabricação, importação, comercialização e "
                                "prescrição — «%s»" % fr[:160]))
            if _RECOMENDA_A_MEDICOS.search(s):
                achados.append(("recomendacao sem fonte",
                                "Recomendação dirigida a médicos ou à comunidade médica. O Soul "
                                "informa, não orienta conduta — «%s»" % fr[:160]))
            elif _RECOMENDA.search(s) and not citada and not _CHAMADA_AO_LEITOR.search(s):
                achados.append(("recomendacao sem fonte",
                                "Recomendação sem fonte que a sustente — «%s»" % fr[:160]))
            if _OPINIAO.search(s):
                achados.append(("tom opinativo",
                                "Opinião ou 1ª pessoa do plural. O Soul descreve o que as fontes "
                                "dizem, sem defender causa — «%s»" % fr[:160]))
            if _PROIBE.search(s) and not _EXCECAO.search(s):
                achados.append(("norma imprecisa",
                                "Diz que a lei proíbe a cannabis sem a exceção: a Lei 11.343/2006, "
                                "art. 2º, parágrafo único, prevê o uso medicinal e científico com "
                                "autorização — «%s»" % fr[:160]))
            if _PROMULGADA.search(s):
                achados.append(("norma imprecisa",
                                "RDC é publicada, não promulgada (promulgação é de lei) — «%s»" % fr[:160]))
            if _TERMO_IMPRECISO.search(s):
                achados.append(("norma imprecisa",
                                "'Legalização parcial' não descreve o regime brasileiro: há uso "
                                "medicinal com prescrição e produto autorizado pela Anvisa — «%s»" % fr[:160]))
            if _VIA_DE_FORA.search(s) and not contexto_no_paragrafo:
                achados.append(("via de administracao sem contexto",
                                "Via de uso que não existe como produto regulado no Brasil (fumar, comestível), sem "
                                "dizer de que país é o dado — «%s»" % fr[:160]))
    vistos, unicos = set(), []
    for a in achados:
        if a not in vistos:
            vistos.add(a)
            unicos.append(a)
    return unicos


def _texto_das_fontes(fontes: list[dict[str, Any]]) -> str:
    """Tudo o que as fontes dizem, num bloco só, normalizado."""
    pedacos = []
    for f in fontes or []:
        if not isinstance(f, dict):
            continue
        for campo in ("titulo", "resumo", "texto_completo", "periodico", "fonte", "ano", "vigencia"):
            if f.get(campo):
                pedacos.append(str(f[campo]))
    return _simples(" ".join(pedacos))


def _numeros(texto: str) -> list[str]:
    """Números que valem conferência: percentuais, valores, anos, normas.

    Ignora de propósito os índices de citação [1], [2] e numeração de
    seção, que não são afirmações sobre o mundo.
    """
    limpo = re.sub(r"\[\d{1,2}\]", " ", texto or "")
    achados = re.findall(
        r"\b\d{1,3}(?:[.,]\d+)?\s*%"              # 0,2%  30%
        r"|\bR\$\s*\d[\d.,]*"                     # R$ 1,2
        r"|\bUS\$\s*\d[\d.,]*"                    # US$ 10,6
        r"|\b\d[\d.,]*\s*(?:bilh|milh)\w*"        # 60,2 bilhões
        r"|\b(?:19|20)\d{2}\b"                    # anos
        r"|\b\d{1,4}\s*/\s*(?:19|20)\d{2}\b",     # 327/2019
        limpo, flags=re.I)
    return [a.strip() for a in achados]


def _normaliza_numero(n: str) -> set[str]:
    """Formas equivalentes do mesmo número, para comparar com a fonte.

    '0,2%' e '0.2%' e '0,2 %' são a mesma afirmação. Comparar string crua
    produziria acusação falsa -- e acusação falsa faz o revisor desligar
    o conferidor, que é pior do que não ter conferidor.
    """
    base = _simples(n).replace(" ", "")
    formas = {base, base.replace(",", "."), base.replace(".", ",")}
    so_digitos = re.sub(r"[^\d]", "", base)
    if so_digitos:
        formas.add(so_digitos)
    return formas


def auditar(artigo: dict[str, Any],
            fontes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Devolve {'veredito', 'bloqueios', 'avisos', 'resumo'}.

    Nunca levanta exceção: um auditor que quebra não pode derrubar o
    fluxo que ele deveria proteger. Se ele falhar, devolve CORRIGIR com
    o motivo -- jamais APROVADO, porque silêncio não é aprovação.
    """
    bloqueios: list[str] = []
    avisos: list[str] = []
    try:
        if not isinstance(artigo, dict):
            return {"veredito": "CORRIGIR", "bloqueios": [],
                    "avisos": ["O auditor recebeu algo que não é um artigo."],
                    "resumo": "não consegui auditar"}

        md = str(artigo.get("markdown") or "")
        fontes = fontes if fontes is not None else (artigo.get("fontes") or [])
        corpo = _simples(md)
        base = _texto_das_fontes(fontes)

        if not corpo:
            return {"veredito": "BLOQUEADO",
                    "bloqueios": ["O artigo está vazio."],
                    "avisos": [], "resumo": "artigo vazio"}

        # ── 1. Norma revogada tratada como vigente ───────────────────
        for padrao, recado in REVOGADAS.items():
            achou = re.search(padrao, corpo)
            if achou:
                janela = corpo[max(0, achou.start() - 220): achou.end() + 220]
                vigente = any(p in janela for p in (
                    "em vigor", "vigente", "atualmente", "hoje", "regra atual",
                    "estabelece", "determina", "exige", "permite", "proibe"))
                # "revogad" não casava com "revogou" -- e a frase correta
                # mais provável é justamente "a RDC 1.015 REVOGOU a 327".
                # O teste acusava o texto certo. Radical curto resolve.
                passado = any(p in janela for p in (
                    "revog", "ate 2026", "anterior", "substitui",
                    "ja nao", "deixou de", "nao vigora", "era a regra"))
                if vigente and not passado:
                    bloqueios.append("Norma revogada apresentada como vigente. " + recado)
                elif not passado:
                    avisos.append("A norma citada está revogada; confirme se o "
                                  "texto deixa isso claro. " + recado)

        # ── 1b. ARTIGO ESCRITO SOBRE PREENCHIMENTO ─────── (27/11/2026)
        #
        #   O `coletar_fontes` injeta duas entradas genéricas quando a
        #   busca real não devolve nada: a regulamentação da ANVISA e um
        #   estudo de farmacologia do SciELO. Elas existem para o artigo
        #   nunca sair sem nenhuma referência.
        #
        #   A auditoria dos 13 artigos mostrou o efeito colateral: oito
        #   deles foram escritos com ESSAS DUAS SOZINHAS -- inclusive um
        #   sobre a história do proibicionismo e outro sobre manejo
        #   agronômico. O modelo recebeu farmacologia e norma sanitária e
        #   foi mandado escrever sobre imprensa e racismo. O que saiu não
        #   foi preguiça do modelo: foi a única saída possível.
        #
        #   Dois genéricos não sustentam um artigo. Isso é bloqueio.
        reais = [f for f in (fontes or []) if isinstance(f, dict)]
        genericas = sum(1 for f in reais if _simples(f.get("titulo")).startswith((
            "marco regulatorio de cannabis medicinal no brasil",
            "uso terapeutico dos canabinoides")))
        uteis = len(reais) - genericas
        if uteis <= 0:
            bloqueios.append(
                "O artigo foi escrito só com as %d fontes de preenchimento "
                "(a regulamentação genérica da ANVISA e o estudo genérico do "
                "SciELO). Nenhuma fonte foi encontrada sobre o tema de fato — "
                "sem matéria-prima, o texto é invenção." % genericas)
        # (13/12) Com o teto editorial de 2 a 4 fontes, 2 estudos citados
        # é o normal, não "pouca base". O aviso fica para 1 só.
        elif uteis < 2:
            avisos.append(
                "Só %d fonte(s) específica(s) do tema (as demais são de "
                "preenchimento). Pouca base para um artigo." % uteis)

        # ── 2. Sigla expandida errado ────────────────────────────────
        for errada, recado in SIGLAS_ERRADAS.items():
            if errada in corpo:
                bloqueios.append("Sigla jurídica expandida errado: " + recado)

        # ── 3. Marca de tradução automática ──────────────────────────
        for marca, recado in TRADUCAO_SUSPEITA.items():
            if marca in corpo:
                bloqueios.append("Provável erro de tradução técnica: " + recado)

        # ── 4. Número que nenhuma fonte sustenta ─────────────────────
        #   É o teste que mais pega invenção. Só acusa quando NENHUMA das
        #   formas equivalentes aparece em nenhuma fonte.
        orfaos: list[str] = []
        for n in _numeros(md):
            if not any(f in base.replace(" ", "") or f in base
                       for f in _normaliza_numero(n)):
                orfaos.append(n)
        orfaos = sorted(set(orfaos))
        if orfaos:
            mostra = ", ".join(orfaos[:8]) + ("…" if len(orfaos) > 8 else "")
            if len(orfaos) >= 3:
                bloqueios.append("%d números não aparecem em nenhuma fonte: %s"
                                 % (len(orfaos), mostra))
            else:
                avisos.append("Números sem respaldo nas fontes: " + mostra)

        # ── 5. Contradição interna de número ─────────────────────────
        #   Dois valores de mercado diferentes no mesmo texto foi um dos
        #   achados da crítica (US$ 10,6 bi e US$ 30 bi).
        mercados = re.findall(r"US\$\s*([\d.,]+)\s*(?:bilh|bi\b)", md, flags=re.I)
        if len(set(mercados)) > 1:
            avisos.append("O texto cita mais de um tamanho de mercado (%s). "
                          "Se as fontes divergem, diga que divergem."
                          % ", ".join(sorted(set(mercados))))

        # ── 6. Citação para índice que não existe ────────────────────
        indices = {int(x) for x in re.findall(r"\[(\d{1,2})\]", md)}
        fora = sorted(i for i in indices if i < 1 or i > len(fontes))
        if fora:
            bloqueios.append("O texto cita as referências %s, que não existem "
                             "(há %d fontes)." % (fora, len(fontes)))

        # ── 7. Seção clínica sem fonte clínica ───────────────────────
        #   O molde fixo foi removido do prompt, mas o modelo pode repetir
        #   o hábito. Se há seção de evidência clínica e nenhuma fonte
        #   fala de ensaio, paciente ou desfecho, a seção é invenção.
        #   "## Limites da evidência" é a seção de limitações que o próprio
        #   prompt pede -- e o teste antigo a confundia com seção clínica,
        #   acusando o artigo bem escrito. Agora exige palavra clínica de
        #   verdade, e descarta explicitamente o título de limitações.
        titulos = re.findall(r"^##+\s*(.+)$", md, flags=re.M)
        tem_secao_clinica = any(
            re.search(r"\b(clinic\w*|clínic\w*|ensaios?|evid[eê]ncias?\s+"
                      r"(clinic\w*|clínic\w*))\b", t, flags=re.I)
            and not re.search(r"\blimit", t, flags=re.I)
            for t in titulos)
        # ── PALAVRA INTEIRA, NÃO PEDAÇO ─────────────────── (27/11/2026)
        #
        #   Esta linha usava `p in base`, substring pura. No primeiro teste
        #   de verdade ela deu falso NEGATIVO num artigo sobre cânhamo
        #   "industrial": a palavra industrial contém "trial". O auditor
        #   concluiu que havia fonte de ensaio clínico e liberou a seção
        #   inventada -- justamente o erro que ele existe para pegar.
        #
        #   Falso negativo em conferidor é pior que não ter conferidor:
        #   ele devolve um "APROVADO" que ninguém vai reconferir.
        #   Faltava `clinic\w*` em português -- "estudo clínico" não casava
        #   com nada da lista. Achado na auditoria dos 13 artigos.
        fonte_clinica = bool(re.search(
            r"\b(clinical|clinic\w*|trials?|patients?|pacientes?|ensaios?|"
            r"randomiz\w*|placebo|coortes?|cohort|desfechos?|outcomes?)\b", base))
        if tem_secao_clinica and not fonte_clinica:
            bloqueios.append("Há uma seção de evidência clínica, mas nenhuma "
                             "fonte da lista é um estudo clínico.")

        # ── 8. ERROS QUE A SEGUNDA CRÍTICA EXPÔS ───────── (27/11/2026)
        #
        #   Um artigo clínico publicado dizia que o THC é "psicodélico"
        #   responsável por "alucinação intensa", e que a exposição
        #   prolongada causa "desintoxicação aguda com tremores,
        #   convulsões e delírios" — atribuído a um estudo que não diz
        #   nada disso. Esse segundo trecho descreve abstinência de
        #   álcool (delirium tremens), não de cannabis: pelo DSM-5, a
        #   abstinência de cannabis dá irritabilidade, insônia, ansiedade
        #   e perda de apetite. Sem convulsão e sem delírio.
        #
        #   Erro farmacológico em texto de saúde não é imprecisão de
        #   estilo: é a pessoa decidindo sobre o próprio tratamento com
        #   informação falsa.
        if re.search(r"\bthc\b[^.]{0,80}\b(psicodelic\w*|alucinogen\w*)", corpo):
            bloqueios.append(
                "O texto chama o THC de psicodélico/alucinógeno. O THC é "
                "canabinoide psicoativo; psicodélico clássico é LSD ou "
                "psilocibina. Além de errado, reforça o estigma que o hub "
                "existe para desfazer.")
        if re.search(r"\b(abstinenc\w*|desintoxica\w*)\b[^.]{0,140}"
                     r"\b(convuls\w*|delirio\w*|delirium)", corpo):
            bloqueios.append(
                "O texto associa abstinência de cannabis a convulsões ou "
                "delírios. Isso descreve abstinência de álcool ou "
                "benzodiazepínico. Pelo DSM-5 a de cannabis cursa com "
                "irritabilidade, insônia, ansiedade e perda de apetite.")
        if "desintoxicacao aguda" in corpo:
            bloqueios.append(
                "'Desintoxicação aguda' está trocado com 'intoxicação'. "
                "São quadros opostos, e a confusão saiu publicada.")

        # 'por [2]' no lugar do autor
        if re.search(r"\b(por|segundo|conforme|de acordo com)\s*\[\d{1,2}\]", corpo):
            bloqueios.append(
                "O texto escreve 'por [2]' ou 'segundo [5]' — o número é a "
                "referência, não o autor. Reescreva como 'Um estudo de 2019 "
                "[2] avaliou…'.")

        # 'Em conclusão' no fim de cada seção: assinatura de LLM sem edição
        fechos = len(re.findall(r"\b(em conclusao|em suma|portanto, conclui-se|"
                                r"conclui-se que)\b", corpo))
        if fechos >= 2:
            avisos.append("%d fechos de parágrafo do tipo 'em conclusão/em "
                          "suma'. Um artigo tem uma conclusão, não seis." % fechos)

        # Promessa clínica sem ensaio humano
        promete = re.search(r"\b(segur\w+|confiav\w+|eficaz|bem tolerad\w+)\b", corpo)
        tem_rct = re.search(r"\b(randomiz\w+|ensaio clinico|clinical trial|"
                            r"double-blind|duplo-cego|cochrane)\b", base)
        if promete and not tem_rct:
            bloqueios.append(
                "O texto afirma que algo é seguro/confiável/eficaz, mas "
                "nenhuma fonte é ensaio clínico randomizado em humanos. "
                "Com modelo animal ou revisão narrativa, escreva "
                "'resultados preliminares'.")

        # Inglês vazado e acento faltando
        vazou = [p for p in ("plaques", "neuroimaging", "outcomes", "findings",
                             "endocannabinoide", "dor cronica", "nausea",
                             "disturbios do sono cronica")
                 if re.search(r"\b" + re.escape(p) + r"\b", corpo)]
        if vazou:
            avisos.append("Inglês vazado ou acento faltando: %s."
                          % ", ".join(sorted(set(vazou))[:6]))

        # ── 9. QUALIDADE DAS FONTES ────────────────────── (27/11/2026)
        fracas = []
        for f in (fontes or []):
            if not isinstance(f, dict):
                continue
            v = _simples(f.get("periodico") or f.get("titulo"))
            if any(m in v for m in (
                    "research, society and development", "research society and development",
                    "brazilian journal of health review", "recima21",
                    "anais de medicina", "anais do", "anais da",
                    "la referencia", "lareferencia", "repositorio",
                    "revista educacao em saude")):
                fracas.append(str(f.get("periodico") or f.get("titulo"))[:44])
        if fracas:
            bloqueios.append(
                "%d fonte(s) de revisão por pares fraca ou repositório de TCC: "
                "%s. Num texto que diz 'fontes verificadas', isso derruba a "
                "credibilidade com médico prescritor."
                % (len(fracas), "; ".join(fracas[:4])))

        # ── 10. O ESSENCIAL BLOQUEIA ─────────────────── (13/12/2026)
        #   Ver O QUE BLOQUEIA SEMPRE, acima.
        _corpo_md = re.split(r"(?im)^\s*#{1,6}\s*(refer[eê]ncias?\s+verificadas?|fontes\s+consultadas)\s*$",
                             md)[0]
        for _regra, _texto in essenciais(str(artigo.get("titulo") or ""), _corpo_md,
                                         fontes_tem_brasil(fontes)):
            bloqueios.append(_texto)

        veredito = ("BLOQUEADO" if bloqueios
                    else "CORRIGIR" if avisos else "APROVADO")
        resumo = ("%d bloqueio(s), %d aviso(s)" % (len(bloqueios), len(avisos))
                  if (bloqueios or avisos) else
                  "nada encontrado pelo conferidor automático")
        return {"veredito": veredito, "bloqueios": bloqueios,
                "avisos": avisos, "resumo": resumo, "versao": VERSAO}

    except Exception as erro:
        # Falha fechando: quem não conseguiu conferir não aprova.
        return {"veredito": "CORRIGIR", "bloqueios": [],
                "avisos": ["O auditor quebrou (%s: %s). Isso é defeito do "
                           "conferidor, não prova de que o artigo esteja bom "
                           "— revise à mão." % (type(erro).__name__, str(erro)[:200])],
                "resumo": "auditor falhou"}


def em_texto(laudo: dict[str, Any]) -> str:
    """O laudo em linhas, para a tela e para o log."""
    if not isinstance(laudo, dict):
        return "laudo inválido"
    linhas = ["VEREDITO: %s — %s" % (laudo.get("veredito", "?"),
                                     laudo.get("resumo", ""))]
    for b in laudo.get("bloqueios") or []:
        linhas.append("  [BLOQUEIO] " + b)
    for a in laudo.get("avisos") or []:
        linhas.append("  [aviso]    " + a)
    if laudo.get("veredito") == "APROVADO":
        linhas.append("  Lembrete: o conferidor automático não substitui "
                      "revisão humana. Ele só reduz o erro bobo.")
    return "\n".join(linhas)
