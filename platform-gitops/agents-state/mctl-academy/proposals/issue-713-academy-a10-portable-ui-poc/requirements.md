# Academy A10: portable UI, A2UI and Workspace PoC

## Context

Issue mctlhq/mctl-academy#713 (epic #634, roadmap v1.2 / A10) asks for an
optional, bounded, synthetic PoC after native Apps and session parity: reuse
MCTL UI and Workspace contracts (mctlhq/.github#393, #430, #376), a
deterministic allowlisted A2UI projection only if evidence supports it, a
comparison of native shell, declarative renderer and no A2UI, and an ADOPT or
DEFER report. No arbitrary executable user code, new framework or service, or
platform change without separate approval; a Telegram Mini App only if
separately justified. The manifest makes A10 optional and dependent on A8
(#711), and X1 keeps it there. A2UI is not an MVP dependency. The owner GO of
2026-12-05 allows research, a `proposed` proposal and independent review only.

Owner decisions of 2026-12-05, recorded on #713: A10-D1..D5 (listed in
`design.md`). Under A10-D1 the PoC runs only when a second consumer is named.
None is named, so **the current verdict is DEFER**, on this analysis and without
a PoC. The criteria below describe a PoC that would run only after that
condition changes, A8 is complete (or a later owner manifest change is merged),
the digest is fresh and the owner gives a separate GO.

Evidence: mctl-academy `56bcf97607274d3a1e93f1bd09fcb019afd5c7e8`;
mctl-getmatch `eaf8618f6c5b160db6daf1393517186bce67f966`; external pages read
2026-12-05 (listed in `design.md`).

## User stories

- AS the owner I WANT an evidence-based ADOPT or DEFER on A2UI for Academy
  without paying for it in the product.
- AS a learner I WANT no change in speed, safety or accessibility from an
  experiment.
- AS the platform maintainer I WANT to know whether a portable UI descriptor has
  a real second consumer.

## Acceptance criteria (EARS)

Scope
- WHILE no second consumer with an owner who will use the same document is named
  THE SYSTEM SHALL keep the verdict DEFER and SHALL NOT run the PoC.
- IF the PoC runs THEN it SHALL compare the personal dashboard screen only
  (A10-D3).
- THE POC SHALL run locally or in CI on synthetic data only, with no production
  route, resource, flag, account, host registration or outbound model call.
- THE POC SHALL NOT be part of the shipped image or add a runtime dependency.
- THE POC SHALL use no question-bank content; fixtures are synthetic.
- THE POC SHALL compare, on one screen with equal data: V0 the native
  hand-written view, V1 the same screen from an A2UI v1.0 document drawn by a
  minimal closed-catalog renderer, V2 the same document drawn by an official
  renderer.

Safety
- THE A2UI document SHALL be produced only by a deterministic code projection of
  the tool result; no model-authored document, markup or code.
- EVERY A2UI variant, V1 and V2, SHALL accept only a fixed catalog id and
  allowlisted components, props and actions, and SHALL reject the whole document
  on anything unknown before any of it is drawn, showing the text fallback. If
  the official renderer cannot enforce this itself, the same validator runs in
  front of it; if it still draws a rejected document, V2 is FAIL.
- THE PROFILE SHALL use no A2UI functions, remote catalogs or remote assets.
- Actions SHALL map only to the existing read tools and to links already allowed
  for that view; text SHALL be set as text, never as markup.
- EVERY variant SHALL run under the same sandbox and CSP as the native view
  (empty allowlists, `connect-src 'none'`, no `eval` permission).

Verdict
- THE REPORT SHALL apply thresholds fixed before measurement and state ADOPT or
  DEFER, with raw and gzip sizes, parity, accessibility, security results, code
  size and the named second consumer or its absence.
- THE verdict SHALL be per A2UI variant. WHEN a measurement needed by a
  threshold for that variant or for the V0 baseline was not run THE REPORT SHALL
  say `NOT_RUN` and that variant SHALL not be ADOPT. A skipped variant is
  `NOT_RUN` and does not by itself block a verdict on the other.
- THE REPORT SHALL treat host support for A2UI as unverified unless a run shows
  it.

## Out of scope

Shipping A2UI; a Workspace product, builder, portal or gateway; AG-UI; changes
in `@mctlhq/ui` or mctlhq/.github; a Telegram Mini App; new tools, scopes or
data; mock or practice writes; real hosts.
