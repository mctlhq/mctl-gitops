# Design: issue-967-epic-ai-native-system-design-independent

All code references are pinned to mctl-academy main `737d6b1de166e88459593fef28e87d7bd5862a40` (2026-12-19).
This is a research design. Nothing below is implemented by this proposal.

## Current state

### Content model and gate

- **Course metadata.** Course maps live in `content/courses/<id>.yaml` and are validated by
  `content/schemas/course.schema.json`.
  - `track: independent` forbids `prepares_for`.
  - It requires `summary` (must start "Independent MCTL training track. Not a certification."), `description`
    and `disclaimer.short/full`, each with the independent, not-a-certification and no-endorsement wording.
  - Domain ids must match `^domain-[1-9][0-9]*$`, and objective ids must match `^[a-z0-9][a-z0-9-]{1,62}$`.
  - `mock.question_count` is limited to 5..100 and `time_limit_minutes` to 5..180.
- **Course lint.** `scripts/validate-content.mjs` (around lines 140-210):
  - runs the vendor-neutral check on the title (independent tracks only), the summary, and every domain and
    objective title;
  - errors on `domain weights sum to X, expected 100`;
  - errors on `mock_questions sum to X but mock.question_count is Y`.
- **Reference track.** `content/courses/forward-deployed-ai-engineer.yaml` is the only independent track: 8
  domains, a 40/80 mock, objective prefix `fde-`, and **0 questions**. All 312 published questions belong to the
  seven other courses (`grep course_id content/questions/*.yaml`).
- **Question shape.** Example: `content/questions/q-039ec8a2d5f7.yaml`.
  - `objective` is `domain-N/<objective-id>`.
  - Four options, exactly one correct.
  - `evidence[]` entries carry `source_id`, an excerpt of 25 words or fewer, and `source_sha256`.
  - `authored.by: agent:*`.
  - `reviewed.content_sha256` pins the agent review (CONTENT-POLICY.md).
- **Coverage plans.** `content/schemas/coverage.schema.json`:
  - each objective is `open` or `held`;
  - an `open` objective needs at least one source URL;
  - `strength: missing` forces `held`.
  The FDE plan is `content/coverage/forward-deployed-ai-engineer.yaml`, explained in
  `docs/content/forward-deployed-ai-engineer-coverage.md` (13 strong, 16 partial, 10 held).
- **Eligibility.** The eligibility rule is `checkBundleEligibility` / `isEligibleForBundle` in
  `scripts/lib/content-model.mjs`. A question needs `reviewed`, a `current` (neither drifted nor deprecated)
  captured source, and a receipt under `docs/content/*-review.json` (`receiptProblems`).
- **Source allowlist.** `ALLOWED_SOURCES` in the same file admits only:
  - `docs.tokenfactory.nebius.com`;
  - `docs.nebius.com`;
  - `huggingface.co/docs/lerobot/`;
  - scoped `docs.tavily.com`;
  - pinned `raw.githubusercontent.com/nebius/nebius-physical-ai/<sha>/docs/...`.

  SOURCES.md "Adding a source" requires an allowlist PR, a retention-terms review and a stated scope. The only
  sanctioned way to mint a source record is the Capture sources workflow (`scripts/capture-source.mjs`).
  SOURCES.md "Explicitly not sources" excludes blogs, forums and videos.
- **Public visibility.** `scripts/build-content-bundle.mjs` (line 157 onward) filters out any
  `track === "independent"` course with zero published questions, so it is in no catalog, sitemap, `/llms.txt` or
  course page. This is pinned by `tests/build-content-bundle.test.mjs`:
  - "an independent course with no published question is in no public artefact";
  - "an independent course with one published question appears, with its eight domains".

  The first published question makes the course public in that same build.
- **Replenish runs.** `resolveScope` in `scripts/lib/content-model.mjs` (about line 407) never includes an
  independent track in an unscoped replenish run; a run must name the course.
