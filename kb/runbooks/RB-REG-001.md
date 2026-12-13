---
id: RB-REG-001
cause: REG-001
title: New pay type has no income type
error_codes:
- SV-REG-1031
---

# RB-REG-001: New pay type has no income type

## RB-REG-001#1 When this applies

Earnings reports stay **Not sent** after payroll, with `SV-REG-1031`. Only employees who got a recently created pay type are affected. Every pay type needs an income type for the report, and the new one has none.

## RB-REG-001#2 Check

1. Note the pay type number in the error.
2. Open **Settings › Pay types** and check its **Income type**: empty.
3. In the log, look for `income_type=null`.

## RB-REG-001#3 Fix

1. Choose the right income type for the pay type. If unsure, the customer's accountant decides.
2. Rebuild and send the affected reports from **Reporting › Earnings reports**.

## RB-REG-001#4 Prevent or escalate

Make income type a required step when creating a pay type. Reports have a deadline, so act the same day.
