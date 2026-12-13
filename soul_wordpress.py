#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Venure.com.br - Tecnologia
"""Soul: pesquisa educacional, rascunhos WordPress e kit social.

A biblioteca não publica artigos. A publicação é uma operação separada, com
confirmação explícita no método publicar_rascunho(). Credenciais ficam fora do
repositório, em arquivo de usuário com permissões restritas, ou no ambiente.
A pesquisa não fabrica fontes: PubMed é consultado pela API pública; URLs
ANVISA/SciELO/DOI são fornecidas e verificadas pelo usuário.
"""
from __future__ import annotations

import datetime as _dt
import html as _html
import json
import os
import re
import secrets
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

BASE = Path(__file__).resolve().parent
USER_HOME = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CONFIG_HOME") or Path.home())
CONFIG_PATH = Path(os.environ.get("SOUL_CONNECTIONS_PATH") or
                   os.environ.get("SOUL_WP_CONFIG") or
                   (USER_HOME / "Bigode" / "conexoes.json"))
LEGACY_CONFIG_PATH = USER_HOME / "Bigode" / "soul_wordpress.json"
DEFAULT_OUTPUT = BASE / "memoria" / "soul"
HTTP_TIMEOUT = 20
MAX_ABSTRACT = 5000

_LOCK = threading.RLock()
_JOBS: dict[str, dict[str, Any]] = {}


def _safe_site(value: str) -> str:
    p = urllib.parse.urlsplit(str(value or "").strip())
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise ValueError("O WordPress deve usar uma URL HTTPS válida, sem usuário/senha embutidos.")
    host = p.hostname.lower()
    if not (host == "projetosoul.com.br" or host.endswith(".projetosoul.com.br")):
        raise ValueError("Por segurança, a conexão desta tela aceita apenas projetosoul.com.br.")
    path = p.path.rstrip("/")
    return urllib.parse.urlunsplit(("https", p.netloc, path, "", ""))


