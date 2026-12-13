---
id: RB-BNK-002
cause: BNK-002
title: Bank account entered with stray characters
error_codes:
- SV-BNK-1009
- SV-BNK-3012
---

# RB-BNK-002: Bank account entered with stray characters

## RB-BNK-002#1 When this applies

A bank account looks right on screen, but saving fails the format check (`SV-BNK-1009`), or, after an HR import, the bank rejects the payment (`SV-BNK-3012`). The account was pasted with a space, a lowercase letter or a hidden character. The UI catches this, but the HR import skips the check. If the account is valid but closed, see RB-BNK-001.

## RB-BNK-002#2 Check

1. Inspect the stored value in **Employees › Bank account** or the HR import preview (checking character length and any leading/trailing spaces or non-ASCII characters) rather than copying banking details into an external editor.
2. In the log, look for `account_source=hr_import`.

## RB-BNK-002#3 Fix

1. Retype the account by hand in **Employees › Bank account**.
2. If the bank already rejected the payment, pay it again (**Pay rejected again**).

## RB-BNK-002#4 Prevent or escalate

Report it to engineering as a bug if the HR import keeps letting bad accounts through. The customer can clean the source data meanwhile.
