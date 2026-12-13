---
id: RB-REG-003
cause: REG-003
title: Reversed run reported with the old payment date
error_codes:
- SV-REG-3008
---

# RB-REG-003: Reversed run reported with the old payment date

## RB-REG-003#1 When this applies

The register rejects reports right after a run was reversed, with `SV-REG-3008`. The run was recalculated with a new payment date, but the reports kept the old period.

## RB-REG-003#2 Check

1. Check the run history for a reversal.
2. Compare the run's payment date with the period in the rejected report.
3. In the log, look for `run_reversed=true`.

## RB-REG-003#3 Fix

1. Rebuild the reports from the reversed run so they take its new payment date.
2. Send them again.

## RB-REG-003#4 Prevent or escalate

After any reversal, rebuild the reports before sending. If rebuilt reports still keep the old period, escalate: it is a bug.
