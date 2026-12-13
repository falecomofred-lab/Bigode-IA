# Venure.com.br - Tecnologia
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import soul_wordpress as soul


class SoulWordPressTests(unittest.TestCase):
    def test_site_url_is_https_and_fixed_to_soul_domain(self):
        self.assertEqual(soul._safe_site('https://projetosoul.com.br/'), 'https://projetosoul.com.br')
        for url in ('http://projetosoul.com.br', 'https://evil.example',
                    'https://user:pass@projetosoul.com.br'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                soul._safe_site(url)

    def test_secrets_are_not_returned_by_config_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = soul.CONFIG_PATH
            soul.CONFIG_PATH = Path(tmp) / 'soul.json'
            try:
                result = soul.salvar_config({
                    'url': 'https://projetosoul.com.br', 'usuario': 'editor',
                    'application_password': 'secret-never-returned',
                    'pasta_saida': tmp,
                })
                raw = json.loads(soul.CONFIG_PATH.read_text())
                self.assertTrue(result['configurado'])
                self.assertNotIn('application_password', result)
                self.assertNotIn('secret-never-returned', json.dumps(result))
                self.assertEqual(raw['soul_wordpress']['app_password'], 'secret-never-returned')
            finally:
                soul.CONFIG_PATH = old

    def test_source_requirements_are_explicit_and_not_faked(self):
        base = [{'fonte': 'PubMed', 'url': f'https://pubmed.ncbi.nlm.nih.gov/{i}/', 'resumo': 'x'*120}
                for i in range(1, 5)]
        with patch.object(soul, 'buscar_pubmed', return_value=base), \
             patch.object(soul, 'buscar_fontes_manuais', return_value=[]), \
             self.assertRaisesRegex(RuntimeError, 'pelo menos 5'):
            soul.coletar_fontes('tema científico')
        extra = [
            {'fonte': 'ANVISA', 'url': 'https://www.gov.br/anvisa/pt-br/assuntos/teste', 'resumo': 'a'*150},
            {'fonte': 'SciELO/DOI', 'url': 'https://scielo.br/article/teste', 'resumo': 's'*150},
        ]
        with patch.object(soul, 'buscar_pubmed', return_value=base), \
             patch.object(soul, 'buscar_fontes_manuais', return_value=extra):
            sources = soul.coletar_fontes('tema científico')
            self.assertEqual(len(sources), 6)

    def test_article_requires_word_count_citations_and_seven_slides(self):
        sources = [
            {'fonte': 'PubMed', 'titulo': f'Estudo {i}', 'ano': '2025', 'periodico': 'Journal',
             'url': f'https://pubmed.ncbi.nlm.nih.gov/{i}/', 'pmid': str(i), 'resumo': 'evidência ' * 30}
            for i in range(1, 6)
        ] + [
            {'fonte': 'ANVISA', 'titulo': 'Regra', 'ano': '2026', 'url': 'https://www.gov.br/anvisa/pt-br/assuntos/teste', 'resumo': 'regulamento ' * 30},
            {'fonte': 'SciELO/DOI', 'titulo': 'Artigo SciELO', 'ano': '2024', 'url': 'https://scielo.br/article/teste', 'resumo': 'estudo ' * 30},
        ]
        # O texto tem cerca de 1.300 palavras e cita cinco referências verificadas.
        body = ('## Evidência e limites\n\n' + ' '.join(
            f'Este parágrafo educativo descreve a evidência observada, seus limites e a necessidade de interpretação responsável [{((i % 5)+1)}].'
            for i in range(80)))
        data = {'title': 'Educação e evidência', 'slug': 'educacao-e-evidencia',
                'excerpt': 'Resumo responsável.', 'article_markdown': body,
                'tags': ['educação'], 'slides': [f'Ponto {i} de educação em saúde.' for i in range(7)],
                'instagram_caption': 'Legenda educativa sem aconselhamento clínico.',
                'whatsapp_summary': 'Resumo educativo.'}
        with patch.object(soul, 'coletar_fontes', return_value=sources):
            article = soul.gerar_artigo('tema de saúde com contexto', lambda _messages: json.dumps(data))
        self.assertGreaterEqual(article['palavras'], 1200)
        self.assertEqual(len(article['slides']), 7)
        self.assertIn('Referências verificadas', article['markdown'])
        self.assertIn('https://www.gov.br/anvisa/pt-br/assuntos/teste', article['html'])
        self.assertNotIn('<script>', soul._markdown_html('<script>alert(1)</script>'))

    def test_draft_creation_never_publishes(self):
        cfg = {'url': 'https://projetosoul.com.br', 'usuario': 'u', 'application_password': 'x'}
        article = {'titulo': 'Título', 'slug': 'titulo', 'resumo': 'Resumo', 'html': '<p>Texto</p>'}
        with patch.object(soul, '_wp_request', return_value={'id': 77, 'status': 'draft', 'link': 'https://projetosoul.com.br/?p=77'}) as request:
            result = soul.criar_rascunho(article, cfg=cfg)
        self.assertEqual(result['status'], 'draft')
        self.assertFalse(result['publicado'])
        self.assertEqual(request.call_args.args[0], 'POST')
        self.assertEqual(request.call_args.args[1], '/posts')
        self.assertEqual(request.call_args.args[2]['status'], 'draft')

    def test_publish_requires_confirmation_and_only_transitions_draft(self):
        with patch.object(soul, '_wp_request') as request:
            result = soul.publicar_rascunho(10, confirmacao_explicita=False)
            self.assertTrue(result['requer_confirmacao'])
            request.assert_not_called()
        with patch.object(soul, '_wp_request', side_effect=[{'id': 10, 'status': 'draft'},
                                                            {'id': 10, 'status': 'publish', 'link': 'https://projetosoul.com.br/post'}]) as request:
            result = soul.publicar_rascunho(10, confirmacao_explicita=True)
        self.assertEqual(result['status'], 'publish')
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.args[2], {'status': 'publish'})

    def test_schedule_defaults_are_inactive(self):
        class Agenda:
            calls = []
            @classmethod
            def listar(cls):
                return []
            @classmethod
            def salvar(cls, data):
                cls.calls.append(data)
                return {'ok': True, 'id': str(len(cls.calls))}
        result = soul.criar_rotina(Agenda, 'Tema editorial de terça', 'Tema editorial de quinta')
        self.assertEqual([x['dia'] for x in result['rotinas']], ['terca', 'quinta'])
        self.assertEqual(len(Agenda.calls), 2)
        self.assertTrue(all(x['ativa'] is False and x['executor'] == 'soul_artigo' for x in Agenda.calls))


if __name__ == '__main__':
    unittest.main()
