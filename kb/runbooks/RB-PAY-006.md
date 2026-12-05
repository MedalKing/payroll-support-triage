---
id: RB-PAY-006
cause: PAY-006
title: Calculation job stopped on a large company
error_codes:
- SV-PAY-5013
---

# RB-PAY-006: Calculation job stopped on a large company

## RB-PAY-006#1 When this applies

The run stays in **Calculating**, or stops with `SV-PAY-5013` after only part of the employees. A retry stops at roughly the same count. This happens on companies with many employees and is a platform problem, not a customer error.

## RB-PAY-006#2 Check

1. Note the run ID, the employee count and where the calculation stopped (from the message).
2. In the log, look for `job=calculate exit=OOM`.
3. Check whether other large companies report the same today.

## RB-PAY-006#3 Fix

1. Do not ask the customer to retry more than once.
2. Escalate to engineering with the run ID, company ID and correlation ID. Engineering can rerun the job with more memory.
3. If pay day is close, tell the customer the expected time for a fix and offer a manual payment fallback.

## RB-PAY-006#4 Prevent or escalate

Engineering issue. Track it until the run is calculated, then confirm with the customer.
