---
id: RB-LED-004
cause: LED-004
title: Cost centre split leaves a rounding difference
error_codes:
- SV-LED-1019
---

# RB-LED-004: Cost centre split leaves a rounding difference

## RB-LED-004#1 When this applies

Posting a payroll journal fails with `SV-LED-1019` showing a small imbalance of one or two cents. An employee's salary is split by percentage across a three-way cost centre split, and per-line cent rounding leaves the split lines slightly off from the total.

## RB-LED-004#2 Check

1. Open the unposted journal and verify the debit-credit difference is one or two cents.
2. Check **Employees › Cost centres** for employees in the run who have a three-way percentage split (for example 33.33% / 33.33% / 33.34%).
3. In the log, look for `split_parts=3`.

## RB-LED-004#3 Fix

1. Confirm with the accountant which cost centre or rounding account should absorb the one- or two-cent difference.
2. Adjust the rounding line on the journal so debits and credits balance, then post the journal.

## RB-LED-004#4 Prevent or escalate

If the same three-way split causes an imbalance every month, report the rounding behaviour to Saldovik engineering with the journal ID and split percentages.
