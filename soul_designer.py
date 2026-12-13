"""DIAGRAMAÇÃO EDITORIAL DO PROJETO SOUL
Venure · venure.com.br

O QUE ESTE MÓDULO FAZ

    Recebe o dicionário que o `soul_wordpress.gerar_artigo` monta e devolve
    HTML editorial pronto para o campo `content` do endpoint
    /wp-json/wp/v2/posts.

TRÊS DECISÕES QUE NÃO SÃO ESTÉTICAS                          (04/10/2026)

    1. ESTILO INLINE, NÃO <style>
       A diretriz pedia "CSS inline/embutido". Escolhi inline, em atributo
       `style=""`, e não um bloco <style> no topo. Motivo: o WordPress passa
       o conteúdo do post por `wp_kses_post` para qualquer autor que não
       tenha a capability `unfiltered_html`. O kses REMOVE a tag <style>, e
       remove calado -- o artigo seria publicado com o texto certo e sem
       nenhuma formatação, e a causa pareceria ser o tema do site.
       O atributo `style` sobrevive ao kses.

       O preço: sem `::before`, sem `@media`, sem `:hover`. O traço de
       destaque dos h2 virou `border-left`, que é inline e funciona. Onde a
       diretriz pedia pseudo-elemento, entregue o equivalente visual.

    2. SEM LINHA EM BRANCO ENTRE BLOCOS
       O WordPress roda `wpautop` no conteúdo, que transforma linha em
       branco em <p>. HTML "bem formatado" com blocos separados por linha
       vazia ganha <p></p> órfãos no meio da diagramação. Então a saída sai
       em linhas coladas. É feia de ler no código e correta no navegador.

    3. O TEXTO DO MODELO CONTINUA ESCAPADO
       O `_markdown_html` original tem o comentário "saída do modelo nunca
       vira HTML executável", e `html.escape` em cada trecho. Isso não é
       estilo: é a trava que impede o LLM de injetar script num post
       público. O conversor aqui dentro repete essa trava, linha por linha.
       Diagramação bonita não vale abrir XSS no site do Fred.

O QUE A DIRETRIZ PEDIU E EU NÃO ENTREGUEI, COM MOTIVO

    O card de fontes deveria trazer "nome do periódico, autores, ano".
    O dicionário `fontes` do soul_wordpress.py NÃO TEM campo de autores --
    as chaves reais são fonte, titulo, ano, periodico, pmid, url, resumo, e
    o `buscar_pubmed` nunca captura autoria.

    Preencher esse campo exigiria inventar nomes em citação científica, que
    é literalmente o que o prompt do Soul proíbe ao modelo ("não invente
    estudos, números, autores"). O card mostra o que existe. Se um dia
    `autores` passar a ser coletado, a linha aparece sozinha -- o código já
    a trata como opcional.
"""

from __future__ import annotations

import html as _html
import re
import unicodedata
from typing import Any

# ─────────────────────────────────────────────────────── os quatro temas
#
# Cada tema é um conjunto fechado: cor principal, cor de apoio, fundo dos
# cartões e borda. As cores vieram da diretriz; o fundo e a borda eu derivei
# para manter contraste de texto legível (o cinza sobre fundo colorido é o
# erro mais comum em diagramação editorial).

# ── A TIPOGRAFIA É O QUE TIRA A CARA DE IA ───────────────── (04/10/2026)
#
#   A primeira versão desta diagramação tinha os três defeitos que eu
#   mesmo listei no manual `conferir-o-visual` como "cheiro de feito por
#   IA" -- e não percebi porque descrevi o resultado em vez de olhá-lo:
#
#     1. emoji como ícone (⏱ no tempo de leitura, ⚖ na advertência)
#     2. tudo em card arredondado com fundo colorido, três empilhados
#     3. tag em pílula colorida -- "badge soup"
#     4. fonte sans no corpo de um artigo científico
#
#   O item 4 é o mais determinante. Revista científica e jornal sério usam
#   SERIFA no corpo: Nature, NEJM, The Economist, Pesquisa FAPESP. Sans no
#   corpo de texto longo é a assinatura do documento gerado automaticamente.
#   A sans fica só onde é rótulo: antetítulo, metadados, numeração.
#
#   Em vez de caixa colorida, régua fina (`border-top` de 1px) e versalete
#   espaçado. Isso é gramática editorial de verdade, e custa menos bytes.
#
#   TINTA não é preto: #1A1A18 tem um toque quente. Preto puro sobre branco
#   puro é o par que mais denuncia "padrão não escolhido".

