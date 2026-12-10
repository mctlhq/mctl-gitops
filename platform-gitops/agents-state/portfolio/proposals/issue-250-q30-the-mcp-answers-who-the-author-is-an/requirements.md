# Q30: the MCP answers who the author is and how to reach him

## Context

The public, read-only MCP endpoint at `https://dmitriimashkov.com/mcp` (Cloudflare Worker `portfolio-mcp`, ADR-0007) has seven tools. None of them returns the four home-page sections that answer "who is this, what has he done, how do I reach him": "Who I am" (`ui.aboutParagraphs`), "What I do" (`ui.capabilityItems`), "How I work" (`ui.detailsWorkItems`) and "Get in touch" (`ui.contactIntro`, `ui.contactItems`). The description of `portfolio_overview` promises "where to connect", but its result has no contacts. An external audit of release 0.1.64, re-checked against `main` at 0.1.65, confirmed both gaps. Error texts for invalid `lang`, `group` and `slug` also do not say which values are allowed, and no input parameter has a description.

This cycle adds an eighth read-only tool, `portfolio_get_profile`, that returns those sections verbatim from `src/i18n/ui.ts`, each with the URL of the home-page element that renders it. It removes the false promise from the overview description, points the server instructions at the new tool, makes errors and parameters self-explaining, and replaces the 0.1.63 byte-identity tests (which any description change breaks) with a compatibility rule recorded in ADR-0007. No new text about the author is written: every string the tool returns is a string the site already renders.

## User stories

- AS an AI agent connected only to `https://dmitriimashkov.com/mcp` I WANT one tool call that returns the author's background, capabilities, way of working and contact links SO THAT I can answer "who is this and how do I reach him" without opening a web page.
- AS a person checking what an agent told me I WANT every block the tool returns to carry the URL of the home-page section that states it SO THAT I can verify the answer on the site.
- AS an agent that sent a wrong argument I WANT the error to name the allowed values SO THAT I can correct the call without guessing.
- AS the site owner I WANT a compatibility test against the previous release's `tools/list` SO THAT descriptions can improve without breaking existing clients, and a removed or retyped field still fails CI.

## Acceptance criteria (EARS)

### New tool `portfolio_get_profile`

- R1. WHEN a client calls `tools/list` THE SYSTEM SHALL list `portfolio_get_profile` as the eighth tool, after `portfolio_get_principles`, with an `inputSchema` that is a strict object (`additionalProperties: false`) with one optional property `lang` (enum `en`, `ru`), an `outputSchema`, and the annotations `readOnlyHint: true`, `destructiveHint: false`, `idempotentHint: true`, `openWorldHint: false` (the existing `READ_ONLY` object in `worker/result.mjs`).
- R2. WHEN `portfolio_get_profile` is called with `lang` absent or `en` THE SYSTEM SHALL return the English strings, and WHEN it is called with `lang: "ru"` THE SYSTEM SHALL return the Russian strings.
- R3. WHEN `portfolio_get_profile` succeeds THE SYSTEM SHALL return `structuredContent` with exactly these five top-level keys and no others:
  - `about`: `{ paragraphs, source_url }`, where `paragraphs` is the three strings of `ui.aboutParagraphs[lang]`, verbatim and in order;
  - `capabilities`: `{ items, source_url }`, where `items` is the three `{ term, body }` objects of `ui.capabilityItems[lang]`, verbatim and in order;
  - `how_i_work`: `{ items, source_url }`, where `items` is the five strings of `ui.detailsWorkItems[lang]`, verbatim and in order;
  - `contacts`: `{ items, source_url }`, where `items` has one `{ label, url, text }` object per entry of `ui.contactItems[lang]`, in page order, with `url` equal to the entry's `href`;
  - `contact_note`: `{ text, source_url }`, where `text` is `ui.contactIntro[lang]`, verbatim and whole.
