---
id: RB-BNK-006
cause: BNK-006
title: Paying account missing after the company changed banks
error_codes:
- SV-BNK-4011
---

# RB-BNK-006: Paying account missing after the company changed banks

## RB-BNK-006#1 When this applies

Creating the salary payment batch fails immediately with `SV-BNK-4011`. The company removed its old bank account after switching banks, without setting the new account as the salary paying account.

## RB-BNK-006#2 Check

1. Open **Settings › Company › Bank accounts** and check which account is marked as the paying account for salaries: none is selected.
2. Confirm with the company admin whether the bank connection for the new account is active.
3. In the log, look for `debtor_account=null`.

## RB-BNK-006#3 Fix

1. Add the new company bank account in **Settings › Company › Bank accounts** if it is not listed yet, and set it as the salary paying account.
2. Generate and send the payment batch again.

## RB-BNK-006#4 Prevent or escalate

When changing banks, add and verify the new paying account before removing the old one.
