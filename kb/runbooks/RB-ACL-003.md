---
id: RB-ACL-003
cause: ACL-003
title: Preparer tries to approve their own run
error_codes:
- SV-ACL-2011
---

# RB-ACL-003: Preparer tries to approve their own run

## RB-ACL-003#1 When this applies

Approving a pay run fails with `SV-ACL-2011` for the user who prepared the run (often when the usual approver is on holiday). The company has the four-eyes rule enabled, which blocks the preparer from approving their own payroll run.

## RB-ACL-003#2 Check

1. Open the pay run history and compare the **Prepared by** user with the user attempting to approve: they are the same person.
2. Check **Settings › Company › Payroll controls**: four-eyes approval is enabled.
3. In the log, look for `four_eyes=true preparer=approver`.

## RB-ACL-003#3 Fix

1. Have another authorised approver (or a designated substitute) review and approve the pay run.
2. Do not disable the four-eyes rule to bypass the check; if no other authorised approver is available, escalate to the company admin to assign an independent substitute.

## RB-ACL-003#4 Prevent or escalate

Assign a backup approver before the usual approver goes on holiday.
