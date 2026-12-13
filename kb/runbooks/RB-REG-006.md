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
2. Confirm the originals are **Accepted** and compare their payment IDs and reported amounts with the reopened run to verify nothing changed.
3. In the log, look for `approvals=2`.

## RB-REG-006#3 Fix

1. If the payment IDs and reported figures match the accepted originals, nothing needs to be resent: mark the rejected duplicates as **Not needed** in **Reporting › Earnings reports** to clear the warning.
2. If anything changed after the run was reopened, send correction reports for the changed records instead of dismissing them.

## RB-REG-006#4 Prevent or escalate

If the run was reopened to change something, send corrections instead of new reports.
