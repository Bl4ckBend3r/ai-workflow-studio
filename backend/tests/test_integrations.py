import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import local_llm, tool_resolver


class IntegrationTests(unittest.TestCase):
    def test_portable_tools(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, file in (("blender", "blender-4.5.3-windows-x64/blender.exe"),
                               ("llama-server", "bielik-cuda-b13689/runtime/llama-server.exe")):
                path = root/file
                path.parent.mkdir(parents=True)
                path.touch()
                with patch.object(tool_resolver, "data_roots", return_value=[root]):
                    self.assertIn(path, tool_resolver.windows_candidates(name))

    def test_bielik_offline_and_online(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)/"bielik-cuda-b13689"
            folder.mkdir()
            (folder/"bielik.gguf").write_bytes(b"GGUF")
            with patch.object(local_llm, "data_roots", return_value=[folder.parent]), \
                 patch.object(local_llm, "resolve_tool", return_value=str(folder/"runtime/llama-server.exe")), \
                 patch.object(local_llm.Endpoint, "models", side_effect=[TimeoutError(), ["bielik"], []]):
                server, model = local_llm.diagnostics(None)
                self.assertEqual(server["version"], "b13689")
                self.assertTrue(model["installed"])
                self.assertFalse(model["ready"])
                self.assertFalse(model["tested"])
                self.assertTrue(all(row["ready"] for row in local_llm.diagnostics(None)))
                (folder/"story.json").write_text("{}")
                (folder/"story.log").write_text("eval time = 35 tokens per second")
                self.assertTrue(all(row["tested"] for row in local_llm.diagnostics(lambda data: None)))
