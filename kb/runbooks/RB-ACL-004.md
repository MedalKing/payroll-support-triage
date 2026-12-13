---
id: RB-ACL-004
cause: ACL-004
title: Single sign-on fails after identity provider change
error_codes:
- SV-ACL-3002
---

# RB-ACL-004: Single sign-on fails after identity provider change

## RB-ACL-004#1 When this applies

Every user in a customer company fails to sign in with `SV-ACL-3002`, starting at the same time. The company rotated its identity provider signing certificate or changed SSO metadata without updating the configuration in Saldovik.

## RB-ACL-004#2 Check

1. Confirm that all SSO users in the company are affected, not just one account.
2. Check with the customer's IT admin whether the identity provider certificate or SSO settings were changed recently.
3. In the log, look for `sso signature=invalid`.

## RB-ACL-004#3 Fix

1. Obtain the updated identity provider metadata or public signing certificate from the customer's IT admin.
2. Update the SSO configuration in **Settings › Security › Single sign-on** (using a break-glass company admin account or with Saldovik support's verified assistance).
3. Have a user test signing in to confirm SSO works again.

## RB-ACL-004#4 Prevent or escalate

Coordinate identity provider certificate rotations with a Saldovik SSO update ahead of the cutover. If valid metadata is loaded and `sso signature=invalid` persists, escalate to Saldovik engineering.