SERIFA = ("Charter,'Bitstream Charter','Iowan Old Style',Georgia,"
          "'Times New Roman',serif")
SANS = ("-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,"
        "'Helvetica Neue',Arial,sans-serif")

TEMAS: dict[str, dict[str, str]] = {
    "molecular": {
        "nome": "Molecular",
        "principal": "#0D5C43",   # verde esmeralda
        "apoio": "#0891A5",       # ciano
        "fundo": "#F0F9F6",
        "borda": "#CDE9E0",
        "selo_texto": "#FFFFFF",
        "tinta": "#1A1A18",       # quase preto, quente
        "sutil": "#6B7280",       # apoio de texto
        "regua": "#D9DEDB",       # régua fina
    },
    "clinico": {
        "nome": "Clínico",
        "principal": "#2A7B62",   # verde sálvia
        "apoio": "#C69214",       # âmbar
        "fundo": "#F6F8F5",
        "borda": "#DCE8DF",
        "selo_texto": "#FFFFFF",
        "tinta": "#1A1A18",
        "sutil": "#6B7280",
        "regua": "#DCE0DB",
    },
    "sereno": {
        "nome": "Sereno",
        "principal": "#2D3A54",   # índigo suave
        "apoio": "#5B8C7B",
        "fundo": "#E8F5F1",       # menta
        "borda": "#CFE5DD",
        "selo_texto": "#FFFFFF",
        "tinta": "#191B22",
        "sutil": "#697186",
        "regua": "#D6DCE4",
    },
    "institucional": {
        "nome": "Institucional",
        "principal": "#1E293B",   # grafite
        "apoio": "#B8860B",       # dourado
        "fundo": "#F5F6F8",
        "borda": "#DDE1E8",
        "selo_texto": "#FFFFFF",
        "tinta": "#17191C",
        "sutil": "#646B78",
        "regua": "#DADEE4",
    },
}

TEMA_PADRAO = "clinico"

