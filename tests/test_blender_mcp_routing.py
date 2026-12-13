# Venure.com.br - Tecnologia
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import blender_cliente
import ferramentas


class BlenderMCPRoutingTests(unittest.TestCase):
    def setUp(self):
        self.list_patch = patch.object(blender_cliente, "tools_list", return_value=[
            {"name": "blender_montar"}, {"name": "blender_biblioteca"}])
        self.list_patch.start()
        self.call_patch = patch.object(blender_cliente, "call_tool")
        self.call = self.call_patch.start()

    def tearDown(self):
        self.list_patch.stop()
        self.call_patch.stop()

    def test_mount_routes_to_mcp_and_reports_additive_collection(self):
        self.call.return_value = {"sucesso": True, "projeto": "Mesa", "total": 1,
                                  "objetos": ["Tampo"], "nota": "preservado"}
        result = ferramentas.blender_montar(pecas=[{"tipo": "cubo"}], projeto="Mesa")
        self.assertIn("nada preexistente foi apagado", result)
        self.call.assert_called_once_with("blender_montar", {
            "pecas": [{"tipo": "cubo"}], "projeto": "Mesa"}, timeout=600)

    def test_polyhaven_search_is_separate_from_import(self):
        self.call.return_value = {"sucesso": True, "acao": "buscar", "resultados": [
            {"asset_id": "wood_chair", "nome": "Wood Chair", "categoria": "Furniture"}]}
        result = ferramentas.blender_biblioteca(busca="wood chair")
        self.assertIn("asset_id", result)
        self.assertIn("wood_chair", result)
        self.call.assert_called_once_with("blender_biblioteca", {
            "acao": "buscar", "busca": "wood chair", "asset_id": "", "resolucao": "1k"}, timeout=900)

    def test_polyhaven_import_requires_explicit_id(self):
        self.call.return_value = {"sucesso": True, "acao": "importar", "nome": "Wood Chair",
                                  "asset_id": "wood_chair", "resolucao": "1k", "objetos": ["Chair"]}
        result = ferramentas.blender_biblioteca(asset_id="wood_chair")
        self.assertIn("Powered by Poly Haven", result)
        self.call.assert_called_once_with("blender_biblioteca", {
            "acao": "importar", "busca": "", "asset_id": "wood_chair", "resolucao": "1k"}, timeout=900)


if __name__ == "__main__":
    unittest.main()
