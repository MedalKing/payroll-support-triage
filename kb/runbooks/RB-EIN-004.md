---
id: RB-EIN-004
cause: EIN-004
title: E-invoice address not activated after a change
error_codes:
- SV-EIN-3004
---

# RB-EIN-004: E-invoice address not activated after a change

## RB-EIN-004#1 When this applies

Suppliers report that their e-invoices are bounced or undelivered, no new invoices have arrived for several days, and Saldovik reports the operator refusal with `SV-EIN-3004`. The company changed its e-invoice receiving address, but the new address is not active with the e-invoice operator.

## RB-EIN-004#2 Check

1. Open **Settings › E-invoicing** and check the configured receiving address and its activation status.
2. Verify whether the address was recently changed and whether the operator's activation step was completed.
3. In the log, look for `operator=refused address_status=inactive`.

## RB-EIN-004#3 Fix

1. Complete the receiving-address activation with the e-invoice operator (or confirm the correct active address in **Settings › E-invoicing**).
2. Once the address shows as active, ask affected suppliers to resend any invoices that were refused during the gap.

## RB-EIN-004#4 Prevent or escalate

When changing an e-invoice address, activate the new address with the operator and verify delivery before notifying suppliers to switch. If the operator shows the address as active while Saldovik still logs `address_status=inactive`, escalate to Saldovik engineering.
