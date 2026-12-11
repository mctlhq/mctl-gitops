# Automatic SIWC proposal review worker on the owner's Mac

## Context

mctlhq/mctl-agents#891. Goal: Codex reviews a proposal by itself, and the MFA decide page shows the owner whether it is ready, not ready, or ready with remarks. This is the worker half. The server half is `agents-state/mctl-api/proposals/siwc-review-observe`; its routes, bodies, status codes and limits are the contract here and are not restated in full. It builds on the S1 command (`siwc-s1-local-proposal-review`), whose code is in `cli/mctl`.

## Authority

This proposal authorizes nothing: no implementer, no code, no identity, no key, no scheduled job, no configuration change. Each slice needs a separate owner GO. `.status.yaml` stays `proposed`.

## Scope

In: a machine identity as code, a one-shot worker command in `cli/mctl`, background consent, refresh-token reuse protection, a dedicated OS account with a LaunchAgent, alerts, kill switches.

Out: blocking approve, private repository text, more than one host or user, any hosted or shared runtime, tools for the model, writing to GitHub, auto-update, signed releases for other users.

Observe only: nothing here changes approve, reject or any DevLoop behaviour, and nothing here prevents a later enforce decision.

## Policy basis (an interpretation, not a legal conclusion)

OpenAI Sign in with ChatGPT terms, https://openai.com/policies/sign-in-with-chatgpt-terms/, effective 2026-11-04, section 3.1, as read on 2026-12-07:

- "Requests must be for the authenticated user and arise from their activity or expressly authorized automations or background processes."
- "Obtain express consent before background use."
- "Requests must originate from the user's local runtime or a remote runtime only that user controls."
- "Another user's activity must not trigger requests to the authenticated user's account."
- "Use the user's plan only for the application they connected."

The consumer terms for the EEA, Switzerland and the UK separately forbid "automatically or programmatically extracting data or Output" with no stated carve-out. On 2026-12-07 the owner accepted proceeding for personal use, reading the specific SIWC terms as permitting consented background use.

Re-check both texts before consent is first given, whenever either shows a new effective date, and at least every 90 days. Consent expires after 90 days, so the worker stops until the owner has looked again. If the permission is gone, narrower or unreadable, use the kill switch.

## Acceptance

Consent

- Nothing is claimed and nothing is sent to OpenAI by the worker without a current consent record. Missing, unreadable, malformed, expired, older-version or other-account consent counts as none.
- Consent is given by an explicit interactive command and can be revoked by one command that needs no network. Revocation during a job cancels the model request.

What may be sent

- One model request per claimed job: no `tools` field, `store: false`, 300-second deadline, no retry, no model fallback.
- Before that request the host rebuilds the evidence from anonymous public reads and requires it to be byte-identical to the claimed evidence, `gitops_commit` to be on mctl-gitops `main`, and the issue author to be on the host's own accepted list. An empty list, a failed read or any difference sends nothing.
- Who started the DevLoop is checked by mctl-api only. An initiator it cannot determine queues no job.

Credentials

- A refresh token is presented to the token endpoint at most once, across crashes, lost responses and failed Keychain writes. This holds for every `mctl openai` command, not only the worker.
- The worker uses only the review host machine key. It never reads or sends `MCTL_TOKEN`, an `mctl auth` sign-in or a GitHub token, and its account holds none.
- No token, key, assertion or job token appears in output, logs, argv or an uploaded result.
- The SIWC session and the host key are readable only by the dedicated OS account (and a host administrator).

Limits

- The server's reservation is authoritative: 1 concurrent, 3 per rolling 24 hours, 420-second job deadline. The host never raises them and adds one of its own: after quota exhaustion it claims nothing for 5 hours.

Failure behaviour

- Every claimed job ends in findings, a `fail` call, or server-side expiry. A failure is never uploaded as findings and never as an empty findings list.
- A worker that stops polling raises an alert, whatever the cause.

Repository

- No host name, account name, address, principal or user id, accepted-author list or private key is committed to mctl-gitops. A public key is committed, as for the existing machine users.
