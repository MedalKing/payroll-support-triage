# 0004: Licence and when to go public

- **Status:** Accepted
- **Date:** 2026-11-24
- **Issue:** #4

## Decision

**Licences**

- **Code:** MIT. See [`LICENSE`](../../LICENSE).
- **Synthetic data and knowledge-base text:** CC BY 4.0. See [`LICENSE-DATA.md`](../../LICENSE-DATA.md).
- Any material paraphrased from public specifications is attributed in `docs/sources.md`,
  with its own terms noted there. Those terms win over CC BY 4.0 where they differ.

**Going public**

- The repo goes public **at the finish (week 6)**, not at the MVP.
- Only after the pre-publish audit issue is closed: secret scan and forbidden-terms check over
  the full history are clean, licence files are in place, and the garden walk is done.
- The maintainer flips visibility by hand. No automation changes repo visibility.

## Consequences

- Until week 6, nothing in the repo needs to be "launch-ready", but everything must already be
  safe to publish. The forbidden-terms check in CI keeps it that way from day one.
