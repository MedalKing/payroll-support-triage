---
id: RB-REG-005
cause: REG-005
title: Delivery queue stalled after certificate renewal
error_codes:
- SV-REG-5020
---

# RB-REG-005: Delivery queue stalled after certificate renewal

## RB-REG-005#1 When this applies

Reports stay **Queued** for hours, and several customers report the same thing on the same day, with `SV-REG-5020`. The delivery worker cannot connect to the register. This is a platform problem.

## RB-REG-005#2 Check

1. Check how many customers have queued reports right now.
2. In the log, look for `worker=delivery tls=handshake_failed`.
3. Check whether the connection certificate was renewed recently.

## RB-REG-005#3 Fix

1. Escalate to engineering at once with the correlation IDs. Engineering restarts the delivery worker so it loads the current certificate.
2. Tell affected customers that the reports are queued, not lost, and will be sent automatically.

## RB-REG-005#4 Prevent or escalate

Engineering issue. After the fix, confirm the queue empties and no reports were sent twice.
