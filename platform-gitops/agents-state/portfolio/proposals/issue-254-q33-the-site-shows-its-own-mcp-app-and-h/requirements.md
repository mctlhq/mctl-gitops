# Q33: the site shows its own MCP App and how to connect an assistant

## Context

`dmitriimashkov.com/mcp` is a public, read-only MCP endpoint served by the Cloudflare Worker `portfolio-mcp` (ADR-0007). Since release 0.1.69 (issue #253, ADR-0008) it also serves one MCP App resource, `ui://portfolio/app`. That resource is built by `scripts/build-mcp-catalog.mjs` (`buildApp`) from `src/mcp-app/view.{html,css,mjs}`. Today a person browsing the site does not learn that the endpoint exists: it is mentioned only in `public/llms.txt` and in ADR-0007.

Issue #254 asks for one new page, `/mcp-app/`. The page shows the live MCP App in a sandboxed frame, with the site as the host and no model involved. It also explains how to connect an assistant to `https://dmitriimashkov.com/mcp`. The page must not weaken the CSP of the rest of the site, must work as text without JavaScript, must be bilingual, and must list the tools from the same catalogue as `tools/list`. The issue also carries over two P3 review findings from #263 on the view itself: focus moves on the first render, and no test covers the built script.

## User stories

- AS a visitor of the site I WANT to try the portfolio's MCP App in my browser SO THAT I see what an assistant would show without an account, key or model.
- AS a visitor with an AI assistant I WANT the endpoint URL, the tool list and the connection steps on one page SO THAT I can connect my assistant to the portfolio.
- AS a visitor with JavaScript disabled I WANT the full text of the page SO THAT I still learn what the endpoint is and how to connect to it.
- AS the site owner I WANT the frame isolated from the site and the rest of the site's CSP unchanged SO THAT hosting the App adds no attack surface to other pages.
- AS a keyboard or screen-reader user I WANT focus to stay where it is until I act inside the view SO THAT loading the page does not move me.

## Acceptance criteria (EARS)

Page and navigation (issue criteria 1, 7)

- R1. THE SYSTEM SHALL build a page at `/mcp-app/` from `src/pages/mcp-app/index.astro`, using `Base.astro`, with `<title>` `MCP: ask an assistant about this portfolio — Dmitrii Mashkov` (`ui.mcpPageTitle.en` plus ` — Dmitrii Mashkov`, within the 65-character budget of `titleProblems`), the meta description `ui.mcpPageLede.en`, and a canonical URL `https://dmitriimashkov.com/mcp-app/`.
- R2. THE SYSTEM SHALL link `/mcp-app/` from `src/components/Footer.astro` with the label `ui.mcpNavLabel` (`MCP` / `MCP`). This is the only navigation change. `src/components/Nav.astro` is not changed.
- R3. THE SYSTEM SHALL include `https://dmitriimashkov.com/mcp-app/` in the sitemap. The sitemap SHALL NOT include `/mcp-app/frame.html` or `/mcp-app/host.js`.
- R4. THE SYSTEM SHALL add `- [MCP](https://dmitriimashkov.com/mcp-app/): try the MCP App and connect an assistant` to the `## Pages` list of `public/llms.txt`, after the Colophon line, and `test/llms-txt.test.ts` SHALL expect it. The line is English only, like the rest of `llms.txt`.
- R5. WHEN `scripts/check-links.mjs` runs on `dist/` THE SYSTEM SHALL resolve every internal link of `/mcp-app/` and the footer link to `/mcp-app/`.

Copy (issue "Copy" table; character for character)

- R6. THE SYSTEM SHALL add these keys to `src/i18n/ui.ts`, with these exact strings:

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

- R7. THE SYSTEM SHALL add `mcpHosts: { en: [], ru: [] }` to `src/i18n/ui.ts`. It is a list of `{ name: string, steps: string[] }` connection instructions, one entry per host checked by hand, with the same length and the same `name` at each index in both languages. It ships empty unless the approver adds checked hosts, with their EN and RU steps, to this proposal before approval (see Open questions O1).
- R8. THE SYSTEM SHALL render every other text on the page from existing `ui.ts` strings, from the generated tool catalogue, or from identifiers (the endpoint URL, tool names) left untranslated.

Two paths side by side (issue criteria 1, 5, 6)

- R9. THE SYSTEM SHALL render, in this order: an `<h1>` with `mcpPageTitle`, a paragraph with `mcpPageLede`, and then two sibling sections. The first is "Try it here" (`mcpTryHeading`, `mcpTryNote`). The second is "Connect your assistant" (`mcpConnectHeading`). At widths of 960 px and up the two sections sit side by side in two columns. Below that width they stack. The tool section follows them.
- R10. THE SYSTEM SHALL show in the "Connect your assistant" section the endpoint URL `https://dmitriimashkov.com/mcp` in a `<code>` element. For each entry of `ui.mcpHosts` it SHALL show the host name as an `<h3>` and its steps as an ordered list. WHILE `ui.mcpHosts` is empty THE SYSTEM SHALL show no host name and SHALL NOT claim support for any host.
- R11. THE SYSTEM SHALL render a "What it can answer" section (`mcpToolsHeading`) listing every tool of the recorded `tools/list` result. Each item shows the tool name in `<code>` and one line taken from the tool's description, defined as the text up to and including the first `. ` or the end of the description.
- R12. WHILE JavaScript is disabled THE SYSTEM SHALL show the full text of R9 to R11, and the "Try it here" section SHALL contain a plain link to `/work/` labelled with the existing `ui.ctaWork`. The built page contains no `<iframe>` element: the host script creates it.

The App on the page (issue criteria 1, 2, 3, 10)

- R13. WHEN the page loads with JavaScript enabled THE SYSTEM SHALL load `/mcp-app/host.js` (one external module, the page's only external script). That script replaces the `/work/` link with an `<iframe>` whose `src` is `/mcp-app/frame.html`. The iframe has `sandbox="allow-scripts"` and no other sandbox token, `referrerpolicy="no-referrer"`, `allow=""`, a `title` from `mcpTryHeading`, and a width of 100 % of its section.
- R14. THE SYSTEM SHALL serve at `/mcp-app/frame.html` a file byte-identical to the `text` of the `ui://portfolio/app` resource in the `resources/read` answer recorded in `worker/generated/protocol.mjs` (`RESOURCE_READ_RESULT`) of the same build. This is the build-time embedding chosen in design.md.
- R15. WHEN the frame sends `ui/initialize` THE SYSTEM SHALL answer with a `hostContext` carrying `theme` (from `<html data-theme>`), `locale` (from `<html data-lang>`) and `toolInfo.tool.name` `portfolio_list_projects`. WHEN the frame then sends `ui/notifications/initialized` the host SHALL call `portfolio_list_projects` with `{ lang }`. It SHALL send the frame `ui/notifications/tool-input` with those arguments, then `ui/notifications/tool-result` with the result.
- R16. WHEN the frame sends `tools/call` for a tool in the page's allowlist THE SYSTEM SHALL forward it as one JSON-RPC request with `fetch('/mcp', { method: 'POST', credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer' })`. The only headers are `content-type: application/json`, `accept: application/json, text/event-stream` and `mcp-protocol-version`. The host SHALL return the JSON-RPC `result` or `error` to the frame under the frame's own request id.
- R17. THE SYSTEM SHALL build the allowlist from the recorded `tools/list` result at build time: exactly the tools whose `_meta.ui.resourceUri` equals `ui://portfolio/app`. It is written into the page as `data-tools` on the App section. IF the frame calls a tool outside the allowlist, or calls any method other than `ui/initialize`, `tools/call`, `ui/open-link` and `ping`, THEN THE SYSTEM SHALL answer with JSON-RPC error `-32601` and make no network request.
- R18. IF a `message` event's `source` is not the iframe's `contentWindow`, or its `origin` is not the string `null` (the opaque origin of a sandboxed frame), THEN THE SYSTEM SHALL ignore the event.
- R19. THE SYSTEM SHALL post to the frame with target origin `*`, which is the only target that can address an opaque origin. It SHALL never post anything to the frame other than JSON-RPC messages built from public tool results and the host context of R15.
- R20. WHEN the frame sends `ui/open-link` with an absolute `https:` URL matching the view's own `safeHref` rule THE SYSTEM SHALL open it with `window.open(url, '_blank', 'noopener,noreferrer')` and answer `{}`. IF the URL does not match THEN THE SYSTEM SHALL answer with an error and open nothing.
- R21. WHEN the frame sends `ui/notifications/size-changed` THE SYSTEM SHALL set the iframe's height through `iframe.style.height` (CSSOM, allowed by `style-src 'self'`), clamped to between 240 and 6000 CSS pixels.
- R22. WHILE the page is open, WHEN `<html data-theme>` or `<html data-lang>` changes (the site's toggles), THE SYSTEM SHALL send the frame `ui/notifications/host-context-changed` with the new `theme` and `locale`.
- R23. IF `/mcp` answers HTTP 429 THEN THE SYSTEM SHALL show `mcpRateLimited` in a `role="status"` region next to the frame, as an `.l.en` / `.l.ru` pair, and SHALL answer the frame's request with a JSON-RPC error. The request still went to the same `/mcp` path with the same headers as any client, so it counts against the same per-IP limit (`MCP_RATE_LIMITER`, 60 per 60 seconds).
- R24. IF the first `portfolio_list_projects` call fails for any reason other than 429 (for example `/mcp` answers 404 on the `labs-portfolio.mctl.ai` host, which the Worker route does not cover) THEN THE SYSTEM SHALL remove the iframe and restore the `/work/` link of R12.

CSP and headers (issue criteria 3, 4)

- R25. THE SYSTEM SHALL leave `security-headers.conf` byte for byte unchanged. Every page, `/mcp-app/` included, keeps the site CSP. `/mcp-app/` needs no CSP change: `frame-src` and `connect-src` fall back to `default-src 'self'`, and `/mcp-app/host.js` is allowed by `script-src 'self'`.
- R26. THE SYSTEM SHALL serve `/mcp-app/frame.html`, and only that path, through `location = /mcp-app/frame.html` in `nginx.conf`. That location includes a new file, `security-headers-mcp-frame.conf`, with exactly these headers:
  - `Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'; sandbox allow-scripts`
  - `X-Frame-Options: SAMEORIGIN`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
  - `Permissions-Policy: geolocation=(), microphone=(), camera=()`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  - `Cross-Origin-Resource-Policy: same-origin`
  - `Cache-Control: no-cache`
- R27. THE SYSTEM SHALL fail `npm test` if `security-headers.conf` differs from its current CSP string, if the frame header file differs from R26 directive by directive, if any location other than `= /mcp-app/frame.html` includes the frame header file, or if that location includes the site header file.
- R28. WHEN `scripts/check-headers.mjs` runs against a deployed base URL THE SYSTEM SHALL probe `/mcp-app/` (site header set) and `/mcp-app/frame.html` (frame header set of R26).

Build gates (ADR-0002 amendment)

- R29. THE SYSTEM SHALL keep `scripts/check-dist.mjs` failing on any `.js` file under `dist/` except exactly `dist/mcp-app/host.js`. That file may be at most 8192 bytes. Only `dist/mcp-app/index.html` may reference it.
- R30. THE SYSTEM SHALL exclude exactly `dist/mcp-app/frame.html` from `scripts/csp-hash.mjs` and from the bilingual parity and inline-script checks of `scripts/check-dist.mjs`, using one shared path constant. Every other HTML file stays subject to the one-inline-script rule.

Catalogue parity (issue criterion 8)

- R31. THE SYSTEM SHALL generate the page's tool list and the allowlist from `TOOLS_LIST_RESULT` of `worker/generated/protocol.mjs` through one helper, `src/lib/mcp-tools.mjs`. Adding a tool to `scripts/mcp-tool-schemas.mjs` then changes the page without editing it.
- R32. THE SYSTEM SHALL fail a test if the helper's tool names differ from `TOOL_NAMES`, in order. After the build, `scripts/check-dist.mjs` SHALL fail if the tool `<code>` names in `dist/mcp-app/index.html` differ from `TOOL_NAMES`, or if its `data-tools` differs from the App-linked tools.

View fixes carried over from #263

- R33. WHEN the view renders for the first time, or renders in reaction to a host message (`tool-result`, `host-context-changed`), THE SYSTEM SHALL NOT move focus. WHEN the view renders because the person activated a control inside it (`act`) THE SYSTEM SHALL move focus to the new screen's `[data-focus]` heading.
- R34. THE SYSTEM SHALL label the back control of the card screen (`renderCard`) with `mcpAppBack` (`Back` / `Назад`) instead of `navWork`. `mcpAppBack` is added to `APP_LABEL_KEYS` in `scripts/build-mcp-catalog.mjs`.
- R35. WHEN the view receives `ui/notifications/host-context-changed` with `locale` starting `ru` or `en` that differs from its current language, while a screen is shown, THE SYSTEM SHALL switch language and re-render the current screen without moving focus.
- R36. THE SYSTEM SHALL have a test that takes the `<script type="module">` body out of the HTML returned by `buildApp` and imports it as a module. The test checks that it parses and exports `createApp`, `fromParent`, `boot`, `esc` and `safeHref`. `test/mcp-app-host.test.ts` SHALL import `createApp` and `fromParent` from that built script, not from `src/mcp-app/view.mjs`.
- R37. WHILE the view changes (R33 to R35) THE SYSTEM SHALL keep the resource within `APP_MAX_BYTES` (40960) and keep `tools/call` answers byte for byte unchanged against `test/fixtures/mcp-0.1.68/`.

Records (issue criterion 11)

- R38. THE SYSTEM SHALL add `src/content/adr/0009-the-site-hosts-its-mcp-app.md` in EN and RU, in Nygard form with Drivers and Revisit criteria. It records: the build-time hosting choice and its trade-off; the frame's security boundary (R13, R16 to R20, R26); the narrowing of ADR-0002 to one external script on one page; and the rollback, which is that removing the page, its footer link, `host.js`, the frame endpoint and the frame location leaves `/mcp` unchanged.
- R39. THE SYSTEM SHALL add this cycle's journal entry under `src/content/journal/` with the fields required by AGENTS.md. Its `decided` text names the hosts checked by hand for the connection steps and the reviewer checks of R40 as not done by the implementer.

Reviewer steps (not acceptance criteria; issue criterion 9)

- R40. Reviewer, by hand: open `/mcp-app/` at 375 px width and on desktop, in both themes. Use keyboard only: Tab into the frame, open a project, go Back, switch language, open Numbers. Attach screenshots of both themes to the pull request. Confirm in a browser that the frame cannot read `localStorage` or `document.cookie` (it throws a `SecurityError`), and that the rest of the site still sends the unchanged CSP.

## Out of scope

- Any tool that writes, any sign-in, any personal data.
- A chat or model on the site; no inference is paid for or proxied.
- A redesign of the home page or the navigation beyond one link (the footer link of R2).
- `mctl.ai/mcp`.
- Any change to the Worker (`worker/`), its routes, its rate limit or `tools/call` answers. The Worker is redeployed only because its resource text changes (R33 to R35).
- Connection steps for any host that was not checked by hand before approval.
- Translating tool descriptions (see Open questions O2).
- Making the App work on `labs-portfolio.mctl.ai`, where `/mcp` is not routed to the Worker. There the page falls back to the `/work/` link (R24).

## Open questions

- O1. Which hosts were checked by hand, and what are their connection steps in EN and RU? The issue requires steps "only for hosts checked by hand before the proposal is approved", and no host has been checked (the #253 journal says none was). This proposal ships `ui.mcpHosts` empty: the connect section shows only the endpoint URL. The approver may add checked hosts with exact EN/RU steps to R7 before approving. A clarification question was filed.
- O2. Tool descriptions exist only in English (`DESCRIPTIONS` in `worker/tools.mjs`). The issue says the page reuses "generated tool descriptions", but AGENTS.md wants every user-facing string in both languages. This proposal renders the one-line description once, outside the `.l.en` / `.l.ru` pairs, with `lang="en"`. It is treated as generated, identifier-like text. Translating it would mean RU copy that the issue does not supply.
- O3. AGENTS.md ("One inline script in `<head>`", human-reserved) and ADR-0002 say no `.js` is shipped. ADR-0009 narrows this to one external module on one page, enforced by `check-dist.mjs`. The owner may want to add one line to AGENTS.md saying so; the implementer cannot edit that file.
- O4. Version skew: the Worker deploys on release and the site deploys through mctl, so for minutes the frame may be one release ahead of or behind the live tool results. The view tolerates this, because `tools/call` answers are compatibility-pinned. Recorded in ADR-0009, not otherwise addressed.
