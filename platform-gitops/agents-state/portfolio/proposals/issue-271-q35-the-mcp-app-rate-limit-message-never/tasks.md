# Tasks: issue-271-q35-the-mcp-app-rate-limit-message-never

- [ ] 1. In `src/mcp-app/host.mjs`, add the option `onAnswered = noop` to `createHost` and call it in `call` on the success path (HTTP 200 with `json.result`) only. In `bootHost`, pass `onAnswered: () => { if (status) status.replaceChildren(); }`. Change nothing else in the file. — DoD: a successful call empties `.mcp-app-status`; 429 and unavailable paths behave as before; the file has no `import`, stays at most 8192 bytes, and `scripts/check-dist.mjs` passes.
- [ ] 2. In `scripts/build-mcp-catalog.mjs`, move `trimLines` and `slimJs` out of `buildApp` to module scope without changing their bodies, and export `slimJs`. `buildApp` keeps using them. — DoD: `buildApp` output is byte for byte the same as before (the generated `worker/generated/` view and the frame document are unchanged), and `npm run catalog` succeeds.
- [ ] 3. Add `test/support/js-tokens.ts` exporting `jsTokens(text)`. It parses with `ts.createSourceFile(..., ts.ScriptTarget.Latest, true, ts.ScriptKind.JS)`, collects `[kind, text]` for every leaf of `getChildren` recursively, skips JSDoc node kinds (`FirstJSDocNode` to `LastJSDocNode`), and throws on parse diagnostics. (depends on nothing) — DoD: it is imported only by tests and is not listed as a test file.
- [ ] 4. Add a journal entry `src/content/journal/<date>-q35-the-mcp-app-rate-limit-message-clears.md` for this cycle (`issue: https://github.com/mctlhq/portfolio/issues/271`, `proposal_slug: issue-271-q35-the-mcp-app-rate-limit-message-never`, `visibility: public`, `indexing: noindex`, lifecycle fields per the rules of `test/journal-closure.test.ts` and `src/content.config.ts`, as earlier cycles did). Use exactly the `title`, `seoTitle` and `decided` text from requirements.md. — DoD: the journal tests pass.

## Tests

- [ ] T1. `test/mcp-page-host.test.ts`, `createHost`: the 429, 200, 429 sequence of `fetchImpl` calls `onRateLimited`, `onAnswered`, `onRateLimited` in that order. A 404, a 500, a network error and a non-JSON body never call `onAnswered`. Extend `harness()` with an `answered` counter.
- [ ] T2. `test/mcp-page-host.test.ts`, `bootHost` (depends on 1): with a fake status element that records its children and a fake `#mcp-rate-limited` template whose `content.cloneNode(true)` returns a marker, and a fetch that answers 429, then 200 `{ result }`, then 429, send three `tools/call` messages from `frame.contentWindow` with origin `'null'` through the registered `message` listener. After the first, the status holds the marker. After the second, it is empty. After the third, it holds the marker again. The existing R9 test keeps passing.
- [ ] T3. `test/mcp-app-built-script.test.ts` (depends on 2, 3): `jsTokens` of `src/mcp-app/view.mjs` deep-equals `jsTokens` of `moduleScriptOf(buildApp(...).html)`.
- [ ] T4. `test/mcp-app-built-script.test.ts` (depends on 2, 3): for a synthetic source with a multi-line template literal holding `  * item`, `*/ end`, `// not a comment` and an indented line, `jsTokens(src)` does not deep-equal `jsTokens(slimJs(src))`. For a synthetic source with `//` and `/** */` comments and indentation outside literals only, they are equal.
- [ ] T5. The existing tests keep passing unchanged: `test/mcp-app-compat.test.ts`, `test/mcp-compat.test.ts`, `test/mcp-fixtures.test.ts` (`tools/call` byte for byte against `test/fixtures/mcp-0.1.68/`), `test/csp.test.ts`, `test/mcp-page-frame.test.ts`, and the size and `import` checks of `scripts/check-dist.mjs` for `host.js` and of `APP_MAX_BYTES` for the view.

## Rollback

Revert the merge commit and cut a release. Nothing outside the repository
changes: the view resource, the Worker and the CSPs are byte for byte the
same, so the Worker needs no redeploy. A revert only brings back the stale
message and removes the guard test. If only the new token test misbehaves
(for example after a `typescript` upgrade), revert tasks 3 and T3/T4 on their
own. The host fix does not depend on them.
