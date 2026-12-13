---
id: RB-BNK-003
cause: BNK-003
title: New hire without a bank account
error_codes:
- SV-BNK-1004
---

# RB-BNK-003: New hire without a bank account

## RB-BNK-003#1 When this applies

A new employee was not paid on pay day, the payment batch has one fewer payment than the run has employees, and `SV-BNK-1004` is shown. The employee was included in the payroll run before their bank account was entered, so Saldovik left their payment out of the batch.

## RB-BNK-003#2 Check

1. Open **Employees › Bank account** for the employee: the account field is empty.
2. Open **Payments › Batches** and confirm the employee is absent from the batch list.
3. In the log, look for `account=null`.

## RB-BNK-003#3 Fix

1. Have the authorised payroll admin collect and verify the employee's bank account through an approved secure channel and enter it in **Employees › Bank account**.
2. Confirm no manual or out-of-band payment has already been issued for the employee, then create a separate payment for their net pay from the approved run.

## RB-BNK-003#4 Prevent or escalate

Include entering the bank account in the onboarding checklist before a new hire's first pay run.
