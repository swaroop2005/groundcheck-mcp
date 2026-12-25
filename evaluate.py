"""Measure verdicts, citations and retrieval separately on local examples."""
import csv
from collections import Counter
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from groundcheck import check_grounding, find_evidence
from groundcheck.rules import YES, NO, UNKNOWN

EVENT = dict(policy_id="buildnext-2026", version="1.2")
LABELS = (YES, NO, UNKNOWN)
EXAMPLES = Path(__file__).parent / "examples"


def cases():
    for name in ("evaluation", "support", "challenge"):
        with (EXAMPLES / f"{name}.csv").open(encoding="utf-8", newline="") as f:
            for case in csv.DictReader(f):
                source = dict(reference=case["reference"]) if "reference" in case else EVENT
                yield name, source, case


def main():
    matrix = Counter()
    times = []
    retrieved = cited = expected = 0
    rows = Counter()
    correct = Counter()
    for name, source, case in cases():
        start = perf_counter_ns()
        findings = check_grounding(case["claim"], **source)["claims"]
        times.append((perf_counter_ns() - start) / 1e6)
        labels = case["expected"].split("|")
        ids = case["evidence"].split("|")
        if len(findings) != len(labels) or len(labels) != len(ids):
            raise ValueError(f"Claim boundaries differ from the labels in {case['claim']!r}")
        for row, actual, eid in zip(findings, labels, ids, strict=True):
            if actual not in LABELS or bool(eid) != (actual != UNKNOWN):
                raise ValueError(f"Invalid label or evidence in {case['claim']!r}")
            prediction = row["verdict"]
            matrix[actual, prediction] += 1
            rows[name] += 1
            if actual == prediction:
                correct[name] += 1
            else:
                print(f"  {name}  {actual} -> {prediction}  {row['claim']}")
            if eid:
                expected += 1
                cited += any(e["id"] == eid for e in row["evidence"])
                hits = find_evidence(row.get("interpreted", row["claim"]), **source)["matches"]
                retrieved += any(hit["match"]["id"] == eid for hit in hits)

    print("\nExpected rows / predicted columns     S    C   IE")
    for label in LABELS:
        print(f"{label:33}" + "".join(f"{matrix[label, v]:5}" for v in LABELS))
    print()
    for name in rows:
        print(f"{name + '.csv':24}{correct[name]}/{rows[name]}")
    negatives = sum(n for (label, _), n in matrix.items() if label != YES)
    print(f"Correct verdicts        {sum(correct.values())}/{sum(rows.values())}")
    print(f"False approvals         {matrix[NO, YES] + matrix[UNKNOWN, YES]}/{negatives}")
    print(f"Expected evidence cited {cited}/{expected}")
    print(f"Evidence in top three   {retrieved}/{expected}")
    print(f"Median per input        {median(times):.2f} ms ({len(times)} inputs, local checker only)")


if __name__ == "__main__":
    main()
