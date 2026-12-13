---
id: RB-TAX-001
cause: TAX-001
title: Employee missing from the tax card file
error_codes:
- SV-TAX-1007
---

# RB-TAX-001: Employee missing from the tax card file

## RB-TAX-001#1 When this applies

A new employee's net pay is much lower than expected and the payslip shows the default withholding rate, with `SV-TAX-1007`. The employee was not in the tax card file the company imported. If the employee is in the file but was not matched, see RB-TAX-002.

## RB-TAX-001#2 Check

1. Open **Employees › Tax cards** for the employee: no card for the year.
2. Check the latest tax card import: the employee's ID is not among the rows.
3. In the log, look for `employee_in_file=false`.

## RB-TAX-001#3 Fix

1. Fetch the employee's tax card again, or ask the employee for the card and enter the rate by hand.
2. If the pay run is still open, recalculate it so the new rate applies.
3. If pay was already paid at the default rate, confirm with the payroll administrator how the excess withholding should be adjusted (for example in a correction or a later run).

## RB-TAX-001#4 Prevent or escalate

When hiring, fetch the new employee's tax card before their first run.
