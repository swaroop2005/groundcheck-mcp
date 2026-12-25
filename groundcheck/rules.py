"""Small, explicit patterns for comparable facts. Always match the whole clause."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

YES, NO, UNKNOWN = "SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"
NUMBERS = "zero one two three four five six seven eight nine ten".split()
NUMBER_WORD = re.compile(r"\b(" + "|".join(NUMBERS) + r")\b")
MONTHS = {}
MONTH_NAMES = ("january february march april may june july august september "
               "october november december").split()
for number, name in enumerate(MONTH_NAMES, 1):
    MONTHS[name] = MONTHS[name[:3]] = number
MONTHS["sept"] = 9
SCOPED = re.compile(r"\b(if|unless|except|only|when|provided|either|or|who|until)\b", re.I)


def plain(text):
    return " ".join(text.casefold().strip().rstrip(".!;").split())


def normalize(text):
    text = NUMBER_WORD.sub(lambda m: str(NUMBERS.index(m[1])), plain(text))
    text = text.replace("can’t", "cannot").replace("can't", "cannot")
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)


@dataclass(frozen=True)
class Fact:
    topic: str
    kind: str
    value: object


def deadline(text):
    match = re.fullmatch(r"(?:the )?(registration|submissions?) "
                         r"(?:closes? on|deadline is) (.+)", text)
    if not match:
        return None
    if m := re.fullmatch(r"([a-z]+)\.? (\d{1,2})(?:,? (\d{4}))?", match[2]):
        month, day, year = MONTHS.get(m[1]), int(m[2]), m[3]
    elif m := re.fullmatch(r"(\d{1,2}) ([a-z]+)\.?(?: (\d{4}))?", match[2]):
        month, day, year = MONTHS.get(m[2]), int(m[1]), m[3]
    elif m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", match[2]):
        month, day, year = int(m[2]), int(m[3]), m[1]
    else:
        return None
    if not month:
        return None
    try:
        date(int(year or 2000), month, day)
    except ValueError:
        return None
    return Fact(match[1].rstrip("s") + " deadline", "date", (month, day, year))


def clock_time(text):
    m = re.fullmatch(r"(.+? (?:opens?|closes?|starts?|ends?)) at "
                     r"(\d{1,2})(?::([0-5]\d))?(?: ?([ap])\.?m)?", text)
    if not m:
        return None
    hour = int(m[2])
    if m[4]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if m[4] == "p" else 0)
    elif not m[3] or hour > 23:
        return None  # "Opens at 9" is ambiguous.
    return Fact(m[1], "time", (hour, int(m[3] or 0)))


def team_size(text):
    if m := re.fullmatch(r"teams (?:must|may|can) (?:have|contain|consist of) "
                         r"(?:(?:between )?(\d+) to (\d+)|between (\d+) and (\d+)|"
                         r"(\d+)[-–](\d+)) members", text):
        low, high = (int(n) for n in m.groups() if n is not None)
        return Fact("team size", "range", (low, high)) if low <= high else None
    if m := re.fullmatch(r"(?:(?:the )?maximum team size is |teams (?:may|can) "
                         r"(?:have|contain) (?:up to |a maximum of |at most )|"
                         r"teams of up to )(\d+)(?: members| are allowed)?", text):
        return Fact("team size", "max", int(m[1]))
    if m := re.fullmatch(r"teams (?:may|can) (?:have|contain) (\d+) members", text):
        return Fact("team size", "allowed", int(m[1]))
    if m := re.fullmatch(r"(?:(?:a team|teams) of (\d+)|(\d+)-member teams) "
                         r"(?:is|are) (not )?(allowed|permitted|prohibited)", text):
        allowed = (m[4] != "prohibited") != bool(m[3])
        return Fact("team size", "allowed" if allowed else "barred", int(m[1] or m[2]))
    return None


def permission(text):
    if SCOPED.search(text) or " and " in text:
        return None
    if m := re.fullmatch(r"no (.+?) (?:is|are) (?:allowed|permitted)", text):
        return Fact(m[1] + " allowed", "exact", False)
    if m := re.fullmatch(r"you (may|can|cannot|can not|may not) submit after the deadline", text):
        return Fact("late submissions allowed", "exact", m[1] in ("may", "can"))
    if m := re.fullmatch(r"(.+?) (cannot|can not|may not|can|may) (.+)", text):
        # Keep both the actor and the full action, including qualifications.
        return Fact(f"{m[1]} → {m[3]}", "permission", m[2] in ("can", "may"))
    if m := re.fullmatch(r"(.+?) (?:is|are) (not )?(allowed|permitted|prohibited|"
                         r"mandatory|required|optional|included|eligible|available)", text):
        subject, negation, word = m.groups()
        if word in {"mandatory", "required", "optional"}:
            prop = "required"
        elif word in {"allowed", "permitted", "prohibited"}:
            prop = "allowed"
        else:
            prop = word
        positive = (word not in {"prohibited", "optional"}) != bool(negation)
        return Fact(f"{subject} {prop}", "exact", positive)
    return None


def price(t):
    if re.fullmatch(r"(?:there is no registration fee|no registration fee is required"
                    r"|it is free to register|you can (?:register|sign up) for free)", t):
        return Fact("registration cost", "price", ("", Decimal(0)))
    m = re.fullmatch(r"(.+?) (?:(?:costs?|is) ([$₹€£])\s*(\d+(?:\.\d{1,2})?)|"
                     r"(?:is|are) (not )?(?:free|complimentary|free of charge)|"
                     r"costs? nothing)( per \w+)?", t)
    if not m:
        return None
    aliases = {"signing up", "registration fee", "the registration fee"}
    topic = ("registration" if m[1] in aliases else m[1]) + " cost" + (m[5] or "")
    if m[4]:
        return Fact(topic, "nonzero", True)
    return Fact(topic, "price", (m[2] or "", Decimal(m[3] or 0)))


def parse(text):
    t = normalize(text)
    if fact := deadline(t) or clock_time(t) or team_size(t) or price(t):
        return fact
    if m := re.fullmatch(r"(?:each team|teams) (?:may|can) submit up to (\d+) projects?", t):
        return Fact("project limit", "exact", int(m[1]))
    if m := re.fullmatch(r"(?:participants|applicants) must be at least (\d+)(?: years old)?", t):
        return Fact("minimum age", "exact", int(m[1]))
    if m := re.fullmatch(r"(?:the )?(return|refund|exchange) (?:period|window) is "
                         r"(\d+) (days?|hours?|weeks?)", t):
        unit = m[3].rstrip("s")
        return Fact(m[1] + " window", "exact", int(m[2]) * {"hour": 1, "day": 24, "week": 168}[unit])
    if m := re.fullmatch(r"(returns|refunds|exchanges) (?:are )?(?:accepted|allowed|permitted) "
                         r"within (\d+) (days?|hours?|weeks?)", t):
        return Fact(m[1] + " allowed within", "within", (int(m[2]), m[3].rstrip("s")))
    if m := re.fullmatch(r"(.+?) takes? (\d+)(?:(?: to |[-–])(\d+))? "
                         r"((?:business )?(?:hours?|days?|weeks?))", t):
        low, high = int(m[2]), int(m[3] or m[2])
        topic = m[1] + " duration in " + m[4].rstrip("s") + "s"
        return Fact(topic, "duration", (low, high)) if low <= high else None
    if m := re.fullmatch(r"travel reimbursement is (?:capped at|limited to) ₹\s*(\d+) per (team|person)", t):
        return Fact("travel cap per " + m[2], "exact", int(m[1]))
    if t == "only shortlisted teams are eligible for travel reimbursement":
        return Fact("travel eligibility", "only", "shortlisted")
    if re.fullmatch(r"(?:(?:all teams|all participants) (?:are eligible for|receive)"
                    r"|(?:everyone|every participant) (?:is eligible for|receives)) "
                    r"(?:travel reimbursement|₹\s*\d+ (?:for travel|in travel expenses))", t):
        return Fact("travel eligibility", "universal", t)
    return permission(t)


def compare(rule, claim):
    """Does the rule support the claim? False requires actual conflict. None = unknown."""
    if not rule or not claim or rule.topic != claim.topic:
        return None
    a, b = rule.value, claim.value
    if rule.kind == "range":
        low, high = a
        if low > high:
            return None
        if claim.kind == "max":
            return b == high
        if claim.kind in {"allowed", "barred"}:
            return (low <= b <= high) == (claim.kind == "allowed")
    if rule.kind == "max" and claim.kind in {"allowed", "barred"}:
        if b < a:
            return None  # We don't know the minimum.
        return (b == a) == (claim.kind == "allowed")
    if rule.kind in {"allowed", "barred"} and claim.kind in {"allowed", "barred"}:
        return rule.kind == claim.kind if a == b else None
    if rule.kind == "only" and claim.kind == "universal":
        return False
    if rule.kind == "price" and claim.kind == "nonzero":
        return a[1] != 0
    if rule.kind == "nonzero" and claim.kind == "price":
        return False if b[1] == 0 else None
    if rule.kind != claim.kind:
        return None
    if rule.kind == "within":
        # A wider period needs explicit exclusion before we can refute it.
        return True if a[1] == b[1] and b[0] <= a[0] else None
    if rule.kind == "date":
        if a[:2] != b[:2]:
            return False
        if b[2] is None:
            return True
        return a[2] == b[2] if a[2] is not None else None
    if rule.kind == "price":
        if a[0] and b[0] and a[0] != b[0]:
            return None  # No exchange-rate assumptions.
        return a[1] == b[1]
    if rule.kind == "duration" and a != b:
        # Overlapping estimates may reflect different service levels.
        return False if a[1] < b[0] or b[1] < a[0] else None
    if rule.kind == "universal":
        return True if a == b else None
    return a == b
