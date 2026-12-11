# FDE-1: Forward-Deployed AI Engineer course definition, objective blueprint and evidence source onboarding plan

## Amendment: independent track and first-publication gates

This block replaces conflicting requirements below (especially the
title-equals-certification convention and replenishment after publication).
Merging this text approves nothing. The grant issued for the text before this
amendment must not be used. An owner grant on the digest that contains this
block authorizes the FDE-1 pull request as scoped here. The epic's 39
objectives, eight domains, weights, mock size and 80-item MVP target remain
unchanged.

Owner decisions of 2026-12-11, answering open questions 2 and 3 below:

- The course is an independent MCTL track, labelled as not a certification.
- The course gets no public "Coming soon" page, catalog entry or sitemap entry
  before its first published question.

How the second decision is enforced: the bundle build leaves out an
independent course with no published questions. It writes the course to no
public artifact: web and MCP catalog, sitemap, `/llms.txt` and the course
page. This is a rule on the content, not a flag, and it does not depend on
merge order. So FDE-1 can merge on its own, and the course appears by itself
with its first published question. Certification courses keep today's "Coming
soon" behaviour. This replaces the requirements below that emit the course
with `available: false`, render the "Coming soon" page or list it in the
sitemap while it is empty.

- The new course SHALL declare `track: independent` and omit `prepares_for`.
  Existing courses with no explicit track SHALL retain certification
  semantics, including their required certification label and current
  vendor detection, an invariant covered by negative tests.
- An explicit non-certification notice SHALL appear in the allowlisted
  public summary for this course, visible in the web and MCP catalog and
  tested in the served `/llms.txt`. Do not expose raw description,
  disclaimer structures or certification metadata in the public bundle.
- FDE-1 delivers a definition and evidence map only, with no published
  question, source capture, new allowlist entry, prod flag or deployment.
- Before the first published FDE question, enforce scoped-only replenish
  intake. Unscoped scheduled runs MUST NOT acquire this course merely
  because a published item exists; explicitly scoped runs retain the
  normal evidence, authoring and approval gates.
- Existing held rows stay held. Before full FDE-2 MVP readiness, bind a
  separately reviewed FDE-1b research/evidence work item for D1/D5/D8:
  evaluate primary/appropriately licensed sources, evidence coverage and
  retention/licensing, document OCR/routing/provenance/confidence and
  permission-aware retrieval. Existing evidence can support early
  batches, not silently substitute for missing objectives. No automatic
  capture or publication is authorized.

## Context

Issue #758 (parent epic #757) asks for a research-only, implementation-ready
proposal that adds `forward-deployed-ai-engineer` to mctl Academy as an
**independent, MCTL-defined career-preparation track**. It is not a vendor
certification. The epic fixes eight domains and their numbers: weights
15/20/15/15/10/10/10/5, MVP bank 12/16/12/12/8/8/8/4 (80), a 40-question mock
split 6/8/6/6/4/4/4/2 in 80 minutes, and a full bank of 300. The course must
reuse the existing machinery: `content/courses/*.yaml`, the course, coverage
and question schemas, `scripts/validate-content.mjs`,
`scripts/build-content-bundle.mjs`, the generated catalog, sitemap and SEO
meta, `selectMockQuestions`, and the MCP catalog. It must not invent a
certification, an evidence source or a citation.

This matters because every current course is anchored to a vendor
certification and to vendor documentation. The repository's legal rules
(`LEGAL.md`), lint (`courseVendorNames`) and source allowlist (`SOURCES.md`,
`ALLOWED_SOURCES`) were written for that case. An original track checks
whether they hold up without one. The research shows they mostly do, with
three gaps. (1) `prepares_for` is required and is treated as a certification
name. (2) No allowlisted host documents customer discovery, evaluation
practice, prompt-injection defence or adoption/handoff. (3) The lesson
schema cannot express a course with more than four domains. Gap 2 decides
whether FDE-2 can reach 80 eligible questions at all.

## User stories

- AS the course owner I WANT an `forward-deployed-ai-engineer` course map with
  eight weighted domains and original objectives SO THAT FDE-2 authors can
  write questions against stable objective ids.