# As palavras que decidem o tema. Comparadas SEM acento e em minúscula, por
# `_simples()` -- a lição do detector de modelo de imagem, que não achava
# "qwen2.5-vl" porque o arquivo real era "qwen_2.5_vl_7b". Marca escrita à
# mão nunca bate com texto real sem normalizar antes.
PALAVRAS: dict[str, tuple[str, ...]] = {
    "molecular": (
        "sistema endocanabinoide", "endocanabinoide", "receptor", "receptores",
        "cb1", "cb2", "farmacologia", "farmacocinetica", "farmacodinamica",
        "molecular", "molecula", "anandamida", "2-ag", "enzima", "agonista",
        "antagonista", "terpeno", "canabinoide", "via de sinalizacao",
    ),
    "clinico": (
        "dor cronica", "dor neuropatica", "ensaio clinico", "ensaios clinicos",
        "fitoterapia", "fitoterapico", "randomizado", "placebo", "coorte",
        "metanalise", "meta-analise", "revisao sistematica", "eficacia",
        "paciente", "pacientes", "tratamento", "epilepsia", "espasticidade",
        "nausea", "quimioterapia", "oncologia", "paliativo",
        # CULTIVO ENTRA AQUI, E NÃO É PREGUIÇA                 (04/10/2026)
        #   Com os quatro pilares editoriais, cultivo e botânica precisavam
        #   de tema. Em vez de inventar uma quinta paleta, mapeei para o
        #   `clinico`: verde sálvia com âmbar JÁ é a paleta botânica óbvia
        #   -- folha e extrato. Uma paleta nova seria mais código para o
        #   mesmo resultado visual.
        #   Sem estas marcas, "manejo de substrato" caía no tema padrão por
        #   acidente, não por decisão -- e acidente que acerta hoje erra
        #   amanhã, quando o padrão mudar.
        "cultivo", "cultivar", "plantio", "botanica", "botanico", "agronomia",
        "agronomico", "solo", "substrato", "nutricao mineral", "nutriente",
        "fotoperiodo", "estufa", "muda", "clone", "semente", "colheita",
        "secagem", "cura da flor", "genetica", "fenotipo", "quimiotipo",
        "indoor", "outdoor", "irrigacao", "praga", "manejo", "poda",
        "horticultura", "fitotecnia", "ambiente controlado",
    ),
    "sereno": (
        "ansiedade", "sono", "insonia", "estresse", "neuropsiquiatria",
        "depressao", "transtorno", "humor", "panico", "tept", "autismo",
        "cognicao", "bem-estar", "saude mental", "psiquiatria",
    ),
    "institucional": (
        "anvisa", "rdc", "regulacao", "regulamentacao", "legislacao", "lei",
        "norma", "resolucao", "portaria", "conselho federal", "cfm",
        "registro sanitario", "importacao", "prescricao", "politica publica",
        "judicializacao", "habeas corpus", "marco regulatorio",
        # Faltavam, e são os termos que o Fred usa nos títulos do pilar 4.
        "stj", "stf", "salvo-conduto", "salvo conduto", "jurisprudencia",
        "acordao", "turma", "liminar", "direito", "lei 11.343", "11343",
        "resolucao", "decreto", "descriminalizacao",
        # HISTÓRIA E CULTURA TAMBÉM VÊM PARA CÁ                (04/10/2026)
        #   Grafite com dourado é paleta de arquivo e documento -- combina
        #   com manuscrito e imprensa antiga melhor do que o verde clínico.
        #   Sem estas marcas, um artigo sobre o proibicionismo sairia na
        #   paleta de ensaio clínico, que contradiz o próprio assunto.
        "historia", "historico", "cultura", "cultural", "sociedade",
        "antropologia", "sociologia", "etnobotanica", "etnografia",
        "proibicionismo", "proibicion", "estigma", "politica de drogas",
        "guerra as drogas", "colonial", "imprensa", "movimento social",
        "ativismo", "ritual", "tradicao", "usos tradicionais",
    ),
}


def _simples(texto: Any) -> str:
    """Minúscula, sem acento, espaços colapsados. Base das comparações."""
    t = str(texto or "")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t.lower()).strip()


def escolher_tema(*textos: Any) -> str:
    """Devolve a chave do tema. Nunca estoura, nunca devolve chave inválida.

    Conta quantas marcas de cada tema aparecem, e a expressão de várias
    palavras ("dor cronica") pesa 2 -- ela é mais específica que "receptor"
    solto e deve ganhar o empate.
    """
    alvo = " ".join(_simples(t) for t in textos if t)
    if not alvo:
        return TEMA_PADRAO
    pontos: dict[str, int] = {}
    for chave, marcas in PALAVRAS.items():
        total = 0
        for m in marcas:
            if m in alvo:
                total += 2 if " " in m or "-" in m else 1
        pontos[chave] = total
    melhor = max(pontos, key=lambda k: pontos[k])
    return melhor if pontos[melhor] > 0 else TEMA_PADRAO


# ───────────────────────────────────────────── markdown -> html, escapado

def _inline(texto: str) -> str:
    """Negrito, itálico e link de markdown. TUDO escapado antes.

    A ordem importa: escapa primeiro, aplica marcação depois. Invertido,
    um `<script>` no texto do modelo viraria tag de verdade.
    """
    s = _html.escape(str(texto or ""), quote=False)
    # [texto](url) -- só http/https, para não aceitar javascript:
    def _link(m: re.Match) -> str:
        rotulo, destino = m.group(1), m.group(2)
        if not re.match(r"^https?://", destino, re.I):
            return rotulo
        return ('<a href="%s" rel="noopener nofollow" '
                'style="color:inherit;text-decoration:underline">%s</a>'
                % (_html.escape(destino, quote=True), rotulo))
    s = re.sub(r"\[([^\]]{1,200})\]\(([^)\s]{1,500})\)", _link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"`([^`]+?)`", r"<code>\1</code>", s)
    return s


