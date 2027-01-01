# AI-Native System Design: independent-track curriculum and market validation (research)

## Context

Issue #967 records an owner decision (GO_RESEARCH, 2026-12-20) to validate the curriculum and the market for a
proposed independent course, `ai-native-system-design` (`track: independent`, English-first). It is aimed at
experienced backend and platform engineers, architects and technical leads. Given an unreliable model, a tool that
can write, and a latency and cost budget, the learner produces a system boundary diagram, a failure table, a
decision record and measurable release criteria. The learner can also defend a simpler deterministic design where
one fits. The issue proposes six domains (weights 10/20/20/20/20/10, a 30-item mock with quotas 3/6/6/6/6/3, and a
90-item bank), a 12-scenario practice-only pilot, a synthetic procurement-assistant capstone with a 0-2 x 5 rubric,
and an unpaid pilot with 10 engineers that needs separate authorization.

This proposal is research only. It answers four questions against the code pinned at mctl-academy main
`737d6b1de166e88459593fef28e87d7bd5862a40`:

1. Does the curriculum fit the content model?
2. Can each objective be backed by approved evidence?
3. Where does it overlap existing tracks, mainly Forward-Deployed AI Engineer (#757/#758/#761)?
4. What falsifiable demand test should run next?

It ends with a recommendation: **AMEND**, with GO_PILOT conditions spelled out. The main constraint it found is
evidence. `ALLOWED_SOURCES` in `scripts/lib/content-model.mjs` admits only Nebius, Tavily, LeRobot and pinned
nebius-physical-ai pages. No allowlisted page documents vendor-neutral outbox, deduplication, compensation,
load-shedding or durable-orchestration patterns. As a result, domain 2 (20% of the weight) and most of domains 1
and 5 cannot be authored today.

## User stories

- AS the product owner I WANT a code-grounded feasibility verdict on the proposed course map SO THAT I can decide
  GO_PILOT, AMEND or HOLD without commissioning implementation.
- AS an independent reviewer I WANT every objective mapped to either a named, current source record or an explicit
  "held" status with candidate sources and review steps SO THAT I can check that nothing relies on invented evidence.
- AS the owner of the FDE track (#757) I WANT an objective-level overlap map SO THAT the new course does not
  duplicate the FDE case bank (#761) or split learners between two near-identical tracks.
- AS a future pilot facilitator I WANT an interview guide, a pilot protocol, grading anchors and a continuation
  threshold fixed before any contact SO THAT the demand test cannot be rationalised after the fact.
- AS a learner (later) I WANT scored failure-recovery decisions rather than a general design overview SO THAT
  practice shows whether I would ship an unsafe replay or a stale authorization.

## Acceptance criteria (EARS)

- WHEN this proposal is reviewed THE SYSTEM SHALL provide a domain-to-objective map for all six domains. Each
  objective SHALL have an id that matches `^[a-z0-9][a-z0-9-]{1,62}$` (course.schema.json), weights SHALL sum to
  100, and `mock_questions` SHALL sum to `mock.question_count` (30), as `scripts/validate-content.mjs` requires.
- WHEN an objective is listed THE SYSTEM SHALL record one of two things for it:
  - open-candidate: at least one existing `content/sources/*.yaml` id whose record is `status: current`. The
    support is marked "unverified" until an excerpt check confirms it.
  - held: no allowlisted page is known to support it. The candidate host and the SOURCES.md steps to admit it are
    recorded.
- IF an objective has no allowlisted evidence THEN THE SYSTEM SHALL mark it held and SHALL NOT propose question
  authoring for it. No evidence is invented and no allowlist edit is made by this work.
- WHEN overlap is assessed THE SYSTEM SHALL map each new objective against FDE, Agentic AI Builder, AI Solutions
  Architect, AI CloudOps Engineer and Agentic Web Search objectives. It SHALL name the distinct design decision and
  failure mode that justify keeping it, or recommend merging it.
- WHEN mock feasibility is assessed THE SYSTEM SHALL state, per domain, the quota, the 3x proposed bank and whether
  `selectMockQuestions` (`client/src/exam/selectMockQuestions.ts`) and `server/academy/mock-availability.mjs`
  would report a shortfall on today's evidence.
- WHILE the course has zero published questions THE SYSTEM SHALL remain absent from every public artefact. This is
  the rule at `scripts/build-content-bundle.mjs` (the `course.track !== "independent" || published > 0` filter),
  pinned by `tests/build-content-bundle.test.mjs`, "an independent course with no published question is in no
  public artefact".
- WHILE an unscoped replenish run executes THE SYSTEM SHALL NOT target this track (`resolveScope` in
  `scripts/lib/content-model.mjs` excludes `track: independent`).
- WHEN learner progress is considered THE SYSTEM SHALL rely on today's isolation. Progress is derived by
  intersecting attempts with the course's question ids (migration `1754800000000_drop_attempt_course_id.mjs`), and
  attempts stay immutable under content change (CLAUDE.md). No schema or migration change is proposed.
- WHEN the market scan is delivered THE SYSTEM SHALL label each claim as observed (with URL and access date),
  hypothesis, or unavailable. It SHALL record disconfirming evidence and SHALL NOT treat competitor supply as proof
  of demand.
- WHEN the pilot protocol is delivered THE SYSTEM SHALL fix in advance:
  - the screening criteria;
  - an interview that asks about the participant's last failure before the exercise is shown;
  - the capstone rubric anchors;
  - the metrics: unaided completion, first-case versus parallel-case score, and voluntary return within 7 days;
  - the continuation threshold: at least 7/10 finish, at least 5/10 improve by 2 or more points, and at least 4/10
    return, with dropouts counted in the denominator.
- IF the pilot falls below threshold THEN THE SYSTEM SHALL recommend revising the course or folding the useful cases
  into #761. It SHALL NOT recommend launching a standalone track.
- WHERE a design exercise (capstone) is scored THE SYSTEM SHALL keep that score separate from automated question
  scoring. It SHALL NOT enter `attempts`, mock results or the content bundle.
- WHEN the recommendation is made THE SYSTEM SHALL state the smallest next slice and its risks. It SHALL require
  independent review of this pinned proposal and a separate owner decision before any implementation. No DevLoop
  approval signal is implied by this research.

## Out of scope

- Any implementation: no `content/courses/ai-native-system-design.yaml`, coverage plan, question, lesson, schema,
  client, server, MCP or migration change in this run.
- Source allowlist edits, captures, `content/capture-manifest.yaml` changes, or retention reviews performed on
  behalf of the owner.
- Intake labels, child issues, new permissions, publication, deployment or flag changes.
- Contacting or recruiting pilot participants, collecting data, spending money, or commercial launch.
- Using content from mctlhq/.github#508 beyond themes (no internal findings, identifiers, employer or customer data,
  or maturity claims).
- New UI (case renderer, interviewer, adaptive engine). Adaptive practice is assessed as "existing study plan only".
- Any use of exam recall, copied third-party material or vendor endorsement (CONTENT-POLICY.md, LEGAL.md).

## Open questions

1. Source strategy (blocking for domain 2 and most of domains 1 and 5): should the owner open a retention review
   for one vendor-neutral host? Candidates include modelcontextprotocol.io (already candidate C1 in
   `docs/content/forward-deployed-ai-engineer-coverage.md`), docs.temporal.io, sre.google (C5), and a
   distributed-systems pattern reference. Each needs its own SOURCES.md PR. Assumption here: none is admitted, so
   those objectives stay held.
2. Standalone or FDE module: FDE domain-2, domain-4 and domain-7 already cover approach selection, tool contracts,
   rate-limit resilience and progressive rollout. The decision criteria are in design.md, and the issue's pilot is
   the instrument for deciding. Assumption: decide after the pilot, not now.
3. Where the capstone and the 12 pilot scenarios live: `content/schemas/lesson.schema.json` allows only
   `domain-1`..`domain-4` and has no `course_id`. FDE-4 (#761) owns that schema change. Assumption: the pilot runs
   from a facilitator document outside the app, with no new UI.
4. Can "pilot of 12 scenarios, practice only" be met in-app? Bundle eligibility (`checkBundleEligibility`) requires
   current captured evidence and a reviewer receipt, so scenarios on held objectives cannot ship as questions.
   Assumption: the in-app pilot is limited to open-candidate objectives, and the demand pilot uses the off-platform
   kit.
5. Market facts not verifiable here: learner demand, completion rates of the competitors, and Educative's
   per-course price (only a subscription price is shown). Recorded as unavailable.
6. Whether a 60-minute, 30-item mock (2 min per item, versus FDE's 80 min for 40) is the right ratio for scenario
   items. Assumption: keep 60 and revisit after the item lengths are known.

## Curriculum amendment (2026-12-21): evaluation-driven agent optimization

Owner request on mctlhq/mctl-academy#967: include DSPy/GEPA as an optional, non-certification example within Domain 6. No additional objective IDs, domain, mock quota or bank item allocation; retain the six domains, 10% Domain 6, 3/9 Domain 6 and 30/90 totals, 12 pilot scenarios and existing thresholds. Extend the interpretation of ands-cost-per-successful-task, ands-tail-latency-quality and ands-rollback-thresholds.

- WHEN teaching optimization governance THE LEARNER SHALL distinguish an offline instruction optimizer from runtime orchestration or weight fine-tuning; choose a manual/native candidate, optimizer, deterministic alternative or no change based on evidence.
- WHEN comparing candidates THE LEARNER SHALL specify a frozen baseline, development/held-out grouping, independent scoring, no-change control, all-in cost per verified successful task and break-even volume only for positive recurring savings (otherwise report no finite payback for positive setup cost), pre-registered quality and safety thresholds, and revision-bound review/rollback.
- IF DSPy/GEPA-specific evidence is not approved THE SYSTEM SHALL keep that example HELD (no items or publication); this does not change the existing generic objectives' evidence counts or authorize source admission. The course is vendor-neutral; no framework prerequisite or endorsement.
- WHERE a synthetic practice exercise is designed THE SYSTEM SHALL extend Domain 6 slot B as a facilitator-only exercise, with no actual model calls or private MCTL, employer or customer data. No additional recruitment, implementation, source edits, spend or release is authorized.
