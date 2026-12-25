"""Client-specific wrappers must preserve the exact server command and arguments."""
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import agent_config

ROOT = Path(__file__).resolve().parents[1]


class AgentConfigTests(unittest.TestCase):
    def test_client_formats_and_path_escaping(self):
        # Space, non-ASCII, backslash and quote handling matter for copied paths.
        argv = [r"C:\Program Files\uv.exe", "run", "--python", "3.12",
                '/tmp/agent "demo" /café/mcp_server.py']
        for name in agent_config.CLIENTS:
            with self.subTest(client=name):
                output = agent_config.render(name, argv)
                if name == "codex":
                    server = tomllib.loads(output)["mcp_servers"]["groundcheck"]
                elif name == "opencode":
                    server = json.loads(output)["mcp"]["servers"]["groundcheck"]
                    self.assertEqual(server, {"type": "local", "command": argv})
                    continue
                else:
                    key = "servers" if name == "vscode-local" else "mcpServers"
                    server = json.loads(output)[key]["groundcheck"]
                    if name in {"cursor", "claude", "vscode", "vscode-local", "copilot"}:
                        self.assertEqual(server["type"], "stdio")
                    if name in {"vscode", "copilot"}:
                        self.assertEqual(server["tools"], ["*"])
                self.assertEqual([server["command"], *server["args"]], argv)

    def test_config_from_another_directory_is_print_only(self):
        with tempfile.TemporaryDirectory() as cwd:
            args = [sys.executable, "-B", str(ROOT / "agent_config.py"), "claude", "--python"]
            output = subprocess.check_output(args, cwd=cwd, text=True, timeout=10)
            server = json.loads(output)["mcpServers"]["groundcheck"]
            self.assertEqual(server["command"], os.path.abspath(sys.executable))
            self.assertEqual(server["args"], [str(ROOT / "mcp_server.py")])
            self.assertEqual(list(Path(cwd).iterdir()), [])

    def test_uv_and_fallback(self):
        with patch("agent_config.shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "--python"):
                agent_config.launch_command(False)
        with patch("agent_config.shutil.which", return_value=str(ROOT / "uv")):
            self.assertEqual(agent_config.launch_command(False),
                             [str(ROOT / "uv"), "run", "--python", "3.12", str(ROOT / "mcp_server.py")])

    @unittest.skipUnless(find_spec("mcp"), "Optional MCP SDK unavailable")
    def test_connection_check_exits(self):
        command = [sys.executable, "-B", str(ROOT / "mcp_server.py"), "--check"]
        result = subprocess.check_output(command, cwd=ROOT.parent, text=True, timeout=30)
        self.assertIn("5 tools", result)
        self.assertIn("SUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE", result)
