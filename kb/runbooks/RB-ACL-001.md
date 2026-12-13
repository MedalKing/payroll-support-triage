---
id: RB-ACL-001
cause: ACL-001
title: Approver role removed in a role clean-up
error_codes:
- SV-ACL-4001
---

# RB-ACL-001: Approver role removed in a role clean-up

## RB-ACL-001#1 When this applies

A user who normally approves payroll can open the run, but the Approve action is missing or fails with `SV-ACL-4001`. The company admin removed the approver role during a recent role clean-up. If the user is a temporary substitute whose delegated approval period expired, see RB-ACL-005.

## RB-ACL-001#2 Check

1. Open **Settings › Users & roles** for the user in the affected company and check their assigned roles: the payroll approver role is not listed.
2. Check the role audit log for a recent removal.
3. In the log, look for `role_removed=approver`.

## RB-ACL-001#3 Fix

1. Have the company admin reassign the payroll approver role to the user in **Settings › Users & roles**.
2. Ask the user to refresh or sign in again, then approve the pay run.

## RB-ACL-001#4 Prevent or escalate

Keep a list of active payroll approvers per company and check it before bulk role clean-ups.
