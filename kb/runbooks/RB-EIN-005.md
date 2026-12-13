---
id: RB-EIN-005
cause: EIN-005
title: Line VAT rounded differently from the total
error_codes:
- SV-EIN-1030
---

# RB-EIN-005: Line VAT rounded differently from the total

## RB-EIN-005#1 When this applies

An incoming e-invoice is held for review with `SV-EIN-1030` showing a difference of only a few cents between the sum of the lines and the invoice total. The supplier's billing software rounds VAT per line while the total is rounded once across the whole invoice.

## RB-EIN-005#2 Check

1. Open the held invoice in **Invoices › Inbox** and compare the line sum with the invoice total: the difference is small (under 0.05) and the invoice has multiple lines.
2. Check the invoice PDF or image to confirm the total matches what the supplier billed.
3. In the log, look for `diff_abs<0.05`.

## RB-EIN-005#3 Fix

1. If the difference is solely VAT rounding and the total matches the supplier's invoice, add a small rounding adjustment line (or accept the rounding variance per the accountant's instructions) so the lines match the total.
2. Release the invoice to the approval workflow.

## RB-EIN-005#4 Prevent or escalate

If the difference is larger than a few cents or does not match the invoice image, do not adjust it—contact the supplier for a corrected invoice.
