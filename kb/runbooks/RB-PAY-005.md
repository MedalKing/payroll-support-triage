---
id: RB-PAY-005
cause: PAY-005
title: Hourly pay rows imported without a quantity
error_codes:
- SV-PAY-1021
---

# RB-PAY-005: Hourly pay rows imported without a quantity

## RB-PAY-005#1 When this applies

After an hours import, some employees are missing hourly pay, and the import report shows `SV-PAY-1021`. Hourly pay types need a quantity, and those rows had an empty hours column.

## RB-PAY-005#2 Check

1. Open the import report for the file and list the rows with `SV-PAY-1021`.
2. In the log, look for `import=hours qty=null`.
3. Ask the customer for the source rows: often a shift with no end time in the time-tracking system.

## RB-PAY-005#3 Fix

1. Fix the hours in the source system and import the corrected rows again, or
2. enter the hours by hand on the affected pay rows, then recalculate.

## RB-PAY-005#4 Prevent or escalate

Advise the customer to close all open shifts before exporting hours. No escalation needed.