def _corpo(markdown: str, t: dict[str, str], destaques_html: str = "") -> str:
    """Converte o markdown do artigo em blocos estilizados.

    `destaques_html` entra DEPOIS do primeiro parágrafo, como a diretriz
    pede. Se o artigo não tiver parágrafo nenhum (só títulos), ele entra no
    fim -- nunca é descartado em silêncio.
    """
    md = str(markdown or "").replace("\r\n", "\n")
    saida: list[str] = []
    paragrafo: list[str] = []
    lista_aberta = False
    ja_inseriu = not destaques_html
    primeiro_p_feito = False
    secao = [0]   # lista porque a função interna precisa escrever nele

    # CORPO EM SERIFA, 19px, MEDIDA DE 66 CARACTERES
    #   19px é maior que o padrão de 16 de propósito: artigo de 1.400
    #   palavras lido na tela pede corpo generoso. A medida (largura da
    #   linha) é controlada no invólucro, em 38em -- cerca de 66 caracteres,
    #   que é a faixa onde o olho não perde a linha ao voltar.
    estilo_p = ("margin:0 0 1.15em;font-family:%s;font-size:19px;"
                "line-height:1.68;color:%s") % (SERIFA, t["tinta"])

    # LEDE: o primeiro parágrafo é maior e sem margem de recuo.
    #   Gramática de revista: o leitor entra pelo texto, não por um card.
    estilo_lede = ("margin:0 0 1.3em;font-family:%s;font-size:22px;"
                   "line-height:1.5;color:%s;font-weight:400") % (
                       SERIFA, t["tinta"])

    # H2 com numeração sequencial em versalete. A régua acima dele separa
    # a seção sem desenhar caixa -- espaço em branco separa melhor que borda.
    estilo_h2 = ("margin:2.6em 0 0.9em;padding-top:1.1em;"
                 "border-top:1px solid %s;font-family:%s;font-size:27px;"
                 "line-height:1.22;font-weight:600;letter-spacing:-0.015em;"
                 "color:%s") % (t["regua"], SERIFA, t["tinta"])
    estilo_num = ("display:block;margin-bottom:0.5em;font-family:%s;"
                  "font-size:11px;font-weight:700;letter-spacing:0.14em;"
                  "text-transform:uppercase;color:%s;"
                  "font-variant-numeric:tabular-nums") % (SANS, t["principal"])
    estilo_h3 = ("margin:1.9em 0 0.5em;font-family:%s;font-size:14px;"
                 "font-weight:700;letter-spacing:0.08em;"
                 "text-transform:uppercase;color:%s") % (SANS, t["sutil"])
    estilo_ul = ("margin:0 0 1.3em;padding-left:1.1em;font-family:%s;"
                 "font-size:19px;line-height:1.62;color:%s") % (
                     SERIFA, t["tinta"])
    estilo_li = "margin:0 0 0.45em;padding-left:0.2em"
    # Citação sem fundo e sem borda arredondada: só régua fina à esquerda,
    # corpo maior e itálico. É como jornal faz.
    estilo_quote = ("margin:1.8em 0;padding:0 0 0 1.4em;"
                    "border-left:2px solid %s;font-family:%s;font-size:21px;"
                    "line-height:1.5;font-style:italic;color:%s"
                    % (t["principal"], SERIFA, t["tinta"]))

    def fechar_lista() -> None:
        nonlocal lista_aberta
        if lista_aberta:
            saida.append("</ul>")
            lista_aberta = False

    def fechar_paragrafo() -> None:
        nonlocal paragrafo, ja_inseriu, primeiro_p_feito
        if not paragrafo:
            return
        estilo = estilo_p if primeiro_p_feito else estilo_lede
        saida.append('<p style="%s">%s</p>'
                     % (estilo, _inline(" ".join(paragrafo))))
        paragrafo = []
        primeiro_p_feito = True
        if not ja_inseriu:
            saida.append(destaques_html)
            ja_inseriu = True

    for linha in md.split("\n"):
        linha = linha.strip()
        if not linha:
            fechar_paragrafo()
            continue
        cab = re.match(r"^(#{1,6})\s+(.+)$", linha)
        if cab:
            fechar_paragrafo()
            fechar_lista()
            nivel = len(cab.group(1))
            # O título de nível 1 do artigo não vira <h1>: o título do post
            # já é o h1 da página no WordPress. Dois h1 estragam a estrutura
            # e a leitura por leitor de tela.
            if nivel <= 2:
                # A numeração vai DENTRO do h2, como <span>, porque não há
                # como usar contador CSS nem ::before com estilo inline --
                # o kses do WordPress remove <style>. Ver o cabeçalho.
                # SEM A PALAVRA "SEÇÃO"                        (04/10/2026)
                #   Era `Seção 01`. "Seção" dá ar de apostila e manual
                #   técnico; o número sozinho é gramática de ensaio.
                #
                #   aria-hidden NÃO É DETALHE: numeração decorativa sem ele
                #   faz o leitor de tela anunciar "zero um" antes de cada
                #   título, o que atrapalha quem navega pela lista de
                #   cabeçalhos. O número é pista visual de ritmo, não
                #   conteúdo -- então é escondido da tecnologia assistiva e
                #   o título é lido limpo.
                secao[0] += 1
                saida.append('<h2 style="%s">'
                             '<span style="%s" aria-hidden="true">%02d</span>'
                             '%s</h2>'
                             % (estilo_h2, estilo_num, secao[0],
                                _inline(cab.group(2))))
            else:
                saida.append('<h3 style="%s">%s</h3>'
                             % (estilo_h3, _inline(cab.group(2))))
            continue
        if re.match(r"^>\s?", linha):
            fechar_paragrafo()
            fechar_lista()
            saida.append('<blockquote style="%s">%s</blockquote>'
                         % (estilo_quote, _inline(re.sub(r"^>\s?", "", linha))))
            continue
        if re.match(r"^([-*+]|\d+\.)\s+", linha):
            fechar_paragrafo()
            if not lista_aberta:
                saida.append('<ul style="%s">' % estilo_ul)
                lista_aberta = True
            item = re.sub(r"^([-*+]|\d+\.)\s+", "", linha)
            saida.append('<li style="%s">%s</li>' % (estilo_li, _inline(item)))
            continue
        fechar_lista()
        paragrafo.append(linha)

    fechar_paragrafo()
    fechar_lista()
    if not ja_inseriu:
        # Artigo sem parágrafo algum. O cartão vai para o fim, visível.
        saida.append(destaques_html)
    _ = primeiro_p_feito
    return "".join(saida)


