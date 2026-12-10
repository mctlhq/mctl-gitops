# Tasks: issue-349-roadmap-growth-mctl-organic-discovery-gr

Scope: only the P0 AI Discovery & Privacy Readiness addendum of #349. All work
lands in `mctlhq/.github`. Nothing is written to mctl-gitops, Cloudflare or the
roadmap manifests.

- [ ] 1. Pin evidence: record the `mctlhq/.github` and `mctlhq/mctl-gitops` commits read. Re-read the Cloudflare page-insights doc and the 2026-12-08 blog post, and record the setting ID, scope, data classes, verifier UA, query and identifier filtering, no recall on OFF, and the dates for new and existing zones, each with its URL and read date. — DoD: an "Evidence pins" section and a "Feature facts" section in `docs/spikes/ai-discovery-privacy-readiness.md`, every line tagged [CODE], [DEPLOYED], [DOC] or CANNOT_OBSERVE.
- [ ] 2. (depends on 1) Inventory zones from mctl-gitops: `infrastructure/cloudflare/zones/*`, `tokens/manifest.tf` zone map, README decision 10. Classify host classes per zone (public product/docs, tenant wildcard, service/auth/ops, preview, redirect-only) by count, using `zones/mctl-ai/README.md`, `noindex.tf`, the `seerr` rule and `mctl_list_services`. — DoD: an inventory table with no internal host names beyond the five #349 public properties. Live value, full zone list and the hosting tenant of academy, tg and alice are marked CANNOT_OBSERVE unless read with an authorized read-only credential.
- [ ] 3. (depends on 2) Write the reference model `docs/spikes/ai-discovery-privacy-readiness/model.py` (stdlib only): `classify_zone`, `verifier_excluded`, `spoofed_crawler_matches` (fragment list copied from `modules/spoofed-crawlers/main.tf` at the pinned commit). Also write `fixtures/zones.json`. — DoD: `python3 -I -m unittest discover -s docs/spikes/ai-discovery-privacy-readiness/tests -v` passes.
- [ ] 4. (depends on 2, 3) Write the sanitized zone-policy matrix: mctl.ai OFF (mixed), mctl.me OFF and mctl.ru OFF (redirect-only), dmitriimashkov.com BLOCKED (authorization, unmanaged), any other zone BLOCKED. Each row gets its reason, evidence and residual risk. Add the conditional-ON criteria for mctl.ai. — DoD: the matrix equals the model output for the fixtures, and the residual-risk column states domain-level aggregates and no recall.
- [ ] 5. (depends on 4) Write the exclusion analysis: wildcard robots is insufficient; noindex is not exclusion; a candidate positive-allowlist WAF rule matched only on the `Cloudflare-Verifier` UA; the interaction with `modules/spoofed-crawlers`; the 2026-10-29 user-initiated-agent precedent. — DoD: section present, and every claim backed by the model or a documentation citation. No live rule is created.
- [ ] 6. (depends on 4) Write the provider and privacy gap list: provider 5.24.0 support for `site_insights_sharing`, live read, full zone list, the verifier's bot classification, aggregate coverage of blocked hosts, contract and tenant terms, sensitive identifiers in URL paths (by class), and limits of query stripping. — DoD: each gap has an owner action and is marked blocking or non-blocking for the 2027-01-08 decision.
- [ ] 7. (depends on 4) Write the review-only IaC diff (fenced HCL): `zones/mctl-ai/insights.tf` plus a resource in `modules/zone-baseline/main.tf`, following the `tls.tf` pattern. Include the import-first zero-diff procedure, the `cloudflare-apply.yml` digest-approval path, the rollback (revert and re-apply, reviewed `state rm`), the no-recall asymmetry (ON then OFF stops new sharing only), and a manual note for dmitriimashkov.com. — DoD: the diff appears only in the report; no file is changed in mctl-gitops.
- [ ] 8. (depends on 4) Write the measurement plan: reuse #349 G0/G4 28-day windows, the mctl-web#215 frozen prompt panel, GSC per property and #433 attribution. Keep indexing, AI citation/referral and activation as separate outcomes; compare pre and post only for zones that are actually ON and observed; list confounders, costs and unknowns. — DoD: section present with no ranking, traffic or MCP-discovery guarantee and no new tracking.
- [ ] 9. (depends on 4–8) Write the owner decision request: one line per zone, decision target 2027-01-08, default start 2027-01-15, existing gates restated (plan → independent review → approval → controlled apply; #425 PARKED; #462 untouched). — DoD: section present and consistent with the matrix.
- [ ] 10. (depends on 3, 9) Register the model in `.github/workflows/workflow-tests.yml` (both `paths:` lists and one run step with `python3 -I`). Add one line under "# Spikes" in `AGENTS.md` ("proposed only, decision pending owner"). Open a PR that references #349 (refs, not closes), with an `Agent:` trailer on every commit. — DoD: CI is green; `roadmap/epics/organic-discovery-growth.yaml` is unchanged in the diff.

## Tests

- [ ] T1. `classify_zone`: a mixed zone with no exclusion evidence or risk acceptance gives OFF; the same zone with both gives ON; an unknown host class gives BLOCKED; an unobserved inventory gives BLOCKED; redirect-only gives OFF.
- [ ] T2. `verifier_excluded`: `User-agent: *` / `Disallow: /` gives not excluded; a `User-agent: Cloudflare-Verifier` group with `Disallow: /` gives excluded; a WAF block on the verifier UA gives excluded.
- [ ] T3. `spoofed_crawler_matches("Cloudflare-Verifier/1.0")` is False. `Claude-User`, `ChatGPT-User` and `Perplexity-User` are False (precedent preserved). A spoofed `Googlebot` is True.
- [ ] T4. Matrix consistency: the table parsed from the report equals the model output for `fixtures/zones.json`.
- [ ] T5. Sanitization: the fixtures and report contain no host name outside the allowlist (`mctl.ai`, `academy.mctl.ai`, `tg.mctl.ai`, `alice.mctl.ai`, `docs.mctl.ai`, `mctl.me`, `mctl.ru`, `dmitriimashkov.com`) and no token-like strings.
- [ ] T6. Scope guard: the PR diff touches only `docs/spikes/ai-discovery-privacy-readiness*`, `.github/workflows/workflow-tests.yml` and `AGENTS.md`.

## Rollback

The change is documentation and an offline model only, so rollback is a revert
of the PR in `mctlhq/.github`. No Cloudflare, GitOps, manifest or runtime state
is changed. If a later, separately approved apply sets a zone value, its
rollback follows the procedure in the report: revert the gitops commit and
re-apply the previous value through `cloudflare-apply.yml`. Turning a zone
back OFF after it was ON does not recall insights already shared.
