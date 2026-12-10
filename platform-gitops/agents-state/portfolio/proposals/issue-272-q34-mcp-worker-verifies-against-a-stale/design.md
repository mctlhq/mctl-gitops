# Design: issue-272-q34-mcp-worker-verifies-against-a-stale

## Current state

`.github/workflows/mcp-worker.yml`, job `deploy` (release-triggered,
environment `cloudflare-production`, `timeout-minutes: 60`):

1. checkout of `github.event.release.tag_name`, `npm ci`,
   `node scripts/build-mcp-catalog.mjs`, `node --test test/mcp-*.test.ts`.
2. "Upload the Worker version" (`id: upload`): sets
   `WRANGLER_OUTPUT_FILE_PATH="$RUNNER_TEMP/wrangler-output.ndjson"`, runs
   `npx wrangler versions upload --config worker/wrangler.json --tag "$TAG"
   --message "release $TAG"` once under `set -euo pipefail`, extracts
   `version_id` with
   `jq -r 'select(.type == "version-upload") | .version_id' ... | tail -n 1`
   and writes it to `$GITHUB_OUTPUT`. Any wrangler failure (such as the
   `code: 10007` answer of 0.1.69's first attempt) fails the job at once.
3. "Deploy the Worker version": `npx wrangler versions deploy
   "$VERSION_ID@100%" --config worker/wrangler.json -y`, with
   `VERSION_ID: ${{ steps.upload.outputs.version_id }}`.
4. "Verify the Worker and the site agree": a first loop (`seq 1 10`,
   `sleep 12`) POSTs `initialize` (output discarded) then `tools/call
   portfolio_overview` to `https://dmitriimashkov.com/mcp` and breaks on the
   first non-empty `.result.structuredContent.content_digest`. A second loop
   (`seq 1 60`, `sleep 30`) only fetches
   `https://dmitriimashkov.com/mcp-catalog.json?v=$TAG`, hashes it with
   `sha256sum` and compares to the frozen `worker_digest`. This is the defect:
   a digest read from an edge still on the previous version is never
   refreshed. `curl` calls have no `--max-time`, so the wall-clock bound is
   implicit.

The Worker already reports its release: `worker/dispatch.mjs` line 101
answers `initialize` with `serverInfo.version` = `getCatalog().release`, and
`worker/tools.mjs` lines 106-107 put `release: catalog.release` and
`content_digest` into the `portfolio_overview` structured content.
`scripts/build-mcp-catalog.mjs` line 216 sets `release: pkg.version`, and
`release-please-config.json` has `include-v-in-tag: false` and
`include-component-in-tag: false`, so the release tag (e.g. `0.1.70`) is
byte-equal to the reported `release`.

`test/mcp-worker-workflow.test.ts` splits the workflow into jobs and steps
with text slicing (`stepsOf`) and asserts: triggers, permissions, concurrency
group, environment in both jobs, the step order (finds the verify step by
`/sha256sum/`), that the digest step fetches `mcp-catalog.json`, has
`seq 1 60`, `sleep 30`, `::error::` and ends in `exit 1`, the rollback job's
shape, and that `CLOUDFLARE_*` appear only in step env of wrangler steps.

Journal entries live in `src/content/journal/`; the schema is in
`src/content.config.ts` (`journalSchema`) with lifecycle rules in
`src/lib/journal.ts` `statusEvidenceProblems`: `in_progress` forbids
`release`, `released_at` and `deployed_at`. `test/colophon.test.ts` requires
single-quoted timestamps for public entries; `test/indexing.test.ts` requires
`indexing`. The latest entry
(`2026-12-08-q33-the-site-shows-its-own-mcp-app.md`) is the format model.

Deployed state checked:
- `$MCTL_GITOPS_ROOT/services/labs/portfolio/values.yaml`: the site is the
  `labs` tenant's `portfolio` service, `image.tag: "0.1.70"`, ingress hosts
  `labs-portfolio.mctl.ai` and `dmitriimashkov.com`. This confirms the site
  side of the comparison (`mcp-catalog.json`) is served from
  `dmitriimashkov.com` by this service; nothing in this change touches it.
- The Worker `portfolio-mcp` is not in gitops (deployed by this repository's
  workflow per AGENTS.md); its deployed version was not observed in this run.
  No Cloudflare tool was used; the run log of 48164753403 was not read, the
  issue's account of it is taken as given.
- `gh issue view 272 --json createdAt`: `2026-12-09T09:10:32Z`.

## Proposed solution

All changes are in `.github/workflows/mcp-worker.yml` (deploy job only),
`test/mcp-worker-workflow.test.ts` and one new journal file.

### Upload step: bounded retry

Replace the single wrangler call with a loop of at most 3 attempts:

```bash
set -euo pipefail
export WRANGLER_OUTPUT_FILE_PATH="$RUNNER_TEMP/wrangler-output.ndjson"
uploaded=""
for attempt in $(seq 1 3); do
  rm -f "$WRANGLER_OUTPUT_FILE_PATH"
  if npx wrangler versions upload --config worker/wrangler.json --tag "$TAG" --message "release $TAG"; then
    uploaded=yes
    break
  fi
  echo "::warning::wrangler versions upload failed on attempt $attempt of 3"
  [ "$attempt" -lt 3 ] && sleep 20
done
if [ -z "$uploaded" ]; then
  echo "::error::wrangler versions upload failed 3 times for $TAG"
  exit 1
fi
version_id="$(jq -r 'select(.type == "version-upload") | .version_id' "$WRANGLER_OUTPUT_FILE_PATH" | tail -n 1)"
# existing empty/null check and $GITHUB_OUTPUT write unchanged
```

`rm -f` before every attempt means the version id can only come from the
attempt that succeeded in this run; a version a failed attempt may have
partly created is never read and never deployed. `if` keeps `set -e` from
ending the step on a failed attempt. The deploy step is unchanged and still
reads only `steps.upload.outputs.version_id`. Worst case added: 2 x 20 s.

### Verify step: one loop, release-gated

```bash
set -euo pipefail
mcp=https://dmitriimashkov.com/mcp
hdr=(-H 'content-type: application/json' -H 'accept: application/json, text/event-stream')
deadline=1800
worker_release=""; worker_digest=""; site_digest=""; server_version=""
for attempt in $(seq 1 60); do
  server_version="$(curl -fsS --max-time 10 "${hdr[@]}" -X POST "$mcp" \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize",...}' \
    | jq -r '.result.serverInfo.version // empty' || true)"
  overview="$(curl -fsS --max-time 10 "${hdr[@]}" -H 'MCP-Protocol-Version: 2025-11-25' -X POST "$mcp" \
    -d '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"portfolio_overview","arguments":{}}}' || true)"
  worker_release="$(printf '%s' "$overview" | jq -r '.result.structuredContent.release // empty' 2>/dev/null || true)"
  worker_digest="$(printf '%s' "$overview" | jq -r '.result.structuredContent.content_digest // empty' 2>/dev/null || true)"
  site_digest="$(curl -fsS --max-time 10 "https://dmitriimashkov.com/mcp-catalog.json?v=$TAG" | sha256sum | cut -d' ' -f1 || true)"
  if [ "$worker_release" = "$TAG" ] && [ -n "$worker_digest" ] && [ "$worker_digest" = "$site_digest" ]; then
    echo "Worker $worker_release and site agree on $worker_digest after ${SECONDS}s"
    exit 0
  fi
  echo "attempt $attempt: initialize=${server_version:-none} release=${worker_release:-none} worker=${worker_digest:-none} site=${site_digest:-none}"
  [ "$SECONDS" -ge "$deadline" ] && break
  sleep 30
done
echo "::error::release $TAG: the Worker reports release ${worker_release:-none} with content_digest ${worker_digest:-none}, the site's mcp-catalog.json digest is ${site_digest:-none}, after ${SECONDS}s"
exit 1
```

Notes:
- The release check and the digest come from the same `portfolio_overview`
  response, so the digest compared is one the Worker served while reporting
  `$TAG`. `serverInfo.version` is read and logged per attempt for diagnosis;
  it is not the gate (see requirements Open questions).
- `${SECONDS}` (bash builtin, reset at step start since each `run:` is a new
  shell) gives both the deadline and the waited time in the message.
  `seq 1 60` with `sleep 30` and the `SECONDS >= 1800` break bound the step at
  30 minutes of waiting; each `curl` has `--max-time 10`, so a hanging
  request cannot stretch it. The empty-site-digest case (curl fails) gives
  the SHA-256 of empty input, which never equals a real Worker digest and
  `-n "$worker_digest"` guards the empty Worker case.
- The old pre-loop (`seq 1 10`, `sleep 12`) is removed. The step keeps the
  substrings the existing tests look for (`sha256sum`, the catalog URL,
  `seq 1 60`, `sleep 30`, `::error::`, ends in `exit 1`, no `CLOUDFLARE_`).
- The existing comment "The site rolls out in parallel through
  release-deploy; wait for it." moves above the loop and is extended to say
  the Worker is re-read too because an edge may still serve the previous
  version for a short time after `versions deploy`.

Nothing outside the deploy job's upload and verify steps changes:
`permissions`, `concurrency`, `environment`, `timeout-minutes: 60` and the
`rollback` job stay byte-identical.

### Tests (`test/mcp-worker-workflow.test.ts`)

Add, in the existing text-slicing style:

- Helper `verifyStep` = the deploy step matching `/sha256sum/`; `loopBody` =
  text from `for attempt in $(seq 1 60); do` to the last `\n          done\n`
  of the step.
- "the Worker digest is read only inside the verify loop": the step contains
  exactly one `for attempt in $(seq` loop; every occurrence of
  `content_digest`, `portfolio_overview` and `mcp-catalog.json` in the step
  lies within `loopBody` (outside it, only the `::error::` line may mention
  `worker_digest`, and that line must not contain `curl`).
- "the verify loop checks the Worker release against the tag before
  comparing digests": `loopBody` matches
  `/structuredContent\.release/` and `/"\$worker_release" = "\$TAG"/`, and the
  index of that release comparison is not after the index of
  `"$worker_digest" = "$site_digest"`, and both are on the same `if` line or
  the release check precedes it.
- "the failure message names tag, Worker release, both digests and time
  waited": the `::error::` line in the step contains `$TAG`,
  `worker_release`, `worker_digest`, `site_digest` and `SECONDS`.
- "the verify step is bounded at 30 minutes": `seq 1 N` x `sleep S`
  <= 1800, a `deadline=1800` (or a literal <= 1800) compared with `SECONDS`,
  and every `curl` line in the step has `--max-time`.
- "the upload step retries a bounded number of times": the step matching
  `/wrangler versions upload/` contains `for attempt in $(seq 1 N)` with
  2 <= N <= 5, a `sleep`, an `rm -f "$WRANGLER_OUTPUT_FILE_PATH"` inside the
  loop and before the `wrangler versions upload` call, an `if npx wrangler
  versions upload` (or `||`) guard, and `::error::` followed by `exit 1`
  after the loop.
- "the deploy step deploys only the uploaded version id": the deploy step's
  `VERSION_ID` env is exactly `${{ steps.upload.outputs.version_id }}`.

Existing tests stay as they are (they still pass against the new text).

### Journal entry

New file
`src/content/journal/2026-12-09-q34-mcp-worker-verifies-against-the-release-it-deployed.md`,
frontmatter only (as the other entries), `status: in_progress`, no `release`,
`released_at`, `deployed_at` (forbidden for `in_progress` by
`statusEvidenceProblems`); `pr` and `merged_at` are left out (the PR number is
not known when the implementer writes the file):

```yaml
---
service: portfolio
issue: https://github.com/mctlhq/portfolio/issues/272
proposal_slug: issue-272-q34-mcp-worker-verifies-against-a-stale
status: in_progress
visibility: public
indexing: noindex
title:
  en: "Q34: The MCP Worker release check reads the Worker again on every attempt"
  ru: "Q34: Проверка выпуска MCP Worker'а заново читает Worker на каждой попытке"
seoTitle: "Q34: The MCP Worker release check reads the Worker again — Dmitrii Mashkov"
decided:
  en: "The mcp-worker workflow now fails a release only when the Worker and the site really disagree. Its last step used to read the Worker's content digest once and then wait for the site to match it; on release 0.1.69 that one read came from an edge still serving the previous version, and a healthy release was reported as failed after 30 minutes. The step now reads the Worker and the site again on every attempt, compares the digests only when the Worker reports the release being deployed, and stops at 30 minutes with a message that names the tag, the Worker's release, both digests and the time waited. The upload of the Worker version is retried up to three times, because the Cloudflare API once answered that the Worker did not exist and the unchanged re-run worked; the version deployed is always the one uploaded in the same run. Checked by structural tests of the workflow. Not checked: a real release run, which the next release provides."
  ru: "Workflow mcp-worker теперь отмечает выпуск как неудачный только тогда, когда Worker и сайт действительно расходятся. Его последний шаг раньше читал дайджест содержимого Worker'а один раз и затем ждал, пока с ним совпадёт сайт; на выпуске 0.1.69 это единственное чтение пришлось на узел, который ещё отдавал предыдущую версию, и исправный выпуск через 30 минут был отмечен как неудачный. Теперь шаг на каждой попытке заново читает и Worker, и сайт, сравнивает дайджесты только тогда, когда Worker сообщает о развёртываемом выпуске, и останавливается через 30 минут с сообщением, в котором названы тег, выпуск Worker'а, оба дайджеста и время ожидания. Загрузка версии Worker'а повторяется до трёх раз, потому что API Cloudflare однажды ответил, что Worker не существует, а неизменённый повторный запуск прошёл; развёртывается всегда та версия, которая загружена в том же запуске. Проверено структурными тестами workflow. Не проверено: настоящий запуск выпуска, его даст следующий выпуск."
issue_opened_at: '2026-12-09T09:10:32Z'
interventions: []
---
```

The text above is the copy; the implementer uses it character for character.

## Alternatives

1. **Keep two loops, but re-read the Worker inside the site loop.** Would fix
   the stale value but keep a first loop that reads a digest outside the
   comparison loop, which AC 6 of the issue forbids, and splits the 30-minute
   budget awkwardly. Dropped for one loop that reads both sides.
2. **Gate on `serverInfo.version` from `initialize` instead of `release` from
   `portfolio_overview`.** Allowed by the issue, but the two are separate
   HTTP requests and may be answered by different Worker versions while the
   edge rolls over, so a digest could still come from the old version.
   Using the `release` in the same response closes that gap; `initialize` is
   still logged.
3. **Ask Cloudflare which version is active (`wrangler versions view` /
   `deployments status`) before verifying.** Needs the API token in the
   verify step (the current test forbids `CLOUDFLARE_` there) and still says
   nothing about what a given edge serves. Dropped.
4. **Upload retry via a generic retry action.** Adds a third-party action
   with access to the Cloudflare token in a protected environment. A
   three-iteration shell loop is enough. Dropped.

## Platform impact

- No migration, no runtime change: only CI behaviour of the `deploy` job.
  The Worker, the site, nginx and routes are untouched.
- Time: a successful verify now ends as soon as both sides agree (typically
  within a minute); worst case stays 30 minutes plus at most 3 x 10 s of HTTP
  timeouts in the last attempt. Upload adds at most 40 s of pauses when it
  fails. Both stay well inside `timeout-minutes: 60`.
- Request load on the Worker: two requests per 30 s for at most 30 minutes,
  far below the Worker's own rate limit (60 per 60 s per address,
  `worker/wrangler.json`).
- Risk: a retried upload after a failure that actually created a version
  leaves an extra, never-deployed version in the Worker's version list.
  Harmless; the deployed id is always the last successful upload's.
- Risk: if the Worker ever reports `release` in a different form than the
  tag (e.g. with a `v`), every release would fail verification. Mitigated by
  `release-please-config.json` (`include-v-in-tag: false`) and
  `scripts/build-mcp-catalog.mjs` (`release: pkg.version`); the failure
  message names both values, so such a mismatch is obvious.
- Permissions, concurrency, environment and the `rollback` job are unchanged.
