# Venure.com.br - Tecnologia
import json
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import mcp_server


class MCPProtocolTests(unittest.TestCase):
    def setUp(self):
        self.token_patch = patch.object(mcp_server, "TOKEN", "test-secret")
        self.token_patch.start()
        self.calls = []
        def fake_call(name, args, timeout=600):
            self.calls.append((name, args, timeout))
            return {"sucesso": True, "result": {"ok": True, "nome": name}}
        self.call_patch = patch.object(mcp_server, "_call_on_blender_thread", fake_call)
        self.call_patch.start()
        self.server = mcp_server._TCPServer(("127.0.0.1", 0), mcp_server._Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.address = self.server.server_address

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.call_patch.stop()
        self.token_patch.stop()

    def send(self, payload):
        with socket.create_connection(self.address, timeout=3) as sock:
            sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
            chunks = bytearray()
            while not chunks.endswith(b"\n"):
                data = sock.recv(8192)
                if not data:
                    break
                chunks.extend(data)
        return json.loads(chunks.decode("utf-8").splitlines()[0])

    def test_tools_list_requires_and_accepts_token(self):
        denied = self.send({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        self.assertIn("error", denied)
        allowed = self.send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"token": "test-secret"}})
        names = {tool["name"] for tool in allowed["result"]["tools"]}
        self.assertEqual(names, {"blender_executar_script", "blender_criar_primitiva",
                                 "blender_montar", "blender_biblioteca",
                                 "blender_inspecionar_cena", "blender_renderizar_imagem",
                                 "blender_avaliar_resultado"})

    def test_tool_call_dispatches_through_main_thread_bridge(self):
        response = self.send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                              "params": {"token": "test-secret", "name": "blender_criar_primitiva",
                                         "arguments": {"tipo": "CUBE"}}})
        self.assertTrue(response["result"]["structuredContent"]["sucesso"])
        self.assertEqual(self.calls[0][0], "blender_criar_primitiva")
        self.assertEqual(self.calls[0][1], {"tipo": "CUBE"})

    def test_legacy_nul_delimited_execute_remains_supported(self):
        payload = {"type": "execute", "code": "result={'ok': True}", "token": "test-secret"}
        with socket.create_connection(self.address, timeout=3) as sock:
            sock.sendall((json.dumps(payload) + "\0").encode("utf-8"))
            chunks = bytearray()
            while b"\0" not in chunks:
                data = sock.recv(8192)
                if not data:
                    break
                chunks.extend(data)
        result = json.loads(bytes(chunks).split(b"\0", 1)[0].decode("utf-8"))
        self.assertEqual(result["status"], "ok")
        self.assertEqual(self.calls[0][0], "blender_executar_script")

    def test_unknown_method_is_json_rpc_error(self):
        result = self.send({"jsonrpc": "2.0", "id": 4, "method": "unknown", "params": {"token": "test-secret"}})
        self.assertIn("error", result)
        self.assertEqual(result["id"], 4)


class BlenderUnavailableTests(unittest.TestCase):
    def test_execution_fails_closed_without_bpy(self):
        with patch.object(mcp_server, "bpy", None):
            with self.assertRaisesRegex(RuntimeError, "bpy indisponível"):
                mcp_server.execute_tool("blender_inspecionar_cena", {})

    def test_area_limit(self):
        self.assertEqual(mcp_server.MAX_RENDER_PIXELS, 40_000_000)

    def test_polyhaven_search_is_read_only_and_reports_credit(self):
        models = {
            "wood_chair": {"name": "Wood Chair", "category": "Furniture", "tags": ["chair"], "download_count": 4},
            "stone": {"name": "Stone", "category": "Rock", "tags": ["rock"], "download_count": 10},
        }
        with patch.object(mcp_server, "_poly_models", return_value=models):
            result = mcp_server.execute_tool("blender_biblioteca", {"acao": "buscar", "busca": "chair"})
        self.assertTrue(result["sucesso"])
        self.assertEqual(result["resultados"][0]["asset_id"], "wood_chair")
        self.assertEqual(result["Powered by"], "Poly Haven")
        self.assertEqual(result["acao"], "buscar")

    def test_montage_rejects_invalid_parts_without_blender(self):
        with patch.object(mcp_server, "bpy", None):
            with self.assertRaisesRegex(RuntimeError, "bpy indisponível"):
                mcp_server.execute_tool("blender_montar", {"pecas": []})


if __name__ == "__main__":
    unittest.main()
