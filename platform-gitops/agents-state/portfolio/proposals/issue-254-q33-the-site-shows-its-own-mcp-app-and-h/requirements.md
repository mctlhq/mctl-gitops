# Q33: the site shows its own MCP App and how to connect an assistant

## Context

`dmitriimashkov.com` has a public, read-only MCP endpoint at `https://dmitriimashkov.com/mcp` (ADR-0007, Cloudflare Worker `portfolio-mcp`). Since 0.1.69 (#253, ADR-0008) the endpoint also serves an MCP App view, `ui://portfolio/app`. A person browsing the site cannot see either of them today. The endpoint is mentioned only in `public/llms.txt` and in ADR-0007, and the view can only be seen inside a host that supports MCP Apps.

This proposal adds one page, `/mcp-app/`, linked from the footer. The page shows two paths side by side. The first is "use it here": the real view, built from the same build output as the resource the Worker serves, runs in a sandboxed iframe behind a small host bridge that calls the public endpoint. The second is "connect an assistant", which gives the endpoint URL. The page also carries a tool list generated from the same `tools/list` the Worker answers. It closes two P3 findings from the review of #263: the view moves focus on its first render, and the build strips comments from the view's script by regular expression with no test on the built script. Every visible text on the page is either a new string supplied by the issue (copied below, character for character) or an existing string or generated tool description.

## User stories

- AS a visitor of the site I WANT to try the portfolio's MCP App in my browser SO THAT I can see what an assistant would show, with no assistant, account or key.
- AS a visitor who uses an AI assistant I WANT the endpoint URL and the list of what it answers SO THAT I can connect my own assistant.
- AS a visitor without JavaScript I WANT the full text of the page SO THAT I learn what the endpoint is and how to connect, and can still reach the projects.
- AS the site owner I WANT the in-page App to stay inside a strict security boundary and the rest of the site's CSP unchanged SO THAT adding the page does not weaken the site.
- AS the site owner I WANT the tool list and the view on the page to come from the same build output as the MCP SO THAT they cannot drift from what the endpoint serves.

## New strings (`src/i18n/ui.ts`), character for character

| Key | EN | RU |
| --- | --- | --- |
| `mcpPageTitle` | MCP: ask an assistant about this portfolio | MCP: спросите ассистента об этом портфолио |
| `mcpPageLede` | This site has a public, read-only MCP endpoint. An AI assistant connected to it answers from the same data these pages are built from. | У этого сайта есть публичный MCP-эндпоинт только для чтения. Подключённый к нему ИИ-ассистент отвечает по тем же данным, из которых собраны эти страницы. |
| `mcpTryHeading` | Try it here | Попробуйте здесь |
| `mcpTryNote` | The view below is the same one an assistant shows. It runs in your browser and needs no account. | Ниже тот же вид, который показывает ассистент. Он работает в вашем браузере и не требует учётной записи. |
| `mcpConnectHeading` | Connect your assistant | Подключите своего ассистента |
| `mcpToolsHeading` | What it can answer | На что он отвечает |
| `mcpNavLabel` | MCP | MCP |
| `mcpRateLimited` | Too many requests. Try again in a minute. | Слишком много запросов. Повторите через минуту. |
| `mcpAppBack` | Back | Назад |

Strings reused unchanged: `navWork` (the no-JavaScript link to `/work/`). The endpoint URL `https://dmitriimashkov.com/mcp` and the tool names are identifiers and stay untranslated. Tool descriptions are the generated ones from `tools/list` (see Open questions O1).

## Acceptance criteria (EARS)

Page and navigation
- R1. THE SYSTEM SHALL build a static page at `/mcp-app/` from `src/pages/mcp-app/index.astro`, using `Base.astro`, with `<h1>` = `mcpPageTitle` (EN/RU `Lang` pair), lede = `mcpPageLede`, a canonical URL `https://dmitriimashkov.com/mcp-app/`, `<title>` = `MCP: ask an assistant about this portfolio — Dmitrii Mashkov` (Latin, one string, within the 65-character title budget of `src/lib/seo.ts`) and `<meta name="description">` = the EN `mcpPageLede`.
- R2. THE SYSTEM SHALL add exactly one link to the site chrome: `<a href="/mcp-app/">` labelled `mcpNavLabel` in `src/components/Footer.astro`. The header navigation (`Nav.astro`) is unchanged.
- R3. THE SYSTEM SHALL list `https://dmitriimashkov.com/mcp-app/` in the generated sitemap, SHALL NOT list `/mcp-app/view.html` or `/mcp-app/host.js` there, and SHALL add the page to the `## Pages` list of `public/llms.txt`.
- R4. WHEN `scripts/check-links.mjs` runs on `dist/` THE SYSTEM SHALL report every internal link on the new page and the footer link as resolved.
- R5. THE SYSTEM SHALL render two sections side by side, headed `mcpTryHeading` and `mcpConnectHeading`, with `mcpTryNote` under the first heading. Above 40rem viewport width they sit in two columns. At 375 px CSS width they stack in one column with no horizontal scroll.
- R6. THE connection section SHALL show the endpoint URL `https://dmitriimashkov.com/mcp` as text in a `<code>` element. It SHALL name no host or assistant product and give no per-host steps.
- R7. THE SYSTEM SHALL render a section headed `mcpToolsHeading` that lists every tool in the `tools/list` result recorded by `scripts/build-mcp-catalog.mjs`, in that order. Each tool is one item: its name in `<code>`, then the first sentence of its generated description.

Without JavaScript
- R8. WHILE JavaScript is disabled THE SYSTEM SHALL show the lede, both path sections, the endpoint URL and the full tool list. The App section SHALL show a plain `<a href="/work/">` link labelled `navWork` and no iframe. The static HTML of `/mcp-app/` contains no `<iframe>`.

The App on the page
- R9. WHEN `host.js` runs THE SYSTEM SHALL insert into the App section one `<iframe>` with `src="/mcp-app/view.html"`, `sandbox="allow-scripts"` (no `allow-same-origin`, `allow-popups`, `allow-forms`, `allow-top-navigation` or other token), `referrerpolicy="no-referrer"`, `allow=""`, and a `title` attribute equal to `mcpTryHeading` in the current site language. The fallback link is hidden once the frame has answered `ui/initialize`.
- R10. THE document served at `/mcp-app/view.html` SHALL be byte-identical to `contents[0].text` of the `resources/read` result for `ui://portfolio/app` that `scripts/build-mcp-catalog.mjs` records into `worker/generated/protocol.mjs` for the same build. It is not a lookalike rebuilt from site components.
- R11. WHEN the frame sends `ui/notifications/initialized` THE host SHALL call `portfolio_list_projects` with `{ lang }` (the current site language) through the endpoint. It SHALL then send the frame `ui/notifications/tool-input` and `ui/notifications/tool-result`, so the view shows the project list without a model.
- R12. WHEN the visitor opens a project, goes back, switches the view language or opens the numbers inside the frame THE SYSTEM SHALL answer each resulting `tools/call` from the frame through the host bridge, with no model involved.
- R13. WHEN the view shows a project card THE back control in the card's breadcrumb navigation SHALL be labelled `mcpAppBack` (Back / Назад) instead of `navWork`.

Host bridge security boundary
- R14. WHEN the page receives a `message` event THE host SHALL ignore it unless `event.source` is the frame's `contentWindow` AND `event.origin` is the string `"null"` (the opaque origin of a frame sandboxed without `allow-same-origin`) AND `event.data` is a JSON-RPC 2.0 object.
- R15. WHEN the frame requests `tools/call` THE host SHALL forward it only if `params.name` is in the allowlist. The allowlist is the tools of the recorded `tools/list` whose `annotations.readOnlyHint` is `true` and whose `_meta.ui.resourceUri` is `ui://portfolio/app`. Any other tool name gets a JSON-RPC error back and no network request is made.
- R16. IF the frame requests any method other than `ui/initialize`, `tools/call`, `ui/open-link` or `ping` THEN THE host SHALL answer with JSON-RPC error `-32601` and make no network request.
- R17. THE host SHALL send tool calls with `fetch('/mcp', { method: 'POST', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer' })`, with no `authorization` or `cookie` header. It SHALL pass the frame nothing except JSON-RPC results and the host context (`theme`, `locale`, `toolInfo`, `displayMode`). No token, cookie, storage value or URL query is passed to the frame.
- R18. WHEN the frame requests `ui/open-link` THE host SHALL open the URL with `window.open(url, '_blank', 'noopener,noreferrer')` only if it matches `^https://[^\s"'<>]+$`. Otherwise it SHALL answer with an error and open nothing.

Rate limit
- R19. THE page's tool calls SHALL go to the same Worker endpoint, with the same Origin and client address as any other client, and so count against the same per-IP `MCP_RATE_LIMITER` (60 per 60 s, `worker/wrangler.json`). The Worker is not changed.
- R20. IF the endpoint answers HTTP 429 THEN THE host SHALL answer the frame's request with a JSON-RPC error and show `mcpRateLimited` (EN/RU pair) in a `role="status"` element of the App section.
- R21. IF the endpoint is unreachable or answers with any other non-200 status (for example on the mirror host `labs-portfolio.mctl.ai`, where `/mcp` is not routed) THEN THE host SHALL answer the frame with a JSON-RPC error and keep the plain link to `/work/` visible.

CSP and headers
- R22. THE `Content-Security-Policy` and every other header in `security-headers.conf` SHALL stay unchanged for every path except `/mcp-app/view.html`. The page `/mcp-app/` itself is served with the site-wide set unchanged: `frame-src`, `connect-src` and `script-src` fall back to or name `'self'`, which covers the frame, `/mcp` and `/mcp-app/host.js`.
- R23. THE exact location `/mcp-app/view.html` SHALL be served with its own header file, `security-headers-mcp-frame.conf`. That file carries the site's `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `Strict-Transport-Security`, `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy` unchanged, and differs in exactly these headers and directives:
  - `X-Frame-Options: SAMEORIGIN` (instead of `DENY`)
  - `X-Robots-Tag: noindex`
  - `Cache-Control: no-cache`
  - `Content-Security-Policy`: `default-src 'none'; script-src <hashes of the view's inline scripts>; style-src <hash of the view's inline style>; img-src data:; connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'; sandbox allow-scripts`
- R24. WHEN the image is built THE SYSTEM SHALL compute the frame's script and style hashes from `dist/mcp-app/view.html`, substitute them into `security-headers-mcp-frame.conf`, and fail the build if a placeholder remains or a hash is unquoted.
- R25. WHEN `scripts/check-headers.mjs` runs against the built image THE SYSTEM SHALL assert that `/mcp-app/` carries the site-wide header set (`frame-ancestors 'none'`, `X-Frame-Options: DENY`) and that `/mcp-app/view.html` carries the frame set of R23, with hashes that match the served bytes.

Single-source checks
- R26. A test in `npm test` SHALL fail if the page's tool list differs from the recorded `tools/list` (names, order, description first sentences).
- R27. A test in `npm test` SHALL fail if the frame document the page serves differs from the recorded `resources/read` text.
- R28. `scripts/check-dist.mjs` SHALL allow exactly one `.js` file, `dist/mcp-app/host.js`, at most 8192 bytes, with no static `import` statement and no dynamic `import(`. Every other `.js` under `dist/` still fails the build. `scripts/csp-hash.mjs` SHALL exclude `dist/mcp-app/view.html` from the site's one-inline-script rule, through one shared constant.

Carried over from the review of #263
- R29. WHEN the view renders its first screen (a result delivered by the host, or a fallback the view chose on its own) THE view SHALL NOT move focus. WHEN the person triggers a render inside the view (open project, back, numbers, language) THE view SHALL move focus to the new screen's `[data-focus]` heading. A test covers both cases.
- R30. A test in `npm test` SHALL take the module script out of the HTML produced by `buildApp`, check that it parses as an ES module, import it, and check that it exports `createApp`, `fromParent`, `boot`, `esc` and `safeHref`. The host-page test SHALL drive the view through this built script, not through `src/mcp-app/view.mjs`.

Records
- R31. THE SYSTEM SHALL add `src/content/adr/0009-mcp-app-on-the-site.md` (EN and RU, Nygard form, with Drivers and Revisit criteria). It records: the hosting choice of R10 and the rejected run-time alternative with its trade-off; the frame's security boundary (R9, R14 to R18, R23); the scoped exception to ADR-0002 for `host.js` (R28); and the rollback: removing the page, its footer link, `host.js`, the frame route and its nginx location leaves the endpoint unchanged.
- R32. THE SYSTEM SHALL add this cycle's journal entry under `src/content/journal/` per AGENTS.md, with `visibility: public`. It names no host as checked.

## Out of scope

- Any tool that writes, any sign-in, any personal data.
- A chat or model on the site; no inference is paid for or proxied.
- A redesign of the home page or the navigation beyond one link (the footer link of R2).
- `mctl.ai/mcp`.
- Naming, claiming support for, or giving steps for any assistant host. The owner's answer of 2026-12-08 says no host has been checked by hand. Per-host steps come in a later issue.
- Any change to the Worker (`worker/`), its routes, its rate limit or its deploy workflow.
- Following the site's language toggle live inside an already-open frame (see O2).

## Reviewer steps (not acceptance criteria)

These need a human with a browser and cannot be met by a commit:
- Check the page at 375 px CSS width and with the keyboard only (Tab into the frame, open a project, Back, numbers, language, Tab out). Attach screenshots of both themes to the pull request (issue criterion 9).
- Load `https://dmitriimashkov.com/mcp-app/` after deploy and confirm in the browser console that there are no CSP violations on either document.

## Open questions

- O1. Tool descriptions exist only in English (`DESCRIPTIONS` in `worker/tools.mjs`), and the issue says the page reuses "generated tool descriptions". The proposal shows the same English first sentence in both language halves and marks it `lang="en"` inside the RU half. Translating the descriptions would change `tools/list` and is not in this issue.
- O2. The view takes its language from `hostContext.locale` at `ui/initialize`, and the view's own EN/RU buttons switch it afterwards. The proposal does not make the open frame follow the site's language toggle, because the view ignores `locale` in `host-context-changed` today. The iframe `title` does follow the toggle. Theme changes are forwarded, since the view already handles `theme`.
- O3. On the mirror host `labs-portfolio.mctl.ai` (`mctl_get_service_status`) the Worker route does not exist, and the Worker accepts only Origin `https://dmitriimashkov.com`. The App there falls back to the `/work/` link (R21). This is accepted, not fixed.