# ───────────────────────────────────────────────────────── os componentes

def _minutos(artigo: dict[str, Any]) -> int:
    """Tempo de leitura. 200 palavras por minuto, mínimo 1."""
    try:
        palavras = int(artigo.get("palavras") or 0)
    except (TypeError, ValueError):
        palavras = 0
    if palavras <= 0:
        palavras = len(_simples(artigo.get("markdown")).split())
    return max(1, round(palavras / 200)) if palavras else 1


def _cabecalho(artigo: dict[str, Any], t: dict[str, str]) -> str:
    """Antetítulo e metadados. Régua fina, versalete, zero caixa.

    O SELO NÃO É MAIS UMA PÍLULA COLORIDA           (04/10/2026)
        Era um retângulo arredondado com fundo da cor do tema, dentro de
        outro card arredondado, com um emoji de relógio ao lado do tempo de
        leitura. Três sinais de template numa área de 4 cm de altura.

        Agora: uma linha de versalete espaçado em cima, régua de 1px, e os
        metadados em sans pequena separados por ponto médio. É o cabeçalho
        de revista científica -- e também é o que sobrevive ao kses.
    """
    tags = [str(x).strip() for x in (artigo.get("tags") or []) if str(x).strip()]
    # Tags viram uma linha de texto, não pílulas. Ponto médio separa.
    linha_tags = " &middot; ".join(
        _html.escape(x, quote=False) for x in tags[:6])

    n_fontes = len(artigo.get("fontes") or [])
    meta = "%d min de leitura &nbsp;&middot;&nbsp; %d fonte%s verificada%s" % (
        _minutos(artigo), n_fontes, "" if n_fontes == 1 else "s",
        "" if n_fontes == 1 else "s")

    return (
        '<div style="margin:0 0 2.6em">'
        # antetítulo
        '<div style="font-family:%s;font-size:11px;font-weight:700;'
        'letter-spacing:0.18em;text-transform:uppercase;color:%s">'
        'Projeto Soul &nbsp;&middot;&nbsp; Hub de Ci&ecirc;ncia e '
        'Educa&ccedil;&atilde;o</div>'
        # régua dupla: uma grossa curta na cor do tema, uma fina completa.
        # Detalhe pequeno e deliberado -- é o que diferencia composto de
        # gerado.
        '<div style="margin:0.85em 0 0;height:3px;width:48px;background:%s"></div>'
        '<div style="margin:0;height:1px;background:%s"></div>'
        # metadados
        '<div style="margin-top:0.85em;font-family:%s;font-size:12.5px;'
        'letter-spacing:0.02em;color:%s;font-variant-numeric:tabular-nums">'
        '%s</div>'
        '%s'
        '</div>'
    ) % (
        SANS, t["sutil"],
        t["principal"],
        t["regua"],
        SANS, t["sutil"], meta,
        ('<div style="margin-top:0.35em;font-family:%s;font-size:12px;'
         'letter-spacing:0.07em;text-transform:uppercase;color:%s">%s</div>'
         % (SANS, t["principal"], linha_tags)) if linha_tags else "",
    )


