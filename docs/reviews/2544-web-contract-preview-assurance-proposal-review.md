# Review: OpenSpec proposal for mctl-gitops#2544 (web contract preview assurance)

STATUS: REVIEW ONLY. **Recommendation: REJECT** (superseded; do not approve).

Written 2026-12-06. Reviewed against `main`
`92f44ca42aa4bfb78f57e65fc29a81142030a7e6`. Proposal:
`platform-gitops/agents-state/mctl-gitops/proposals/issue-2544-feat-web-contract-preview-assurance-isol/`
(`status: proposed`; content digest at that commit
`sha256:5708b5af0c1c48dcd727aaf7073ea4ebab416d2a5562afb521f40a51fd107cc4`,
recorded for identification, not for approval).

Nothing was implemented or changed, no browser or container was started, and no
live or preview site was contacted. The only code run was the repository's
offline unit test and the report builder on a synthetic JUnit file.

## 1. Verdict

The proposal asks to build a harness that **already exists on `main`**. It was
delivered under mctlhq/mctl-gitops#2929, a re-filing of #2544:

| Fact | Source |
|---|---|
| #2929 states it re-files #2544 with the same scope; the design's only change is the report path | `issue-2929-*/requirements.md`, `design.md` |
| #2929 states #2544's DevLoop is completed with no live grant and cannot be restarted | same; not checked against Temporal |
| #2929 approved with a reviewed digest, 2026-11-22T23:32Z; its implementer then produced no commits (`needs-triage`) | `issue-2929-*/.status.yaml` |
| The harness landed afterwards by ordinary PRs (#2939, #2942, #2943, then consumer promotions up to #2972; report update #2982) | `git log` on `assurance/`, merge commits |
| Evidence report: `docs/spikes/2929-web-contract-preview-assurance.md` | repository |

## 2. Findings

### P1

**P1-1. Approving this proposal is unsafe and has no useful outcome.** Its tasks
say to *create* `assurance/web-contracts/**`, the unit test and the workflow,
all of which exist. Its text predates the merged harness: tasks 1 and 4 would
re-introduce older pins (for example mctl-telegram `0.142.0` against `0.143.0`
in the merged `pins.json`), consumers as `not-run`, and none of the later scope
decisions. An implementer following it could regress working code or open a
duplicate. #2929 itself says this proposal "stays `proposed`", so it remains
approvable by mistake.

**P1-2. Rollback assurance is missing, in the proposal and in the merged
harness.** The issue's acceptance criteria require "positive and negative
SRI/CORS/CSP/**rollback**", and its goal names CSS/SRI/CORS/CSP/rollback
fixtures. Neither the proposal's asset criteria nor its tasks contain a rollback
case (the word appears only in the section on reverting the harness itself).
`git grep -i rollback` over `assurance/`, the workflow and the #2929 report
returns nothing. `0.20.2` is only hash-checked and cache-checked; no case
repoints a page to a previous version and proves it applies.

**P1-3. The P3 evidence deliverable is incomplete and partly gone.** The issue
asks for a reviewed six-site matrix, a contract-case crosswalk and browser/HTTP
proof.

- The report holds per-case results for `mctl-web` only. The other five sites
  are totals (run `45242480598`: 66 consumer findings) with no case ids.
- No `matrix.md` or `results.json` is committed. Artifact retention is 7 days,
  so artifacts of a 2026-11-23 run should have expired about 2026-11-30 (not
  checked on GitHub).
- The report contradicts itself: sections 2 and 4 say all six sites were
  promoted and ran, while section 8 still says "the other five consumers (not
  run)" and "five sites have nothing".

So most findings cannot be traced to a test case from the repository, and no
consumer owner can act on or sign off their row.

### P2

These are design weaknesses of the proposal that #2929 inherited, or departures
in the merged code. They apply to any successor work.

**P2-1. Consumer PASS rows carry provenance `not-run`.** `gen_cases.py` gives
every consumer case `provenance: "not-run"` and `build_report.py` copies it into
the row whatever the status. The proposal requires a PASS to carry its target's
tag and, for an image, to name the digest. Reproduced offline:
`| WCA-H-HDR1-mctl-web-landing-375 | AC-1-WEB-L | | mctl-web | PASS | not-run |`.

**P2-2. A negative control counts any failure as detection.** The proposal only
requires that a control "produce FAIL". Reproduced offline: eight controls
failing with `net::ERR_CONNECTION_REFUSED` or `ENOENT` are all reported
`FAIL (control DETECTED)`, and the builder exits 0. A missing broken fixture
would therefore look like a working detector. In a real run the paired positive
cases limit this, but nothing binds a control to its expected assertion.

**P2-3. Consumer rows can be NOT-RUN with a green job and no warning.**
`run.sh`'s completeness check covers fixture sites only, and the workflow
annotates consumer FAILs only. If a `mode: image` site stops starting, its whole
row becomes NOT-RUN and the run exits 0. The matrix shows it; the job status
does not. The issue asks for "CI status with no silent skips".

**P2-4. Exit semantics differ from both approved texts.** #2544 and #2929 say
any executed failure exits non-zero, and task T6 says the job is red. Merged
behaviour: a consumer FAIL exits 0 with an annotation. The change is recorded as
an owner decision of 2026-11-23 in the README and the report, but in no approved
proposal. The same applies to declared `expected_blocked` requests, answering
`ui.mctl.ai` sheets and font requests locally, and the Postgres sidecar for
mctl-academy. Each is documented; each widens what #2929's digest described.

**P2-5. "Errored before its assertion" is not reliably separable.** The mapping
relies on JUnit `<error>`. Only the guard teardown is documented as producing
it; other thrown errors and timeouts are expected to arrive as `<failure>`
(general knowledge of the Playwright reporter, not tested here). A wrong
selector or a slow consumer can then be published as a consumer finding. The
report itself calls the mctl-academy `outside` selector a first guess.

**P2-6. Asset and sensitive-route coverage is fixture-only or absent.**

- G1 to G3 run on fixtures and pinned design bytes; no consumer page is tested
  for SRI, CORS or CSP. G4 is a permanent skip.
- Sensitive-route cases for mctl-telegram, mctl-alice and seerrsense are always
  skipped on consumers, and the catalogue has no synthetic sensitive-route
  fixture case. Item 4 of the issue allows such fixtures; the proposal's design
  says these cases run against fixtures, but its catalogue design provides none.
- Only the `landing` (docs: `content`) and `sensitive` classes are catalogued.
  `pins.json` also lists `app-shell`; whether the contract requires cases there
  was not verified.

**P2-7. The evidence is about versions no longer configured.**

| Component | Pinned in the harness | `main` now |
|---|---|---|
| mctl-design image | `6d82a6b23936` | `eb9f49c2046c` |
| mctl-web | `7.24.0` | `7.25.1` |
| mctl-docs | `0.1.73` | `0.1.74` |
| mctl-telegram | `0.143.0` | `0.162.7` |
| mctl-academy | `0.1.101` | `0.1.129` |
| mctl-alice | `2.16.0` | `2.22.1` |
| seerrsense | `1.14.4` | `1.15.0` |

The workflow runs on pull requests touching the harness and on demand, so
nothing re-measures after a release. Whether the contracts or sheets changed at
the newer design commit is unknown.

### P3

- `assurance/web-contracts/README.md` still says only `mctl-web` is
  `mode: image` and that every site stays `not-run` with `image: null`;
  `pins.json` has all six in image mode.
- The proposal requires `run.json`; the harness writes `results.json`.
- It requires traces of failures; `playwright.config.ts` sets `trace: 'off'`.
- It requires the 3600 versus 14400 edge TTL to be recorded as `not-run`; no
  row or note in the harness or report mentions it.
- Item 1 of the issue asks for source commits and current testing tools for all
  six consumers. `source_commit` is null for all six (the image digest
  satisfies the proposal's narrower wording) and no tool inventory was found.
- The proposal's "Current state" (no browser tooling in mctl-gitops) is no longer
  true.

## 3. What was checked and holds

- `python3 tests/test_web_contract_report.py` passed on the reviewed commit,
  with no failing line.
- The report iterates over the catalogue, so a missing testcase is NOT-RUN; a
  negative control that passes or does not run exits 2.
- The workflow uses `pull_request` with `contents: read` and `packages: read`,
  pins its actions by SHA, and is documented as not required.
- `run.sh` uses a `--internal` network, refuses to continue if it is not
  internal, and runs containers with a read-only root, dropped capabilities and
  `no-new-privileges`. Read from source; not executed.
- Nothing under `platform-gitops/` was needed by the harness except proposal
  state.

## 4. What remains of .github#330 P3

Delivered: harness, fixtures, negative controls, fail-closed report builder,
advisory workflow, six consumer images exercised once, a decision memo.

Remaining, as seen from this repository:

| # | Item | Suggested owner |
|---|---|---|
| R1 | Rollback fixtures and cases, mapped to the asset-integrity contract | mctl-gitops, new issue and proposal |
| R2 | Fix provenance on consumer rows; bind each control to its expected failure; make an unstarted image visible in the job | mctl-gitops, same or a second slice |
| R3 | Re-run on current pins and commit a sanitized per-case matrix and crosswalk; correct the report's section 8 and the README | mctl-gitops |
| R4 | Per-site triage and sign-off: 66 recorded findings, HDR-12 and HDR-16 on mctl-web, exceptions EX-1 to EX-3, mctl-design#233 and #234 | owner and each consumer |
| R5 | Decide on sensitive-route synthetic fixtures, G4, consumer-page SRI/CORS/CSP, and any authorized anonymous header check | owner |
| R6 | Security and independent review of the evidence before any G2/G3 rollout (an epic acceptance gate) | owner |
| R7 | Bookkeeping: close or supersede the #2544 proposal, reconcile #2929's `needs-triage` state, and confirm the roadmap binds the delivered issue | owner |

No consumer is ready for rollout on this evidence, which matches the report's
own conclusion.

## 5. Recommendation

**Reject.** Do not approve the #2544 digest. Close it as superseded by #2929
through the normal owner flow. Amending it is not worthwhile: the remaining work
(R1 to R3) is small and differs from what the proposal describes, so it should
be a new issue with its own proposal and digest-bound approval.

## 6. Limits of this review

- Not read: GitHub state (whether #2544 or #2929 are open, PR reviews, CI runs
  and artifacts), Temporal, the roadmap file in `mctlhq/.github`, the contract
  documents in mctl-design (their content is known here only through the
  mctl-design proposals and the harness), consumer sources.
- The issue copies given to this task may be older than GitHub.
- Sheet hashes were not recomputed against mctl-design.
- The harness commits carry `Agent: claude`. This review is a separate task, but
  from the same model family; it does not replace a human or other-vendor review.

## Appendix: offline reproduction of P2-1 and P2-2

Write a JUnit file with a `<failure message="net::ERR_CONNECTION_REFUSED"/>`
testcase for each of the eight `negative-control` ids in `cases.json`, plus one
empty (passing) testcase `WCA-H-HDR1-mctl-web-landing-375`. Then:

```sh
python3 assurance/web-contracts/report/build_report.py \
  --junit <junit.xml> --cases assurance/web-contracts/cases.json \
  --pins assurance/web-contracts/pins.json --out-dir <scratch-dir>
```

Result on the reviewed commit: exit 0; eight `control DETECTED`; the mctl-web
row `PASS` with provenance `not-run`; all other cases `NOT-RUN`. The builder
alone does not apply `run.sh`'s fixture completeness check.
