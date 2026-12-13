"""REDATOR ANTIALUCINAÇÃO DO PROJETO SOUL — Extrator → Redator → Auditor
Venure · venure.com.br                                            (30/11/2026)

POR QUE ESTE ARQUIVO EXISTE

    O escritor em etapas (soul_wordpress) escrevia seções de 350-550 palavras
    lendo RESUMOS e, depois, cortava as frases suspeitas. Duas falhas de origem:
      1. o tamanho era fixo, então faltando evidência o modelo enchia linguiça;
      2. se algo falhava, caía num gerador de uma chamada só, sem conferência,
         "para nunca deixar o Fred sem artigo". O pedido do Fred é o oposto:
         "ele não pode alucinar em hipótese alguma". Sem evidência, sem artigo.

O FLUXO (plano do Fred, 26/11/2026)

    1. TEXTO COMPLETO   Europe PMC (acervo aberto do PubMed Central) pelo PMID
                        ou DOI. Sem texto completo, usa o resumo e o tamanho
                        do artigo encolhe junto.
    2. EXTRATOR         temperatura 0. Cada fato vem com o TRECHO LITERAL da
                        fonte. Quem confere é o código, não a IA: o trecho tem
                        de existir na fonte e todo número do fato tem de estar
                        no trecho. Fato que falha é descartado.
    3. SUFICIÊNCIA      menos de 6 fatos ou menos de 2 resultados: não escreve.
    4. REDATOR          só com os fatos; cita {T3} logo antes do ponto final;
                        limite de palavras calculado pela evidência.
    5. AUDITOR          código + IA (temperatura 0). Erro crítico volta ao
                        Redator até 2 vezes; se persistir, o artigo sai como
                        rascunho MARCADO, com o relatório no topo.

    Glossário técnico e base legal ficam em soul_config/ (JSON conferido à mão,
    com data). Norma fora da base legal não pode ser citada.
"""
from __future__ import annotations

import html as _html
import inspect
import json
import re
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable

VERSAO = "1.0 (30/11/2026)"
PASTA_CONFIG = Path(__file__).resolve().parent / "soul_config"
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
MAX_FONTES_EXTRACAO = 8          # fontes científicas lidas pelo Extrator
TAM_PEDACO = 9000                # caracteres por chamada ao Extrator
MAX_PEDACOS = 2                  # pedaços por fonte (resumo + resultados/discussão)
MIN_FATOS, MIN_RESULTADOS, TETO_PALAVRAS = 6, 2, 1600
MAX_CORRECOES = 2


# ── utilidades ────────────────────────────────────────────────────────────
def _cfg(nome: str) -> dict:
    return json.loads((PASTA_CONFIG / nome).read_text(encoding="utf-8"))