def _ler_config() -> dict[str, Any]:
    try:
        whole = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(whole, dict):
            whole = {}
    except (OSError, ValueError, TypeError):
        whole = {}
    d = whole.get("soul_wordpress") if isinstance(whole.get("soul_wordpress"), dict) else {}
    if not d:
        try:
            legacy = json.loads(LEGACY_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(legacy, dict):
                d = legacy
        except (OSError, ValueError, TypeError):
            pass
    # Variáveis de ambiente prevalecem; nenhum endpoint recebe a senha.
    d["url"] = os.environ.get("SOUL_WP_URL", d.get("url", ""))
    d["usuario"] = os.environ.get("SOUL_WP_USER", d.get("usuario", ""))
    d["application_password"] = os.environ.get(
        "SOUL_WP_APP_PASSWORD", d.get("app_password", d.get("application_password", "")))
    d["pasta_saida"] = os.environ.get("SOUL_OUTPUT_DIR", d.get("pasta_saida", str(DEFAULT_OUTPUT)))
    d["categorias"] = d.get("categorias") if isinstance(d.get("categorias"), list) else []
    return d


def _resumo_config(d: dict[str, Any] | None = None) -> dict[str, Any]:
    d = d or _ler_config()
    return {"ok": True, "configurado": bool(d.get("url") and d.get("usuario") and d.get("application_password")),
            "url": d.get("url", ""), "usuario": d.get("usuario", ""),
            "senha_guardada": bool(d.get("application_password")),
            "pasta_saida": d.get("pasta_saida", str(DEFAULT_OUTPUT)),
            "segredo_exibido": False}


def estado() -> dict[str, Any]:
    return _resumo_config()


def salvar_config(dados: dict[str, Any]) -> dict[str, Any]:
    """Guardar credenciais de aplicação num arquivo local (não no config.json)."""
    dados = dados if isinstance(dados, dict) else {}
    anterior = _ler_config()
    url = str(dados.get("url", anterior.get("url", ""))).strip()
    usuario = str(dados.get("usuario", anterior.get("usuario", ""))).strip()
    senha = str(dados.get("app_password", dados.get("application_password", "")))
    if senha == "(guardado)" or not senha:
        senha = str(anterior.get("application_password", ""))
    pasta = str(dados.get("pasta_saida", anterior.get("pasta_saida", str(DEFAULT_OUTPUT)))).strip()
    if url:
        url = _safe_site(url)
    if len(usuario) > 200 or len(senha) > 500:
        raise ValueError("Usuário ou senha de aplicação acima do limite permitido.")
    if pasta:
        pasta = str(Path(pasta).expanduser().resolve())
    categorias = dados.get("categorias", anterior.get("categorias", []))
    try:
        categorias = sorted({int(x) for x in categorias if int(x) > 0})[:50]
    except (TypeError, ValueError):
        raise ValueError("Seleção de categorias WordPress inválida.") from None
    novo = {"url": url, "usuario": usuario, "app_password": senha,
            "pasta_saida": pasta or str(DEFAULT_OUTPUT), "categorias": categorias,
            "ativo": bool(dados.get("ativo", anterior.get("ativo", True)))}
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".json.tmp")
    try:
        whole = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(whole, dict): whole = {}
    except (OSError, ValueError, TypeError):
        whole = {}
    whole["soul_wordpress"] = novo
    tmp.write_text(json.dumps(whole, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(CONFIG_PATH)
    try:
        os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass
    return _resumo_config({**novo, "application_password": senha})


def _auth_headers(cfg: dict[str, Any]) -> dict[str, str]:
    import base64
    raw = (str(cfg.get("usuario") or "") + ":" +
           str(cfg.get("application_password") or "").replace(" ", "")).encode("utf-8")
    return {"Authorization": "Basic " + base64.b64encode(raw).decode("ascii"),
            "User-Agent": "BigodeIA-Soul/1.0", "Accept": "application/json"}


def _wp_request(method: str, endpoint: str, payload: dict[str, Any] | None = None,
                *, cfg: dict[str, Any] | None = None, raw: bytes | None = None,
                content_type: str = "application/json", extra_headers: dict[str, str] | None = None,
                timeout: int = HTTP_TIMEOUT) -> Any:
    cfg = cfg or _ler_config()
    if not (cfg.get("url") and cfg.get("usuario") and cfg.get("application_password")):
        raise RuntimeError("WordPress não configurado. Informe URL, usuário e Application Password.")
    base = _safe_site(cfg["url"]).rstrip("/") + "/wp-json/wp/v2"
    if not endpoint.startswith("/") or ".." in endpoint:
        raise ValueError("Rota WordPress inválida.")
    body = raw if raw is not None else (
        json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None)
    headers = _auth_headers(cfg)
    headers["Content-Type"] = content_type
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(base + endpoint, data=body, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
            data = r.read(8_000_000)
            ctype = r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        # Nunca ecoar resposta que possa conter dados confidenciais; limite e higienize.
        detail = re.sub(r"[\r\n\t]+", " ", exc.read(1000).decode("utf-8", "replace"))
        raise RuntimeError("WordPress recusou a requisição (HTTP %s): %s" % (exc.code, detail[:250])) from None
    if "json" in ctype.lower() or (data[:1] in (b"{", b"[")):
        try:
            return json.loads(data.decode("utf-8", "replace"))
        except ValueError:
            pass
    return data


def testar_conexao() -> dict[str, Any]:
    cfg = _ler_config()
    if not (cfg.get("url") and cfg.get("usuario") and cfg.get("application_password")):
        return {"ok": False, "configurado": False, "mensagem": "Informe as credenciais para testar."}
    try:
        user = _wp_request("GET", "/users/me?context=edit", cfg=cfg)
        if not isinstance(user, dict) or not user.get("id"):
            return {"ok": False, "configurado": True, "mensagem": "A API respondeu, mas não confirmou a conta autenticada."}
        categories = _wp_request("GET", "/categories?context=edit&per_page=100&hide_empty=false", cfg=cfg)
        if not isinstance(categories, list): categories = []
        return {"ok": True, "configurado": True, "usuario": user.get("name", ""),
                "id": int(user["id"]),
                "categorias_selecionadas": [int(x) for x in (cfg.get("categorias") or []) if str(x).isdigit()],
                "categorias": [{"id": int(c.get("id") or 0), "nome": str((c.get("name") or "")[:120])}
                               for c in categories if c.get("id")],
                "mensagem": "WordPress autenticado; categorias carregadas; publicação não foi realizada."}
    except Exception as exc:
        return {"ok": False, "configurado": True, "mensagem": str(exc)[:300]}


class _TextOnly(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts: list[str] = []; self.hidden = 0
    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style", "noscript", "svg"):
            self.hidden += 1
        if not self.hidden and tag.lower() in ("p", "div", "li", "br", "h1", "h2", "h3"):
            self.parts.append(" ")
    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style", "noscript", "svg") and self.hidden:
            self.hidden -= 1
        if not self.hidden and tag.lower() in ("p", "div", "li", "br", "h1", "h2", "h3"):
            self.parts.append(" ")
    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _html_text(value: str, limit: int = 12000) -> str:
    parser = _TextOnly(); parser.feed(value or "")
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    return text[:limit]


def _http_json(url: str, timeout: int = HTTP_TIMEOUT,
               allowed_roots: list[str] | None = None) -> Any:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Fonte externa deve usar HTTPS e não pode incluir credenciais.")
    roots = [str(x).lower().lstrip(".") for x in (allowed_roots or [parsed.hostname])]
    class _ScopedRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            target = urllib.parse.urlsplit(newurl)
            host = (target.hostname or "").lower()
            if target.scheme != "https" or not any(host == r or host.endswith("." + r) for r in roots):
                raise ValueError("Redirecionamento bloqueado para domínio fora da lista permitida.")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    req = urllib.request.Request(url, headers={"User-Agent": "BigodeIA-Soul/1.0 (educational research)",
                                               "Accept": "application/json,text/html;q=0.8"})
    opener = urllib.request.build_opener(_ScopedRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    # NOVA TENTATIVA EM FALHA PASSAGEIRA                       (13/12/2026)
    #   O PubMed recusa rajadas (erro 429) e as bases publicas oscilam
    #   (500/502/503, tempo esgotado). Antes, um tropeco desses virava
    #   "nenhuma fonte" sem aviso. Agora: ate 3 tentativas, com pausa
    #   crescente. Erro definitivo (404, endereco bloqueado) sai na hora.
    ultimo: Exception | None = None
    for tentativa in range(3):
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.read(2_000_000), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            ultimo = exc
            if exc.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            ultimo = exc
        time.sleep(1.2 * (tentativa + 1))
    raise ultimo if ultimo else RuntimeError("Falha de rede sem detalhe.")


def _anvisa_host(url: str) -> bool:
    p = urllib.parse.urlsplit(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and host in ("gov.br", "www.gov.br") and "/anvisa/" in p.path.lower()


def buscar_pubmed(consulta: str, limite: int = 12) -> list[dict[str, Any]]:
    consulta = str(consulta or "").strip()
    if not consulta:
        raise ValueError("Informe o tema de pesquisa.")
    limite = max(1, min(20, int(limite)))
    term = urllib.parse.quote(consulta + " AND (" + str(_dt.date.today().year - 12) + ":3000[dp])")
    # ══════════════════════════════════════════════════════════════════
    # RELEVÂNCIA, NÃO DATA                                  (01/12/2026)
    # ══════════════════════════════════════════════════════════════════
    #
    #   MEDIDO HOJE, MESMA CONSULTA, MESMO LIMITE
    #   ("chemotherapy induced nausea vomiting cannabinoid")
    #
    #     sort=date       10 resultados, 9 deles de 2026, quase todos
    #                     revisão narrativa e comentário, mais um
    #                     relato de caso sobre capsaicina tópica.
    #
    #     sort=relevance  a diretriz "Cannabis and Cannabinoids in
    #                     Adults With Cancer: ASCO Guideline" (JCO,
    #                     2024), o ensaio "Oral Cannabis Extract for
    #                     Secondary Prevention of Chemotherapy-Induced
    #                     Nausea" (JCO, 2024) e uma revisão sistemática
    #                     do BMC Psychiatry.
    #
    #   POR QUE ISSO EXPLICA OS ARTIGOS FRACOS
    #       Ordenar por data pede ao PubMed o que saiu por último, e o
    #       que sai por último num tema maduro é sobretudo revisão e
    #       opinião — porque ensaio grande é raro e diretriz é mais
    #       rara ainda. O pipeline vinha, portanto, pedindo
    #       sistematicamente a evidência mais fraca disponível, e
    #       depois eu culpava o redator pelo texto raso.
    #
    #       Para um hub de EDUCAÇÃO a ordem certa é relevância: o
    #       leitor precisa do que se sabe com mais firmeza, não do que
    #       foi publicado anteontem. A janela de 12 anos continua
    #       cortando o que envelheceu.
    url = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&retmode=json"
           "&sort=relevance&retmax=%d&term=%s" % (limite, term))
    raw, _ = _http_json(url, allowed_roots=["ncbi.nlm.nih.gov"])
    ids = (json.loads(raw.decode("utf-8", "replace")).get("esearchresult") or {}).get("idlist", [])
    if not ids:
        return []
    fetch = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&retmode=xml&id=" +
             ",".join(urllib.parse.quote(str(x), safe="") for x in ids))
    xml, _ = _http_json(fetch, allowed_roots=["ncbi.nlm.nih.gov"])
    # Parse XML with stdlib; no external entities are resolved by ElementTree.
    import xml.etree.ElementTree as ET
    root = ET.fromstring(xml)
    out = []
    for node in root.findall(".//PubmedArticle"):
        pmid = (node.findtext(".//PMID") or "").strip()
        title = " ".join("".join(node.find(".//ArticleTitle").itertext()).split()) if node.find(".//ArticleTitle") is not None else ""
        abstract = " ".join(" ".join("".join(a.itertext()).split())
                            for a in node.findall(".//Abstract/AbstractText"))
        year = (node.findtext(".//PubDate/Year") or "")
        if not year:
            year = (node.findtext(".//PubDate/MedlineDate") or "")[:4]
        journal = (node.findtext(".//Journal/Title") or "")
        if pmid and title:
            out.append({"fonte": "PubMed", "pmid": pmid, "titulo": title[:600],
                        "ano": year[:4], "periodico": journal[:250],
                        "resumo": abstract[:MAX_ABSTRACT],
                        "url": "https://pubmed.ncbi.nlm.nih.gov/%s/" % pmid})
    return out


def buscar_fontes_manuais(urls: list[str]) -> list[dict[str, Any]]:
    fontes = []
    for raw_url in (urls or [])[:15]:
        url = str(raw_url or "").strip()
        if not url:
            continue
        if not url.startswith("http://") and not url.startswith("https://"):
            url = "https://" + url
        p = urllib.parse.urlsplit(url)
        if not p.hostname or p.username or p.password:
            continue
        host = p.hostname.lower()

        # Caso 1: DOI
        if host in ("doi.org", "dx.doi.org"):
            try:
                doi = urllib.parse.unquote(p.path.lstrip("/"))
                crossref = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/")
                raw, ctype = _http_json(crossref, allowed_roots=["crossref.org"])
                msg = json.loads(raw.decode("utf-8", "replace")).get("message") or {}
                title = " ".join(msg.get("title") or [])[:600]
                summary = _html_text(msg.get("abstract") or "", MAX_ABSTRACT)
                year = str((msg.get("published-print") or msg.get("published-online") or {}).get("date-parts", [[""]])[0][0])
                fontes.append({
                    "fonte": "SciELO/DOI",
                    "titulo": title or url,
                    "ano": year or str(_dt.datetime.now().year),
                    "resumo": summary or ("Publicação científica indexada sob DOI " + doi),
                    "url": "https://doi.org/" + urllib.parse.quote(doi, safe="/"),
                    "pmid": ""
                })
            except Exception:
                pass
            continue

        # Caso 2: URL direta do PubMed
        if "pubmed.ncbi.nlm.nih.gov" in host:
            m_pmid = re.search(r"/(\d{5,9})", p.path)
            if m_pmid:
                try:
                    f_pmid = buscar_pubmed(m_pmid.group(1), 1)
                    if f_pmid:
                        fontes.extend(f_pmid)
                        continue
                except Exception:
                    pass

        # Caso 3: Qualquer link de artigo da web (Notícias, Revistas, ANVISA, SciELO, Portais)
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
                }
            )
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                raw_bytes = resp.read(2_000_000)
                raw_text = raw_bytes.decode("utf-8", "replace")

            m_tit = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw_text)
            title = _html.unescape(re.sub(r"<[^>]+>", " ", m_tit.group(1))).strip()[:600] if m_tit else ""

            m_desc = re.search(r'(?i)description[^">]*content="([^"]+)"', raw_text)
            desc = _html.unescape(m_desc.group(1)).strip() if m_desc else ""

            texto_limpo = _html_text(raw_text, 15000)
            resumo = desc if desc and len(desc) >= 80 else texto_limpo[:MAX_ABSTRACT]

            if not title:
                title = "Artigo em " + host.replace("www.", "")
            if not resumo:
                resumo = "Conteúdo consultado a partir de " + url

            nome_fonte = "ANVISA" if _anvisa_host(url) else ("SciELO" if "scielo" in host else host.replace("www.", ""))
            fontes.append({
                "fonte": nome_fonte,
                "titulo": title,
                "ano": str(_dt.datetime.now().year),
                "resumo": resumo[:MAX_ABSTRACT],
                "url": url,
                "pmid": ""
            })
        except Exception:
            pass
    return fontes


def buscar_openalex(consulta: str, limite: int = 8) -> list[dict[str, Any]]:
    """Busca na OpenAlex. Cobre o que o PubMed não cobre.

    POR QUE ESTE COLETOR EXISTE                              (04/10/2026)
        O PubMed indexa literatura biomédica. Agronomia, história, ciência
        social e direito simplesmente não estão lá -- buscar "história da
        cannabis no Brasil" no PubMed devolve farmacologia, e o artigo sai
        com fontes que não falam do assunto. A OpenAlex é multidisciplinar,
        pública e sem autenticação obrigatória.

    O ABSTRACT VEM DE CABEÇA PARA BAIXO
        A OpenAlex não guarda o resumo como texto. Guarda
        `abstract_inverted_index`: um dicionário palavra -> lista de
        posições. Reconstruir é ordenar por posição. Se eu simplesmente
        juntasse as chaves, sairia uma salada de palavras com cara de
        resumo -- pior que resumo vazio, porque passaria no teste de
        "tem resumo?" do coletar_fontes e iria para o prompt do modelo.
    """
    consulta = str(consulta or "").strip()
    if not consulta:
        return []
    limite = max(1, min(int(limite or 8), 25))
    # O mailto é pedido pela OpenAlex para uso educado da API pública; sem
    # ele a chamada cai na fila lenta. Não é credencial e não é segredo.
    url = ("https://api.openalex.org/works?search=%s&per_page=%d"
           "&mailto=contato@venure.com.br"
           % (urllib.parse.quote(consulta), limite))
    raw, _ = _http_json(url, allowed_roots=["openalex.org"])
    dados = json.loads(raw.decode("utf-8", "replace"))

    saida: list[dict[str, Any]] = []
    recusadas: list[tuple[str, str]] = []   # (veiculo, motivo) — ver o filtro
    for w in (dados.get("results") or []):
        if not isinstance(w, dict):
            continue

        # Reconstrução do abstract a partir do índice invertido.
        resumo = ""
        idx = w.get("abstract_inverted_index")
        if isinstance(idx, dict):
            posicoes: list[tuple[int, str]] = []
            for palavra, onde in idx.items():
                if isinstance(onde, list):
                    for pos in onde:
                        if isinstance(pos, int):
                            posicoes.append((pos, str(palavra)))
            if posicoes:
                posicoes.sort(key=lambda x: x[0])
                resumo = " ".join(p for _, p in posicoes)

        titulo = str(w.get("title") or w.get("display_name") or "").strip()
        if not titulo:
            continue

        # Resumo curto não serve para fundamentar artigo. Melhor descartar
        # a fonte do que mandar ao modelo uma linha solta que ele vai
        # "completar" por conta própria.
        if len(resumo) < 120:
            continue

        doi = str(w.get("doi") or "").strip()
        alvo = doi or str((w.get("ids") or {}).get("openalex") or "")
        if not alvo.startswith("http"):
            continue

        loc = w.get("primary_location") or {}
        fonte_pub = (loc.get("source") or {}) if isinstance(loc, dict) else {}
        periodico = str(fonte_pub.get("display_name") or "").strip()

        # ── FILTRO DE QUALIDADE ─────────────────────────── (27/11/2026)
        #
        #   Esta função aceitava QUALQUER coisa que a OpenAlex devolvesse.
        #   Um artigo clínico do hub acabou "fundamentado" em TCC de
        #   graduação, anais de faculdade e revista de revisão por pares
        #   fraca -- e o rodapé anunciava "9 fontes verificadas".
        #
        #   O defeito é meu e é de definição: eu tratei "o link existe"
        #   como sinônimo de "a fonte presta". Para um médico prescritor,
        #   que é justamente o público que o Soul quer, uma monografia
        #   citada como evidência destrói o portal inteiro.
        #
        #   Agora cada resultado é julgado antes de entrar. O que é
        #   descartado fica contado, não some calado: o diário informa.
        motivo = _qualidade_recusa(w, periodico, doi)
        if motivo:
            recusadas.append((periodico or titulo[:40], motivo))
            continue

        saida.append({
            "fonte": "OpenAlex",
            "titulo": titulo[:300],
            "ano": str(w.get("publication_year") or "s.d."),
            "periodico": periodico[:160],
            "pmid": "",
            "url": alvo,
            "resumo": resumo[:MAX_ABSTRACT],
            "peso": _peso_da_fonte(w, periodico),
        })

    # Revisão sistemática e ensaio clínico primeiro; o resto depois.
    saida.sort(key=lambda f: -f.get("peso", 0))
    if recusadas:
        try:
            import soul_diario
            soul_diario.anotar(
                "Fontes recusadas por qualidade",
                "; ".join("%s (%s)" % (p[:34], m) for p, m in recusadas[:5]),
                "aviso")
        except Exception:
            pass
    return saida


# ── QUEM NÃO ENTRA, E POR QUÊ ───────────────────────────────── (27/11/2026)
#
#   Lista curta, conferida à mão, com o motivo de cada nome. Nenhuma
#   destas é "ruim" em absoluto -- várias publicam trabalho honesto. O
#   ponto é outro: nenhuma serve como EVIDÊNCIA CLÍNICA num texto que um
#   médico vai ler. Para história e cultura, a conversa é outra; por isso
#   o bloqueio vale só quando a revisão por pares é o que sustenta a
#   afirmação, e o peso (abaixo) cuida do resto.
_VEICULOS_FRACOS = (
    "research, society and development", "research society and development",
    "brazilian journal of health review", "recima21",
    "revista educacao em saude", "revista educação em saúde",
    "anais de medicina", "anais do", "anais da",
    "brazilian journal of development", "brazilian journal of implantology",
    "revista ibero-americana de humanidades",
)
# Repositório institucional: guarda TCC, dissertação e tese junto com
# artigo. Sem DOI de periódico, não dá para saber o que é — e TCC citado
# como evidência clínica foi um dos achados da crítica.
_REPOSITORIOS = ("la referencia", "lareferencia", "repositorio", "repositório",
                 "biblioteca digital", "dspace", "oasisbr")

_TIPOS_RECUSADOS = ("dissertation", "thesis", "paratext", "editorial",
                    "letter", "erratum", "retraction")

# Peso: o que sustenta afirmação clínica vem primeiro.
_SINAIS_FORTES = (("systematic review", 6), ("meta-analysis", 6),
                  ("metanalise", 6), ("randomized controlled", 5),
                  ("randomised controlled", 5), ("randomized", 4),
                  ("cochrane", 6), ("clinical trial", 4), ("cohort", 3))


def _qualidade_recusa(w: dict, periodico: str, doi: str) -> str:
    """Devolve o motivo da recusa, ou "" se a fonte passa."""
    p = _simples_texto(periodico)
    if w.get("is_retracted"):
        return "retratado"
    tipo = str(w.get("type") or "").lower()
    if tipo in _TIPOS_RECUSADOS:
        return "tipo %s" % tipo
    if any(m in p for m in _VEICULOS_FRACOS):
        return "veiculo de revisao por pares fraca"
    if any(m in p for m in _REPOSITORIOS) and not doi:
        return "repositorio sem DOI (pode ser TCC)"
    if not periodico and not doi:
        return "sem periodico e sem DOI"
    return ""


def _peso_da_fonte(w: dict, periodico: str) -> int:
    alvo = _simples_texto(" ".join([
        str(w.get("title") or ""), periodico,
        str((w.get("primary_location") or {}).get("source", {}).get("display_name") or "")]))
    peso = 0
    for marca, valor in _SINAIS_FORTES:
        if marca in alvo:
            peso = max(peso, valor)
    ids = w.get("ids") or {}
    if ids.get("pmid"):
        peso += 3           # indexado no PubMed/MEDLINE
    if (w.get("primary_location") or {}).get("source", {}).get("is_in_doaj"):
        peso += 1
    try:
        peso += min(int(w.get("cited_by_count") or 0) // 40, 3)
    except (TypeError, ValueError):
        pass
    return peso


def _simples_texto(t: Any) -> str:
    s = unicodedata.normalize("NFKD", str(t or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s.lower()).strip()


def buscar_europepmc(consulta: str, limite: int = 10) -> list[dict[str, Any]]:
    """Busca na Europe PMC (EMBL-EBI). Terceira base, publica e sem chave.

    POR QUE ESTA BASE ENTROU                                 (13/12/2026)
        O PubMed sozinho falhava calado: um erro 429 ou uma consulta mal
        traduzida e o artigo parava em "Achei so 1 estudo". A Europe PMC
        indexa o PubMed inteiro e mais preprints, PMC e parte da SciELO, e
        ja devolve o resumo junto -- uma chamada so, sem o vai-e-volta do
        esearch/efetch. Se o NCBI tropeca, o tema nao fica sem fonte.
    """
    consulta = str(consulta or "").strip()
    if not consulta:
        return []
    limite = max(1, min(int(limite or 10), 25))
    q = "(" + consulta + ") AND HAS_ABSTRACT:y AND PUB_YEAR:[%d TO 3000]" % (_dt.date.today().year - 15)
    url = ("https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&resultType=core"
           "&pageSize=%d&query=%s" % (limite, urllib.parse.quote(q)))
    raw, _ = _http_json(url, allowed_roots=["ebi.ac.uk"])
    dados = json.loads(raw.decode("utf-8", "replace"))
    saida: list[dict[str, Any]] = []
    for w in ((dados.get("resultList") or {}).get("result") or []):
        if not isinstance(w, dict):
            continue
        titulo = _html_text(str(w.get("title") or ""), 600).rstrip(".")
        resumo = _html_text(str(w.get("abstractText") or ""), MAX_ABSTRACT)
        if not titulo or len(resumo) < 120:
            continue
        pmid = str(w.get("pmid") or "").strip()
        doi = str(w.get("doi") or "").strip()
        if pmid.isdigit():
            alvo = "https://pubmed.ncbi.nlm.nih.gov/%s/" % pmid
        elif doi:
            alvo = "https://doi.org/" + urllib.parse.quote(doi, safe="/")
        else:
            src, ident = str(w.get("source") or ""), str(w.get("id") or "")
            if not (src.isalnum() and ident.replace("-", "").isalnum()):
                continue
            alvo = "https://europepmc.org/article/%s/%s" % (src, ident)
        periodico = str((((w.get("journalInfo") or {}).get("journal") or {}).get("title")) or "")
        saida.append({
            "fonte": "PubMed" if pmid.isdigit() else "Europe PMC",
            "titulo": titulo[:600], "ano": str(w.get("pubYear") or "s.d.")[:4],
            "periodico": periodico[:250], "pmid": pmid if pmid.isdigit() else "",
            "doi": doi[:200], "url": alvo, "resumo": resumo,
        })
    return saida


# ── BASE JURÍDICA E REGULATÓRIA ──────────────────────────────── (04/10/2026)
#
#   Direito não tem API de busca confiável e aberta como o PubMed. Então
#   estes diplomas entram de uma lista fechada, escrita à mão e conferida.
#
#   O QUE EU NÃO ESCREVI AQUI, E POR QUE
#       A diretriz pedia "precedentes do STJ (6ª e 5ª Turmas)". Pesquisei
#       antes de escrever e descobri que o caso principal -- 6ª Turma,
#       julgado em 14/06/2022, relator Min. Rogerio Schietti Cruz -- corre
#       EM SEGREDO DE JUSTIÇA. Não existe número público de processo.
#
#       Se eu tivesse escrito um número de Habeas Corpus de cabeça, ele
#       seria falso E impossível de conferir. Jurisprudência inventada num
#       artigo público sobre auto-cultivo não é deslize de formatação: é a
#       pessoa confiando numa garantia que não existe.
#
#       Então cito o que é verificável: o Informativo de Jurisprudência
#       n. 742, a notícia oficial do STJ, e o AgRg no RHC 153.768/MG, que
#       tem número público.
#
#   Nenhuma entrada aqui afirma direito adquirido. Todas descrevem a norma
#   ou a decisão, que é o que um hub educativo pode fazer.
FONTES_JURIDICAS: list[dict[str, Any]] = [
    {
        "fonte": "ANVISA",
        # ⚠ NORMA REVOGADA — fica aqui só como história    (27/11/2026)
        #   Eu escrevi esta entrada em 04/10/2026 descrevendo a RDC 327
        #   como a regra em vigor. Ela não era: a RDC nº 1.015/2026
        #   revogou a 327 e passou a valer em 04/05/2026.
        #
        #   Um artigo do hub saiu em 26/11 tratando a 327 como vigente, e
        #   a crítica externa acertou. A alucinação jurídica não veio do
        #   modelo: veio desta lista, escrita à mão e deixada a envelhecer.
        #   O modelo fez o que mandamos -- usou SOMENTE as fontes dadas.
        #
        #   Mantida de propósito, marcada como revogada, porque artigo de
        #   marco regulatório precisa contar o que mudou. Apagar faria o
        #   histórico desaparecer e o erro voltar por outro caminho.
        "vigencia": "REVOGADA em 04/05/2026 pela RDC nº 1.015/2026",
        "titulo": "RDC nº 327/2019 (REVOGADA) — regra anterior de fabricação, importação, prescrição e dispensação de produtos de Cannabis",
        "ano": "2019",
        "periodico": "Diário Oficial da União",
        "pmid": "",
        # Texto oficial completo em PDF. A URL que eu havia escrito antes
        # (gov.br/anvisa/.../cannabis/legislacao) dava 404: era caminho
        # plausível que eu inventei, e só apareceu porque testei.
        "url": "https://bvsms.saude.gov.br/bvs/saudelegis/anvisa/2019/rdc0327_09_12_2019.pdf",
        "resumo": "ATENÇÃO: NORMA REVOGADA. A RDC nº 327/2019 criou a categoria de 'produto de Cannabis' e definiu requisitos de fabricação, importação, controle de qualidade, prescrição, dispensação e fiscalização, em caráter transitório e excepcional. Foi REVOGADA pela RDC nº 1.015/2026, em vigor desde 04/05/2026. Só cite a 327 no passado, para descrever o que mudou — nunca como regra atual. Petições protocoladas antes de 04/05/2026 seguem analisadas pela 327, por regra de transição.",
    },
    {
        # A REGRA DE HOJE                                   (27/11/2026)
        "fonte": "ANVISA",
        "vigencia": "EM VIGOR desde 04/05/2026",
        # (13/12) Título com a mesma redação da base legal conferida: a
        # RDC define requisitos para o PRODUTO. "Autorização ... para uso"
        # no título virou, no primeiro artigo real, "a RDC autoriza
        # produtos para uso medicinal" -- o erro que a análise proíbe.
        "titulo": "RDC nº 1.015/2026 — requisitos de fabricação, importação, comercialização, prescrição e dispensação de produtos de Cannabis para uso medicinal humano (substitui a RDC 327/2019)",
        "ano": "2026",
        "periodico": "Diário Oficial da União",
        "pmid": "",
        "url": "https://anvisalegis.datalegis.net/action/ActionDatalegis.php?acao=abrirTextoAto&codTipo=&cod_menu=1696&cod_modulo=134&desItem=&desItemFim=&numeroAto=00001015&orgao=RDC%2FDC%2FANVISA%2FMS&pesquisa=true&seqAto=000&tipo=RDC&valorAno=2026",
        "resumo": "Resolução da Diretoria Colegiada que passou a reger a autorização sanitária para fabricação e importação de produtos de Cannabis destinados ao uso medicinal humano, revogando a RDC nº 327/2019. Em vigor desde 04 de maio de 2026. Integra um conjunto de cinco RDCs publicadas pela ANVISA em fevereiro de 2026 que tratam de cultivo, pesquisa, fabricação e uso medicinal. Qualquer afirmação sobre o marco regulatório brasileiro ATUAL deve partir desta norma, e não da 327.",
    },
    {
        # A DECISÃO QUE PUXOU A REGULAMENTAÇÃO              (27/11/2026)
        #   Esta é CIVIL/administrativa (1ª Seção, IAC 16) e trata de
        #   cânhamo industrial para fins medicinais e farmacêuticos. Não
        #   confundir com o salvo-conduto PENAL da 6ª Turma, logo abaixo:
        #   são decisões diferentes, de seções diferentes, sobre coisas
        #   diferentes. Essa confusão é fonte comum de erro em texto de
        #   divulgação.
        "fonte": "STJ",
        "vigencia": "Tese fixada; prazo de regulamentação prorrogado até 31/03/2026",
        "titulo": "REsp 2.024.250/PR — IAC 16, Primeira Seção, j. 13/11/2024: cânhamo industrial para fins exclusivamente medicinais e farmacêuticos",
        "ano": "2024",
        "periodico": "Superior Tribunal de Justiça — Incidente de Assunção de Competência",
        "pmid": "",
        "url": "https://www.stj.jus.br/sites/portalp/Paginas/Comunicacao/Noticias/2025/11112025-Prazo-para-regulamentacao-do-cultivo-medicinal-da-cannabis-e-prorrogado-ate-31-de-marco.aspx",
        "resumo": "A Primeira Seção do STJ, em incidente de assunção de competência (IAC 16), assentou que empresas podem obter autorização sanitária para o cultivo de cânhamo industrial com finalidade exclusivamente medicinal e farmacêutica, e fixou prazo para que a União e a ANVISA editassem a regulamentação. O prazo original foi sucessivamente prorrogado: para 30/09/2025 e, por fim, para 31/03/2026. É a decisão que deu origem ao pacote de resoluções de 2026 — e é distinta do salvo-conduto penal concedido pela Sexta Turma em habeas corpus a pacientes para cultivo doméstico.",
    },
    {
        "fonte": "ANVISA",
        "titulo": "RDC nº 660/2022 — importação de produto derivado de Cannabis por pessoa física",
        "ano": "2022",
        "periodico": "Diário Oficial da União",
        "pmid": "",
        # Página de serviço da própria União, confirmada respondendo 200.
        "url": "https://www.gov.br/pt-br/servicos/solicitar-autorizacao-para-importacao-excepcional-de-produtos-a-base-de-canabidiol",
        "resumo": "Resolução que define os critérios e os procedimentos para a importação, por pessoa física e para uso próprio, de produto derivado de Cannabis mediante prescrição de profissional legalmente habilitado, para tratamento de saúde, substituindo a regra anterior sobre autorização excepcional de importação.",
    },
    {
        "fonte": "Presidência da República",
        "titulo": "Lei nº 11.343/2006, art. 2º, parágrafo único — autorização de plantio para fins medicinais ou científicos",
        "ano": "2006",
        "periodico": "Legislação Federal",
        "pmid": "",
        "url": "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2006/lei/l11343.htm",
        "resumo": "A Lei de Drogas proíbe o plantio e a cultura de vegetais controlados, mas o parágrafo único do art. 2º ressalva expressamente que a União pode autorizar o plantio, a cultura e a colheita desses vegetais exclusivamente para fins medicinais ou científicos, em local e prazo predeterminados e sob fiscalização. É esta ressalva, vigente há décadas e sem regulamentação específica, que fundamenta boa parte do debate judicial sobre cultivo medicinal no Brasil.",
    },
    {
        "fonte": "STJ",
        "titulo": "Informativo de Jurisprudência n. 742 — salvo-conduto para cultivo doméstico de Cannabis sativa para fins medicinais (6ª Turma, j. 14/06/2022, Rel. Min. Rogerio Schietti Cruz)",
        "ano": "2022",
        "periodico": "Superior Tribunal de Justiça — Informativo de Jurisprudência",
        "pmid": "",
        "url": "https://www.stj.jus.br/sites/portalp/Paginas/Comunicacao/Noticias/14062022-Sexta-Turma-da-salvo-conduto-para-pacientes-cultivarem-Cannabis-com-fim-medicinal.aspx",
        "resumo": "A Sexta Turma do STJ, por unanimidade, concedeu salvo-conduto em habeas corpus preventivo a três pacientes para o cultivo doméstico de Cannabis sativa destinado à produção artesanal de óleo para uso próprio e exclusivamente terapêutico, com prescrição médica e autorização da ANVISA para importação. O colegiado assentou a atipicidade penal da conduta à luz do princípio da lesividade e registrou a ausência de regulamentação específica da matéria. O processo tramita em segredo de justiça, razão pela qual não há número público de autos; a referência verificável é o Informativo n. 742, de 27/06/2022.",
    },
    {
        "fonte": "STJ",
        "titulo": "AgRg no RHC 153.768/MG — 6ª Turma, julgado em 28/06/2022",
        "ano": "2022",
        "periodico": "Superior Tribunal de Justiça",
        "pmid": "",
        "url": "https://www.lexml.gov.br/urn/urn:lex:br:superior.tribunal.justica;turma.6:acordao;rhc:2022-06-28;153768-2188541",
        "resumo": "Agravo regimental em recurso em habeas corpus julgado pela Sexta Turma do STJ no mesmo contexto do cultivo de Cannabis sativa com finalidade medicinal. Diferentemente do caso do Informativo n. 742, este acórdão tem número público de autos, o que permite consulta direta e verificação independente do teor da decisão.",
    },
    {
        "fonte": "STJ",
        "titulo": "Novas concessões de salvo-conduto para cultivo de Cannabis com fins medicinais (2023)",
        "ano": "2023",
        "periodico": "Superior Tribunal de Justiça — Notícias",
        "pmid": "",
        "url": "https://www.stj.jus.br/sites/portalp/Paginas/Comunicacao/Noticias/2023/07062023-Ministros-do-STJ-concedem-salvo-condutos-para-o-cultivo-de-cannabis-com-fins-medicinais.aspx",
        "resumo": "Registro oficial do STJ sobre a continuidade da orientação firmada em 2022, com novas concessões de salvo-conduto para cultivo de Cannabis com finalidade medicinal exclusiva. Demonstra que a decisão de 2022 não foi isolada, mas também não equivale a súmula ou a tese vinculante: cada caso segue sendo analisado individualmente.",
    },
    {
        # FATO NOVO, DE 2026 — achado na pesquisa, não estava na diretriz
        #   Sem esta entrada, todo artigo do pilar jurídico descreveria o
        #   quadro de 2022/2023 e diria que a matéria "carece de
        #   regulamentação específica" -- afirmação que deixou de ser
        #   verdadeira. Fonte desatualizada num hub educativo não é lacuna:
        #   é informação errada com aparência de pesquisa.
        "fonte": "ANVISA",
        "titulo": "ANVISA aprova regras que cumprem decisão do STJ para produção de cannabis medicinal (2026)",
        "ano": "2026",
        "periodico": "Agência Nacional de Vigilância Sanitária — Notícias",
        "pmid": "",
        "url": "https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa/2026/anvisa-aprova-por-unanimidade-regras-que-cumprem-decisao-do-stj-para-producao-de-cannabis-medicinal",
        "resumo": "Deliberação unânime da Diretoria Colegiada da ANVISA aprovando regras destinadas a cumprir decisão do Superior Tribunal de Justiça relativa à produção de cannabis para fins medicinais. É o desenvolvimento que altera o quadro descrito nas decisões de 2022 e 2023, nas quais o próprio STJ registrava a ausência de regulamentação específica da matéria. Qualquer texto sobre o marco regulatório precisa considerar esta etapa, sob pena de descrever um cenário que já mudou.",
    },
]


# As palavras que decidem onde buscar. Comparadas sem acento, pelo mesmo
# motivo do soul_designer: marca escrita à mão nunca bate com texto real.
#   PALAVRA DE DOIS SENTIDOS NÃO SERVE DE MARCA             (04/10/2026)
#
#   O primeiro teste pegou dois erros, e os dois eram de ambiguidade:
#
#     "a REGULAÇÃO da homeostase"   -> caiu em jurídico por "regulacao"
#     "o MANEJO da dor crônica"     -> caiu em cultivo por "manejo"
#
#   Nos dois casos a palavra existe nos dois mundos. A correção tem duas
#   partes: tirar a marca solta e exigir a expressão ("manejo agronomico"),
#   e -- mais importante -- dar marcas próprias ao eixo clínico. Antes ele
#   era só o padrão, sem evidência positiva nenhuma, então qualquer palavra
#   ambígua ganhava sem ter contra quem competir.
#
#   Também saíram: "processo" (processo inflamatório), "cura" (cura do
#   câncer) e "fungo" (infecção fúngica). Todas apareciam em texto clínico.
_MARCAS_JURIDICO = (
    "anvisa", "rdc", "juridic", "legisla", "regulament", "regulacao sanitaria",
    "stj", "stf", "habeas corpus", "salvo-conduto", "salvo conduto",
    "jurisprud", "judicial", "judicializ", "direito", "decreto", "acordao",
    "portaria", "liminar", "crime", "descriminaliz", "marco regulatorio",
    "lei 11.343", "11343", "lei federal", "lei de drogas", "processo judicial",
    "associacao de pacientes", "autorizacao sanitaria",
)
_MARCAS_CULTIVO = (
    "cultivo", "cultivar", "plantio", "botanic", "agronom", "solo", "substrato",
    "nutriente", "nutricao mineral", "fotoperiodo", "estufa", "clone",
    "semente", "colheita", "secagem", "cura da flor", "fenotipo",
    "quimiotipo", "indoor", "outdoor", "irrigacao", "praga",
    "manejo agronomico", "manejo do solo", "manejo de praga", "poda",
    "horticultura", "fitotecnia", "ambiente controlado", "muda",
)
_MARCAS_CLINICO = (
    "dor cronica", "dor neuropatica", "ensaio clinico", "ensaios clinicos",
    "randomizado", "placebo", "coorte", "metanalise", "revisao sistematica",
    "eficacia", "paciente", "tratamento", "epilepsia", "espasticidade",
    "nausea", "quimioterapia", "oncologia", "paliativo", "dose", "posologia",
    "farmacolog", "farmacocinetica", "endocanabinoide", "receptor", "cb1",
    "cb2", "canabidiol", "cbd", "thc", "homeostase", "neurobiolog",
    "ansiedade", "sono", "insonia", "seguranca", "efeito adverso",
    "manejo da dor", "evidencia clinica",
)
_MARCAS_CULTURAL = (
    "historia", "historico", "cultura", "cultural", "sociedade", "social",
    "antropolog", "sociolog", "etnobotanic", "etnografia", "religios",
    "ritual", "tradicao", "colonial", "escravid", "proibicion", "estigma",
    "politica de drogas", "guerra as drogas", "midia", "imprensa", "arte",
    "literatura", "musica", "movimento social", "ativismo",
)


def _eixo_do_tema(consulta: str) -> str:
    """Devolve 'juridico', 'cultivo', 'cultural' ou 'clinico'."""
    alvo = unicodedata.normalize("NFKD", str(consulta or "").lower())
    alvo = "".join(c for c in alvo if not unicodedata.combining(c))
    pontos = {
        "juridico": sum(2 if " " in m else 1 for m in _MARCAS_JURIDICO if m in alvo),
        "cultivo": sum(2 if " " in m else 1 for m in _MARCAS_CULTIVO if m in alvo),
        "cultural": sum(2 if " " in m else 1 for m in _MARCAS_CULTURAL if m in alvo),
        # O clínico concorre em pé de igualdade. Ver o comentário das marcas:
        # sem isto, uma única palavra ambígua desviava o tema inteiro.
        "clinico": sum(2 if " " in m else 1 for m in _MARCAS_CLINICO if m in alvo),
    }
    melhor = max(pontos, key=lambda k: pontos[k])
    # Empate volta para clínico: é o eixo com a fonte mais forte (PubMed) e
    # o único que já estava em produção e testado.
    if pontos[melhor] <= 0 or pontos[melhor] == pontos["clinico"]:
        return "clinico"
    return melhor


_TERMOS_CANNABIS = re.compile(
    r"cannab|canab|maconha|marijuana|marihuana|c[aâ]nhamo|hemp|\bcbd\b|\bthc\b|"
    r"canabidiol|cannabidiol|tetra.?hidrocanabinol|endocanab|endocannab|fitocanab", re.I)


def _fonte_relevante(f: dict[str, Any]) -> bool:
    if f in FONTES_JURIDICAS or f.get("fonte") == "ANVISA" or f.get("manual"):
        return True
    texto = " ".join(str(f.get(k) or "") for k in ("titulo", "resumo"))
    return bool(_TERMOS_CANNABIS.search(texto))


# ══════════════════════════════════════════════════════════════════════
# O PUBMED NÃO LÊ PORTUGUÊS                                (01/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   MEDIDO HOJE, NO PUBMED DE VERDADE
#       "THC e náusea da quimioterapia: história de uso clínico e
#        limites da evidência"          ->  0 fontes
#       "THC chemotherapy induced nausea" ->  8 fontes
#       "dronabinol nabilone chemotherapy induced nausea vomiting"
#                                         ->  6 fontes, uma delas o
#                                             consenso da MASCC
#
#   O QUE ISSO CAUSAVA
#       O pilar clínico busca no PubMed primeiro. Com a frase em
#       português o PubMed devolvia ZERO, caía na rede de segurança da
#       OpenAlex -- que tem relevância multilíngue e devolve o que
#       existe em português sobre cannabis, não o que existe sobre o
#       tema. No teste de hoje voltaram quatro fontes: duas de direito,
#       uma de regulamentação e uma lista de "substâncias proibidas"
#       que junta THC a LSD, MDMA e psilocibina.
#
#       Nenhuma falava de náusea de quimioterapia. Todas passavam no
#       filtro, porque o filtro só pergunta se a fonte fala de cannabis.
#
#       E foi dessa quarta fonte que saiu o "THC como psicodélico" que o
#       crítico do Fred apontou: o redator de 7B leu a lista e copiou o
#       enquadramento. O artigo ruim não começou no redator. Começou
#       aqui, com uma busca que devolvia o assunto errado e um filtro
#       que não sabia qual era o assunto.
#
#   POR QUE O TRADUTOR É O PRÓPRIO MOTOR
#       Tabela de palavras não cobre tema que ninguém previu, e o
#       glossário do projeto tem 16 termos, quase todos de cânhamo
#       industrial. O motor novo traduz bem; e quando ele não está
#       disponível, a tabela abaixo ainda cobre o vocabulário comum.
#       Nos dois casos, se nada der certo a consulta original é usada
#       como era antes -- isto não pode ser um ponto novo de falha.
_PT_EN_BUSCA = {
    "nausea": "nausea", "nauseas": "nausea", "vomito": "vomiting",
    "vomitos": "vomiting", "quimioterapia": "chemotherapy",
    "dor": "pain", "dor cronica": "chronic pain",
    "neuropatica": "neuropathic", "neuropatia": "neuropathy",
    "sono": "sleep", "insonia": "insomnia", "apetite": "appetite",
    "epilepsia": "epilepsy", "convulsao": "seizure", "convulsoes": "seizures",
    "ansiedade": "anxiety", "depressao": "depression", "autismo": "autism",
    "esclerose multipla": "multiple sclerosis", "espasticidade": "spasticity",
    "parkinson": "parkinson", "alzheimer": "alzheimer",
    "cancer": "cancer", "tumor": "tumor", "paliativo": "palliative",
    "glaucoma": "glaucoma", "inflamacao": "inflammation",
    "seguranca": "safety", "efeito adverso": "adverse effects",
    "efeitos adversos": "adverse effects", "abstinencia": "withdrawal",
    "dependencia": "dependence", "tolerancia": "tolerance",
    "ensaio clinico": "randomized controlled trial",
    "revisao sistematica": "systematic review", "metanalise": "meta-analysis",
    "farmacocinetica": "pharmacokinetics", "farmacologia": "pharmacology",
    "receptor": "receptor", "endocanabinoide": "endocannabinoid",
    "terpeno": "terpene", "terpenos": "terpenes", "canabinoide": "cannabinoid",
    "canabinoides": "cannabinoids", "cultivo": "cultivation",
    "fotoperiodo": "photoperiod", "substrato": "substrate",
    "nutricao mineral": "mineral nutrition", "irrigacao": "irrigation",
    "colheita": "harvest", "secagem": "drying", "cura": "curing",
    "rendimento": "yield", "estufa": "greenhouse",
    "historia": "history", "proibicionismo": "prohibition",
    "politica de drogas": "drug policy", "uso tradicional": "traditional use",
}
# (13/12) Mais vocabulario: doencas, canabinoides, cultivo e cultura. So
# entram palavras que definem o ASSUNTO; "pacientes", "Brasil", "historia"
# ficaram de fora porque no PubMed cada palavra vira um E, e palavra
# generica so estreita a busca sem dizer do que ela trata.
for _pt, _en in {'dor cronica': 'chronic pain', 'dor neuropatica': 'neuropathic pain', 'dor oncologica': 'cancer pain', 'esclerose multipla': 'multiple sclerosis', 'esclerose lateral': 'amyotrophic lateral sclerosis', 'transtorno do espectro autista': 'autism', 'espectro autista': 'autism', 'cuidados paliativos': 'palliative care', 'sistema endocanabinoide': 'endocannabinoid system', 'estresse pos-traumatico': 'PTSD', 'estresse pos traumatico': 'PTSD', 'doenca de parkinson': 'parkinson', 'doenca de alzheimer': 'alzheimer', 'doenca de crohn': 'crohn', 'doencas inflamatorias intestinais': 'inflammatory bowel disease', 'sindrome de dravet': 'dravet', 'sindrome de lennox': 'lennox-gastaut', 'povos tradicionais': 'indigenous', 'povos indigenas': 'indigenous', 'politica de drogas': 'drug policy', 'guerra as drogas': 'war on drugs', 'saude mental': 'mental health', 'efeito entourage': 'entourage effect', 'efeito comitiva': 'entourage effect', 'sindrome de tourette': 'tourette', 'bexiga hiperativa': 'overactive bladder', 'artrite reumatoide': 'rheumatoid arthritis', 'lupus': 'lupus', 'transtorno bipolar': 'bipolar', 'uso adulto': 'recreational use', 'medicina veterinaria': 'veterinary', 'uso veterinario': 'veterinary', 'fibromialgia': 'fibromyalgia', 'ansiedade': 'anxiety', 'depressao': 'depression', 'insonia': 'insomnia', 'sono': 'sleep', 'epilepsia': 'epilepsy', 'convulsoes': 'seizures', 'convulsao': 'seizure', 'autismo': 'autism', 'parkinson': 'parkinson', 'alzheimer': 'alzheimer', 'demencia': 'dementia', 'enxaqueca': 'migraine', 'cefaleia': 'headache', 'artrite': 'arthritis', 'artrose': 'osteoarthritis', 'espasticidade': 'spasticity', 'esclerose': 'sclerosis', 'cancer': 'cancer', 'oncologia': 'oncology', 'tumor': 'tumor', 'tumores': 'tumor', 'quimioterapia': 'chemotherapy', 'nausea': 'nausea', 'nauseas': 'nausea', 'vomito': 'vomiting', 'vomitos': 'vomiting', 'apetite': 'appetite', 'caquexia': 'cachexia', 'inflamacao': 'inflammation', 'inflamatoria': 'inflammation', 'dor': 'pain', 'dores': 'pain', 'glaucoma': 'glaucoma', 'psoriase': 'psoriasis', 'dermatite': 'dermatitis', 'pele': 'skin', 'acne': 'acne', 'endometriose': 'endometriosis', 'menopausa': 'menopause', 'tpm': 'premenstrual', 'gestacao': 'pregnancy', 'gravidez': 'pregnancy', 'gestantes': 'pregnancy', 'amamentacao': 'breastfeeding', 'esporte': 'sport', 'exercicio': 'exercise', 'dependencia': 'dependence', 'abstinencia': 'withdrawal', 'alcoolismo': 'alcohol use disorder', 'opioides': 'opioid', 'opioide': 'opioid', 'tabagismo': 'tobacco', 'crack': 'crack cocaine', 'psicose': 'psychosis', 'esquizofrenia': 'schizophrenia', 'tdah': 'ADHD', 'tea': 'autism', 'tept': 'PTSD', 'toc': 'obsessive-compulsive', 'tourette': 'tourette', 'neuroprotecao': 'neuroprotection', 'neuroprotetor': 'neuroprotective', 'homeostase': 'homeostasis', 'endocanabinoide': 'endocannabinoid', 'endocanabinoides': 'endocannabinoid', 'anandamida': 'anandamide', 'terpenos': 'terpenes', 'terpeno': 'terpene', 'flavonoides': 'flavonoids', 'canabinoides': 'cannabinoid', 'fitocanabinoides': 'phytocannabinoid', 'cbg': 'CBG', 'cbn': 'CBN', 'thcv': 'THCV', 'cbda': 'CBDA', 'thca': 'THCA', 'interacoes': 'drug interactions', 'interacao': 'drug interaction', 'toxicidade': 'toxicity', 'microdosagem': 'microdosing', 'titulacao': 'titration', 'vaporizacao': 'vaporization', 'cultivo': 'cultivation', 'plantio': 'cultivation', 'canhamo': 'hemp', 'genetica': 'genetics', 'quimiotipo': 'chemotype', 'quimiotipos': 'chemotype', 'solo': 'soil', 'tricomas': 'trichomes', 'colheita': 'harvest', 'secagem': 'drying', 'estufa': 'greenhouse', 'indoor': 'indoor', 'organico': 'organic', 'africa': 'africa', 'escravidao': 'slavery', 'indigenas': 'indigenous', 'religiao': 'religion', 'ritual': 'ritual', 'rituais': 'ritual', 'estigma': 'stigma', 'proibicao': 'prohibition', 'proibicionismo': 'prohibition', 'legalizacao': 'legalization', 'farmacia': 'pharmacy', 'animais': 'veterinary', 'caes': 'dogs', 'gatos': 'cats', 'pets': 'veterinary', 'veterinaria': 'veterinary', 'memoria': 'memory', 'cognicao': 'cognition', 'cerebro': 'brain', 'intestino': 'gut', 'microbiota': 'microbiome', 'imunidade': 'immune', 'obesidade': 'obesity', 'diabetes': 'diabetes', 'metabolismo': 'metabolism', 'coracao': 'cardiovascular', 'cardiovascular': 'cardiovascular', 'hipertensao': 'hypertension', 'covid': 'COVID-19', 'hiv': 'HIV', 'estresse': 'stress', 'burnout': 'burnout', 'luto': 'grief', 'trauma': 'trauma', 'agitacao': 'agitation', 'bruxismo': 'bruxism', 'autoimune': 'autoimmune', 'neuropatia': 'neuropathy', 'migranea': 'migraine', 'zumbido': 'tinnitus', 'asma': 'asthma', 'colite': 'colitis'}.items():
    _PT_EN_BUSCA.setdefault(_pt, _en)

# Palavras que não ajudam numa busca e só diluem a relevância.
_RUIDO_BUSCA = frozenset("""
a o as os um uma de do da dos das em no na nos nas e ou para por com sem
sobre entre ate apos antes como que qual quais quando onde seu sua seus suas
este esta esses essas aquele aquela ao aos pela pelo pelos pelas
limites limite evidencia evidencias uso usos aplicacao aplicacoes
panorama visao geral introducao aspectos questao questoes caso casos
atual atuais novo nova novos novas principal principais
""".split())


def _sem_acento(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _consulta_cientifica(consulta: str, llm: Callable | None = None) -> str:
    """Devolve uma consulta em INGLÊS para o PubMed.

    Ordem: o motor traduz; se não houver motor ou a resposta não servir,
    a tabela traduz o que conhece; se nem isso render três palavras, a
    consulta original volta — o comportamento de antes."""
    original = str(consulta or "").strip()
    if not original:
        return original

    # 1. O motor. Resposta curta e verificável, ou descartada.
    if llm is not None:
        try:
            bruto = llm([
                {"role": "system", "content":
                 "Você converte um tema em palavras-chave de busca para o PubMed. "
                 "Responda SOMENTE as palavras-chave em inglês, separadas por espaço, "
                 "de 3 a 8 palavras. Sem aspas, sem operadores booleanos, sem explicação. "
                 "Use o termo técnico que a literatura usa (ex.: 'chemotherapy induced "
                 "nausea vomiting', 'dronabinol', 'nabilone')."},
                {"role": "user", "content": original}])
            cand = " ".join(str(bruto or "").split())
            # Tem de parecer consulta, não parecer resposta: sem acento,
            # sem pontuação de frase, curta. Modelo que explicou em vez de
            # responder cai fora aqui, e não contamina a busca.
            if (3 <= len(cand.split()) <= 10
                    and cand == _sem_acento(cand)
                    and not re.search(r"[.:;!?\"'()\[\]{}]", cand)):
                return _com_ancora(cand)
        except Exception:
            pass

    # 2. A tabela. Casa expressão de duas palavras antes de palavra solta.
    alvo = _sem_acento(original)
    achados: list[str] = []
    for pt in sorted(_PT_EN_BUSCA, key=len, reverse=True):
        if re.search(r"\b%s\b" % re.escape(pt), alvo):
            en = _PT_EN_BUSCA[pt]
            if en not in achados:
                achados.append(en)
    # Siglas e termos que já são iguais nas duas línguas entram direto.
    for p in re.findall(r"\b[\w-]+\b", alvo):
        if p in _RUIDO_BUSCA or len(p) < 3:
            continue
        if p in ("thc", "cbd", "cbg", "cbn", "rct") or p.startswith("cannab"):
            if p not in achados:
                achados.append(p)
    # (13/12) Bastava 1 palavra de assunto, nao 3. Com o limite de 3,
    # "Relatos de pacientes com fibromialgia" achava so "fibromyalgia" e
    # voltava em portugues para o PubMed, que devolvia zero.
    assunto = [a for a in achados if not (a.startswith("cannab") or a in ("thc", "cbd"))]
    if assunto:
        return _com_ancora(" ".join(achados[:8]))

    # 3. Nada reconhecido: segue como era antes.
    return original


_PALAVRAS_DE_CANNABIS = re.compile(
    r"cannab|canab|\bthc\b|\bcbd\b|\bcbg\b|\bcbn\b|endocannab|dronabinol|nabilone|"
    r"nabiximols|sativex|epidiolex|hemp|marijuana", re.I)


def _com_ancora(consulta_en: str) -> str:
    """Toda busca leva cannabis.                                (13/12/2026)

    O motor as vezes traduzia "fibromialgia" so como "fibromyalgia pain
    treatment": o PubMed trazia fibromialgia em geral, o filtro de
    cannabis jogava tudo fora e sobrava a ANVISA. Sem a ancora, a busca
    acha o assunto mas nao o NOSSO assunto."""
    if _PALAVRAS_DE_CANNABIS.search(consulta_en or ""):
        return consulta_en
    return ("cannabis " + (consulta_en or "")).strip()


def _termos_do_tema(consulta: str, consulta_en: str) -> list[str]:
    """As palavras que definem o ASSUNTO, fora o vocabulário de cannabis.

    "cannabis" não distingue nada aqui: todas as fontes falam de cannabis,
    é o domínio inteiro do Soul. O que distingue é "náusea", "quimioterapia",
    "fotoperíodo", "proibicionismo"."""
    palavras: list[str] = []
    for p in re.findall(r"\b[\w-]+\b", _sem_acento(consulta) + " " + _sem_acento(consulta_en)):
        if len(p) < 4 or p in _RUIDO_BUSCA:
            continue
        if p.startswith("cannab") or p.startswith("canab") or p in ("thc", "cbd", "hemp", "canhamo"):
            continue
        if p not in palavras:
            palavras.append(p)
    return palavras


def _fonte_no_tema(f: dict[str, Any], termos: list[str]) -> bool:
    """A fonte toca o assunto, e não apenas o domínio?

    Base jurídica conferida e fonte que o Fred colou à mão passam sempre:
    a primeira é contexto obrigatório, a segunda é escolha dele.

    Sem termos de tema (tema curto, tudo ruído), ninguém é barrado — o
    filtro desliga em vez de barrar todo mundo."""
    if f in FONTES_JURIDICAS or f.get("fonte") == "ANVISA" or f.get("manual"):
        return True
    if not termos:
        return True
    texto = _sem_acento(" ".join(str(f.get(k) or "") for k in ("titulo", "resumo")))
    # Raiz de 4 letras: "nausea/nauseas", "chemotherapy/chemotherapeutic",
    # "proibicionismo/proibicao" casam sem precisar de lematizador.
    return any(t[:5] in texto for t in termos)


# ══════════════════════════════════════════════════════════════════════
# PEDIR EVIDÊNCIA FORTE, EM VEZ DE ESPERAR QUE ELA APAREÇA  (01/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   Ordenar por relevância já melhorou muito, mas relevância não é
#   força: o PubMed devolve o que mais casa com as palavras, e num tema
#   maduro o que mais casa costuma ser revisão narrativa, porque é o
#   que se publica mais.
#
#   MEDIDO HOJE, "cannabinoids sleep insomnia", seis resultados:
#
#     só relevância       5 revisões narrativas + 1 estudo em
#                         camundongos. Força média 2.
#     desenho forte       6 revisões sistemáticas, de 2017 a 2026,
#                         inclusive uma só sobre insônia. Força 6.
#
#   O PubMed sabe o desenho de cada artigo — está no campo [pt],
#   publication type, preenchido pelos indexadores da NLM. Era só
#   perguntar. O pipeline nunca perguntou.
#
#   Duas passadas, nesta ordem: a forte primeiro, para ela dominar a
#   lista; a ampla depois, para dar contexto e cobrir o que a primeira
#   não alcança. Em tema de cultivo ou de história a passada forte
#   costuma voltar vazia -- e aí a ampla é tudo, como era antes.
_DESENHO_FORTE = (" AND (guideline[pt] OR practice guideline[pt] "
                  "OR systematic review[pt] OR meta-analysis[pt] "
                  "OR randomized controlled trial[pt])")


def _pubmed_forte_e_amplo(consulta_en: str, limite: int) -> list[dict[str, Any]]:
    """Duas passadas no PubMed: desenho forte primeiro, ampla depois."""
    achadas: list[dict[str, Any]] = []
    vistos: set[str] = set()

    def juntar(lista):
        for f in lista or []:
            u = str(f.get("url") or "")
            if u and u in vistos:
                continue
            vistos.add(u)
            achadas.append(f)

    # Metade das vagas reservada para desenho forte. Reservar, e não
    # "pegar o que vier", é o que impede a passada ampla de encher a
    # lista com revisão narrativa antes de a forte ser consultada.
    for consulta, n in ((consulta_en + _DESENHO_FORTE, max(3, limite // 2)),
                        (consulta_en, limite)):
        try:
            juntar(buscar_pubmed(consulta, n))
        except Exception as _e:
            _falha_busca(_e)
        if len(achadas) >= limite:
            break
    try:
        import soul_diario
        fortes = sum(1 for f in achadas
                     if __import__("soul_saber").classificar(f)[1] >= 5)
        soul_diario.anotar("PubMed",
                           "%d fonte(s), %d de desenho forte (diretriz, "
                           "revisão sistemática ou ensaio randomizado)"
                           % (len(achadas), fortes),
                           "ok" if fortes else "aviso")
    except Exception:
        pass
    return achadas[:limite]


def _falha_busca(exc: Exception) -> None:
    """Base que nao respondeu aparece no diario, em vez de sumir calada."""
    if isinstance(exc, urllib.error.HTTPError):
        motivo = "respondeu erro %d" % exc.code
    elif "timed out" in str(exc) or isinstance(exc, TimeoutError):
        motivo = "demorou demais"
    elif isinstance(exc, urllib.error.URLError):
        motivo = "sem conexao"
    else:
        motivo = str(exc)[:90]
    try:
        import soul_diario
        soul_diario.anotar("Base de pesquisa nao respondeu",
                           "%s (tentei 3 vezes)" % motivo, "aviso")
    except Exception:
        pass


def contar_estudos(fontes: list[dict[str, Any]]) -> int:
    """Estudos de verdade: tudo menos a ANVISA e a base juridica conferida."""
    return len([f for f in fontes or [] if f.get("fonte") != "ANVISA" and f not in FONTES_JURIDICAS])


def mensagem_fontes(fontes: list[dict[str, Any]]) -> str:
    """Uma frase simples para a tela, no lugar do 'Sucesso' generico."""
    n = contar_estudos(fontes)
    if n >= 3:
        return "Achei %d estudos sobre o tema. Pode aprovar." % n
    return ("Achei só %d estudo(s), e preciso de pelo menos 3 para escrever sem inventar. "
            "Tente um tema mais amplo, como 'cannabis e dor crônica', ou cole links de "
            "estudos no campo de fontes." % n)


def limpar_fontes_aprovadas(lista: Any) -> list[dict[str, Any]]:
    """Fontes que voltam da tela (passo 2) para a redacao (passo 3).

    Mantem todos os campos de texto (inclusive 'vigencia' da base
    juridica), para a fonte continuar igual a que o Fred aprovou."""
    saida = []
    for f in (lista or [])[:20]:
        if not isinstance(f, dict):
            continue
        url = str(f.get("url") or "")
        p = urllib.parse.urlsplit(url)
        if p.scheme not in ("https", "http") or not p.hostname or p.username or p.password:
            continue
        if len(str(f.get("resumo") or "")) < 40 or not str(f.get("titulo") or "").strip():
            continue
        limpa: dict[str, Any] = {}
        for k, v in f.items():
            if not isinstance(k, str) or len(k) > 40:
                continue
            if isinstance(v, bool) or isinstance(v, (int, float)):
                limpa[k] = v
            elif isinstance(v, str):
                limpa[k] = v[:MAX_ABSTRACT if k == "resumo" else 800]
        saida.append(limpa)
    return saida


def coletar_fontes(consulta: str, urls: list[str] | None = None,
                   llm: Callable | None = None) -> list[dict[str, Any]]:
    fontes = []
    # A consulta do PubMed vai em inglês. Ver O PUBMED NÃO LÊ PORTUGUÊS.
    consulta_en = _consulta_cientifica(consulta, llm)
    _CONSULTA_EN_POR_TEMA[_sem_acento(consulta).strip()] = consulta_en
    if consulta_en != consulta:
        try:
            import soul_diario
            soul_diario.anotar("Busca traduzida",
                               "PubMed consultado por: %s" % consulta_en, "nota")
        except Exception as _e:
            _falha_busca(_e)

    # ── ROTEAMENTO POR EIXO ──────────────────────────────────── (04/10/2026)
    #
    #   Antes, todo tema ia para o PubMed. Com os quatro pilares editoriais
    #   isso quebra de um jeito silencioso: "história da proibição da
    #   cannabis no Brasil" devolve farmacologia de receptor, o modelo
    #   recebe fontes que não falam do assunto, e o artigo sai citando
    #   estudo clínico para sustentar afirmação histórica.
    #
    #   O eixo decide a ORDEM, não exclui ninguém: o PubMed continua
    #   entrando como reforço em cultivo e cultura, porque farmacologia de
    #   terpeno e uso tradicional aparecem lá também.
    eixo = _eixo_do_tema(consulta)

    if eixo == "juridico":
        # Direito vem da base conferida, não de busca. E vem primeiro.
        fontes.extend(FONTES_JURIDICAS)
        # A OpenAlex indexa português e é onde está a literatura jurídica
        # brasileira: ela recebe a consulta ORIGINAL. O PubMed recebe a
        # versão em inglês. Cada base na língua que ela entende.
        try:
            fontes.extend(buscar_openalex(consulta, 6))
        except Exception as _e:
            _falha_busca(_e)
        try:
            fontes.extend(_pubmed_forte_e_amplo(consulta_en, 6))
        except Exception as _e:
            _falha_busca(_e)
    elif eixo in ("cultivo", "cultural"):
        try:
            fontes.extend(buscar_openalex(consulta, 10))
        except Exception as _e:
            _falha_busca(_e)
        try:
            fontes.extend(_pubmed_forte_e_amplo(consulta_en, 6))
        except Exception as _e:
            _falha_busca(_e)
        # Tema de cultivo encosta em regulação com frequência: no Brasil,
        # plantar depende de autorização. A base jurídica entra como apoio.
        if eixo == "cultivo":
            fontes.extend(FONTES_JURIDICAS[:3])
    else:
        try:
            fontes = _pubmed_forte_e_amplo(consulta_en, 12)
        except Exception:
            try:
                fontes = buscar_pubmed("cannabis medicinal pharmacology", 8)
            except Exception as _e:
                _falha_busca(_e)
        # A OPENALEX NÃO É MAIS A REDE DE SEGURANÇA DO CLÍNICO  (01/12)
        #   Era: PubMed devolveu pouco -> OpenAlex completa. Com a consulta
        #   em português o PubMed devolvia zero SEMPRE, então a OpenAlex
        #   deixou de ser rede de segurança e passou a ser a fonte única
        #   do pilar clínico -- em português, fora do tema. Com a consulta
        #   traduzida o PubMed responde, e a OpenAlex volta ao papel de
        #   reforço: ela entra, mas agora com a consulta em inglês, para
        #   buscar o mesmo assunto, e não o que existe em português.
        if len(fontes) < 6:
            try:
                fontes.extend(buscar_openalex(consulta_en, 8))
            except Exception as _e:
                _falha_busca(_e)
    # EUROPE PMC COMO REFORCO                                  (13/12/2026)
    #   Se o PubMed tropecou (erro 429, fora do ar) ou trouxe pouco, a
    #   Europe PMC tenta a mesma consulta em ingles. Ela indexa o PubMed
    #   inteiro e mais PMC, preprints e parte da SciELO, e ja devolve o
    #   resumo. Assim um tropeco do NCBI nao vira "Achei so 1 estudo".
    estudos_ate_aqui = [f for f in fontes if f.get("fonte") != "ANVISA" and f not in FONTES_JURIDICAS]
    if len(estudos_ate_aqui) < 6:
        try:
            vistos_epmc = {str(f.get("pmid") or "") for f in fontes} - {""}
            for f in buscar_europepmc(_com_ancora(consulta_en), 10):
                if f.get("pmid") and f["pmid"] in vistos_epmc:
                    continue
                fontes.append(f)
        except Exception as _e:
            _falha_busca(_e)
    for u in (urls or []):
        try:
            m = buscar_fontes_manuais([u])
            for _f in m:
                _f["manual"] = True      # fonte que o Fred escolheu: passa no filtro
            fontes.extend(m)
        except Exception as _e:
            _falha_busca(_e)

    # FONTE QUE NAO FALA DE CANNABIS NAO ENTRA                  (24/11/2026)
    #   O artigo "Cannabis e Povos Tradicionais" saiu com fontes sobre
    #   quilombos e sobre cultura pop coreana, achadas pela OpenAlex por
    #   palavras soltas do tema. O escritor citou essas fontes para sustentar
    #   frases sobre CBD. Agora so fica a fonte cujo titulo ou resumo fala de
    #   cannabis. A base juridica conferida passa sempre.
    fontes = [f for f in fontes if _fonte_relevante(f)]

    # FONTE QUE FALA DE CANNABIS MAS NÃO DO TEMA TAMBÉM NÃO ENTRA  (01/12)
    #   O filtro acima pergunta "fala de cannabis?". Todo o acervo do Soul
    #   fala de cannabis, então ele deixa passar qualquer coisa do domínio.
    #   Foi assim que um tema sobre náusea de quimioterapia recebeu duas
    #   fontes de direito e uma lista de substâncias proibidas que junta
    #   THC a LSD e psilocibina -- e foi dessa lista que saiu o "THC como
    #   psicodélico" apontado na crítica.
    #
    #   Aqui a pergunta é "fala do ASSUNTO?". O que sobrar de menos de três
    #   fontes é barrado pelo portão logo abaixo, com mensagem clara, em
    #   vez de virar artigo com fonte de enfeite.
    termos_tema = _termos_do_tema(consulta, consulta_en)
    antes = len(fontes)
    fontes = [f for f in fontes if _fonte_no_tema(f, termos_tema)]
    if antes != len(fontes):
        try:
            import soul_diario
            soul_diario.anotar(
                "Fontes fora do tema",
                "%d descartada(s) — falavam de cannabis, não de: %s"
                % (antes - len(fontes), ", ".join(termos_tema[:6])), "aviso")
        except Exception as _e:
            _falha_busca(_e)

    # (30/11) Entrava aqui uma noticia de 2022 apresentada como 'marco RDC 327'.
    # Agora entra a entrada conferida da RDC 1.015/2026 da base juridica.
    if not any(f.get("fonte") == "ANVISA" for f in fontes):
        fontes.extend(f for f in FONTES_JURIDICAS if "1.015" in str(f.get("titulo", "")))

    # (24/11) Aqui entrava SEMPRE uma "fonte SciELO" escrita a mao (titulo,
    # resumo e DOI 10.1590/1516-4446-2019-0631). O DOI nao abre e nenhuma
    # busca encontra esse artigo. Citacao que nao se verifica nao entra.

    vistos, saida = set(), []
    for f in fontes:
        u = f.get("url")
        if u and u not in vistos and f.get("resumo"):
            vistos.add(u); saida.append(f)
    return saida[:20]


def _word_count(markdown: str) -> int:
    body = re.sub(r"(?im)^\s*#+\s*(fontes|referências|referencias|bibliografia)\s*$.*\Z", "", markdown or "", flags=re.S)
    body = re.sub(r"https?://\S+", " ", body)
    body = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", body)
    return len(re.findall(r"\b[\wÀ-ÿ]+(?:[-’'][\wÀ-ÿ]+)*\b", body, flags=re.UNICODE))


def _json_from_text(text: str) -> dict[str, Any]:
    raw = str(text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
    
    # 1. Tentar decodificar normalmente
    dec = json.JSONDecoder(strict=False)
    for i, c in enumerate(raw):
        if c == "{":
            try:
                value, _ = dec.raw_decode(raw[i:])
                if isinstance(value, dict):
                    return value
            except ValueError:
                continue

    # 2. Tentar fechar JSON truncado se o modelo cortou no final
    for sufixo in ['"}', '"]}', '}', '"]}}', '"\n}']:
        try:
            val = json.loads(raw + sufixo, strict=False)
            if isinstance(val, dict):
                return val
        except Exception:
            pass

    # 3. Extração resiliente de campos individuais por regex (não perde nada mesmo com corte abrupto)
    resultado = {}
    m_title = re.search(r'"title"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', raw)
    if m_title:
        resultado["title"] = m_title.group(1).encode().decode('unicode_escape', 'ignore')

    m_slug = re.search(r'"slug"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', raw)
    if m_slug:
        resultado["slug"] = m_slug.group(1)

    m_excerpt = re.search(r'"excerpt"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', raw)
    if m_excerpt:
        resultado["excerpt"] = m_excerpt.group(1).encode().decode('unicode_escape', 'ignore')

    m_md = re.search(r'"article_markdown"\s*:\s*"((?:[^"\\]|\\.)*)', raw)
    if m_md:
        resultado["article_markdown"] = m_md.group(1).encode().decode('unicode_escape', 'ignore')

    # Slides
    m_slides = re.findall(r'"([^"\\]{10,250})"', raw[raw.find('"slides"'):raw.find('"instagram_caption"')] if '"slides"' in raw else "")
    resultado["slides"] = [s for s in m_slides if s != "slides"][:7]

    m_cap = re.search(r'"instagram_caption"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', raw)
    if m_cap:
        resultado["instagram_caption"] = m_cap.group(1).encode().decode('unicode_escape', 'ignore')

    m_whats = re.search(r'"whatsapp_summary"\s*:\s*"([^"\\]*(?:\\.[^"\\]*)*)"', raw)
    if m_whats:
        resultado["whatsapp_summary"] = m_whats.group(1).encode().decode('unicode_escape', 'ignore')

    if resultado.get("title") or resultado.get("article_markdown"):
        return resultado

    raise ValueError("O modelo não retornou JSON válido; nenhuma alteração WordPress foi feita.")


def _markdown_html(md: str) -> str:
    """Conversão pequena e segura: saída do modelo nunca vira HTML executável."""
    md = str(md or "").replace("\r\n", "\n")
    out, para, list_open = [], [], False
    def close_list():
        nonlocal list_open
        if list_open:
            out.append("</ul>"); list_open = False
    def inline(s: str) -> str:
        s = _html.escape(s, quote=False)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
        return s
    for line in md.split("\n"):
        line = line.strip()
        if not line:
            if para:
                out.append("<p>%s</p>" % inline(" ".join(para))); para = []
            continue
        m = re.match(r"^#{1,3}\s+(.+)$", line)
        if m:
            if para:
                out.append("<p>%s</p>" % inline(" ".join(para))); para = []
            close_list(); out.append("<h2>%s</h2>" % inline(m.group(1))); continue
        if re.match(r"^[-*]\s+", line):
            if para:
                out.append("<p>%s</p>" % inline(" ".join(para))); para = []
            if not list_open:
                out.append("<ul>"); list_open = True
            out.append("<li>%s</li>" % inline(re.sub(r"^[-*]\s+", "", line))); continue
        close_list(); para.append(line)
    if para: out.append("<p>%s</p>" % inline(" ".join(para)))
    close_list()
    return "\n".join(out)


def _sources_prompt(fontes: list[dict[str, Any]]) -> str:
    return json.dumps([{k: f.get(k, "") for k in ("fonte", "titulo", "ano", "periodico", "pmid", "url", "resumo")} for f in fontes],
                      ensure_ascii=False, indent=2)


def _so_citadas(md: str, fontes: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """(markdown renumerado, só as fontes citadas, na ordem em que aparecem)."""
    ordem: list[int] = []
    for x in re.findall(r"\[(\d{1,3})\]", md or ""):
        n = int(x)
        if 1 <= n <= len(fontes) and n not in ordem:
            ordem.append(n)
    alvo = _sem_acento(md)
    for i, f in enumerate(fontes, 1):
        if i in ordem or not (f in FONTES_JURIDICAS or f.get("fonte") == "ANVISA"):
            continue
        # Norma citada pelo número ("RDC nº 1.015/2026") sem o [n] ao lado.
        num = re.search(r"\b(rdc|portaria|lei|decreto)\s*(?:n[ºo°.]*\s*)?(\d[\d.]*)",
                        _sem_acento(f.get("titulo") or ""))
        if num and re.search(r"\b%s\s*(?:n[ºo°.]*\s*)?%s\b" % (num.group(1), re.escape(num.group(2))), alvo):
            ordem.append(i)
    mapa = {velho: novo for novo, velho in enumerate(ordem, 1)}
    md_novo = re.sub(r"\[(\d{1,3})\]",
                     lambda m: "[%d]" % mapa[int(m.group(1))] if int(m.group(1)) in mapa else m.group(0),
                     md or "")
    return md_novo, [fontes[n - 1] for n in ordem]


def _barrar_repetidas(fontes: list[dict[str, Any]], _dia) -> list[dict[str, Any]]:
    """Tira as fontes já usadas em outro artigo. Recusa se sobrar menos de 2."""
    try:
        import soul_fontes_usadas as _fu
        # A raiz onde os artigos são guardados; o livro-caixa mora junto.
        _base = Path(str((_ler_config().get("pasta_saida") or DEFAULT_OUTPUT)))
        fontes, _repetidas = _fu.filtrar(fontes, _base)
        if _repetidas:
            _dia.anotar("Fontes repetidas barradas",
                        "%d já tinham sido usadas em outro artigo: %s"
                        % (len(_repetidas), "; ".join(
                            str(f.get("titulo") or "")[:48] for f in _repetidas[:4])),
                        "aviso")
        _uteis = len(fontes)
        _dia.anotar("Fontes inéditas para este artigo", "%d" % _uteis,
                    "ok" if _uteis >= 3 else "aviso")
        if _uteis < 2:
            _dia.anotar("Artigo recusado antes de escrever",
                        "só %d fonte(s) inédita(s) — material insuficiente" % _uteis,
                        "erro")
            raise ValueError(
                "Só sobrou(aram) %d fonte(s) inédita(s) para este tema — as "
                "demais já foram usadas em artigos anteriores. Nenhum artigo "
                "foi escrito.\n\nEscreva um tema mais específico, ou "
                "acrescente URLs próprias no campo de fontes. Escrever com "
                "menos de duas fontes novas é o que produziu os artigos que "
                "tivemos de tirar do ar." % _uteis)
    except ImportError:
        pass
    return fontes


def _gerar_artigo_unico(tema: str, llm: Callable[[list[dict[str, str]]], str],
                        urls_fontes: list[str] | None = None,
                        obj_pronto: dict | None = None,
                        fontes_prontas: list | None = None) -> dict[str, Any]:
    """Gera artigo educacional verificável. LLM callback recebe messages e devolve texto."""
    tema = str(tema or "").strip()
    if len(tema) < 8 or len(tema) > 300:
        raise ValueError("O tema deve ter entre 8 e 300 caracteres.")
    fontes = fontes_prontas if fontes_prontas else coletar_fontes(tema, urls_fontes or [])

    # ── CADA FONTE SERVE A UM ARTIGO SÓ ──────────────────── (27/11/2026)
    #
    #   Regra do Fred: "não pode repetir fonte em artigo".
    #
    #   Ela conserta, de um golpe, o pior achado da auditoria: seis
    #   artigos publicados foram escritos a partir das MESMAS duas fontes
    #   de preenchimento. Gasta a primeira vez, a segunda não acontece --
    #   e em vez de um texto inventado sai um erro honesto.
    #
    #   Norma jurídica fica de fora da trava, por decisão do Fred em
    #   27/11: lei é referência, não evidência. Dois artigos sobre
    #   regulação citarem a mesma RDC é correção, não repetição.
    # O diário narra cada decisão para a tela. Importação tolerante: se o
    # módulo sumir, o artigo continua saindo, só sem narração.
    try:
        import soul_diario as _dia
    except Exception:
        class _dia:            # type: ignore
            anotar = staticmethod(lambda *a, **k: None)
            limpar = staticmethod(lambda: None)

    # ── O `limpar()` SAIU DAQUI ─────────────────────────── (01/12/2026)
    #
    #   Ele estava aqui e apagava eventos que já tinham acontecido.
    #
    #   A ordem real é: `coletar_fontes` chama `buscar_openalex`, que
    #   anota as fontes recusadas por qualidade — e SÓ DEPOIS a execução
    #   chega aqui. Com o `limpar()` neste ponto, essas anotações eram
    #   apagadas antes de alguém ver.
    #
    #   Descobri lendo o diário de 30/11: ele tinha UM evento, a recusa
    #   de um periódico fraco, e mais nada. Sobrou porque naquele dia o
    #   artigo foi recusado antes de chegar aqui. Num artigo que desse
    #   certo, a informação mais útil do dia — quais fontes foram
    #   barradas e por quê — teria sumido.
    #
    #   Agora quem limpa é o `gerar_artigo`, antes de coletar as fontes.
    _dia.anotar("Tema recebido", tema[:160], "nota")
    _dia.anotar("Fontes coletadas",
                "%d encontrada(s): %s" % (len(fontes), ", ".join(
                    sorted({str(f.get("fonte") or "?") for f in fontes}))),
                "ok" if len(fontes) >= 3 else "aviso")

    # (13/12) A trava foi para `_barrar_repetidas`. Quando as fontes já
    # chegam prontas (caminho do redator), ela já rodou antes da numeração.
    if not fontes_prontas:
        fontes = _barrar_repetidas(fontes, _dia)
    refs = "\n".join("[%d] %s — %s (%s). %s" % (i, f["fonte"], f["titulo"], f.get("ano") or "s.d.", f["url"])
                     for i, f in enumerate(fontes, 1))
    # ── COMO O TEXTO TEM DE SOAR ─────────────────────────── (27/11/2026)
    #
    #   Pedido do Fred: "texto fluido, humanizado, atrativo para
    #   entusiastas — não pode ter cara de inteligência artificial".
    #
    #   Rigor e leitura agradável não brigam. O que dá "cara de IA" é
    #   forma, não cuidado: abrir anunciando o que o artigo vai fazer,
    #   fechar com "em resumo", encher de "é importante ressaltar",
    #   parágrafos todos do mesmo tamanho, nenhuma frase curta.
    #
    #   Estas regras são de ESTILO e não afrouxam nenhuma regra de
    #   verdade: nada aqui autoriza inventar para ficar bonito.
    VOZ = (
        "VOZ DO TEXTO — é para ser lido por gente interessada em cannabis, não por um avaliador. "
        "Escreva como um bom jornalista de ciência: frases de tamanhos diferentes, parágrafos curtos, "
        "voz ativa, linguagem concreta. Pode começar por um fato, uma cena ou uma pergunta real. "
        "PROIBIDO: abrir dizendo o que o artigo vai abordar ('neste artigo, exploraremos'); "
        "fechar com 'em resumo' ou 'em suma'; as muletas 'é importante ressaltar', 'vale destacar', "
        "'desempenha um papel crucial', 'no cenário atual', 'de forma geral'; "
        "frases que só anunciam a frase seguinte; e qualquer emoji. "
        "Explique o termo técnico na primeira vez que ele aparecer, em meia linha, sem didatismo. "
        "Precisão e boa leitura não competem: NADA aqui autoriza suavizar, arredondar ou inventar "
        "para o texto ficar melhor. Quando a evidência for fraca, diga que é fraca — com elegância, "
        "mas diga. "
        # ── AS QUATRO TRAVAS DA SEGUNDA CRÍTICA ────────── (27/11/2026)
        #   Um artigo clínico saiu com: "por [2]" no lugar do autor,
        #   "Em conclusão" no fim de todas as seis seções, "alternativa
        #   segura e confiável" para Alzheimer com base em modelo animal,
        #   e inglês vazado ("plaques β-amiloides", "neuroimaging").
        "NUNCA escreva 'por [2]' nem 'segundo [5]'. O número é a referência, não o autor. "
        "Escreva 'Um estudo publicado em 2019 [2] avaliou…'. Se não souber o autor, não cite autor. "
        "PROIBIDO terminar seção com 'Em conclusão', 'Em suma', 'Portanto, conclui-se'. "
        "Cada seção termina no último fato; o fecho é do artigo inteiro, uma vez só. "
        "LINGUAGEM CLÍNICA: só use 'seguro', 'confiável', 'eficaz' ou 'bem tolerado' se a fonte "
        "for ensaio clínico randomizado em HUMANOS. Com modelo animal, série de casos ou revisão "
        "narrativa, escreva 'resultados preliminares', 'ainda sem ensaio clínico em humanos'. "
        "Prometer segurança clínica sem ensaio humano é risco regulatório, não estilo. "
        "PORTUGUÊS: nada de inglês vazado ('plaques', 'neuroimaging', 'outcomes') nem de palavra "
        "sem acento ('cronica', 'nausea', 'endocannabinóide' — escreva crônica, náusea, "
        "endocanabinoide). Termo técnico sem tradução consagrada: mantenha em itálico e explique. ")
    system = (VOZ +
              "Você é redator científico de educação em saúde, responsável por um rascunho, nunca por diagnóstico ou prescrição. "
              "Use SOMENTE as fontes fornecidas; não invente estudos, números, autores, recomendações, dose, tratamento, eficácia ou aprovação. "
              "Separe mecanismo biológico, evidência clínica e regulação. Indique limitações, controvérsias e necessidade de orientação profissional. "
              "Não recomende iniciar, interromper ou substituir tratamento. Fale em português do Brasil, linguagem clara e rigorosa. "
              "Retorne somente JSON válido, sem markdown externo, com chaves: title, slug, excerpt, article_markdown, tags (array), slides (7 strings), instagram_caption, whatsapp_summary. "
              # ── AS SEÇÕES DEIXARAM DE SER OBRIGATÓRIAS ──── (27/11/2026)
              #
              #   O prompt antigo EXIGIA, em todo artigo:
              #     ## Mecanismo Biológico e Receptores
              #     ## Evidências Clínicas
              #     ## Marco Regulatório e Segurança
              #
              #   Num texto sobre cânhamo industrial, hempcrete ou história
              #   do proibicionismo não existe mecanismo biológico nem
              #   evidência clínica. O modelo era OBRIGADO a entregar essas
              #   seções -- então inventava. Foi assim que saíram "hempcrete
              #   com adubos" e "fibra de celulose em croissants".
              #
              #   A estrutura forçada não era um detalhe de formatação: era
              #   o maior gerador de alucinação do pipeline. Agora as seções
              #   saem do assunto e das fontes.
              "A ESTRUTURA SAI DO ASSUNTO, NÃO DE UM MOLDE. Use subtítulos Markdown que façam sentido para ESTE tema e para o que as fontes de fato cobrem. "
              "NUNCA escreva uma seção de mecanismo biológico, de evidência clínica ou de regulação se as fontes não tratarem disso — um texto sobre fibra, construção civil, história ou cultivo não tem mecanismo de receptor. Seção vazia obriga a inventar. "
              # ── TAMANHO PROPORCIONAL À MATÉRIA-PRIMA ────── (27/11/2026)
              #   Exigir 1.400 palavras de resumos de 300 caracteres é
              #   pedir enchimento, e enchimento é invenção.
              "TAMANHO: escreva o que as fontes sustentam, entre 500 e 1400 palavras. Artigo mais curto e correto é melhor que longo e inventado. É PERMITIDO e esperado escrever menos quando há pouca fonte. "
              "Se faltar base para uma afirmação, escreva explicitamente 'as fontes consultadas não cobrem este ponto' em vez de preencher. "
              # ── TERMO TÉCNICO NÃO SE TRADUZ DE OUVIDO ───── (27/11/2026)
              #   Os resumos vêm em inglês. Traduzir sem cuidado produziu
              #   'bastão' para bast fiber (fibra liberiana) e 'bagunças'
              #   para bags. Erro de tradução vira erro técnico publicado.
              "TRADUÇÃO: os resumos podem estar em inglês. Termo técnico que você não tiver certeza de como se diz em português, MANTENHA no original entre parênteses em vez de arriscar. Nunca traduza termo técnico pelo som. "
              "NÚMEROS: só cite número, percentual, valor de mercado, data ou limite legal que apareça LITERALMENTE em alguma fonte da lista, com o índice [n] ao lado. Número sem fonte é proibido, mesmo que pareça conhecido. "
              "Se duas fontes derem números diferentes para a mesma coisa, diga que divergem em vez de escolher um. "
              "NORMA JURÍDICA: cite sigla, número e ano exatamente como estão na fonte. Se a fonte disser que uma norma foi revogada, trate-a no passado. Não afirme que uma norma está em vigor se a fonte não disser isso. "
              "article_markdown deve ser um artigo em Markdown com '# ' no título de abertura, subtítulos '## ' próprios do tema, citações [1], [2] etc. usando apenas os índices fornecidos, "
              "uma seção final de limites da evidência e uma chamada educativa, não comercial. Cada slide deve ter no máximo 35 palavras; legenda e resumo WhatsApp até 150 palavras.")
    # (24/11) VARIEDADE: o redator recebe as palavras ja gastas nos titulos
    # anteriores e a lista do que ja foi publicado, para nao repetir.
    try:
        import soul_variedade
        system += soul_variedade.regra_de_titulo()
    except Exception:
        soul_variedade = None
    user = ("Tema: " + tema + "\n\nFONTES VERIFICADAS — não acrescente referências que não estejam aqui:\n" + _sources_prompt(fontes) +
            "\n\nREFERÊNCIAS CANÔNICAS (links exatos para a seção Fontes):\n" + refs)
    if obj_pronto:
        obj = obj_pronto
    else:
        text = llm([{"role": "system", "content": system}, {"role": "user", "content": user}])
        obj = _json_from_text(text)
    title = str(obj.get("title") or "").strip()[:180]
    slug = re.sub(r"[^a-z0-9-]+", "-", str(obj.get("slug") or title.lower()).encode("ascii", "ignore").decode()).strip("-")[:100]
    md = str(obj.get("article_markdown") or "").strip()
    _cortes_unico = []
    md = _conferir_secao(md, fontes, _cortes_unico,     # anti-delirio tambem aqui
                         conferido_por_fato=bool(obj_pronto))
    if not title or not slug or not md:
        raise ValueError("O modelo deixou campos obrigatórios vazios; nenhuma alteração WordPress foi feita.")
    # (24/11) Titulo parecido demais com um ja publicado: pede so um titulo
    # novo (chamada curta), em vez de refazer o artigo inteiro.
    if soul_variedade:
        parecido_com = soul_variedade.titulo_repetido(title)
        if parecido_com:
            try:
                novo = llm([{"role": "user", "content":
                    "Crie UM titulo novo, em portugues, ate 70 caracteres, para este artigo. "
                    "Ele NAO pode se parecer com: '" + parecido_com + "'." +
                    soul_variedade.regra_de_titulo() +
                    "\n\nResumo do artigo: " + str(obj.get("excerpt") or md[:600]) +
                    "\n\nResponda so com o titulo, sem aspas."}])
                novo = (novo or "").strip().strip('"').splitlines()[0][:180] if novo else ""
                if len(novo) >= 15 and not soul_variedade.titulo_repetido(novo):
                    title = novo
                    slug = re.sub(r"[^a-z0-9-]+", "-", unicodedata.normalize("NFKD", title.lower())
                                  .encode("ascii", "ignore").decode()).strip("-")[:100]
            except Exception:
                pass
    count = _word_count(md)
    if count < 150 or count > 9000:
        raise ValueError("O artigo tem %d palavras; deve ter no mínimo 150 palavras. Tente de novo." % count)
    # ── O RODAPÉ LISTA SÓ O QUE O TEXTO CITA ──────────────── (13/12/2026)
    #
    #   Ordem 1 da análise. O rodapé saía de TODAS as fontes recebidas:
    #   um artigo que citava só [6] e a RDC mostrava 13 referências e
    #   anunciava "13 fontes verificadas". O leitor que confere acha
    #   estudos que o texto nunca usou -- e para de confiar no resto.
    #
    #   Agora as citadas são renumeradas 1, 2, 3 na ordem em que aparecem
    #   no texto, o [n] do texto é trocado junto, e `artigo["fontes"]`
    #   passa a ser só essa lista. Tudo o que lê `fontes` depois (rodapé,
    #   cartões do designer, contagem, auditor, livro-caixa de fontes
    #   usadas) passa a ver o mesmo número. Norma citada pelo nome, sem
    #   [n], também entra. Índice que não existe fica como está, para o
    #   auditor bloquear.
    fontes_selecionadas = fontes
    md, fontes = _so_citadas(md, fontes)
    refs_used = set(range(1, len(fontes) + 1))
    nao_citadas = [f for f in fontes_selecionadas if f not in fontes]
    if nao_citadas:
        _dia.anotar("Fontes fora do rodapé",
                    "%d selecionada(s) e não citada(s) no texto: %s" % (
                        len(nao_citadas), "; ".join(str(f.get("titulo") or "")[:48]
                                                    for f in nao_citadas[:4])), "nota")
    tags = [str(x).strip()[:60] for x in (obj.get("tags") or []) if str(x).strip()][:12]
    slides = [str(x).strip()[:280] for x in (obj.get("slides") or []) if str(x).strip()]
    while len(slides) < 7:
        slides.append(f"Projeto Soul — Evidência científica e educação em saúde ({len(slides)+1})")
    slides = slides[:7]
    caption = str(obj.get("instagram_caption") or "").strip()
    whatsapp = str(obj.get("whatsapp_summary") or "").strip()
    if len(caption.split()) > 150 or len(whatsapp.split()) > 150:
        raise ValueError("A legenda e a pílula de transmissão devem ter no máximo 150 palavras.")
    # Fontes são anexadas pelo código, não pelo modelo, e assim nunca são inventadas.
    refs_html = "<h2>Fontes consultadas</h2><ol>" + "".join(
        '<li><a href="%s" rel="nofollow noopener">%s</a> — %s</li>' %
        (_html.escape(f["url"], quote=True), _html.escape(f["fonte"] + ": " + f["titulo"]), _html.escape(f.get("ano") or "s.d."))
        for f in fontes) + "</ol>"
    markdown_with_refs = md + "\n\n## Referências verificadas\n\n" + "\n".join(
        "- [%s: %s](%s)" % (f["fonte"], f["titulo"], f["url"]) for f in fontes)
    artigo = {"titulo": title, "slug": slug, "resumo": str(obj.get("excerpt") or "").strip()[:500],
              "markdown": markdown_with_refs, "html": _markdown_html(md) + refs_html,
              "palavras": count, "fontes": fontes, "fontes_usadas": sorted(refs_used),
              "fontes_selecionadas": [{"titulo": f.get("titulo"), "url": f.get("url")}
                                      for f in fontes_selecionadas],
              "tags": tags, "slides": slides, "legenda_instagram": caption,
              "resumo_whatsapp": whatsapp, "tema": tema, "cortes": _cortes_unico}

    # ── O CRÍTICO LÊ ANTES DE QUALQUER COISA ──────────────── (27/11/2026)
    #
    #   O laudo viaja DENTRO do artigo, e não como efeito colateral, para
    #   que quem receber o artigo receba também o parecer. A tela mostra;
    #   o `criar_rascunho` recusa quando o veredito é BLOQUEADO.
    #
    #   Se o auditor não existir ou quebrar, o artigo recebe veredito
    #   CORRIGIR -- nunca APROVADO. Ausência de conferência não é
    #   aprovação, e foi exatamente a promessa de "fontes verificadas"
    #   sem conferência de TEXTO que criou a armadilha de credibilidade.
    _dia.anotar("Texto escrito", "%d palavras, %d referência(s) citada(s)"
                % (count, len(refs_used)), "ok")
    try:
        import soul_auditor
        artigo["laudo"] = soul_auditor.auditar(artigo, fontes)
        _l = artigo["laudo"]
        _dia.anotar("Revisor leu o artigo",
                    "%s — %s" % (_l.get("veredito"), _l.get("resumo")),
                    {"APROVADO": "ok", "CORRIGIR": "aviso"}.get(
                        _l.get("veredito"), "erro"))
        for _b in (_l.get("bloqueios") or [])[:6]:
            _dia.anotar("Bloqueio", _b, "erro")
        for _a in (_l.get("avisos") or [])[:6]:
            _dia.anotar("Aviso do revisor", _a, "aviso")
    except Exception as _e_aud:
        artigo["laudo"] = {
            "veredito": "CORRIGIR", "bloqueios": [],
            "avisos": ["O auditor não pôde ser carregado (%s). Revise à mão."
                       % str(_e_aud)[:160]],
            "resumo": "auditor ausente"}

    # ── ASSINATURA E DATA DE REVISÃO (ordem 5) ─────────────── (13/12/2026)
    #   Entra DEPOIS do auditor: a data não é dado de fonte, e o conferidor
    #   de números a acusaria como número órfão.
    try:
        import soul_variedade as _var
        md_assinado = _var.assinatura(md, artigo.get("correcoes"))
        artigo["markdown"] = md_assinado + markdown_with_refs[len(md):]
        artigo["html"] = _markdown_html(md_assinado) + refs_html
    except Exception:
        pass

    # ── DIAGRAMAÇÃO EDITORIAL ──────────────────────────────── (04/10/2026)
    #
    #   O `html` acima continua sendo montado primeiro, de propósito: ele é a
    #   rede de segurança. O soul_designer substitui esse valor por HTML
    #   estilizado, e se ele falhar por qualquer motivo o artigo sai com a
    #   formatação simples em vez de não sair.
    #
    #   Perder a diagramação é contratempo. Perder um artigo pronto, depois
    #   de consultar o PubMed e gastar o motor, é prejuízo.
    #
    #   Importação tardia e dentro do try: módulo novo não pode derrubar o
    #   fluxo que já funcionava se o arquivo não estiver lá.
    try:
        import soul_designer
        enfeitado = soul_designer.diagramar_artigo(artigo)
        if enfeitado and len(enfeitado) > 200:
            artigo["html"] = enfeitado
            artigo["tema_visual"] = soul_designer.escolher_tema(
                tema, title, " ".join(tags))
    except Exception:
        pass
    if soul_variedade:
        try:
            soul_variedade.registrar(artigo)
        except Exception:
            pass
    return artigo


# ═══ O ESCRITOR EM ETAPAS (24/11/2026) ════════════════════════════════════
#
#   Antes: UMA chamada pedia artigo + titulo + 7 slides + legendas, tudo
#   dentro de um JSON. Um modelo de 7B escapando aspas de 1.400 palavras
#   cortava o texto, e as fontes (ate 20 resumos de 5.000 caracteres,
#   ~28 mil tokens) nem cabiam na janela de 16 mil do motor.
#
#   Agora, como faria uma redacao:
#     1. PAUTA    le todas as fontes em resumo curto e monta 6 a 7 secoes,
#                 cada uma com as fontes que vai usar.
#     2. SECOES   cada secao e escrita sozinha (350-550 palavras), lendo as
#                 suas fontes COMPLETAS. Texto puro, sem JSON.
#     3. REDES    titulo final, resumo, tags, 7 slides e legendas.
#   Cada chamada e pequena: o modelo nao sofre e o texto sai mais robusto.

LINHA_EDITORIAL = (
    "Voce escreve para o Projeto Soul, hub brasileiro de educacao em cannabis medicinal. "
    "LINHA EDITORIAL: a cannabis e uma ferramenta terapeutica legitima, ja usada no Brasil e no "
    "mundo em condicoes como epilepsias refratarias, dor cronica, espasticidade, nausea da "
    "quimioterapia e cuidados paliativos, e seu uso cresce a cada ano. O texto defende o acesso "
    "informado, combate o estigma e trata pacientes e familias com respeito. "
    "TOM: educativo, elegante e seguro, para um publico seleto e entusiasta, que gosta de ciencia "
    "e de historia; frases bem construidas, paragrafos encadeados, nada de listas soltas nem "
    "jargao de marketing. "
    "RIGOR (e o rigor que protege a causa): use SOMENTE as fontes fornecidas e cite-as com [n]; "
    "apresente a evidencia como ela e, forte onde e forte e preliminar onde e preliminar; nunca "
    "invente estudo, numero ou autor; nao prescreva dose, nao prometa cura, nao oriente "
    "interromper tratamento e lembre o acompanhamento medico quando couber. "
    "TERMOS: no Brasil o nome legal e 'produto de Cannabis' (RDC n. 1.015/2026, que substituiu a RDC n. 327/2019 em 04/05/2026); use 'terapia "
    "complementar' ou 'produto de Cannabis', nunca 'suplemento' nem 'droga'. "
    "SEM DELIRIO: se a fonte nao diz, voce nao escreve. Nao cite numero, porcentagem, ano, "
    "nome de estudo, de pesquisador ou de remedio que nao esteja escrito nas fontes. "
    "Prefira um paragrafo a menos a um paragrafo inventado. "
    "Escreva em portugues do Brasil.")

SECOES_PADRAO = [
    ("Introdução", "por que o tema importa hoje e para quem"),
    ("Contexto", "historia, dados de uso e o lugar da cannabis nessa condicao"),
    ("Como funciona", "mecanismo: sistema endocanabinoide, receptores, canabinoides envolvidos"),
    ("O que dizem os estudos", "ensaios clinicos e revisoes, com forca de cada evidencia"),
    ("Segurança e cuidados", "efeitos adversos, interacoes, quem precisa de mais atencao"),
    ("Acesso no Brasil", "como chegar ao tratamento legalmente: prescricao, ANVISA, associacoes"),
    ("Conclusão", "sintese, o que ainda falta saber e mensagem educativa final"),
]


def _ficha(i, f, completa=True):
    resumo = str(f.get("resumo") or "")
    if not completa:
        resumo = resumo[:260]
    return "[%d] %s — %s (%s). %s" % (i, f.get("fonte", ""), f.get("titulo", ""),
                                      f.get("ano") or "s.d.", resumo)


def _pauta(tema, fontes, llm, regra_titulo):
    fichas = "\n".join(_ficha(i, f, completa=False) for i, f in enumerate(fontes, 1))
    pedido = (
        "Tema: " + tema + "\n\nFONTES DISPONIVEIS (resumo curto):\n" + fichas +
        "\n\nMonte a pauta de um artigo longo e robusto (2.000 a 3.000 palavras) com 6 ou 7 "
        "secoes. Distribua TODAS as fontes entre as secoes (cada fonte em pelo menos uma). "
        + regra_titulo +
        "\nResponda SOMENTE JSON: {\"title\": \"...\", \"secoes\": [{\"titulo\": \"...\", "
        "\"objetivo\": \"o que a secao explica\", \"fontes\": [1, 2]}]}")
    obj = _json_from_text(llm([{"role": "system", "content": LINHA_EDITORIAL},
                               {"role": "user", "content": pedido}]))
    secoes = []
    for sec in obj.get("secoes") or []:
        idx = [int(x) for x in (sec.get("fontes") or []) if str(x).isdigit()
               and 1 <= int(x) <= len(fontes)]
        titulo = str(sec.get("titulo") or "").strip()
        if titulo:
            secoes.append((titulo[:90], str(sec.get("objetivo") or "")[:300], idx))
    if len(secoes) < 4:
        # pauta falhou: secoes padrao, fontes distribuidas em rodizio
        n = len(SECOES_PADRAO)
        secoes = [(t, o, [k + 1 for k in range(len(fontes)) if k % n == j])
                  for j, (t, o) in enumerate(SECOES_PADRAO)]
    # fonte que ficou sem secao vai para "O que dizem os estudos" (ou a 4a)
    usadas = {k for _, _, idx in secoes for k in idx}
    sobra = [k for k in range(1, len(fontes) + 1) if k not in usadas]
    if sobra:
        alvo = min(3, len(secoes) - 1)
        t, o, idx = secoes[alvo]
        secoes[alvo] = (t, o, idx + sobra)
    return str(obj.get("title") or "").strip(), secoes[:8]


# ═══ CONFERENCIA ANTI-DELIRIO (24/11/2026) ═══════════════════════════════
#
#   Pedir "nao invente" nao basta para um modelo de 7B. Depois de cada secao
#   o CODIGO confere o texto contra as fontes e corta o que nao bate:
#     1. citacao [n] que nao existe na lista de fontes   -> removida
#     2. frase com numero (%, ano, quantidade) que nao aparece em nenhuma
#        fonte                                             -> frase removida
#     3. frase com promessa de cura ou dose               -> frase removida
#   Tudo o que foi cortado fica registrado em artigo["cortes"], para o Fred
#   conferir na revisao.

PROMESSAS = re.compile(
    r"\b(cura(?:r|m|ria)?\b(?! paliativ)|curou|elimina(?:r)? (?:a|o|de vez)|"
    r"100% (?:eficaz|seguro)|sem (?:nenhum )?efeitos? colatera|milagr|"
    r"\d+(?:[.,]\d+)?\s?(?:mg|ml|gotas)\b)", re.I)
NUMERO = re.compile(r"(?<![\[\w])(\d+(?:[.,]\d+)?)\s?(%|por cento)?")


_VAZIAS = set("""a o as os um uma uns umas de do da dos das em no na nos nas por para pelo pela
com sem que se e ou mas como mais menos muito muita muitos muitas seu sua seus suas ser sao foi
sido tem ter pode podem este esta estes estas esse essa isso isto ao aos entre sobre tambem ja
nao sim quando onde qual quais ainda apenas cada outro outra outros outras forma modo uso usos
cannabis canabis maconha medicinal produto produtos estudo estudos pesquisa pesquisas brasil
pacientes paciente tratamento the of and in to for with on by is are""".split())


# Ponte portugues -> ingles: o texto sai em portugues e muitos resumos do
# PubMed estao em ingles. Sem isto, frase verdadeira era cortada.
_PT_EN = {
    "sono": "sleep", "insonia": "insomnia", "dor": "pain", "dores": "pain",
    "ansiedade": "anxiety", "epilepsia": "epilepsy", "convulsoes": "seizures",
    "convulsao": "seizure", "crises": "seizures", "espasticidade": "spasticity",
    "esclerose": "sclerosis", "cancer": "cancer", "nausea": "nausea",
    "nauseas": "nausea", "vomito": "vomiting", "vomitos": "vomiting",
    "apetite": "appetite", "inflamacao": "inflammation", "inflamatorio": "inflammatory",
    "criancas": "children", "idosos": "elderly", "dependencia": "dependence",
    "psicose": "psychosis", "adversos": "adverse", "seguranca": "safety",
    "eficacia": "efficacy", "ensaio": "trial", "ensaios": "trials",
    "revisao": "review", "melhora": "improvement", "melhorou": "improved",
    "reducao": "reduction", "reduziu": "reduced", "baixa": "low", "qualidade": "quality",
    "receptores": "receptors", "cerebro": "brain", "memoria": "memory",
    "autismo": "autism", "parkinson": "parkinson", "alzheimer": "alzheimer",
    "fibromialgia": "fibromyalgia", "enxaqueca": "migraine", "depressao": "depression",
    "cultivo": "cultivation", "plantas": "plants", "planta": "plant",
    "terpenos": "terpenes", "flores": "flowers", "solo": "soil", "lei": "law",
    "legislacao": "legislation", "proibicao": "prohibition", "politica": "policy",
    "canabidiol": "cbd", "cannabidiol": "cbd", "tetrahidrocanabinol": "thc",
    "tetrahydrocannabinol": "thc", "canabinoides": "cannabinoid",
    "canabinoide": "cannabinoid", "cannabinoids": "cannabinoid",
}


def _palavras_chave(txt):
    import unicodedata
    t = unicodedata.normalize("NFD", str(txt).lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    saida = set()
    for w in re.findall(r"[a-z]{3,}", t):
        w = _PT_EN.get(w, w)
        if w in _VAZIAS or (len(w) < 4 and w not in ("cbd", "thc", "dor")):
            continue
        saida.add(w[:5])
    return saida


def _fonte_apoia(frase, fonte):
    """A frase e a fonte citada falam da mesma coisa? Exige pelo menos duas
    palavras de conteudo em comum (comparando o comeco da palavra, para que
    'espasticidade' e 'spasticity' nao contem, mas 'epilepsia'/'epileptic'
    tambem nao -- por isso o resumo em ingles conta pelos termos tecnicos
    que coincidem, como 'cannabidiol', 'receptor', 'dravet')."""
    base = _palavras_chave(" ".join(str(fonte.get(k) or "") for k in ("titulo", "resumo", "texto_completo")))
    if not base:
        return True          # fonte sem resumo: nao da para julgar
    return len(_palavras_chave(frase) & base) >= 2


def _conferir_secao(texto, fontes, cortes, conferido_por_fato=False):
    # ── O FILTRO CORTAVA FRASE CERTA ────────────────────── (13/12/2026)
    #   Dois defeitos achados no teste das ordens da análise:
    #   1. "RDC nº 1.015/2026" era cortada como "número sem fonte": a base
    #      tirava o ponto de milhar (1015) e o texto não (1.015).
    #   2. "Lojas legais foram a fonte de 31% [1]" era cortada como "fonte
    #      não fala disso": a comparação é por palavra, e o resumo está em
    #      inglês ("legal stores"). A frase vinha de um fato com trecho
    #      literal conferido na fonte.
    #   No caminho do redator antialucinação cada frase já foi conferida
    #   contra o fato citado (trecho literal, números, população,
    #   sustentação), então a checagem por palavra é desligada ali. No
    #   gerador antigo ela continua.
    base = " ".join(str(f.get("resumo") or "") + " " + str(f.get("texto_completo") or "") + " " + str(f.get("titulo") or "") +
                    " " + str(f.get("ano") or "") for f in fontes)
    base_num = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", base).replace(",", ".")
    # 1) citacoes que nao existem
    def _ref(m):
        n = int(m.group(1))
        return m.group(0) if 1 <= n <= len(fontes) else "\u27e6X\u27e7"
    texto = re.sub(r"\[(\d{1,3})\]", _ref, texto)
    saida = []
    for paragrafo in texto.split("\n\n"):
        if paragrafo.lstrip().startswith("#"):
            saida.append(paragrafo); continue
        frases = re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9\"“(])", paragrafo)
        mantidas = []
        for fr in frases:
            sem_refs = re.sub(r"\[\d{1,3}\]", "", fr)
            if "\u27e6X\u27e7" in fr:
                cortes.append("citou fonte que nao existe: " + fr.replace("\u27e6X\u27e7", "[?]").strip()[:160]); continue
            if PROMESSAS.search(sem_refs):
                cortes.append("promessa/dose: " + fr.strip()[:160]); continue
            refs = [int(x) for x in re.findall(r"\[(\d{1,3})\]", fr) if 1 <= int(x) <= len(fontes)]
            if refs and not conferido_por_fato and not any(_fonte_apoia(sem_refs, fontes[n - 1]) for n in refs):
                cortes.append("fonte citada nao fala disso: " + fr.strip()[:160]); continue
            inventado = False
            for m in NUMERO.finditer(sem_refs):
                num = re.sub(r"(?<=\d)[.,](?=\d{3}\b)", "", m.group(1)).replace(",", ".")
                if len(num.replace(".", "")) < 2 and not m.group(2):
                    continue          # "3 fases", "2 tipos": numero pequeno de texto
                if num not in base_num:
                    inventado = True; break
            if inventado:
                cortes.append("numero sem fonte: " + fr.strip()[:160]); continue
            mantidas.append(fr)
        if mantidas:
            saida.append(" ".join(mantidas))
    return "\n\n".join(saida)


def _escrever_secao(tema, titulo_artigo, secao, anteriores, fontes, llm):
    titulo, objetivo, idx = secao
    # cada secao le no maximo 5 fontes COMPLETAS (cabe com folga na janela)
    fichas = "\n\n".join(_ficha(k, fontes[k - 1]) for k in idx[:5]) or "(sem fonte especifica)"
    pedido = (
        "Artigo: " + (titulo_artigo or tema) + "\nTema: " + tema +
        "\nSecoes ja escritas: " + (", ".join(anteriores) or "nenhuma") +
        "\n\nEscreva AGORA apenas a secao '" + titulo + "' (" + objetivo + "), com 350 a 550 "
        "palavras, em 3 a 6 paragrafos encadeados. Pode usar subtitulos ### se ajudar. "
        "Cite as fontes pelo numero entre colchetes, como [3]. Nao repita o que as secoes "
        "anteriores ja disseram. Comece direto pelo conteudo, sem repetir o titulo da secao."
        "\n\nFONTES DESTA SECAO (leia tudo):\n" + fichas)
    texto = llm([{"role": "system", "content": LINHA_EDITORIAL},
                 {"role": "user", "content": pedido}]) or ""
    texto = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", texto.strip())
    # (24/11) o modelo repetia o titulo como ### e fechava cada secao com
    # "### Conclusao" e "### Referencias" -- lista de referencias escrita
    # pelo modelo e exatamente onde mora o estudo inventado.
    texto = re.sub(r"^#{1,6}\s*" + re.escape(titulo) + r"\s*\n", "", texto, flags=re.I)
    texto = re.split(r"\n#{1,6}\s*(?:Refer[eê]ncias|Fontes|Bibliografia)\b.*", texto, flags=re.I)[0]
    texto = re.sub(r"\n#{1,6}\s*(?:Conclus[aã]o|Considera[cç][oõ]es finais)\s*\n", "\n\n", texto, flags=re.I)
    texto = re.sub(r"\bsuplementos?(?:\s+terap[eê]uticos?)?\b", "produtos de Cannabis", texto, flags=re.I)
    return "## " + titulo + "\n\n" + texto.strip()


def _redes(tema, titulo, md, llm, regra_titulo):
    pedido = (
        "Artigo pronto (trecho):\n" + md[:7000] +
        "\n\nCom base no artigo, responda SOMENTE JSON com: title (titulo final; " + regra_titulo +
        "), slug, excerpt (2 frases: a pergunta do leitor e o achado principal, sem 'tem ganhado "
        "espaço', 'cada vez mais' ou 'no cenário atual'), tags (6 a 10), slides (7 frases de no maximo 35 palavras "
        "para carrossel), instagram_caption (ate 150 palavras), whatsapp_summary (ate 120 palavras). "
        "Titulo sugerido na pauta: " + (titulo or tema))
    return _json_from_text(llm([{"role": "system", "content": LINHA_EDITORIAL},
                                {"role": "user", "content": pedido}]))


# ══════════════════════════════════════════════════════════════════════
# COLETADAS, SELECIONADAS, CITADAS                          (13/12/2026)
# ══════════════════════════════════════════════════════════════════════
#
#   Ordem 2 da análise do redator Soul. Até aqui toda fonte que a busca
#   trazia ia para o extrator, e o rodapé mostrava todas ("13 fontes
#   verificadas") mesmo quando o texto citava duas. Uma fonte fora do
#   assunto no extrator vira fato fora do assunto no texto.
#
#   Agora são três listas, com nomes:
#     coletadas    o que a busca trouxe (ou o Fred aprovou no passo 2)
#     selecionadas as 2 a 4 melhores para ESTA pergunta — só elas vão
#                  para o extrator
#     citadas      as que o texto de fato cita — só elas vão no rodapé
#
#   A nota de cada fonte olha seis coisas, antes de qualquer extração:
#     pergunta   quanto do assunto do tema a fonte cobre     (até 40)
#     população  se o tema fala de um grupo, a fonte fala dele (barra)
#     país       tema sobre o Brasil e estudo brasileiro      (+10)
#     desfecho   se o tema fala de um desfecho, a fonte mede  (barra)
#     desenho    a força do estudo, do soul_saber             (até 28)
#     recência   até 5 anos +10, até 10 +6, até 20 +2
#   Fonte que não responde à pergunta, de população diferente ou sem o
#   desfecho do tema é descartada, e o motivo vai para o diário.
#
#   Link colado à mão pelo Fred entra sempre (é escolha dele) e conta no
#   teto. Norma jurídica não conta no teto: só aparece no rodapé se o
#   texto citar.
TETO_FONTES = 4
PISO_FONTES = 2
# A consulta em inglês que a busca usou (o motor traduz o tema no passo 2).
# A seleção reaproveita a tradução em vez de pedir outra ao motor.
_CONSULTA_EN_POR_TEMA: dict[str, str] = {}

_POP_TEMA = {
    "idosos": (r"\bidos[oa]s?\b|terceira idade", r"older adult|elderly|\baged\b|geriatr|idos"),
    "crianças": (r"crianc|infantil|pediatr", r"child|pediatr|paediatr|infant|crianc"),
    "adolescentes": (r"adolescen|jovens", r"adolescen|teen|youth|young people|jovens"),
    "gestantes": (r"gestant|gravid|gestacao", r"pregnan|gestant|prenatal"),
    "mulheres": (r"\bmulher", r"\bwomen\b|female|mulher"),
    "veteranos": (r"veteran|militar", r"veteran|military"),
    "animais": (r"\banimais\b|\bcaes\b|\bgatos\b|\bpets?\b|veterinar", r"dog|cat|canine|feline|veterinar|animal"),
}
_DESFECHOS_EN = {
    "pain", "chronic pain", "neuropathic", "neuropathic pain", "cancer pain", "sleep", "insomnia",
    "nausea", "vomiting", "appetite", "epilepsy", "seizure", "seizures", "anxiety", "depression",
    "spasticity", "migraine", "headache", "fibromyalgia", "cachexia", "psychosis", "PTSD",
    "dependence", "withdrawal", "tinnitus", "agitation", "cognition", "memory",
}


def _conceitos_do_tema(tema: str) -> list[tuple[str, str]]:
    """Os assuntos do tema, cada um com o nome em português e em inglês.

    Só entra o que dá para procurar num resumo em inglês: o que a tabela
    traduz e as palavras da consulta em inglês que a busca usou. Palavra
    portuguesa sem tradução não entra, porque nunca casaria com um resumo
    em inglês e descartaria a fonte certa."""
    alvo = _sem_acento(tema)
    usados, conceitos = set(), []
    for pt in sorted(_PT_EN_BUSCA, key=len, reverse=True):
        if re.search(r"\b%s\b" % re.escape(pt), alvo) and not any(pt in u for u in usados):
            usados.add(pt)
            conceitos.append((pt, _PT_EN_BUSCA[pt]))
    en = _CONSULTA_EN_POR_TEMA.get(alvo.strip(), "")
    ja = {c[1].lower() for c in conceitos}
    for p in re.findall(r"[a-z][a-z-]{3,}", en.lower()):
        if (p in ja or p in _RUIDO_BUSCA or _PALAVRAS_DE_CANNABIS.search(p)
                or p in ("users", "study", "studies", "effects", "people", "brazil")):
            continue
        ja.add(p)
        conceitos.append((p, p))
    return conceitos


def _cobre(texto: str, pt: str, en: str) -> bool:
    return any(t[:5].lower() in texto for t in (pt, en) if t)


def avaliar_fonte(tema: str, f: dict[str, Any], ano_atual: int | None = None) -> dict[str, Any]:
    """Nota e motivo de UMA fonte para ESTA pergunta. Não chama a rede."""
    import datetime as _dt
    ano_atual = ano_atual or _dt.date.today().year
    texto = _sem_acento(" ".join(str(f.get(k) or "") for k in ("titulo", "resumo", "periodico")))
    tema_s = _sem_acento(tema)
    conceitos = _conceitos_do_tema(tema)
    cobertos = [c for c in conceitos if _cobre(texto, *c)]
    pergunta = (len(cobertos) / len(conceitos)) if conceitos else 1.0
    desfechos = [c for c in conceitos if c[1] in _DESFECHOS_EN]
    motivo = ""
    if conceitos and not cobertos:
        motivo = "não trata do assunto do tema (%s)" % ", ".join(c[0] for c in conceitos[:4])
    elif desfechos and not any(_cobre(texto, *c) for c in desfechos):
        motivo = "não mede o desfecho do tema (%s)" % ", ".join(c[0] for c in desfechos)
    pops = [k for k, (rx_t, _) in _POP_TEMA.items() if re.search(rx_t, tema_s)]
    if not motivo and pops and not any(re.search(_POP_TEMA[k][1], texto) for k in pops):
        motivo = "população diferente da pergunta (o tema fala de %s)" % ", ".join(pops)
    quer_brasil = bool(re.search(r"\bbrasil\w*", tema_s))
    e_brasil = bool(re.search(r"\b(brazil\w*|brasil\w*)\b", texto))
    try:
        import soul_saber as _sb
        desenho, forca = _sb.classificar(f)
        rotulo = _sb.ROTULO.get(desenho, desenho)
    except Exception:
        desenho, forca, rotulo = "outro", 0, "desenho não identificado"
    try:
        idade = ano_atual - int(str(f.get("ano") or "")[:4])
    except ValueError:
        idade = 99
    recencia = 10 if idade <= 5 else 6 if idade <= 10 else 2 if idade <= 20 else 0
    nota = round(pergunta * 40 + forca * 4 + recencia + (10 if (quer_brasil and e_brasil) else 0))
    return {"titulo": str(f.get("titulo") or "")[:160], "ano": f.get("ano"), "nota": nota,
            "pergunta": round(pergunta, 2), "desenho": rotulo, "forca": forca,
            "recencia": recencia, "brasil": e_brasil, "motivo_descarte": motivo}


def selecionar_fontes(tema: str, fontes: list[dict[str, Any]],
                      teto: int = TETO_FONTES) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(selecionadas, relatório). Normas passam direto e não contam no teto."""
    normas = [f for f in fontes if f in FONTES_JURIDICAS or f.get("fonte") == "ANVISA"]
    estudos = [f for f in fontes if f not in normas]
    manuais = [f for f in estudos if f.get("manual")]
    avaliadas = []
    for f in estudos:
        if f.get("manual"):
            continue
        av = avaliar_fonte(tema, f)
        avaliadas.append((av, f))
    aptas = sorted([x for x in avaliadas if not x[0]["motivo_descarte"]], key=lambda x: -x[0]["nota"])
    vagas = max(0, teto - len(manuais))
    escolhidas = manuais + [f for _, f in aptas[:vagas]]
    descartes = [{"titulo": av["titulo"], "motivo": av["motivo_descarte"]}
                 for av, _ in avaliadas if av["motivo_descarte"]]
    descartes += [{"titulo": av["titulo"], "motivo": "ficou fora do teto de %d (nota %d)" % (teto, av["nota"])}
                  for av, _ in aptas[vagas:]]
    rel = {"coletadas": len(estudos), "selecionadas": len(escolhidas), "teto": teto,
           "notas": [dict(av, selecionada=(f in escolhidas)) for av, f in avaliadas],
           "descartes": descartes}
    return escolhidas + normas, rel


def gerar_artigo(tema: str, llm: Callable[[list[dict[str, str]]], str],
                 urls_fontes: list[str] | None = None,
                 fontes_aprovadas: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Artigo robusto em etapas. Se algo falhar no caminho, cai no gerador
    antigo de uma chamada so, para nunca deixar o Fred sem artigo."""
    tema = str(tema or "").strip()
    if len(tema) < 8 or len(tema) > 300:
        raise ValueError("O tema deve ter entre 8 e 300 caracteres.")
    # O diário começa AQUI, antes de coletar — assim as fontes recusadas
    # por qualidade aparecem na tela em vez de serem apagadas depois.
    try:
        import soul_diario
        soul_diario.limpar()
        soul_diario.anotar("Pesquisa iniciada", tema[:160], "nota")
    except Exception:
        pass
    # O MOTOR VIAJA PARA A BUSCA                            (01/12/2026)
    #   É ele que traduz o tema para a consulta do PubMed. Ver
    #   O PUBMED NÃO LÊ PORTUGUÊS. Sem o motor a tabela ainda traduz o
    #   vocabulário comum, então passar o llm melhora, não habilita.
    # AS FONTES QUE O FRED APROVOU SAO AS QUE ENTRAM           (13/12/2026)
    #   O passo 3 (redigir) refazia a busca do zero, agora com o motor
    #   traduzindo -- outra consulta, outras fontes. O Fred aprovava uma
    #   lista no passo 2 e o artigo saia de outra (ou parava em "Achei so
    #   1 estudo"). Com a lista aprovada, ela e usada como esta.
    fontes = limpar_fontes_aprovadas(fontes_aprovadas) if fontes_aprovadas else []
    if contar_estudos(fontes) < 3:
        fontes = coletar_fontes(tema, urls_fontes or [], llm)
    else:
        try:
            import soul_diario
            soul_diario.anotar("Fontes aprovadas por você",
                               "%d estudo(s) da lista do passo 2" % contar_estudos(fontes), "ok")
        except Exception:
            pass
    # SEM FONTE, SEM ARTIGO                                     (25/11/2026)
    #   "Relatos de Pacientes com Fibromialgia" saiu com UMA fonte (a ANVISA,
    #   que entra em todo artigo) e o modelo inventou a lista de referencias.
    #   Com menos de 3 estudos de verdade sobre o tema, o certo e parar e
    #   pedir outro tema ou links -- nao escrever.
    reais = [f for f in fontes if f.get("fonte") != "ANVISA" and f not in FONTES_JURIDICAS]
    if len(reais) < 3:
        raise ValueError("Achei so %d estudo(s) sobre este tema nas bases (PubMed, Europe PMC e OpenAlex). "
                         "Sem pelo menos 3 fontes eu nao escrevo, para nao inventar. "
                         "Tente o tema com outras palavras (de preferencia em ingles) "
                         "ou cole os links dos estudos." % len(reais))
    # ── REDATOR ANTIALUCINAÇÃO ─────────────────────────────── (30/11/2026)
    #   Extrator (trecho literal conferido pelo código) -> Redator (só com os
    #   fatos) -> Auditor (código + IA temperatura 0). Sem evidência
    #   suficiente, NÃO escreve: o ValueError sobe para a tela do Bigode.
    #   O plano B de uma chamada só foi removido de propósito: era o caminho
    #   que escrevia sem conferência, e o pedido do Fred é "não pode alucinar
    #   em hipótese alguma". Detalhes em soul_antialucinacao.py.
    import soul_antialucinacao as _sa
    try:
        import soul_variedade
        regra = soul_variedade.regra_de_titulo()
    except Exception:
        regra = ""
    # O EIXO VIAJA PARA O PORTÃO DE EVIDÊNCIA              (01/12/2026)
    #   `_eixo_do_tema` já existia e já escolhia as seções e a capa; o
    #   portão de evidência não o conhecia e aplicava a régua clínica a
    #   todos os quatro pilares. Ver O RIGOR É POR PILAR no
    #   soul_antialucinacao.py. Uma linha, porque o dado já estava aqui.
    eixo = _eixo_do_tema(tema)
    try:
        import soul_diario as _dia
    except Exception:
        class _dia:            # type: ignore
            anotar = staticmethod(lambda *a, **k: None)
    # A trava de fonte repetida vem ANTES da seleção e da numeração. Ela
    # ficava dentro do `_gerar_artigo_unico`, depois de o redator já ter
    # numerado as fontes: se uma caísse ali, todos os [n] seguintes
    # passavam a apontar para a fonte errada.
    fontes = _barrar_repetidas(fontes, _dia)
    coletadas = list(fontes)
    fontes, selecao = selecionar_fontes(tema, fontes)
    _dia.anotar("Seleção editorial",
                "%d coletada(s) → %d selecionada(s) (teto %d)"
                % (selecao["coletadas"], selecao["selecionadas"], selecao["teto"]),
                "ok" if selecao["selecionadas"] >= PISO_FONTES else "erro")
    for d in selecao["descartes"][:10]:
        _dia.anotar("Fonte descartada", "%s — %s" % (d["titulo"][:70], d["motivo"]), "nota")
    if selecao["selecionadas"] < PISO_FONTES:
        raise ValueError(
            "Só %d estudo(s) responde(m) de fato a este tema depois da seleção editorial "
            "(mínimo %d). Motivos dos descartes: %s. Tente o tema com outras palavras ou "
            "cole os links dos estudos." % (selecao["selecionadas"], PISO_FONTES, "; ".join(
                sorted({d["motivo"] for d in selecao["descartes"]})[:3]) or "nenhum"))
    try:
        import soul_auditor as _aud
        tem_brasil = _aud.fontes_tem_brasil(fontes)
    except ImportError:
        tem_brasil = True
    res = _sa.gerar(tema, fontes, llm, eixo, tem_brasil)
    md = res["markdown"]
    # ── PASSE DE VOZ (ordem 5) ───────────────────────────── (13/12/2026)
    #   Separado, depois do auditor, e só corta. Ver soul_variedade.
    try:
        import soul_variedade as _var
        md, _cortes_voz = _var.passe_de_voz(md)
        if _cortes_voz:
            _dia.anotar("Passe de voz", "%d corte(s): %s" % (
                len(_cortes_voz), "; ".join(_cortes_voz[:4])), "nota")
    except Exception:
        _cortes_voz = []
    meta = _redes(tema, res["titulo"], md, llm, regra)
    cortes_redes = _sa.filtrar_redes(meta, md)
    meta["title"] = str(meta.get("title") or res["titulo"] or tema).strip()
    meta["article_markdown"] = md
    artigo = _gerar_artigo_unico(tema, llm, urls_fontes, obj_pronto=meta,
                                 fontes_prontas=fontes)
    artigo["cortes"] = list(artigo.get("cortes") or []) + cortes_redes + _cortes_voz
    artigo["fontes_coletadas"] = [{"titulo": f.get("titulo"), "url": f.get("url")} for f in coletadas]
    artigo["selecao_editorial"] = selecao
    artigo["antialucinacao"] = res["relatorio"]
    if not res["aprovado"]:
        # Erro crítico depois de 2 correções: vira rascunho MARCADO, com o
        # relatório no topo, para revisão humana (plano do Fred, item 2).
        artigo["titulo"] = "[REVISAR] " + artigo["titulo"]
        artigo["html"] = _sa.relatorio_html(res["relatorio"]) + artigo["html"]
        laudo = dict(artigo.get("laudo") or {})
        if laudo.get("veredito") == "APROVADO":
            laudo["veredito"] = "CORRIGIR"
        laudo["avisos"] = list(laudo.get("avisos") or []) + res["relatorio"]["criticos"]
        artigo["laudo"] = laudo
    return artigo


def _safe_outdir(cfg: dict[str, Any], slug: str) -> Path:
    root = Path(str(cfg.get("pasta_saida") or DEFAULT_OUTPUT)).expanduser().resolve()
    dest = (root / slug).resolve()
    if root != dest and root not in dest.parents:
        raise ValueError("Destino do kit social escapou da pasta configurada.")
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def _render_carousel(slides: list[str], destination: Path, background: Path | None = None) -> list[str]:
    try:
        from PIL import Image, ImageDraw, ImageFont, ImageOps
    except ImportError:
        return []
    if len(slides) != 7:
        raise ValueError("O carrossel precisa de 7 slides.")
    try:
        font_path = next(p for p in [Path("C:/Windows/Fonts/arial.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf")] if p.exists())
    except StopIteration:
        font_path = None
    titlefont = ImageFont.truetype(str(font_path), 58) if font_path else ImageFont.load_default()
    bodyfont = ImageFont.truetype(str(font_path), 42) if font_path else ImageFont.load_default()
    made = []
    for i, text in enumerate(slides, 1):
        if background and background.is_file():
            im = Image.open(background).convert("RGB")
            im = ImageOps.fit(im, (1080, 1350), method=Image.Resampling.LANCZOS)
            # Painel de contraste reprodutível, sem ocultar a imagem inteira.
            overlay = Image.new("RGBA", im.size, (6, 10, 14, 0))
            od = ImageDraw.Draw(overlay)
            od.rounded_rectangle((48, 120, 1032, 1220), radius=36, fill=(8, 12, 18, 205))
            im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
        else:
            im = Image.new("RGB", (1080, 1350), (14, 24, 32))
            d = ImageDraw.Draw(im)
            d.rectangle((0, 0, 1080, 18), fill=(139, 184, 143))
        d = ImageDraw.Draw(im)
        d.text((92, 70), "SOUL · EDUCAÇÃO EM SAÚDE", font=bodyfont, fill=(207, 232, 207))
        d.text((92, 180), "%02d / 07" % i, font=bodyfont, fill=(157, 192, 139))
        words = text.split(); lines=[]; line=""
        for word in words:
            candidate = (line + " " + word).strip()
            if d.textbbox((0,0), candidate, font=titlefont)[2] <= 880:
                line = candidate
            else:
                if line: lines.append(line)
                line=word
        if line: lines.append(line)
        if len(lines) > 10:
            lines = lines[:10]; lines[-1] = lines[-1].rstrip(".,;:") + "…"
        y = 310
        for line in lines:
            d.text((92, y), line, font=titlefont, fill=(247, 247, 240)); y += 83
        d.text((92, 1180), "Conteúdo educativo · converse com profissional de saúde", font=bodyfont, fill=(203, 213, 203))
        path = destination / ("carrossel-%02d.png" % i)
        im.save(path, format="PNG", optimize=True); made.append(str(path))
    return made


def montar_kit(artigo: dict[str, Any], background: Path | None = None,
               cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or _ler_config()
    dest = _safe_outdir(cfg, artigo["slug"])
    (dest / "artigo.md").write_text(artigo["markdown"] + "\n", encoding="utf-8")
    (dest / "artigo.html").write_text(artigo["html"] + "\n", encoding="utf-8")
    (dest / "fontes.json").write_text(json.dumps(artigo["fontes"], ensure_ascii=False, indent=2), encoding="utf-8")
    (dest / "legenda-tecnica.txt").write_text(artigo["legenda_instagram"] + "\n", encoding="utf-8")
    (dest / "whatsapp.txt").write_text(artigo["resumo_whatsapp"] + "\n", encoding="utf-8")
    imgs = _render_carousel(artigo["slides"], dest, background)
    return {"pasta": str(dest), "artigo": str(dest / "artigo.md"),
            "fontes": str(dest / "fontes.json"), "legenda": str(dest / "legenda-tecnica.txt"),
            "whatsapp": str(dest / "whatsapp.txt"), "carrossel": imgs,
            "fundo": "pipi" if background and background.is_file() else "tipográfico sem capa Pipi",
            "aviso": "Kit social sem imagem Pipi." if not imgs or not (background and background.is_file()) else ""}


def _wp_media(path: Path, cfg: dict[str, Any]) -> int:
    data = path.read_bytes()
    if len(data) > 20_000_000:
        raise ValueError("A capa excede 20 MB.")
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "application/octet-stream"
    extra_h = {"Content-Disposition": 'attachment; filename="%s"' % path.name}
    value = _wp_request("POST", "/media", cfg=cfg, raw=data, content_type=mime,
                        extra_headers=extra_h, timeout=60)
    if not isinstance(value, dict) or not value.get("id"):
        raise RuntimeError("WordPress não retornou o ID da mídia.")
    return int(value["id"])


def _tag_ids(nomes, cfg):
    ids = []
    for nome in [str(n).strip() for n in nomes if str(n).strip()][:10]:
        achadas = _wp_request("GET", "/tags?per_page=20&search=" + urllib.parse.quote(nome),
                              cfg=cfg, timeout=20) or []
        igual = [t for t in achadas if str(t.get("name", "")).strip().lower() == nome.lower()]
        if igual:
            ids.append(int(igual[0]["id"]))
        else:
            nova = _wp_request("POST", "/tags", {"name": nome}, cfg=cfg, timeout=20)
            if isinstance(nova, dict) and nova.get("id"):
                ids.append(int(nova["id"]))
    return ids


def criar_rascunho(artigo: dict[str, Any], *, capa: Path | None = None,
                   cfg: dict[str, Any] | None = None,
                   ignorar_laudo: bool = False) -> dict[str, Any]:
    # ── O PORTÃO ──────────────────────────────────────────── (27/11/2026)
    #
    #   Erro que não se discute não vira rascunho: número inventado, norma
    #   revogada apresentada como vigente, sigla jurídica expandida errado,
    #   citação para referência que não existe.
    #
    #   `ignorar_laudo=True` existe para o caso em que o Fred leu os
    #   bloqueios e decidiu publicar assim mesmo. É decisão dele, e tem de
    #   ser explícita -- não um padrão. Automação que se deixa ignorar por
    #   omissão não protege ninguém.
    laudo = (artigo or {}).get("laudo") or {}
    if not ignorar_laudo and laudo.get("veredito") == "BLOQUEADO":
        problemas = laudo.get("bloqueios") or []
        raise ValueError(
            "O revisor bloqueou este artigo e NENHUM rascunho foi criado "
            "no WordPress.\n\n" + "\n".join("  • " + p for p in problemas) +
            "\n\nCorrija o texto e gere de novo, ou publique assumindo o "
            "risco com ignorar_laudo=True.")

    cfg = cfg or _ler_config()
    media_id = 0
    if capa and Path(capa).is_file():
        try:
            media_id = _wp_media(capa, cfg)
        except Exception as _e_capa:
            print("       [!] Aviso upload imagem WordPress: %s (criando rascunho sem imagem vinculada)..." % _e_capa)
    payload: dict[str, Any] = {"title": artigo["titulo"], "slug": artigo["slug"],
                               "excerpt": artigo["resumo"], "content": artigo["html"],
                               "status": "draft", "comment_status": "closed"}
    if media_id:
        payload["featured_media"] = media_id
        try:   # (24/11) capa sem texto alternativo: ruim para acessibilidade e Google
            _wp_request("POST", "/media/%d" % media_id,
                        {"alt_text": str(artigo["titulo"])[:200]}, cfg=cfg, timeout=30)
        except Exception:
            pass
    try:       # (24/11) as tags eram geradas e nunca enviadas
        tag_ids = _tag_ids(artigo.get("tags") or [], cfg)
        if tag_ids:
            payload["tags"] = tag_ids
    except Exception:
        pass
    categoria_ids = cfg.get("categorias") or []
    if categoria_ids:
        payload["categories"] = [int(x) for x in categoria_ids if int(x) > 0][:50]
    result = _wp_request("POST", "/posts", payload, cfg=cfg, timeout=60)
    if not isinstance(result, dict) or not result.get("id") or result.get("status") != "draft":
        raise RuntimeError("WordPress não confirmou um post em rascunho; revise antes de repetir para evitar duplicação.")
    edit_link = _safe_site(cfg["url"]).rstrip("/") + "/wp-admin/post.php?post=%d&action=edit" % int(result["id"])

    # ── AGORA AS FONTES VIRAM "GASTAS" ─────────────────── (27/11/2026)
    #
    #   Só aqui, depois de o rascunho existir de verdade. Registrar antes
    #   queimaria as fontes num artigo que talvez não saísse -- e o
    #   assunto ficaria sem material para sempre, por causa de uma
    #   tentativa que falhou.
    #
    #   Eu tinha escrito o livro-caixa e esquecido esta chamada. Sem ela a
    #   regra do Fred ("não pode repetir fonte em artigo") existia no
    #   papel e não valia na prática: o arquivo nunca receberia uma linha.
    try:
        import soul_fontes_usadas as _fu
        _base = Path(str((cfg.get("pasta_saida") or DEFAULT_OUTPUT)))
        _n = _fu.registrar(artigo.get("fontes") or [], _base,
                           slug=str(artigo.get("slug") or ""),
                           titulo=str(artigo.get("titulo") or ""))
        try:
            import soul_diario
            soul_diario.anotar("Fontes marcadas como usadas",
                               "%d fonte(s) não poderão ser reaproveitadas" % _n,
                               "nota")
        except Exception:
            pass
    except Exception:
        pass

    return {"id": int(result["id"]), "status": "draft", "titulo": artigo["titulo"],
            "link": result.get("link", ""), "edit_link": edit_link,
            "media_id": media_id, "publicado": False}


def listar_rascunhos(limite: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(50, int(limite)))
    items = _wp_request("GET", "/posts?status=draft&context=edit&per_page=%d&orderby=date&order=desc" % limit)
    if not isinstance(items, list):
        return []
    out=[]
    for p in items:
        title = p.get("title") or {}; content = p.get("content") or {}; excerpt = p.get("excerpt") or {}
        out.append({"id": int(p.get("id") or 0), "titulo": str(title.get("rendered") or ""),
                    "conteudo": _html_text(content.get("rendered") or "", 60000),
                    "resumo": _html_text(excerpt.get("rendered") or "", 2000),
                    "status": p.get("status"), "link": p.get("link", ""),
                    "edit_link": _safe_site(_ler_config()["url"]).rstrip("/") +
                                "/wp-admin/post.php?post=%d&action=edit" % int(p.get("id") or 0)})
    return out


def publicar_rascunho(post_id: int, *, confirmacao_explicita: bool = False) -> dict[str, Any]:
    if not confirmacao_explicita:
        return {"ok": False, "requer_confirmacao": True,
                "mensagem": "A publicação é pública. Revise o rascunho e confirme explicitamente."}
    ident = int(post_id)
    if ident <= 0:
        raise ValueError("ID de rascunho inválido.")
    atual = _wp_request("GET", "/posts/%d?context=edit" % ident)
    if not isinstance(atual, dict) or atual.get("status") != "draft":
        raise RuntimeError("Só é permitido publicar um post que ainda esteja em rascunho.")
    result = _wp_request("POST", "/posts/%d" % ident,
                         {"status": "publish"})
    if not isinstance(result, dict) or result.get("status") != "publish":
        raise RuntimeError("O WordPress não confirmou a publicação.")
    return {"ok": True, "id": ident, "status": "publish", "link": result.get("link", "")}


def _run_job(job_id: str, tema: str, urls: list[str], llm, capa_cb):
    with _LOCK:
        _JOBS[job_id].update(estado="pesquisando", progresso="Consultando fontes verificáveis")
    try:
        article = gerar_artigo(tema, llm, urls)
        background = None
        cover_error = ""
        if capa_cb:
            with _LOCK: _JOBS[job_id].update(estado="capa", progresso="Solicitando capa à Pipi IA")
            try:
                candidate = capa_cb("Imagem editorial educativa, sem folhas de cannabis, sem alegações médicas, sem texto: " + article["titulo"])
                if candidate and Path(candidate).is_file():
                    background = Path(candidate)
            except Exception as exc:
                cover_error = str(exc)[:240]
        cfg = _ler_config()
        kit = montar_kit(article, background, cfg)
        with _LOCK: _JOBS[job_id].update(estado="wordpress", progresso="Criando somente rascunho WordPress")
        draft = criar_rascunho(article, capa=background, cfg=cfg)
        result = {"ok": True, "artigo": article, "kit": kit, "wordpress": draft,
                  "aviso_capa": cover_error or kit.get("aviso", ""), "publicado": False}
        with _LOCK: _JOBS[job_id].update(estado="concluido", progresso="Rascunho criado", resultado=result)
    except Exception as exc:
        with _LOCK: _JOBS[job_id].update(estado="erro", progresso="A execução foi interrompida", erro=str(exc)[:500])


def iniciar_job(tema: str, urls: list[str], llm: Callable, capa_cb: Callable | None = None) -> dict[str, str]:
    tema = str(tema or "").strip()
    if not tema:
        raise ValueError("Informe o tema.")
    if not _resumo_config().get("configurado"):
        raise RuntimeError("Configure e teste a conexão WordPress antes de iniciar o fluxo.")
    job_id = uuid.uuid4().hex[:12]
    with _LOCK:
        _JOBS[job_id] = {"id": job_id, "estado": "fila", "progresso": "Na fila", "criado": time.time()}
    threading.Thread(target=_run_job, args=(job_id, tema, urls or [], llm, capa_cb),
                     daemon=True, name="soul-%s" % job_id).start()
    return {"ok": True, "job_id": job_id, "estado": "fila"}


def obter_job(job_id: str) -> dict[str, Any] | None:
    with _LOCK:
        job = _JOBS.get(str(job_id))
        return dict(job) if job else None


def listar_jobs() -> list[dict[str, Any]]:
    with _LOCK:
        return [dict(j) for j in sorted(_JOBS.values(), key=lambda x: x.get("criado", 0), reverse=True)]


def criar_rotina(agenda_module, tema_terca: str, tema_quinta: str, hora: str = "09:00",
                 ativa: bool = False) -> dict[str, Any]:
    """Criar duas rotinas semanais nativas do Bigode, desativadas por padrão."""
    temas = [("terca", str(tema_terca or "").strip()), ("quinta", str(tema_quinta or "").strip())]
    if any(len(t) < 8 or len(t) > 300 for _, t in temas):
        raise ValueError("Informe dois temas editoriais de 8 a 300 caracteres.")
    try:
        hh, mm = map(int, hora.split(":")); assert 0 <= hh <= 23 and 0 <= mm <= 59
    except Exception:
        raise ValueError("Horário inválido; use HH:MM.") from None
    existentes = [t for t in agenda_module.listar() if t.get("executor") == "soul_artigo"]
    result=[]
    for dia, tema in temas:
        anterior = next((t for t in existentes if t.get("dia_semana") == dia), {})
        r = agenda_module.salvar({"id": anterior.get("id", ""),
                                  "nome": "Soul · rascunho %s" % dia.title(),
                                  "pergunta": "Criar artigo científico educacional para o tema: " + tema,
                                  "tipo": "semanal", "hora": hora, "dia_semana": dia,
                                  "ativa": bool(ativa), "executor": "soul_artigo", "tema": tema})
        if not r.get("ok"):
            raise RuntimeError(r.get("erro") or "Não foi possível salvar a rotina Soul.")
        result.append({"id": r["id"], "dia": dia, "hora": hora, "ativa": bool(ativa), "tema": tema})
    return {"ok": True, "rotinas": result, "aviso": "Cada execução cria apenas rascunho; nunca publica."}


def executar_rotina(alvo: dict[str, Any], llm: Callable, capa_cb: Callable | None = None) -> dict[str, Any]:
    """Executado pelo scheduler já existente. Erros seguem para o histórico da agenda."""
    if not _resumo_config().get("configurado"):
        raise RuntimeError("WordPress não configurado; nenhum artigo foi gerado.")
    tema = str(alvo.get("tema") or "").strip()
    urls = list(alvo.get("urls_fontes") or [])
    article = gerar_artigo(tema, llm, urls)
    background = None
    if capa_cb:
        try:
            candidate = capa_cb("Imagem editorial educativa, sem texto e sem alegações médicas: " + article["titulo"])
            if candidate and Path(candidate).is_file(): background = Path(candidate)
        except Exception:
            pass  # O agendamento não inventa capa; artigo permanece revisável como rascunho.
    kit = montar_kit(article, background)
    draft = criar_rascunho(article, capa=background)
    return {"texto": "Rascunho Soul criado: %s — %s\nKit: %s\nStatus: draft; não publicado." %
                     (article["titulo"], draft.get("edit_link", ""), kit["pasta"]),
            "acoes": ["WordPress: rascunho %s" % draft["id"]], "wordpress": draft, "kit": kit}
