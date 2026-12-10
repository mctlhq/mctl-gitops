# Design: issue-349-roadmap-growth-mctl-organic-discovery-gr

Scope: **only** the "P0 — AI Discovery & Privacy Readiness (2026-12-09)" addendum
of mctlhq/.github#349, as limited by the owner's GO_RESEARCH of the same date.
The rest of the growth roadmap and its gates (D0–D3, G0–G4, OD-0 to OD-14) are not
touched.

## Current state

### This repository (`mctlhq/.github` @ `b01531cfc2381fd873df123587f9ac98696a7a5d`)

- `roadmap/epics/organic-discovery-growth.yaml`: `lifecycle: proposed`, issue
  #349, nine unbound work items. `od-0-baseline` is the G0 evidence item and
  `od-6-ai-discovery` (optional, `externalDependsOn` mctl-web#215 and .github#259)
  is the G3 item that this addendum feeds. The addendum says "no new growth work
  item", so the manifest stays unchanged.
- `roadmap/epics/cloudflare-iac.yaml`: the completed #47 control plane that the
  addendum tells us to reuse. `roadmap/epics/edge-independence.yaml`: #462, which
  stays untouched.
- Spike convention: `docs/spikes/<name>.md` plus a stdlib Python reference model
  in `docs/spikes/<name>/{model.py,fixtures,tests}` (for example
  `docs/spikes/finance-assistant/`, `docs/spikes/commercial-f0-first-offer/`).
  The model is run by `.github/workflows/workflow-tests.yml` with
  `python3 -I -m unittest discover -s docs/spikes/<name>/tests` and registered in
  that workflow's `paths:` filters (lines 23–29 and 45–51). Reports use the
  evidence-tag vocabulary of `docs/spikes/edge-config-kv-instant.md`
  (`[CODE]`, `[DEPLOYED]`, `[DOC]`, `unknown (not observed)`) and pin commits.
  `AGENTS.md` "# Spikes" lists every report.

### Cloudflare IaC (`mctlhq/mctl-gitops` @ `adae06fa288341212428aedf023bf0df24a680e3`, read-only)

- `infrastructure/cloudflare/README.md`: OpenTofu `>= 1.9`, `cloudflare/cloudflare ~> 5`.
  There is one root per zone under `zones/` (`mctl-ai`, `mctl-me`, `mctl-ru`).
  The state is on R2 since #1178. Three workflows matter here:
  `cloudflare-plan.yml` (PR plan), `cloudflare-drift.yml` (nightly, fails closed)
  and `cloudflare-apply.yml` (the only writer: dispatch on `main`, digest-bound,
  required reviewer). The "Zone settings" section requires import-first and
  zero-diff, and records that the values were applied through the API before
  they were declared.
- Decision 10: zone `dmitriimashkov.com` is **intentionally unmanaged**. Any
  setting on it is applied by hand, and drift does not observe it.
- `zones/mctl-ai/.terraform.lock.hcl`: provider pinned at **5.24.0**.
- `zones/mctl-ai/tls.tf` and `modules/zone-baseline/main.tf`: the existing
  `cloudflare_zone_setting` pattern (`min_tls_version`, `always_use_https`,
  `ssl`). That pattern is the template for a `site_insights_sharing` declaration.
- `zones/mctl-ai/noindex.tf`: `X-Robots-Tag: noindex` on `app`, `api`,
  `labs-pelican-proxy`, set at the edge (`http_response_headers_transform`).
  Its comment states that noindex is not access control.
- `modules/spoofed-crawlers/main.tf`: blocks a request whose User-Agent contains
  one of a list of crawler fragments while `cf.client.bot` is false.
  `cloudflare-verifier` is **not** in the list, so this rule neither blocks nor
  exempts the verifier. User-initiated agents (Claude-User, ChatGPT-User,
  Perplexity-User) were removed on purpose after the 2026-10-29 MCP outage. Any
  verifier rule must not repeat that mistake.
- `zones/mctl-ai/README.md`: `A *.mctl.ai` is "the path every tenant host
  resolves through". The `seerr` rule lists the service hosts that are fetched
  server-side.
- `tokens/manifest.tf`: four zone IDs (`mctl_ai`, `mctl_me`, `mctl_ru`, and
  `non_iac_1`, an unmanaged zone with a cert-manager certificate). Permission
  groups `zone_settings_read` and `zone_settings_write` already exist, so reading
  the setting needs no new token scope.
- A grep of `infrastructure/` and `platform-gitops/services/` finds no
  `site_insights_sharing` and no `Cloudflare-Verifier` reference. The setting is
  undeclared in IaC.

### Feature facts (primary source, read 2026-12-09)

From https://developers.cloudflare.com/agent-readiness/features/page-insights/ `[DOC]`:

- One setting per zone: `site_insights_sharing`, value `on` or `off`. API:
  `GET` and `PATCH /zones/$ZONE_ID/settings/site_insights_sharing`. Terraform:
  `cloudflare_zone_setting` with that `setting_id`.
- The setting covers all insights, all participating recipients (not named) and
  Cloudflare verification.
- Shared domain-level data: traffic and response summaries, content and security
  categories, registration date. Shared page-level data: canonical host and path,
  estimated requests, bot-score shares, country and device breakdowns, content
  fingerprints, change indicators. The verifier may render JavaScript.
- `Cloudflare-Verifier` ignores wildcard disallows. Pages are excluded only when
  the verifier is blocked by a WAF rule, or by robots rules aimed at its own
  user agent.
- Query strings are stripped. Personal and one-time URLs are filtered on a best
  effort basis. Turning the setting OFF does not recall data already shared and
  does not block crawlers.
- The page states no dates and no plan tiers. The 2026-12-08 (new zones) and
  2027-01-15 (existing zones) dates come from the issue and the blog post. They
  must be re-confirmed against the blog post in the report.

### Deployed state checked:

- `mctl_list_services(team=admins)`: complete and Synced. `mctl-web` 7.25.1
  serves hosts `mctl.ai` and `mctl.ru`. `mctl-docs` 0.1.74 serves `docs.mctl.ai`.
  Also deployed: `mctl-design` (`ui.mctl.ai`), `mctl-support` (`support.mctl.ai`)
  and `umami` 3.4.0 (`stats.mctl.ai`). This confirms that public marketing and
  docs hosts share the `mctl.ai` zone with service hosts.
- `$MCTL_GITOPS_ROOT` `platform-gitops/services/` holds tenant directories
  `admins`, `karabu`, `labs`, `namax66`, `redloop`. Tenant services on
  `*.mctl.ai` are therefore in the same zone. Their names are not reproduced in
  the public report.
- `academy.mctl.ai`, `tg.mctl.ai`, `alice.mctl.ai`: hosting tenants were not
  looked up in this run. They resolve under the `mctl.ai` zone by name. The owning
  service was not checked.
- Live Cloudflare `site_insights_sharing` value for any zone: **CANNOT_OBSERVE**.
  No Cloudflare read tool is available to this run, and no read was attempted
  with any credential.
- Full account zone list: **CANNOT_OBSERVE** beyond the four IDs in
  `tokens/manifest.tf`.
- Provider 5.24.0 acceptance of `site_insights_sharing`: **CANNOT_OBSERVE**. No
  plan was run.

## Proposed solution

The implementer delivers one research report and one small reference model in
`mctlhq/.github`. Nothing is written to mctl-gitops or Cloudflare.

### 1. Report `docs/spikes/ai-discovery-privacy-readiness.md`

The report has these sections, in order:

1. **Non-claims and evidence tags**, using the `edge-config-kv-instant.md`
   vocabulary, plus `CANNOT_OBSERVE`.
2. **Evidence pins**: .github and mctl-gitops commits, documentation URLs with
   read date.
3. **Feature facts**: the list above, each item with a source and the date it
   was read. Zone-wide scope, no recall on OFF, best-effort filtering and
   domain-level aggregate exposure are stated explicitly.
4. **Sanitized zone-policy matrix**: one row per zone, with columns zone, IaC
   owner, host classes (counts only), live value, proposed value, reason,
   evidence, residual risk. The initial proposal, to be re-verified by the
   implementer:

   | Zone | IaC owner | Host classes | Live value | Proposed | Reason |
   | --- | --- | --- | --- | --- | --- |
   | mctl.ai | `zones/mctl-ai` | mixed: public product/docs sites, tenant wildcard, auth/API/ops/service hosts | CANNOT_OBSERVE | **OFF** | Mixed zone. Domain-level aggregates cover tenant and service traffic. No reviewed exclusion evidence or risk acceptance. The growth upside is unproven. |
   | mctl.me | `zones/mctl-me` via `modules/zone-baseline` | redirect-only (apex 301, allowlisted subdomain 301, all other hosts 403) | CANNOT_OBSERVE | **OFF** | No indexable content, so no discovery value. Sharing would only describe scanner and redirect traffic. |
   | mctl.ru | `zones/mctl-ru` via `modules/zone-baseline` | redirect-only (same pattern) | CANNOT_OBSERVE | **OFF** | Same as mctl.me. |
   | dmitriimashkov.com | none (decision 10, manual) | personal portfolio, owned separately | CANNOT_OBSERVE | **BLOCKED** | Audit authorization from the owner is required. Any value is a manual action, outside drift. Portfolio#231 is the MCP baseline if authorized. |
   | other zones on the account (if any) | unknown | unknown | CANNOT_OBSERVE | **BLOCKED** | Unknown coverage is a blocker, not permission. |

   ON for `mctl.ai` is offered only as a conditional option: "ON only with (a) WAF
   exclusion of `Cloudflare-Verifier` on every non-public host class, proven on
   synthetic routes, (b) written owner risk acceptance of the domain-level
   aggregates that remain, and (c) contract and privacy review of tenant-host
   metadata".
5. **Exclusion analysis**. The report covers four points:
   - why `robots.txt` with a wildcard `Disallow` is insufficient;
   - why `noindex.tf` does not help (noindex is not exclusion);
   - a candidate WAF rule `(http.user_agent contains "Cloudflare-Verifier" and
     not http.host in {<public allowlist>})` → `block`, built as a positive
     public allowlist so the tenant wildcard is excluded by default;
   - its interaction with `modules/spoofed-crawlers` and with the 2026-10-29
     lesson about user-initiated agents.

   No internal host list is published. The allowlist contains only the five
   public property hosts already named in #349.
6. **Provider and privacy gap list**: provider 5.24.0 schema support, live read,
   full zone list, the verifier's bot classification, whether aggregates cover
   blocked hosts, contract terms, sensitive identifiers in URL paths (a
   path-pattern audit by class), and the effect of query stripping on tokens in
   paths.
7. **Review-only IaC diff and rollback**, as fenced blocks. The diff adds a new
   `zones/mctl-ai/insights.tf` and a `site_insights_sharing` resource in
   `modules/zone-baseline/main.tf`, following the `tls.tf` pattern:

   ```hcl
   resource "cloudflare_zone_setting" "site_insights_sharing" {
     zone_id    = local.zone_id
     setting_id = "site_insights_sharing"
     value      = "off"
   }
   ```

   Procedure: read the live value with the plan identity; if the live value is
   already the proposed value, import and show a zero-diff plan; otherwise make
   the value change the only change in the plan; dispatch `cloudflare-apply.yml`
   only after owner approval of the exact digest. Rollback: revert the commit and
   re-apply the previous value. To return to "unmanaged", `tofu state rm` through
   a reviewed removal. Rolling an ON back to OFF stops new sharing but cannot
   recall data already shared. This asymmetry is stated in the report.
   `dmitriimashkov.com` gets a manual-procedure note only.
8. **Measurement plan**: reuse #349 G0/G4 like-for-like 28-day complete windows,
   the mctl-web#215 frozen prompt panel (mention, citation and referral rates
   with valid denominators), GSC per property and #433 attribution. Compare
   pre and post only for zones where sharing is actually ON and observed.
   Confounders and costs are listed. Measuring OFF zones produces no claim.
   Priority order if ON: academy.mctl.ai, mctl.ai, then tg, alice and docs.
