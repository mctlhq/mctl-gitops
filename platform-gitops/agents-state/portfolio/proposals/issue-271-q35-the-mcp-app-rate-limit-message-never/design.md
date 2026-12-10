# Design: issue-271-q35-the-mcp-app-rate-limit-message-never

## Current state

### Host bridge (`src/mcp-app/host.mjs`)

- `createHost({ frame, fetchImpl, endpoint, allow, protocolVersion, release,
  context, onReady, onRateLimited, onUnavailable, openWindow, setHeight })`
  returns `{ onMessage, sendContext }`. The inner `call(name, args)` POSTs a
  `tools/call` to `/mcp`. On HTTP 429 it calls `onRateLimited()` and resolves
  to `{ error: { message: 'rate_limited' } }`. A network error, a status other
  than 200, a body that is not JSON, or a missing `result` all call
  `onUnavailable()`. A 200 response with `json.result` resolves to
  `{ result }` and calls no callback.
- `call` is used by two cases of `onMessage`: `ui/notifications/initialized`
  (the first `portfolio_list_projects`) and `tools/call` (every later click
  in the view).
- `bootHost(win)` finds `#mcp-app`, its `.mcp-app-fallback` and
  `.mcp-app-status`. `onRateLimited` clones `<template id="mcp-rate-limited">`
  into the status element with `status.replaceChildren(...)`. No code ever
  empties it, which is finding 1.
- `src/pages/mcp-app/index.astro` line 37 renders
  `<p class="mcp-app-status" role="status"></p>`, and line 56 renders the
  template with `<Lang en={ui.mcpRateLimited.en} ru={ui.mcpRateLimited.ru} />`.
- `src/pages/mcp-app/host.js.ts` serves `host.mjs` byte for byte as
  `/mcp-app/host.js`. `scripts/check-dist.mjs` (`checkJsFile`) caps it at
  `MAX_MCP_HOST_BYTES` (8192) and rejects `import`. Today `host.mjs` is 6640
  bytes.
- `test/mcp-page-host.test.ts` has a `harness()` for `createHost` with
  counters for `ready`, `limited` and `unavailable`, an R20 test (a single
  429), and an R9 `bootHost` test whose fake `box.querySelector` returns
  `{ replaceChildren() {} }` for the status element.

### View build (`scripts/build-mcp-catalog.mjs`, `buildApp`)

- `trimLines` strips the leading and trailing whitespace of every line and
  drops empty lines. `slimJs = trimLines(text).filter((l) =>
  !/^(\/\/|\/\*\*|\*\/|\*(\s|$))/.test(l))`. Both are closures inside
  `buildApp`. The result replaces `/*JS*/` in `view.html`, and the total
  output is checked against `APP_MAX_BYTES = 40960`.
- `src/mcp-app/view.mjs` (13349 bytes) has only single-line template
  literals today (for example lines 47 to 125), so the current filter removes
  only comments. A multi-line template literal would lose its indentation and
  any line starting with `* `, `*/` or `//`, which is finding 2.
- `test/mcp-app-built-script.test.ts` imports the built script
  (`test/support/built-view.ts`, `importBuiltView`, `moduleScriptOf`). It
  asserts that no comment line survived and that the `https://` regular
  expression is intact. It cannot see a line removed from inside a literal.
- `typescript` 6.0.3 is already a devDependency in `package.json` and is
  locked in `package-lock.json`. No test imports it yet.

### Compatibility

- ADR-0007 (compatibility rule, issue #250) and ADR-0008 (`tools/call` byte
  for byte, held by `test/fixtures/mcp-0.1.68/` and
  `test/mcp-app-compat.test.ts`).

Deployed state checked:
- `/workdir/mctl-gitops/platform-gitops/services/labs/portfolio/values.yaml`:
  the service `portfolio` in tenant `labs`, image tag `0.1.71`. The site is
  static nginx. Nothing in this proposal changes deployed configuration.
- The Cloudflare Worker `portfolio-mcp` is deployed by this repository's
  release workflow, not through gitops. Its live state was not observed in
  this run. It is not needed because the Worker does not change.
- No mctl MCP tool calls were made; the gitops checkout answered the only
  deployment question.

## Proposed solution

### 1. Clear the status element on a successful answer

- Add an option `onAnswered = noop` to `createHost`. In `call`, on the success
  path (`json && json.result`), call `onAnswered()` before returning
  `{ result }`. That path covers both `ui/notifications/initialized` and
  `tools/call`, so whichever successful call comes first after a 429 clears
  the message.
- In `bootHost`, pass `onAnswered: () => { if (status) status.replaceChildren(); }`.
  `replaceChildren()` with no arguments empties the element. An empty live
  region announces nothing, so calling it when it is already empty is
  harmless. A later 429 runs the existing `onRateLimited` and clones the
  template in again.
