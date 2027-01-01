# Correct three over-broad claims on the site (Q43)

## Context
Three statements on the site say more than the platform does: "Services in production" counts four preview services, "explicit human gates before implementation and before merge" ignores that the agent can merge once review is clean, and "Every pull request passes an automated reviewer" ignores callers that skip AI review for listed paths. Only wording changes, in `src/i18n/ui.ts`.

## User stories
- AS a reader who checks claims against public history I WANT each statement to be true SO THAT I can trust the rest of the site.
- AS the site owner I WANT a test that blocks the old wording from returning SO THAT the correction is durable.

## Acceptance criteria (EARS)
- THE SYSTEM SHALL set `statServices` to EN `Deployed services` and RU `Развёрнутых сервисов`.
- THE SYSTEM SHALL replace the first sentence of the "Agentic delivery systems" / «Агентские системы доставки» `body` with, EN: `Role-specific agents that turn an issue into a proposal, an approved proposal into a pull request, and a clean review into a merge — with human approval before implementation and an automated review gate before merge.` and RU: `Ролевые агенты, которые превращают issue в предложение, одобренное предложение — в pull request, а чистое ревью — в мерж, с одобрением человека перед реализацией и автоматическим ревью перед мержем.` The remaining sentences of `body` stay unchanged in both languages.
- THE SYSTEM SHALL set the third item of `detailsGatesItems` to EN `Code changes go through an automated reviewer before merge; unresolved high-severity findings block the merge.` and RU `Изменения кода перед мержем проходят автоматическое ревью; незакрытые находки высокой серьёзности блокируют мерж.`
- WHEN searching `src/` THE SYSTEM SHALL contain none of: `Services in production`, `Сервисов в проде`, `explicit human gates before implementation and before merge`, `явными человеческими контрольными точками перед реализацией и перед мержем`, `Every pull request passes an automated reviewer`, `Каждый pull request проходит автоматического ревьюера`.
- IF any of those six strings returns to `src/i18n/ui.ts` THEN a test SHALL fail.
- THE SYSTEM SHALL leave the other `detailsGatesItems`, the other capabilities and the other stat labels unchanged in both languages, and `src/data/metrics.json` unchanged.
- WHEN `npm test` and the build run THE SYSTEM SHALL pass.
- THE SYSTEM SHALL include a journal entry for this cycle linking https://github.com/mctlhq/portfolio/issues/323, leaving unknown timestamps to the closing step.

## Out of scope
- Refreshing numbers (weekly snapshot PR #301); excluding previews in `scripts/snapshot-metrics.mjs`.
- Home page hero and the "humans hold the gates" sentence in About.
- Past journal entries, ADRs, `test/fixtures/` of released MCP versions.
- The PDF résumé.

## Open questions
None.
