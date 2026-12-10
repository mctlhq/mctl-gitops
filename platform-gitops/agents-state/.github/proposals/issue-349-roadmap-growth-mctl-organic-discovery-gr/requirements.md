# AI Discovery & Privacy Readiness: per-zone `site_insights_sharing` decision package (P0 addendum of #349)

## Context

Issue mctlhq/.github#349 is the planning root for the MCTL Organic Discovery &
Growth roadmap. The owner's GO_RESEARCH of 2026-12-09 approves one investigator
run scoped **only** to the "P0 — AI Discovery & Privacy Readiness" addendum, not
to the whole growth epic. Cloudflare announced (2026-12-08) a site and page
metadata sharing feature. Cloudflare's public documentation describes it as one
zone setting, `site_insights_sharing` (`on` / `off`), which covers every insight,
every participating search and AI recipient and the `Cloudflare-Verifier` fetches.
Per the issue, new zones are included from 2026-12-08 and sharing for existing
zones starts 2027-01-15. The owner wants a decision by 2027-01-08.

MCTL's public growth properties (`mctl.ai`, `academy.mctl.ai`, `tg.mctl.ai`,
`alice.mctl.ai`, `docs.mctl.ai`) all sit in the zone `mctl.ai`. That zone also
holds the `*.mctl.ai` wildcard that serves every tenant, plus auth, API, secrets,
ops and workflow hosts. Because the setting cannot be turned on for one host only,
the decision is a privacy-versus-discovery trade-off for each zone. This proposal
produces a sanitized, evidence-backed decision package: a zone-policy matrix,
gap lists, a review-only IaC diff with rollback, a measurement plan and an
explicit owner decision request. It changes nothing in Cloudflare, GitOps or
production.

## User stories

- AS the platform owner I WANT one sanitized matrix that gives a proposed value (ON | OFF | BLOCKED) for every MCTL-owned zone, with evidence, SO THAT I can decide before 2027-01-08, ahead of the 2027-01-15 default.
- AS a security reviewer I WANT each zone's public, mixed and private host classes and the residual exposure of each option stated SO THAT unknown coverage is never treated as consent to share.
- AS the GitOps operator I WANT a review-only `cloudflare_zone_setting` diff with an exact rollback that follows the existing `infrastructure/cloudflare` plan, apply and drift model SO THAT any approved value goes through `cloudflare-apply.yml`, not through the dashboard.
- AS the growth owner I WANT a pre/post measurement plan that reuses the #349 G0/G4 windows and the frozen prompt panel of mctl-web#215 SO THAT any discovery effect is judged against the same baseline as the rest of the roadmap, without new tracking.

## Acceptance criteria (EARS)

