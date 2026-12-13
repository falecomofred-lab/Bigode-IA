#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Venure.com.br - Tecnologia
"""
LOJA DE SKILLS - buscar e instalar skills abertas             (30/09/2026)

O mesmo que o "Find Skills" (vercel-labs/skills) faz no Claude Code, mas
dentro do Bigode e sem precisar de Node:

  buscar("planilha")       -> pesquisa no catalogo publico skills.sh
  listar_repo("dono/repo") -> abre o repositorio no GitHub e lista as
                              pastas que tem SKILL.md
  instalar("dono/repo", ["nome"]) -> copia as pastas para habilidades\\

De onde vem cada coisa
  - Busca: https://skills.sh/api/search (a mesma que o `npx skills find`
    usa por baixo). Nao e uma API documentada: se mudar, a busca avisa e o
    campo "dono/repo" continua funcionando.
  - Download: o .zip publico do GitHub (codeload.github.com). Sem token.

O que e seguro e o que nao e
  - O Bigode NUNCA executa script de dentro de uma skill. Ele so le o
    SKILL.md como instrucao. Scripts vem junto (a skill pode citar), mas
    rodar comando continua sendo acao vermelha, com a sua aprovacao.
  - Mesmo assim, SKILL.md e texto que entra no prompt: instale so de quem
    voce confia. Cada skill instalada ganha um ORIGEM.txt dizendo de onde
    veio, quando, e a licenca do repositorio.
  - Nada e sobrescrito sem voce pedir.

Venure - venure.com.br
"""

import io
import json
import re
import shutil
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
HABILIDADES = BASE / "habilidades"
UA = {"User-Agent": "Bigode-IA (venure.com.br)"}
MAX_ZIP = 40 * 1024 * 1024
MAX_SKILL = 3 * 1024 * 1024

RECOMENDADOS = [
    {"repo": "addyosmani/agent-skills", "nome": "Agent Skills (Addy Osmani)",
     "descricao": "25 skills de engenharia de software: planejar, construir, testar, revisar, publicar. MIT."},
    {"repo": "firecrawl/anydoc", "nome": "AnyDoc",
     "descricao": "Converter Word, Excel, PowerPoint e PDF em Markdown (economiza tokens). MIT."},
    {"repo": "vercel-labs/skills", "nome": "Find Skills (Vercel)",
     "descricao": "Como achar e avaliar skills no ecossistema aberto."},
]


def _repo_ok(repo):
    repo = str(repo or "").strip()
    repo = re.sub(r"^https?://github\.com/", "", repo).strip("/")
    repo = re.sub(r"\.git$", "", repo)
    return repo if re.fullmatch(r"[A-Za-z0-9_.\-]{1,100}/[A-Za-z0-9_.\-]{1,100}", repo) else ""


def _ident(nome):
    ident = re.sub(r"[^a-z0-9]+", "-", str(nome or "").lower()).strip("-")[:63]
    return ident if re.fullmatch(r"[a-z0-9][a-z0-9\-]{0,63}", ident or "") else ""


def buscar(consulta, limite=15):
    consulta = str(consulta or "").strip()[:100]
    if len(consulta) < 2:
        return {"ok": False, "erro": "Digite o que procura (ex.: planilha, contrato, react)."}
    url = "https://skills.sh/api/search?%s" % urllib.parse.urlencode({"q": consulta, "limit": limite})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
            dados = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as erro:
        return {"ok": False, "erro": "A busca do skills.sh nao respondeu (%s). Voce ainda pode "
                                     "digitar dono/repositorio direto." % erro}
    saida = []
    for s in (dados.get("skills") or [])[:limite]:
        repo = _repo_ok(s.get("source"))
        if not repo:
            continue
        saida.append({"repo": repo, "skill": str(s.get("skillId") or s.get("name") or "")[:80],
                      "instalacoes": int(s.get("installs") or 0),
                      "url": "https://skills.sh/%s/%s" % (repo, s.get("skillId") or "")})
    return {"ok": True, "resultados": saida}


