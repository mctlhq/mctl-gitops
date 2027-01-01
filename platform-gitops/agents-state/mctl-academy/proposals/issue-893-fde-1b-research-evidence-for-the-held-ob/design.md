# Design: issue-893-fde-1b-research-evidence-for-the-held-ob

## Current state
- `docs/content/forward-deployed-ai-engineer-coverage.md` lists 39 objectives (13 strong, 16 partial, 10 missing/held) and candidate hosts C1-C6 (not allowlisted, HTTP observed 2026-12-06) with licence "to verify" for most. It states no candidate was found for `fde-approach-selection`, `fde-discovery-constraints`, `fde-permission-aware-retrieval`, `fde-adoption-measurement`.
- `content/coverage/forward-deployed-ai-engineer.yaml` marks the held objectives `status: held`, `strength: missing`; the held D1/D5/D8 ones are `fde-success-criteria`, `fde-approach-selection`, `fde-discovery-constraints`, `fde-eval-regression`, `fde-human-review`, `fde-adoption-measurement`. `lint:content` checks it against the course map, allowlist and source records.
- `SOURCES.md` holds the allowlist (host, scope, retention, date). Hosts are enforced as host plus path prefix via `ALLOWED_SOURCES` in `scripts/lib/content-model.mjs`; each row needs a retention review (see the LeRobot, nebius-physical-ai and Tavily rows for precedent, including owner risk acceptance). `CONTENT-POLICY.md` forbids covering an objective from general knowledge.
- Capture of PDFs is not possible with today's accept header; HTML pages hash navigation chrome.

Deployed state checked: none. This is a documentation-only research item that touches no runtime configuration, so no mctl tool call or gitops path was read. No claim here depends on deployed state.

## Proposed solution
Add one research record, `docs/content/fde-1b-evidence-research.md`, and a short pointer in the coverage doc's FDE-1b section. No code, schema, content or allowlist file changes.

The record has, per candidate (C1-C6 plus any new ones found):
1. Owner/publisher and canonical URL.
2. Licence with the primary licence-text URL, quoted at most 25 words, or "unverified".
3. Retention fit: whether a private snapshot plus 25-word excerpts is permitted, with the exact reasoning style used in `SOURCES.md`; flag ShareAlike (C2) and NC-ND (C5) as owner decisions.
4. Capture fit: `.md` twin, `llms.txt`, HTML-only, PDF; stability/versioning (e.g. C1's dated spec version).
5. Coverage table: held objective -> source -> strong/partial/none, with the reason.
6. Review: reviewer, date, and observed HTTP result re-checked.

Thematic sections cover applied workflow evidence (success criteria, eval regression, adoption measurement), document OCR/routing/provenance/confidence (human review, discovery), and permission-aware retrieval (domain-3, noted as outside D1/D5/D8). Each ends with a gap statement where no allowlist-eligible source exists, keeping the objective held. A closing recommendation orders allowlist PRs (C1 first) without drafting them.

Why a doc: the coverage YAML is lint-validated against allowlist and records, so putting unadmitted URLs there would conflict with its "every URL is an existing record" rule.

## Alternatives
- Put candidates into `content/coverage/*.yaml`: rejected, breaks the existing-records invariant and risks lint failure.
- Open allowlist PRs together with research: rejected, issue forbids it; each host needs its own retention review and owner approval.
- Fill gaps from general knowledge or vendor blogs: rejected by `CONTENT-POLICY.md` and `SOURCES.md` "Explicitly not sources".

## Platform impact
- No migrations, no runtime or deployment change, no resource impact; bundle artefacts unaffected.
- Risk: licence misreading. Mitigation: unverified marking, primary-page links, owner approval before any allowlist PR.
- Risk: doc read as approval. Mitigation: explicit header "research, not admission" and held status untouched.
- Risk: stale HTTP results. Mitigation: record the check date; recheck before each allowlist PR.
