---
id: RB-EIN-006
cause: EIN-006
title: Invoice sent without a buyer reference
error_codes:
- SV-EIN-1016
---

# RB-EIN-006: Invoice sent without a buyer reference

## RB-EIN-006#1 When this applies

An invoice from one supplier is stuck in the shared inbox with `SV-EIN-1016`. The customer group receives e-invoices for several companies at one address and routes them by buyer reference, but this supplier omitted the reference.

## RB-EIN-006#2 Check

1. Open **Invoices › Shared inbox** and check the buyer reference field on the held invoice: it is empty.
2. Verify which group company owns the invoice against an authoritative purchase order, contract or buyer record—do not guess from ambiguous clues alone.
3. In the log, look for `buyer_ref=null`.

## RB-EIN-006#3 Fix

1. Once ownership is confirmed against an authoritative record, route the invoice manually to that group company; if ownership remains unclear, keep the invoice on hold and ask the supplier or internal buyer to confirm before routing.
2. Contact the supplier and provide the required buyer reference format for future invoices.

## RB-EIN-006#4 Prevent or escalate

Include the required buyer reference on purchase orders and supplier onboarding instructions for group companies sharing an e-invoice address.
