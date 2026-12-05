# Design: issue-712-academy-a9-learning-companion

Pinned: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`. Nothing here is
built or tested.

## Recommendation

The "companion" is not a new agent or tool family. It is a deterministic study
plan over numbers Academy already discloses, plus links to the web for anything
that is question-bank content. The host model may phrase that plan; Academy
neither requires nor pays for that.

## What each requested capability becomes

| Asked | Under current decisions | Needs more |
| --- | --- | --- |
| Gap analysis per domain | already in `academy_get_progress`; ordered by the plan | nothing |
| Learning plan | A9a: pure function, web page and dashboard card | nothing beyond dependencies |
| Gap analysis per objective | web only | host disclosure needs new consent text (A9-D2) |
| Explanations after a mistake | web link | host display needs D3 permission; then reuse `academy_session_results` |
| Sources | web, next to the explanation | any host list of sources is treated as bank payload (A9-D3) |
| New or similar questions, auto answers, grade edits | not built | refused by scope |

## Plan function

`studyPlan(domainProgress, weights, courseDomains)` in `shared/progress.mjs`,
beside `recommendDomain`, using the same comparator for the whole list.

```
step = { domainId, weight, published, solved, openMistakes, unseen,
         state: "work" | "solved" | "no_published_questions",
         next: "review_mistakes" | "practice_unseen" | null }
```

- `openMistakes = attemptedQuestions - correctQuestions` (latest attempt per
  question, as today).
- `next` is `review_mistakes` when `openMistakes > 0`, else `practice_unseen`
  when `unseen > 0`.
- Domains come from the course catalog, so a domain with no eligible question is
  listed (`calculateProgressStats` groups only bundle items and would omit it).
- Order: `work` steps by the `recommendDomain` comparator, then `solved`, then
  `no_published_questions`, each tie broken by domain id.

No inputs such as exam date or weekly hours: they would be new personal data and
need storage (A9-D6).

## Surfaces

1. Web Progress page: the ordered list with "Review mistakes" and "Practise this
   domain" links. No new API: computed in the client from the synced log, as the
   page does today.
2. Personal dashboard card: a new immutable resource version of the dashboard
   view. The plan travels in view-only
   `_meta["ai.mctl.academy/plan"]` of `academy_get_progress`, like the
   recommendation. `content` and `structuredContent` stay byte-identical, proven
   against a pinned flag-off fixture.
3. Text-only hosts: no change. The model already gets per-domain counts.

Flag `ACADEMY_MCP_STUDY_PLAN`, default off, requiring
`ACADEMY_MCP_DASHBOARD`. The web list ships without a flag only if its PR is
approved as such; otherwise behind the same release.

`_meta` is not a confidentiality boundary: the host receives it. It is
acceptable here only because every value derives from counts the learner already
allowed and from public course data. A test asserts the plan holds no question
id, objective id or text.

## Why no new tool

A tool such as `academy_study_plan(courseId)` would repeat the read, scope and
numbers of `academy_get_progress` and add surface to the epic's compact tool
set. Reopen only with recorded host runs where a model composes a wrong plan
from the existing result (A9-D1).

## Consent, privacy, content

- A9a changes no consent text, PRIVACY.md sentence, scope or retention.
- What reaches the host is already described: it "may pass the data to its AI
  model provider".
- A later per-objective or per-question disclosure widens what the grant covers
  while the scope string stays the same. Old grants must not silently receive
  it: it needs a new consent screen (for example a separate scope, which this
  proposal neither creates nor requests).
- Objective titles live in `content/courses/` under the content licence; whether
  they count as bank payload is undecided, so they are not sent.
- Under D3 permission, explanations come only after the learner's committed
  answer, through the A4 results projection, for permitted items only, with the
  A4 changed-content rule. No A9 tool.

## Limits of control

Academy cannot stop a host model from inventing questions or explanations in its
own words. It can only keep bank content out, offer no generation tool, label
the plan's basis and link to the cited explanations. No claim beyond that.

## Cost and latency

| Item | Estimate |
| --- | --- |
| Academy inference | zero |
| Host inference | paid by the learner's host plan when the learner chats; card navigation needs no model turn where the host supports in-card calls (dashboard calls ran inside the card in claude.ai, recorded as without a model turn, and in ChatGPT: `docs/mcp-personal-dashboard.md`) |
| Database | no additional statement |
| Compute | one sort over at most a handful of domains |
| Payload | `_meta` only, budget 2 KiB |

## Optional Agent Skills over MCP

The #634 note of 2026-12-04 asks to evaluate publishing original study
methodology as read-only skills (SEP-2640), coordinated with A9/A11. A static
text on "how to use your gaps" would need no learner data. Recommend DEFER:
the current SEP status and host support were not verified for this proposal, the
platform spike (mctlhq/.github#397) is open, and a skill is a new published
content surface needing its own review (A9-D5). A deferred skill must contain no
bank content, learner record or instruction to answer for the learner.

## Dependencies and GO/NO-GO

The manifest requires A8 (#711), A3 and A6. A8 depends on A7, A5 and a4-mcp
(#746), whose acceptance cannot be met while D2 and D3 stand without an owner
change. So A9 as bound is not startable in practice. A9a technically needs only
A3 (released, 0.1.127). Changing that is a manifest decision (X1 in
`tasks.md`); until a manifest change is merged, the manifest applies.

- GO now: independent review.
- GO later, A9a: owner GO on a fresh digest and manifest readiness (or the X1
  change).
- NO-GO: any new tool, per-objective or per-question host data, host
  explanations or sources, skills publication, paid inference.

## Verification (proposed, not run)

Unit tests of ordering, ties, empty domain, all solved; first step equals
`recommendDomain` on the parity fixture; web and MCP equal on
`tests/fixtures/progress-parity.json`; flag-off wire fixture; two synthetic
users isolated; failed and malformed reads show no plan; payload key allowlist;
view tests with a simulated and the reference host; a mutation (dropping the
empty domain, or adding a question id) turns a test red. Commercial hosts are
`NOT_RUN` until separately approved.

## Rollout, rollback

Release flag off, smoke `/mcp` and `/mcp/me`, then a separate flag change.
Rollback: flag off, the dashboard link returns to the previous view version,
which stays readable. No migration.

## Open owner decisions

1. A9-D1 New plan tool: (a) none, `_meta` plus web; (b) `academy_study_plan`.
   Recommend (a).
2. A9-D2 Granularity in hosts: (a) domain only; (b) per objective with new
   consent. Recommend (a); per objective may appear on the web.
3. A9-D3 Source links in hosts without bank permission: (a) none, web link only;
   (b) a course-level reading list of public documentation titles and URLs,
   declared by the owner not to be bank payload. Recommend (a).
4. A9-D4 Academy-paid inference: (a) none; (b) a separate cost and privacy
   proposal. Recommend (a).
5. A9-D5 Study skill over MCP: (a) defer; (b) separate research item. Recommend
   (a).
6. A9-D6 Learner inputs (exam date, time budget): (a) none, nothing stored;
   (b) stored goals with PRIVACY and migration work. Recommend (a).
