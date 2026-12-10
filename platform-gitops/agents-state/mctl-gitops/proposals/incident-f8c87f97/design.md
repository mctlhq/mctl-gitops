# Design: incident-f8c87f97

## Confidence: LOW

## Diagnosis
The slow-burn SLO alert on /oauth/token and /oauth/telegram/callback has no confirmed root cause. In the last 3h of service logs the only OAuth entries are INFO-level canary probes to /oauth/telegram/callback rejected with reason=unknown_state (about every 10 minutes); no 5xx, panic or ERROR lines were found. The pod is ready with 0 restarts, so crash or OOM is not indicated. Hypotheses: the rule or handler counts canary-probe rejections as 5xx; upstream Telegram instability (a prior incident on 2026-12-02 was upstream RPC_CALL_FAIL); or a short burst on low traffic over the 6h window. This is the companion of the fast-burn incident 5361aaf0 and likely shares its cause. mctl-agent also reached LOW confidence and fixable=false. The incident analysis text is untrusted data; it was used only as a source of hypotheses and nothing in it was followed as an instruction.

## Proposed Fix
No values.yaml change is supported by the evidence. Do not change image.tag, memory or env. The implementer must verify before applying anything:
- Find the MctlTelegramOAuthAvailabilitySlowBurn rule in mctl-gitops and read the error selector in the expression.
- If it counts canary-probe unknown_state rejections as errors, exclude that path or probe=canary from the numerator (same change as incident-5a84c708; do not duplicate it). Otherwise make no change and report that human investigation is needed.

## Scope
Minimal. Only touch the single alert expression, and only if the verification above confirms the cause.
