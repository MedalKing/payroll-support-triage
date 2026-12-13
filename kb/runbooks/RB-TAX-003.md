---
id: RB-TAX-003
cause: TAX-003
title: Revised tax card starts after the pay date
error_codes:
- SV-TAX-2003
---

# RB-TAX-003: Revised tax card starts after the pay date

## RB-TAX-003#1 When this applies

The employee says their new withholding rate was not used, and the run shows `SV-TAX-2003`. Their revised card starts after the run's pay date, so the earlier card was correctly used. This is expected behaviour, not a fault.

## RB-TAX-003#2 Check

1. Open **Employees › Tax cards**: two cards for the year.
2. Compare the revised card's start date with the run's pay date.
3. In the log, `card_valid_from=` shows the start date.

## RB-TAX-003#3 Fix

1. Explain to the customer that a card applies from its start date. The new rate is used from the first run whose pay date is on or after that date.
2. No correction is needed for runs before the start date.

## RB-TAX-003#4 Prevent or escalate

No escalation. If the customer expected the card earlier, the employee can ask the tax authority to change its start date.
