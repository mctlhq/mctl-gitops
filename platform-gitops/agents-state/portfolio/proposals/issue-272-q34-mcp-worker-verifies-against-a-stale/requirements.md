# Q34: mcp-worker verifies against the release it deployed, and retries a transient upload failure

## Context

The `deploy` job of `.github/workflows/mcp-worker.yml` uploads and deploys the
Cloudflare Worker `portfolio-mcp`, then runs the step "Verify the Worker and
the site agree". That step reads the Worker's `content_digest` once, in a
first loop that stops at the first non-empty answer, and then polls only the
site's `mcp-catalog.json` for 30 minutes against that one value. On release
0.1.69 (run 48164753403, second attempt) the first read came from an edge
still serving 0.1.68 (`26237e13...`). The step never read the Worker again,
so it failed after 30 minutes while from 21:35 UTC on both the Worker and the
site answered `684328d5...`. The release was healthy; the verification was
wrong.

The first attempt of the same run failed in "Upload the Worker version" with
`This Worker does not exist on your account. [code: 10007]`, a transient
Cloudflare API answer: the unchanged re-run uploaded and deployed normally.
The upload step has no retry, so one such answer fails the release. This
proposal makes the verify step re-read both sides on every attempt and only
compare a digest the Worker served while reporting the tag being deployed,
and gives the upload step a bounded retry.

## User stories

- AS the site owner I WANT the `mcp-worker` run to fail only when the Worker
  and the site really disagree SO THAT a red release means something and I do
  not investigate or roll back a healthy one.
- AS the site owner I WANT a single transient Cloudflare API error during the
  upload to be retried SO THAT a release does not need a manual re-run.
- AS a reviewer I WANT `test/mcp-worker-workflow.test.ts` to pin these
  properties SO THAT a later edit cannot silently bring back the single read.

## Acceptance criteria (EARS)

- WHEN the verify step runs THE SYSTEM SHALL, on every attempt of one single
  bounded loop, call the Worker's `portfolio_overview` tool and read its
  `content_digest` and `release`, and fetch
  `https://dmitriimashkov.com/mcp-catalog.json?v=$TAG` and compute its SHA-256.
- WHEN, within one attempt, the Worker reports `release` equal to the release
  tag and its `content_digest` equals the site digest THE SYSTEM SHALL print
  that they agree and end the step successfully at once.
- IF the Worker's `portfolio_overview` answer in an attempt does not report
  `release` equal to the tag (missing, empty, or an older release) THEN THE
  SYSTEM SHALL not compare the `content_digest` from that answer and SHALL go
  on to the next attempt.
- WHILE the verify step runs THE SYSTEM SHALL keep no Worker digest from one
  attempt to the next: no digest is read before or after the loop.
- IF the loop ends without agreement THEN THE SYSTEM SHALL fail the step with
  one `::error::` message that names the tag, the release the Worker last
  reported, the Worker's last `content_digest`, the site's last digest, and
  the number of seconds waited.
- WHILE the verify step runs THE SYSTEM SHALL stop attempting after at most
  1800 seconds (30 minutes) of wall-clock time, measured from the start of
  the step and with every HTTP request bounded by a timeout.
- WHEN `wrangler versions upload` fails THE SYSTEM SHALL pause and try again,
  for at most 3 attempts in total.
- IF every upload attempt fails THEN THE SYSTEM SHALL fail the job with an
  `::error::` message and SHALL NOT run the deploy step.
- WHEN an upload attempt succeeds THE SYSTEM SHALL take the version id only
  from the wrangler output file of that attempt (cleared before each attempt),
  so the deploy step only ever deploys a version uploaded by this run.
- WHILE this change is applied THE SYSTEM SHALL leave unchanged the
  `permissions` block, the `concurrency` group, the `cloudflare-production`
  environment of both jobs, the deploy job's `timeout-minutes`, and the whole
  `rollback` job.
- WHEN `npm test` runs THE SYSTEM SHALL fail `test/mcp-worker-workflow.test.ts`
  if the Worker `content_digest` is read outside the verify loop, if the
  verify loop has no check of the Worker's release against `$TAG` ahead of
  the digest comparison, or if the upload step has no bounded retry.
- WHEN this cycle is merged THE SYSTEM SHALL contain a journal entry
  `src/content/journal/2026-12-09-q34-mcp-worker-verifies-against-the-release-it-deployed.md`
  with the frontmatter and copy given in design.md.

## Out of scope

- Automatic rollback on a failed verification.
- Changes to the Worker (`worker/`), the site, the nginx image or the routes.
- The `release-deploy` workflow in mctl-gitops.
- Retrying `wrangler versions deploy` (the issue asks only for the upload).
- Changes to `.github/workflows/release-please.yml`, `claude-review.yml` or
  `.github/dependabot.yml` (reserved for humans by AGENTS.md).

## Open questions

- AC 2 of the issue allows the release to be read from `serverInfo.version`
  (`initialize`) or from `release` (`portfolio_overview`). This proposal
  requires `release` from the same `portfolio_overview` response that carries
  the digest, because two separate requests can be answered by two different
  Worker versions during a rollout; the `initialize` answer is still read and
  printed for diagnosis, but it does not gate the comparison.
- The 0.1.69 re-run was done by hand. It belongs to the previous cycle, so it
  is not recorded as an intervention of this cycle; the reviewer may decide
  otherwise.
