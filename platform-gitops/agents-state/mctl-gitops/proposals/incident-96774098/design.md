# Design: incident-96774098

## Diagnosis
The investigate workflow mctl-agents-investigate-72aaf2a1 for issue mctlhq/.github#474 failed because the Claude Pro/Max OAuth account hit its five_hour usage limit (HTTP 429, window reset at 01:10 UTC, overage disabled: out_of_credits). The fallback account secret claude-code-oauth-token-2 is not set, so the workflow could not fall back and exited non-zero. No code or config defect was observed in the investigation itself; the issue was never analyzed. The same cause affected two other investigate runs within the same hour (mctl-telegram#1691, portfolio#266). The service log tool could not read logs (admins/mctl-agents is not a catalogued service), so the diagnosis rests on Argo workflow logs.

## Proposed Fix
1. Transient: the quota window has reset (01:10 UTC), so re-triggering the investigation for https://github.com/mctlhq/.github/issues/474 should succeed. No repo change needed for this.
2. Durable (optional): in the mctl-agents investigate workflow configuration in mctl-gitops, ensure the Vault/ExternalSecret key claude-code-oauth-token-2 is populated and mapped, so the existing fallback path can engage when the primary account is rate limited. Provisioning the secret value is a human/Vault action and must not be done by the implementer.

## Confidence: LOW
Only the 429 cause is confirmed. Whether token-2 is intentionally unset is unknown; verify before changing any secret wiring. If it is intentional, close with no repo change.

## Scope
Minimal. Do not alter secret values. Only touch the ExternalSecret mapping for the fallback token if it is missing from the manifest.