def _destaques(artigo: dict[str, Any], t: dict[str, str]) -> str:
    """Cartão "Destaques da Evidência". Sai vazio se não houver resumo.

    Cartão com título e sem conteúdo é pior que cartão nenhum: ocupa espaço
    e sugere que algo não carregou.
    """
    # ── DESTAQUE É EVIDÊNCIA, NÃO RESUMO ────────────────── (13/12/2026)
    #   O cartão mostrava o resumo das redes, que repetia a abertura e a
    #   seção seguinte ("dificulta o acesso e gera judicialização" três
    #   vezes na mesma página). Agora ele traz até duas frases do próprio
    #   artigo que tenham número e citação [n] -- já conferidas pelo
    #   auditor. Sem frase assim, o cartão não aparece.
    md = re.split(r"(?im)^\s*#{1,6}\s*(refer[eê]ncias?\s+verificadas?|fontes\s+consultadas)\s*$",
                  str(artigo.get("markdown") or ""))[0]
    escolhidas = []
    for par in re.split(r"\n\s*\n", md):
        if par.strip().startswith(("#", "*Reda")):
            continue
        for fr in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])", par.strip()):
            numeros = [n for n in re.findall(r"(?<![\[\d])\d[\d.,]*", re.sub(r"\[\d{1,3}\]", "", fr))
                       if not re.fullmatch(r"(19|20)\d\d", n)]
            if numeros and re.search(r"\[\d{1,3}\]", fr) and len(fr) <= 260:
                escolhidas.append(fr.strip())
            if len(escolhidas) == 2:
                break
        if len(escolhidas) == 2:
            break
    if not escolhidas:
        return ""
    resumo = " ".join(escolhidas)
    # SEM CAIXA. Fundo levíssimo do tema, régua grossa só à esquerda, e o
    # texto em serifa como o corpo -- é um aparte do artigo, não um widget.
    return (
        '<div style="margin:2em 0 2.2em;padding:0.1em 0 0.1em 1.5em;'
        'border-left:3px solid %s">'
        '<div style="margin:0 0 0.55em;font-family:%s;font-size:11px;'
        'font-weight:700;letter-spacing:0.16em;text-transform:uppercase;'
        'color:%s">Destaques da evid&ecirc;ncia</div>'
        '<div style="font-family:%s;font-size:20px;line-height:1.52;'
        'color:%s">%s</div>'
        '</div>'
    ) % (t["principal"], SANS, t["principal"], SERIFA, t["tinta"],
         _inline(resumo))


