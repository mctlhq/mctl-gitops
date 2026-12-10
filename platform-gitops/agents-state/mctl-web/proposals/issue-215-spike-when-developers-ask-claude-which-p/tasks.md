# Tasks: issue-215-spike-when-developers-ask-claude-which-p

- [ ] 1. Create `docs/research/ai-visibility/panel-v1.json` with 30-50 English
  non-branded prompts (id, version, text, intent, stratum core/opportunity,
  locale, expected_canonical_urls, provenance), exactly 12 `feasibility: true`
  core prompts, 2 branded positive and 2 ambiguous-name negative controls, the
  frozen `competitors` alias map and `mctl_aliases`. — DoD: every prompt maps to
  a shipped capability or is tagged `opportunity`, provenance is filled for each
  prompt, and no private or real user prompt is included.
- [ ] 2. Write `docs/research/ai-visibility/rubric.md` (mention, recommendation,
  citation, status definitions, semantic-review rule) and synthetic
  `fixtures/*.json` (true mention, MicroPython false match, citation-only,
  refusal, empty). (depends on 1) — DoD: each fixture states its expected scored
  outcome.
- [ ] 3. Implement `scripts/ai-visibility-score.mjs`, a dependency-free, offline
  scorer over panel + JSONL ledger. It emits per-stratum attempted/valid/missing
  counts, mention/recommendation/citation rates with Wilson 95% intervals, repeat
  agreement, competitor share, cited-domain frequencies and canonical-URL gaps.
  Unreviewed matches are excluded and non-ok statuses never count as zero.
  (depends on 2) — DoD: running it on the fixtures yields the expected outcomes
  and it makes no network calls.
- [ ] 4. Write `docs/research/ai-visibility/README.md`: the manual protocol
  (fresh session, personalization off where possible, web search on, one
  conversation per call, verbatim prompt, timing, retention limits, separate
  consumer-chat and api-search modes), the ledger field schema (the aggregate
  schema for #434), and the hard budget (at most 48 scored + 4 control calls, at
  most 3 operator hours, API stratum at most $5 / 300k tokens on existing quota,
  at most 2 days). — DoD: a second operator could run it without asking
  questions.
- [ ] 5. Write `docs/research/ai-visibility/findings-2026-12-03.md` with baseline
  status `NOT_TESTED` and these sections: blockers (no authorized surface or
  budget in the investigator run), duplicate map, panel hash, empty coverage/cost
  table, hypothesis-level gaps from code (single-URL sitemap, no MCP-hosting or
  agent-deploy page, `llms.txt` lacking a deploy-an-MCP-server entry, content plan
  brief 4 unshipped), and the verdict BOUNDED_POC with reasons. (depends on 1-4)
  — DoD: no rate is reported, and no uplift is promised.
- [ ] 6. Append an "AI-answer visibility" subsection to
  `docs/plans/search-content-2026-11.md` and add a pointer line to `AGENTS.md`.
  (depends on 5) — DoD: the existing plan stays the single canonical owner.
- [ ] 7. (Only after a human names the authorized surfaces and approves the
  budget.) Run the 12-prompt x 2-surface x 2-repetition slice plus controls,
  record `ledger-<date>.jsonl`, obtain an independent semantic review of every
  alias match, run the scorer, and update the findings with the dated baseline,
  the coverage/cost table and the final verdict. Stop at the budget and report
  partial coverage. (depends on 5) — DoD: the ledger and scores are reproducible
  from the committed files.
- [ ] 8. Prepare (not post) the deduplicated, prioritized content recommendation
  list for .github#435 and the schema summary for .github#434 inside the findings
  doc. A human posts them after review. (depends on 5, and on 7 if run) — DoD:
  each recommendation cites the measured gap or is labelled a hypothesis.

## Tests

- [ ] T1. `node --test scripts/ai-visibility-score.test.mjs`: the fixtures score
  as stated in the rubric. Includes the MicroPython "mctl" negative fixture, which
  is not counted as a mention.
- [ ] T2. Denominator test: a ledger with `refused`, `error`, `unsupported` and
  `missing` records excludes them from valid counts and reports them separately.
- [ ] T3. Stratum isolation: consumer-chat and api-search records, controls and
  opportunity prompts never share a rate.
- [ ] T4. Wilson interval test for known values (for example 0/12 and 6/12).
- [ ] T5. Panel integrity test: unique IDs, exactly 12 feasibility prompts, 2+2
  controls, every prompt has provenance and expected URLs, and the panel hash
  matches the findings doc.
- [ ] T6. `npm run build` still succeeds and the generated output contains no
  `docs/research` files.

## Rollback

Everything is offline docs plus one unserved script. Revert the PR (or delete
`docs/research/ai-visibility/`, `scripts/ai-visibility-score*.mjs` and the two
cross-link lines). No deploy, data store, job or external publication exists to
undo.
