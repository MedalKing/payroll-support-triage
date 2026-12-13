---
name: ticket_rewrite
version: 1
description: User prompt providing simulated fault context for ticket rewriting.
---
Write one Saldovik support ticket as JSON (`{{"subject": "...", "body": "..."}}`).

Language: {language}
Quality: {quality}
Affected module: {module}
What actually happened (do NOT state this verbatim; describe only what the user would notice): {cause_title}
Observable symptoms:
{symptoms}
User-facing error messages shown in Saldovik (omit or paraphrase loosely if quality is vague):
{error_messages}
Context note: {template_body}
