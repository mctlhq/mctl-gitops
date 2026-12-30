# Tasks: issue-893-fde-1b-research-evidence-for-the-held-ob

- [ ] 1. Confirm the held D1/D5/D8 objective set from `content/coverage/forward-deployed-ai-engineer.yaml` and note the `fde-permission-aware-retrieval` domain-3 discrepancy — DoD: list in the record matches the YAML.
- [ ] 2. Re-probe C1-C6 URLs and record status, content type, `.md` twin and `llms.txt` presence with date (depends on 1) — DoD: each candidate has a dated observation.
- [ ] 3. For each candidate, read the primary licence/terms page and record owner, licence, retention fit, review (depends on 2) — DoD: every cell filled or marked "unverified"; quotes at most 25 words.
- [ ] 4. Research applied workflow evidence, document OCR/routing/provenance/confidence and permission-aware retrieval sources; record any new candidates the same way (depends on 3) — DoD: each theme maps to objectives or states "no eligible source".
- [ ] 5. Write `docs/content/fde-1b-evidence-research.md` with the coverage table and recommended allowlist-PR order, and add a pointer in the coverage doc FDE-1b section (depends on 4) — DoD: doc states research only, held statuses unchanged.
- [ ] 6. Request owner and independent review of the record (depends on 5) — DoD: reviewer named in the doc; open licence questions listed.

## Tests
- [ ] T1. `npm run lint:content` passes; `git diff` shows no change under `content/`, `SOURCES.md` or `scripts/lib/content-model.mjs`.
- [ ] T2. Every URL in the record resolves or is flagged with the observed failure; no candidate URL appears under `content/`.
- [ ] T3. Every held D1/D5/D8 objective appears in the coverage table with a source or an explicit "none".

## Rollback
Revert the docs-only commit; nothing else is affected.
