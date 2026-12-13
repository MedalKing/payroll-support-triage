---
id: RB-EIN-003
cause: EIN-003
title: Supplier's business ID changed after a merger
error_codes:
- SV-EIN-1022
---

# RB-EIN-003: Supplier's business ID changed after a merger

## RB-EIN-003#1 When this applies

Invoices from a long-time supplier are suddenly held with `SV-EIN-1022` even though the supplier name is familiar. The supplier merged into another legal entity and now invoices under a new business ID that does not match the existing supplier record. If the supplier is completely new, see RB-EIN-001.

## RB-EIN-003#2 Check

1. Open the held invoice in **Invoices › Inbox** and note its supplier name and business ID.
2. Search **Suppliers** by name: an existing record matches the name, but with a different business ID.
3. In the log, look for `supplier_name_match=true id_match=false`.

## RB-EIN-003#3 Fix

1. Confirm the merger and new business ID against the public company register or official merger notice.
2. If the supplier's bank account also changed, verify the new banking details independently through an established supplier contact before updating payment information.
3. Create a new supplier record for the post-merger legal entity (or update the record according to the customer's accounting policy, keeping historical invoices tied to the old entity), then reprocess the held invoice so it enters the approval workflow.

## RB-EIN-003#4 Prevent or escalate

Record supplier merger notices in **Suppliers** as soon as the effective date is known.