def normalizar(t: Any) -> str:
    t = unicodedata.normalize("NFKD", str(t or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace(" ", " ").replace("\xa0", " ")
    t = re.sub(r"[‐-―]", "-", t)
    t = re.sub(r"[“”«»]", '"', t)
    t = re.sub(r"[‘’]", "'", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def numeros(texto: str) -> set[float]:
    saida = set()
    limpo = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", texto or "")
    for m in re.finditer(r"\d[\d.,\s]*\d|\d", limpo):
        v = _converter(m.group(0).strip().replace(" ", ""))
        if v is not None:
            saida.add(v)
    return saida


def _converter(b: str):
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", b):
        return float(b.replace(".", "").replace(",", "."))
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", b):
        return float(b.replace(",", ""))
    if re.fullmatch(r"\d+,\d+", b):
        return float(b.replace(",", "."))
    if re.fullmatch(r"\d+(\.\d+)?", b):
        return float(b)
    return None


# ══════════════════════════════════════════════════════════════════════
# UM NEWLINE CRU DERRUBAVA O ARTIGO PRONTO             (01/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   `json.loads` roda em modo estrito e RECUSA caractere de controle
#   dentro de string. O redator devolve o artigo inteiro dentro de
#   {"markdown":"..."}, e um modelo que escreve 600 palavras de
#   markdown às vezes emite a quebra de linha crua em vez de \n.
#
#   Quando isso acontecia:
#       json.decoder.JSONDecodeError: Invalid control character
#   e o `redigir` levantava a exceção DEPOIS de a extração já ter sido
#   paga e o texto já estar escrito. O artigo ia inteiro para o ralo, e
#   na tela do Fred isso aparecia como "tentei criar e não fez" — sem
#   nada no diário explicando, porque o diário nem chegava a ser
#   escrito.
#
#   Aconteceu de verdade no teste de hoje, no tema do sono, com 68
#   fatos já conferidos.
#
#   O `soul_wordpress._json_from_text` já usava `strict=False` desde
#   sempre. Esta função, que é a que importa mais, não — inconsistência
#   minha entre dois arquivos que fazem a mesma coisa.
#
#   Três tentativas, da mais confiável para a mais tolerante:
#     1. bloco cercado por ```json
#     2. raw_decode a partir da primeira chave (pega o objeto e ignora
#        o que vier depois, como "Espero que ajude!")
#     3. a fatia da primeira à última chave
#   Todas com strict=False.
def _json(texto: str) -> dict:
    bruto = str(texto or "")
    dec = json.JSONDecoder(strict=False)

    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", bruto, re.S)
    if m:
        try:
            return dec.decode(m.group(1))
        except json.JSONDecodeError:
            pass

    i = bruto.find("{")
    if i >= 0:
        try:
            return dec.raw_decode(bruto[i:])[0]
        except json.JSONDecodeError:
            pass
        j = bruto.rfind("}")
        if j > i:
            return dec.decode(bruto[i:j + 1])

    # Sem chave nenhuma: deixa estourar com a mensagem do json, que é
    # mais informativa do que um erro meu inventado aqui.
    return dec.decode(bruto)


def _chamar(llm: Callable, sistema: str, usuario: str, temperatura: float) -> str:
    msgs = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
    try:
        if "temperatura" in inspect.signature(llm).parameters:
            return llm(msgs, temperatura=temperatura) or ""
    except (TypeError, ValueError):
        pass
    return llm(msgs) or ""


def _diario(titulo: str, texto: str, tipo: str = "ok") -> None:
    try:
        import soul_diario
        soul_diario.anotar(titulo, texto, tipo)
    except Exception:
        pass


def _eh_juridica(f: dict) -> bool:
    return bool(f.get("vigencia")) or f.get("fonte") == "ANVISA"


def contar_palavras(md: str) -> int:
    t = re.sub(r"\{[^}]*\}|\[[^\]]*\]|[#*_>`-]", " ", md or "")
    return len(re.findall(r"\w+", t))


# ── 1. TEXTO COMPLETO ─────────────────────────────────────────────────────
def _get(url: str, timeout: int = 90) -> bytes:
    # (30/11) o fullTextXML do Europe PMC leva 25-40 s por artigo; 40 s cortava o download
    req = urllib.request.Request(url, headers={"User-Agent": "ProjetoSoul/1.0 (venure.com.br)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _doi(f: dict) -> str:
    for campo in ("doi", "url"):
        m = re.search(r"10\.\d{4,9}/[^\s\"<>]+", str(f.get(campo) or ""))
        if m:
            return m.group(0).rstrip(".")
    return ""


def texto_completo(f: dict) -> str:
    """Resumo + Resultados + Discussão + Conclusão do artigo de acesso aberto.
    Devolve "" se não houver texto completo aberto."""
    try:
        if f.get("pmid"):
            q = "EXT_ID:%s AND SRC:MED" % f["pmid"]
        elif _doi(f):
            q = 'DOI:"%s"' % _doi(f)
        else:
            return ""
        dados = json.loads(_get(EPMC + "/search?" + urllib.parse.urlencode(
            {"query": q, "format": "json", "resultType": "lite"})))
        itens = dados.get("resultList", {}).get("result", [])
        pmcid = next((i.get("pmcid") for i in itens if i.get("pmcid") and i.get("isOpenAccess") == "Y"), None)
        if not pmcid:
            return ""
        raiz = ET.fromstring(_get("%s/%s/fullTextXML" % (EPMC, pmcid)))
    except Exception:
        return ""
    partes = []
    resumo = raiz.find(".//abstract")
    if resumo is not None:
        partes.append("ABSTRACT: " + " ".join(resumo.itertext()))
    for sec in raiz.iter("sec"):
        tit = " ".join((sec.find("title").itertext() if sec.find("title") is not None else []))
        if re.search(r"result|discuss|conclu|finding", tit, re.I):
            partes.append(tit.upper() + ": " + " ".join(sec.itertext()))
    texto = re.sub(r"\s+", " ", " ".join(partes)).strip()
    return texto if len(texto) > 2500 else ""


def preparar(fontes: list[dict]) -> list[dict]:
    """Escolhe as fontes que o Extrator vai ler e anexa o texto completo."""
    cientificas = [f for f in fontes if not _eh_juridica(f)][:MAX_FONTES_EXTRACAO]
    juridicas = [f for f in fontes if _eh_juridica(f)]
    faltam = [f for f in cientificas if "texto_completo" not in f]
    if faltam:                                   # 4 downloads ao mesmo tempo
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as ex:
            for f, txt in zip(faltam, ex.map(texto_completo, faltam)):
                f["texto_completo"] = txt
    n_completo = sum(1 for f in cientificas if f["texto_completo"])
    _diario("Texto completo", "%d de %d fontes com texto completo aberto" % (n_completo, len(cientificas)), "ok")
    return cientificas + juridicas


def _pedacos(f: dict) -> list[str]:
    base = f.get("texto_completo") or ""
    if not base:
        base = " ".join(str(f.get(k) or "") for k in ("titulo", "resumo", "vigencia"))
    return [base[i:i + TAM_PEDACO] for i in range(0, len(base), TAM_PEDACO)][:MAX_PEDACOS]


# ── 2. EXTRATOR ───────────────────────────────────────────────────────────
SISTEMA_EXTRATOR = """Você é um extrator de fatos. Sua única tarefa é copiar fatos que ESTÃO no texto.
Regras absolutas:
- Não deduza, não complete, não generalize, não traga nada de fora do texto.
- "trecho_literal": cópia EXATA de uma frase ou parte de frase do texto (mesma língua, mesmas palavras), no máximo 60 palavras.
- "texto": o mesmo fato em português do Brasil, sem acrescentar nada, com os números idênticos ao trecho.
- "tipo": resultado, metodo, populacao, limitacao, contexto, aplicacao ou norma.
- "modelo": humano, animal, in_vitro, revisao ou outro. Se for animal ou célula, o "texto" diz isso ("Em camundongos, ...").
- Use o glossário; nunca traduza termo técnico ao pé da letra.
- Só fatos ligados ao TEMA. Se não houver, lista vazia.
- SEMPRE extraia, quando o texto trouxer, quantos estudos a revisão incluiu e quantos participantes foram avaliados — com o número no "texto" e no "trecho_literal". São os fatos que ancoram o tamanho da evidência, e sem eles o redator escreve "avaliou 34 estudos" sem ter um fato que sustente o 34, o que o auditor reprova com razão.
Responda SOMENTE JSON: {"fatos":[{"tipo":"","modelo":"","texto":"","trecho_literal":""}]}"""


def validar_fato(fato: Any, texto_norm: str) -> str | None:
    if not isinstance(fato, dict) or not fato.get("texto") or not fato.get("trecho_literal"):
        return "fato incompleto"
    trecho = normalizar(fato["trecho_literal"]).strip(" .;:")
    if len(trecho) < 15:
        return "trecho literal curto demais para conferir"
    if trecho not in texto_norm:
        return "trecho literal não existe na fonte (possível invenção)"
    falta = numeros(fato["texto"]) - numeros(fato["trecho_literal"])
    if falta:
        return "número(s) %s do fato não estão no trecho da fonte" % sorted(falta)
    return None


def extrair(tema: str, fontes_todas: list[dict], lidas: list[dict], llm: Callable, glossario: dict):
    termos = "\n".join("- %s = %s" % (t["en"], t["pt"]) for t in glossario["termos"])
    fatos, descartados = [], []
    for f in lidas:
        idx = fontes_todas.index(f) + 1            # número [n] usado no artigo
        for pedaco in _pedacos(f):
            pedido = ("TEMA: %s\n\nGLOSSÁRIO:\n%s\n\nFONTE [%d]: %s (%s)\nTEXTO:\n%s"
                      % (tema, termos, idx, f.get("titulo", ""), f.get("ano", ""), pedaco))
            try:
                candidatos = _json(_chamar(llm, SISTEMA_EXTRATOR, pedido, 0.0)).get("fatos", [])
            except Exception:
                descartados.append({"fonte": idx, "motivo": "Extrator não devolveu JSON válido"})
                continue
            alvo = normalizar(pedaco)
            for c in candidatos:
                motivo = validar_fato(c, alvo)
                if motivo:
                    descartados.append({"fonte": idx, "fato": str(c.get("texto", ""))[:140] if isinstance(c, dict) else "", "motivo": motivo})
                    continue
                fatos.append({"id": "T%d" % (len(fatos) + 1), "fonte": idx,
                              # O rótulo é normalizado AQUI, na entrada, para
                              # que todo o resto do sistema veja uma palavra
                              # só. Ver `tipo_do_fato`.
                              "tipo": tipo_do_fato(c),
                              "modelo": normalizar(str(c.get("modelo") or "outro")) or "outro",
                              "texto": c["texto"].strip(), "trecho_literal": c["trecho_literal"].strip()})
    _diario("Extrator", "%d fatos conferidos, %d descartados" % (len(fatos), len(descartados)),
            "ok" if fatos else "erro")
    return fatos, descartados


# ── O RÓTULO DO FATO NÃO PODE DEPENDER DE OBEDIÊNCIA ──── (01/12/2026)
#
#   O extrator pede `"tipo": resultado, metodo, populacao, ...` e o código
#   comparava com `== "resultado"`, exato.
#
#   Em 01/12, às 11h23, o Fred tentou gerar um artigo sobre THC e náusea.
#   O diário registrou: "9 fatos conferidos, 1 descartado" e, na linha
#   seguinte, "só 0 resultados conferidos (mínimo 2)". Nove fatos bons,
#   com trecho literal conferido na fonte, e o artigo recusado.
#
#   O motivo era só o rótulo. O modelo local escreve "Resultado",
#   "resultados", "achado", "RESULTADO" — nenhum é igual a "resultado".
#   Exigir que um modelo pequeno acerte a grafia exata de um enum é
#   construir uma trava que dispara sozinha.
#
#   Duas camadas agora: normalizo o que o modelo escreveu, e quando nem
#   assim dá para reconhecer, INFIRO pelo conteúdo — fato com número e
#   verbo de achado é resultado, tenha o modelo chamado do que chamar.
_SINONIMOS_TIPO = {
    "resultado": ("resultado", "resultados", "result", "results", "achado",
                  "achados", "finding", "findings", "desfecho", "desfechos",
                  "outcome", "outcomes", "eficacia", "efeito", "efeitos"),
    "metodo": ("metodo", "metodos", "method", "methods", "metodologia", "desenho"),
    "populacao": ("populacao", "populacoes", "population", "amostra", "participantes",
                  "pacientes", "sample"),
    "limitacao": ("limitacao", "limitacoes", "limitation", "limitations",
                  "limite", "limites", "vies", "viés"),
    "norma": ("norma", "normas", "regulacao", "regulamentacao", "legal", "lei"),
    "aplicacao": ("aplicacao", "aplicacoes", "application", "uso", "pratica",
                  "implicacao", "implicacoes"),
    "contexto": ("contexto", "context", "fundo", "background", "introducao"),
}
_DE_SINONIMO = {s: canonico
                for canonico, lista in _SINONIMOS_TIPO.items() for s in lista}

_VERBOS_DE_ACHADO = (
    "reduz", "reduziu", "aumentou", "aumenta", "caiu", "melhorou", "piorou",
    "associad", "foi observ", "apresentou", "demonstrou", "mostrou",
    "relatou", "relatara", "ocorreu", "houve", "resultou", "comparado",
    "versus", "em relacao ao placebo", "eficaz", "superior", "inferior",
)


def tipo_do_fato(fato: dict) -> str:
    """Rótulo canônico. Usa o que o modelo disse; se não der, lê o fato."""
    bruto = normalizar(str(fato.get("tipo") or "")).strip()
    if bruto in _DE_SINONIMO:
        return _DE_SINONIMO[bruto]
    # tolera "tipo: resultado principal", "resultado (humano)" etc.
    for sin, canonico in _DE_SINONIMO.items():
        if re.search(r"\b%s\b" % re.escape(sin), bruto):
            return canonico
    # Nem o rótulo nem sinônimo: decide pelo conteúdo. Número + verbo de
    # achado é resultado -- é o que um revisor humano diria olhando a frase.
    alvo = normalizar(str(fato.get("texto") or "") + " " +
                      str(fato.get("trecho_literal") or ""))
    tem_numero = bool(re.search(r"\d", alvo))
    tem_verbo = any(v in alvo for v in _VERBOS_DE_ACHADO)
    if tem_numero and tem_verbo:
        return "resultado"
    if any(p in alvo for p in ("limitac", "nao foi possivel", "amostra pequena",
                               "heterogeneidade", "vies")):
        return "limitacao"
    return "contexto"


# ══════════════════════════════════════════════════════════════════════
# O RIGOR É POR PILAR                                      (01/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   O QUE ESTAVA ERRADO
#       `MIN_RESULTADOS = 2` exigia dois resultados NUMÉRICOS para
#       escrever qualquer artigo. Isso é o padrão certo para um texto
#       de farmacologia -- e é impossível para dois dos quatro pilares
#       editoriais do Soul.
#
#       Um artigo sobre a construção do proibicionismo no Brasil não
#       tem desfecho numérico. Um artigo sobre a RDC 1.015/2026 não
#       tem braço de controle. Exigir desfecho numérico deles não é
#       rigor: é medir o pilar errado com a régua errada, e o efeito
#       prático foi deixar metade da pauta do Soul fora do ar.
#
#       O Fred viu isso como "a ferramenta não está dando". Estava
#       dando exatamente o que foi programada para dar.
#
#   O QUE VALE AGORA
#       Cada pilar é medido pelo que o rigor significa NELE:
#
#         clinico   2 resultados numéricos. É onde a invenção machuca
#                   o leitor -- foi um artigo clínico com pouca
#                   evidência que gerou "THC como psicodélico" e
#                   "abstinência com convulsões". Não baixa.
#         cultivo   1 resultado. Agronomia publica muito ensaio de
#                   campo pequeno; exigir dois fecha a pauta sem
#                   ganhar verdade.
#         juridico  nenhum resultado numérico, mas pelo menos uma
#                   norma citada com número e status. A régua do
#                   direito é a norma certa e vigente, não o número.
#         cultural  nenhum resultado numérico. A régua é fonte
#                   conferida: o piso de fatos (MIN_FATOS) continua,
#                   e cada fato já passou pelo trecho literal.
#
#   FAIL-CLOSED
#       Eixo desconhecido, vazio ou escrito errado cai em `clinico`,
#       o mais rigoroso. Errar para o lado de não escrever.
EXIGENCIA_POR_EIXO = {
    "clinico": 2,
    "cultivo": 1,
    "juridico": 0,
    "cultural": 0,
}


def minimo_de_resultados(eixo: str) -> int:
    return EXIGENCIA_POR_EIXO.get(
        normalizar(eixo).strip(), MIN_RESULTADOS)


def suficiente(fatos: list[dict], eixo: str = "clinico",
               base_legal_citada: int = 0) -> tuple[bool, str]:
    res = sum(1 for f in fatos if f["tipo"] == "resultado")
    minimo = minimo_de_resultados(eixo)
    if len(fatos) < MIN_FATOS:
        return False, "só %d fatos conferidos na fonte (mínimo %d)" % (len(fatos), MIN_FATOS)
    if res < minimo:
        return False, ("só %d resultados conferidos (mínimo %d para o pilar %s)"
                       % (res, minimo, normalizar(eixo).strip() or "clinico"))
    # No pilar jurídico a norma substitui o número -- mas só se existir.
    # Sem norma nenhuma, um texto "de direito" é opinião com aparência de
    # lei, que é pior do que não publicar.
    if normalizar(eixo).strip() == "juridico" and base_legal_citada < 1:
        return False, ("nenhuma norma disponível na base legal — um artigo "
                       "jurídico sem norma com número e status não é escrito")
    return True, ""


def limite_palavras(fatos: list[dict]) -> int:
    fortes = sum(1 for f in fatos if f["tipo"] in ("resultado", "aplicacao", "norma"))
    return min(TETO_PALAVRAS, fortes * 70 + (len(fatos) - fortes) * 35)


# ══════════════════════════════════════════════════════════════════════
# O ESPELHO VEM ANTES DO TEXTO                              (13/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   Ordem 3 da análise do redator Soul. O redator recebia trinta fatos e
#   decidia sozinho o que o texto ia defender, quantas seções abrir e
#   como fechar. Daí vinham as seções genéricas numeradas e o fecho
#   moral: sem plano, ele preenche um molde.
#
#   Agora uma chamada curta faz o plano (o "espelho") e o código confere:
#   no máximo 3 blocos, cada bloco só com fatos que existem, e as
#   afirmações proibidas que o código sabe de antemão. O redator recebe
#   o espelho + os fatos e não pode abrir seção fora dele.
#
#   Se o motor não devolver um espelho aproveitável, o código monta um
#   simples, agrupando os fatos pela fonte. O artigo nunca para aqui.
#
#   Custo: é UMA chamada a mais ao motor por artigo (temperatura 0,
#   resposta curta).
MAX_BLOCOS_ESPELHO = 3

SISTEMA_ESPELHO = """Você planeja um artigo do Projeto Soul ANTES de ele ser escrito. Não escreve o artigo.
Use SOMENTE os FATOS recebidos (ids T1, T2...). Não traga nada de fora.
- "pergunta_do_leitor": a dúvida real que um adulto leigo teria sobre o tema, em uma frase.
- "abertura": uma cena ou dúvida concreta para abrir o texto. Só pode vir da pergunta do leitor ou de uma situação descrita nos FATOS. Nunca invente pessoa, nome, caso ou lugar.
- "titulo_provisorio": até 70 caracteres, do tamanho da evidência. Se nenhum estudo for do Brasil, o título não fala do Brasil.
- "tese": o que o texto pode afirmar com firmeza, em uma frase, sustentada pelos fatos.
- "blocos": no máximo 3. Cada um com "titulo" (diz o assunto; sem número, sem 'Introdução' nem 'Conclusão'), "ideia" (uma frase) e "fatos" (lista de ids).
- "fechamento": o que o leitor leva — o que se sabe, com que firmeza, e o que falta saber. Sem lição de moral, sem recomendação a médicos.
- "permitidas": afirmações que os fatos sustentam, cada uma com os ids entre chaves.
- "proibidas": afirmações que seriam tentadoras mas os fatos NÃO sustentam (generalizar população, país, causa, eficácia).
- "limites": o que a evidência não cobre.
Mantenha a população exatamente como está nos fatos (ex.: se o fato diz "amigos e família", não troque por "pacientes"; se diz "uso médico e recreativo", não corte um dos dois).
Responda SOMENTE JSON: {"pergunta_do_leitor":"","abertura":"","titulo_provisorio":"","tese":"","blocos":[{"titulo":"","ideia":"","fatos":["T1"]}],"fechamento":"","permitidas":[],"proibidas":[],"limites":[]}"""

# Proibições que o código conhece e não dependem do motor lembrar.
PROIBIDAS_FIXAS = [
    "Recomendar conduta a médicos, à comunidade médica ou ao sistema de saúde.",
    "Dizer que uma RDC 'autoriza o uso'. A RDC define requisitos de fabricação, importação, "
    "comercialização e prescrição.",
    "Indicar dose ao leitor ou prometer cura.",
    "Trocar ou estreitar a população dos fatos (ex.: 'amigos e família' virar 'pacientes').",
]


def _espelho_de_reserva(tema: str, fatos: list[dict]) -> dict:
    """Plano mínimo feito pelo código: um bloco por fonte, as 3 com mais fatos."""
    por_fonte: dict = {}
    for f in fatos:
        por_fonte.setdefault(f["fonte"], []).append(f["id"])
    maiores = sorted(por_fonte.items(), key=lambda x: -len(x[1]))[:MAX_BLOCOS_ESPELHO]
    return {"pergunta_do_leitor": tema, "abertura": tema, "titulo_provisorio": tema[:70],
            "tese": "", "fechamento": "",
            "blocos": [{"titulo": "", "ideia": "", "fatos": ids} for _, ids in maiores],
            "permitidas": [], "proibidas": [], "limites": [], "origem": "codigo"}


def validar_espelho(esp: Any, fatos: list[dict], tem_brasil: bool = True) -> dict:
    """O código confere o plano: ids que existem, até 3 blocos, proibições fixas."""
    validos = {f["id"] for f in fatos}
    if not isinstance(esp, dict):
        raise ValueError("espelho não é JSON de objeto")
    blocos = []
    for b in (esp.get("blocos") or [])[:MAX_BLOCOS_ESPELHO]:
        if not isinstance(b, dict):
            continue
        ids = [str(i).strip().strip("{}") for i in (b.get("fatos") or [])]
        ids = [("T" + i) if re.fullmatch(r"\d+", i) else i for i in ids]
        ids = [i for i in ids if i in validos]
        if not ids:
            continue
        titulo = re.sub(r"^\s*\d+[.)]\s*", "", str(b.get("titulo") or "")).strip()
        blocos.append({"titulo": titulo[:90], "ideia": str(b.get("ideia") or "")[:300], "fatos": ids})
    if not blocos:
        raise ValueError("espelho sem nenhum bloco com fato válido")

    def lista(chave):
        return [str(x)[:300] for x in (esp.get(chave) or []) if str(x).strip()][:8]
    proibidas = lista("proibidas") + PROIBIDAS_FIXAS
    if not tem_brasil:
        proibidas.append("Falar do Brasil como se os estudos fossem daqui: nenhum estudo usado é "
                         "brasileiro. Diga de onde é cada dado.")
    return {"pergunta_do_leitor": str(esp.get("pergunta_do_leitor") or "")[:300],
            "abertura": str(esp.get("abertura") or "")[:400],
            "titulo_provisorio": str(esp.get("titulo_provisorio") or "")[:80],
            "tese": str(esp.get("tese") or "")[:400],
            "blocos": blocos,
            "fechamento": str(esp.get("fechamento") or "")[:400],
            "permitidas": lista("permitidas"), "proibidas": proibidas,
            "limites": lista("limites"), "origem": esp.get("origem") or "motor"}


def espelho(tema: str, fatos: list[dict], fichas: list[dict] | None, llm: Callable,
            tem_brasil: bool = True) -> dict:
    fatos_enx = [{k: f[k] for k in ("id", "fonte", "tipo", "modelo", "texto")} for f in fatos]
    fontes_txt = "\n".join("[%d] %s (%s) — %s" % (x["n"], x.get("titulo") or "", x.get("ano") or "s.d.",
                                                  x.get("rotulo") or "") for x in (fichas or []))
    pedido = ("TEMA: %s\n\nALGUM ESTUDO É DO BRASIL? %s\n\nFONTES:\n%s\n\nFATOS:\n%s"
              % (tema, "sim" if tem_brasil else "NÃO — nenhum estudo é brasileiro",
                 fontes_txt, json.dumps(fatos_enx, ensure_ascii=False, indent=1)))
    try:
        esp = validar_espelho(_json(_chamar(llm, SISTEMA_ESPELHO, pedido, 0.0)), fatos, tem_brasil)
    except Exception as erro:
        _diario("Espelho do artigo", "o motor não devolveu um plano aproveitável (%s); "
                "usei um plano simples, um bloco por fonte" % str(erro)[:80], "aviso")
        esp = validar_espelho(_espelho_de_reserva(tema, fatos), fatos, tem_brasil)
        return esp
    _diario("Espelho do artigo", "tese: %s · %d bloco(s)" % ((esp["tese"] or "—")[:120],
                                                         len(esp["blocos"])), "ok")
    return esp


# ── EXEMPLOS DO FRED, QUANDO EXISTIREM ──────────────────── (13/12/2026)
#   A análise pede usar o `system-prompt-redator-soul.md` e os exemplos
#   bons e ruins como few-shot. Eles não estão no repositório. Quando o
#   Fred puser os arquivos em soul_config/redator_soul/, eles entram:
#     system-prompt-redator-soul.md  -> somado às regras do redator
#     exemplo-bom*.md / exemplo-ruim*.md -> trechos de exemplo
#   Sem a pasta, nada muda.
PASTA_REDATOR = PASTA_CONFIG / "redator_soul"


def _extra_do_fred() -> tuple[str, str]:
    regras, exemplos = "", []
    try:
        arq = PASTA_REDATOR / "system-prompt-redator-soul.md"
        if arq.exists():
            regras = arq.read_text(encoding="utf-8")[:6000]
        for tipo, rotulo in (("bom", "EXEMPLO BOM (imite o jeito, não o conteúdo)"),
                             ("ruim", "EXEMPLO RUIM (não escreva assim)")):
            for ex in sorted(PASTA_REDATOR.glob("exemplo-%s*.md" % tipo))[:2]:
                exemplos.append("%s:\n%s" % (rotulo, ex.read_text(encoding="utf-8")[:2500]))
    except Exception:
        pass
    return regras, "\n\n".join(exemplos)


# ── 3. REDATOR ────────────────────────────────────────────────────────────
SISTEMA_REDATOR = """Você é o redator do Projeto Soul, hub brasileiro de educação em cannabis medicinal. Escreve em português do Brasil, para um adulto interessado que não é especialista.

O QUE VOCÊ RECEBE, E O QUE PODE FAZER COM CADA COISA
- FONTES: a ficha de cada estudo [n] — título, ano, veículo, desenho e força. Serve para você SABER com o que está lidando e falar dos estudos pelo que eles são: "A revisão sistemática de 2015, que reuniu ensaios conduzidos entre 1975 e 1991 {T9}, encontrou..." é melhor e mais honesto que "Pessoas tinham mais chance de...". NUNCA copie essa ficha para dentro do texto: não escreva linhas como "(2023, Cannabis and cannabinoid research)", não monte lista de referências e não use os números [n] como citação.
- FATOS (T1, T2...): o único lugar de onde pode sair número, achado, efeito, norma ou afirmação sobre eficácia e segurança.
- FUNDO: contexto verificado — o que o assunto é, por que importa, como se lê evidência. Serve para a abertura, as transições e a prosa de ligação. NUNCA tire do fundo um número ou um achado, e nunca o cite.
Não traga nada que não esteja nesses três blocos.

A ESPINHA DO TEXTO VEM DA EVIDÊNCIA MAIS FORTE
- Organize o artigo em torno das fontes de maior força (revisão sistemática, ensaio randomizado). Elas merecem espaço e detalhe.
- Fonte marcada como EVIDÊNCIA FRACA (relato de caso, pré-clínico, observacional) entra como ilustração, em uma ou duas frases, e a própria frase diz o que ela é: "um relato de caso descreve...", "num estudo observacional, sem grupo de comparação...". Nunca abra seção para ela nem a trate como se fosse ensaio.
- Fato de modelo "animal" ou "in_vitro" só aparece dizendo na frase que foi em animais ou em laboratório.

COMO CITAR
- A citação é SEMPRE o id do fato com a letra T: {T4}, {T12}, {T4,T12}. Nunca o número da fonte, nunca o número sem o T.
- id(s) entre chaves, colados na oração que sustentam. No fim, quando a frase trata de um fato só: "O estudo acompanhou 120 adultos {T3}." Dentro da frase, quando ela junta fatos de origens diferentes: "A dor caiu em 30% dos pacientes {T3}, e o sono melhorou em 18% {T7}."
- Toda frase com número, estudo, norma, efeito, mecanismo ou dado precisa de citação. Nunca invente id.
- Frase de ligação NÃO leva citação, e você deve escrevê-las: são o que separa um texto de uma lista. Ligação não traz número nem achado novo — situa o leitor e encadeia o parágrafo.

COMO NÃO SOAR COMO MÁQUINA
- Nunca repita a mesma estrutura de frase em sequência. Dois fatos com a forma "X teve mais chance de Y comparado ao placebo" viram um período só, ou o segundo é reescrito de outro jeito. Quatro frases iguais em fila é o defeito mais visível de texto automático.
- Não termine todas as frases do parágrafo com a mesma citação: agrupe os fatos da mesma fonte num período mais longo e cite uma vez. Quatro frases seguidas da mesma fonte são reprovadas pelo auditor.
- Depois de dois ou três fatos, escreva uma frase SEM citação dizendo o que eles significam para o leitor ("Na prática, isso quer dizer que..."). É ela que transforma dados em texto.
- O texto começa com um parágrafo de abertura, antes do primeiro subtítulo: a pergunta do leitor ou a cena do espelho, sem citação e sem número.
- Evite as fórmulas "tem ganhado espaço", "cada vez mais", "no cenário atual", "desempenha um papel".
- Você descreve o que as fontes dizem; não defende causa. Nada de 1ª pessoa do plural ("devemos", "precisamos", "promovermos") nem de "urgente necessidade". Se a fonte opina, atribua: "o autor defende que...".
- Não copie a frase do fato: reescreva com as suas palavras.
- Benefício ou efeito em doença só com fato de fonte clínica (diretriz, revisão sistemática, ensaio, estudo observacional). Revisão narrativa, texto jurídico ou social não sustenta eficácia.
- Diga a mesma ideia uma vez só no texto.
- Abra com a pergunta do leitor ou com a cena/dúvida do ESPELHO. A cena só pode vir dos FATOS ou da dúvida real do leitor: nunca invente pessoa, nome, caso ou lugar.
- Escreva em voz ativa, com períodos de tamanhos diferentes. Explique o termo técnico na primeira vez que ele aparecer.
- Feche dizendo o que se sabe, com que firmeza, e o que ainda não se sabe. Não feche com promessa, nem com lição de moral ("cabe a cada um", "é fundamental que", "a sociedade precisa").
- Não use as muletas "apesar disso", "é importante ressaltar", "vale destacar", "vale ressaltar", "nesse sentido", "diante disso".
- Mantenha a população exatamente como está no fato: "amigos e família" não vira "pacientes"; "uso médico e recreativo" não perde um dos dois.
- Nunca recomende conduta a médicos ou à comunidade médica. O único conselho permitido é ao leitor: conversar com um profissional de saúde.

LIMITES QUE NÃO SE NEGOCIAM
- Lei e norma: só as da BASE LEGAL enviada, com número e status exatos; a RDC nº 327/2019 só no passado, como revogada.
- Não escreva que "a lei proíbe a cannabis" sem a ressalva na mesma frase: a própria Lei de Drogas permite que a União autorize o plantio para fins medicinais ou científicos. Só cite o número da lei se ela estiver na BASE LEGAL ou nos FATOS. RDC é "publicada", não "promulgada". O Brasil não tem "legalização parcial".
- Na seção de limites, fale do que as fontes deste texto não trazem, nunca "não há estudos sobre...".
- Nunca indique dose ao leitor, nunca prometa cura, nunca use superlativo sem fonte. Relatar a dose usada num estudo, citando o fato, é permitido; sugerir o que tomar, não.
- Não escreva que a eficácia ou a segurança está comprovada, estabelecida ou confirmada.

O ESPELHO MANDA NA ESTRUTURA
- Você recebe um ESPELHO: pergunta do leitor, abertura, tese, até 3 blocos, fechamento, afirmações permitidas e proibidas, limites.
- Escreva um "## " para cada bloco do espelho, na ordem, mais a seção de limites. NÃO abra nenhuma outra seção.
- Nenhuma afirmação da lista "proibidas" pode aparecer, nem reescrita com outras palavras.

FORMA
- Markdown simples: ## e ### para títulos, parágrafos, listas com "- ". Sem H1, sem lista de referências.
- Subtítulo diz o assunto. Nunca numere seção ("## 1. ...") e nunca use "Introdução", "Conclusão" ou "Considerações finais" como subtítulo.
- Inclua obrigatoriamente uma seção sobre os limites da evidência ("## Limitações das evidências" ou equivalente).
- O LIMITE DE PALAVRAS é teto, não meta. Texto curto e firme é melhor que texto esticado.
Responda SOMENTE JSON: {"titulo":"até 70 caracteres, fiel ao texto","markdown":"..."}"""


# ══════════════════════════════════════════════════════════════════════
# O REDATOR PRECISA SABER DE ONDE VEM CADA FATO             (01/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   O DEFEITO, QUE ERA DE PROJETO E NÃO DE AJUSTE
#       Esta função mandava ao redator, e só:
#
#           fatos_enx = [{id, tipo, modelo, texto} for f in fatos]
#
#       Trinta frases atomizadas e a ordem "use APENAS os FATOS
#       numerados". O redator não tinha como saber que T10 vem de uma
#       revisão sistemática da Cochrane e T21 de um relato de um
#       paciente só; não tinha ano, não tinha veículo, não tinha
#       desenho de estudo.
#
#       Daí vêm, juntos, os dois defeitos que o Fred reclamou em dias
#       diferentes e que eu vinha tratando como dois problemas:
#
#       1. O TEXTO VIRA LISTA. Quem só tem frases soltas só pode
#          encadear frases soltas. "Escreva fluido" no prompt não cria
#          o material que falta entre um fato e o outro.
#
#       2. O PESO SE PERDE. Uma metanálise e um relato de caso chegam
#          como dois itens iguais de uma lista, então o redator deu
#          uma seção inteira a um estudo de prevalência e tratou um
#          caso de um paciente como se fosse ensaio clínico.
#
#   O QUE MUDA AQUI
#       O redator passa a receber três blocos, com estatutos diferentes
#       e explicados por escrito no sistema:
#
#       FONTES  a ficha de cada [n]: título, ano, veículo, desenho e
#               força. É isto que permite escrever "a revisão Cochrane
#               de 2015, que reuniu ensaios conduzidos entre 1975 e
#               1991, encontrou..." — mais fluido E mais verdadeiro do
#               que "Pessoas tinham mais chance de...".
#
#       FATOS   como antes, mas cada um sabendo de qual ficha veio.
#
#       FUNDO   contexto verificado do banco de saber: definição,
#               mecanismo, história, moldura regulatória. NUNCA
#               sustenta achado nem número; serve para a prosa de
#               ligação. Ver soul_saber.py.
def redigir(tema, fatos, base_legal, glossario, llm,
            fichas=None, fundo=None, correcoes=None, espelho=None) -> dict:
    limite = limite_palavras(fatos)
    normas = [{k: n[k] for k in ("nome", "status", "vigencia", "o_que_cobre", "pontos_chave")}
              for n in base_legal["normas"]]
    termos = "\n".join("- %s = %s" % (t["en"], t["pt"]) for t in glossario["termos"])
    fatos_enx = [{k: f[k] for k in ("id", "fonte", "tipo", "modelo", "texto")} for f in fatos]

    partes = ["TEMA: %s" % tema, "LIMITE DE PALAVRAS: %d" % limite]

    if fichas:
        linhas = []
        for ficha in fichas:
            linhas.append(
                "[%d] %s (%s, %s) — %s%s"
                % (ficha["n"], ficha.get("titulo") or "sem título",
                   ficha.get("ano") or "ano não informado",
                   ficha.get("veiculo") or "veículo não informado",
                   ficha.get("rotulo") or "desenho não identificado",
                   "" if ficha.get("forca", 0) >= 4
                   else "  ← EVIDÊNCIA FRACA: só como ilustração, e dizendo na frase o que é"))
        partes.append("FONTES (a força vem do desenho do estudo, não da minha opinião):\n"
                      + "\n".join(linhas))

    partes.append("GLOSSÁRIO:\n" + termos)
    partes.append("BASE LEGAL (conferida em %s):\n%s"
                  % (base_legal["verificado_em"], json.dumps(normas, ensure_ascii=False)))
    partes.append("FATOS (cada um traz o número da fonte em \"fonte\"):\n"
                  + json.dumps(fatos_enx, ensure_ascii=False, indent=1))

    if fundo:
        blocos = []
        for p in fundo:
            blocos.append("— %s%s:\n%s"
                          % (p.get("titulo") or "contexto",
                             (" (%s)" % p["ano"]) if p.get("ano") else "",
                             str(p.get("texto") or "").strip()))
        partes.append(
            "FUNDO — CONTEXTO, NÃO EVIDÊNCIA:\n"
            "Use para escrever as frases de ligação, a abertura e as transições: o que o\n"
            "assunto é, por que importa, como se lê a evidência. NÃO cite o fundo e NÃO\n"
            "tire dele número, achado, eficácia nem segurança — isso só vem dos FATOS.\n\n"
            + "\n\n".join(blocos))

    if espelho:
        partes.append("ESPELHO (obrigatório — a estrutura do texto é esta):\n"
                      + json.dumps({k: v for k, v in espelho.items() if k != "origem"},
                                   ensure_ascii=False, indent=1))
    regras_fred, exemplos_fred = _extra_do_fred()
    if exemplos_fred:
        partes.append(exemplos_fred)

    pedido = "\n\n".join(partes)
    if correcoes:
        pedido += ("\n\nA VERSÃO ANTERIOR FOI REPROVADA. Corrija TODOS os erros abaixo "
                   "(sem fato que sustente, apague a frase):\n" + "\n".join("- " + c for c in correcoes))
    sistema = SISTEMA_REDATOR + (("\n\nREGRAS DO FRED:\n" + regras_fred) if regras_fred else "")
    art = _json(_chamar(llm, sistema, pedido, 0.3))
    art["markdown"] = _consertar_grafia(_consertar_citacoes(str(art.get("markdown") or ""), fatos))
    art["titulo"] = _consertar_grafia(str(art.get("titulo") or ""))
    art["limite_palavras"] = limite
    return art


# ══════════════════════════════════════════════════════════════════════
# {4} QUER DIZER {T4}                                      (01/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   O bloco FONTES que eu acabei de criar numera as fontes [1], [2],
#   [3], e os fatos têm id T1, T2, T3. Duas numerações na mesma janela,
#   e o redator passou a escrever {4}, {29}, {48, 49} — o número do
#   FATO, sem o T.
#
#   O auditor então acusou trinta vezes "Citação {4} não existe na
#   lista de fatos", o artigo foi reprovado nas três tentativas, e o
#   texto estava certo: {4} era T4, e T4 existia.
#
#   Isto é exatamente o mesmo erro que me custou a manhã no
#   `tipo == "resultado"`: cobrar do modelo a grafia exata de um
#   identificador e chamar de alucinação o que é diferença de notação.
#   A diferença é que agora eu reconheço o padrão.
#
#   Aqui o número é traduzido quando -- e só quando -- existe um fato
#   com aquele número. {T4} continua valendo. {99} sem T99 na lista
#   segue sendo erro, e DEVE seguir: citação para fato que não existe é
#   a alucinação que o pipeline inteiro existe para pegar.
# ── GRAFIA SE CONSERTA, NÃO SE REPROVA ─────────────────── (13/12/2026)
#   O primeiro artigo real foi marcado por "Cannabinoides" (grafia
#   inglesa). É troca mecânica, sem risco de mudar sentido: o código
#   conserta antes do auditor, em vez de gastar uma rodada do redator.
_GRAFIA = [
    (r"\bCannabinoide", "Canabinoide"), (r"\bcannabinoide", "canabinoide"),
    (r"\bCannabidiol\b(?! \()", "Canabidiol"), (r"\bcannabidiol\b(?! \()", "canabidiol"),
    (r"\bendocannabinoide", "endocanabinoide"), (r"\bEndocannabinoide", "Endocanabinoide"),
    (r"\bfitocannabinoide", "fitocanabinoide"),
    # Nome científico em itálico e com maiúscula no gênero.
    (r"(?<![*\w])[Cc]annabis sativa(?![*\w])", "*Cannabis sativa*"),
]


def _consertar_grafia(texto: str) -> str:
    for rx, certo in _GRAFIA:
        texto = re.sub(rx, certo, texto or "")
    return texto


def _consertar_citacoes(md: str, fatos: list[dict]) -> str:
    validos = {f["id"] for f in fatos}

    def trocar(m):
        pecas, mudou = [], False
        for p in m.group(1).split(","):
            p = p.strip()
            if not p:
                continue
            if p in validos:
                pecas.append(p)
                continue
            if re.fullmatch(r"\d+", p) and ("T" + p) in validos:
                pecas.append("T" + p)
                mudou = True
                continue
            pecas.append(p)            # desconhecido: segue e o auditor pega
        return "{%s}" % ",".join(pecas) if (pecas and mudou) else m.group(0)

    return CITACAO.sub(trocar, md or "")


# ── 4. AUDITOR ────────────────────────────────────────────────────────────
CITACAO = re.compile(r"\{([A-Za-z0-9_,\s]+)\}")
NORMA = re.compile(r"\b(RDC|Portaria|Lei|Decreto|Resolu[çc][ãa]o)\s*(?:SVS/MS\s*|CFF\s*|Anvisa\s*)?(?:n[ºo°.]*\s*)?"
                   r"(\d{1,3}(?:\.\d{3})*|\d+)(?:\s*/\s*(\d{2,4}))?", re.I)
ANIMAL = re.compile(r"anima|camundong|\brat[oa]s?\b|roedor|peixe|zebra|c[ée]lula|in vitro|laborat|pr[ée]-?cl[ií]nic|modelo experimental", re.I)
GARANTIA = re.compile(r"100\s*%\s*(verificad|precis|confi)|livre de erros|garantimos|sem erros|n[ãa]o h[áa] como aparecer", re.I)


def frases(md: str) -> list[str]:
    saida = []
    for bloco in re.split(r"\n\s*\n", md or ""):
        for linha in bloco.split("\n"):
            linha = linha.strip()
            if not linha or linha.startswith("#"):
                continue
            linha = re.sub(r"^[-*]\s+|^\d+\.\s+", "", linha)
            prot = re.sub(r"(\d)\.(\d)", r"\1§\2", linha)
            prot = re.sub(r"\b(n|nº|Dr|Dra|et al|ex|p|vs)\.", lambda m: m.group(0).replace(".", "¤"), prot)
            for f in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ“\"(])", prot):
                f = f.replace("§", ".").replace("¤", ".").strip()
                if f:
                    saida.append(f)
    return saida


def _ids(f: str) -> list[str]:
    out = []
    for g in CITACAO.findall(f):
        out += [i.strip() for i in g.split(",") if i.strip()]
    return out


def _normas(texto: str, base_legal: dict) -> tuple[list, list]:
    conhecidas, desconhecidas = [], []
    for m in NORMA.finditer(texto):
        tipo, num, ano = m.group(1), m.group(2), m.group(3)
        achou = None
        for n in base_legal["normas"]:
            for alias in [n["nome"]] + n["aliases"]:
                na = re.search(r"(\d{1,3}(?:\.\d{3})*|\d+)", alias)
                if na and na.group(1).replace(".", "") == num.replace(".", "") \
                        and normalizar(tipo)[:4] in normalizar(alias) and (not ano or ano[-2:] in alias):
                    achou = n
                    break
            if achou:
                break
        (conhecidas if achou else desconhecidas).append(achou or m.group(0))
    return conhecidas, desconhecidas


# ── POPULAÇÃO E SUSTENTAÇÃO, FRASE A FRASE ─────────────── (13/12/2026)
#
#   Ordem 4 da análise. Dois erros que o auditor de IA às vezes via e às
#   vezes não, e que por isso nunca bloqueavam:
#
#   POPULAÇÃO TROCADA. O fato diz "obtinham cannabis com amigos e
#   família" e a frase diz "pacientes obtinham". Ou o fato diz "uso
#   médico e recreativo" e a frase fica só com "uso medicinal". O código
#   compara o vocabulário de população da frase com o do fato citado
#   (em português e no trecho em inglês).
#
#   CITAÇÃO QUE NÃO SUSTENTA. A frase cita {T5}, mas não divide com o T5
#   nenhuma palavra de conteúdo. É citação decorativa: o leitor confere a
#   fonte e não acha o que leu. Régua frouxa de propósito (basta UMA
#   palavra em comum) para só pegar o caso claro.
POPULACOES = {
    "idosos": r"\bidos[oa]s?\b|older adults?|elderly|\baged\b|geriatr",
    "criancas": r"crianc|\bchild|pediatr|paediatr|infan",
    "adolescentes": r"adolescen|\bteen|\byouth|\bjovens\b",
    "gestantes": r"gestant|gravid|pregnan",
    "mulheres": r"\bmulher|\bwomen\b|\bfemale",
    "homens": r"\bhomens\b|\bmen\b|\bmale\b",
    "pacientes": r"\bpacientes?\b|\bpatients?\b",
    "estudantes": r"estudant|\bstudents?\b|universit",
    "amigos e familia": r"amigos e famil|amigos ou famil|friends and family|friends or family|family and friends",
    "veteranos": r"veteran|militar",
    "animais": r"camundong|\bratos?\b|\bmice\b|\brats?\b|roedor|\banimais\b|\banimals?\b",
}
USO_MEDICO = re.compile(r"uso medic|uso medicinal|medical use|medicinal use|medical cannabis|medical purposes|fins medic|fins terapeut")
USO_RECREATIVO = re.compile(r"recreativ|recreational|adult.use|uso adulto|nao medic|non.medical")
_VAZIAS = set("""
estudo estudos pesquisa pesquisas resultado resultados participante participantes
cannabis canabis maconha artigo dados analise analisou avaliou avaliaram mostrou
mostraram encontrou indicou relatou relataram segundo sobre entre outros outras
maior menor mais menos cerca ainda tambem quando porque assim forma parte grupo
grupos pessoas foram eram seria podem pode tinham tinha tiveram durante apenas
""".split())


def _pops(texto: str) -> set[str]:
    t = normalizar(texto)
    return {k for k, rx in POPULACOES.items() if re.search(rx, t)}


def _palavras_de_conteudo(texto: str) -> set[str]:
    return {p[:5] for p in re.findall(r"[a-z]{5,}", normalizar(texto)) if p not in _VAZIAS}


# ── A ANÁLISE DO ARTIGO DE PROIBICIONISMO ─────────────── (13/12/2026)
#   CÓPIA. «Revela-se a urgente necessidade de promovermos...» era o
#   resumo da fonte [3] quase palavra por palavra. Dez palavras seguidas
#   iguais ao trecho ou ao fato é cópia: reescreva e atribua.
#   AFIRMAÇÃO CLÍNICA COM FONTE QUE NÃO É CLÍNICA. «Estudos destacam
#   benefícios em epilepsia e Alzheimer [3]» citava um artigo de
#   políticas públicas. Benefício em doença só com fonte clínica
#   (diretriz, revisão sistemática, ensaio, estudo observacional).
_SEQ_COPIA = 10
_CLAIM_CLINICO = re.compile(
    r"\b(benefici\w*|eficac\w*|eficaz\w*|propriedades terapeutic\w*|tratamento d[aeo]s?|alivi\w*"
    r"|melhor(a|ou|aram)|reduz\w*|control(e|a|ou) d[aeo]s?)\b")
_ALVO_CLINICO = re.compile(
    r"terapeut|doenc|sintom|pacient|epileps|alzheimer|demenc|\bdor\b|dores|ansiedad|depress|cancer"
    r"|convuls|autis|esclerose|parkinson|nausea|insonia|sono\b")
_DESENHOS_NAO_CLINICOS = {"outro", "norma", "revisao_narrativa"}


def _sequencias(texto: str, n: int) -> set[tuple]:
    p = re.findall(r"[a-z0-9]+", normalizar(texto))
    return {tuple(p[i:i + n]) for i in range(len(p) - n + 1)}


def conferir_frase(fr: str, citados: list[dict], desenho: dict | None = None) -> list[tuple[str, str]]:
    """Erros de população, sustentação, cópia e evidência numa frase citada."""
    if not citados:
        return []
    achados = []
    limpa = CITACAO.sub(" ", re.sub(r"\[\d{1,3}\]", " ", fr))
    # Norma fica de fora: a descrição dela vem da nossa base legal, e
    # repetir a redação exata de uma norma é precisão, não plágio.
    nao_norma = [c for c in citados if not desenho or desenho.get(c.get("fonte")) != "norma"]
    origem = " || ".join(c.get("trecho_literal", "") + " || " + c.get("texto", "") for c in nao_norma)
    if nao_norma and _sequencias(limpa, _SEQ_COPIA) & _sequencias(origem, _SEQ_COPIA):
        achados.append(("copia da fonte",
                        "Trecho copiado da fonte quase palavra por palavra. Reescreva com as suas "
                        "palavras e atribua ('o artigo de 2024 argumenta que...') — «%s»" % fr[:160]))
    if desenho:
        tipos = {desenho.get(c.get("fonte")) for c in citados}
        n_limpa = normalizar(limpa)
        if (tipos and tipos <= _DESENHOS_NAO_CLINICOS and _CLAIM_CLINICO.search(n_limpa)
                and _ALVO_CLINICO.search(n_limpa)):
            achados.append(("afirmacao clinica sem fonte clinica",
                            "Afirma benefício ou efeito em saúde citando fonte que não é estudo "
                            "clínico (revisão narrativa, texto jurídico ou social). Tire a "
                            "afirmação ou atribua só a opinião do autor — «%s»" % fr[:160]))
    sem = normalizar(CITACAO.sub(" ", re.sub(r"\[\d{1,3}\]", " ", fr)))
    fato_txt = " ".join(normalizar(c.get("texto", "")) + " " + normalizar(c.get("trecho_literal", ""))
                        for c in citados)
    p_frase, p_fato = _pops(sem), _pops(fato_txt)
    if p_frase and p_fato and not (p_frase & p_fato):
        achados.append(("populacao trocada",
                        "A frase fala de %s, mas o fato citado fala de %s — «%s»"
                        % (", ".join(sorted(p_frase)), ", ".join(sorted(p_fato)), fr[:160])))
    if USO_MEDICO.search(fato_txt) and USO_RECREATIVO.search(fato_txt):
        med, rec = bool(USO_MEDICO.search(sem)), bool(USO_RECREATIVO.search(sem))
        if med != rec:
            achados.append(("populacao trocada",
                            "O fato fala de uso médico E recreativo; a frase ficou só com %s — «%s»"
                            % ("o médico" if med else "o recreativo", fr[:160])))
    # (13/12, tarde) No primeiro artigo real a regra acusou «Um ensaio
    # clínico randomizado com 374 participantes avaliou...» -- frase certa.
    # Agora vale como sustentação: um número em comum (2+ dígitos) ou um
    # radical em comum com o texto OU com o trecho em inglês ("legal",
    # "randomized/randomizado" casam pelo radical).
    base_sust = " ".join(c.get("texto", "") + " " + c.get("trecho_literal", "") for c in citados)
    nums_frase = {x for x in numeros(sem) if x >= 10}
    if not (_palavras_de_conteudo(sem) & _palavras_de_conteudo(base_sust)) and \
            not (nums_frase & numeros(base_sust)):
        achados.append(("citacao nao sustenta",
                        "A frase não tem nenhuma palavra em comum com o fato que cita — "
                        "a citação não sustenta o que foi escrito — «%s»" % fr[:160]))
    return achados


def auditar_codigo(art: dict, fatos: list[dict], base_legal: dict, glossario: dict,
                   contexto: dict | None = None) -> dict:
    crit, avis = [], []
    regras: list[tuple[str, str]] = []      # (regra, trecho) que bloqueiam — ordem 4
    contexto = contexto or {}
    md = art.get("markdown", "")
    por_id = {f["id"]: f for f in fatos}
    # ── O TÍTULO DA SEÇÃO NÃO PRECISA SER EXATO ──────── (01/12/2026)
    #
    #   Era `^#{2,3}\s*Limitações das evidências` — casamento exato. Um
    #   artigo com "## Limites da evidência" era reprovado por ERRO
    #   CRÍTICO, e o ciclo Redator→Auditor rodava três vezes (seis
    #   chamadas ao modelo, minutos de espera) antes de sair marcado
    #   [REVISAR]. Testei com um artigo correto: reprovou nas três.
    #
    #   O modelo escreve "Limites da evidência", "Limitações", "Limites e
    #   lacunas" — todas corretas em português. Exigir uma redação única
    #   é cobrar obediência de forma, não de conteúdo, e o custo é alto:
    #   o artigo bom chega marcado como suspeito.
    #
    #   Agora basta um título que fale de limite/limitação/lacuna.
    if not re.search(r"^#{2,4}\s*.*\b(limita\w*|limites?|lacunas?|"
                     r"o que ainda n[ãa]o se sabe)\b", md, re.M | re.I):
        crit.append("Falta uma seção sobre os limites da evidência "
                    "(pode se chamar 'Limitações', 'Limites da evidência' "
                    "ou 'O que ainda não se sabe').")
    pal, lim = contar_palavras(md), art.get("limite_palavras", 0)
    if lim and pal > lim * 1.10:
        crit.append("Texto com %d palavras; o limite pela evidência é %d." % (pal, lim))
    por_fonte: dict = {}
    for fr in frases(md):
        ids = _ids(fr)
        sem = CITACAO.sub("", fr).strip()
        corpo = re.sub(r"(\s*\{[^}]*\})+\s*[.!?:;]?\s*$", "", fr)
        # ── CITAÇÃO NO MEIO DA FRASE DEIXOU DE SER ERRO ──── (01/12/2026)
        #
        #   Esta regra e a instrução "agrupe os fatos da mesma fonte num
        #   período mais longo" se contradizem: não existe jeito de citar
        #   dois fatos diferentes numa frase só E deixar as duas citações
        #   antes do ponto final. No teste de hoje o artigo bom saiu
        #   BLOQUEADO com 12 erros críticos, todos este.
        #
        #   E a regra nunca protegeu a verdade — protegia a forma. Uma
        #   citação colada na oração que ela sustenta é MAIS precisa do
        #   que todas empilhadas no fim: «A teve X {T1} e B teve Y {T2}.»
        #   diz qual fonte sustenta o quê; «{T1,T2}» no fim não diz.
        #
        #   O que continua valendo, e é o que importa: frase com número
        #   ou norma SEM citação nenhuma é erro crítico (logo abaixo), e
        #   todo número da frase tem de estar coberto por um fato citado.
        #   Forma é aviso; conteúdo é bloqueio.
        cita_no_fim = bool(re.search(r"(\s*\{[^}]*\})+\s*[.!?:;]?\s*$", fr))
        if CITACAO.search(corpo) and not cita_no_fim:
            avis.append("Citação no meio da frase e nenhuma no fim — confira "
                        "se cada citação está junto do que ela sustenta: «%s»" % fr[:120])
        for i in ids:
            if i not in por_id:
                crit.append("Citação {%s} não existe na lista de fatos: «%s»" % (i, fr[:120]))
        conhecidas, desconhecidas = _normas(sem, base_legal)
        for d in desconhecidas:
            crit.append("Norma fora da base legal conferida: «%s». Não cite lei de memória." % d)
        for n in conhecidas:
            if n["status"] == "revogada" and not re.search(r"revog|substitu|antig|anterior|vigorou|até 2026", sem, re.I):
                crit.append("%s está REVOGADA e aparece como vigente: «%s»" % (n["nome"], fr[:140]))
        nums = numeros(re.sub(r"\bIAC\s*n?[ºo°.]*\s*\d+", " ", NORMA.sub(" ", sem), flags=re.I))
        if (nums or conhecidas) and not ids:
            crit.append("Frase com número ou norma e sem citação: «%s»" % fr[:140])
        elif nums:
            ok = set()
            for i in ids:
                if i in por_id:
                    ok |= numeros(por_id[i]["texto"]) | numeros(por_id[i]["trecho_literal"])
            for n in conhecidas:
                ok |= numeros(json.dumps(n, ensure_ascii=False))
            fora = sorted(x for x in nums - ok if not (1900 <= x <= 2100))
            if fora:
                crit.append("Número(s) %s não estão nos fatos citados: «%s»" % (fora, fr[:140]))
        for _regra, _texto in conferir_frase(fr, [por_id[i] for i in ids if i in por_id],
                                             contexto.get("desenho")):
            crit.append(_texto)
            regras.append((_regra, _texto))
        modelos = {por_id[i].get("modelo") for i in ids if i in por_id}
        if modelos and modelos <= {"animal", "in_vitro"} and not ANIMAL.search(sem):
            crit.append("Estudo em animal/laboratório escrito como se fosse em pessoas: «%s»" % fr[:140])
        if not ids and len(sem.split()) > 22:
            avis.append("Frase longa sem citação (confira se é só transição): «%s»" % fr[:120])
        for i in ids:
            if i in por_id:
                por_fonte[por_id[i]["fonte"]] = por_fonte.get(por_id[i]["fonte"], 0) + 1
    total = sum(por_fonte.values())
    if total >= 8:
        fonte, qtd = max(por_fonte.items(), key=lambda x: x[1])
        if qtd / total > 0.6:
            (crit if len(por_fonte) > 1 else avis).append(
                "A fonte [%d] sustenta %d de %d citações." % (fonte, qtd, total))
    limpo = re.sub(r"[#*_>`]", " ", md)
    for p in glossario["padroes_proibidos"]:
        if p.get("informativo"):
            continue
        for m in re.finditer(p["regex"], limpo, re.I):
            jan = limpo[max(0, m.start() - 200): m.end() + 200]
            if any(x.lower() in jan.lower() for x in p.get("exceto_se_contem", [])):
                continue
            crit.append("%s Trecho: «%s»" % (p["motivo"], limpo[max(0, m.start() - 40): m.end() + 60].strip()))
            break
    if GARANTIA.search(md + " " + art.get("titulo", "")):
        crit.append("Promessa de precisão/garantia que o processo não pode cumprir.")
    titulo = art.get("titulo", "")
    if not titulo or len(titulo) > 80:
        crit.append("Título ausente ou com mais de 80 caracteres.")
    # ── O ESSENCIAL BLOQUEIA (ordem 4) ─────────────────── (13/12/2026)
    #   Norma imprecisa, recomendação sem fonte, via de uso sem país e
    #   título maior que a evidência. Regras compartilhadas com o
    #   soul_auditor -- ver O QUE BLOQUEIA SEMPRE, lá.
    try:
        import soul_auditor as _aud
        for _regra, _texto in _aud.essenciais(titulo, md, bool(contexto.get("tem_brasil", True))):
            crit.append(_texto)
            regras.append((_regra, _texto))
    except ImportError:
        pass
    # ── TEXTO QUE VIROU LISTA DE FATOS ──────────────────── (13/12/2026)
    #   O primeiro artigo real tinha nove frases seguidas terminando em
    #   [2]: cada fato numa frase, um atrás do outro. É o que mais dá cara
    #   de máquina, e o pedido do Fred é texto que pareça escrito por
    #   gente. Quatro frases seguidas da mesma fonte no mesmo parágrafo
    #   viram erro, e a correção pede para juntar em períodos.
    for par in re.split(r"\n\s*\n", md):
        if par.strip().startswith("#"):
            continue
        seq, anterior = 0, None
        for fr in frases(par):
            fontes_fr = {por_id[i]["fonte"] for i in _ids(fr) if i in por_id}
            atual = next(iter(fontes_fr)) if len(fontes_fr) == 1 else None
            seq = seq + 1 if (atual is not None and atual == anterior) else (1 if atual is not None else 0)
            anterior = atual
            if seq == 4:
                _t = ("O parágrafo virou lista: 4 ou mais frases seguidas, cada uma com um fato "
                      "da mesma fonte. Junte os fatos em 2 ou 3 períodos, explique o que eles "
                      "significam juntos e cite uma vez no fim de cada período — «%s»" % fr[:120])
                crit.append(_t)
                regras.append(("texto em lista", _t))
                break
    # ── LIMITAÇÃO É DAS FONTES, NÃO DA CIÊNCIA INTEIRA ──── (13/12/2026)
    #   «Não há estudos sobre a eficácia em contextos sociais no país» é
    #   uma afirmação sobre TODA a literatura, sem fonte. O que o texto
    #   sabe é o que as fontes usadas trazem ou não trazem.
    for bloco in re.split(r"(?m)^(?=#{2,4}\s)", md):
        cab = bloco.split("\n", 1)[0]
        if not re.match(r"#{2,4}\s.*\b(limita\w*|limites?|lacunas?)\b", cab, re.I):
            continue
        for fr in frases(bloco):
            n = normalizar(fr)
            if (not _ids(fr) and re.search(r"\b(nao ha|nao existem?|inexist\w*|nenhum|nenhuma) "
                                           r"(estudos?|pesquisas?|dados|evidencias?)\b", n)
                    and not re.search(r"\b(fontes?|estudos?) (usad|consultad|deste texto|citad|reunid)", n)):
                _t = ("Na seção de limites, afirmação sobre toda a literatura sem fonte. Escreva "
                      "o que as fontes usadas não trazem ('as fontes deste texto não medem...') — «%s»"
                      % fr[:140])
                crit.append(_t)
                regras.append(("limitacao sem fonte", _t))
    # ── A MESMA IDEIA DUAS VEZES ───────────────────────── (13/12/2026)
    todas = [fr for fr in frases(md) if len(_palavras_de_conteudo(fr)) >= 8]
    for i in range(len(todas)):
        a = _palavras_de_conteudo(todas[i])
        for j in range(i + 1, len(todas)):
            b = _palavras_de_conteudo(todas[j])
            if len(a & b) / len(a | b) >= 0.6:
                _t = "A mesma ideia aparece duas vezes. Corte uma — «%s»" % todas[j][:140]
                crit.append(_t)
                regras.append(("ideia repetida", _t))
                break
    corpo_md = md.strip()
    if corpo_md.startswith("#") or not corpo_md:
        _t = ("Falta a abertura: o texto começa direto num subtítulo. Abra com um parágrafo "
              "curto, sem citação, com a pergunta do leitor ou a cena do espelho.")
        crit.append(_t)
        regras.append(("sem abertura", _t))
    # ── SEÇÃO FORA DO ESPELHO (ordem 3) ────────────────── (13/12/2026)
    #   Os blocos do espelho, mais a seção de limites e, no máximo, uma de
    #   fechamento. Contar é mais firme que comparar títulos, que o redator
    #   pode reescrever com outras palavras.
    esp = contexto.get("espelho") or {}
    if esp.get("blocos"):
        secoes = re.findall(r"^##\s+.+$", md, re.M)
        teto = len(esp["blocos"]) + 2
        if len(secoes) > teto:
            _t = ("O texto abriu %d seções; o espelho prevê %d blocos (mais limites e "
                  "fechamento = %d). Junte ou corte as seções que não estão no espelho."
                  % (len(secoes), len(esp["blocos"]), teto))
            crit.append(_t)
            regras.append(("secao fora do espelho", _t))
    vistos, unicos = set(), []
    for c in crit:
        if c not in vistos:
            vistos.add(c)
            unicos.append(c)
    return {"criticos": unicos, "avisos": avis, "palavras": pal, "regras": regras}


SISTEMA_AUDITOR = """Você é auditor científico. Sem criatividade.
Para cada frase você recebe o texto exato dos fatos que ela cita. Aponte SOMENTE problemas reais:
- NÃO aponte data como impossível: o modelo não sabe que dia é hoje, e a data de hoje vem escrita no pedido. Ano igual ou anterior ao de hoje é normal.
- NÃO aponte como problema a ausência de informação que a frase não precisava dar, nem peça mais detalhe: seu trabalho é achar o que está ERRADO, não o que falta.
- "nao_sustentada": a frase diz algo que os fatos não dizem (generalizar, exagerar, trocar população, trocar associação por causa).
- "contradicao_numerica": números do artigo para a mesma grandeza que não batem e não são explicados.
- "traducao_literal": termo técnico traduzido ao pé da letra.
- "sigla_errada": sigla expandida errado (RDC = Resolução da Diretoria Colegiada).
- "aplicacao_inventada": uso industrial, alimentar ou cosmético que não está nos fatos.
- "titulo_infiel": o título promete o que o texto não entrega.
Responda SOMENTE JSON: {"problemas":[{"tipo":"","frase":"","explicacao":""}]}"""


def auditar_ia(art: dict, fatos: list[dict], llm: Callable) -> dict:
    por_id = {f["id"]: f for f in fatos}
    itens = [{"frase": CITACAO.sub("", fr).strip(),
              "fatos": ["%s: %s || trecho: %s" % (i, por_id[i]["texto"], por_id[i]["trecho_literal"])
                        for i in _ids(fr) if i in por_id]} for fr in frases(art.get("markdown", ""))]
    # A DATA DE HOJE TEM DE IR NO PEDIDO                   (01/12/2026)
    #   Sem ela, o auditor acusou "a data mencionada é 2026, o que é
    #   impossível, pois a frase foi escrita em 2023 ou antes" — e
    #   reprovou um artigo correto que citava uma revisão de 2026. O
    #   modelo não sabe que dia é hoje; o corte de treino dele é o
    #   presente dele. Eu já tinha corrigido isso no cerebro.py, com o
    #   bloco "# AGORA", e esqueci de fazer o mesmo aqui.
    import datetime as _dt
    pedido = ("HOJE É %s. Fonte publicada neste ano ou antes é normal.\n\n"
              "TÍTULO: %s\n\nFRASES:\n%s"
              % (_dt.date.today().strftime("%d/%m/%Y"), art.get("titulo", ""),
                 json.dumps(itens, ensure_ascii=False, indent=1)))
    try:
        probs = _json(_chamar(llm, SISTEMA_AUDITOR, pedido, 0.0)).get("problemas", [])
    except Exception:
        return {"criticos": ["O auditor de IA não respondeu em JSON: revisão humana obrigatória."], "avisos": []}
    graves = {"nao_sustentada", "contradicao_numerica", "traducao_literal", "sigla_errada",
              "aplicacao_inventada", "titulo_infiel"}
    return {"problemas": [p for p in probs if isinstance(p, dict) and p.get("tipo") in graves],
            "criticos": ["[%s] %s — «%s»" % (p.get("tipo"), p.get("explicacao", ""), str(p.get("frase", ""))[:140])
                         for p in probs if p.get("tipo") in graves],
            "avisos": ["[%s] %s" % (p.get("tipo"), p.get("explicacao", "")) for p in probs if p.get("tipo") not in graves]}


# ── 5. MONTAGEM ───────────────────────────────────────────────────────────
def para_colchetes(md: str, fatos: list[dict]) -> str:
    """{T3,T7} -> [2][5] (número da fonte na lista do artigo)."""
    por_id = {f["id"]: f for f in fatos}

    def trocar(m):
        ns = sorted({por_id[i.strip()]["fonte"] for i in m.group(1).split(",") if i.strip() in por_id})
        return "".join("[%d]" % n for n in ns)
    return CITACAO.sub(trocar, md)


def filtrar_redes(meta: dict, md_final: str) -> list[str]:
    """Slides, legenda e resumo saem do artigo; número que não está no artigo cai."""
    permitidos = numeros(md_final)
    cortes = []

    def ok(t: str) -> bool:
        fora = {x for x in numeros(t) if not (1900 <= x <= 2100)} - permitidos
        if fora:
            cortes.append("rede social: número %s fora do artigo: %s" % (sorted(fora), t[:100]))
        return not fora
    meta["slides"] = [s for s in (meta.get("slides") or []) if ok(str(s))]
    for campo in ("instagram_caption", "whatsapp_summary", "excerpt"):
        if meta.get(campo) and not ok(str(meta[campo])):
            meta[campo] = ""
    if meta.get("title") and not ok(str(meta["title"])):
        meta["title"] = ""
    return cortes


def relatorio_html(rel: dict) -> str:
    # Mostra as duas listas, separadas e rotuladas: o que a REGRA pegou
    # (erro conferido contra os fatos) e o que o auditor de IA APONTOU e
    # o redator não atendeu (juízo, pode ser falso positivo). Juntar as
    # duas numa lista só fazia um falso positivo parecer erro de fato.
    itens = "".join("<li>%s</li>" % _html.escape(c) for c in rel["criticos"])
    for a in (rel.get("apontamentos") or []):
        if a.get("decisao") == "recusado":
            itens += ("<li><em>apontamento recusado (%s):</em> %s — «%s»</li>"
                      % (_html.escape(a.get("motivo", "")), _html.escape(a.get("regra", "")),
                         _html.escape(a.get("trecho", "")[:140])))
    for p in (rel.get("pendencias_ia") or []):
        itens += ("<li><em>apontamento do auditor de IA, confira antes de aceitar:</em> %s</li>"
                  % _html.escape(p))
    return ('<!-- wp:html --><div class="soul-keep" style="border:2px solid #f0b45a;padding:16px;'
            'border-radius:8px;margin-bottom:24px"><strong>Rascunho marcado pelo Auditor do Bigode. '
            'Não publique antes de corrigir:</strong><ul>%s</ul></div><!-- /wp:html -->' % itens)


# ── FLUXO COMPLETO ────────────────────────────────────────────────────────
# ── APONTAMENTO ACEITO OU RECUSADO, COM O TRECHO ─────── (13/12/2026)
#
#   Ordem 4. O auditor de IA continua sendo opinião, mas opinião sobre o
#   ESSENCIAL (frase que a fonte não sustenta, sigla/norma errada, título
#   maior que o texto) passa a bloquear -- desde que a frase apontada
#   exista mesmo no texto. Apontamento sobre frase que não está no texto
#   é recusado, com o motivo escrito: é o auditor alucinando.
#
#   Tudo vai para o relatório como lista: regra, trecho, decisão, motivo.
#   Assim o Fred vê o que travou e o que foi descartado, e por quê.
ESSENCIAIS_IA = {"nao_sustentada", "sigla_errada", "titulo_infiel"}


def classificar_apontamentos(ia_probs: list[dict], md: str) -> tuple[list, list, list]:
    """(aceitos_que_bloqueiam, pendencias_que_aconselham, registro)."""
    corpo = normalizar(CITACAO.sub(" ", md or ""))
    aceitos, pendencias, registro = [], [], []
    for p in ia_probs or []:
        if not isinstance(p, dict):
            continue
        tipo, frase = str(p.get("tipo") or ""), str(p.get("frase") or "")
        texto = "[%s] %s — «%s»" % (tipo, p.get("explicacao", ""), frase[:140])
        alvo = normalizar(CITACAO.sub(" ", frase)).strip(" .")
        if not alvo or alvo[:60] not in corpo:
            registro.append({"origem": "auditor de IA", "regra": tipo, "trecho": frase[:200],
                             "decisao": "recusado",
                             "motivo": "a frase apontada não está no texto"})
            continue
        # Frase SEM citação é ligação; o código já barra nela número e norma.
        # A IA acusar "não sustentada" ali (ex.: «Nenhum estudo incluído é
        # brasileiro», que é verdade) não trava o artigo.
        sem_citacao = not CITACAO.search(frase) and not re.search(r"\[\d{1,3}\]", frase)
        if tipo in ESSENCIAIS_IA and not (tipo == "nao_sustentada" and sem_citacao):
            aceitos.append(texto)
            registro.append({"origem": "auditor de IA", "regra": tipo, "trecho": frase[:200],
                             "decisao": "aceito", "motivo": str(p.get("explicacao", ""))[:200]})
        else:
            pendencias.append(texto)
            registro.append({"origem": "auditor de IA", "regra": tipo, "trecho": frase[:200],
                             "decisao": "aviso", "motivo": str(p.get("explicacao", ""))[:200]})
    return aceitos, pendencias, registro


def gerar(tema: str, fontes: list[dict], llm: Callable,
          eixo: str = "clinico", tem_brasil: bool | None = None) -> dict:
    """Devolve {"titulo", "markdown" (com [n]), "aprovado", "relatorio"}.
    Levanta ValueError quando não há evidência suficiente: sem fonte, sem artigo.

    `eixo` é o pilar editorial, e decide quanto resultado numérico é
    exigido -- ver o bloco O RIGOR É POR PILAR. O padrão é o pilar mais
    rigoroso, para que esquecer de passar o eixo erre para o lado de não
    escrever."""
    base_legal, glossario = _cfg("base_legal.json"), _cfg("glossario.json")
    lidas = preparar(fontes)
    fatos, descartados = extrair(tema, fontes, lidas, llm, glossario)
    # Conta SÓ a chave "normas". O fallback para o dicionário inteiro
    # seria fail-open: contaria "verificado_em", "aviso" e companhia como
    # se fossem leis, e um artigo jurídico com a base legal vazia passaria.
    normas_na_base = len(base_legal.get("normas") or ())
    ok, motivo = suficiente(fatos, eixo, normas_na_base)
    if not ok:
        _diario("Sem evidência suficiente",
                "%s · pilar %s" % (motivo, normalizar(eixo).strip() or "clinico"),
                "erro")
        raise ValueError("Não escrevo este artigo: %s. Tente o tema com outras palavras "
                         "(de preferência em inglês) ou cole links de estudos com texto completo." % motivo)
    # ── FICHAS E FUNDO ──────────────────────────────────── (01/12/2026)
    #   As fichas dizem ao redator o que cada [n] É; o fundo dá o que
    #   dizer entre um fato e outro. Ver O REDATOR PRECISA SABER DE
    #   ONDE VEM CADA FATO, acima, e soul_saber.py.
    #
    #   Nada aqui pode derrubar a geração: banco indisponível devolve
    #   lista vazia, e o redator volta a trabalhar como trabalhava --
    #   pior, mas de pé.
    fichas = []
    for f in fontes:
        n = fontes.index(f) + 1
        desenho, forca, rotulo = "outro", 0, ""
        try:
            import soul_saber as _sb
            desenho, forca = _sb.classificar(f)
            rotulo = _sb.ROTULO.get(desenho, "") or ("norma vigente conferida"
                                                     if desenho == "norma" else "")
        except Exception:
            pass
        fichas.append({"n": n, "titulo": f.get("titulo"), "ano": f.get("ano"),
                       "veiculo": f.get("periodico") or f.get("fonte"),
                       "desenho": desenho, "forca": forca, "rotulo": rotulo})
    fortes = [x for x in fichas if x["forca"] >= 4]
    _diario("Força da evidência",
            "%d fonte(s) forte(s) de %d — %s" % (
                len(fortes), len(fichas),
                ", ".join(sorted({x["rotulo"] for x in fortes})) or "nenhuma revisão nem ensaio"),
            "ok" if fortes else "aviso")

    fundo = []
    try:
        import soul_saber as _sb
        _sb.carregar_canone()
        _sb.guardar_fontes(fontes, tema)
        fundo = _sb.consultar(tema, {str(f.get("url") or "") for f in fontes})
        _diario("Banco de saber",
                "%d passagem(ns) de fundo · acervo: %s"
                % (len(fundo), _sb.resumo_do_banco()), "ok" if fundo else "aviso")
    except Exception as erro:
        _diario("Banco de saber", "indisponível (%s) — sigo sem fundo"
                % str(erro)[:80], "aviso")

    # ── ESPELHO (ordem 3) ──────────────────────────────── (13/12/2026)
    if tem_brasil is None:
        try:
            import soul_auditor as _aud
            tem_brasil = _aud.fontes_tem_brasil(fontes)
        except ImportError:
            tem_brasil = True
    esp = espelho(tema, fatos, fichas, llm, bool(tem_brasil))
    contexto = {"tem_brasil": bool(tem_brasil), "espelho": esp,
                "desenho": {x["n"]: x["desenho"] for x in fichas}}
    # O TEMA PEDE DADO? (13/12) Sem nenhum fato com número, o texto vira
    # opinião bem escrita. Não bloqueia (história e direito não têm
    # número), mas o Fred precisa saber antes de publicar.
    com_numero = [f for f in fatos
                  if {x for x in numeros(f["texto"]) if not (1900 <= x <= 2100)}]
    if not com_numero:
        _diario("Sem dado numérico",
                "nenhuma fonte selecionada traz número (quantos pacientes, quanto custa, quantas "
                "ações). O texto vai descrever, não medir", "aviso")

    correcoes, tentativas = None, 0
    historico: list[dict] = []          # apontamentos de todas as tentativas
    while True:
        tentativas += 1
        art = redigir(tema, fatos, base_legal, glossario, llm,
                      fichas, fundo, correcoes, esp)
        aud = auditar_codigo(art, fatos, base_legal, glossario, contexto)
        ia = auditar_ia(art, fatos, llm)
        ia_aceitos, ia_pendencias, registro_ia = classificar_apontamentos(
            ia.get("problemas", []), art.get("markdown", ""))
        if "problemas" not in ia:          # auditor de IA quebrou: segue como antes
            ia_pendencias = ia["criticos"]
        # ══════════════════════════════════════════════════════════════
        # REGRA BLOQUEIA; OPINIÃO ACONSELHA                (01/12/2026)
        # ══════════════════════════════════════════════════════════════
        #
        #   Antes: `criticos = aud + ia`, e `aprovado = not criticos`.
        #   Qualquer objeção do auditor de IA reprovava o artigo para
        #   sempre.
        #
        #   O problema é que isso é inalcançável por construção. O
        #   `auditar_codigo` compara o texto com os fatos: ele acha
        #   erro quando existe erro, e para de achar quando o erro é
        #   corrigido. O `auditar_ia` é juízo de modelo sem referência
        #   objetiva — ele SEMPRE encontra algo a objetar, e muda de
        #   opinião entre rodadas. No teste de hoje a contagem dele foi
        #   4, depois 13, depois 5, sobre o mesmo material.
        #
        #   Um portão que sempre acha algo sempre barra. O artigo saía
        #   [REVISAR] mesmo quando a objeção era um falso positivo —
        #   e um "REVISAR" que aparece em todo artigo deixa de informar
        #   qualquer coisa ao Fred.
        #
        #   Agora cada um faz o que sabe fazer:
        #     auditar_codigo  determinístico, conferível contra os
        #                     fatos -> BLOQUEIA.
        #     auditar_ia      opinião, sem verdade de referência ->
        #                     entra no laço de correção (o redator
        #                     tenta atender) e, se persistir, vira
        #                     apontamento para o Fred ler, não trava.
        #
        #   Nada fica escondido: o que o auditor de IA disse e não foi
        #   atendido vai no relatório, com o rótulo, e aparece no
        #   rascunho. Quem decide publicar é uma pessoa.
        # (13/12) Ordem 4: o essencial apontado pela IA, com a frase
        # existindo no texto, também bloqueia. O resto segue como conselho.
        criticos = aud["criticos"] + ia_aceitos
        pendencias_ia = ia_pendencias
        apontamentos = ([{"origem": "regra", "regra": r, "trecho": t, "decisao": "aceito",
                          "motivo": "regra conferida pelo código"} for r, t in aud.get("regras", [])]
                        + registro_ia)
        historico += [dict(a, tentativa=tentativas) for a in apontamentos]
        avisos = aud["avisos"] + ia["avisos"]
        _diario("Auditor (tentativa %d)" % tentativas,
                "%d erro(s) de regra, %d apontamento(s) do auditor de IA"
                % (len(criticos), len(pendencias_ia)),
                "ok" if not criticos else "aviso")
        if (not criticos and not pendencias_ia) or tentativas > MAX_CORRECOES:
            break
        # O redator tenta atender os dois na próxima volta.
        correcoes = criticos + pendencias_ia
    for a in apontamentos[:8]:
        _diario("Apontamento %s" % a["decisao"],
                "%s (%s): %s" % (a["regra"], a["origem"], a["trecho"][:140]),
                {"aceito": "erro", "recusado": "nota"}.get(a["decisao"], "aviso"))
    rel = {"versao": VERSAO, "eixo": normalizar(eixo).strip() or "clinico",
           "minimo_resultados": minimo_de_resultados(eixo),
           "fatos": fatos, "descartados": descartados, "criticos": criticos,
           "pendencias_ia": pendencias_ia, "apontamentos": apontamentos,
           "apontamentos_historico": historico,
           "sem_dado_numerico": not com_numero,
           "espelho": esp,
           "avisos": avisos, "tentativas": tentativas, "palavras": aud["palavras"],
           "limite_palavras": art.get("limite_palavras"),
           "fichas": fichas, "fontes_fortes": len(fortes),
           "fundo_usado": [{"titulo": p.get("titulo"), "especie": p.get("especie")}
                           for p in fundo],
           "fontes_texto_completo": sum(1 for f in lidas if f.get("texto_completo"))}
    return {"titulo": str(art.get("titulo") or "").strip(), "markdown": para_colchetes(art.get("markdown", ""), fatos),
            "aprovado": not criticos, "relatorio": rel}
