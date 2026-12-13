---
id: RB-TAX-006
cause: TAX-006
title: Tax card fetch timed out during peak load
error_codes:
- SV-TAX-5002
---

# RB-TAX-006: Tax card fetch timed out during peak load

## RB-TAX-006#1 When this applies

Some employees' tax cards were updated and others were not, with `SV-TAX-5002`. Usually in the first days of January, when many companies fetch at once and the tax service answers slowly. If every employee fails, see RB-TAX-005.

## RB-TAX-006#2 Check

1. Check the fetch result: a mix of updated and not updated employees.
2. In the log, look for `fetch timeout_s=`.
3. Check the date: early January makes this cause likely.

## RB-TAX-006#3 Fix

1. Fetch again later, outside peak hours. Only the missing employees are fetched.
2. If it keeps timing out for a day, escalate with the company ID and correlation ID.

## RB-TAX-006#4 Prevent or escalate

Advise fetching cards in December for the new year when the service allows it.
