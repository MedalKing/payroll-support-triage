---
id: RB-REG-004
cause: REG-004
title: Accounting firm not authorised to report for the client
error_codes:
- SV-REG-3015
---

# RB-REG-004: Accounting firm not authorised to report for the client

## RB-REG-004#1 When this applies

All earnings reports for one client company are rejected, with `SV-REG-3015`, while the accounting firm's other clients are fine. The client's authorisation for the accounting firm to report on its behalf has lapsed or was never given.

## RB-REG-004#2 Check

1. Confirm only one client company is affected.
2. In the log, look for `sender_role=accounting_firm`.
3. Ask the client when they last authorised the accounting firm.

## RB-REG-004#3 Fix

1. The client company authorises the accounting firm in the register's own service.
2. Send the rejected reports again from Saldovik.

## RB-REG-004#4 Prevent or escalate

Authorisations are given outside Saldovik, so this is fixed by the client. No escalation.
