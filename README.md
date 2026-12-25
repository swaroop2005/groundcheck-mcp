# GroundCheck MCP

Which parts of a support reply can a customer rely on? GroundCheck compares each claim with a supplied policy and shows the exact words behind its verdict. It runs offline with Python 3.11+ using only the standard library. An optional MCP server lets an AI assistant use the same checker.

[Coding agent setup](SETUP.md) · [MCP tools and prompts](MCP.md) · [Evaluation and limitations](EVALUATION.md)

## One-minute tour

Run the three [original examples](examples/demo.json) from this directory. They cover supported, invented and mixed answers about a fictional developer event.

```sh
python3 cli.py
```

Try a customer support policy of your own.

```sh
python3 cli.py \
  --reference "Gift cards cannot be refunded. The return window is 14 days." \
  --answer "The return window is two weeks. Gift cards can be refunded. Shipping is free."
```

```text
  REVISE  ·  1/3 supported (33.3%)  ·  User-provided text
  C01  SUPPORTED  The return window is two weeks.
       The claim matches the quoted rule.
       [E02] The return window is 14 days.
  C02  CONTRADICTED  Gift cards can be refunded.
       The policy prohibits this action.
       [E01] Gift cards cannot be refunded.
  C03  INSUFFICIENT_EVIDENCE  Shipping is free.
       The available rules cannot establish this claim.
```

The policy explicitly rules out the refund. It says nothing about shipping. These require different responses. Correct the refund claim and leave out the shipping promise.

## Use it in a project

```python
from groundcheck import check_grounding

report = check_grounding(
    reference="Registration is free.",
    answer="Registration is free and includes meals.",
)
print([c["verdict"] for c in report["claims"]])
# ['SUPPORTED', 'INSUFFICIENT_EVIDENCE']
```

Use `--file rules.md` and `--answer-file draft.txt` for UTF-8 documents. Add `--json` to see claim spans, evidence, comparison methods and missing requirements. Each span uses Python character offsets, so `reference[start:end]` reproduces the exact quote. Shared subjects appear separately in `interpreted`.

### Check a registered policy

```sh
python3 cli.py --list
python3 cli.py --policy buildnext-2026 --show
python3 cli.py --policy buildnext-2026 --answer "Registration is free." --required E01 E12
python3 cli.py --policy buildnext-2026 --facts '{"age":21,"student":true,"team_size":3}'
```

The third command illustrates the difference between accuracy and completeness. Its only claim is supported, but the draft misses the required public repository rule. The last command asks just “Are you employed by the organizer?” The other known facts already settle the age, occupation and team size rules.

## How the decision works

1. [Read the reference](groundcheck/documents.py). Keep headings, quotes, evidence IDs and offsets. Direct text is temporary. Each [registered policy](policies/buildnext.json) has an ID and version.
2. [Separate claims](groundcheck/clauses.py). Split sentences and simple conjunctions, including some shared subjects. Keep ranges and conditional language together when splitting could change the meaning.
3. [Compare facts](groundcheck/rules.py). A normalized quotation or a recognized rule can establish support. Compare the same property, units, subject and scope. An unsupported paraphrase stays unresolved.
4. [Check for conflicts](groundcheck/checker.py). Scan all statements in these short documents. Search candidates help a reviewer find context. A high word overlap alone earns no credit. Conflicting evidence and possible exceptions trigger review.
5. [Ask only useful questions](groundcheck/conditions.py). Evaluate explicit AND/OR requirements using true, false and unknown. A disqualifying fact can settle the decision even if other facts are missing.

`grounded_percent` is the share of extracted claims supported by the policy. An empty draft has no score. `completeness_percent` covers only explicitly requested evidence IDs. Mentioning one legal team size cannot satisfy a request to explain the entire permitted range.

## Connect a coding agent

The [setup guide](SETUP.md) covers **Codex, Claude Code, Cursor, VS Code with GitHub Copilot, GitHub Copilot CLI, Gemini CLI and OpenCode v2**. It includes Windows and macOS/Linux instructions, a setup without uv, cleanup steps and a prompt to confirm the agent actually calls GroundCheck.

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, test the server and print a configuration for your agent. Replace `codex` with `claude`, `cursor`, `vscode`, `copilot`, `gemini` or `opencode`.

```sh
uv run --python 3.12 mcp_server.py --check
python3 agent_config.py codex
```

The first command starts a local MCP client, discovers five tools and verifies the sample verdicts. It may download Python and the pinned MCP SDK on first use. The second prints settings with your local paths, ready to merge into the [appropriate configuration file](SETUP.md#2-choose-your-agent). It leaves existing settings untouched.

The [MCP guide](MCP.md) shows how an assistant can ask for missing facts or offer a second opinion on a paraphrase. The assistant cannot change the independent verdict or score. GroundCheck requires no API key or downloaded model.

## Test and evaluate

```sh
python3 -m unittest -v
python3 evaluate.py
python3 cli.py --luna
```

The standard suite skips two MCP checks when the optional SDK is unavailable. The last command replays [recorded model responses](examples/luna.json) offline. See [evaluation notes](EVALUATION.md) for the full test command, results, two missed cases and the limits of the model experiment.

## Limits and the first change I would make

The checker handles a small set of English constructions. It can miss an unfamiliar paraphrase, a pronoun referring to an earlier sentence, or an exception elsewhere in a document. Questions may contain false premises. An exact quote may still need context. The checker assumes the reference is trustworthy. Both event documents are fictional.

I would next collect independently written replies for new policies and label the evidence spans before tuning any rules. I would compare human-reviewed host suggestions with the deterministic baseline, measuring false approvals and missed contradictions separately.

## Design references

[FEVER](https://fever.ai/dataset/fever.html) inspired the three verdicts, [Doc2Dial](https://aclanthology.org/2020.emnlp-main.652/) the evidence spans, [FActScore](https://aclanthology.org/2023.emnlp-main.741/) the claim-level summary and [CheckList](https://aclanthology.org/2020.acl-main.442/) the boundary tests.
