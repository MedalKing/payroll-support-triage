---
id: RB-TAX-004
cause: TAX-004
title: Income limit counter reset after a mid-year migration
error_codes: []
---

# RB-TAX-004: Income limit counter reset after a mid-year migration

## RB-TAX-004#1 When this applies

Withholding stays at the base rate although the employee's income this year is above the card's income limit. There is no error. The company moved to Saldovik mid-year without importing year-to-date income, so the income counter started from zero.

## RB-TAX-004#2 Check

1. Open the employee's tax card and compare the income limit with income paid this year.
2. Check **Employees › Year-to-date** for the months before the migration: empty.
3. In the log, look for `ytd_income_source=none migrated=true`.

## RB-TAX-004#3 Fix

1. Import year-to-date income for the months before the migration (from the previous system's payslips).
2. Recalculate open runs. The additional rate now applies above the limit.
3. Tell the customer that employees may owe tax at year end for the runs already paid.

## RB-TAX-004#4 Prevent or escalate

Year-to-date import is part of every mid-year migration checklist. No escalation needed.
