# S1: local, print-only SIWC review of one DevLoop proposal

## Context

First slice of the pre-approval review gate recorded in the mctlhq/mctl-agents#891 proposal. The owner can run an OpenAI review of a pinned proposal before deciding on it. The same command is the harness for the later model comparison.

## Authority

Owner GO of 2026-12-07 for S1 only: implement the command below by pull request. It does not cover S2-S5, the ten-proposal comparison, review requests or receipts, DevLoop enrollment or any server change. `.status.yaml` stays `proposed`, so no DevLoop implementer runs this proposal; Codex writes the code and Claude reviews it.

Depends on mctlhq/mctl-gitops#3321 (SIWC sign-in in `cli/mctl`) being merged first.

## Acceptance

Command
- `mctl openai review <service>/<slug> [--model <slug>] [--ref <40-hex commit>] [--json]` reviews one proposal. `<service>` accepts `.github`. Other characters are refused before any request.
- Without `--ref` the command resolves mctl-gitops `main` to a full commit SHA once and reads everything at that SHA.
- It uses the saved SIWC session. Without one it says how to sign in and sends nothing.

Subject
- The content digest equals `content_digest_of` in mctl-agents `orchestrator/proposal_state.py`, including the difference between an absent and an empty file. Go tests use the vectors of `tests/test_proposal_digest.py`.
- A failed or partial read is an error, never an absent file. A missing proposal directory is an error.
- Evidence over the size limit is refused, never truncated.

Data boundary
- All GitHub reads are anonymous. No GitHub, MCTL or other token is attached to them, so only public content can reach the provider.
- The source issue is read from `.status.yaml` and must be in the `mctlhq` organisation. If its title and body cannot be read, `matches_issue` is `unobserved`.

Request
- One Responses request per invocation with `store: false` and `stream: true`, no `tools` field, a 300-second deadline, no retry and no model fallback.
- The rubric is trusted instruction text from the binary. Proposal and issue text are passed as data.

Verdict
- Criteria are those of `proposal_v1`: `scope_bounded`, `contracts_specified`, `acceptance_testable`, `rollback_defined`, `matches_issue`. Outcomes are `PASS`, `CHANGES_REQUESTED`, `NEEDS_HUMAN`, `UNOBSERVABLE`.
- The CLI derives the outcome. `PASS` needs all five criteria `met` and no P0, P1 or P2 finding. Any `unobserved` criterion excludes `PASS` and `CHANGES_REQUESTED`. A model-stated outcome can only make the result worse.
- Non-JSON output, unknown or duplicate criteria, an incomplete stream, an oversized event, a quota error or a timeout give `UNOBSERVABLE` with a reason.
- The exit code is 0 only for `PASS`.

Output
- Print the service, slug, gitops commit, content digest, issue hash, rubric, requested model, provider-reported model, outcome, criteria, findings and token usage. An unreported value is `UNMEASURED`.
- Strip terminal control characters from model and issue text.
- Write nothing to GitHub or mctl-api. The output is advice: it is not a receipt and authorizes nothing.
- Tokens are never printed, logged or passed in argv.