- Nothing else changes: no new DOM, no new text, no CSP change. The addition
  is about 100 bytes, so `host.js` stays near 6.8 kB, under 8192, with no
  `import`.

### 2. Check that slimming the view's script changes only comments (test, not a new stripper)

- Move `trimLines` and `slimJs` from inside `buildApp` to module scope in
  `scripts/build-mcp-catalog.mjs`, and export `slimJs`. The function body
  stays the same, so the output bytes stay the same.
- Add a support module `test/support/js-tokens.ts` with
  `jsTokens(text: string): Array<[kind: number, text: string]>`. It parses
  `text` with `ts.createSourceFile('view.mjs', text, ts.ScriptTarget.Latest,
  true, ts.ScriptKind.JS)`, walks `node.getChildren(sourceFile)`
  recursively, and collects `[node.kind, node.getText(sourceFile)]` for every
  leaf (a node with no children). It skips JSDoc nodes (kinds between
  `ts.SyntaxKind.FirstJSDocNode` and `ts.SyntaxKind.LastJSDocNode`), because
  `getChildren` includes them in JS files. It throws if
  `sourceFile.parseDiagnostics` (read defensively, since it is internal) is
  not empty. Comments and whitespace are trivia and never leaves. String,
  template (head, middle, tail, no-substitution) and regular-expression
  tokens carry their full source text, newlines and indentation included.
  So a dropped line or stripped indentation inside a literal changes a leaf.
- In `test/mcp-app-built-script.test.ts` add:
  - a test that `jsTokens(readFileSync('src/mcp-app/view.mjs'))` deep-equals
    `jsTokens(moduleScriptOf(html))` for the `buildApp` output;
  - a test that, for a synthetic source with a multi-line template literal
    holding the lines `  * item`, `*/ end` and `// not a comment`,
    `jsTokens(src)` does not deep-equal `jsTokens(slimJs(src))`, and that for
    a source that differs from its slimmed form only in comments and
    indentation outside literals, the two are equal. This shows the guard
    detects the hazard and has no false positive on today's style.
- The existing tests in that file stay as they are.

Why a test and not a literal-aware stripper: telling a regular expression
from a division needs a parser, not a line filter. A hand-written scanner
added to the build would be a new copy of the same kind of bug the issue
describes. Using the TypeScript scanner inside the build would put a heavy
devDependency on the build path and would very likely change the view's
bytes, which would then need the ADR-0007/0008 compatibility work. The test
uses the TypeScript parser only to check, keeps the view byte for byte the
same, needs no new dependency, and fails the build (`prebuild` runs
`npm test`) at the exact moment the hazard would appear.

## Alternatives

1. **Literal-aware stripper in `slimJs`** (a small scanner that tracks
   quotes, template literals and `${}` nesting). Dropped: regular-expression
   literals need context to tell them from division, which a small scanner
   handles badly. A mistake there is invisible in the same way as the current
   one, and the change would likely alter the view's bytes.
2. **Strip with `ts.transpileModule({ removeComments: true })` in the
   build.** Dropped: it re-prints the code, so the view's bytes and possibly
   its size change, which pulls in compatibility work. It also adds
   `typescript` to the build path of a script that today has no such import.
3. **Stop slimming the view's script.** Dropped: it adds several kilobytes to
   a resource capped at 40960, and it changes the view's bytes for no gain to
   the user.
4. **For finding 1, hide the status element on `onReady` or on frame
   messages instead.** Dropped: `onReady` fires once, at `ui/initialize`, not
   after a later recovery. Clearing when the endpoint actually answers is the
   event that means the limit no longer applies.

## Platform impact

- Migrations: none. No gitops, Worker, CSP or header change.
- Backward compatibility: `createHost` gains an optional callback with a
  no-op default, so existing callers and tests are unaffected. The view
  resource and every `tools/call` answer stay byte for byte the same, so
  ADR-0007/0008 compatibility holds trivially.
- Resources: `host.js` grows by about 100 bytes, still under its 8192-byte
  cap. The new tests parse about 13 kB twice with TypeScript, which adds well
  under a second to `npm test`.
- Risks and mitigations:
  - `typescript` internals (`parseDiagnostics`) or how JSDoc appears in
    `getChildren` may differ between versions. Mitigations: skip JSDoc by
    kind range, read `parseDiagnostics` defensively, and rely on the existing
    `importBuiltView` test as the authoritative parse check.
  - A future edit to `view.mjs` that adds a multi-line literal with a
    comment-looking or indented line will fail `npm test` and so the build.
    That is the intended behaviour. The fix then is to change `slimJs`, in
    its own reviewed cycle.