def _advertencia(t: dict[str, str]) -> str:
    """Transparência científica. Texto FIXO no código, nunca gerado por LLM.

    É o trecho de maior risco jurídico da página. Se viesse do modelo, uma
    alucinação poderia transformar o aviso em promessa de cura -- dentro do
    próprio cartão que existe para negar isso.
    """
    # Sem borda tracejada, sem emoji de balança. Fundo neutro muito claro,
    # cantos retos, texto em sans menor -- lê-se como nota de rodapé
    # institucional, que é o que é. A borda tracejada dizia "aviso de
    # formulário"; o emoji dizia "feito por IA".
    return (
        '<div style="margin:3em 0 2.4em;padding:1.5em 1.6em;background:'
        + t["fundo"] + ';border-top:1px solid ' + t["regua"]
        + ';border-bottom:1px solid ' + t["regua"] + '">'
        '<div style="margin:0 0 0.7em;font-family:' + SANS + ';font-size:11px;'
        'font-weight:700;letter-spacing:0.16em;text-transform:uppercase;'
        'color:' + t["sutil"] + '">Transpar&ecirc;ncia cient&iacute;fica '
        'e conformidade</div>'
        '<p style="margin:0 0 0.65em;font-family:' + SANS + ';font-size:15px;'
        'line-height:1.6;color:' + t["tinta"] + '">Este conte&uacute;do tem '
        'finalidade <strong>exclusivamente educativa e informativa</strong>. '
        'N&atilde;o constitui prescri&ccedil;&atilde;o, '
        'indica&ccedil;&atilde;o terap&ecirc;utica, '
        'recomenda&ccedil;&atilde;o de dose ou promessa de cura, e '
        'n&atilde;o substitui a avalia&ccedil;&atilde;o de um profissional '
        'de sa&uacute;de habilitado.</p>'
        '<p style="margin:0;font-family:' + SANS + ';font-size:15px;'
        'line-height:1.6;color:' + t["sutil"] + '">Produtos derivados de '
        'Cannabis no Brasil seguem as normas da <strong>ANVISA</strong> e '
        'dependem de prescri&ccedil;&atilde;o m&eacute;dica. As '
        'evid&ecirc;ncias citadas descrevem resultados de pesquisa em '
        'popula&ccedil;&otilde;es estudadas e <strong>n&atilde;o se '
        'transferem automaticamente a casos individuais</strong>.</p>'
        '</div>'
    )


def _fontes(artigo: dict[str, Any], t: dict[str, str]) -> str:
    """Cards de referência. Só campos que existem de verdade.

    Ver o cabeçalho deste arquivo: `autores` não é coletado pelo
    soul_wordpress.py. A linha só aparece se a chave existir -- não há
    texto de preenchimento no lugar dela.
    """
    fontes = [f for f in (artigo.get("fontes") or []) if isinstance(f, dict)]
    if not fontes:
        return ""
    cards = []
    for i, f in enumerate(fontes, 1):
        url = str(f.get("url") or "").strip()
        titulo = str(f.get("titulo") or "Refer&ecirc;ncia sem t&iacute;tulo")
        meta = []
        if f.get("periodico"):
            meta.append(_html.escape(str(f["periodico"]), quote=False))
        if f.get("autores"):   # opcional: hoje nunca vem preenchido
            meta.append(_html.escape(str(f["autores"]), quote=False))
        meta.append(_html.escape(str(f.get("ano") or "s.d."), quote=False))
        if f.get("pmid"):
            meta.append("PMID " + _html.escape(str(f["pmid"]), quote=False))
        if f.get("fonte"):
            meta.append(_html.escape(str(f["fonte"]), quote=False))

        rotulo = _html.escape(titulo, quote=False)
        if re.match(r"^https?://", url, re.I):
            link = ('<a href="%s" rel="noopener nofollow" target="_blank" '
                    'style="color:%s;text-decoration:none;font-weight:600">'
                    '%s</a>' % (_html.escape(url, quote=True),
                                t["principal"], rotulo))
            ver = ('<div style="margin-top:0.6em"><a href="%s" '
                   'rel="noopener nofollow" target="_blank" '
                   'style="font-size:0.8125rem;font-weight:600;color:%s;'
                   'text-decoration:underline">Ver publica&ccedil;&atilde;o '
                   'original &rarr;</a></div>'
                   % (_html.escape(url, quote=True), t["apoio"]))
        else:
            # Sem URL válida não há link. Nada de href="#" fingindo fonte.
            link = ('<span style="color:%s;font-weight:600">%s</span>'
                    % (t["principal"], rotulo))
            ver = ""

        # RECUO PENDENTE, NÃO CARD                           (04/10/2026)
        #   Eram 13 retângulos arredondados empilhados -- a página virava
        #   uma lista de widgets. Bibliografia de publicação séria usa
        #   numeração fora da margem e régua fina entre itens. O número
        #   em tabular-nums alinha na vertical, que é o detalhe que faz
        #   parecer composto e não gerado.
        cards.append(
            '<li style="margin:0;padding:0.95em 0 0.95em 2.6em;'
            'position:relative;border-top:1px solid %s;list-style:none">'
            '<span style="position:absolute;left:0;top:0.95em;font-family:%s;'
            'font-size:12px;font-weight:700;color:%s;'
            'font-variant-numeric:tabular-nums">%02d</span>'
            '<span style="font-family:%s;font-size:17px;line-height:1.4;'
            'color:%s">%s</span>'
            '<div style="margin-top:0.35em;font-family:%s;font-size:12.5px;'
            'letter-spacing:0.01em;color:%s">%s</div>%s</li>'
            % (t["regua"], SANS, t["principal"], i,
               SERIFA, t["tinta"], link,
               SANS, t["sutil"], " &middot; ".join(meta), ver))

    return (
        '<h2 style="margin:3em 0 0.4em;padding-top:1.1em;'
        'border-top:1px solid %s;font-family:%s;font-size:27px;'
        'font-weight:600;letter-spacing:-0.015em;color:%s">'
        'Fontes e refer&ecirc;ncias verificadas</h2>'
        '<p style="margin:0 0 0.6em;font-family:%s;font-size:14px;'
        'line-height:1.55;color:%s">As refer&ecirc;ncias abaixo s&atilde;o '
        'anexadas pelo sistema a partir das bases consultadas, e n&atilde;o '
        'pelo texto gerado &mdash; por isso n&atilde;o h&aacute; como '
        'aparecer aqui um estudo que n&atilde;o exista.</p>'
        '<ul style="margin:0;padding:0">%s</ul>'
    ) % (t["regua"], SERIFA, t["tinta"], SANS, t["sutil"], "".join(cards))


