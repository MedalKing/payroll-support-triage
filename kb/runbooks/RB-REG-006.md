---
id: RB-REG-006
cause: REG-006
title: Report sent twice after the run was reopened
error_codes:
- SV-REG-3019
---

# RB-REG-006: Report sent twice after the run was reopened

## RB-REG-006#1 When this applies

The register rejects reports with `SV-REG-3019`, although the originals were accepted. The run was reopened and approved again without changes, and the reports were sent a second time with the same payment IDs.

## RB-REG-006#2 Check

1. Check the run history: two approvals.
2. Confirm the originals are **Accepted**.
3. In the log, look for `approvals=2`.

## RB-REG-006#3 Fix

1. Nothing needs to be resent: the accepted originals are correct.
2. Mark the rejected duplicates as **Not needed** in **Reporting › Earnings reports** to clear the warning.

## RB-REG-006#4 Prevent or escalate

If the run was reopened to change something, send corrections instead of new reports.
