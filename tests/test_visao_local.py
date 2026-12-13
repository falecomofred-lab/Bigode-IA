# Venure.com.br - Tecnologia
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import visao_local


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps({"media_marker": "<image>"}).encode("utf-8")


class LocalVisionTests(unittest.TestCase):
    def test_vlm_url_rejects_non_loopback_and_lookalike_hosts(self):
        with patch.dict(os.environ, {"BLENDER_VLM_URL": "http://example.com:8083/completions"}):
            with self.assertRaisesRegex(RuntimeError, "loopback"):
                visao_local._url()
        with patch.dict(os.environ, {"BLENDER_VLM_URL": "http://localhost.evil:8083/completions"}):
            with self.assertRaisesRegex(RuntimeError, "loopback"):
                visao_local._url()

    def test_props_request_includes_optional_local_auth_header(self):
        with patch("visao_local._url", return_value=(
                "http://127.0.0.1:8083/completions", "http://127.0.0.1:8083")), \
             patch.dict(os.environ, {"BLENDER_VLM_TOKEN": "unit-test-only"}), \
             patch("visao_local.urllib.request.urlopen", return_value=FakeResponse()) as abrir:
            self.assertEqual(visao_local._props(timeout=4), "<image>")
            request = abrir.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer unit-test-only")
            self.assertEqual(abrir.call_args.kwargs["timeout"], 4)

    def test_llama_server_command_is_loopback_and_includes_matching_projector(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "llama-server.exe"
            model = root / "moondream.gguf"
            projector = root / "mmproj.gguf"
            for path in (exe, model, projector):
                path.write_bytes(b"test")
            args = visao_local.comando_local(exe, model, projector, porta=8083)
            self.assertEqual(args[0], str(exe))
            self.assertIn("127.0.0.1", args)
            self.assertIn("--mmproj", args)
            self.assertIn(str(projector), args)
            self.assertNotIn("--server", args)

    def test_llamafile_command_uses_its_server_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "llamafile.exe"
            model = root / "moondream.gguf"
            projector = root / "mmproj.gguf"
            for path in (exe, model, projector):
                path.write_bytes(b"test")
            args = visao_local.comando_local(exe, model, projector)
            self.assertIn("--server", args)
            self.assertIn("--gpu", args)
            self.assertIn("disable", args)
            self.assertIn("--mmproj", args)


if __name__ == "__main__":
    unittest.main()
