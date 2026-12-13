---
id: RB-LED-002
cause: LED-002
title: Old VAT code used after a rate change
error_codes:
- SV-LED-4008
---

# RB-LED-002: Old VAT code used after a rate change

## RB-LED-002#1 When this applies

Posting an invoice dated on or after a statutory VAT rate change fails with `SV-LED-4008`, even though earlier invoices from the same supplier posted cleanly. The invoice line or supplier default still maps to the retired VAT code whose validity period has ended.

## RB-LED-002#2 Check

1. Note the VAT code and invoice date in the `SV-LED-4008` message.
2. Open **Settings › Ledger › VAT codes** and confirm that the code's **Valid to** date is earlier than the invoice date.
3. In the log, look for `vat_code_valid_to<`.

## RB-LED-002#3 Fix

1. Update the VAT code on the affected invoice lines to the replacement code valid for the invoice date (confirming the rate matches the supplier's invoice).
2. Update any supplier or product default templates that still point to the retired VAT code.
3. Post the invoice journal again.

## RB-LED-002#4 Prevent or escalate

Before a scheduled VAT rate change takes effect, review supplier and posting templates and switch defaults to the new VAT codes.
