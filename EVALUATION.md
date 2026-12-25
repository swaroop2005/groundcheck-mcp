# Evaluation

## What I measured

Run `python3 evaluate.py` from the project directory. It checks 60 hand-written inputs containing 61 labeled claims. These are small development and regression sets. Results on unfamiliar policies could be substantially different.

| Expected ↓ / Predicted → | Supported | Contradicted | Insufficient evidence |
|---|---:|---:|---:|
| Supported | 20 | 0 | 1 |
| Contradicted | 0 | 19 | 1 |
| Insufficient evidence | 0 | 0 | 20 |

| Dataset | Correct verdicts | What it exercises |
|---|---:|---|
| [BuildNext](examples/evaluation.csv) | 25/25 | Team sizes, fees, deadlines, travel and invented benefits |
| [Customer support](examples/support.csv) | 24/24 | Fees, permissions, duration, exclusions and off-topic claims |
| [Additional challenges](examples/challenge.csv) | 10/12 | Reworded policies, scope, time formats and units |
| **Total** | **59/61** | **0 false approvals among 40 claims that lacked support** |

In the BuildNext CSV, `|` separates labels for two clauses of one input. “Registration is free and includes meals” earns support only for the first clause. The evaluator checks the number of extracted claims against the labels and stops on a mismatch.

For the 41 cases with a labeled source, search placed that source in the top three **41/41** times. The checker cited the expected rule **39/41** times. Most customer support references contain just one sentence, which makes retrieval easy. The checker independently compares every statement in the document. It never approves a claim solely because a related passage was retrieved.

The diagnostic prints median elapsed time per input on the current machine. The measurement includes local verification and any policy lookup. It excludes the separate search diagnostic, model reasoning, network access and MCP transport. The offline checker makes zero model calls.

## Where it failed

| Policy | Answer | Expected | Actual |
|---|---|---|---|
| Returns are permitted within 14 days. | You have two weeks to return an item. | Supported | Insufficient evidence |
| Returns are not permitted for sale items. | Sale items can be returned. | Contradicted | Insufficient evidence |

Both answers change the grammatical structure of the policy. The checker can compare an explicit return window in days and weeks. It misses an equivalent deadline expressed as a customer's available time. It also misses a restriction when the object of the restriction becomes the subject of the reply. The second failure matters because an agent would withhold a claim that it could have corrected directly.

A regression test covers a different failure discovered during development. For “Exchanges are free. This applies only to members.” the original checker accepted the first sentence on its own. The current checker returns `REVIEW` and cites the qualification as well. A restriction buried several paragraphs away can still be missed.

## Model experiment and offline replay

GPT-6 Luna was tested in Fast mode on Duck.ai’s free web interface using fictional excerpts. The prompts and results were relayed manually. The web chat had no direct MCP connection. [The saved fixture](examples/luna.json) contains the response text, model labels, policy IDs and clarification data. Quotes for the returned IDs were resolved locally.

```sh
python3 cli.py --luna
```

| Recorded input | Checker during the original experiment | Current offline replay |
|---|---|---|
| First draft | 2/4 claims supported | 3/4 supported, `ABSTAIN` |
| Revised draft | 5/5 supported | 5/5 supported, `ANSWER` |
| Separate four-claim assessment | 3/4 host labels agreed | 4/4 agreed, `REVISE` |

The current rules recognize “A team of six is not allowed” and “Signing up costs nothing.” The bundled travel statement still mixes eligibility, the cap and receipts. The revised draft expresses those facts separately. Improved agreement with this checker does not establish better general factual accuracy. The four-claim assessment still requires revision because both assessments identify a contradiction.

For clarification, a 21-year-old student and a 25-year-old professional each had three team members. Only organizer employment was unresolved. In the second run Luna converted the description into structured facts and asked only the remaining question after receiving the tool result.

## Reproduce integration checks

```sh
python3 -m unittest -v
uv run --python 3.12 --with-requirements requirements-mcp.txt python -m unittest -v
```

Without the optional SDK the first command skips the standard input/output integration test and the standalone connection check. The second command includes both. [The integration test](tests/test_mcp.py) launches the server over stdio with the Python MCP client, checks all five tools and replays the recorded inputs. It also tries a stale policy version and injects a deliberately incorrect host verdict backed by a real quote. The independent verdict and score must remain unchanged.

[Agent setup tests](tests/test_agent_config.py) parse the generated TOML and JSON, check path escaping, and verify that the helper can run from another working directory. Run `uv run --python 3.12 mcp_server.py --check` to test the server independently of an agent. See the [setup guide](SETUP.md) for client verification.

The optional website tests use Playwright and installed Chrome with mocked HTML responses. They cover nested headings, hidden content, script suppression, URL restrictions, redirects and non-HTML responses. No live organizer website was tested.

```sh
GROUNDCHECK_BROWSER=chrome python3 -m unittest experimental.test_preview
```
