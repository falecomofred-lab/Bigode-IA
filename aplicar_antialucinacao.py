"""Liga o redator antialucinação ao Bigode (30/11/2026). Venure · venure.com.br
Confere que cada trecho original existe UMA vez antes de trocar; se algum
falhar, não grava nada. Rodar na pasta Cerebro:  python aplicar_antialucinacao.py"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent

NOVO_FLUXO = '''    # ── REDATOR ANTIALUCINAÇÃO ─────────────────────────────── (30/11/2026)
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
    res = _sa.gerar(tema, fontes, llm)
    md = res["markdown"]
    meta = _redes(tema, res["titulo"], md, llm, regra)
    cortes_redes = _sa.filtrar_redes(meta, md)
    meta["title"] = str(meta.get("title") or res["titulo"] or tema).strip()
    meta["article_markdown"] = md
    artigo = _gerar_artigo_unico(tema, llm, urls_fontes, obj_pronto=meta,
                                 fontes_prontas=fontes)
    artigo["cortes"] = list(artigo.get("cortes") or []) + cortes_redes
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
'''

TROCAS = {
    "soul_wordpress.py": [
        # 1) gerar_artigo: novo fluxo, sem plano B
        (None, "    try:\n        try:\n            import soul_variedade\n", "        return _gerar_artigo_unico(tema, llm, urls_fontes, fontes_prontas=fontes)\n", NOVO_FLUXO),
        # 2) instrução fixa do modelo citava norma revogada
        ("no Brasil o nome legal e 'produto de Cannabis' (RDC 327/2019); ",
         "no Brasil o nome legal e 'produto de Cannabis' (RDC n. 1.015/2026, que substituiu a RDC n. 327/2019 em 04/05/2026); ", None, None),
        # 3) conferência por seção e "fonte apoia" passam a ler o texto completo
        ('    base = _palavras_chave(" ".join(str(fonte.get(k) or "") for k in ("titulo", "resumo")))',
         '    base = _palavras_chave(" ".join(str(fonte.get(k) or "") for k in ("titulo", "resumo", "texto_completo")))', None, None),
        ('    base = " ".join(str(f.get("resumo") or "") + " " + str(f.get("titulo") or "") +',
         '    base = " ".join(str(f.get("resumo") or "") + " " + str(f.get("texto_completo") or "") + " " + str(f.get("titulo") or "") +', None, None),
        # 4) a "fonte ANVISA" injetada era uma notícia de 2022 apresentada como marco da RDC 327
        (None, "    if not any(f.get(\"fonte\") == \"ANVISA\" for f in fontes):\n        fontes.append({\n",
         "anvisa-aprova-mais-tres-produtos-de-cannabis-para-uso-medicinal\"\n        })\n",
         "    # (30/11) Entrava aqui uma noticia de 2022 apresentada como 'marco RDC 327'.\n"
         "    # Agora entra a entrada conferida da RDC 1.015/2026 da base juridica.\n"
         "    if not any(f.get(\"fonte\") == \"ANVISA\" for f in fontes):\n"
         "        fontes.extend(f for f in FONTES_JURIDICAS if \"1.015\" in str(f.get(\"titulo\", \"\")))\n"),
    ],
    "soul_auditor.py": [
        ('        for campo in ("titulo", "resumo", "periodico", "fonte", "ano", "vigencia"):',
         '        for campo in ("titulo", "resumo", "texto_completo", "periodico", "fonte", "ano", "vigencia"):', None, None),
    ],
    "cerebro.py": [
        ("                def _llm_soul(mensagens):\n                    cfg = config()\n",
         "                def _llm_soul(mensagens, temperatura=0.35):\n                    cfg = config()\n", None, None),
        ("                                mensagens, temperature=0.35, max_tokens=4096, fluxo=False)",
         "                                mensagens, temperature=temperatura, max_tokens=4096, fluxo=False)", None, None),
        ("                        mensagens, lambda _texto: None, com_ferramentas=False,\n                        temperatura=0.35, max_tokens=4096)[0]",
         "                        mensagens, lambda _texto: None, com_ferramentas=False,\n                        temperatura=temperatura, max_tokens=4096)[0]", None, None),
    ],
    "gerar_artigo_soul.py": [
        ("def chamar_ia(mensagens):", "def chamar_ia(mensagens, temperatura=0.35):", None, None),
        ("t, _ = huggingface_cliente.conversar(mensagens, fluxo=False, max_tokens=4096)",
         "t, _ = huggingface_cliente.conversar(mensagens, fluxo=False, max_tokens=4096, temperature=temperatura)", None, None),
        ('        "temperature": 0.35,', '        "temperature": temperatura,', None, None),
    ],
}


def aplicar(grava: bool) -> list[str]:
    erros, novos = [], {}
    for nome, trocas in TROCAS.items():
        txt = (AQUI / nome).read_text(encoding="utf-8")
        for antigo, novo, inicio, fim_ou_bloco in [(a, b, c, d) for a, b, c, d in trocas]:
            if antigo is not None:                       # troca simples
                if txt.count(antigo) != 1:
                    erros.append("%s: trecho encontrado %d vezes: %s" % (nome, txt.count(antigo), antigo[:70]))
                    continue
                txt = txt.replace(antigo, novo)
            else:                                        # troca de bloco: novo=inicio, inicio=fim, fim_ou_bloco=texto
                ini, fim, bloco = novo, inicio, fim_ou_bloco
                if txt.count(ini) != 1 or txt.count(fim) != 1:
                    erros.append("%s: bloco não encontrado (%d/%d): %s" % (nome, txt.count(ini), txt.count(fim), ini[:60]))
                    continue
                a, b = txt.index(ini), txt.index(fim) + len(fim)
                if b <= a:
                    erros.append("%s: bloco fora de ordem: %s" % (nome, ini[:60]))
                    continue
                txt = txt[:a] + bloco + txt[b:]
        novos[nome] = txt
    if not erros and grava:
        for nome, txt in novos.items():
            (AQUI / nome).write_text(txt, encoding="utf-8")
    return erros


if __name__ == "__main__":
    erros = aplicar(grava=False)
    if erros:
        print("NADA FOI ALTERADO. Problemas:\n" + "\n".join(" - " + e for e in erros))
        sys.exit(1)
    aplicar(grava=True)
    print("Redator antialucinação ligado ao Bigode. Arquivos alterados: " + ", ".join(TROCAS))
