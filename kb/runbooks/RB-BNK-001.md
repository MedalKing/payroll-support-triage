---
id: RB-BNK-001
cause: BNK-001
title: Employee's bank account closed
error_codes:
- SV-BNK-3012
---

# RB-BNK-001: Employee's bank account closed

## RB-BNK-001#1 When this applies

One employee was not paid while the rest were, and the bank status shows a partial rejection with `SV-BNK-3012`. The employee's account passed the format check but is closed. If the account came in through an HR import, also check RB-BNK-002.

## RB-BNK-001#2 Check

1. Open **Payments › Batches** and find the rejected payment.
2. In the log, look for `status=REJECTED rejected=`.
3. Ask the employee whether they have closed or changed their account.

## RB-BNK-001#3 Fix

1. Update the employee's bank account with the new one.
2. Pay the rejected amount as a separate payment (**Pay rejected again**).

## RB-BNK-001#4 Prevent or escalate

Ask employees to report bank account changes to HR before pay day.
