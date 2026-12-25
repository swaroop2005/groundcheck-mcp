"""Check support replies against a policy. Run without arguments for three examples."""
import argparse
import json
from pathlib import Path

from groundcheck import check_grounding, evaluate_conditions, get_policy, list_policies
from groundcheck.documents import evidence

EXAMPLES = Path(__file__).resolve().parent / "examples"


def read(path):
    # Preserve CRLF so offsets in the report match the supplied file.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return stream.read()


def dump(data):
    print(json.dumps(data, indent=2, ensure_ascii=False))


def citation(row):
    section = " · " + row["section"] if row["section"] else ""
    return f"[{row['id']}{section}] {row['quote']}"


def print_report(report):
    info = report["source"]
    label = info["source"] if "id" not in info else f"{info['id']} v{info['version']}"
    score = report["grounded_percent"]
    supported = report["counts"]["SUPPORTED"]
    count = len(report["claims"])
    display = f"{supported}/{count} supported ({score:g}%)" if count else "no claims to check"
    print(f"  {report['action']}  ·  {display}  ·  {label}")
    for row in report["claims"]:
        print(f"  {row['id']}  {row['verdict']}  {row['claim']}")
        if "interpreted" in row:
            print(f"       Read as “{row['interpreted']}”")
        if row["method"] != "exact":
            print(f"       {row['reason']}")
        for e in row["evidence"]:
            print(f"       {citation(e)}")
        if host := row.get("host"):
            flag = " (disagreement)" if host["disagrees"] else ""
            print(f"       Host verdict  {host['verdict']}{flag}")
            if host["different_evidence"]:
                print(f"       Different host evidence  {citation(host['citation'])}")
    for row in report["missing_evidence"]:
        print(f"  MISSING  {citation(row)}")


def print_conditions(result):
    if "reason" in result:
        print("REVIEW  " + result["reason"])
        return
    status = {True: "Meets the listed requirements", False: "Does not meet the listed requirements",
              None: "More information needed"}
    print(f"{result['action']}  ·  {status[result['meets_listed_rules']]}")
    for question in result["questions"]:
        print("  " + question)
    shown = set()
    for field in result["checks"]:
        row = field["evidence"]
        if field["field"] in result["relevant_fields"] and row["id"] not in shown:
            print(f"  {citation(row)}")
            shown.add(row["id"])


def replay():
    data = json.loads(read(EXAMPLES / "luna.json"))
    source = {key: data[key] for key in ("policy_id", "version")}
    reports = {}
    for key in ("draft", "case", "revised"):
        hints = data["suggestions"] if key == "case" else None
        reports[key] = check_grounding(data[key], **source, host_assessments=hints)
    outcome = evaluate_conditions(**source, facts=data["eligibility"]["facts"])
    return reports, outcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--reference", help="Inline policy text")
    source.add_argument("--file", type=Path, help="UTF-8 policy text or Markdown file")
    source.add_argument("--policy", help="Registered event ID")
    source.add_argument("--list", action="store_true", help="List registered policies")
    source.add_argument("--luna", action="store_true", help="Replay a recorded Luna example offline")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--answer", help="Complete customer-facing draft")
    mode.add_argument("--answer-file", type=Path, help="UTF-8 file containing the draft")
    mode.add_argument("--show", action="store_true", help="Inspect reference statements and IDs")
    mode.add_argument("--facts", help="JSON object of eligibility facts for --policy")
    parser.add_argument("--required", nargs="+", help="Evidence IDs the answer should cover")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    args = parser.parse_args()

    checking = args.answer is not None or args.answer_file is not None
    supplied = any(x is not None for x in (args.policy, args.reference, args.file))
    if args.required and not checking:
        parser.error("--required needs --answer or --answer-file")
    if (checking or args.show) and not supplied:
        parser.error("Choose --reference, --file or --policy.")
    if args.facts is not None and args.policy is None:
        parser.error("--facts requires --policy")
    if args.list:
        items = list_policies()
        if args.json:
            return dump(items)
        for item in items:
            print(f"{item['id']}  v{item['version']}  {item['title']}")
        return

    if supplied:
        policy = get_policy(args.policy) if args.policy is not None else None
        ref = read(args.file) if args.file else args.reference
        version = policy["version"] if policy else None
        if args.show:
            rows = policy["evidence"] if policy else evidence(ref)
            if args.json:
                return dump(policy or {"text": ref, "evidence": rows})
            for row in rows:
                print(citation(row))
            return
        if args.facts is not None:
            result = evaluate_conditions(args.policy, version, json.loads(args.facts))
            return dump(result) if args.json else print_conditions(result)
        if not checking:
            parser.error("Supply --answer, --answer-file or --show with your reference.")
        answer = read(args.answer_file) if args.answer_file else args.answer
        report = check_grounding(answer, ref, args.policy, version, args.required)
        return dump(report) if args.json else print_report(report)

    if args.luna:
        reports, outcome = replay()
        if args.json:
            return dump({**reports, "eligibility": outcome})
        print("Recorded GPT-6 Luna replay · no network call")
        print_conditions(outcome)
    else:
        reports = {
            case["name"]: check_grounding(case["answer"], policy_id="buildnext-2026", version="1.2")
            for case in json.loads(read(EXAMPLES / "demo.json"))
        }
        if args.json:
            return dump(reports)
        print("GroundCheck MCP · three offline examples")
    for name, report in reports.items():
        print(f"\n{name}")
        print_report(report)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(f"GroundCheck: {exc}") from exc