- R4. THE SYSTEM SHALL set each block's `source_url` to `https://dmitriimashkov.com/#<id>` where `<id>` is, respectively, `about`, `capabilities`, `how-i-work`, `contact`, `contact`, and each of these ids SHALL exist on an element of the built `dist/index.html`.
- R5. IF any `source_url` returned by `portfolio_get_profile` names an id that is missing from the built home page, or IF the text of the element it names differs from the tool's text in either language (paragraphs, terms and bodies, list items, contact labels, hrefs and texts, the contact intro), THEN a test run by `npm run build` SHALL fail.
- R6. THE SYSTEM SHALL NOT return from `portfolio_get_profile` any field that the site does not state: no city, no employer name, no start year as a separate field, no `open_to`, no `preferred` flag, no team size, and `contact_note` SHALL NOT be split into work mode, hours or relocation fields. A test SHALL assert the exact key set of every object in the result.
- R7. IF the `en` and `ru` arrays of `aboutParagraphs`, `capabilityItems`, `detailsWorkItems` or `contactItems` differ in length, or IF an entry of `contactItems.en` and `contactItems.ru` at the same index differ in `href`, THEN `scripts/build-mcp-catalog.mjs` SHALL fail with a message naming the key.

### Overview description and server instructions

- R8. WHEN `portfolio_overview` is called with any valid input THE SYSTEM SHALL return the same `structuredContent` (same keys, same values) as before this change.
- R9. THE SYSTEM SHALL describe `portfolio_overview` with exactly: `Who Dmitrii Mashkov is in one line and what this site contains: name, role, thesis, the site's pages, the addresses of this MCP server and of llms.txt, the release and the content digest. For his background, how he works and how to reach him, call portfolio_get_profile.`
- R10. THE SYSTEM SHALL describe `portfolio_get_profile` with exactly: `Who Dmitrii Mashkov is, what he does, how he works and how to reach him: the Who I am, What I do, How I work and Get in touch sections of the home page, verbatim, each with the URL of the section that states it.`
- R11. THE SYSTEM SHALL answer `initialize` with `instructions` equal to the text in design.md, section "Server instructions", which names `portfolio_get_profile` for background and contacts and explains `private` in `portfolio_get_project`.

### Error texts

- R12. IF `lang` is present and not `en` or `ru` THEN THE SYSTEM SHALL answer with `isError: true` and the text `MCP error -32602: Input validation error: Invalid arguments for tool <name>: invalid lang: expected one of en, ru`.
- R13. IF `group` is present and not `platform` or `product` THEN THE SYSTEM SHALL answer with `isError: true` and the text `MCP error -32602: Input validation error: Invalid arguments for tool portfolio_list_projects: invalid group: expected one of platform, product`.
- R14. IF `slug` is a string longer than 64 characters or not matching `^[a-z0-9-]+$` THEN THE SYSTEM SHALL answer with `isError: true` and the text `MCP error -32602: Input validation error: Invalid arguments for tool portfolio_get_project: invalid slug: expected lowercase letters, digits and hyphens (^[a-z0-9-]+$), at most 64 characters`.
- R15. WHEN `portfolio_get_project` is called with a valid slug that no project has THE SYSTEM SHALL answer with `isError: true` and `structuredContent` equal to `{ "error": { "code": "not_found", "message": "No project has this slug. portfolio_list_projects lists every slug.", "slug": "<requested slug>" } }`, and `content[0].text` equal to `JSON.stringify` of that object.
- R16. WHILE any input error is answered THE SYSTEM SHALL keep the error shape: `isError: true` inside a JSON-RPC `result`, and a text starting `MCP error -32602: ` for validation errors.

### Parameter descriptions

- R17. THE SYSTEM SHALL give `lang`, in every tool whose `inputSchema` has it, the `description` `Language of the returned text: en or ru. Default: en.`
- R18. THE SYSTEM SHALL give `group` in `portfolio_list_projects` the `description` `Which section of the Work page to list: platform is the Platform section, product is the Products section. Omit for both.`
- R19. THE SYSTEM SHALL give `slug` in `portfolio_get_project` the `description` `Project slug from portfolio_list_projects: lowercase letters, digits and hyphens, at most 64 characters.`

### Compatibility rule

