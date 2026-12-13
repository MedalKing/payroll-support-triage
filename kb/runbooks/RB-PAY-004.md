---
id: RB-PAY-004
cause: PAY-004
title: Absences imported from time tracking left unconfirmed
error_codes:
- SV-PAY-2110
---

# RB-PAY-004: Absences imported from time tracking left unconfirmed

## RB-PAY-004#1 When this applies

Approving the run fails with `SV-PAY-2110` and a count of employees with unconfirmed absences. Absences from the time-tracking integration arrive as proposals and must be confirmed before approval.

## RB-PAY-004#2 Check

1. Open **Payroll › Absences** and filter by status **Proposed** for the pay period.
2. Compare the number of distinct employees with proposed absences against the count in the error message (one employee may have several proposed absences).
3. If proposals appeared after an integration update, note the integration version.

## RB-PAY-004#3 Fix

1. The payroll admin reviews and confirms (or rejects) each proposed absence.
2. Approve the run again.

## RB-PAY-004#4 Prevent or escalate

If every absence suddenly arrives unconfirmed after an integration update, the integration's confirmation setting may have been reset: check **Settings › Integrations** and switch auto-confirm back on if the customer used it.
