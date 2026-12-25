"""Three-valued evaluation of organizer-authored conditions only."""
from .documents import resolve, evidence


def requirement(node, facts, rows):
    """Validate a registered leaf, then check only the matching user fact."""
    name = node.get("field")
    eid = node.get("evidence")
    question = node.get("ask")
    if (not isinstance(name, str) or not name or not isinstance(eid, str) or eid not in rows
            or not isinstance(question, str) or not question.strip()):
        raise ValueError("Each eligibility rule needs a field, valid evidence ID and question.")
    value = facts.get(name)
    result = None
    if "equals" in node:
        if type(node["equals"]) is not bool or "min" in node or "max" in node:
            raise ValueError(f"Invalid boolean condition for {name}.")
        if value is not None:
            if type(value) is not bool:
                raise ValueError(f"{name} requires true or false.")
            result = value == node["equals"]
    else:
        limits = [node[k] for k in ("min", "max") if k in node]
        if (not limits or any(type(n) is not int or n < 0 for n in limits)
                or limits[0] > limits[-1]):
            raise ValueError(f"Invalid range condition for {name}.")
        if value is not None:
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} requires a nonnegative integer.")
            result = node.get("min", value) <= value <= node.get("max", value)
    return dict(field=name, satisfied=result, evidence=rows[eid])


def evaluate_conditions(policy_id: str, version: str, facts: dict) -> dict:
    """Check registered requirements. Omit unknown facts. Ask only returned questions."""
    if not version:
        raise ValueError("Read get_policy first and pass its version.")
    if not isinstance(facts, dict) or any(not isinstance(k, str) for k in facts):
        raise ValueError("Facts must be a JSON object keyed by field name.")
    p = resolve(policy_id=policy_id, version=version)
    if "conditions" not in p:
        return {"action": "REVIEW", "reason": "No registered eligibility rules."}
    rows = {r["id"]: r for r in evidence(p["text"])}
    checks = []

    def visit(node):
        if not isinstance(node, dict) or len({"all", "any", "field"} & node.keys()) != 1:
            raise ValueError("Expected a single all, any or field condition.")
        if "field" in node:
            check = requirement(node, facts, rows)
            checks.append(check)
            result = check["satisfied"]
            return result, [node["ask"]] if result is None else [], [check["field"]]

        # One failure settles AND. One success settles OR.
        key, decisive = ("all", False) if "all" in node else ("any", True)
        if not isinstance(node[key], list) or not node[key]:
            raise ValueError(f"Empty or invalid {key} condition.")
        children = [visit(x) for x in node[key]]
        values = [ok for ok, _, _ in children]
        if decisive in values:
            result = decisive
        else:
            result = None if None in values else not decisive
        # Only cite fields which decided the result, or ask for those still needed.
        fields = [f for ok, _, names in children if ok is result for f in names]
        if result is not None:
            return result, [], fields
        if "ask" in node and all(ok is None for ok in values):
            if not isinstance(node["ask"], str) or not node["ask"].strip():
                raise ValueError("Invalid group question.")
            return None, [node["ask"]], fields
        return None, [q for _, questions, _ in children for q in questions], fields

    result, questions, fields = visit(p["conditions"])
    unknown = set(facts) - {x["field"] for x in checks}
    if unknown:
        raise ValueError("Unknown fields: " + ", ".join(sorted(unknown)))
    return {"policy_id": policy_id, "version": version, "meets_listed_rules": result,
            "action": "CLARIFY" if questions else "ANSWER", "questions": questions,
            "relevant_fields": fields, "checks": checks}
