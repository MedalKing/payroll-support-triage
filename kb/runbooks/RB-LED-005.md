---
id: RB-LED-005
cause: LED-005
title: Pay type mapped to the wrong ledger account
error_codes: []
---

# RB-LED-005: Pay type mapped to the wrong ledger account

## RB-LED-005#1 When this applies

The accountant notices that a ledger account balance looks unexpectedly high or low after payroll, with no error shown anywhere. A pay type is mapped to a valid but wrong ledger account (for example a fringe benefit mapped to a cash salary account), so journals post cleanly to the wrong place.

## RB-LED-005#2 Check

1. Open the payroll journal lines for the unexpected account and trace which pay types posted to it.
2. Open **Settings › Pay types** for that pay type and compare its **Ledger account** with the chart of accounts, checking recent mapping changes.
3. In the log, look for `journal=payroll mapping_changed_by=`.

## RB-LED-005#3 Fix

1. Update the pay type's **Ledger account** in **Settings › Pay types** to the correct account confirmed by the accountant.
2. Have the accountant post a manual reclassification journal for the already-posted payroll periods.

## RB-LED-005#4 Prevent or escalate

Review ledger mappings with the accountant whenever pay types are added or edited. No engineering escalation is needed.
