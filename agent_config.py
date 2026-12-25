"""Print a GroundCheck MCP configuration. This helper never edits agent settings."""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().with_name("mcp_server.py")
CLIENTS = ("codex", "claude", "cursor", "vscode", "copilot", "gemini",
           "opencode", "vscode-local", "generic")


def launch_command(use_python):
    if use_python:
        # Resolving the interpreter symlink can bypass the selected virtual environment.
        return [os.path.abspath(sys.executable), str(SERVER)]
    uv = shutil.which("uv")
    if not uv:
        raise ValueError("Install uv or run this helper with --python inside your MCP environment.")
    return [str(Path(uv).absolute()), "run", "--python", "3.12", str(SERVER)]


def render(client, argv):
    """Map one executable and argument list to the client's config schema."""
    command, *args = argv
    if client == "codex":
        # Basic TOML strings and arrays accept JSON escaping for these path values.
        exe = json.dumps(command, ensure_ascii=False)
        flags = json.dumps(args, ensure_ascii=False)
        return f"[mcp_servers.groundcheck]\ncommand = {exe}\nargs = {flags}"
    if client == "opencode":  # OpenCode v2 stores a single command array.
        config = {"mcp": {"servers": {"groundcheck": {"type": "local", "command": argv}}}}
    else:
        server = {"command": command, "args": args}
        if client not in {"gemini", "generic"}:
            server["type"] = "stdio"
        if client in {"copilot", "vscode"}:
            server["tools"] = ["*"]
        key = "servers" if client == "vscode-local" else "mcpServers"
        config = {key: {"groundcheck": server}}
    return json.dumps(config, indent=2, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="See MCP.md for where to paste the output.")
    parser.add_argument("client", choices=CLIENTS, help="Choose the target configuration format")
    parser.add_argument("--python", action="store_true",
                        help="Launch with this Python interpreter and its installed SDK instead of uv")
    args = parser.parse_args()
    try:
        command = launch_command(args.python)
    except ValueError as exc:
        parser.error(str(exc))
    print(render(args.client, command))


if __name__ == "__main__":
    main()
