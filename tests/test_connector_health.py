# Venure.com.br - Tecnologia
import ast
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "cerebro.py"


def load_functions(conexoes=None):
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    wanted = {"_testar_pasta_conexao", "_testar_token_github"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
    namespace = {"Path": Path, "os": os, "uuid": uuid, "json": json,
                 "urllib": urllib, "conexoes": conexoes or (lambda: {})}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), namespace)
    return namespace


class ConnectorHealthTests(unittest.TestCase):
    def test_folder_check_reads_writes_and_removes_probe(self):
        api = load_functions()
        with tempfile.TemporaryDirectory() as tmp:
            result = api["_testar_pasta_conexao"](tmp)
            self.assertTrue(result["ok"], result)
            self.assertTrue(result["legivel"] and result["gravavel"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_folder_check_rejects_non_directory_and_long_input(self):
        api = load_functions()
        self.assertFalse(api["_testar_pasta_conexao"]("/no/such/folder")["ok"])
        self.assertFalse(api["_testar_pasta_conexao"]("x" * 2049)["ok"])

    def test_github_check_does_not_call_without_saved_token(self):
        api = load_functions()
        with patch.object(urllib.request, "urlopen") as open_url:
            result = api["_testar_token_github"]()
        self.assertFalse(result["ok"])
        open_url.assert_not_called()

    def test_github_check_uses_https_and_never_returns_token(self):
        token = "ghp-secret-test-token"
        api = load_functions(lambda: {"github": {"token": token}})
        class Response:
            status = 200
            headers = {"X-OAuth-Scopes": "repo, read:user"}
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, _limit): return b'{"login":"test-user"}'
        with patch.object(urllib.request, "urlopen", return_value=Response()) as open_url:
            result = api["_testar_token_github"]()
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/user")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["usuario"], "test-user")
        self.assertNotIn(token, json.dumps(result))
        self.assertEqual(request.get_header("Authorization"), "Bearer " + token)


if __name__ == "__main__":
    unittest.main()