- AS the course owner I WANT a per-objective source coverage plan that names
  only allowlisted, already-captured records SO THAT I can see which
  objectives can be authored now and which are held for lack of evidence.
- AS the course owner I WANT a separate table of candidate new source hosts
  with real URLs, licence notes and capture feasibility SO THAT I can make
  each host-approval decision under the normal `SOURCES.md` process.
- AS a learner I WANT the course page to say plainly that this is an
  independent track and not a certification SO THAT I am not misled about
  what the course gives me.
- AS a maintainer I WANT the lint, bundle and catalog tests to cover an
  eight-domain, non-certification course SO THAT FDE-2 and FDE-3 build on a
  validated base.

## Acceptance criteria (EARS)

Course map

- WHEN `content/courses/forward-deployed-ai-engineer.yaml` is added THE SYSTEM
  SHALL validate it against `content/schemas/course.schema.json` with no schema
  change. That means `schema_version: 1`, id `forward-deployed-ai-engineer`,
  eight domains `domain-1`..`domain-8`, and `mock.question_count: 40`,
  `mock.time_limit_minutes: 80`, `mock.disclose_bank_size: true`.
- THE SYSTEM SHALL record domain weights 15/20/15/15/10/10/10/5 (sum 100) and
  `mock_questions` 6/8/6/6/4/4/4/2 (sum 40), so the existing lint checks
  (`weightSum !== 100`, `mockSum !== mock.question_count`) pass.
- THE SYSTEM SHALL give every objective id an `fde-` prefix. Ids are matched
  globally by `allKnownObjectives` in `validate-content.mjs`, so the prefix
  keeps them clear of other courses' ids.
- THE SYSTEM SHALL word objective titles originally. They are not copied
  from any article, interview set, screenshot or exam outline.
