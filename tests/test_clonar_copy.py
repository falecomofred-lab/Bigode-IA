# Venure.com.br - Tecnologia
import unittest

import clonar_copy


class CloneCopyTests(unittest.TestCase):
    def setUp(self):
        self.briefing = {
            "segmento": "cafeteria artesanal",
            "marca": "Café do Bairro",
            "proposta": "café fresco e acolhedor para a rotina do bairro",
            "publico": "moradores e profissionais próximos",
            "tom": "acolhedor",
            "cta": "Conheça o cardápio",
        }
        self.copy = {
            "headline": "Seu café, no ritmo do bairro",
            "subheadline": "Grãos selecionados e preparo cuidadoso, pertinho de você.",
            "beneficios": ["Grãos frescos", "Preparo artesanal", "Ambiente acolhedor"],
            "cta": "Conheça o cardápio",
        }

    def test_briefing_requires_strategy_fields_and_bounds_input(self):
        with self.assertRaisesRegex(ValueError, "segmento"):
            clonar_copy.validar_briefing({"marca": "X"})
        dado = dict(self.briefing, segmento="x" * 400, tom="tom-inventado")
        validado = clonar_copy.validar_briefing(dado)
        self.assertEqual(len(validado["segmento"]), 120)
        self.assertEqual(validado["tom"], "profissional")

    def test_prompt_uses_selected_profile_and_forbids_unfounded_claims(self):
        prompt = clonar_copy.prompt_gerar_copy(
            self.briefing, perfil="redator", instrucao_perfil="Seja humano", variacao=2)
        self.assertIn("Redator & Conselheiro", prompt)
        self.assertIn("Não invente números", prompt)
        self.assertIn('"segmento":"cafeteria artesanal"', prompt)
        self.assertIn("Variação solicitada: 2", prompt)

    def test_applied_copy_preserves_nested_icons_tags_and_attributes(self):
        fonte = '''<!doctype html><html><body><main>
<h1 class="hero"><span class="icon" aria-hidden="true">★</span> Título antigo <em>final antigo</em></h1>
<p data-preservar="sim">Subtítulo antigo</p>
<ul><li><span class="icon" aria-hidden="true">✓</span> Benefício antigo 1</li>
<li>Benefício antigo 2</li><li>Benefício antigo 3</li></ul>
<button class="btn-primary" data-preservar="sim"><svg aria-hidden="true"><path d="M0 0"/></svg><span>CTA antigo</span></button>
</main><footer id="legal">Texto original do rodapé</footer></body></html>'''
        resultado = clonar_copy.aplicar_copy_aprovada(fonte, self.copy)
        for texto in (self.copy["headline"], self.copy["subheadline"], *self.copy["beneficios"], self.copy["cta"]):
            self.assertIn(texto, resultado)
        self.assertIn('class="icon" aria-hidden="true">★</span>', resultado)
        self.assertIn('class="icon" aria-hidden="true">✓</span>', resultado)
        self.assertIn('<svg aria-hidden="true"><path d="M0 0"/></svg>', resultado)
        self.assertIn('class="btn-primary" data-preservar="sim"', resultado)
        self.assertIn('data-preservar="sim"', resultado)
        self.assertIn('id="legal">Texto original do rodapé', resultado)
        self.assertNotIn("Título antigo", resultado)
        self.assertNotIn("final antigo", resultado)
        self.assertNotIn("CTA antigo", resultado)

    def test_venure_footer_is_idempotent(self):
        html, css = clonar_copy.garantir_rodape_venure(
            "<html><body><main>Site</main></body></html>", "body{color:black}")
        html, css = clonar_copy.garantir_rodape_venure(html, css)
        self.assertEqual(html.count('href="https://venure.com.br"'), 1)
        self.assertIn('class="rodape-venure"', html)
        self.assertEqual(css.count(".rodape-venure{"), 1)


if __name__ == "__main__":
    unittest.main()
