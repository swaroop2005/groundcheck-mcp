"""Lightweight English clause boundaries. Spans always point into the input."""
import re

from .documents import sentences
from .rules import SCOPED, plain

JOIN = re.compile(r",?\s+(?:and|but|yet)\s+", re.I)
VERB = (r"(?:is|are|will|can|cannot|may|must|has|have|receives?|includes?|"
        r"costs?|closes?|opens?|requires?|takes?|gets?|offers?|starts?|ends?)")
SUBJECT = re.compile(rf"((?:[\w’-]+ ){{1,5}}?)({VERB})\b", re.I)
PREDICATE = re.compile(rf"{VERB}\b", re.I)
MODALS = {"can", "cannot", "must", "may", "will"}
SCOPE = re.compile(
    r"\b(only|if|unless|except|for|students|employees|finalists|shortlisted|members|"
    r"eligible|residents|international|domestic|premium|under|over)\b", re.I
)
EXCEPTION = re.compile(
    r"^(?:except|unless|however|excludes?|excluding|only|but|provided|subject to|"
    r"not (?:valid|available|applicable)|restrictions apply|terms and conditions apply|"
    r"(?:offer )?(?:limited|restricted) to|for (?:[\w-]+ ){0,3}(?:members|subscribers)|"
    r"(?:this|it|these|that) (?:(?:policy|rule|offer|benefit) )?"
    r"(?:does not|excludes|only|applies|apply|requires|is only|is limited|is restricted)|"
    r"(?:a |an )?exception)\b", re.I
)
QUALIFIER = re.compile(
    r"^(?:(?:this|the|these) (?:offer|rules?|benefits?|section|policy) .*\b"
    r"(?:appl(?:y|ies)|only|limited to|restricted to)|(?:for )?[\w -]+ only[.!]?$)", re.I
)


def clauses(text):
    """Split independent assertions and simple shared subjects, e.g. 'X is ... and costs ...'."""
    if SCOPED.search(text) or re.search(r"\b(both|neither|nor)\b", text, re.I):
        yield 0, len(text), text
        return

    start, prefix = 0, ""
    for match in JOIN.finditer(text):
        left = prefix + text[start:match.start()]
        right = text[match.end():]
        subject = SUBJECT.match(left)
        if not subject or re.search(r"\bbetween \w+$", left, re.I):
            continue
        if PREDICATE.match(right):
            # "You may cancel and get a refund" cannot promise "you get a refund".
            if subject[2].casefold() in MODALS:
                continue
            carry = subject[1]
        elif SUBJECT.match(right):
            carry = ""
        else:
            continue
        yield start, match.start(), left
        start, prefix = match.end(), carry
    yield start, len(text), prefix + text[start:]


def claims(answer):
    """Retain the original span and the reading used for comparison."""
    for a, b, _ in sentences(answer, answer=True):
        text = answer[a:b]
        if text.endswith("?") or plain(text) in {"", "thanks", "thank you", "hello", "hi"}:
            continue
        for start, end, reading in clauses(text):
            yield a + start, a + end, reading


def restrictions(rows, source):
    """Map potentially scoped statements to adjacent context needed for review."""
    scoped = {}
    lead = None
    for i, row in enumerate(rows):
        previous = rows[i-1] if i else None
        if previous is None or previous["section"] != row["section"]:
            lead = None
        else:
            gap = source[previous["end"]:row["start"]]
            if re.search(r"\n\s*\n", gap):
                lead = None
            elif previous["quote"].endswith(":") or QUALIFIER.match(previous["quote"]):
                lead = previous
            if EXCEPTION.match(row["quote"]) or QUALIFIER.match(row["quote"]):
                scoped.setdefault(previous["id"], []).append(row)
        if SCOPE.search(row["section"]):
            scoped.setdefault(row["id"], [])
        if lead:
            scoped.setdefault(row["id"], []).append(lead)
    return scoped