- WHILE the course has no external certification THE SYSTEM SHALL set
  `prepares_for` to exactly the course `title` ("Forward-Deployed AI
  Engineer"). The short disclaimer SHALL NOT use the phrase "sponsored by".
  With both in place, `courseVendorNames` derives an empty vendor set and
  forbids no ordinary words in summary, domain or objective titles.
- THE SYSTEM SHALL state, in `description` and in both `disclaimer.short` and
  `disclaimer.full`, that the course is an independent MCTL track, not a
  certification, and not endorsed by any employer or vendor.
- IF a domain title, objective title or `summary` contains the full
  `prepares_for` string THEN the existing lint SHALL reject it. This is
  unchanged behaviour, and the course text is written to satisfy it.

Coverage plan

- WHEN `content/coverage/forward-deployed-ai-engineer.yaml` is added THE SYSTEM
  SHALL list every objective of the course map exactly once, as the existing
  coverage lint requires.
- THE SYSTEM SHALL name in that file only URLs of existing, `current` source
  records, using `existing: <src-id>`. It SHALL add no row to
  `content/capture-manifest.yaml` and no host to `ALLOWED_SOURCES`.
- IF no allowlisted page documents an objective THEN THE SYSTEM SHALL mark it
  `strength: missing`, `status: held`, with an empty `sources` list, and SHALL
  NOT reword it into something weaker just to make it open.
- THE SYSTEM SHALL record candidate hosts (not allowlisted) only in the human
  coverage document `docs/content/forward-deployed-ai-engineer-coverage.md`,
  never in `content/`.

Catalog, SEO and legal

- WHEN the bundle is built THE SYSTEM SHALL emit the course in
  `client/src/course-catalog.json` with `publishedQuestionCount: 0`,
  `available: false` and eight mock domains. `prepares_for`, `description`
  and `disclaimer` SHALL NOT be in the catalog (asserted today by
  `tests/build-content-bundle.test.mjs`).
- WHILE the course has zero published questions THE SYSTEM SHALL render the
  existing "Coming soon" course page (`courseHeadMeta` in
  `client/src/seo/courseMeta.mjs`) and list the course in the sitemap at
  priority 0.7. No new SEO targeting is added.
- THE SYSTEM SHALL add an "Independent tracks" paragraph to `LEGAL.md` and a
  course row to the `SOURCES.md` course-specific source priority matrix. The
  matrix row names existing hosts only.

Discovery and replenishment

- THE SYSTEM SHALL add `forward-deployed-ai-engineer` to
  `COURSE_PRIMARY_HOST` in `scripts/discover-docs.mjs` with an existing
  allowlisted host. It SHALL NOT add any `llms.txt` index.
- WHILE the course has no published question THE SYSTEM SHALL stay outside
  unscoped Content replenish runs. This is existing behaviour: unscoped runs
  target only courses with a published question (`scripts/replenish-prepare.mjs`).

Lessons

- THE SYSTEM SHALL NOT change `content/schemas/lesson.schema.json` in FDE-1.
  The proposal SHALL record that its `domain` enum (`domain-1`..`domain-4`)
  and missing `course_id` block FDE lessons and cases, and that FDE-4 must
  revise that schema.

Process

- THE SYSTEM SHALL ship FDE-1 as one PR with no question files, no source
  captures, no allowlist changes, no deployment and no new permissions. The
  PR carries the CONTENT-POLICY attestation and needs CODEOWNERS approval
  (`/content/`, `/SOURCES.md`, `/LEGAL.md` are owned by `@mashkovd`).
- IF any FDE-1 test or lint fails THEN THE SYSTEM SHALL NOT merge. The fix is
  in course text, not in weaker checks.

## Out of scope

- Authoring, reviewing or publishing any question (FDE-2).
- Capturing any page or adding any host to `SOURCES.md` / `ALLOWED_SOURCES`.
  Candidate hosts are proposals for separate owner-approved PRs (FDE-1b).
- Mock availability changes, the server session runtime, MCP tool changes
  (FDE-3, #634, #710). The existing client `selectMockQuestions` shortfall
  path is reused unchanged.
- Answer-position balancing tooling (#749). FDE-2 depends on its outcome.
- Lesson/case schema, case library, rubrics (FDE-4) and the interviewer
  (FDE-5).
- Using the article screenshots referenced in #757 as a source of questions,
  objectives or wording.
- Expanding to the 300-question full bank (FDE-6).

## Open questions

1. **Domains without evidence (decides FDE-2 feasibility).** On today's
   allowlist, 10 of 39 objectives are `held`. Domain 1 (Customer Discovery &
   Business Value) has 2 open of 5. Domain 5 (Evaluation & HITL) has 2 open
   of 4. Domain 8 (Adoption & Handoff) has 2 weak partial objectives of 3.
   The MVP quotas (12, 8, 4) are reachable there only by concentrating items
   on a few pages, which risks near-duplicates. The owner should decide
   between: (a) approving one or more candidate hosts (FDE-1b), (b) accepting
   that domains 1 and 8 test only their documented, quantitative parts, or
   (c) adjusting the epic quotas. This proposal assumes (a) and (b) in
   parallel and keeps the published quotas unchanged.
2. **`prepares_for` semantics.** This proposal sets `prepares_for` equal to
   the title and needs no schema change (Alternative A). The owner may prefer
   making `prepares_for` optional and adding an explicit `track: independent`
   field (Alternative B). That is a schema change under CODEOWNERS.
3. **Coming-soon visibility.** Merging the course map publishes an indexable
   "Coming soon" page and sitemap entry. This is the same precedent as the
   Infrastructure Engineer and Solutions Architect courses. If the owner
   wants no public trace before FDE-2, the course-map merge should wait for
   the first FDE-2 batch.
4. **Title.** "Forward-Deployed AI Engineer" is a generic role name, not a
   certification. The owner should confirm it is acceptable under LEGAL.md
   naming rules, since one employer popularised the term "forward deployed
   engineer".
5. **Vendor flavour.** Every source open today is Nebius or Tavily
   documentation. Questions will test principles those pages document, but
   the course will look less vendor-neutral than the epic intends until a
   neutral host (for example modelcontextprotocol.io) is approved.
6. **Replenish after first publish.** Once FDE has a published question,
   unscoped weekly replenish runs will include it. The owner should decide
   in FDE-2 whether that is wanted or whether FDE stays scoped-only for a
   period.
