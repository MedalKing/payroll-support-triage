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

The default withholding rate is used although the employee says a card was issued, with `SV-TAX-1007` and an unmatched row (or `SV-TAX-1012` when the imported file row has an unrecognised personal ID format) in the import report. The personal ID in the HR record does not match the one in the tax card file, so the row cannot be linked. If the employee is missing from the file altogether, see RB-TAX-001.

## RB-TAX-002#2 Check

1. Open the tax card import report and find the unmatched or rejected row.
2. Check whether the imported row's personal ID is malformed (`SV-TAX-1012`) or differs character by character from the employee's HR record.
3. Verify which source holds the correct personal ID (using official documentation or the employee's confirmation).
4. In the log, look for `match=none id_source=hr`.

## RB-TAX-002#3 Fix

1. Correct the erroneous source: update the personal ID in the HR record if HR is wrong, or obtain a corrected tax card file if the imported row is malformed or wrong.
2. Import the tax cards again; the card now matches. Recalculate the run if it is not approved yet.

## RB-TAX-002#4 Prevent or escalate

Personal IDs should be checked against an official document when an employee is added.
