---
id: RB-BNK-005
cause: BNK-005
title: Batch resent after a timeout
error_codes:
- SV-BNK-3027
---

# RB-BNK-005: Batch resent after a timeout

## RB-BNK-005#1 When this applies

After a timeout while sending a payment batch, the payroll admin sent the batch again and the bank rejected the second copy with `SV-BNK-3027`. The bank had already received the first file with the same message ID, so it blocked the duplicate.

## RB-BNK-005#2 Check

1. Open **Payments › Batches** and check whether an earlier transmission with the same message ID exists and what status the bank returned for it.
2. Confirm the earlier batch's status in Saldovik or in the company's online banking portal so you know whether the original payment file was accepted.
3. In the log, look for `resend=true`.

## RB-BNK-005#3 Fix

1. Once you confirm the original batch was accepted by the bank, reassure the admin that employees are paid only once and nothing needs to be sent again.
2. Leave the rejected duplicate copy dismissed; do not create a new batch with a fresh message ID while the original is accepted or processing.

## RB-BNK-005#4 Prevent or escalate

After a send timeout, wait a few minutes and check the batch status with the bank before resending. If the original batch never appears at the bank, escalate to Saldovik engineering with the message ID and timestamp.
