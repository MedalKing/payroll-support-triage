---
id: RB-BNK-004
cause: BNK-004
title: Pay date falls on a bank holiday
error_codes:
- SV-BNK-3020
---

# RB-BNK-004: Pay date falls on a bank holiday

## RB-BNK-004#1 When this applies

The bank rejects the entire salary payment batch with `SV-BNK-3020`. The batch's requested payment date falls on a weekend or public bank holiday (commonly around midsummer, Christmas or Easter), which the bank does not process.

## RB-BNK-004#2 Check

1. Open **Payments › Batches** and check the requested payment date on the rejected batch against the banking calendar.
2. Confirm the rejection applies to the whole batch, not a single employee.
3. In the log, look for `status=REJECTED scope=batch`.

## RB-BNK-004#3 Fix

1. Confirm the intended banking day with the payroll administrator (typically the preceding banking day per the employment agreement).
2. Update the payment date on the batch (or rebuild the batch with the valid banking day) and send it to the bank again.

## RB-BNK-004#4 Prevent or escalate

Check public holidays when setting pay dates for the year, especially around midsummer, Christmas and Easter.