9. **Owner decision request**: one line per zone (approve OFF, approve
   conditional ON, or authorize audit), decision target 2027-01-08, default
   start 2027-01-15, with an explicit note that existing gates
   (plan → independent review → approval → controlled apply) remain.

### 2. Reference model `docs/spikes/ai-discovery-privacy-readiness/`

A stdlib-only `model.py`, run with `python3 -I`, contains:

- `classify_zone(zone) -> "ON" | "OFF" | "BLOCKED"`. Rules: an unknown host class
  or an unobserved live value with no inventory gives BLOCKED. A mixed zone gives
  OFF unless `exclusion_evidence` and `risk_acceptance` are both present.
  Public-only gives ON only with `risk_acceptance`. A zone with no indexable
  content gives OFF.
- `verifier_excluded(host, robots, waf_rules)`: shows that a wildcard
  `Disallow` alone does not exclude the verifier, a UA-specific robots group
  does, and a WAF block does.
- `spoofed_crawler_matches(ua)`, mirroring the fragment list in
  `modules/spoofed-crawlers/main.tf` at the pinned commit, to show that
  `Cloudflare-Verifier` is not matched.

`fixtures/zones.json` holds the sanitized matrix input, with host classes and
counts but no host names beyond the five public properties.
`tests/test_model.py` asserts the matrix in the report equals the model output.
Add the directory to the `paths:` filters and add a run step in
`.github/workflows/workflow-tests.yml`. Add one "# Spikes" line to `AGENTS.md`.

