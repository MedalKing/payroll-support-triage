---
id: RB-TAX-002
cause: TAX-002
title: Personal ID differs between HR record and tax card
error_codes:
- SV-TAX-1007
- SV-TAX-1012
---

# RB-TAX-002: Personal ID differs between HR record and tax card

## RB-TAX-002#1 When this applies

The default withholding rate is used although the employee says a card was issued, with `SV-TAX-1007` and an unmatched row (sometimes `SV-TAX-1012`) in the import report. The personal ID in the HR record differs from the one on the tax card, so the row cannot be matched. If the employee is missing from the file altogether, see RB-TAX-001.

## RB-TAX-002#2 Check

1. Open the tax card import report and find the unmatched row.
2. Compare its personal ID with the employee's HR record character by character.
3. In the log, look for `match=none id_source=hr`.

## RB-TAX-002#3 Fix

1. Correct the personal ID in the HR record (with the employee's confirmation).
2. Import the tax cards again; the card now matches. Recalculate the run if it is not approved yet.

## RB-TAX-002#4 Prevent or escalate

Personal IDs should be checked against an official document when an employee is added.
