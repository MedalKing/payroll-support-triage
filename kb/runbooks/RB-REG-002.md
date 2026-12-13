---
id: RB-REG-002
cause: REG-002
title: Correction sent before the original report was accepted
error_codes:
- SV-REG-2042
---

# RB-REG-002: Correction sent before the original report was accepted

## RB-REG-002#1 When this applies

A correction stays unsent with `SV-REG-2042`, and the original report is still **Sent**, not **Accepted**. Saldovik does not send a correction to a report the register has not accepted yet.

## RB-REG-002#2 Check

1. Open the original report and check its status and send time.
2. In the log, look for `original_status=SENT action=correct`.

## RB-REG-002#3 Fix

1. Wait for the register's answer to the original. Most answers arrive within hours.
2. When the original is **Accepted**, send the correction again.
3. If the original is **Rejected**, fix and resend it instead of sending a correction.

## RB-REG-002#4 Prevent or escalate

If the original has been in **Sent** for more than a day, check the register's acknowledgement status first. If reports are instead backing up in **Queued** state without leaving Saldovik, check the delivery queue (RB-REG-005).
