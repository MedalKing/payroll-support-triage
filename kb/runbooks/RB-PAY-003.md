---
id: RB-PAY-003
cause: PAY-003
title: Pay type calculation rule expired at year end
error_codes:
- SV-PAY-4005
---

# RB-PAY-003: Pay type calculation rule expired at year end

## RB-PAY-003#1 When this applies

The first run of the new year fails with `SV-PAY-4005` for employees who have a certain pay type. The same pay type worked in December. Each pay type's calculation rule has a validity period, and this one ended on 31 December.

## RB-PAY-003#2 Check

1. Note the pay type number from the error message.
2. Open **Settings › Pay types**, select the pay type and look at **Rule valid to**.
3. In the log, `rule_valid_to=` shows the end date that was hit.

## RB-PAY-003#3 Fix

1. Extend the rule's validity, or add a new rule version starting 1 January with the new year's values.
2. Recalculate the run. The error clears for every affected employee at once.

## RB-PAY-003#4 Prevent or escalate

At year end, check all rules with an end date before running January payroll. No escalation needed.
