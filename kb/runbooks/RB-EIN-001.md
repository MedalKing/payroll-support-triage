---
id: RB-EIN-001
cause: EIN-001
title: Supplier not in the supplier register
error_codes:
- SV-EIN-1022
---

# RB-EIN-001: Supplier not in the supplier register

## RB-EIN-001#1 When this applies

An incoming e-invoice is held in the inbox with `SV-EIN-1022` and does not reach the approval list. The supplier is new and has not been added to the supplier register yet. If the supplier already exists under the same name with an older business ID, see RB-EIN-003.

## RB-EIN-001#2 Check

1. Open **Invoices › Inbox** and note the supplier name and business ID on the held invoice.
2. Search **Suppliers** by both name and business ID: no matching supplier record exists.
3. In the log, look for `supplier_known=false`.

## RB-EIN-001#3 Fix

1. Verify the new supplier's details (business ID and bank account) against an official source or purchase order.
2. Create the supplier in **Suppliers** and reprocess the held invoice so it moves to the approval list.

## RB-EIN-001#4 Prevent or escalate

Add new suppliers to the supplier register when onboarding them, before their first invoice arrives.
