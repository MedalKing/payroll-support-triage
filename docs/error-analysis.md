# Where the agent struggled on dev

All four cases retrieved the correct runbook. The traces show why retrieval
recall alone overstates the quality of the answer.

| Case | Failure | What the trace supports |
| --- | --- | --- |
| [Bank rejection](traces/sim-7-00001.json) | Ambiguity | Two causes share SV-BNK-3012. The agent favoured a malformed account over stale HR data. The ticket gives no clear way to separate them. The judge also rejected the proposed step. |
| [Supplier mismatch](traces/sim-7-00085.json) | Reasoning | The name matched while the ID differed. The agent favoured an absent supplier. It saw the check passage for EIN-001 but only the prevention passage for EIN-003. The judge accepted a supported step for the wrong cause. |
| [Bank account format](traces/sim-7-00082.json) | Output validation | BNK-002 was first in search. The agent exhausted validation and repair without a usable answer. The safe fallback gives no checklist. |
| [Duplicate approval](traces/sim-7-00102.json) | Output validation | Search returned REG-006 first and the agent requested run context. No valid final answer survived. The trace does not establish which individual field failed. |

No prompt or label was changed to fit these examples. The next experiment
would compare check passages for both candidates sharing a code, then measure
whether top-1 and grounded-step rate improve together. Keep human review for
ambiguous cases and any step involving payments.

## When the check belongs to another cause

Review of saved held-out answers found two steps the judge accepted.
In `sim-7-00044`, REG-004 ranked first but the only check cited
`RB-ACL-002#2`, a secondary candidate. In `sim-7-00067`, LED-001 was
the sole diagnosis but the advice cited `RB-LED-005#3` about changing
a mapping. Passage support alone cannot establish relevance to the diagnosis.

The current assistant still requires retrieved citations and causes. If
no step cites the primary cause or a step cites an unranked cause, it
replaces the whole checklist with the primary runbook's **Check** passage.
This preserves the ranked diagnosis and avoids another model call. It
cannot establish that the diagnosis is correct or that a model step with
a matching citation accurately describes the passage.

Offline dev replay replaced 3 of 104 RAG checklists and 3 of 104 agent
checklists (denominators include abstentions). The evaluation reports
`check_fallbacks` as a count and grades the original model steps, so a
copied check earns no additional judge credit. Refusals, ticket budget
stops and excessive tool calls count as failures even though the UI
routes them to human review. The held-out scores remain historical.
