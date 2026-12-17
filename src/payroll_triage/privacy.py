"""Pattern masking for simulator data. This is not a general anonymizer."""

import re

from sim.world import FIRST_NAMES_F, FIRST_NAMES_M, LAST_NAMES

_NAMES = "|".join((*FIRST_NAMES_F, *FIRST_NAMES_M, *LAST_NAMES))
# Simulator report IDs have an impossible birth month (27) in DDMMYY.
REPORT_ID = re.compile(r"\bER-2027(?:0[1-9]|1[0-2])-[0-9]{4}\b")
_PATTERNS = [
    (re.compile(pattern, re.I), tag)
    for pattern, tag in [
        (r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.\w+", "EMAIL"),
        (r"(?<!\w)\d{6}[+\-ABCDEFUVWXY]\d{3}[A-Z0-9](?!\w)", "HETU"),
        (r"\bFI(?:[ \t-]?\d){16}\b", "IBAN"),
        (r"(?<![\w-])(?:\+358|00358|0)[ ()-]*[1-9](?:[ ()-]*\d){6,10}(?!\d)", "PHONE"),
        (rf"\b(?:{_NAMES})\b", "NAME"),
    ]
]


def redact(text: str) -> str:
    # A JSON-escaped newline ends in a word character and can hide a boundary.
    parts = re.split(r"(\\[nrt])", text)
    for i in range(0, len(parts), 2):
        parts[i] = _mask(parts[i])
    return "".join(parts)


def _mask(text):
    for pattern, tag in _PATTERNS:
        if tag == "HETU":
            reports = {m.start() + len("ER-") for m in REPORT_ID.finditer(text)}
            text = pattern.sub(
                lambda m, reports=reports: m[0] if m.start() in reports else "[HETU]", text
            )
        else:
            text = pattern.sub(f"[{tag}]", text)
    return text
