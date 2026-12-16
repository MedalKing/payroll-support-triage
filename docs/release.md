# Release checklist

The maintainer controls visibility under [decision 0004](decisions/0004-licence-and-going-public.md).
Keep the repository private until the audit is complete and the maintainer chooses to publish.
Public hosting of the demo is a separate decision.

## Checks for the release commit

- Run `make lint test eval-ci` in a clean clone and try the [demo](../README.md#try-it-locally).
  Compare replay scores with the [dev results](../results/dev.md). Preserve the
  [one-time held-out run](../results/final-eval-v1.md).
- Fetch all branches and tags into a full clone. Run `gitleaks git --redact --log-opts=--all .`
  and `gitleaks dir --redact .` in the clean clone. Keep scan logs private.
- Check the **forbidden-terms** CI job on the release commit. It uses full
  history and the private repository secret. For a local run with the private
  denylist configured, use `uv run python -m payroll_triage.check_terms --history`.
  Never commit the denylist. A skipped fork check cannot establish a clean result.
- Confirm [code](../LICENSE) and [data](../LICENSE-DATA.md) licences, review
  [attributions](sources.md) and inspect the recording for unintended disclosures.
- Before changing visibility, remove this repository's access to self-hosted
  runners. The checked-in workflow selects GitHub-hosted runners for public
  runs, but a contributor could propose a different workflow. Review repository
  secrets, old branches, pull requests, issues and Actions logs separately.
