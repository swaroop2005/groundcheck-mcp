# Connect a coding agent

[GroundCheck](README.md) runs as a **local stdio MCP server**. Your agent starts it when needed. You don't need to host a website, open a port, download a model or give GroundCheck an API key. Your coding agent may have its own account and usage requirements.

**Just reviewing the take-home?** Run `python3 cli.py` in this folder. The checker works offline without the MCP setup below.

## 1. Test the server

Extract the ZIP or clone the repository. Open a terminal in the folder containing `mcp_server.py`. Use Python 3.11+ and [install uv](https://docs.astral.sh/uv/getting-started/installation/) if needed. The first run can download Python 3.12 and the pinned MCP SDK.

```sh
uv run --python 3.12 mcp_server.py --check
```

```text
OK  GroundCheck over stdio  ·  5 tools
Sample verdicts  SUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE
```

This starts a real server, discovers its tools, checks a fictional reply and exits. It works without a model or an agent login. It tests the server side of the connection. [Step 3](#3-verify-the-agent-connection) checks the agent side.

## 2. Choose your agent

Run the command for your client from the GroundCheck folder. On Windows, replace `python3` with `py -3` or `python`. The [configuration helper](agent_config.py) prints JSON or TOML with the **actual absolute paths** on your machine. It never edits settings.

| Agent and official reference | Generate settings | Where to put them | Check in the client |
|---|---|---|---|
| [Codex CLI, app and IDE](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) | `python3 agent_config.py codex` | `~/.codex/config.toml` or `.codex/config.toml` in a trusted project | `codex mcp get groundcheck`, then `/mcp` in Codex CLI |
| [Claude Code](https://code.claude.com/docs/en/mcp) | `python3 agent_config.py claude` | `.mcp.json` in the project root | Review the project server, then use `/mcp` |
| [Cursor / Grok Build Agents Window](https://docs.grok.com/build/agents-window/mcp) | `python3 agent_config.py cursor` | `.cursor/mcp.json` in the project or `~/.cursor/mcp.json` for your user | Look for `groundcheck` in the MCP server list |
| [VS Code with GitHub Copilot](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) | `python3 agent_config.py vscode` | Workspace-root `.mcp.json` or `~/.copilot/mcp-config.json` for your user | Command Palette → `MCP: List Servers` |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers) | `python3 agent_config.py copilot` | `~/.copilot/mcp-config.json` or `.mcp.json` in a Git project | `/mcp get groundcheck` |
| [Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) | `python3 agent_config.py gemini` | `.gemini/settings.json` in a trusted project or `~/.gemini/settings.json` | `gemini mcp list` |
| [OpenCode v2](https://opencode.ai/docs/mcp-servers/) | `python3 agent_config.py opencode` | Project `opencode.jsonc`, under `mcp.servers` | `opencode mcp list` |

`~` means your home directory. Project paths refer to the **workspace the agent opens**. It can be a different folder from GroundCheck. Run the helper on the machine that launches MCP, including inside WSL, SSH or a container when applicable.

- **New file** — Create any missing parent folders, then paste the whole output.
- **Existing file** — Merge only the `groundcheck` entry under the existing parent key. In TOML, add the `[mcp_servers.groundcheck]` block once. Preserve your other settings and servers.
- **After saving** — Reopen the agent or restart its MCP server. Inspect the command before granting trust. Keep machine-specific paths out of shared commits. Regenerate the output if you move the folder.

### Common setup differences

**VS Code** has two formats. The native Copilot configuration above uses `mcpServers`. If your editor opens `.vscode/mcp.json` or a VS Code profile `mcp.json` with a `servers` key, run `python3 agent_config.py vscode-local` for that file. GitHub Copilot CLI uses the portable format. [Microsoft explains both formats](https://code.visualstudio.com/docs/agents/reference/mcp-configuration).

**Codex** shares settings among local clients on the same host. For a graphical setup, select MCP servers in settings, add a stdio server named `groundcheck` and copy the command and individual arguments from the helper. [Codex MCP settings](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) also describe the remote connections used by ChatGPT web. A local script path cannot serve as a remote URL.

**Other clients** that accept `mcpServers` with `command` and `args` can start with `python3 agent_config.py generic`. A client that accepts only remote HTTP endpoints needs a separate deployment.

### Optional terminal shortcuts

Use one shortcut **instead of** editing the corresponding configuration file. These commands save a registration. Run them from the GroundCheck directory in a POSIX shell with `uv` on your PATH.

**Codex** stores the registration in the current Codex user profile.

```sh
codex mcp add groundcheck -- uv run --python 3.12 "$PWD/mcp_server.py"
codex mcp get groundcheck
```

**Claude Code** with local scope registers it privately for the current project. To use a different project, run the command there and substitute the full path to GroundCheck’s `mcp_server.py`.

```sh
claude mcp add --scope local --transport stdio groundcheck -- uv run --python 3.12 "$PWD/mcp_server.py"
claude mcp get groundcheck
```

To undo a shortcut use `codex mcp remove groundcheck` or `claude mcp remove --scope local groundcheck` in the corresponding scope. To undo a file edit, remove just the GroundCheck entry.

## 3. Verify the agent connection

Paste this into a new agent chat with tools enabled.

> Call GroundCheck’s `check_grounding` tool with reference “Gift cards cannot be refunded. The return window is 14 days.” and answer “The return window is two weeks. Gift cards can be refunded. Shipping is free.” Show each verdict and its evidence ID. If you cannot call the tool, say so.

Inspect the tool-call details in the client. A correct-looking chat response alone cannot confirm that the agent actually called the server.

| Claim | Expected verdict | Evidence |
|---|---|---|
| The return window is two weeks. | `SUPPORTED` | E02 |
| Gift cards can be refunded. | `CONTRADICTED` | E01 |
| Shipping is free. | `INSUFFICIENT_EVIDENCE` | None |

Expect `REVISE` with one supported claim out of three. Next, try [eligibility clarification and dual assessment](MCP.md).

## Without uv

Create a virtual environment and install the [pinned SDK](requirements-mcp.txt). Choose the appropriate commands for your system. Replace `codex` with the profile name from the table.

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-mcp.txt
.venv/bin/python mcp_server.py --check
.venv/bin/python agent_config.py codex --python
```

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv\Scripts\python.exe mcp_server.py --check
.\.venv\Scripts\python.exe agent_config.py codex --python
```

The `--python` option embeds the interpreter you used to run the helper. Keep that environment available.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Startup times out | Run step 1 in a terminal first so any initial downloads finish. |
| Executable or file missing | Regenerate the configuration on the agent’s host. Check the paths to the runtime and the script. |
| Server appears twice | Keep one registration in the intended scope. Several clients can read the same `.mcp.json`. |
| Tools are missing | Check the file format, workspace trust, server status and any organization restrictions. Start a fresh chat with tools enabled. |
| Running `mcp_server.py` appears to hang | A stdio server waits for a client. Use `--check` for a standalone test. |

**Verification scope** — The Codex CLI accepted the registration and TOML in a temporary profile. Claude Code reported a connected local server and parsed the generated project JSON. Automated tests check each configuration format and the local stdio protocol. Other client interfaces still need an in-app check on the reviewer’s machine.
