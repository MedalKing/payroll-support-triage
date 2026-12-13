---
id: RB-PAY-001
cause: PAY-001
title: Pay rows edited after the run was approved
error_codes:
- SV-PAY-2104
---

# RB-PAY-001: Pay rows edited after the run was approved

## RB-PAY-001#1 When this applies

The payroll admin cannot save a pay row and sees `SV-PAY-2104`, and the run's status is **Approved**. Approval locks the run on purpose. If the status is still **Draft**, this is not the cause: see RB-PAY-002.

## RB-PAY-001#2 Check

1. Open **Payroll › Runs** and check the run's status and approval time.
2. In the log, find the failed edit: `action=edit_row status=APPROVED`.
3. Check whether the bank batch or earnings reports for the run were already sent.

## RB-PAY-001#3 Fix

1. If nothing has been sent, the approver unlocks the run (**Unlock run**), the admin makes the change, and the run is approved again.
2. If the batch or reports were already sent, do not unlock. Make the change as a correction in the next run, or as an extra run for this period.

## RB-PAY-001#4 Prevent or escalate

Remind the customer that approval is the last step before payments. Changes after approval belong in a correction run. No escalation needed.