- R20. THE SYSTEM SHALL record the `tools/list` result of the release current on `main` before this change (0.1.67 at investigation time) in `test/fixtures/mcp-<that version>/tools-list.json`, and keep `test/fixtures/mcp-0.1.63/`.
- R21. WHEN tests run THE SYSTEM SHALL check the current `tools/list` against every recorded `test/fixtures/mcp-*/tools-list.json` and SHALL fail IF a recorded tool is missing, IF a recorded input or output property (at any depth) is missing or its JSON Schema `type` (or the `enum` it carried) changed, IF an input property that was optional is now required, or IF a new input property is required.
- R22. WHEN tests run THE SYSTEM SHALL validate the result of every call of every recorded tool (both languages, every group, every expected slug, metrics) against that tool's recorded `outputSchema`, and SHALL fail on any validation error.
- R23. THE compatibility checker SHALL be shown to reject, in its own tests, a removed tool, a removed input property, a removed output property, a changed type and an optional input made required.
- R24. THE SYSTEM SHALL remove the byte-identity tests (the `tools/list` prefix test in `test/mcp-fixtures.test.ts` and "successful bodies are byte-identical text" in `test/mcp-parity.test.ts`) and SHALL keep the frozen baseline handler in `test/support/mcp-baseline-0.1.63/` for `test/mcp-cold-start.test.ts` and for transport-level parity.
- R25. THE ADR `src/content/adr/0007-public-mcp-on-a-worker.md` SHALL state the compatibility rule in English and Russian, in the text given in design.md.

### llms.txt

- R26. THE file `public/llms.txt` SHALL equal the text given in design.md, section "llms.txt": it adds the role (`ui.heroEyebrow.en`), a "Get in touch" section with the sentence "Email is the fastest way through." and the four links of `ui.contactItems.en`, and `portfolio_get_profile` as the eighth tool name. `test/llms-txt.test.ts` SHALL assert this text and SHALL assert that the role line equals `ui.heroEyebrow.en`, that each contact line is built from `label`, `href` and `text` of `ui.contactItems.en` in order, that `ui.contactIntro.en` ends with the sentence, and that the listed tool names equal `TOOL_NAMES`. `dist/llms.txt` SHALL match (`scripts/check-dist.mjs`, unchanged).

### Budgets and determinism

- R27. WHILE the Worker is built THE SYSTEM SHALL keep the bundle at or under 153600 bytes and free of `@modelcontextprotocol/` and `zod` (`scripts/check-worker-bundle.mjs`), add no dependency to `worker/`, and keep the cold-start test in `test/mcp-cold-start.test.ts` passing against the frozen 0.1.63 handler.
- R28. WHEN any tool is called with valid input in either language THE SYSTEM SHALL return a JSON-RPC response of at most 65536 bytes; `test/mcp-size.test.ts` SHALL include `portfolio_get_profile` in `en` and `ru`.
- R29. WHEN the catalog is generated twice from the same commit THE SYSTEM SHALL produce byte-identical outputs, and `content_digest` SHALL equal the SHA-256 of `public/mcp-catalog.json`.

### Journal

- R30. THE file `src/content/journal/2026-12-08-q30-the-mcp-answers-who-the-author-is.md` SHALL exist with `status: in_progress`, `visibility: public`, and the frontmatter given in design.md, and SHALL pass the existing journal validation.

## Out of scope

- Any text the site does not already render: intent or availability, the word "internal" in the subline, the author's role in mctl, an attribution sentence for the metrics, experience as dated periods, the Russian wording of the role in llms.txt, the OAuth version. These wait for the owner's text.
- Journal and ADR tools, per-project metrics, labels on `portfolio_metrics`, splitting the shared `method` string (next cycle).
- An MCP App, discovery files, CORS, the Origin rule, a hint on `GET /mcp`.
- Changing any project card or any visible text on the home page; `src/pages/index.astro` changes only by one element id.
- Changing `portfolio_overview`'s result, the transport, the rate limiter, routes or the deploy workflow.

## Open questions

- Block shape. The issue says "each block carries a `source_url`" but does not fix the shape. This proposal wraps each block as an object (`{ paragraphs | items | text, source_url }`) rather than attaching `source_url` to every item, because all items of a block live in one section. If the reviewer prefers the per-item `{ text, source_url }` shape of `portfolio_get_principles`, only the output schema and handler in task 3 change.
- `contacts` and `contact_note` share `source_url` `https://dmitriimashkov.com/#contact`, because the intro and the list are both inside `<section id="contact">`. No extra id is added for the intro.
- The "previous release" fixture is named after the version in `package.json` on `main` at implementation time (0.1.67 at investigation time; a weekly snapshot release may have bumped it). The test globs `test/fixtures/mcp-*/`, so the name does not matter to it.
- The exact description, instruction and error texts are proposed here (the issue delegates them to the investigator); the reviewer may reword them before approval, and the implementer uses whatever is approved character for character.