Why a model at all: it makes the "unknown is never permission" rule and the
wildcard-robots fact executable and reviewable, following repository convention.
It touches no live system.

## Alternatives

- **Commit the IaC change to mctl-gitops directly** (declare `off` in every root
  now). Rejected: the owner GO forbids production changes and apply. The live
  value is not observed. Import-first/zero-diff in `infrastructure/cloudflare/README.md`
  requires reading the live value first. The diff stays review-only in the report.
- **Turn the setting ON for `mctl.ai` and rely on robots.txt/noindex for private
  hosts.** Rejected: per the documentation the verifier ignores wildcard
  disallows, noindex is not exclusion, and domain-level aggregates cover the
  whole zone, including tenant traffic. This conflicts with "unknown coverage is
  a blocker".
- **Move the public sites to a separate public-only zone so they can be ON.**
  Deferred: a DNS, TLS, origin-certificate (#1153) and Edge Independence (#462)
  change cannot be reviewed and safely done before 2027-01-15. It is recorded as
  a follow-up option in the decision request only.
- **Add a roadmap work item to `organic-discovery-growth.yaml`.** Rejected: the
  addendum says no new growth work item and no roadmap apply. The report links
  to `od-0-baseline` / `od-6-ai-discovery` in prose.

## Platform impact

- **Migrations:** none. No production, IaC, manifest or runtime change.
  Repository additions only: one markdown report, one stdlib model with
  fixtures and tests, one CI path and step, one `AGENTS.md` line.
- **Backward compatibility:** not applicable. The CI addition runs only on its
  own path.
- **Resources and cost:** none beyond CI seconds. No paid service.
- **Risks and mitigations:**
  - *Leaking an internal inventory through a public report.* Mitigation: host
    classes and counts only. The model fixtures are restricted to the five
    public hosts. A test fails if a fixture contains an unknown host name.
  - *Treating the doc-sourced dates or behaviour as verified.* Mitigation: every
    fact is tagged with a source and read date. Provider support, live values
    and the zone list stay CANNOT_OBSERVE until read with authorization.
  - *A future verifier WAF rule breaking MCP connectors (the 2026-10-29
    precedent).* Mitigation: the candidate rule matches only the
    `Cloudflare-Verifier` UA and uses a positive allowlist. Testing is on
    synthetic routes only, and the report flags the precedent.
  - *Missing the deadline by default.* Mitigation: the decision request leads
    with the dates. A zone with no owner decision stays at the proposed OFF or
    BLOCKED, which means the owner must act before 2027-01-15 to avoid the
    default. The report says so.
