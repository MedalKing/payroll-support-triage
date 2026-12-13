---
id: RB-EIN-002
cause: EIN-002
title: Supplier sent the same invoice twice
error_codes:
- SV-EIN-2009
---

# RB-EIN-002: Supplier sent the same invoice twice

## RB-EIN-002#1 When this applies

An incoming e-invoice is placed on hold with `SV-EIN-2009`. Saldovik found an existing invoice from the same supplier with the same invoice number, so it holds the new copy to prevent a duplicate payment.

## RB-EIN-002#2 Check

1. Open the held invoice and the referenced earlier invoice side by side.
2. Compare the invoice number, issue date, total amount and line items to confirm it is truly a duplicate and not a revised invoice or a supplier numbering error.
3. In the log, look for `duplicate_of=`.

## RB-EIN-002#3 Fix

1. If the two invoices are identical, reject or archive the held duplicate so it is not approved or paid twice.
2. If the held invoice differs in amount or content, contact the supplier to clarify whether they issued a corrected invoice or reused an invoice number by mistake.

## RB-EIN-002#4 Prevent or escalate

Ask suppliers not to re-send already transmitted e-invoices when sending payment reminders.
