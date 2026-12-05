---
id: RB-TAX-005
cause: TAX-005
title: Tax service authorisation expired
error_codes:
- SV-TAX-3021
---

# RB-TAX-005: Tax service authorisation expired

## RB-TAX-005#1 When this applies

No tax cards were updated, and every fetch fails at once with `SV-TAX-3021`. The authorisation the company gave Saldovik for fetching tax cards has expired and must be renewed by the company.

## RB-TAX-005#2 Check

1. Open **Settings › Tax card fetch** and check the authorisation's expiry date.
2. In the log, look for `fetch status=401`.
3. Confirm the failure covers all employees, not only some (partial failures point to RB-TAX-006).

## RB-TAX-005#3 Fix

1. The company admin renews the authorisation in the tax authority's service.
2. Fetch tax cards again in Saldovik.

## RB-TAX-005#4 Prevent or escalate

Remind the company admin of the expiry date; Saldovik shows a warning 30 days before.