- WHEN the implementer delivers the package THE SYSTEM SHALL add one report, `docs/spikes/ai-discovery-privacy-readiness.md`, in `mctlhq/.github`, plus a stdlib-only reference model with fixtures and tests under `docs/spikes/ai-discovery-privacy-readiness/`.
- THE SYSTEM SHALL give every zone in the inventory exactly one proposed value from {ON, OFF, BLOCKED}, and each value SHALL carry its evidence tags ([CODE], [DEPLOYED], [DOC] or CANNOT_OBSERVE) and pinned commits.
- IF a zone's live `site_insights_sharing` value cannot be read with an authorized read-only credential THEN THE SYSTEM SHALL record `CANNOT_OBSERVE` and name the owner action needed. It SHALL NOT infer the value from defaults or announcements.
- IF a zone contains mixed or unknown host classes (tenant wildcard, auth, API, ops, preview, private) THEN THE SYSTEM SHALL propose OFF, unless the report includes reviewed exclusion evidence and an explicit owner risk-acceptance line for ON.
- IF the set of zones on the account cannot be fully observed THEN THE SYSTEM SHALL mark the inventory incomplete and treat each unobserved zone as BLOCKED, never as covered.
- WHILE the report is public THE SYSTEM SHALL NOT list internal host or path inventories, tenant names, secrets, zone IDs beyond those already public in mctl-gitops, tokens or personal data. It SHALL use host classes (for example "tenant wildcard", "service/auth hosts") and counts instead.
- THE SYSTEM SHALL state that the setting is zone-wide (no opt-in per host), that turning it OFF does not recall insights already shared, that query strings are stripped and identifier filtering is only best effort, and that domain-level aggregates are shared even for pages the verifier is excluded from. Each statement SHALL cite its primary source and the date it was read.
- WHEN the report proposes verifier exclusions THE SYSTEM SHALL test them only against synthetic routes and read-only fixtures. It SHALL show that a wildcard `Disallow` alone does not exclude `Cloudflare-Verifier`, and that the existing `modules/spoofed-crawlers` rule does not match `Cloudflare-Verifier`.
- THE SYSTEM SHALL include a review-only HCL diff that declares `cloudflare_zone_setting` with `setting_id = "site_insights_sharing"` for each managed zone root (`zones/mctl-ai`, `zones/mctl-me`, `zones/mctl-ru`). It SHALL also include an import-first, zero-diff plan procedure and an exact rollback (value revert plus removal from state). The diff SHALL be a fenced block in the report and SHALL NOT be committed to mctl-gitops.
- IF provider `cloudflare/cloudflare` 5.24.0 (the pinned lock) has not been shown to accept `site_insights_sharing` THEN THE SYSTEM SHALL mark provider support `CANNOT_OBSERVE` and list it under provider gaps.
- THE SYSTEM SHALL give a measurement plan that reuses the #349 G0/G4 28-day windows, the mctl-web#215 frozen prompt panel and the #433 attribution. It SHALL keep organic indexing, AI citation/referral and permitted activation as separate outcomes, and SHALL make no ranking, indexing or traffic guarantee.
- THE SYSTEM SHALL end with one explicit owner decision request per zone, dated, with the 2027-01-08 decision target and the 2027-01-15 default start.
- WHILE this proposal is executed THE SYSTEM SHALL NOT change any Cloudflare setting, WAF/robots rule, GitOps file, roadmap manifest (including `roadmap/epics/organic-discovery-growth.yaml`), the PARKED state of #425, Edge Independence #462, API/MCP scopes, runtime, auth or ingestion.

## Out of scope

- Applying, importing or planning against live Cloudflare. Committing to mctl-gitops. Dispatching `cloudflare-apply.yml`.
- Cloudflare AI Search, Markdown for Agents, Search for Agents (#425 stays PARKED).
- New tracking, analytics instrumentation, paid services, experiments, DevLoop dispatch or roadmap apply.
- The rest of the #349 roadmap (G0–G4 work items, OD-0 to OD-14).
- Moving public sites into a new zone (recorded only as a future alternative).
- Bringing `dmitriimashkov.com` under IaC (decision 10 in `infrastructure/cloudflare/README.md` keeps it unmanaged).

## Open questions

- Live `site_insights_sharing` values for every zone: CANNOT_OBSERVE in this run (no Cloudflare read tool). Owner action: a read with the existing zone-settings-read plan identity, or a dashboard screenshot dated before 2027-01-08.
- Full zone list on the account: the tokens manifest names four zones (three managed plus `non_iac_1`). Whether more exist is unknown.
- Whether the owner authorizes the audit of `dmitriimashkov.com`. If not, it stays BLOCKED with no proposed value.
- Whether domain-level aggregates (traffic and response summaries, content and security categories) are produced from all zone traffic, including tenant hosts, even when the verifier is blocked on those hosts. The documentation implies yes. This is the main reason `mctl.ai` defaults to OFF.
- Whether contractual or tenant privacy terms restrict sharing tenant-host metadata. No customer contract text was available.
- Whether `Cloudflare-Verifier` is classified as a verified bot (`cf.client.bot`), and how Super Bot Fight Mode treats it. Unknown, so it must be tested.
- Provider 5.24.0 support for this setting ID: not observed.
