---
id: RB-PAY-002
cause: PAY-002
title: Background export locked the run mid-edit
error_codes:
- SV-PAY-2104
---

# RB-PAY-002: Background export locked the run mid-edit

## RB-PAY-002#1 When this applies

The admin gets `SV-PAY-2104` while the run is still **Draft**, and nobody approved it. A scheduled export locks the run while it reads it. The lock clears by itself when the export ends, usually within minutes. If the run is **Approved**, see RB-PAY-001 instead.

## RB-PAY-002#2 Check

1. Confirm the run status is **Draft**.
2. In the log, look for `lock_holder=export-job` next to the error.
3. Check **Settings › Integrations › Scheduled exports** for an export running at that time.

## RB-PAY-002#3 Fix

1. Wait for the export to finish (a few minutes), then save again. No data is lost.
2. If the lock stays for more than 30 minutes, the export job is stuck: escalate with the run ID and correlation ID.

## RB-PAY-002#4 Prevent or escalate

Suggest moving the scheduled export outside payroll working hours, for example to the night.
