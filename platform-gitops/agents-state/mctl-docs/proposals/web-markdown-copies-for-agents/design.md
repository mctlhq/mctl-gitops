# Design: web-markdown-copies-for-agents

version-status: unverified, see commit SHA

## Source commits
- mctl-web:4a71bbd — feat(web): serve Markdown copies of the pages for AI agents
- mctl-web:7ce9016 — fix(web): give the agent block the agent-only front-matter shape
- mctl-web:c993e73 — fix(web): honour q=0 and index.html URLs in Markdown negotiation
- mctl-web:40c6398 — fix(web): harden Markdown negotiation and conversion
- mctl-web:331e260 — fix(web): quoted Accept values, link destinations, nested lists
- mctl-web:d4577bd — refactor(web): write the Markdown copies with turndown
- mctl-web:4bf868b — refactor(web): serve Markdown copies by URL only, no Accept negotiation

## Current state of documentation
- Existing page: `docs/mcp/overview.md` (MCP Server Overview). No mention known. Alternative: `docs/reference/faq.md`.

## Proposed solution
Add a short "Markdown copies of mctl.ai for agents" section at the end of `docs/mcp/overview.md`. Only the end state after 4bf868b is documented (URL only, no Accept negotiation); the intermediate negotiation behaviour from 4a71bbd..40c6398 is NOT documented because it was removed.

Facts used (from the 4bf868b diff): `.md` URLs served from `index.md` beside each page; `llms.txt` lists them (e.g. `https://mctl.ai/contact/index.md`, `https://mctl.ai/privacy/index.md`); HTML pages get a `rel="alternate"` Link header (nginx rule shows root, `/contact/`, `/privacy/`). From 4a71bbd: served as `text/markdown`, copies are noindex, HTML canonical.

Open points: exact set of pages (read `llms.txt`); the root copy URL is presumably `https://mctl.ai/index.md` <TODO: confirm with author of 4a71bbd>.

## Alternatives
- `docs/reference/faq.md` entry: viable fallback if the MCP overview should stay tool-focused.
- New page: dropped, too small.

## Impact
- No sidebar change; no diagram.
- Docs are not versioned.
