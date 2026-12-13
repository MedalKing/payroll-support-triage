---
id: RB-ACL-005
cause: ACL-005
title: Substitute approval period ended
error_codes:
- SV-ACL-4001
---

# RB-ACL-005: Substitute approval period ended

## RB-ACL-005#1 When this applies

A substitute who could approve payroll recently can no longer approve and gets `SV-ACL-4001`. Their temporary approval delegation had an end date that has passed (for example because the usual approver's holiday was extended). If a permanent approver lost their role during a clean-up, see RB-ACL-001.

## RB-ACL-005#2 Check

1. Open **Settings › Users & roles › Substitutions** for the user and check the delegation's **Valid to** date: it is in the past.
2. Confirm whether the usual approver is still away.
3. In the log, look for `substitute_valid_to<`.

## RB-ACL-005#3 Fix

1. If the usual approver is still away, have the company admin extend the substitute's approval delegation end date in **Settings › Users & roles › Substitutions**, then have the substitute refresh and approve the pay run.
2. If the usual approver has returned, have them approve the pay run directly instead of extending the delegation.

## RB-ACL-005#4 Prevent or escalate

Set substitute delegation end dates with a short buffer past the expected return date, or update them whenever leave is extended.