def _baixar_zip(repo):
    """O .zip do GitHub; se a rede bloquear, `git clone --depth 1` (o git ja
    esta no PC para o GitHub do Bigode) e empacota a copia do mesmo jeito."""
    url = "https://codeload.github.com/%s/zip/HEAD" % repo
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            bruto = r.read(MAX_ZIP + 1)
        if len(bruto) > MAX_ZIP:
            raise RuntimeError("repositorio grande demais (mais de 40 MB)")
        return zipfile.ZipFile(io.BytesIO(bruto))
    except RuntimeError:
        raise
    except Exception as erro_zip:
        if not shutil.which("git"):
            raise RuntimeError("download bloqueado (%s) e o git nao esta instalado" % erro_zip)
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp) / "repo"
        r = subprocess.run(["git", "clone", "--depth", "1", "--quiet",
                            "https://github.com/%s.git" % repo, str(destino)],
                           capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            raise RuntimeError("git clone falhou: %s" % (r.stderr or "").strip()[:200])
        buf = io.BytesIO()
        total = 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            prefixo = repo.split("/")[1] + "-HEAD/"
            for arq in destino.rglob("*"):
                if arq.is_file() and ".git" not in arq.relative_to(destino).parts:
                    total += arq.stat().st_size
                    if total > MAX_ZIP:
                        raise RuntimeError("repositorio grande demais (mais de 40 MB)")
                    z.write(arq, prefixo + arq.relative_to(destino).as_posix())
        return zipfile.ZipFile(io.BytesIO(buf.getvalue()))


def _cabecalho(texto):
    meta = {}
    if texto.lstrip().startswith("---"):
        partes = texto.split("---", 2)
        if len(partes) >= 3:
            for linha in partes[1].splitlines():
                if ":" in linha:
                    k, v = linha.split(":", 1)
                    meta[k.strip().lower()] = v.strip().strip('"').strip("'")
    return meta


def _skills_do_zip(z):
    """{pasta_no_zip: {nome, descricao}} para cada SKILL.md do repositorio."""
    achadas = {}
    for n in z.namelist():
        if n.endswith("/SKILL.md") and "/." not in n:
            pasta = n[:-len("SKILL.md")]
            try:
                meta = _cabecalho(z.read(n).decode("utf-8", "ignore"))
            except Exception:
                meta = {}
            nome = meta.get("name") or pasta.rstrip("/").split("/")[-1]
            achadas[pasta] = {"nome": nome, "descricao": meta.get("description", "")[:300]}
    return achadas


def _licenca(z):
    for n in z.namelist():
        partes = n.split("/")
        if len(partes) == 2 and re.fullmatch(r"(?i)licen[sc]e(\.md|\.txt)?", partes[1]):
            try:
                return z.read(n).decode("utf-8", "ignore")
            except Exception:
                return ""
    return ""


def listar_repo(repo):
    repo = _repo_ok(repo)
    if not repo:
        return {"ok": False, "erro": "Use o formato dono/repositorio (ex.: addyosmani/agent-skills)."}
    try:
        z = _baixar_zip(repo)
    except Exception as erro:
        return {"ok": False, "erro": "Nao consegui baixar %s do GitHub: %s" % (repo, erro)}
    achadas = _skills_do_zip(z)
    if not achadas:
        return {"ok": False, "erro": "Nenhum SKILL.md em %s." % repo}
    instaladas = {p.name for p in HABILIDADES.iterdir()} if HABILIDADES.exists() else set()
    lic = _licenca(z)
    tipo = ""
    for nome_lic in ("MIT", "Apache", "BSD", "GPL", "MPL", "CC0", "Unlicense"):
        if nome_lic.lower() in lic[:400].lower():
            tipo = nome_lic
            break
    lista = [{"nome": v["nome"], "id": _ident(v["nome"]), "descricao": v["descricao"],
              "instalada": _ident(v["nome"]) in instaladas} for v in achadas.values()]
    lista.sort(key=lambda s: s["nome"])
    return {"ok": True, "repo": repo, "licenca": tipo or ("ver LICENSE" if lic else "sem LICENSE"),
            "skills": lista}


def instalar(repo, nomes, sobrescrever=False):
    repo = _repo_ok(repo)
    if not repo:
        return {"ok": False, "erro": "Repositorio invalido."}
    nomes = [str(n) for n in (nomes or []) if str(n).strip()][:60]
    if not nomes:
        return {"ok": False, "erro": "Escolha pelo menos uma skill."}
    try:
        z = _baixar_zip(repo)
    except Exception as erro:
        return {"ok": False, "erro": "Nao consegui baixar %s: %s" % (repo, erro)}
    achadas = _skills_do_zip(z)
    lic = _licenca(z)
    feitas, puladas = [], []
    HABILIDADES.mkdir(parents=True, exist_ok=True)
    for pasta_zip, info in achadas.items():
        ident = _ident(info["nome"])
        if not ident or (info["nome"] not in nomes and ident not in nomes):
            continue
        destino = HABILIDADES / ident
        if destino.exists() and not sobrescrever:
            puladas.append("%s (ja existe)" % ident)
            continue
        arquivos = [n for n in z.namelist() if n.startswith(pasta_zip) and not n.endswith("/")]
        total = sum(z.getinfo(n).file_size for n in arquivos)
        if total > MAX_SKILL or len(arquivos) > 200:
            puladas.append("%s (grande demais)" % ident)
            continue
        tmp = HABILIDADES / (".tmp-" + ident)
        shutil.rmtree(tmp, ignore_errors=True)
        for n in arquivos:
            rel = n[len(pasta_zip):]
            alvo = (tmp / rel).resolve()
            if tmp.resolve() not in alvo.parents:
                continue                                  # caminho malicioso no zip
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(z.read(n))
        (tmp / "ORIGEM.txt").write_text(
            "Instalada pelo Bigode em %s\nOrigem: https://github.com/%s (%s)\n\n"
            "O Bigode le o SKILL.md como instrucao e NUNCA executa scripts desta pasta.\n\n"
            "--- LICENCA DO REPOSITORIO ---\n%s\n"
            % (datetime.now().isoformat(timespec="seconds"), repo, pasta_zip.split("/", 1)[-1],
               lic or "(o repositorio nao tem arquivo LICENSE)"), encoding="utf-8")
        if destino.exists():
            shutil.rmtree(destino)
        tmp.rename(destino)
        feitas.append(ident)
    if not feitas and not puladas:
        return {"ok": False, "erro": "Nenhuma das skills escolhidas existe em %s." % repo}
    return {"ok": bool(feitas), "instaladas": feitas, "puladas": puladas,
            "erro": "" if feitas else "Nada instalado: " + ", ".join(puladas)}
