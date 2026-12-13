---
id: RB-LED-003
cause: LED-003
title: Late invoice approval into a closed period
error_codes:
- SV-LED-2014
---

# RB-LED-003: Late invoice approval into a closed period

## RB-LED-003#1 When this applies

An approved invoice is missing from the ledger and posting fails with `SV-LED-2014`. The invoice's posting date falls in an accounting period that the accountant has already closed.

## RB-LED-003#2 Check

1. Note the period named in `SV-LED-2014` and check its status in **Ledger › Periods**: **Closed**.
2. Compare the invoice's posting date and approval timestamp with when the period was closed.
3. In the log, look for `period_status=CLOSED`.

## RB-LED-003#3 Fix

1. Ask the accountant how to handle the late invoice: either change the posting date to the first open period, or temporarily reopen the closed period if reporting allows it.
2. Once the accountant updates the posting date or reopens the period, post the journal again (and re-close the period if it was reopened).

## RB-LED-003#4 Prevent or escalate

Check for unapproved invoices dated in the closing month before closing the accounting period.
