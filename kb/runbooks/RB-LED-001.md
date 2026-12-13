---
id: RB-LED-001
cause: LED-001
title: New pay type has no ledger account
error_codes:
- SV-LED-4002
---

# RB-LED-001: New pay type has no ledger account

## RB-LED-001#1 When this applies

Payroll calculated and approved normally, but the payroll journal was not posted to the ledger and shows `SV-LED-4002`. A new pay type used in the run has no ledger account mapped to it.

## RB-LED-001#2 Check

1. Note the pay type named in the `SV-LED-4002` message.
2. Open **Settings › Pay types** for that pay type and check the **Ledger account** field: it is empty.
3. In the log, look for `journal=payroll account=null`.

## RB-LED-001#3 Fix

1. Confirm the correct ledger account with the accountant and enter it on the pay type in **Settings › Pay types**.
2. Rebuild and post the payroll journal for the affected run.

## RB-LED-001#4 Prevent or escalate

When creating a new pay type, set both its income type and its ledger account before using it in a payroll run.
