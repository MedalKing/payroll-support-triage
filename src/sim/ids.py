"""Synthetic identifiers in valid Finnish formats.

Every generator takes a :class:`random.Random` so output depends only on the seed.
Check digits are valid; the values are synthetic. Personal identity codes use the individual
numbers 900-999, the range kept for temporary codes and never issued as permanent ones, and
email addresses use the reserved ``.example`` top-level domain. IBANs and phone numbers are
random and not linked to anyone.
"""

from __future__ import annotations

import random
from datetime import date

_HETU_CHECK = "0123456789ABCDEFHJKLMNPRSTUVWXY"
_BUSINESS_ID_WEIGHTS = (7, 9, 10, 5, 8, 4, 2)


def hetu_check_char(digits9: str) -> str:
    """Check character for ``DDMMYY`` + three-digit individual number."""
    return _HETU_CHECK[int(digits9) % 31]


def hetu(rng: random.Random, born: date, female: bool) -> str:
    """Personal identity code with an individual number in the 900-999 test range."""
    if not 1900 <= born.year <= 2099:
        raise ValueError("birth year out of range")
    sign = "-" if born.year < 2000 else "A"
    individual = rng.randrange(900, 1000)
    if (individual % 2 == 0) != female:  # even = female, odd = male
        individual = individual + 1 if individual < 999 else individual - 1
    digits = f"{born:%d%m%y}{individual:03d}"
    return f"{born:%d%m%y}{sign}{individual:03d}{hetu_check_char(digits)}"


def hetu_is_valid(code: str) -> bool:
    if len(code) != 11 or code[6] not in "+-ABCDEFUVWXY":
        return False
    digits = code[:6] + code[7:10]
    return digits.isdigit() and code[10] == hetu_check_char(digits)


def _luhn_check_digit(digits: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch) * (2 if i % 2 == 0 else 1)
        total += d - 9 if d > 9 else d
    return str((10 - total % 10) % 10)


def _iban_check_digits(country: str, bban: str) -> str:
    rearranged = bban + country + "00"
    number = "".join(str(int(c, 36)) for c in rearranged)
    return f"{98 - int(number) % 97:02d}"


def iban(rng: random.Random) -> str:
    """Finnish IBAN: valid national (Luhn) and IBAN (mod 97) check digits."""
    body = "".join(str(rng.randrange(10)) for _ in range(13))
    bban = body + _luhn_check_digit(body)
    return f"FI{_iban_check_digits('FI', bban)}{bban}"


def iban_is_valid(value: str) -> bool:
    value = value.replace(" ", "")
    if len(value) != 18 or not value.startswith("FI") or not value[2:].isdigit():
        return False
    rearranged = value[4:] + value[:4]
    return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1


def business_id(rng: random.Random) -> str:
    """Finnish business ID ``NNNNNNN-C``; draws again when no check digit exists."""
    while True:
        digits = f"{rng.randrange(10**6, 10**7):07d}"
        remainder = sum(int(d) * w for d, w in zip(digits, _BUSINESS_ID_WEIGHTS, strict=True)) % 11
        if remainder == 1:
            continue
        return f"{digits}-{0 if remainder == 0 else 11 - remainder}"


def business_id_is_valid(value: str) -> bool:
    if len(value) != 9 or value[7] != "-" or not (value[:7] + value[8]).isdigit():
        return False
    remainder = sum(int(d) * w for d, w in zip(value[:7], _BUSINESS_ID_WEIGHTS, strict=True)) % 11
    return remainder != 1 and int(value[8]) == (0 if remainder == 0 else 11 - remainder)


def phone(rng: random.Random) -> str:
    return f"+358 {rng.choice(('40', '44', '45', '50'))} {rng.randrange(1000000, 10000000)}"
