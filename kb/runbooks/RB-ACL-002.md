---
id: RB-ACL-002
cause: ACL-002
title: Accounting firm's access to the client company expired
error_codes:
- SV-ACL-4006
---

# RB-ACL-002: Accounting firm's access to the client company expired

## RB-ACL-002#1 When this applies

An accountant cannot open one specific client company and gets `SV-ACL-4006`, while other client companies work normally. The client granted the accounting firm time-limited access whose end date has passed.

## RB-ACL-002#2 Check

1. Open **Settings › Company › External access** (or check the company access grant) and inspect the **Valid to** date for the accounting firm: it is in the past.
2. Confirm other accountants from the same firm are also locked out of that single client company.
3. In the log, look for `access_valid_to<`.

## RB-ACL-002#3 Fix

1. Ask the client's company admin to renew or extend the accounting firm's access grant in **Settings › Company › External access**.
2. Once renewed, the accountant signs in again and opens the client company.

## RB-ACL-002#4 Prevent or escalate

Track end dates on time-limited client access grants and request renewal before expiry.
