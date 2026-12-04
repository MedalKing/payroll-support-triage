# Saldovik: the fictional app

Saldovik is a **fictional** cloud payroll and invoicing app for small and mid-sized Nordic
companies. It does not exist. Its name, modules, error codes and messages are invented for this
project. Any resemblance to a real product is accidental. If you spot one, open an issue.

Saldovik is the system our support tickets are about. The simulator (#10, #11) produces its
data and logs. The cause catalogue (#9) lists what goes wrong in it. The runbooks (#13, #14)
explain how support fixes it.

## Users

- **Payroll admin** at a customer company: runs payroll, imports tax cards, sends reports.
- **Accountant** (often at an outside accounting firm): handles invoices, VAT and the ledger.
  Often works for several customer companies at once.
- **Company admin**: manages users and permissions.
- **Saldovik support**: reads tickets and logs. The triage assistant serves this role.

## Modules

Each module has a short prefix. Cause IDs (`PAY-003`), runbook IDs (`RB-PAY-003`) and error codes
(`SV-PAY-2104`) all use it.

| Prefix | Module | What it does | Public spec it touches |
|---|---|---|---|
| `PAY` | Payroll run | Calculates gross-to-net pay for a pay period, then locks and approves the run. | none |
| `TAX` | Tax card import | Fetches or imports each employee's withholding rate and income limit for the year. | none (own format) |
| `REG` | Earnings reporting | Builds one earnings report per payment and sends it to the national incomes register. Handles corrections and cancellations. | Finnish Incomes Register |
| `BNK` | Bank payment file | Writes the salary payment batch as a credit transfer file and tracks the bank's status responses. | ISO 20022 pain.001, SEPA SCT |
| `EIN` | E-invoice import | Receives purchase e-invoices from the operator, matches them to suppliers and queues them for approval. | Finvoice |
| `LED` | VAT and ledger mapping | Maps pay types and invoice lines to ledger accounts and VAT codes, then posts journal entries. | none |
| `ACL` | Users and permissions | Roles, company access for accountants, sign-in, approval rights. | none |

### How a payroll month flows

```
TAX import ─▶ PAY run (calculate → approve → lock) ─▶ BNK payment file ─▶ bank
                              │
                              ├─▶ REG earnings report ─▶ incomes register
                              └─▶ LED journal entries
EIN invoices ─▶ approval ─▶ LED journal entries
ACL governs who can do each step.
```

Many tickets come from this chain. For example, a missing tax card makes the run use the default
withholding rate. That changes net pay, and later produces a register correction. So the symptom
can show up two modules away from the cause.

## Error codes

Saldovik shows an error code with every failure, in the UI and in the logs.

```
SV-<MODULE>-<CLASS><NNN>
```

- `SV`: the product prefix. It keeps error codes apart from cause IDs, which carry no prefix.
- `<MODULE>`: one of the prefixes above.
- `<CLASS>`: one digit for the kind of failure:

  | Class | Meaning | Who usually fixes it |
  |---|---|---|
  | `1` | Input validation: a field is missing, malformed or out of range | Customer |
  | `2` | State conflict: wrong order of steps, locked or already-sent data | Customer, guided by support |
  | `3` | Rejected by an outside party: register, bank or e-invoice operator | Customer or support, depending on the reason |
  | `4` | Configuration: mapping, settings or permissions | Customer admin or support |
  | `5` | Internal: timeout, job failure, bug | Saldovik engineering |

- `<NNN>`: three digits, unique within module and class.

The same error code can come from different causes. Telling those causes apart is the triage
task. Cause IDs are never shown to customers.

### Examples

| Code | Message shown to the user | Typical causes |
|---|---|---|
| `SV-TAX-1007` | `Tax card for employee 4471 has no withholding rate for 2027. The default rate was applied.` | The import file is missing the employee, or the employee's ID differs from the one on file. |
| `SV-PAY-2104` | `Pay run 2027-03 is locked. Unlock it before changing pay rows.` | The user edits after approval. Or a background export locked the run first. |
| `SV-BNK-3012` | `Bank returned status REJECTED for batch B-20270325-02: creditor account invalid (1 of 38 payments).` | One employee has a wrong or closed bank account. Or the account has a stray space in it. |

Messages are plain sentences with the record IDs that let support find the data. When an outside
party replies, the message paraphrases it. It never copies the original wording.

## Log line format

```
2027-03-25T14:02:11Z ERROR [BNK] batch=B-20270325-02 company=C-1093 code=SV-BNK-3012 corr=7f3a9c1e msg="..."
```

`corr` is a correlation ID that follows one user action across modules. The simulator (#11)
writes this format, and the triage tools read it.

## Originality rules

- Error codes, messages, screens and module names are invented here. Never copy them from any real
  payroll, invoicing or banking product.
- Public specs are described in our own words, with a link. See [`sources.md`](sources.md).
- Field names from public specs (for example an ISO 20022 element name) may appear when a cause
  needs them, but never as long copied passages.
- `make check-terms` guards real names. Reviewers guard the rest.
