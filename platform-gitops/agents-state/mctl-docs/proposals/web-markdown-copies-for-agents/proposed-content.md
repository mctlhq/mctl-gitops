# Proposed content: web-markdown-copies-for-agents

> **Apply to:** `mctl-docs/docs/mcp/overview.md` (UPDATE, append a section)
> **Source:** mctl-web@4a71bbd, 4bf868b (and 7ce9016, c993e73, 40c6398, 331e260, d4577bd)
> **version-status:** unverified, see commit SHA

---

## Before

(No section about Markdown copies is known.)

## After (append at the end of the page)

```markdown
## Markdown copies of mctl.ai for agents

Every page on [mctl.ai](https://mctl.ai) also has a Markdown copy for AI agents and tools. The copy is generated from the built HTML page, so it matches what people see.

- **URL pattern:** `https://mctl.ai/<page>/index.md`, for example `https://mctl.ai/contact/index.md`.
- **URL only:** the copy lives at its own `.md` URL. The normal page URL always returns HTML, even if you send `Accept: text/markdown`.
- **Discovery:** [`https://mctl.ai/llms.txt`](https://mctl.ai/llms.txt) lists the copies. Each HTML page also points to its copy with a `Link: <.../index.md>; rel="alternate"; type="text/markdown"` response header.
- **Canonical:** the HTML page is canonical. The copies are marked `noindex`.
- **Format:** each copy begins with a small front-matter block with the key `agent`, followed by the page title and body. <TODO: confirm with author of 7ce9016 before quoting the block>

```bash
curl -s https://mctl.ai/contact/index.md
```
```

---