# ────────────────────────────────────────────────────────────── a função

def diagramar_artigo(artigo: dict[str, Any]) -> str:
    """Markdown do artigo -> HTML editorial para o WordPress.

    Nunca estoura: se algo der errado na diagramação, devolve o HTML simples
    que o soul_wordpress.py já produzia. Perder a formatação é contratempo;
    perder o artigo pronto, depois de consultar PubMed e gastar o motor, é
    prejuízo.
    """
    try:
        if not isinstance(artigo, dict):
            return ""
        chave = escolher_tema(artigo.get("tema"),
                              artigo.get("titulo"),
                              " ".join(str(x) for x in (artigo.get("tags") or [])),
                              artigo.get("resumo"))
        t = TEMAS.get(chave, TEMAS[TEMA_PADRAO])

        md = str(artigo.get("markdown") or "")
        # As referências já vêm no fim do markdown (o gerar_artigo anexa a
        # seção "## Referências verificadas"). Aqui elas são cortadas: os
        # cards de fonte as reapresentam com muito mais informação, e manter
        # as duas listas deixaria a mesma referência duas vezes na página.
        md = re.split(
            r"(?im)^\s*#{1,6}\s*(refer[eê]ncias?\s+verificadas?|fontes\s+consultadas)\s*$",
            md)[0]

        corpo = _corpo(md, t, _destaques(artigo, t))

        # MEDIDA DE LINHA, NÃO LARGURA DE TELA
        #   38em em serifa de 19px dá ~66 caracteres por linha, a faixa em
        #   que o olho não perde o começo da próxima. 760px fixos davam
        #   linha longa demais e o texto cansava sem o leitor saber por quê.
        #   Em em, a medida acompanha o corpo se um dia ele mudar.
        return (
            '<div style="max-width:38em;margin:0 auto;font-family:%s;'
            'color:%s;-webkit-font-smoothing:antialiased;'
            'text-rendering:optimizeLegibility">' % (SERIFA, t["tinta"])
            + _cabecalho(artigo, t)
            + corpo
            + _advertencia(t)
            + _fontes(artigo, t)
            + '</div>'
        )
    except Exception:
        # Degrada para o conversor original, por importação tardia -- o
        # soul_wordpress.py importa ESTE módulo, e importar de volta no topo
        # criaria ciclo de importação.
        try:
            import soul_wordpress
            return (soul_wordpress._markdown_html(artigo.get("markdown") or "")
                    if isinstance(artigo, dict) else "")
        except Exception:
            return ""
