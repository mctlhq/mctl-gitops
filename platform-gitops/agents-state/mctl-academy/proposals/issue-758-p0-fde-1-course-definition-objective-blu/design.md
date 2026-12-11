# Design: issue-758-p0-fde-1-course-definition-objective-blu

## Amendment: selected design and implementation boundaries

This amendment selects alternative B as the design. The
original alternative-A analysis below is retained as historical context,
not instructions. `tests/llms-txt.test.mjs:645-654` currently adds each
`prepares_for` to forbidden certification names, and the generated
`/llms.txt` emits the course title. Using the title as `prepares_for`
therefore makes the course title a forbidden name.

- Use the explicit independent discriminator with absent `prepares_for`.
  Certification remains the legacy default when the discriminator is
  absent; extend schema and lint with track-aware validation. Audit
  consumers of both fields, including generated artifacts, web/API/MCP
  catalogs, SEO/llms.txt, sitemap, source tools and tests. The
  certification naming scanner keeps scanning the public text of every
  course, independent ones included. The only difference is that an
  independent course has no `prepares_for`, so it adds no name to the
  forbidden list and its own title is allowed. Keep the existing
  negative fixtures and add one more: an independent course whose public
  text contains a vendor certification name must fail. Do not weaken
  existing certification guardrails.
- Put "Independent MCTL training track. Not a certification." into the
  public vendor-neutral summary using the existing public projection,
  or a reviewed equally narrow projection if needed. Confirm the
  rendered web course, MCP tool output and served llms.txt; test that
  private metadata remains absent. Use a fixture with one published
  question, because the empty course is in none of these places.
- Leave an independent course with no published questions out of the
  generated catalog, and with it out of the web and MCP catalog, sitemap,
  `/llms.txt` and course page. One rule in `scripts/build-content-bundle.mjs`
  on `track` and the published count; no flag and no merge-order condition.
  Certification courses keep "Coming soon". This replaces the "user-visible
  effect" and the zero-question bundle test described further below.
- Add a fail-closed selector for unscoped FDE replenishment before the
  first public question, with explicit opt-in for later general runs.
  Test a course with one published item as a denied unscoped target;
  explicit scope must not bypass evidence or ownership.
- Keep the evidence discovery/link step distinct from source admission.
  For D1/D5/D8 record owner, licence, retention, review and coverage
  for a separate FDE-1b work item; held objectives remain unavailable
  until verified. Verify claims on pinned Academy main. Preserve the
  no-live-deploy, no-question and no-new-source FDE-1 boundaries.
- FDE-2 target is 80, with PR cap 20: 16 + 20 + 20 + 20 + 4. The last
  24 cover the two remaining evidence-gated batches across D1/D5/D8.
  Balance each objective/domain using actual reviewed evidence; no
  quota padding. Coordinate #749, but allow manually verified balanced
  option positions if the safety checks are independently satisfied.

## Current state

Baseline: `mctlhq/mctl-academy` main at `49b8fb4ed1ebd8447d7105c91c7972ce8d4445e7`,
`package.json` version `0.1.129`.

### Course metadata and the lint

- `content/courses/*.yaml` is the only course catalog. There are 7 courses
  today, **all with exactly 4 domains**. An 8-domain course has never gone
  through the lint, bundle, UI or MCP catalog.
- `content/schemas/course.schema.json` requires `prepares_for`
  (minLength 3), `title`, `description`, `mock`
  (`question_count` 5..100, `time_limit_minutes` 5..180) and `domains`
  (`id` `^domain-[1-9][0-9]*$`, `weight` 1..100, `mock_questions` 1..50). Eight
  domains, a 40-question mock and 80 minutes fit with no schema change.
- `scripts/validate-content.mjs:97-116` `courseVendorNames()`. Every word
  of `prepares_for` that is not in `title` is treated as a vendor name. So is
  every party after "sponsored by" in `disclaimer.short`. Lines 143-175 then
  reject a `summary`, domain title or objective title that contains any of
  those words, or the whole `prepares_for` string. Lines 191-196 require
  weights to sum to 100 and `mock_questions` to sum to `mock.question_count`.
  Objective ids go into one global set (`allKnownObjectives`).
