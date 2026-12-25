"""Policy sources, verbatim evidence spans and lexical search."""
import json
import re
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "policies"
METADATA = ("id", "title", "version", "source")


def registry():
    """Read small files on each request so a running server sees version changes."""
    policies = {}
    for path in sorted(LIBRARY.glob("*.json")):
        policy = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(policy, dict) or not all(
            isinstance(policy.get(k), str) and policy[k].strip() for k in (*METADATA, "text")
        ):
            raise ValueError(f"Invalid policy metadata or text in {path.name}.")
        if policy["id"] in policies:
            raise ValueError("Multiple active versions: " + policy["id"])
        policies[policy["id"]] = policy
    return policies


def list_policies() -> list[dict]:
    """List the active read-only policies. Ask which event if ambiguous."""
    return [{k: p[k] for k in METADATA} for p in registry().values()]


def resolve(reference=None, policy_id=None, version=None):
    if (reference is None) == (policy_id is None):
        raise ValueError("Supply exactly one of reference or policy_id.")
    if reference is not None:
        if not isinstance(reference, str) or not reference.strip() or version is not None:
            raise ValueError("Direct text must be nonempty and has no version.")
        return {"source": "User-provided text", "text": reference}
    if not isinstance(policy_id, str):
        raise ValueError("Supply a policy ID as text.")
    policy = registry().get(policy_id)
    if policy is None:
        raise ValueError("Unknown policy. Call list_policies and clarify the event.")
    if version is not None and version != policy["version"]:
        raise ValueError("Policy version changed. Read the current policy and reassess.")
    return policy


# A period in a date abbreviation, decimal or URL should not split the rule.
END = re.compile(r"[.!?;]+(?=\s|$)")
ABBREVIATION = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec|Mr|Ms|Dr|e\.g|i\.e)\.$", re.I
)
LIST_MARKER = re.compile(r"\s*(?:(?:[-*•]|\d+[.)])\s+)?")
WHITESPACE = re.compile(r"\s*")


def sentences(text, *, answer=False):
    """Yield half-open character ranges and the section path without rewriting text."""
    headings = {}
    for line in re.finditer(r"[^\r\n]+", text):
        raw = line.group()
        heading = re.fullmatch(r"\s*(#{1,6})\s+(.+)", raw)
        if heading:
            if answer:  # A draft can put a promise in a heading.
                yield line.start() + heading.start(2), line.start() + len(raw.rstrip()), ""
            level = len(heading[1])
            headings = {k: h for k, h in headings.items() if k < level}
            headings[level] = heading[2].strip()
            continue
        section = " / ".join(headings.values())
        start = LIST_MARKER.match(raw).end()
        for mark in END.finditer(raw, start):
            end = mark.end()
            if ABBREVIATION.search(raw[max(start, end - 6):end]) and end < len(raw):
                continue
            yield line.start() + start, line.start() + end, section
            start = WHITESPACE.match(raw, end).end()
        end = len(raw.rstrip())
        if start < end:
            yield line.start() + start, line.start() + end, section


def evidence(text):
    rows = [
        dict(id=f"E{i:02}", section=section, quote=text[a:b], start=a, end=b)
        for i, (a, b, section) in enumerate(sentences(text), 1)
    ]
    if not rows:
        raise ValueError("No usable reference statements.")
    return rows


def get_policy(policy_id: str) -> dict:
    """Read registered rules and exact citation IDs. Pass this version to the checker."""
    policy = resolve(policy_id=policy_id)
    return {**policy, "evidence": evidence(policy["text"])}


ALIASES = {
    "registration": "register", "registering": "register", "signup": "register",
    "fees": "fee", "costs": "fee", "free": "fee", "complimentary": "fee",
    "teams": "team", "members": "member", "people": "member", "size": "member",
    "deadline": "closes", "refunds": "refund", "reimbursed": "reimbursement",
    "submissions": "submit", "submission": "submit", "submitting": "submit",
    "returns": "return", "returned": "return", "exchanges": "exchange",
    "receipts": "receipt", "projects": "project", "permitted": "allowed",
}
STOP = set("a an the this is are of to in on for at it by be have can must may and".split())


def terms(text):
    text = re.sub(r"\bsign(?:ing)? up\b", "signup", text.casefold())
    return {ALIASES.get(w, w) for w in re.findall(r"[^\W\d_]+", text) if w not in STOP}


def rank(query, rows):
    """Rank by subject words. Wrong numbers should still retrieve the right rule."""
    wanted = terms(query)
    matches = []
    for row in rows:
        words = terms(row["quote"])
        score = 2 * len(wanted & words) + len(wanted & terms(row["section"]))
        if score:
            matches.append((score, -len(words - wanted), row))
    matches.sort(key=lambda item: item[:2], reverse=True)
    return [row for _, _, row in matches[:3]]


def find_evidence(query: str, reference: str | None = None,
                  policy_id: str | None = None, version: str | None = None) -> dict:
    """Return up to three candidates plus neighbors. Relevance alone proves nothing."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Supply a search query.")
    policy = resolve(reference, policy_id, version)
    rows = evidence(policy["text"])
    windows = []
    for hit in rank(query, rows):
        i = rows.index(hit)
        neighbors = [r for r in rows[max(0, i-1):i+2] if r != hit and r["section"] == hit["section"]]
        windows.append({"match": hit, "context": neighbors})
    return {"version": policy.get("version"), "matches": windows}