- **Mock.** `client/src/exam/selectMockQuestions.ts` returns a typed `shortfall` per domain and never relaxes a
  quota.
  - `server/academy/mock-availability.mjs` serves `need`, `eligible` and `deficits` per domain.
  - `server/academy/catalog.mjs` reads only the generated `course-catalog.json`.
  - `docs/web-mock-sessions.md` documents the web mock routes behind `ACADEMY_MOCK_SESSIONS`.
- **Progress and attempts.** Migration `1754800000000_drop_attempt_course_id.mjs` removed `course_id` from
  `attempts`. Per-course progress is derived by intersecting attempts with the course's question ids, so a new
  course is isolated by construction. Attempts are immutable under content change (CLAUDE.md, PLAN.md §7/§9).
- **Adaptive practice.** There is no adaptive engine. The nearest feature is the per-domain study plan
  (`client/src/dashboard/StudyPlanSection.vue` calling `studyPlan` in `shared/progress.mjs`, flag
  `ACADEMY_STUDY_PLAN_WEB`). It works per course from the attempts, so a new course gets it without code.
- **Lessons and cases.** `content/schemas/lesson.schema.json` limits `domain` to the enum
  `domain-1`..`domain-4`, limits `objective` to `^domain-[1-4]/...`, and has no `course_id`. A six-domain course
  therefore cannot hold lessons or a capstone there today. FDE-4 (#761) owns that schema change, according to the
  FDE coverage doc.

### Related work (read with `gh issue view`)

- **#757 (open).** The FDE epic: 8 domains, 40/80 mock, MVP bank of 80. FDE-4 is the case library.
- **#758 (closed).** FDE-1 research. It produced the FDE course YAML and coverage plan.
- **#761 (open).** FDE-4: an original system-design case library, a seven-step response framework and grading
  rubrics.
- **mctlhq/.github#508 (open).** "spike(architecture): AI-Native System Design Maturity Assessment". Only its
  title was read and only themes are used. No findings are imported.

### Deployed state checked

- **`mctl_get_service_status(team=labs, service=mctl-academy)`.**
  - Argo CD app `labs-mctl-academy` is Healthy and Synced.
  - Image tag `0.1.182`, host `academy.mctl.ai`, port 8080, `base-service`, `hasDatabase: true`.
- **`$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`.**
  - Tag `0.1.182`; limits 500m CPU and 512Mi.
  - Flags on: `ACADEMY_MCP`, `ACADEMY_MCP_MOCK_AVAILABILITY`, `ACADEMY_STUDY_PLAN_WEB`, `ACADEMY_MCP_STUDY_PLAN`,
    `ACADEMY_SESSIONS`, `ACADEMY_MCP_SESSION_READ/WRITE`, `ACADEMY_MCP_PRACTICE_OPEN`, `ACADEMY_REVIEWER_LOGIN`,
    and others.
  - `ACADEMY_MOCK_SESSIONS` does **not** appear in the `env:` block that was read. The web mock is therefore the
    client-side mock in production, unless the flag is set elsewhere (not observed).
- **Not checked.** Live bundle contents and the course catalog served at runtime were not fetched. The FDE track's
  hidden state is inferred from the build rule plus zero FDE questions in the repo, not observed live.

### Market observations (WebFetch, accessed 2026-12-20)

| Offer | Audience | Format | Feedback | Public price | Date | Observed gap vs this course |
|---|---|---|---|---|---|---|
| DeepLearning.AI "Agentic AI" (deeplearning.ai/courses/agentic-ai) | Developers with intermediate Python | 31 videos, 7 code examples, 8 graded assignments, about 9h55m | Graded quizzes and code assignments (Pro only) | Free audit; Pro $25/mo annual or $30/mo monthly | "Updated Dec 14, 2026" | Builds agent workflows and evaluation; the page shows no scored failure-recovery or distributed-effects decisions |
| Educative "Grokking the Generative AI System Design Interview" | Software engineers, intermediate, interview prep | 73 lessons, 49 quizzes, 4 AI mock interviews, 21 design problems, about 4h | Instant quiz feedback; rubric-scored mock interviews | Subscription; structured data says $59/mo Unlimited; no per-course price | Published 2024-11-11, modified 2026-12-08 | Cases are product-shaped (ChatGPT, DALL-E, Sora). Lists "governed multistep workflows" and "budgeted research agents", which partially overlap; depth of failure recovery unknown |
| Full Stack LLM Bootcamp (fullstackdeeplearning.com/llm-bootcamp) | Python developers building LLM apps | Recorded 2-day lectures | Graded assessment not stated | Free | April 2023; the page says tools have changed | Dated; no assessment |

- **Disconfirming evidence (observed).** Educative already sells rubric-scored design practice that includes
  governed agent workflows, and DeepLearning.AI sells graded agent assignments. "No one scores design decisions" is
  therefore false.
- **Hypothesis (not observed).** The distinct angle is scored *effect safety under failure*: lost acknowledgements,
  stale approvals and replay.
- **Unavailable.** Learner demand, completion and return rates for any of the three offers.

## Proposed solution

The deliverable is a research package. The parts below are what a later, separately approved implementation would
use.

### 1. Course map draft (fits course.schema.json; not committed)

- `id: ai-native-system-design`, `track: independent`.
- Title "AI-Native System Design". The vendor-neutral check passes because it names no vendor or certification.
- `summary` and `disclaimer` copy the FDE wording pattern.
- `mock: { question_count: 30, time_limit_minutes: 60, disclose_bank_size: true }`.
- Objective prefix `ands-`, which avoids collision with `fde-` and `sa-`.

| Domain | Weight | Mock | Bank (3x) | Objectives (id: decision tested) |
|---|---:|---:|---:|---|
| domain-1 System boundaries | 10 | 3 | 9 | `ands-step-mechanism-choice`: code, model or agent per step. `ands-failure-ownership-boundary`: who owns retries and errors across a boundary. `ands-deterministic-alternative`: when to defend the simpler non-model design |
| domain-2 Distributed state and effects | 20 | 6 | 18 | `ands-lost-ack-trace`: classify outcome-unknown writes. `ands-transactional-outbox`: atomic state change plus event. `ands-dedup-idempotency`: idempotency keys and consumer dedup. `ands-compensation-reconciliation`: undo or reconcile when the downstream party lacks idempotency |
| domain-3 Production reliability | 20 | 6 | 18 | `ands-queue-sizing-backpressure`. `ands-retry-budget`: bounded retries with backoff on 429 and 5xx. `ands-load-shedding`. `ands-slo-recovery-verification` |
| domain-4 Context and tool contracts | 20 | 6 | 18 | `ands-retrieval-provenance`. `ands-tenant-isolation`. `ands-context-freshness`. `ands-least-privilege-tool-contract`: narrow write tools, schema-constrained arguments |
| domain-5 Durable agent orchestration | 20 | 6 | 18 | `ands-resume-after-interruption`. `ands-approval-expiry-on-change`: an approval bound to an input digest. `ands-single-vs-multi-agent` |
| domain-6 Evaluation and economics | 10 | 3 | 9 | `ands-cost-per-successful-task`. `ands-tail-latency-quality`. `ands-rollback-thresholds` |
| **Total** | **100** | **30** | **90** | 21 objectives |

Arithmetic check: the weights sum to 100 and the mock quotas sum to 30, so both lint rules pass. A bank of 3x the
mock gives each item about a 33% chance of appearing in a given mock. FDE plans 2x for its MVP.

### 2. Evidence map (open-candidate or held)

"Candidate" means the record exists and is `status: current`, but no excerpt was read in this run. The private R2
snapshots are not reachable here. Every candidate needs the coverage step: read the captured text, and keep the
objective `partial` or downgrade it to held.

| Objective | Status | Existing current source ids (candidate) | If held: candidate host and steps |
|---|---|---|---|
| ands-step-mechanism-choice | held | none (FDE `fde-approach-selection` is held for the same reason) | No candidate found |
| ands-failure-ownership-boundary | held | `src-pa-serverless-reliability-failure` (partial at best) | sre.google (FDE candidate C5; believed CC BY-NC-ND, to verify) |
| ands-deterministic-alternative | held | none | No candidate found |
| ands-lost-ack-trace | held | none | Distributed-systems or durable-execution docs, e.g. docs.temporal.io (licence to verify) |
| ands-transactional-outbox | held | none | Same; no allowlisted page known |
| ands-dedup-idempotency | held | none | Same, plus modelcontextprotocol.io tool annotations (C1) for idempotent tool hints, to verify |
| ands-compensation-reconciliation | held | none | Same |
| ands-queue-sizing-backpressure | open-candidate (partial) | `src-ld-capacity-and-scaling`, `src-recovery-capacity` | |
| ands-retry-budget | open-candidate (partial) | `src-rate-limits`, `src-tv-rate-limits` | |
| ands-load-shedding | held | none | sre.google (C5) |
| ands-slo-recovery-verification | open-candidate (partial) | `src-pa-serverless-reliability-failure`, `src-nb-serverless-reliability-auto-restarts`, `src-co-alerts` | |
| ands-retrieval-provenance | open-candidate (partial) | `src-tv-api-search`, `src-tv-bp-search`, `src-tv-api-extract` | |
| ands-tenant-isolation | open-candidate (partial) | `src-org-projects`, `src-nb-iam-service-accounts-manage` | |
| ands-context-freshness | open-candidate (partial) | `src-tv-bp-search` | |
| ands-least-privilege-tool-contract | open-candidate (partial) | `src-function-calling`, `src-structured-output`, `src-tv-mcp`, `src-nb-iam-service-accounts-manage` | modelcontextprotocol.io (C1) would strengthen it |
| ands-resume-after-interruption | held | `src-pa-serverless-reliability-failure` (job restarts, not agent state) | docs.temporal.io (to verify) |
| ands-approval-expiry-on-change | held | none | No candidate found |
| ands-single-vs-multi-agent | held | `src-tv-bp-research` (unverified relevance) | No vendor-neutral candidate found |
| ands-cost-per-successful-task | open-candidate (partial, volatile) | `src-ld-billing`, `src-recovery-consumption`, `src-tv-api-credits` | |
| ands-tail-latency-quality | open-candidate (partial) | `src-recovery-best-practice` | |
| ands-rollback-thresholds | held | none | sre.google (C5) |

Totals: 9 open-candidate and 12 held. By domain:

| Domain | Open objectives | Held objectives |
|---|---:|---:|
| domain-1 | 0 | 3 |
| domain-2 | 0 | 4 |
| domain-3 | 3 | 1 |
| domain-4 | 4 | 0 |
| domain-5 | 0 | 3 |
| domain-6 | 2 | 1 |

Admitting any host listed above needs its own SOURCES.md PR with a retention review, owner approval, an
`ALLOWED_SOURCES` entry with `pathPrefix`/`pathPattern`, and a Capture sources run. None of that is authorized
here.

### 3. Mock feasibility on today's allowlist

| Domain | Mock need | Openable objectives | Potential after excerpt verification and authoring? |
|---|---:|---:|---|
| domain-1 | 3 | 0 | No: shortfall 3 |
| domain-2 | 6 | 0 | No: shortfall 6 |
| domain-3 | 6 | 3 | Possible with 18 items over 3 partial objectives (thin) |
| domain-4 | 6 | 4 | Yes |
| domain-5 | 6 | 0 | No: shortfall 6 |
| domain-6 | 3 | 2 | Possible (volatile figures; test logic only) |

With zero eligible questions all six domains have deficits. Even after successful candidate checks, domains 1, 2 and 5 lack candidates. Keep every quota fixed. A mock is infeasible until at least one vendor-neutral
host is admitted. Only domains 3, 4 and 6 have practice candidates. Publishing even one question makes the course
public. Publishing exactly one question would leave five empty domains. Even with practice items in all three
candidate domains, domains 1, 2 and 5 would remain empty. Defer first publication pending a coverage decision.

### 4. Overlap map

| New objective | Closest existing objective(s) | Distinct decision and failure mode (keep) or merge |
|---|---|---|
| ands-step-mechanism-choice | `fde-approach-selection` (FDE D1) | Keep only if framed per step with failure ownership. Otherwise merge into FDE |
| ands-failure-ownership-boundary | `sa-failure-support-model` | Keep: runtime error ownership across a model boundary, not support staffing |
| ands-deterministic-alternative | `fde-approach-selection` | Risk of duplication: merge candidate |
| ands-lost-ack-trace, ands-transactional-outbox, ands-dedup-idempotency, ands-compensation-reconciliation | none in any course | Keep: the core differentiator (failure mode: duplicate or lost external effect) |
| ands-queue-sizing-backpressure | `fde-capacity-scaling`, `capacity-and-scaling` (Builder) | Keep: queue depth vs SLO, not endpoint autoscaling |
| ands-retry-budget | `fde-rate-limit-resilience`, `rate-limit-handling` and `call-error-handling` (Web Search), `rate-limits` (Builder) | High overlap: keep only the retry-amplification and budget angle |
| ands-load-shedding | none | Keep |
| ands-slo-recovery-verification | `fde-serving-observability`, `node-recovery` (CloudOps) | Keep: verifying recovery against an SLO, not monitoring setup |
| ands-retrieval-provenance | `fde-embeddings-retrieval`, `fde-web-grounding`, `source-quality` and `blended-rag` (Web Search) | Keep: provenance carried to the decision record |
| ands-tenant-isolation | `fde-permission-aware-retrieval`, `sa-tenant-isolation-least-privilege` | Merge candidate unless scoped to cross-tenant context leakage |
| ands-context-freshness | `source-quality` (Web Search) | Keep: staleness invalidating a pending action |
| ands-least-privilege-tool-contract | `fde-tool-calling-design`, `fde-mcp-authorization`, `fde-least-privilege`, `function-calling` (Builder) | High overlap: keep only write-capable tool contracts (side-effect declaration) |
| ands-resume-after-interruption | `sa-checkpoint-strategy` (training checkpoints) | Keep: agent workflow state, not training |
| ands-approval-expiry-on-change | `fde-human-review` | Keep: stale authorization is a distinct failure mode |
| ands-single-vs-multi-agent | `fde-agent-tool-loop` | Keep |
| ands-cost-per-successful-task | `fde-cost-value-estimate`, `billing-and-consumption`, `sa-cost-tradeoffs` | Keep: the denominator is successful tasks, including retries and failures |
| ands-tail-latency-quality | `fde-model-comparison`, `fde-multi-model-routing` | Partial overlap |
| ands-rollback-thresholds | `fde-progressive-rollout`, `fde-eval-regression` | Merge candidate |

Summary: 8 of 21 objectives (domain 2, load shedding, approval expiry, resume, cost per success) have no existing
equivalent. Section 11 below proposes shared FDE prerequisites with narrower local decisions. Together, the distinct objectives would fit as one or two FDE domains.

### 5. Standalone versus FDE decision criteria

Choose **standalone** only if all of the following hold:

- **(a)** The pilot meets the continuation threshold.
- **(b)** At least 8 of the 21 objectives remain distinct after review.
- **(c)** A vendor-neutral source is admitted that opens domain 2 and domain 5.
- **(d)** Screening shows a distinct audience: senior backend and platform engineers who would not pick FDE's
  customer-delivery framing.

Choose **fold into FDE** (as an FDE domain or as #761 cases) if (a) passes but (b) or (d) fails.

Choose **HOLD** if (c) fails, whatever the pilot shows, because no mock and no domain-2 practice can ship without
evidence.

### 6. Pilot outline: 12 original scenarios (two per domain), practice-only

The scenarios are synthetic and use no third-party wording.

| Domain | Scenario A | Scenario B |
|---|---|---|
| 1 | Invoice routing: which steps stay as rules | A support triage agent's error ownership when a CRM call fails |
| 2 | Payment webhook acknowledged, then the worker crashes | Inventory reservation where the supplier has no idempotency key |
| 3 | Embedding backfill floods a shared queue at a fixed SLO | 429 storm: retry amplification across three tiers |
| 4 | Multi-tenant RAG answer cites another tenant's document | A refund tool exposes "amount" without a cap |
| 5 | Agent restarts mid-plan after a tool write | Multi-agent research vs a single agent with a fixed budget |
| 6 | Cheaper model, lower success: cost per successful task | Facilitated rollback decision after a prompt change (p99 regression and unsafe replay, see Domain 6 extension) |

Format: 6B is always a facilitator-only rubric exercise outside the app. For the other slots use 4-option single-best-answer questions where evidence exists (domains 3, 4 and 6). Where evidence is held
(domains 1, 2 and 5), the scenario runs off-platform as a short-answer facilitator exercise. It is not an in-app
item.

### 7. Capstone and grading anchors (kept separate from automated scoring)

The scenario is the issue's procurement assistant:

1. The assistant drafts a request.
2. A human approves it.
3. The price changes after approval.
4. A supplier call times out after a possible write.
5. The worker restarts and receives the event twice.

| Criterion | 0 | 1 | 2 |
|---|---|---|---|
| Effect safety | Retries the submit blindly, or the duplicate event causes a second order | Dedups the event but treats the timed-out write as failed | Treats the timeout as outcome-unknown, reconciles by query or by a client reference before any resubmit, and dedups consumers |
| Authorization | Uses the approval despite the price change | Re-asks on any change, with no binding | Approval bound to a digest of the approved fields, with an expiry; a price change invalidates it and re-requests approval |
| Recovery | No persisted state machine | States exist, but resume points are unclear | Explicit states (drafted, approved, submitting, unknown, confirmed, compensated, expired) with persisted transitions and a resume rule per state |
| Evidence | No signals named | Logs only | Correlation id across the request, approval and supplier call; metrics for unknown-outcome count and reconciliation lag; an audit record of the approval digest |
| Cost and rollout | No release criterion | A qualitative rollout | Measurable criteria: cost per successful order, p95/p99 latency, and an unsafe-replay count of 0 as a hard gate, with a rollback threshold |

Pass: 8 of 10, **and** Effect safety is 2 or more points, **and** Authorization is 2 or more points. An unsafe
replay or a stale authorization fails the attempt regardless of total.

Scores are recorded by the facilitator in a pilot sheet. They never enter `attempts`, mock results or the content
bundle.

### 8. Interview guide (before the exercise is shown; about 15 minutes)

1. Describe the last production incident in a system that called a model or an external API. What was the effect on
   users or data?
2. How did you learn the outcome of a call that timed out? What did you do next?
3. Where does approval or authorization live in your systems, and what invalidates it?
4. How do you decide whether a step should be deterministic code or a model call?
5. What learning resource did you last use for system design? What did it not give you?
6. If you had 60 minutes, would you rather (a) read a design overview or (b) make scored decisions on a failure
   case? Why?

Record verbatim notes. Do not prompt toward the answer.

### 9. Pilot protocol (needs separate owner authorization; no contact in this spike)

- **Participants.** 10 unpaid engineers. Screening: at least 3 years in backend or platform work, have operated a
  queue or a database in production, and have no prior involvement with mctl Academy content. Consent: notes kept
  without employer or customer identifiers, deleted after the decision.
- **Session (about 90 minutes).** Interview (section 8), then capstone case 1 (unaided, 40 minutes), then the
  rubric score and a written key shown (10 minutes), then parallel transfer case 2 (an isomorphic scenario, for
  example a hotel booking with a rate change, 30 minutes).
- **Metrics.**
  - unaided completion of case 1 (yes or no);
  - case-1 and case-2 rubric totals, scored by a facilitator blind to case order where feasible;
  - voluntary return within 7 days: opens an optional third case link, without a reminder.
- **Threshold, fixed in advance.** At least 7/10 finish, at least 5/10 improve by 2 or more points from case 1 to
  case 2, and at least 4/10 return. Dropouts count in the denominator.
- **Interpretation.** n=10 gives directional evidence only. Below threshold, revise or fold the useful cases into
  #761. Record any participant who preferred an overview (option 6a) as disconfirming evidence.

### 10. Recommendation: AMEND

The curriculum is coherent, fits the schema without code change, and has a distinct core (domain 2, approval
expiry, resume). But it cannot become a course yet:

- 12 of 21 objectives are held because the allowlist is vendor-specific;
- all six mock domains fall short today. Domains 1, 2 and 5 have no candidates even if all partial checks pass;
- about a quarter of the objectives duplicate FDE.

Smallest next slice, each part separately authorized:

- **(1) Owner decision on one vendor-neutral source host.** A retention review under SOURCES.md, with
  modelcontextprotocol.io (already C1) and one durable-execution or distributed-systems reference as the first
  candidates.
- **(2) Owner authorization of the off-platform pilot** (section 9), using only the facilitator kit, with no app
  change.

Only if (2) passes, and (1) admits a source, follow with "ANDS-1": `content/courses/ai-native-system-design.yaml`
and `content/coverage/ai-native-system-design.yaml` with zero questions, which stay hidden by the build rule.

Upgrade to GO_PILOT when the owner authorizes (2). Downgrade to HOLD if no source can be admitted.

**Risks.**

- Evidence may never cover domain 2. Mitigation: fold into #761 as cases, which need no question evidence.
- Overlap could fragment the FDE audience. Mitigation: the decision criteria in section 5.
- The pilot sample is small. Mitigation: a fixed threshold, and dropouts counted.
- The first publication makes the course public with empty domains. Mitigation: hold publication until the
  coverage plan shows that every domain is open.

## Alternatives

1. **Implement now, as FDE-1 did (course YAML plus coverage plan, hidden).** Dropped for now. It is cheap and safe,
   because zero questions keeps it hidden. But it commits 21 objective ids before the overlap and source decisions,
   and the issue forbids implementation in this spike.
2. **Fold everything into FDE immediately** as a new FDE domain or as #761 cases. Dropped as a default because it
   would pre-empt the demand test the owner asked for. It is kept as the below-threshold fallback.
3. **Author from general knowledge or blog posts to fill domain 2.** Rejected. It violates SOURCES.md ("Explicitly
   not sources") and the "never invent evidence" rule, and CLAUDE.md notes that an LLM cannot replace evidence CI.
4. **Build an in-app case renderer for the capstone.** Rejected for the pilot. The issue says "do not promise new
   UI", and the lesson schema change belongs to #761.

## Platform impact

- **This research.** No code, content, schema, migration, flag, deployment or resource change. The deployed service
  (`labs/mctl-academy` at `0.1.182`) is untouched.
- **A later ANDS-1.** Additive YAML only. Hidden while it has zero questions (build rule plus the existing test).
  Excluded from unscoped replenish (`resolveScope`). Progress is isolated by question id. No migration. The runtime
  bundle grows only when questions publish.
- **Backward compatibility.** Attempts are immutable, and existing courses are unaffected.
- **Risks.** See the recommendation. In addition, `certificationNames` must keep the title vendor-neutral; this is
  checked by the lint during ANDS-1.

## Curriculum amendment: offline evaluation and economics (2026-12-21)

Within Domain 6, extend the existing objective examples (counts and evidence statuses in sections 1–3 unchanged):

| Existing objective | Proposed scenario-level design decision |
|---|---|
| ands-cost-per-successful-task | Include optimizer, evaluator, retries and failed tasks; compute break-even only with positive measured net savings; distinguish estimates and actual charges. |
| ands-tail-latency-quality | Freeze model/harness, compare baseline/no-change/manual/optimized variants using grouped dev and untouched held-out cases and independent scoring; record both p95 and p99 for each variant. Use p95 for descriptive comparisons only. In 6B score latency solely against the p99 limit of 2 seconds (pass at or below the limit). Score quality separately. |
| ands-rollback-thresholds | Safety regression or stale approval overrides aggregate quality gains; propose a bounded diff under separate review, never auto-promote. |

Optional implementation illustration: DSPy signatures/modules/metrics and GEPA reflection/candidate selection (not runtime orchestration or weight training). Possible references: https://dspy.ai/api/optimizers/GEPA/overview/ and https://github.com/stanfordnlp/dspy. **HELD for framework-specific coverage:** neither source is admitted in SOURCES.md; require scoped license/retention and allowlist review, capture and evidence receipt before question authoring. These URLs are research leads only, not source IDs or approved evidence. Recheck overlap with FDE eval/regression and preserve only the distinctive system release decision and optimization economics. Related mctlhq/mctl-agents#1233 is inspiration only, not a content source or dependency.

Proposed original synthetic Domain 6 practice scenario (extends 6B only, retains the p99 decision, facilitator rubric only, no MCQ or extra slot): a procurement assistant obtains better development scores after an instruction rewrite but an independently evaluated held-out case reveals unsafe replay or stale approval. The learner compares measured p99 with a predeclared limit and selects HOLD/rollback, explains grouped/temporal split and leakage prevention, compares cost and quality and states the release gate. Use fabricated fixtures, not MCTL data or real provider pricing; no model calls required. Proposed rubric 0–2 each: split/exposure integrity, all-in cost calculation, independent semantic evaluation, deterministic effect/authority safety, and release/rollback decision. No unsafe replay or stale authorization may pass; capstone and original pilot thresholds are unchanged. This is a candidate design, not an authorized exercise or published lesson. The rubric is diagnostic and does not contribute to mock scores. Keep generic evidence/coverage feasibility and no-new-UI constraints unchanged.

### 11. Curriculum amendment for owner review, 2026-12-31

Retain the standalone design hypothesis. The decision criteria in section 5 still apply. Use the following proposed dispositions for section 4. IDs below omit the ands- prefix. Preserve the original evidence map as a baseline.

- D1 keep step-mechanism-choice and failure-ownership-boundary. Keep deterministic-alternative for proving a deterministic fallback preserves write invariants. Reuse generic approach selection from FDE. Assess who owns fallback on a model timeout here.
- D2 keep all four. Have learners reconstruct an absent acknowledgement, identify the atomic outbox boundary, choose a stable effect key and reconcile an unknown supplier result before retry.
- D3 keep all four. Score bounded amplification across tiers, queue delay against the SLO, explicit shedding order and recovery verification.
- D4 keep all four. Require provenance in an action record, prevent cross-tenant context reuse, invalidate stale inputs and restrict write effects. Leave generic IAM setup to FDE.
- D5 keep all three. Contrast event replay with reissuing an effect, invalidate the original approval whenever any approved parameter changes and require fresh authorization bound to the revised parameters before writing and justify the extra coordination cost of another agent.
- D6 keep cost-per-successful-task and tail-latency-quality. Keep rollback-thresholds for the stale-approval veto in 6B. Reuse generic rollout theory from FDE. D6 retains all three IDs, 10%, three mock and nine bank slots. Example fixture: baseline 90 verified successes for 90 units, candidate 95 for 114 units (109 recurring plus 5 setup). Separate fixed costs from recurring unit costs. If net recurring savings are zero or negative, report no finite payback for positive setup cost. Candidate p99 rises from 1.8 to 2.4 seconds against a 2-second limit. Even if latency improves, one unsafe replay vetoes promotion. Treat DSPy/GEPA as HELD illustrations.

Retain all 21 baseline IDs (3 + 4 + 4 + 4 + 3 + 3). Share generic concepts with FDE without duplicating its cases. No FDE changes, new IDs or quota changes. Only eight are counted as distinct for criterion (b) pending independent review.

No evidence changes here. Source onboarding is tracked separately in mctlhq/mctl-academy#1002. Keep all 12 held objectives blocked and all nine candidates provisional until independent excerpt verification.
