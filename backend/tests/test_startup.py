from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

from backend import catalog, tool_resolver

ROOT = Path(__file__).resolve().parents[2]
POWERSHELL = shutil.which("powershell.exe")


@contextmanager
def http_listener(service):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status":"ok","service":service}).encode())

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        worker = Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


class ToolResolverTests(unittest.TestCase):
    def test_explicit_path_is_the_path_reported_by_catalog(self):
        with tempfile.TemporaryDirectory() as temp:
            binary = Path(temp)/"custom ffmpeg.exe"
            binary.touch()
            with patch.dict(os.environ,{"STUDIO_FFMPEG_PATH":str(binary)}):
                self.assertEqual(tool_resolver.resolve_tool("ffmpeg"),str(binary))
                item = catalog.Adapter("ffmpeg","example",requirements=("ffprobe",)).report()
                self.assertEqual(item["path"],str(binary))
                self.assertIn(str(binary.parent),tool_resolver.tool_environment("ffmpeg")["PATH"].split(os.pathsep))

    def test_diagnostics_distinguish_executable_from_missing_requirement(self):
        with patch.object(catalog,"resolve_tool",side_effect=lambda name: "tool.exe" if name=="hyperframes" else None):
            item = catalog.catalog({"hyperframes":"example"})[0]
        self.assertTrue(item["installed"])
        self.assertEqual(item["path"],"tool.exe")
        self.assertEqual(item["missing"],["node","ffmpeg","ffprobe","chrome"])
        self.assertIsNone(item["dependencyPaths"]["chrome"])

    def test_windows_npm_finds_cmd(self):
        if os.name!="nt":
            self.skipTest("Test aliasu npm.cmd wymaga Windows")
        with patch.dict(os.environ,{"STUDIO_NPM_PATH":""}), patch.object(tool_resolver.shutil,"which",return_value=__file__) as which:
            self.assertEqual(tool_resolver.resolve_tool("npm"),os.path.abspath(__file__))
        which.assert_called_once_with("npm.cmd")

    def test_vite_proxy_uses_configured_api_port(self):
        node = tool_resolver.resolve_tool("node")
        frontend = ROOT/"frontend"
        if not node or not (frontend/"node_modules"/"vite").is_dir():
            self.skipTest("Test konfiguracji Vite wymaga istniejącego Node i Vite")
        inspect = ("import config from './vite.config.js'; "
                   "console.log(config.server.proxy['/api'].target)")
        build = subprocess.run([node,"--input-type=module","-e",inspect],cwd=frontend,
                               capture_output=True,text=True,timeout=20,
                               env=dict(os.environ, STUDIO_API_PORT="18042"))
        self.assertEqual(build.returncode,0,build.stderr)
        self.assertEqual(build.stdout.strip(),"http://127.0.0.1:18042")


@unittest.skipUnless(os.name=="nt" and POWERSHELL and (ROOT/".venv"/"Scripts"/"python.exe").is_file(),
                     "Test launchera wymaga Windows PowerShell i lokalnego .venv")
class WindowsStartupTests(unittest.TestCase):
    def startup_check(self, port):
        return subprocess.run([POWERSHELL,"-NoProfile","-NonInteractive","-File",str(ROOT/"start.ps1"),
                               "-Port",str(port),"-Check"],cwd=ROOT,capture_output=True,encoding="utf-8",
                              errors="replace",timeout=30,env=dict(os.environ,PYTHONUTF8="1"))

    def test_conflicts_distinguish_studio_and_another_listener(self):
        from urllib.request import urlopen
        for service, message in (("ai-workflow-studio","juz dziala"),("another-service","Nie mozna zajac portu")):
            with self.subTest(service=service), http_listener(service) as port:
                result = self.startup_check(port)
                self.assertNotEqual(result.returncode,0)
                self.assertIn(message,result.stdout+result.stderr)
                with urlopen(f"http://127.0.0.1:{port}/api/health",timeout=3) as response:
                    self.assertEqual(json.load(response)["service"],service)

    def test_check_on_free_port_reports_tools(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port = sock.getsockname()[1]
        result = self.startup_check(port)
        self.assertEqual(result.returncode,0,result.stderr)
        for tool in tool_resolver.STARTUP_TOOLS:
            self.assertIn(tool,result.stdout.lower())
