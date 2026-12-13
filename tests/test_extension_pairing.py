# Venure.com.br - Tecnologia
import json
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]


class ExtensionPairingTests(unittest.TestCase):
    def test_auto_config_endpoint_is_local_and_extension_origin_scoped(self):
        source = (BASE / "cerebro.py").read_text(encoding="utf-8")
        bloco = source.split('if rota == "/api/extensao/config":', 1)[1].split(
            "if not self._autorizado():", 1)[0]
        self.assertIn("self._eh_local()", bloco)
        self.assertIn(r"chrome-extension://[a-p]{32}", bloco)
        self.assertIn('"auto_connect": bool(config().get("auto_connect", True))', bloco)
        self.assertNotIn("chave_extensao", bloco)

    def test_background_uses_saved_session_and_never_reads_master_key(self):
        source = (BASE / "extensao-chrome" / "fundo.js").read_text(encoding="utf-8")
        self.assertIn("async function conectarAutomaticamente(base, sessao)", source)
        self.assertIn(r"127\.0\.0\.1", source)
        self.assertIn("X-Cerebro-Sessao': sessao", source)
        self.assertIn("auto_connect !== true", source)
        self.assertNotIn("chave_extensao", source)
        self.assertIn("await verificarConexaoMenu()", source)
        self.assertIn("chrome.storage.local.set({ chaves: novas })", source)

    def test_pairing_endpoint_requires_local_origin_and_returns_scoped_hmac(self):
        source = (BASE / "cerebro.py").read_text(encoding="utf-8")
        bloco = source.split('if rota_post == "/api/extensao/parear":', 1)[1].split(
            'if rota_post == "/api/sair":', 1)[0]
        self.assertIn("self._eh_local()", bloco)
        self.assertIn(r"chrome-extension://[a-p]{32}", bloco)
        self.assertIn("hmac.compare_digest", bloco)
        self.assertIn('"escopo": "somente navegação autorizada no Bigode local"', bloco)
        self.assertIn("self._sessao()", bloco)
        self.assertIn('self.headers.get("X-Cerebro-Sessao")', source)

    def test_manifest_remains_mv3_and_version_is_bumped(self):
        data = json.loads((BASE / "extensao-chrome" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(data["manifest_version"], 3)
        self.assertEqual(data["version"], "1.1.0")


if __name__ == "__main__":
    unittest.main()
