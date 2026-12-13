"""Pattern masking for simulator data. This is not a general anonymizer."""

import re

from sim.world import FIRST_NAMES_F, FIRST_NAMES_M, LAST_NAMES

_NAMES = "|".join((*FIRST_NAMES_F, *FIRST_NAMES_M, *LAST_NAMES))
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
        text = pattern.sub(f"[{tag}]", text)
    return text
