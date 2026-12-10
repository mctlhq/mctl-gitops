# Q35: the /mcp-app/ rate-limit message clears on the next answer, and the view build is checked to drop only comments

## Context

Issue mctlhq/portfolio#271 closes two P3 findings from the review of
mctlhq/portfolio#267 on the page `/mcp-app/` (release 0.1.70).

First, when the public endpoint answers HTTP 429, the host bridge
(`src/mcp-app/host.mjs`, `bootHost`) copies the `mcp-rate-limited` template
(`mcpRateLimited`: "Too many requests. Try again in a minute.") into the
`role="status"` element `.mcp-app-status`. Nothing ever empties that element
again. A visitor who waits and clicks again gets a working view with the stale
message still under it.

Second, `slimJs` inside `buildApp` in `scripts/build-mcp-catalog.mjs` trims
every line of `src/mcp-app/view.mjs` and drops every line whose trimmed text
starts with `//`, `/**`, `*/` or `* `. Today those lines are all comments. A
line like that inside a multi-line template literal would be removed without
any warning. The script would still parse, and
`test/mcp-app-built-script.test.ts` would still pass. The same trimming also
removes the leading indentation of every line, which would change the text of
a multi-line template literal. This proposal adds a test that compares the
token streams of the source and the slimmed script, so the build fails
(`prebuild` runs `npm test`) whenever slimming changes anything but comments
and whitespace between tokens.

## User stories

- AS a visitor of `/mcp-app/` I WANT the "too many requests" message to go
  away once the view works again SO THAT the page does not report an error
  that no longer applies.
- AS the maintainer I WANT the build to fail if slimming the view's script
  removes or changes anything that is not a comment SO THAT the Worker never
  serves a view whose strings were silently changed.

## Acceptance criteria (EARS)

- WHEN a tool call made by the host bridge returns HTTP 200 with a JSON-RPC
  `result`, THE SYSTEM SHALL call the new `createHost` option `onAnswered`
  once for that call.
- WHEN `onAnswered` fires in `bootHost`, THE SYSTEM SHALL empty the
  `.mcp-app-status` (`role="status"`) element.
- WHEN the endpoint answers 429, then a later call succeeds, then a further
  call gets 429, THE SYSTEM SHALL show the `mcpRateLimited` content in the
  status element, then leave it empty, then show the content again. A test
  in `test/mcp-page-host.test.ts` drives this sequence through `bootHost`.
- IF a call fails with any status other than 429 (unavailable), THEN THE
  SYSTEM SHALL not call `onAnswered`, and SHALL leave the status element as
  it was.
- WHILE the change is in place THE SYSTEM SHALL keep `dist/mcp-app/host.js` at
  most 8192 bytes with no `import` statement or `import()` call (enforced by
  `scripts/check-dist.mjs`), and SHALL leave the site CSP and the frame CSP
  unchanged.
- WHEN `npm test` runs, THE SYSTEM SHALL parse the source of
  `src/mcp-app/view.mjs` and the module script that `buildApp()` embeds in the
  view, using the TypeScript parser (`typescript`, already a devDependency),
  and SHALL fail if the two token sequences differ in any token's kind or
  text. Comments and whitespace between tokens are not tokens. The text of
  string, template-literal and regular-expression tokens is compared in full,
  including newlines and indentation inside a template literal.
- WHEN the comparison helper is given a source with a multi-line template
  literal and its `slimJs` output, where that literal contains a line that
  starts with `* `, `*/` or `//` or contains an indented line, THE SYSTEM
  SHALL report a difference. A test holds this, so the guard is shown to
  catch exactly the hazard in the issue.
- WHILE the change is in place THE SYSTEM SHALL produce a view resource
  (`ui://portfolio/app`) byte for byte equal to the one before this change,
  within `APP_MAX_BYTES` (40960), and SHALL keep every `tools/call` answer
  byte for byte equal to the fixtures in `test/fixtures/mcp-0.1.68/`.
- IF the view's bytes change after all, THEN THE SYSTEM SHALL keep to the
  compatibility rule of ADR-0007 and ADR-0008: nothing listed by a previous
  release is removed or retyped. `test/mcp-compat.test.ts` and
  `test/mcp-app-compat.test.ts` keep passing.
- WHEN the cycle lands THE SYSTEM SHALL contain one journal entry for it under
  `src/content/journal/` with the copy given below.

### Journal copy (exact text)

- `title.en`: "Q35: The MCP App rate-limit message clears, and the view build is checked to drop only comments"
- `title.ru`: "Q35: Сообщение о лимите запросов в MCP App исчезает, а сборка вида проверяет, что убирает только комментарии"
- `seoTitle`: "Q35: The MCP App rate-limit message clears — Dmitrii Mashkov"
- `decided.en`: "On /mcp-app/, the message about too many requests now disappears as soon as a later request from the view succeeds, and it comes back if the limit is hit again. Before, it stayed under a working view until the page was reloaded. The script of the view is still shortened at build time by dropping comment lines, but a test now parses the original and the shortened script and fails the build if they differ in anything except comments and spacing, including text inside multi-line strings. The view the endpoint serves did not change by a single byte. Checked by automated tests. Not checked by hand in a browser."
- `decided.ru`: "На странице /mcp-app/ сообщение о слишком большом числе запросов теперь исчезает, как только следующий запрос вида проходит успешно, и появляется снова, если лимит исчерпан ещё раз. Раньше оно оставалось под работающим видом до перезагрузки страницы. Скрипт вида по-прежнему сокращается при сборке за счёт удаления строк с комментариями, но теперь тест разбирает исходный и сокращённый скрипт и останавливает сборку, если они различаются чем-либо, кроме комментариев и пробелов, включая текст внутри многострочных строк. Вид, который отдаёт эндпоинт, не изменился ни на байт. Проверено автоматическими тестами. Вручную в браузере не проверялось."

## Out of scope

- Any other change to the page, the view or the Worker. In particular
  `slimJs` and `slimCss` keep their output, the text of `mcpRateLimited`
  stays the same, and the fallback block (`onUnavailable` /
  `.mcp-app-fallback`) keeps its current show/hide behaviour.
- The `mcp-worker` workflow (mctlhq/portfolio#266).
- Replacing `slimJs` with a minifier or any new dependency.

## Open questions

- After a 429, a following call that fails as "unavailable" (404, 5xx,
  network error) leaves the rate-limit message in place. The issue only asks
  for clearing on success, so this proposal does not change that case.
- The issue says "Copy: None", but the journal entry has bilingual `title`
  and `decided` fields. Following AGENTS.md ("the copy is the contract"), this
  proposal supplies that text above. The reviewer should check the Russian.
- AC3 allowed either a literal-aware stripper or a failing test. This
  proposal picks the test (see design.md, Alternatives). The result is that a
  future view edit with such a line fails the build rather than being
  stripped correctly. That is intended.
