# Venure.com.br - Tecnologia
"""O BANCO DE SABER DO PROJETO SOUL — fundo verificado para o redator dissertar
Venure · venure.com.br · 01/12/2026

═══════════════════════════════════════════════════════════════════════
POR QUE ISTO NASCEU
═══════════════════════════════════════════════════════════════════════

    O redator do Soul recebia, e só, uma lista de fatos atomizados:

        {"id":"T4","tipo":"resultado","texto":"Pessoas tinham mais
         chance de relatar ausência completa de vômito."}

    Trinta frases assim, mais a ordem "use APENAS os FATOS numerados".
    Com isso ele não tinha como saber que T4 vem de uma revisão
    sistemática da Cochrane e T21 de um relato de um paciente só; não
    tinha como dizer o que é náusea induzida por quimioterapia, por que
    ensaios de 1975 a 1991 envelheceram, o que a ondansetrona mudou.

    E não era permissão que faltava: era MATERIAL. Um redator que só
    pode reencadear frases soltas produz lista, não texto. Nenhuma
    instrução de "escreva fluido" vence a falta do que dizer entre um
    fato e o outro.

    O Fred resumiu melhor do que eu: "mesmo com poucas evidências, o
    agente precisa ter a capacidade de dissertar sobre o assunto".

═══════════════════════════════════════════════════════════════════════
A DISTINÇÃO QUE SUSTENTA TUDO: EVIDÊNCIA ≠ FUNDO
═══════════════════════════════════════════════════════════════════════

    Soltar o redator para "escrever com o que ele sabe" devolveria a
    alucinação que o pipeline inteiro existe para impedir. Então o
    banco guarda DUAS coisas que nunca se misturam:

    EVIDÊNCIA  o que um estudo achou. Carrega número, desfecho, efeito.
               Vem do resumo ou do texto da fonte, com procedência.
               Pode sustentar afirmação clínica — citando a fonte.

    FUNDO      o que o assunto É. Definição, mecanismo, história,
    (cânone)   contexto regulatório, por que o tema importa.
               NUNCA pode sustentar achado, número, eficácia ou
               segurança. Serve para a prosa de ligação: a frase que
               situa o leitor antes de o dado chegar.

    Essa parede é o que torna o banco seguro. O redator ganha o que
    dizer entre os fatos sem ganhar licença para inventar fato. E o
    auditor fiscaliza a parede: frase com número tem de citar
    evidência, nunca fundo.

═══════════════════════════════════════════════════════════════════════
DE ONDE VEM O CONTEÚDO
═══════════════════════════════════════════════════════════════════════

    1. SOZINHO, A CADA BUSCA. Todo artigo colhe resumos do PubMed e da
       OpenAlex. Esses resumos são texto verificado de fonte real, e
       hoje eram jogados fora no fim da execução. Agora ficam. Depois
       de vinte artigos o banco conhece o acervo de cannabis que o
       Soul já leu — e um tema com três fontes hoje encontra fundo de
       buscas antigas sobre o mesmo mecanismo.

       É o ponto principal: o banco se alimenta do próprio trabalho,
       sem ninguém curar nada e sem inventar nada.

    2. À MÃO, O CÂNONE. O que resumo não dá: o que é o sistema
       endocanabinoide, o que a RDC nº 1.015/2026 mudou, por que o
       proibicionismo brasileiro começou na imprensa. Vem no
       `soul_config/canone.json`, conferido pelo Fred, e cada entrada
       diz sua procedência.

    O que NÃO entra: texto gerado por IA. Nada que o próprio Bigode
    escreveu volta para cá. Modelo que aprende do que ele mesmo
    escreveu amplifica o próprio erro, e um erro que entra no fundo
    reaparece em todos os artigos seguintes parecendo consolidado.

═══════════════════════════════════════════════════════════════════════
POR QUE SQLITE FTS5, E NÃO O CHROMA QUE JÁ EXISTE
═══════════════════════════════════════════════════════════════════════

    O `chroma_db` do projeto tem 5.566 trechos na coleção "cannabis" —
    e, conferido em 01/12, o que está indexado ali é a DOCUMENTAÇÃO do
    projeto: `COMO_USAR_TEMPLATES.md`, `START-AQUI.md`. Não há
    conhecimento de cannabis nenhum. Apontar o redator para lá daria
    fundo sobre como usar templates.

    Além disso o Chroma precisa do modelo de embeddings carregado, e o
    Soul roda no Python portátil do projeto, onde um import que falha
    em silêncio já custou um dia de caça (ver `perfis_modal.py`).

    O FTS5 vem na biblioteca padrão do Python, dá ranqueamento BM25 de
    verdade, e um banco de alguns milhares de resumos é pequeno para
    ele. Zero dependência nova, zero coisa para instalar, e funciona no
    primeiro arranque.
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any

PASTA = Path(__file__).resolve().parent
BANCO = PASTA / "memoria" / "soul" / "saber.sqlite3"
CANONE = PASTA / "soul_config" / "canone.json"

# Quanto fundo o redator recebe. Mais do que isto empurra os FATOS para
# o fim da janela, e o que fica longe do fim pesa menos na redação.
MAX_FUNDO = 9
MAX_CHARS_FUNDO = 700


# ── palavras que não discriminam nada neste acervo ───────────────────
#   Todo registro fala de cannabis: buscar "cannabis" devolve o banco
#   inteiro em ordem aleatória. O mesmo vale para o vocabulário de
#   artigo científico.
_VAZIAS = frozenset("""
a o as os um uma de do da dos das em no na nos nas e ou para por com sem
sobre entre ate apos como que qual quais quando onde seu sua ao aos pela
pelo the of and for with from this that was were been are is in on to by
cannabis cannabic canabis canabinoide canabinoides cannabinoid cannabinoids
estudo estudos study studies artigo artigos paciente pacientes patient
patients resultado resultados result results uso usos use used using
efeito efeitos effect effects tratamento tratamentos treatment
""".split())


def _sem_acento(t: Any) -> str:
    t = unicodedata.normalize("NFKD", str(t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _termos(texto: str) -> list[str]:
    palavras = []
    for p in re.findall(r"[a-z0-9]{4,}", _sem_acento(texto)):
        if p not in _VAZIAS and p not in palavras:
            palavras.append(p)
    return palavras


# ── o banco ──────────────────────────────────────────────────────────
def _abrir() -> sqlite3.Connection:
    BANCO.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(BANCO)
    c.executescript("""
        CREATE TABLE IF NOT EXISTS registros (
            chave     TEXT PRIMARY KEY,   -- url|canone:id — impede duplicata
            sempre    INTEGER DEFAULT 0,  -- cânone que entra em TODO artigo
            especie   TEXT NOT NULL,      -- 'evidencia' ou 'fundo'
            titulo    TEXT,
            ano       TEXT,
            veiculo   TEXT,
            url       TEXT,
            desenho   TEXT,               -- revisao_sistematica, ensaio, ...
            texto     TEXT NOT NULL,
            busca     TEXT,               -- 'termos' do texto, para o FTS
            visto_em  TEXT
        );
        CREATE INDEX IF NOT EXISTS i_especie ON registros(especie);
    """)
    # O FTS vai numa tabela à parte e indexa `busca`, que já vem sem
    # acento e sem palavra vazia. Assim a consulta não depende de
    # tokenizer com unicode61/remove_diacritics, que varia de build
    # para build do SQLite -- e varia justamente no Python portátil.
    c.executescript("""
        CREATE VIRTUAL TABLE IF NOT EXISTS busca_fts
            USING fts5(chave UNINDEXED, busca);
    """)
    # `CREATE TABLE IF NOT EXISTS` não acrescenta coluna a tabela que já
    # existe: um banco criado antes de hoje ficaria sem `sempre` e toda
    # consulta quebraria. O ALTER é tentado e ignorado se já estiver lá.
    try:
        c.execute("ALTER TABLE registros ADD COLUMN sempre INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    return c


def _desenho_do_estudo(titulo: str, resumo: str, veiculo: str = "") -> str:
    """Classifica a força do estudo pelo que ele diz de si mesmo.

    Isto não é juízo meu sobre o mérito: é a hierarquia de evidência que
    qualquer revisor usa. Importa porque o redator precisa saber que uma
    revisão Cochrane e um relato de um paciente não pesam igual — sem
    isso ele deu uma seção inteira a um estudo de prevalência e tratou
    um relato de caso como se fosse ensaio.

    ONDE O SINAL VALE, E ONDE NÃO VALE                     (01/12/2026)
        A primeira versão juntava título e resumo num texto só e
        procurava a palavra em qualquer lugar. No teste de hoje isso
        classificou "Medical marijuana: more questions than answers"
        como ENSAIO CLÍNICO — porque o resumo, que é de opinião,
        MENCIONA ensaios clínicos.
        Esse erro é pior que cosmético: ele mandaria o redator tratar
        um texto de opinião como evidência forte, que é exatamente o
        engano que este classificador existe para impedir.

        Agora: desenho forte (revisão sistemática, ensaio) só é
        reconhecido no TÍTULO, no nome do VEÍCULO ou numa frase em que
        o estudo fala de si mesmo ("we randomized", "neste ensaio").
        Resumo de revisão cita ensaio alheio o tempo todo; título, não.
        Desenho fraco continua valendo em qualquer lugar — errar para
        baixo tira força de quem talvez merecesse, e isso é seguro;
        errar para cima dá autoridade a quem não tem."""
    tit = _sem_acento(titulo)
    veic = _sem_acento(veiculo)
    res = _sem_acento(resumo)
    forte = tit + " || " + veic                 # onde o sinal forte conta
    tudo = forte + " || " + res

    # O estudo falando de si mesmo, mesmo que no resumo.
    proprio = re.search(
        r"\b(we|this study|this trial|the present (study|trial)|here we)\b[^.]{0,60}"
        r"\b(randomi[sz]ed|allocated|assigned|double.?blind)"
        r"|\b(neste|neste estudo|no presente estudo)\b[^.]{0,60}\brandomiz", res)

    # ── A DIRETRIZ VEM ANTES DE TUDO ──────────────────── (01/12/2026)
    #   Uma diretriz da ASCO, da NCCN ou um consenso da MASCC é o que
    #   um hub de EDUCAÇÃO mais precisa citar: é a leitura que um corpo
    #   de especialistas já fez de toda a evidência, com grau de
    #   recomendação. Vale mais, para o leitor do Soul, que um ensaio
    #   isolado — e o classificador não a reconhecia, então ela caía
    #   como "revisão narrativa", de força 2.
    if re.search(r"\b(guideline|guidelines|diretriz|diretrizes|consensus"
                 r"|consenso|recommendations of|practice parameter"
                 r"|asco|nccn|mascc|esmo|conitec)\b", forte):
        return "diretriz"
    if re.search(r"\b(cochrane|systematic review|systematic reviews|meta.?analy"
                 r"|revisao sistematica|metanalise)", forte):
        return "revisao_sistematica"
    if re.search(r"\b(randomi[sz]ed|randomizado|double.?blind|duplo.?cego"
                 r"|placebo.?controlled)", forte) or proprio:
        return "ensaio_randomizado"
    if re.search(r"\b(clinical trial|ensaio clinico|open.?label|crossover)", forte):
        return "ensaio_clinico"
    # ── daqui para baixo, o sinal vale em qualquer lugar ──
    if re.search(r"\b(case report|case reports|case series|relato de caso"
                 r"|serie de casos|a case of)", tudo):
        return "relato_de_caso"
    if re.search(r"\b(in vitro|in vivo|mice|mouse|rats?\b|murine|camundong"
                 r"|zebrafish|cell line)", tudo):
        return "pre_clinico"
    if re.search(r"\b(cohort|coorte|cross.?sectional|transversal|survey"
                 r"|observational|registry|prevalence|prevalencia)", tudo):
        return "observacional"
    if re.search(r"\b(review|revisao|narrative|overview|perspective"
                 r"|monograph|commentary|editorial|questions than answers)", tudo):
        return "revisao_narrativa"
    return "outro"


# Ordem de força. O redator recebe isto por escrito.
FORCA = {
    "diretriz": 7, "revisao_sistematica": 6, "ensaio_randomizado": 5, "ensaio_clinico": 4,
    "observacional": 3, "revisao_narrativa": 2, "relato_de_caso": 1,
    "pre_clinico": 1, "outro": 0,
}

ROTULO = {
    "diretriz": "diretriz clínica ou consenso de especialistas",
    "revisao_sistematica": "revisão sistemática / metanálise",
    "ensaio_randomizado": "ensaio clínico randomizado",
    "ensaio_clinico": "ensaio clínico (sem randomização descrita)",
    "observacional": "estudo observacional",
    "revisao_narrativa": "revisão narrativa",
    "relato_de_caso": "relato ou série de casos",
    "pre_clinico": "estudo pré-clínico (animal ou laboratório)",
    "outro": "desenho não identificado",
}


def classificar(fonte: dict) -> tuple[str, int]:
    """(desenho, força) de uma fonte. Base jurídica tem trilha própria."""
    if fonte.get("vigencia") or fonte.get("fonte") == "ANVISA":
        return "norma", 6
    d = _desenho_do_estudo(str(fonte.get("titulo") or ""),
                           str(fonte.get("resumo") or "")[:2500],
                           str(fonte.get("periodico") or ""))
    return d, FORCA.get(d, 0)


# ── 1. GUARDAR ───────────────────────────────────────────────────────
def guardar_fontes(fontes: list[dict], tema: str = "") -> int:
    """Acumula os resumos colhidos nesta busca. Chamado a cada artigo.

    Texto de fonte real, nunca texto que o Bigode escreveu. Repetir a
    mesma URL não duplica: a chave primária resolve."""
    novos = 0
    try:
        c = _abrir()
    except Exception:
        return 0
    try:
        for f in fontes or []:
            url = str(f.get("url") or "").strip()
            resumo = str(f.get("resumo") or "").strip()
            if not url or len(resumo) < 120:
                continue
            if f.get("gerado_por_ia"):      # cinto de segurança explícito
                continue
            desenho, _ = classificar(f)
            corpo = " ".join(str(f.get(k) or "") for k in ("titulo", "resumo"))
            busca = " ".join(_termos(corpo + " " + tema))
            try:
                # `cur.rowcount`, e NÃO `conexao.total_changes`: o
                # segundo é cumulativo na conexão, então depois da
                # primeira inserção bem-sucedida ele fica verdadeiro
                # para sempre -- e o índice do FTS ganharia uma linha
                # repetida por cada fonte já conhecida, inflando o
                # ranqueamento das fontes mais revistas.
                cur = c.execute("""INSERT OR IGNORE INTO registros
                    (chave,especie,titulo,ano,veiculo,url,desenho,texto,busca,visto_em)
                    VALUES (?,'evidencia',?,?,?,?,?,?,?,datetime('now'))""",
                                (url, str(f.get("titulo") or ""), str(f.get("ano") or ""),
                                 str(f.get("periodico") or f.get("fonte") or ""), url,
                                 desenho, resumo[:6000], busca))
                if cur.rowcount == 1:
                    c.execute("INSERT INTO busca_fts (chave,busca) VALUES (?,?)",
                              (url, busca))
                    novos += 1
            except Exception:
                continue
        c.commit()
    finally:
        c.close()
    return novos


def carregar_canone() -> int:
    """Lê o soul_config/canone.json para dentro do banco. Idempotente."""
    if not CANONE.is_file():
        return 0
    try:
        dados = json.loads(CANONE.read_text(encoding="utf-8"))
    except Exception:
        return 0
    c = _abrir()
    n = 0
    try:
        for e in dados.get("entradas") or []:
            ident = str(e.get("id") or "").strip()
            texto = str(e.get("texto") or "").strip()
            if not ident or len(texto) < 40:
                continue
            chave = "canone:" + ident
            busca = " ".join(_termos(" ".join(
                [str(e.get("assunto") or ""), texto,
                 " ".join(str(x) for x in (e.get("palavras") or []))])))
            # O cânone PODE ser corrigido: aqui ele é substituído, ao
            # contrário da evidência, que é imutável porque é de fora.
            c.execute("DELETE FROM registros WHERE chave=?", (chave,))
            c.execute("DELETE FROM busca_fts WHERE chave=?", (chave,))
            c.execute("""INSERT INTO registros
                (chave,sempre,especie,titulo,ano,veiculo,url,desenho,texto,busca,visto_em)
                VALUES (?,?,'fundo',?,?,?,?,'canone',?,?,datetime('now'))""",
                      (chave, 1 if e.get("sempre") else 0,
                       str(e.get("assunto") or ident), str(e.get("ano") or ""),
                       str(e.get("procedencia") or ""), str(e.get("url") or ""),
                       texto[:6000], busca))
            c.execute("INSERT INTO busca_fts (chave,busca) VALUES (?,?)", (chave, busca))
            n += 1
        c.commit()
    finally:
        c.close()
    return n


# ── 2. CONSULTAR ─────────────────────────────────────────────────────
def consultar(tema: str, urls_em_uso: set[str] | None = None,
              k: int = MAX_FUNDO) -> list[dict]:
    """Passagens de FUNDO para o redator — cânone primeiro, depois o
    acervo já lido.

    `urls_em_uso` são as fontes DESTE artigo: elas já chegam ao redator
    como FATOS conferidos, com trecho literal. Repeti-las como fundo
    faria o mesmo material entrar duas vezes com dois estatutos
    diferentes, e o redator citaria o fundo onde devia citar o fato."""
    termos = _termos(tema)
    if not termos:
        return []
    fora = urls_em_uso or set()
    try:
        c = _abrir()
    except Exception:
        return []
    saida: list[dict] = []
    vistos: set[str] = set()

    def juntar(linhas) -> bool:
        """Acrescenta e diz se já encheu. Devolver duplicata seria gastar
        uma das poucas vagas de fundo com algo que o redator já leu."""
        for tit, ano, veic, url, des, txt, esp in linhas:
            ch = str(url or tit)
            if ch in vistos or (url and url in fora):
                continue
            vistos.add(ch)
            saida.append({"especie": esp, "titulo": tit, "ano": ano,
                          "veiculo": veic, "url": url, "desenho": des,
                          "texto": str(txt)[:MAX_CHARS_FUNDO]})
            if len(saida) >= k:
                return True
        return False

    COLUNAS = ("r.titulo, r.ano, r.veiculo, r.url, r.desenho, r.texto, r.especie")
    try:
        # ── O CÂNONE PERMANENTE VEM PRIMEIRO, SEM DEPENDER DE CASAR ──
        #   Entradas como "para quem o Soul escreve", "o que um texto de
        #   saúde não pode fazer" e "como se lê a força de um estudo" não
        #   são sobre um tema: são sobre COMO escrever qualquer tema. Se
        #   dependessem do BM25 casar palavra, entrariam por acaso — e no
        #   teste de hoje não entraram no artigo de fotoperíodo nenhuma
        #   vez, que é exatamente onde o tom se perde.
        try:
            if juntar(c.execute(
                    "SELECT %s FROM registros r WHERE r.sempre=1 LIMIT ?" % COLUNAS,
                    (k,)).fetchall()):
                return saida
        except Exception:
            pass
        # OR, não AND: tema com cinco palavras raramente casa todas, e
        # casar todas é o jeito mais fácil de um banco cheio responder
        # vazio. O BM25 ordena; quem casou pouco cai sozinho.
        consulta = " OR ".join('"%s"' % t for t in termos[:10])
        for especie in ("fundo", "evidencia"):
            try:
                linhas = c.execute("""
                    SELECT %s
                      FROM busca_fts f
                      JOIN registros r ON r.chave = f.chave
                     WHERE busca_fts MATCH ? AND r.especie = ?
                       AND COALESCE(r.sempre,0) = 0
                     ORDER BY bm25(busca_fts) LIMIT ?
                """ % COLUNAS, (consulta, especie, k * 3)).fetchall()
            except Exception:
                linhas = []
            if juntar(linhas):
                return saida
    finally:
        c.close()
    return saida


def resumo_do_banco() -> dict:
    try:
        c = _abrir()
    except Exception:
        return {"evidencia": 0, "fundo": 0}
    try:
        d = dict(c.execute("SELECT especie, COUNT(*) FROM registros "
                           "GROUP BY especie").fetchall())
    except Exception:
        d = {}
    finally:
        c.close()
    return {"evidencia": int(d.get("evidencia", 0)), "fundo": int(d.get("fundo", 0))}
