# Markdown copies of mctl.ai pages for AI agents

version-status: unverified, see commit SHA (mctl-web 7.41.0 per release commit ef3769b; production not checked)

## Context
mctl-web commit 4a71bbd ("feat(web): serve Markdown copies of the pages for AI agents") makes each prerendered mctl.ai page also available as `index.md` beside its `index.html`, converted from the built HTML. Follow-ups 7ce9016, c993e73, 40c6398, 331e260 and d4577bd harden and re-implement the conversion (turndown). Commit 4bf868b is an owner decision: the copies are reachable by their own `.md` URL only; page URLs do not switch representation on `Accept: text/markdown`.

These copies are on mctl.ai, not docs.mctl.ai. The inbox suggests a short section in `docs/mcp/overview.md` (alternative `docs/reference/faq.md`) so agent users know where to find them.

## User stories
- AS a developer building an AI agent I WANT to know where Markdown versions of mctl.ai pages live SO THAT I fetch them instead of scraping HTML.
- AS an MCP user I WANT to know that `llms.txt` lists them SO THAT I can discover them.

## Acceptance criteria (EARS)
- WHEN a reader opens the MCP overview THE SYSTEM SHALL show a short section describing the Markdown copies and the URL pattern `https://mctl.ai/<page>/index.md`.
- THE SYSTEM SHALL state that access is by URL only and that `Accept: text/markdown` does not change the representation of the page URL.
- THE SYSTEM SHALL mention that `https://mctl.ai/llms.txt` lists the copies and that HTML pages link their copy via a `Link: <...index.md>; rel="alternate"; type="text/markdown"` header.
- THE SYSTEM SHALL state that the HTML page is canonical and the copies are `noindex`.
- THE SYSTEM SHALL state that each copy starts with a small front-matter block whose only key is `agent`. <TODO: confirm with author of 7ce9016 the exact wording of that block before quoting it>
- IF the reader wants to try it THEN THE SYSTEM SHALL provide a curl example.
- WHILE production is unverified THE SYSTEM SHALL keep a PR review note to confirm the feature is deployed (curl the URL).

## Out of scope
- Markdown copies of docs.mctl.ai (separate VitePress concern).
- The mctl.ai visual refresh.
- Describing the build pipeline (turndown, nginx config).