- `LEGAL.md` lists seven Nebius certification names and confines them to
  `prepares_for` / `description` / `disclaimer`. It has no rule for a course
  that prepares for no certification.

### Coverage plans and sources

- `content/schemas/coverage.schema.json` and `validate-content.mjs:312-366`.
  Each objective is listed once with `status` open|held and `strength`
  strong|partial|missing (missing forces held, open needs at least one
  source, at most 4 sources). Every URL must be allowlisted and either
  captured (`existing:` must resolve to a record with the same URL) or in
  `content/capture-manifest.yaml`.
- `scripts/lib/content-model.mjs:35-58` `ALLOWED_SOURCES`:
  `docs.tokenfactory.nebius.com`, `docs.nebius.com`,
  `huggingface.co/docs/lerobot/`, `docs.tavily.com` (path pattern) and
  pinned `raw.githubusercontent.com/nebius/nebius-physical-ai/<sha>/docs/`.
  **No vendor-neutral host is allowlisted.**
- `scripts/capture-source.mjs:73` fetches with
  `accept: text/markdown, text/plain, text/html`. PDF sources (for example
  the NIST AI RMF PDF) cannot be captured without a pipeline change.
- `SOURCES.md` "Adding a source" requires an allowlist PR, a retention-terms
  review and a stated scope. Capture happens only through
  `capture-sources.yml`. Hand-written hashes are forbidden (#140, #141).
- Source records carry global `objectives` and an optional course-aware
  `coverage` list. The lint does not tie a question's objective to its
  source's objectives, so FDE questions can cite existing records. Adding a
  `coverage` row to a record is a hand edit that changes no bytes
  (`content/capture-manifest.yaml` header).

### Discovery and replenishment

- `scripts/discover-docs.mjs:63-65` polls exactly three vendor indexes
  (Token Factory, docs.nebius.com, Tavily `llms.txt`).
  `COURSE_PRIMARY_HOST` (lines 184-191) has one entry per course and only
  ranks pages. A missing entry just gives no host bonus.
- `scripts/replenish-prepare.mjs:116-126`: an unscoped run targets only
  courses with at least one published question. A course with none is
  reachable only through an explicit `course` input
  (`content-replenish.yml:79-84`).

### Bundle, catalog, SEO, mock

- `scripts/build-content-bundle.mjs:108-131` emits the catalog: `id`, `title`,
  `summary`, `publishedQuestionCount`, `available = count > 0`, and `mock`
  with per-domain titles and quotas. `prepares_for`/`description`/`disclaimer`
  are excluded and asserted absent in `tests/build-content-bundle.test.mjs:324-328`
  and `client/src/services/__tests__/contentBundle.test.ts:39`. Lines 213-219
  add every catalog course to `client/public/sitemap.xml` (priority 0.7 when
  unavailable).
- `client/src/seo/courseMeta.mjs:85-120` `courseHeadMeta()`: an unavailable
  course gets the title "<title> — Coming soon", the `summary` as
  description, and a schema.org `Course` JSON-LD. The page stays indexable.
- `client/src/exam/selectMockQuestions.ts` fills each domain's
  `mockQuestions` from its own pool and returns a typed `shortfall` instead
  of under-filling. `MockStartScreen.vue:89-101` renders "Full mock not
  available for this course yet" with per-domain counts. FDE needs no change
  here.
- `server/academy/catalog.mjs:113-156` validates and freezes the generated
  catalog for the MCP surface (`available` must equal `count > 0`). It
  handles any domain count.
- `client/src/components/courseGlyphs.ts:130-131` falls back to a default
  glyph for an unknown course id.
- I searched client and server for hard-coded four-domain assumptions
  (`domains[`, `length === 4`, `[1-4]`). The only hit is
  `PracticeContent.vue:207`, which maps keys 1-4 to the four **options**,
  not domains. No four-domain assumption was found in code.

### Lessons

- `content/schemas/lesson.schema.json:28-33`: `domain` is an enum
  `domain-1`..`domain-4`, `objective` matches `^domain-[1-4]/`, and there is
  no `course_id`. No `content/lessons/` directory exists. This schema cannot
  hold a lesson for FDE domains 5-8, and it cannot tell courses apart.

### Governance

- `.github/CODEOWNERS`: `/content/`, `/content/schemas/`, `/SOURCES.md`,
  `/LEGAL.md`, `/CONTENT-POLICY.md` and `/.github/workflows/` need `@mashkovd`.
- `CONTRIBUTING.md:90` caps content PRs at 20 questions.
  `docs/content-operations.md:253-283` is the manual flow: capture, author
  `review_ready`, lint, `verify:evidence` with R2, an independent reviewer
  receipt with the `questionFingerprint`, `promote:questions --review-file`,
  rebuild.
- `scripts/lib/content-model.mjs:129-213` loads committed receipts from
  `docs/content/*-review.json`. `CONTENT-POLICY.md` requires
  `reviewed.content_sha256` for agent approval.
- `scripts/content-quality-report.mjs` checks correct-longest and similar
  cues, but **not the stored answer position** (#749).
- Published bank on main: builder 90, web-search 54, cloudops 35,
  infrastructure 29, leader 39, solutions architect 22, physical-ai 43.

### Related work (no duplication)

- #757 (parent) fixes the domain names, quotas and the 80-minute mock.
- #634 / #710: the server session runtime and mock-exam policy. FDE-3 must
  plug into it and must not add its own session code. FDE-1 touches neither.
- #749: answer-position skew. FDE-2 should adopt its lint or warning when it
  lands.

### Deployed state checked

- `mctl_get_service_status(team=labs, service=mctl-academy)`: Argo CD app
  `labs-mctl-academy` Healthy/Synced, image tag `0.1.129`, host
  `academy.mctl.ai`, port 8080, `hasDatabase: true`. The deployed tag matches
  the clone's `package.json` version, so the clone reflects production code.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`: `image.tag
  "0.1.129"` with a pinned digest, ingress host `academy.mctl.ai`,
  `env: APP_ENV: production`. FDE-1 needs no deployed-config change. The
  course ships inside the image as generated JSON.
- Candidate hosts were probed with HTTP GET on 2026-12-06. Results are in
  the candidate table below. Licences were read from the hosts' own
  statements only where stated, and everything else is marked "to verify".
  I did not observe the live course catalog. I used the repository count.

## Proposed solution

### 1. Course map — `content/courses/forward-deployed-ai-engineer.yaml` (new)

```yaml
schema_version: 1
id: forward-deployed-ai-engineer
prepares_for: "Forward-Deployed AI Engineer"   # equals title: independent track, no certification
title: "Forward-Deployed AI Engineer"
description: "An independent mctl Academy career-preparation track for engineers who take AI systems from customer discovery to measurable production deployment. It is not a certification and does not prepare for any vendor exam. Scenario questions on scoping and sizing, system design, retrieval and document pipelines, agents and MCP integration, evaluation, security, production operations and handoff."
summary: "Take AI systems from a customer's problem to a measured production deployment: scope, design, integrate, evaluate, secure, run and hand over."
disclaimer:
  short: "Independent mctl Academy track. Not a certification; no employer or vendor endorses it."
  full: "mctl Academy is an independent study tool. This track was designed by mctl Academy. It is not a certification, it does not reproduce or predict any employer's interview or any exam, and completing it confers no credential."
mock: { question_count: 40, time_limit_minutes: 80, disclose_bank_size: true }
```

`prepares_for` equals `title`, so `courseVendorNames` derives no words from
it. The short disclaimer avoids "sponsored by", so the regex at
`validate-content.mjs:110` adds no parties. The only remaining constraint is
the existing one: summary, domain and objective titles must not contain the
full string "Forward-Deployed AI Engineer". The `summary` above follows that.

Domains and objectives (original wording). Weights, mock quotas and MVP bank
targets are from #757.

| Domain | Title | Weight | Mock | MVP bank |
|---|---|---:|---:|---:|
| domain-1 | Customer discovery and business value | 15 | 6 | 12 |
| domain-2 | AI system design and architecture | 20 | 8 | 16 |
| domain-3 | Data, retrieval and document intelligence | 15 | 6 | 12 |
| domain-4 | Agents, MCP and enterprise integration | 15 | 6 | 12 |
| domain-5 | Evaluation and human-in-the-loop | 10 | 4 | 8 |
| domain-6 | Security and governance | 10 | 4 | 8 |
| domain-7 | Production deployment and economics | 10 | 4 | 8 |
| domain-8 | Adoption, communication and handoff | 5 | 2 | 4 |
| | **Total** | **100** | **40** | **80** |

The MVP bank target (80) and full-bank target (300: 45/60/45/45/30/30/30/15)
are authoring plans recorded in the coverage doc. The course schema has no
field for them, and none is added.

### 2. Objective blueprint and source matrix — `content/coverage/forward-deployed-ai-engineer.yaml` (new)

Every URL below is an existing record with `status: current` (verified in the
clone). No capture is needed. S = strong, P = partial, M = missing (held).

| Objective id | Title | Str. | Status | Existing sources (`existing:` id → URL) |
|---|---|---|---|---|
| domain-1/fde-workload-sizing | Estimating request volume, token throughput and rate-limit headroom for a proposed use case | P | open | src-rate-limits → docs.tokenfactory.nebius.com/ai-models-inference/rate-limits.md; src-recovery-capacity → …/dedicated-endpoints/capacity-and-scaling.md |
| domain-1/fde-cost-value-estimate | Estimating running cost from documented billing models and weighing it against the value of the task | P | open | src-recovery-consumption → …/other-capabilities/billing-new.md; src-recovery-billing → …/dedicated-endpoints/billing-policy.md; src-nb-signup-billing-budgets → docs.nebius.com/signup-billing/budgets.md |
| domain-1/fde-success-criteria | Agreeing measurable success, quality and latency criteria before building | M | held | — |
| domain-1/fde-approach-selection | Choosing between deterministic code, a classic ML model and an LLM for a task | M | held | — |
| domain-1/fde-discovery-constraints | Surfacing data access, compliance and integration constraints during discovery | M | held | — |
| domain-2/fde-model-serving-choice | Choosing shared serverless inference or a dedicated endpoint for a workload | S | open | src-inference-overview; src-recovery-endpoint; src-recovery-best-practice; src-recovery-planes |
| domain-2/fde-structured-outputs | Constraining model output with JSON schemas for downstream systems | S | open | src-structured-output → …/ai-models-inference/json.md |
| domain-2/fde-tool-calling-design | Designing tool-calling contracts between a model and enterprise systems | S | open | src-function-calling → …/ai-models-inference/function-calling.md |
| domain-2/fde-multi-model-routing | Routing requests across models by capability, cost and latency | P | open | src-recovery-models → …/api-reference/models/list-models.md; src-inference-overview |
| domain-2/fde-capacity-scaling | Planning capacity and autoscaling for inference traffic | S | open | src-recovery-capacity; src-rate-limits |
| domain-2/fde-adaptation-choice | Deciding when fine-tuning or adapter weights beat prompting alone | P | open | src-supervised-fine-tuning → …/post-training/how-to-fine-tune.md; src-recovery-lora → …/post-training/merge-moe-lora-weights.md |
| domain-3/fde-embeddings-retrieval | Building retrieval over enterprise content with embeddings | P | open | src-recovery-embedding → …/api-reference/inference/create-embeddings.md |
| domain-3/fde-reranking | Adding a reranking stage to improve retrieval precision | P | open | src-recovery-rerank → …/api-reference/inference/rerank-documents.md |
| domain-3/fde-web-grounding | Grounding answers in live web content with search and extraction | S | open | src-tv-bp-search → docs.tavily.com/documentation/best-practices/best-practices-search.md; src-tv-bp-extract → …/best-practices-extract.md; src-tv-api-extract → …/api-reference/endpoint/extract.md |
| domain-3/fde-data-preparation | Preparing and processing datasets for adaptation and batch workloads | S | open | src-recovery-datasets; src-recovery-processing; src-recovery-data-lab |
| domain-3/fde-document-extraction | Extracting schema-validated fields from documents for downstream use | P | open | src-structured-output (schema validation only; OCR/vision routing, field provenance and calibrated confidence are not documented) |
| domain-3/fde-permission-aware-retrieval | Enforcing source permissions on retrieval results | M | held | — |
| domain-4/fde-agent-tool-loop | Structuring an agent's tool-call loop and its stopping conditions | P | open | src-function-calling; src-tv-agents → docs.tavily.com/agents.md |
| domain-4/fde-mcp-integration | Exposing capabilities to agents through MCP servers | P | open | src-tv-mcp → docs.tavily.com/documentation/mcp.md |
| domain-4/fde-mcp-authorization | Authorizing MCP clients with scoped, delegated access | M | held | — (candidate C1) |
| domain-4/fde-agent-sandboxing | Running agent-generated code in isolated sandboxes | P | open | src-recovery-sandbox → …/sandboxes/overview.md |
| domain-4/fde-framework-integration | Integrating model APIs with existing agent frameworks and SDKs | P | open | src-integrations-overview → …/integrations/overview.md |
| domain-5/fde-experiment-tracking | Tracking evaluation runs, parameters and metrics for comparison | P | open | src-pa-mlflow-index → docs.nebius.com/mlflow/index.md; src-pa-mlflow-quickstart |
| domain-5/fde-model-comparison | Comparing models and prompts side by side before committing | P | open | src-recovery-playground → …/ai-models-inference/playground.md |
| domain-5/fde-eval-regression | Building evaluation sets and regression checks from real corrections | M | held | — |
| domain-5/fde-human-review | Routing low-confidence outputs to human review and approval | M | held | — |
| domain-6/fde-secrets-keys | Managing API keys and secrets for AI services | S | open | src-tv-bp-api-keys; src-nb-mysterybox-kubernetes; src-nb-kms-manage-rotate |
| domain-6/fde-least-privilege | Granting least-privilege access with service accounts, groups and projects | S | open | src-nb-iam-service-accounts-manage; src-nb-iam-authorization-groups-manage; src-recovery-orgs |
| domain-6/fde-audit-trails | Recording and reviewing audit trails for AI workloads | S | open | src-nb-audit-logs-index → docs.nebius.com/audit-logs/index.md |
| domain-6/fde-data-protection | Protecting data with encryption and documented deletion commitments | S | open | src-nb-security-encryption; src-nb-overview-data-deletion |
| domain-6/fde-prompt-injection | Mitigating prompt injection and excessive agency in tool-using agents | M | held | — (candidates C1, C2) |
| domain-7/fde-endpoint-lifecycle | Operating endpoint lifecycle, status and safe updates | S | open | src-endpoint-lifecycle; src-dedicated-deploy-api |
| domain-7/fde-rate-limit-resilience | Handling rate limits, retries and backpressure in production | S | open | src-rate-limits; src-tv-rate-limits → docs.tavily.com/documentation/rate-limits.md |
| domain-7/fde-serving-observability | Monitoring serving health, latency and errors | P | open | src-pa-serverless-monitoring → docs.nebius.com/serverless/monitoring.md; src-nb-observability |
| domain-7/fde-cost-governance | Controlling spend with budgets, usage export and billing models | S | open | src-nb-signup-billing-budgets; src-nb-signup-billing-usage-export; src-recovery-consumption |
| domain-7/fde-progressive-rollout | Rolling out changes gradually with shadow and canary traffic | M | held | — (candidate C5) |
| domain-8/fde-team-onboarding | Onboarding customer teams with projects, roles and single sign-on | P | open | src-recovery-orgs → …/team-access/org-projects.md; src-nb-iam-federations-saml-sso |
| domain-8/fde-operational-handoff | Handing over a deployment with clear support paths and responsibilities | P | open | src-nb-overview-support → docs.nebius.com/overview/support.md |
| domain-8/fde-adoption-measurement | Measuring adoption and usage after launch | M | held | — |

Totals: 39 objectives. 13 strong, 16 partial, 10 missing/held. 29 open.

Quota feasibility on today's allowlist (open objectives / pages → MVP target):
D1 2 obj / 5 pages → 12 (**at risk**: 6 items per objective on billing and
rate-limit pages). D2 6 / 11 → 16 (ok). D3 5 / 9 → 12 (ok). D4 4 / 5 → 12
(tight). D5 2 / 3 → 8 (**at risk**). D6 4 / 9 → 8 (ok). D7 4 / 9 → 8 (ok).
D8 2 / 3 → 4 (**weak**). Without the mock's D1 (6) and D5 (4) quotas
filled, `selectMockQuestions` reports a shortfall. That is correct
behaviour, not a defect.

Duplicate records point to the same URL (`src-rate-limits`/`src-recovery-limits`,
`src-function-calling`/`src-recovery-tools`, `src-structured-output`/`src-recovery-json`,
`src-recovery-playground`/`src-ld-playground`). The coverage plan names one
of each. Cleaning up the duplicates is not in scope.

`src-recovery-deprecation` (an August 2026 notice) is not used: it is a
dated, volatile page.

### 3. Candidate new hosts (FDE-1b; **not** added by FDE-1)

These go only in `docs/content/forward-deployed-ai-engineer-coverage.md`. Each
needs its own allowlist PR with a retention review under `SOURCES.md`, owner
approval, an `ALLOWED_SOURCES` entry with `pathPattern`, and a decision
on whether discovery polls it.

| # | Host / example URL (HTTP observed 2026-12-06) | Would unblock | Licence / terms (as stated or to verify) | Capture fit |
|---|---|---|---|---|
| C1 | `modelcontextprotocol.io` — `/specification/2026-07-28/basic/authorization/index.md` (200, text/markdown), `/specification/2026-07-28/server/tools.md` (200), `/docs/2026-07-28/tutorials/security/security_best_practices.md` (listed in `/llms.txt`) | fde-mcp-authorization, fde-mcp-integration (S), fde-prompt-injection (P) | Repo LICENSE: specs Apache-2.0 (MIT for unrelicensed contributions), docs CC-BY-4.0 | Good: `.md` twins and `llms.txt`. Scope to one dated spec version so pages cannot move. |
| C2 | `genai.owasp.org` — `/llm-top-10/`, `/llmrisk/llm01-prompt-injection/`, `/llmrisk/llm062025-excessive-agency/` (200, text/html) | fde-prompt-injection, part of fde-human-review | Page footer: CC BY-SA 4.0 (ShareAlike: verify excerpt obligations) | Weak: HTML only, no `.md` twin, so the hash covers navigation chrome (same problem as the Isaac candidates in SOURCES.md) |
| C3 | `opentelemetry.io` — `/docs/specs/semconv/gen-ai/` (200 html); `/llms.txt` (200); `.md` twin of `gen-ai-spans` 404 | fde-serving-observability (S) | To verify | Medium: `llms.txt` exists, but the twin was not found for the probed page |
| C4 | `airc.nist.gov` / `nvlpubs.nist.gov` — `/airmf-resources/airmf/` (200 html); `NIST.AI.100-1.pdf`, `NIST.AI.600-1.pdf` (200 pdf) | fde-eval-regression, fde-success-criteria, governance framing | To verify (US government work) | PDFs not capturable (`capture-source.mjs:73` accept header); HTML pages only |
| C5 | `sre.google` — `/sre-book/table-of-contents/` (200 html) | fde-progressive-rollout, fde-operational-handoff | To verify (believed CC BY-NC-ND) | Weak: HTML only |
| C6 | `www.finops.org` — `/framework/` (200 html) | fde-cost-value-estimate (neutral framing) | To verify | Weak: HTML only |

No candidate was found for `fde-approach-selection`, `fde-discovery-constraints`,
`fde-permission-aware-retrieval` or `fde-adoption-measurement`. They stay held.
No evidence is invented for them. Recommended order for the owner:
**C1 first** (best capture fit, unblocks domain 4 and part of 6), then C2 or C3.

### 4. Policy and docs

- `LEGAL.md`: add an "Independent tracks" section. A course designed by mctl
  Academy prepares for no certification. Its `prepares_for` repeats its
  title. Its disclaimer must say it is not a certification and confers no
  credential. It must not claim to reproduce any employer's interview.
- `SOURCES.md`: add a course-specific matrix row for
  `forward-deployed-ai-engineer`. Primary `docs.tokenfactory.nebius.com`,
  secondary `docs.nebius.com` and `docs.tavily.com`, excluded: pricing tables,
  certification exam guides, and the article screenshots referenced in #757.
  No allowlist table row changes.
- `docs/content/forward-deployed-ai-engineer-coverage.md`: counts, at-risk
  domains, candidate hosts (section 3), bank targets (MVP 80, full 300 per
  domain), and FDE-2 batch plan.

### 5. Discovery

Add `"forward-deployed-ai-engineer": "docs.tokenfactory.nebius.com"` to
`COURSE_PRIMARY_HOST` (`scripts/discover-docs.mjs:184`). This only changes
ranking. No index is added. Automated replenishment stays off for the course
until it has published content (existing `replenish-prepare.mjs` rule). The
owner decides scoped runs in FDE-2.

### 6. Tests (in the same PR)

- `tests/content-lint.test.mjs`: an eight-domain, non-certification course
  with `prepares_for === title` and a disclaimer without "sponsored by"
  passes. The same course with a summary containing the title fails. A
  weight sum other than 100 and a mock sum other than 40 fail.
- `tests/build-content-bundle.test.mjs`: an eight-domain course is emitted
  with 8 `mock.domains`, `available: false`, no `prepares_for`, and appears
  in the sitemap.
- `client/src/exam/__tests__/selectMockQuestions.test.ts`: an eight-domain
  config with the 6/8/6/6/4/4/4/2 quotas selects 40 unique questions when
  pools suffice, and reports the exact domain shortfall when domain-8 has 1.

### FDE-2 / FDE-3 / FDE-4 readiness

- **FDE-2** (questions) can start on the 29 open objectives right after FDE-1
  merges: at most 20 items per PR, `review_ready`, `verify:evidence` with R2,
  an independent reviewer receipt pinned to `content_sha256`, and
  `promote:questions`. Suggested batches: B1 D2 (16), B2 D3+D6 (20), B3
  D4+D7 (20), B4 D1+D5+D8 (up to 20, gated by open question 1). Stored
  answer positions should be balanced per #749. Optionally add hand-edited
  `coverage` rows on the cited source records.
- **FDE-3** (mock and catalog): no FDE-specific code is expected.
  Availability is already computed by `selectMockQuestions` per domain. The
  server-side mock runtime is #710's. FDE-3 verifies and adds e2e coverage
  only.
- **FDE-4** (cases): needs `lesson.schema.json` v2 (or a separate case
  schema) with `course_id` and an unbounded `domain-[1-9][0-9]*` pattern.
  This is a schema change under CODEOWNERS and needs its own review.

## Alternatives

- **A (chosen): `prepares_for` = title, no schema change.** Smallest diff,
  reuses every check unchanged, and `prepares_for` never reaches the client.
  Downside: the field name still suggests a certification. `LEGAL.md`
  documents the convention.
- **B: make `prepares_for` optional and add `track: independent | certification`.**
  More explicit, and the lint could require the "not a certification"
  disclaimer for independent tracks. Dropped for FDE-1 because it changes
  `course.schema.json`, `courseVendorNames` and its tests for a single
  course. It can follow if the owner prefers (open question 2).
- **C: write held objectives so that existing Nebius pages "cover" them**
  (for example, teaching customer discovery from billing pages). Dropped. It
  turns weak evidence into strong-looking coverage, which the coverage plan
  exists to prevent. The Solutions Architect precedent reworded objectives
  to their *documented* scope. FDE keeps the epic's domain intent and holds
  what is undocumented.
- **D: add candidate hosts in FDE-1.** Dropped. The issue forbids allowlist
  changes in this stage, and each host needs its own retention review.

## Platform impact

- **Migrations:** none. No database, server, MCP or deployment change.
- **Backward compatibility:** additive. A new course id, new objective ids
  with an `fde-` prefix (no collision), and the generated catalog, bundle and
  sitemap gain one entry. Existing attempts are untouched.
- **User-visible effect:** a public "Coming soon" page at
  `/courses/forward-deployed-ai-engineer` and a sitemap entry after the next
  release. The owner may defer the merge (open question 3).
- **Resources:** the generated catalog grows by about 3 KB. No runtime cost.
- **Risks and mitigations:**
  - FDE-2 cannot reach the D1/D5/D8 quotas. The held/partial status makes
    this explicit, and the mock shows a shortfall instead of under-filling.
    The mitigation is FDE-1b host approvals.
  - The course looks vendor-flavoured. Questions test principles, never
    product names, in stems. C1 adds a neutral anchor.
  - The term "forward deployed engineer" is associated with one employer.
    The disclaimer disowns any employer endorsement and the owner confirms
    the title (open question 4).
  - Hidden four-domain UI layout assumptions (charts, grids) not caught by
    grep. The FDE-1 PR runs `npm run build:preview` and the existing e2e
    suite, and a reviewer checks the course page and the mock-shortfall
    screen at mobile width.
