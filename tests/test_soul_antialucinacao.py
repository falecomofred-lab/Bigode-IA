"""Testes do redator antialucinação (sem internet, sem motor de IA).
Rodar na pasta Cerebro:  python -m unittest tests.test_soul_antialucinacao -v
Venure · venure.com.br"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import soul_antialucinacao as sa  # noqa: E402

BASE, GLOS = sa._cfg("base_legal.json"), sa._cfg("glossario.json")
TEXTO = ("In this randomized trial, 120 adults received cannabidiol. Seizure frequency fell by 39% "
         "compared with 17% on placebo. The main limitation was the short follow-up of 14 weeks. "
         "In zebrafish larvae, the compound reduced seizure-like activity.")
FONTES = [{"fonte": "PubMed", "pmid": "", "titulo": "Estudo X", "ano": "2024", "url": "https://exemplo.org/x",
           "resumo": TEXTO, "texto_completo": ""},
          {"fonte": "ANVISA", "titulo": "RDC nº 1.015/2026", "vigencia": "vigente desde 04/05/2026",
           "url": "https://exemplo.gov.br", "resumo": "Produtos com THC até 0,2% exigem Receita de Controle Especial."}]
FATOS = [
    {"id": "T1", "fonte": 1, "tipo": "populacao", "modelo": "humano", "texto": "O ensaio incluiu 120 adultos.",
     "trecho_literal": "120 adults received cannabidiol"},
    {"id": "T2", "fonte": 1, "tipo": "resultado", "modelo": "humano", "texto": "As crises caíram 39% contra 17% no placebo.",
     "trecho_literal": "Seizure frequency fell by 39% compared with 17% on placebo"},
    {"id": "T3", "fonte": 1, "tipo": "limitacao", "modelo": "humano", "texto": "O acompanhamento foi de 14 semanas.",
     "trecho_literal": "short follow-up of 14 weeks"},
    {"id": "T4", "fonte": 1, "tipo": "resultado", "modelo": "animal", "texto": "Em peixe-zebra, o composto reduziu crises.",
     "trecho_literal": "In zebrafish larvae, the compound reduced seizure-like activity"},
    {"id": "T5", "fonte": 2, "tipo": "norma", "modelo": "outro",
     "texto": "Produtos com THC até 0,2% exigem Receita de Controle Especial.",
     "trecho_literal": "Produtos com THC até 0,2% exigem Receita de Controle Especial"},
]
BOM = ("## O que o estudo mostrou\n\nO ensaio incluiu 120 adultos {T1}. As crises caíram 39% com canabidiol, "
       "contra 17% no placebo {T2}.\n\nPela RDC nº 1.015/2026, produtos com até 0,2% de THC exigem Receita de "
       "Controle Especial {T5}.\n\n## Limitações das evidências\n\nO acompanhamento durou 14 semanas {T3}.")


def criticos(md, titulo="Canabidiol e crises", limite=900):
    return sa.auditar_codigo({"titulo": titulo, "markdown": md, "limite_palavras": limite}, FATOS, BASE, GLOS)["criticos"]


class TestAuditor(unittest.TestCase):
    def test_correto_passa(self):
        self.assertEqual(criticos(BOM), [])

    def test_numero_inventado(self):
        self.assertTrue(any("45" in c for c in criticos(BOM.replace("39%", "45%"))))

    def test_numero_sem_citacao(self):
        self.assertTrue(any("sem citação" in c for c in criticos(BOM + "\n\nO mercado movimentou 2 bilhões.")))

    def test_rdc_327_vigente(self):
        self.assertTrue(any("REVOGADA" in c for c in criticos(BOM + "\n\nHoje a RDC 327/2019 regula a venda {T5}.")))

    def test_rdc_327_no_passado(self):
        self.assertEqual(criticos(BOM + "\n\nA RDC nº 327/2019 vigorou até 2026 e foi substituída pela RDC nº 1.015/2026 {T5}."), [])

    def test_norma_inventada(self):
        self.assertTrue(any("fora da base legal" in c for c in criticos(BOM + "\n\nA RDC 999/2025 liberou o cultivo {T1}.")))

    def test_bastao_e_carbono(self):
        c = criticos(BOM + "\n\nA fibra de bastão garante redução do carbono negativo {T1}.")
        self.assertTrue(any("bast fiber" in x for x in c))
        self.assertTrue(any("Contradição" in x for x in c))

    def test_animal_como_humano(self):
        self.assertTrue(any("animal" in c for c in criticos(BOM + "\n\nO composto reduz crises {T4}.")))
        self.assertEqual(criticos(BOM + "\n\nEm peixe-zebra, o composto reduziu crises {T4}."), [])

    def test_citacao_no_meio_e_aviso_nao_bloqueio(self):
        """Forma é aviso; conteúdo é bloqueio.                   (01/12/2026)

        Este teste cobrava o contrário: citação fora do fim da frase era
        erro crítico. A regra foi derrubada de propósito, porque ela
        contradizia a instrução de agrupar fatos num período só — e um
        artigo bom saiu BLOQUEADO com 12 erros, todos este. Citação
        colada na oração que ela sustenta é mais precisa, não menos.

        O que o teste cobra agora é a garantia que importa: o número
        continua coberto por um fato citado, e frase com número e
        NENHUMA citação continua sendo bloqueio."""
        md = BOM.replace("incluiu 120 adultos {T1}.", "{T1} incluiu 120 adultos.")
        rel = sa.auditar_codigo({"titulo": "Canabidiol e crises", "markdown": md,
                                 "limite_palavras": 900}, FATOS, BASE, GLOS)
        self.assertEqual(rel["criticos"], [])
        self.assertTrue(any("meio da frase" in a for a in rel["avisos"]))

    def test_numero_sem_citacao_nenhuma_continua_bloqueio(self):
        md = BOM.replace("incluiu 120 adultos {T1}.", "incluiu 120 adultos.")
        self.assertTrue(any("sem citação" in c for c in criticos(md)))

    def test_limite_e_garantia(self):
        self.assertTrue(any("limite" in c for c in criticos(BOM + "\n\n" + "Texto de transição. " * 200, limite=150)))
        self.assertTrue(any("garantia" in c for c in criticos(BOM + "\n\nInformações 100% verificadas.")))

    def test_sem_secao_limitacoes(self):
        self.assertTrue(any("Limitações" in c for c in criticos(BOM.split("## Limitações")[0])))

    def test_colchetes(self):
        md = sa.para_colchetes(BOM, FATOS)
        self.assertIn("120 adultos [1].", md)
        self.assertIn("Especial [2].", md)
        self.assertNotIn("{T", md)


class TestExtrator(unittest.TestCase):
    def test_trecho_inventado_e_numero_trocado(self):
        alvo = sa.normalizar(TEXTO)
        self.assertIsNone(sa.validar_fato(FATOS[1], alvo))
        self.assertIn("não existe", sa.validar_fato(dict(FATOS[1], trecho_literal="Seizure frequency fell by 60% in everyone"), alvo))
        self.assertIn("45", sa.validar_fato(dict(FATOS[1], texto="As crises caíram 45%."), alvo))

    def test_extrair_com_motor_falso(self):
        def motor(msgs, temperatura=None):
            assert temperatura == 0.0
            return json.dumps({"fatos": [
                {"tipo": "resultado", "modelo": "humano", "texto": "As crises caíram 39% contra 17% no placebo.",
                 "trecho_literal": "Seizure frequency fell by 39% compared with 17% on placebo"},
                {"tipo": "resultado", "modelo": "humano", "texto": "Curou 90% dos pacientes.",
                 "trecho_literal": "cured 90% of patients"}]})
        fatos, desc = sa.extrair("tema", FONTES, FONTES[:1], motor, GLOS)
        self.assertEqual((len(fatos), len(desc)), (1, 1))
        self.assertEqual(fatos[0]["fonte"], 1)

    def test_sem_evidencia_nao_escreve(self):
        ok, motivo = sa.suficiente(FATOS[:3])
        self.assertFalse(ok)


class TestFluxo(unittest.TestCase):
    def test_fluxo_completo_e_redes(self):
        fatos_json = json.dumps({"fatos": [{k: f[k] for k in ("tipo", "modelo", "texto", "trecho_literal")} for f in FATOS[:4]]})
        chamadas = []

        def motor(msgs, temperatura=None):
            sistema = msgs[0]["content"]
            chamadas.append(temperatura)
            if sistema.startswith("Você é um extrator"):
                return fatos_json if "FONTE [1]" in msgs[1]["content"] else '{"fatos": []}'
            if sistema.startswith("Você é o redator"):
                return json.dumps({"titulo": "Canabidiol e crises", "markdown": BOM.replace(" Pela RDC", "").split("\n\nPela")[0]
                                   + "\n\nEm peixe-zebra, o composto reduziu crises {T4}.\n\n## Limitações das evidências\n\nO acompanhamento durou 14 semanas {T3}."})
            return '{"problemas": []}'
        sa.MIN_FATOS, sa.MIN_RESULTADOS = 4, 2
        r = sa.gerar("canabidiol e crises", [dict(f) for f in FONTES], motor)
        self.assertTrue(r["aprovado"], r["relatorio"]["criticos"])
        self.assertIn("[1]", r["markdown"])
        self.assertIn(0.0, chamadas)
        meta = {"title": "Canabidiol e crises", "slides": ["Crises caíram 39%", "Crises caíram 80%"], "excerpt": "ok"}
        sa.filtrar_redes(meta, r["markdown"])
        self.assertEqual(meta["slides"], ["Crises caíram 39%"])


if __name__ == "__main__":
    unittest.main()
