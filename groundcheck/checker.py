"""One source of independent verdicts for both CLI and MCP clients."""
from dataclasses import dataclass

from .clauses import claims, clauses, restrictions
from .documents import evidence, rank, resolve
from .rules import YES, NO, UNKNOWN, Fact, plain, parse, compare

LABELS = (YES, NO, UNKNOWN)


@dataclass(frozen=True)
class Statement:
    """A rule can contain several assertions. Each retains its parent citation."""
    row: dict
    wording: str
    fact: Fact | None

    def covers(self, text, target):
        return self.wording == plain(text) or (target is not None and self.fact == target)


def explanation(target, supported):
    """Explain the comparison without exposing internal feature names."""
    if target.kind in {"allowed", "barred"}:
        permits = (target.kind == "allowed") == supported
        verb = "allows" if permits else "rules out"
        return f"The policy {verb} a team of {target.value}."
    if target.kind == "permission":
        verb = "permits" if target.value == supported else "prohibits"
        return f"The policy {verb} this action."
    if target.kind == "exact" and type(target.value) is bool:
        return "The policy says the same thing." if supported else "The policy says the opposite."
    noun = {"price": "cost", "date": "date", "time": "time", "duration": "duration",
            "within": "time limit", "nonzero": "cost"}.get(target.kind)
    subject = f"The stated {noun}" if noun else "The claim"
    verb = "matches" if supported else "conflicts with"
    return f"{subject} {verb} the quoted rule."


def assess(text, statements, scoped):
    target = parse(text)
    key = plain(text)
    matches = {True: {}, False: {}}
    exact = False
    for rule in statements:
        if rule.wording == key:
            exact = decision = True
        else:
            decision = compare(rule.fact, target)
        if decision is not None:
            matches[decision][rule.row["id"]] = rule.row

    positive, negative = matches[True], matches[False]
    cited = {**positive, **negative}
    restricted = scoped.keys() & cited.keys()
    if restricted:
        for eid in sorted(restricted):
            cited.update({r["id"]: r for r in scoped[eid]})
        return UNKNOWN, "scope", "Check the section or exception before applying this rule.", list(cited.values())
    if positive and negative:
        return UNKNOWN, "conflict", "The rules disagree. Confirm which applies.", list(cited.values())
    if negative:
        return NO, "rule", explanation(target, False), list(negative.values())
    if positive:
        method = "exact" if exact else "rule"
        reason = "Matches the reference." if exact else explanation(target, True)
        return YES, method, reason, list(positive.values())
    return UNKNOWN, "abstain", "The available rules cannot establish this claim.", []


def attach_host(findings, suggestions, index):
    """Only attach a second opinion. Validate its provenance without trusting its label."""
    by_id = {x["id"]: x for x in findings}
    for hint in suggestions:
        if not isinstance(hint, dict) or not isinstance(hint.get("claim_id"), str):
            raise ValueError("Host assessments must include a string claim_id.")
        if not isinstance(hint.get("evidence_id", ""), str):
            raise ValueError("Use a string evidence_id.")
        item = by_id.get(hint["claim_id"])
        row = index.get(hint.get("evidence_id"))
        label = hint.get("verdict")
        if not item or "host" in item or label not in LABELS:
            raise ValueError("Invalid or duplicate host assessment.")
        uncited = label == UNKNOWN and "quote" not in hint and "evidence_id" not in hint
        if not uncited and (not row or row["quote"] != hint.get("quote")):
            raise ValueError("Host citation does not match the selected policy.")
        item["host"] = dict(
            verdict=label, citation=row, disagrees=label != item["verdict"],
            different_evidence=label != UNKNOWN and row not in item["evidence"],
        )


def next_action(findings, counts, missing):
    if not findings:
        return "CLARIFY"
    for finding in findings:
        host = finding.get("host", {})
        if (finding["method"] in {"conflict", "scope"}
                or host.get("disagrees") or host.get("different_evidence")):
            return "REVIEW"
    if counts[NO] or missing:
        return "REVISE"
    return "ABSTAIN" if counts[UNKNOWN] else "ANSWER"


def check_grounding(answer: str, reference: str | None = None, policy_id: str | None = None,
                    version: str | None = None, required_ids: list[str] | None = None,
                    host_assessments: list[dict] | None = None) -> dict:
    """Check the complete draft against direct reference text OR policy_id + version.
    Optional required_ids are E IDs to cover. Optional host_assessments entries use
    claim_id (C01 etc.), verdict (SUPPORTED, CONTRADICTED, INSUFFICIENT_EVIDENCE),
    evidence_id and verbatim quote. Suggestions cannot change the independent score.
    """
    if not isinstance(answer, str):
        raise ValueError("Supply the full answer as text.")
    policy = resolve(reference, policy_id, version)
    if policy_id is not None and not version:
        raise ValueError("Read get_policy first and pass its version.")
    rows = evidence(policy["text"])
    index = {row["id"]: row for row in rows}
    if required_ids is not None and (
        not isinstance(required_ids, list) or not all(isinstance(i, str) for i in required_ids)
    ):
        raise ValueError("Supply a list of required evidence IDs.")
    if host_assessments is not None and not isinstance(host_assessments, list):
        raise ValueError("Supply a list of host assessments.")
    required = set(required_ids or [])
    if not required.issubset(index):
        raise ValueError("Unknown required evidence ID. Inspect this reference first.")
    scoped = restrictions(rows, policy["text"])
    statements = [
        Statement(row, plain(part), parse(part))
        for row in rows for _, _, part in clauses(row["quote"])
    ]
    findings = []
    # Mentioning one allowed size does not convey the entire required range.
    uncovered = [s for s in statements if s.row["id"] in required]
    for i, (a, b, reading) in enumerate(claims(answer), 1):
        verdict, method, reason, citations = assess(reading, statements, scoped)
        finding = dict(id=f"C{i:02}", claim=answer[a:b], start=a, end=b,
                       verdict=verdict, method=method, reason=reason, evidence=citations,
                       candidates=[] if citations else [r["id"] for r in rank(reading, rows)])
        if reading != answer[a:b]:
            finding["interpreted"] = reading
        if verdict == YES and uncovered:
            target = parse(reading)
            uncovered = [s for s in uncovered if not s.covers(reading, target)]
        findings.append(finding)

    attach_host(findings, host_assessments or [], index)
    counts = {v: sum(c["verdict"] == v for c in findings) for v in LABELS}
    missing = sorted({s.row["id"] for s in uncovered})
    return {
        "source": {k: v for k, v in policy.items() if k not in ("text", "conditions")},
        "action": next_action(findings, counts, missing),
        "grounded_percent": round(100 * counts[YES] / len(findings), 1) if findings else None,
        "completeness_percent": round(100 * (1 - len(missing) / len(required)), 1) if required else None,
        "counts": counts,
        "claims": findings,
        "missing_required": missing,
        "missing_evidence": [index[eid] for eid in missing],
    }
