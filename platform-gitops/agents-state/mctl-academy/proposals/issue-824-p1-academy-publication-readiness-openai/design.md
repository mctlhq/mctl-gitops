# Design: issue-824-p1-academy-publication-readiness-openai

Research-only deliverable for mctlhq/mctl-academy#824. Nothing here is
implemented, uploaded or submitted. Readiness is not authorization: every
"GO" below means only "the package could be submitted after the listed
amendments", and submission itself needs a separate owner decision.

## Current state

### Baseline

- Repository: main HEAD `c996e18c25d870482c0dbe506c2fa7232d730f27`
  (2026-12-08 00:11 +0100, merge of release PR #820), `package.json` version
  `0.1.145`. The clone is shallow, so per-file history is unavailable.
- Deployed: image `ghcr.io/mctlhq/mctl-academy:0.1.144`, digest
  `sha256:2a181889833f9be44dda5c08b3f65ac7a3ef8dcc6ac3d242658965078702841b`.
  Production runs one release behind main. The 0.1.145 changes (mock-exam web
  screens behind flags, per `CHANGELOG.md`) do not touch the MCP surface
  assessed here.
- Production flags (gitops `values.yaml` `env:`): `ACADEMY_MCP`,
  `ACADEMY_MCP_AUTH`, `ACADEMY_MCP_CIMD`, `ACADEMY_MCP_APPS` and
  `ACADEMY_MCP_DASHBOARD` are all `"on"`. `ACADEMY_MCP_STUDY_PLAN` and
  `ACADEMY_MCP_REQUEST_LOG` are absent, which means off (the code requires the
  exact string `on`).
- Issue states (gh, 2026-12-07): #634 OPEN, #714 OPEN (HOLD per issue), #683
  CLOSED, #705 CLOSED, #706 CLOSED, #707 CLOSED, #708 OPEN, #817 OPEN. A closed
  issue is not treated as evidence of a deployed feature. Every capability
  below is either probed live or marked as repository-only.

### Deployed state checked

- `mctl_get_service_status(labs, mctl-academy)`: Argo CD `Healthy` and
  `Synced`, imageTag `0.1.144`, host `academy.mctl.ai`, port 8080,
  base-service, hasDatabase true.
- `$MCTL_GITOPS_ROOT/services/labs/mctl-academy/values.yaml`:
  - tag and digest as above, and hosts `academy.mctl.ai` and
    `labs-mctl-academy.mctl.ai` with cert-manager `letsencrypt-prod`;
  - resources 200m/256Mi request and 500m/512Mi limit, with no replica count
    set (chart default);
  - the `externalSecret` maps only the GitHub client id and secret,
    `PUBLIC_BASE_URL`, `BETTER_AUTH_SECRET` and `BETTER_AUTH_URL`, so no
    Google or ZITADEL secret is wired;
  - every `oauthOps` job flag is `"false"`, and the prepared client is
    `academy-verify-2026-12` with loopback redirects only.
- Live anonymous read-only probes against `https://academy.mctl.ai` on
  2026-12-07, using curl. No credentials, no learner accounts, no writes.
  - `GET /healthz` returned 200 `{"status":"ok","service":"mctl-academy","runtime":"bun"}`.
  - `POST /mcp` with `initialize` (2025-06-18) returned serverInfo
    `mctl-academy` `0.1.0`, with capabilities
    `tools.listChanged:true, resources.listChanged:true` on the legacy era.
  - `POST /mcp` with `tools/list` returned two tools, `academy_catalog` and
    `academy_course`. Both are annotated
    `readOnlyHint:true, destructiveHint:false, idempotentHint:true, openWorldHint:false`,
    both carry `_meta.ui.resourceUri = ui://academy/app/1.0.0`, and both have
    `execution.taskSupport: forbidden`. Neither has `_meta.securitySchemes`
    or `outputSchema`, and the server sends no `instructions`.
  - `POST /mcp` with `resources/list` returned one resource,
    `ui://academy/app/1.0.0`, mime `text/html;profile=mcp-app`, with
    `_meta.ui.csp` connect, resource, frame and baseUri domains all `[]` and
    `prefersBorder:true`.
  - `POST /mcp` with `tools/call academy_catalog` returned 7 courses with
    `id`, `title`, `summary`, `available` and `publishedQuestionCount`. No
    personal data and no certification vendor names appear in the payload.
  - `POST /mcp/me` without a token returned 401 with
    `WWW-Authenticate: Bearer resource_metadata="https://academy.mctl.ai/.well-known/oauth-protected-resource/mcp/me", scope="academy:progress.read offline_access"`.
  - `GET /.well-known/oauth-protected-resource/mcp/me` returned 200:
    resource `https://academy.mctl.ai/mcp/me`, authorization_servers
    `["https://academy.mctl.ai/api/auth"]`, scopes
    `academy:progress.read offline_access`, bearer header.
  - `GET /.well-known/oauth-authorization-server/api/auth` returned 200 with:
    - `client_id_metadata_document_supported:true`;
    - `code_challenge_methods_supported:["S256"]`;
    - `authorization_response_iss_parameter_supported:true`;
    - token endpoint auth methods `none, private_key_jwt`;
    - no `registration_endpoint`, so DCR is off;
    - also `grant_types_supported` including `client_credentials`, and
      `dpop_signing_alg_values_supported`.
  - `GET /.well-known/openai-apps-challenge` returned 404 (SPA fallback).
  - `GET /terms` returned 404. `GET /privacy` and `GET /support` returned 200.
  - `GET /api/sign-in-options` returned `{"zitadel":null,"connectedApps":true}`.
  - The deployed `/icons/icon-512.png` and `/favicon.svg` match the
    repository files by SHA-256.
- Not observed, and recorded as gaps rather than as absent:
  - Google sign-in in production. Not wired in gitops, but the code enables
    it if env is present from another source.
  - The `/mcp/me` tool list in production. It needs a token, and a sign-in
    with a real account is not authorized.
  - Codex behaviour on `/mcp/me`.
  - The OpenAI dashboard: organization, verification, roles and the tool scan.
  - Mobile and accessibility behaviour of the views inside ChatGPT.
  - Loki logs, which were not needed.

### Code surface (repository, commit c996e18c)

- `server/academy/mcp.mjs`: anonymous `/mcp` adapter.
  - The tools `academy_catalog` (`z.object({}).strict()`) and
    `academy_course` (`courseId` matching `COURSE_ID_PATTERN`, 1-64 chars)
    are served from the in-memory catalogue (`server/academy/catalog.mjs`):
    no database, no outbound calls.
  - Guards, in order: POST only; any `Authorization` or `Cookie` header gets
    400 `credentials_not_accepted`; Origin must be absent or the site's own;
    a rate limit of `RATE_MAX = 60` per `RATE_WINDOW_MS = 60s`, keyed by
    `CF-Connecting-IP` (`server/middleware/rate-limit.mjs`), in an in-process
    `Map`; then a body size bound (`MAX_BODY_BYTES`, `mcp-guards.mjs`).
  - Stateless streamable HTTP with JSON responses and no SSE.
- `server/academy/mcp-protocol.mjs`: serves the 2025-11-25-and-older era (v1
  SDK) and the 2026-07-28 era (v2 SDK, `maxSubscriptions: 0`,
  `listChanged:false`). The legacy era still advertises `listChanged:true`,
  as observed live.
- `server/academy/mcp-result.mjs`: `READ_ONLY` annotations shared by every
  tool, `ok()` returns `content` text plus `structuredContent`, and
  `typedError(code)`.
- `server/academy/catalog-widget.mjs`: `CATALOG_APP_URI = ui://academy/app/1.0.0`,
  mime `text/html;profile=mcp-app`, empty CSP allowlists. The view "reaches
  no origin".
- `server/academy/mcp-me.mjs`: `/mcp/me`.
  - Bearer check (`bearer.mjs`). Identity comes only from the token row
    (`authInfo.extra.userId`), and the Authorization header is stripped
    before the SDK sees the request.
  - Registers the two catalogue tools plus `academy_get_progress`
    (`progress-tool.mjs`, `READ_ONLY`, `_meta.ui.resourceUri` set to the
    dashboard compact view `1.0.2` when `ACADEMY_MCP_DASHBOARD=on`).
  - Limits are `meRateMax: 600` per IP and `meTokenRateMax: 60` per token
    (`mcp-auth.mjs`).
- `server/academy/mcp-auth.mjs`, `MCP_AUTH_INVARIANTS`:
  - opaque access tokens and `allowDynamicClientRegistration: false`;
  - `cimdTrustedOrigins` includes `https://chatgpt.com`;
  - `cimdTokenEndpointAuthMethods: ["none","private_key_jwt"]`;
  - `codeChallengeMethods: ["S256"]`;
  - scopes `academy:progress.read` (required) and `offline_access`;
  - `prmPath` and `asMetadataPath` as served.
- `server/academy/mcp-resource.mjs`: RFC 8707 enforcement. A missing or
  foreign `resource` on `/oauth2/authorize` or `/oauth2/token` gets 400
  `invalid_target`.
- `server/academy/cimd.mjs` and `docs/mcp-cimd.md`: ChatGPT's stable client
  document `https://chatgpt.com/oauth/client.json` with `private_key_jwt`
  (JWKS on the same origin). The per-callback form is refused, which is
  RFC 9207-dependent.
- `docs/mcp-public-launch.md`, host matrix:
  - operator-observed live runs of ChatGPT on `/mcp` (2026-12-03, "No
    authentication" had to be chosen manually in the custom-server dialog);
  - ChatGPT on `/mcp/me` (2026-12-04, consent and progress card OK on
    desktop web; a phone attempt reached consent but no grant was observed);
  - Codex CLI 0.172.0 on `/mcp` (2026-12-03, both tools).
  - These runs are operator- or agent-observed, are not CI, and are under 90
    days old.
- `client/src/router/index.ts` and `client/src/seo/spaRoutes.mjs`: routes
  `/privacy` and `/support` exist. There is no terms route.
- `PRIVACY.md`: the full data inventory, the Connected apps (MCP) section,
  revocation in Connected apps, account deletion that cascades to attempts,
  Umami cookieless telemetry, and Cloudflare R2 backups for about 14 days.
- `LEGAL.md`: vendor-neutral naming, with certification names only in
  `content/courses/*.yaml` `prepares_for`, and an independence disclaimer.
- Brand assets (`client/public`):

  | File | Size | SHA-256 |
  |---|---|---|
  | `icons/icon-512.png` | 512x512 PNG | `2ab2d49e9ab177f1cde7b060ac62f8316824462f88295b0fd0dccd12ddf123e0` (byte-identical to `icons/icon-maskable-512.png`) |
  | `icons/icon-192.png` | 192x192 | `d55caf3d...6bc46d8` |
  | `icons/apple-touch-icon.png` | 180x180 | `8b3b7e55...6eff75f` |
  | `favicon.svg` | viewBox 512, width/height 32 | `cd0bc96a...189bcccb` |
  | `icons/icon-maskable.svg` | SVG | `e319e220ebd45a53379f3342c32d1c9bf1b169f0493761d909ed39f9cada60fc` |
  | `og-image.png` | 1200x630 | `903e813b...721370` |

  `favicon.svg` is described in-file as "Baked terracotta hex + A badge"
  (dark `#e25a3c`, light `#b83d28`). It renders the letter with `<text>`, so
  the result depends on the font, and its comment refers to `brand/hex.svg`,
  which is not in this repository. `manifest.webmanifest` sets theme and
  background color `#0a0b0d`.

### Official sources (retrieved 2026-12-07)

- S1 https://developers.openai.com/plugins/deploy/submission
- S2 https://developers.openai.com/plugins/deploy/app-review
- S3 https://developers.openai.com/plugins/plugin-guidelines
- S4 https://developers.openai.com/plugins/build/plugins
- S5 https://developers.openai.com/plugins/build/mcp-server
- S6 https://developers.openai.com/plugins/build/auth
- S7 https://developers.openai.com/plugins/deploy/submission-errors

## Proposed solution

The deliverable is this proposal: the readiness matrix, the recommendation,
the draft package and the owner checklist. The Tier 2 tasks in tasks.md only
assemble this draft into a repository-external artefact directory and verify
it offline. Code amendments are listed as follow-ups requiring separate owner
approval.

### 1. Readiness matrix

Legend:
- Status is P (PASS), F (FAIL), NR (NOT_RUN) or NA.
- Evidence is "prod" (a live probe, 2026-12-07), "op" (an operator-observed
  run recorded in `docs/mcp-public-launch.md`) or "repo" (code or tests at
  `c996e18c`).
- Priority is M (mandatory for submission) or O (optional or quality).
- Columns A and B give the status for each candidate.

| # | Requirement (source) | Pri | A | B | Evidence | Owner of fix |
|---|---|---|---|---|---|---|
| 1 | Public stable HTTPS URL, streamable HTTP (S1, S5) | M | P | P | prod: TLS by letsencrypt-prod, JSON streamable HTTP on both endpoints | - |
| 2 | One MCP server per plugin (S1) | M | P | P | Package each candidate as its own plugin, one server each | - |
| 3 | `auth.type` correct: `none` for unprotected, `oauth` for protected; never `none` on a protected server (S1, S7 `mcp_auth_incomplete`) | M | P | P (draft) | prod: `/mcp` refuses credentials, `/mcp/me` returns 401 | - |
| 4 | OAuth 2.1 code flow, PKCE S256 advertised (S6) | M | NA | P | prod AS metadata `code_challenge_methods_supported:["S256"]` | - |
| 5 | Protected resource metadata, or `resource_metadata` in the 401 challenge (S6) | M | NA | P | prod 401 challenge and PRM document | - |
| 6 | CIMD `client_id_metadata_document_supported:true`, `chatgpt.com` admitted (S6) | M | NA | P | prod AS metadata; repo `mcp-auth.mjs` `cimdTrustedOrigins` | - |
| 7 | RFC 9207 `iss` in authorization responses (S6) | M | NA | P (flag) / NR (response) | prod flag `true`; repo `cimd.mjs`; op: ChatGPT stable redirect worked 2026-12-04 | - |
| 8 | `resource` copied to the token and enforced; wrong audience rejected (S6) | M | NA | P (repo) | repo `mcp-resource.mjs` (`invalid_target`) and `bearer.mjs`; tests `academy-mcp-auth-*.test.mjs`; not re-probed live | - |
| 9 | Advertised scopes all enabled for the client; no `openid/email/profile` auto-request (S6) | M | NA | P | prod `scopes_supported` is only `academy:progress.read offline_access` | - |
| 10 | Per-tool `_meta.securitySchemes` declared (S6) | M | F | F | prod `tools/list`: absent | dev (follow-up F3) |
| 11 | Unauthorized tool result carries `_meta["mcp/www_authenticate"]` (S6) | O for A, M for B linking UI | NA | F | repo: `typedError("unauthorized")` without it; the HTTP 401 path does exist | dev (F3) |
| 12 | Annotations `readOnlyHint`, `openWorldHint` and `destructiveHint` explicit and accurate (S2, S7 `annotations_required`) | M | P | P (repo) | prod (A); repo `mcp-result.mjs` `READ_ONLY` (B) | - |
| 13 | Annotation justifications (S7 `justification_required`) | M | P (draft) | P (draft) | Section 4 below | owner pastes them |
| 14 | Automated tool scan passes (S7 `scan_required`) | M | NR | NR | Dashboard only | owner |
| 15 | UI resource CSP limited to needs; frame domains explained (S3 §6.5, S7) | M | P | P (repo) | prod: all CSP lists empty and no frame domains; repo widgets | - |
| 16 | Results relevant; no PII, internal ids or timestamps (S2) | M | P | NR | prod catalogue payload; B is repo-only (`progress-tool.mjs` returns counts, `scope`, and `_meta` course id/title) | - |
| 17 | `structuredContent` plus `outputSchema` (S5, recommended) | O | F | F | prod: no `outputSchema` | dev (F6) |
| 18 | Server `instructions`, key facts within 512 chars (S5) | O | F | F | prod initialize: none | dev (F6) |
| 19 | Rate limits and latency appropriate (S5) | M | F (risk) | P (repo) | repo: `/mcp` is 60/min per CF-Connecting-IP, so ChatGPT's shared egress addresses would put all directory users in one bucket. `/mcp/me` already separates IP (600) from token (60) | dev (F4) |
| 20 | Domain verification at `/.well-known/openai-apps-challenge` (S1, S7) | M | F | F | prod 404; no route in `server/app.mjs` or `server/spa.mjs` | dev (F2) plus owner token |
| 21 | `websiteURL` (S1) | M | P | P | prod `https://academy.mctl.ai/` 200 | - |
| 22 | `supportURL` (S1) | M | P | P | prod `/support` 200 | - |
| 23 | `privacyPolicyURL` discloses every returned data type (S1, S2, S3 §4.1) | M | P | P | prod `/privacy` 200; PRIVACY.md "Connected apps (MCP)" | - |
| 24 | `termsOfServiceURL` (S1) | M | F | F | prod `/terms` 404; no route | owner text (F1), dev route |
| 25 | Public URLs identify the same publisher as the submission (S1) | M | NR | NR | Depends on the verified identity (owner) | owner |
| 26 | Publisher identity verified; Apps Management Write role (S1) | M | NR | NR | Dashboard not accessible to this run | owner |
| 27 | Icons: `logo` and `composerIcon`, square, 48 to 4096 px, ≤5 MiB, `./` paths (S1, S7) | M | P (asset) | P (asset) | repo `icons/icon-512.png` 512x512, matches prod by digest | - |
| 28 | Brand colors ≥2:1 vs white and vs `#212121` (S1) | M | P | P | computed: `#b83d28` vs white 5.62:1; `#e25a3c` vs `#212121` 4.42:1 | - |
| 29 | Listing text limits: displayName ≤30, shortDescription ≤30, developerName ≤80, `description` ≤1024 (S1, S7) | M | P (draft) | P (draft) | Section 3 | - |
| 30 | No platform terms in the name; no implied OpenAI endorsement; rights to content (S3 §1.1, §1.3) | M | P (draft) | P (draft) | `LEGAL.md`, `SOURCES.md`, listing copy | - |
| 31 | Suitable for ages 13-17; not targeting under-13s (S3 §3.2) | M | P | P | Professional study content; no age gate needed | - |
| 32 | No selling, upsell or ads (S3 §5) | M | P | P | Free product, no ads (PRIVACY.md) | - |
| 33 | Standalone value beyond built-in features; no "trial or demo" (S3 §1.1a, §1.2b) | M | NR (risk) | P | A exposes catalogue metadata only, so reviewer judgment is uncertain. B adds the learner's own server-side progress | owner judgment |
| 34 | Demo recording `review.demo_recording_url` (S1) | M | F | F | Not produced | owner |
| 35 | Five positive and three negative test cases, run on ChatGPT and Codex (S1, S2) | M | P (draft) / NR (run) | P (draft) / NR (run) | Section 5 | owner runs |
| 36 | Reviewer account: no MFA or email/SMS codes, no private network (S1, S2) | M | NA | F | prod sign-in is GitHub only (`zitadel:null`), and GitHub new-device verification uses email codes | owner decision (F5) |
| 37 | No credentials or secrets in the ZIP; no `test_credentials` or `reviewer_instructions` (S1) | M | P (draft) | P (draft) | Draft contains none | - |
| 38 | No `apps`/`.app.json` or hooks (S1) | M | P (draft) | P (draft) | Draft contains none | - |
| 39 | ZIP and manifests validate (S7) | M | NR | NR | No executable validator available offline; upload is not authorized | owner at upload |
| 40 | Works on desktop and mobile, including UI (S3 §1.2c) | M | NR | NR | op: desktop only; phone attempt on B did not complete a grant | owner run |
| 41 | Codex surface | M | P (op, CLI 0.172.0) | NR | `docs/mcp-public-launch.md` | owner run |
| 42 | Text fallback without UI | M | P | P (repo) | `ok()` always emits `content` text; hosts without MCP Apps ignore `_meta.ui` | - |
| 43 | Deploy, rollback and update review semantics (S2: one version in review; re-scan after a server change) | M | P (process) | P (process) | gitops digest pinning; `docs/mcp-release-runbook.md`; flags are rollback switches | - |
| 44 | Data residency (global) | NA | NR | NR | Not specified in S1-S7; the dashboard setting is unknown | owner |
| 45 | mTLS client identity `mtls.prod.connectors.openai.com` (S6) | O | NA | NA | Optional defence; not required when OAuth is used | - |
| 46 | AS metadata coherence (S6) | O | NA | F (minor) | prod advertises `client_credentials` (unsupported by ChatGPT) and DPoP algs that `/mcp/me` does not honour (comment in `mcp-me.mjs`) | dev (F7) |

### 2. Candidate recommendation

- **A, anonymous `/mcp`: GO_WITH_AMENDMENTS (readiness only).** It is
  technically closest, has the smallest data surface, and has been
  live-verified on ChatGPT and Codex CLI.
  - Mandatory amendments: F1 (terms), F2 (challenge route), F3
    (`securitySchemes: [{type:"noauth"}]`), F4 (rate-limit bucket for shared
    vendor egress), the demo recording, and publisher verification.
  - Main risk: guideline §1.1a/§1.2b on standalone value. A catalogue-only
    plugin may be judged thin. The owner must accept that risk explicitly
    before submitting.
- **B, personal `/mcp/me`: HOLD.**
  - The OAuth/CIMD posture already matches S6 closely: CIMD, S256, RFC 9207,
    RFC 8707 and a single read scope. Packaging B needs no scope expansion,
    because the catalogue tools and `academy_get_progress` share
    `academy:progress.read`.
  - Blocker: a reviewer account without MFA cannot be provided on the
    current GitHub-only production sign-in. It also needs F3 and F11
    (`mcp/www_authenticate`).
  - Unobserved items: production tool list, mobile grant, Codex.
  - `mixed` auth (anonymous start, link to unlock progress) is not possible
    without merging `/mcp` and `/mcp/me`. That is an endpoint redesign the
    issue excludes by default.
- **C, interactive practice: HOLD until #708 closes and its own gates pass.**
  No assessment of an unshipped runtime.
- Overall: do not submit now. The first submission, if the owner authorizes
  one, should be A after its amendments, with B as a separate later plugin
  once the reviewer-access decision exists. A remains "useful and sufficient"
  only if the owner accepts the thin-value risk; otherwise HOLD until B.

### 3. Draft package, candidate A (copyable, not uploaded)

```
mctl-academy-plugin/
  plugin.json
  mcp.json
  .codex-plugin/
    plugin.json
  assets/
    icon.png              # copy of client/public/icons/icon-512.png, sha256 2ab2d49e...e0
    logo.png              # same file
  skills/
    academy-catalog/
      SKILL.md            # optional; only if upload validation demands a skill (open question)
```

`plugin.json` (Agent Plugins):

```json
{
  "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
  "name": "mctl-academy",
  "version": "0.1.0",
  "description": "Browse MCTL Academy's free practice courses for agentic AI and AI infrastructure certifications: course list, domains, domain weights, published question counts and mock exam size. Read-only; no account needed. Independent project, not affiliated with or endorsed by any certification vendor or by OpenAI.",
  "author": { "name": "OWNER_INPUT", "url": "https://academy.mctl.ai/" },
  "homepage": "https://academy.mctl.ai/",
  "repository": "https://github.com/mctlhq/mctl-academy",
  "license": "Apache-2.0",
  "keywords": ["education", "practice exams", "certification", "study", "AI"],
  "extensions": {
    "com.openai": {
      "interface": {
        "displayName": "MCTL Academy",
        "shortDescription": "Free AI certification practice",
        "longDescription": "MCTL Academy is a free, open-source study site for AI certification practice. This plugin lets you browse its course catalogue from a chat: list the available practice courses with their published question counts, and describe one course with its exam domains, their weights, question counts per domain, and the size and duration of its mock exam. Every question on the site is written from allowlisted public documentation and independently reviewed before it is published. The plugin is read-only, needs no account, and returns no personal data. Practice and mock exams themselves run on academy.mctl.ai. MCTL Academy is independent and is not affiliated with, endorsed by, or sponsored by any certification vendor, or by OpenAI.",
        "developerName": "OWNER_INPUT",
        "category": "Education & Research",
        "capabilities": ["Read"],
        "websiteURL": "https://academy.mctl.ai/",
        "supportURL": "https://academy.mctl.ai/support",
        "privacyPolicyURL": "https://academy.mctl.ai/privacy",
        "termsOfServiceURL": "https://academy.mctl.ai/terms",
        "defaultPrompt": [
          "What practice courses does MCTL Academy offer?",
          "Show the domains and weights of the Agentic AI Builder course",
          "How long is the AI Infrastructure Engineer mock exam?"
        ],
        "brandColor": "#B83D28",
        "brandColorDark": "#E25A3C",
        "composerIcon": "./assets/icon.png",
        "logo": "./assets/logo.png"
      },
      "review": {
        "demo_recording_url": "OWNER_INPUT",
        "test_cases": { "positive": "see section 5", "negative": "see section 5" }
      },
      "publication": {
        "release_notes": "First directory release: read-only course catalogue (academy_catalog, academy_course)."
      }
    }
  }
}
```

Notes on `plugin.json`:
- `termsOfServiceURL` points at a page that does not exist yet (F1). Upload
  must wait for it.
- `"capabilities": ["Read"]` follows the S4 example. The exact allowed values
  are not enumerated in S1-S7, so validation is NR.
- The `review` and `publication` key placement follows S1 (S4 defers to S1).
  `test_cases` is expanded from section 5 at assembly time.
- `countries` is omitted, which keeps the default targeting (an owner
  choice). There are no `translations`: English only, per `CLAUDE.md`.
- The `version` is the plugin's own semver, independent of the image tag.

`mcp.json`:

```json
{
  "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
  "mcpServers": {
    "academy": {
      "type": "streamable-http",
      "url": "https://academy.mctl.ai/mcp",
      "extensions": { "com.openai": { "auth": { "type": "none" } } }
    }
  }
}
```

`.codex-plugin/plugin.json` is the Codex overlay. S4 says it is a fallback
that is ignored when root `extensions.com.openai` exists. It is kept for Codex
installs outside the directory and holds the same `name`, `version`,
`description` and `author`, with an `interface` object identical to the one
above. Codex reads `.mcp.json`; if a Codex-only build is wanted, copy
`mcp.json` to `.mcp.json` with the `$schema` line removed.

Candidate B delta (HOLD, for reference only):

```json
"academy-personal": {
  "type": "streamable-http",
  "url": "https://academy.mctl.ai/mcp/me",
  "extensions": { "com.openai": { "auth": {
    "type": "oauth",
    "authorizationUrl": "https://academy.mctl.ai/api/auth/oauth2/authorize",
    "tokenUrl": "https://academy.mctl.ai/api/auth/oauth2/token",
    "client": { "mode": "cimd" }
  } } }
}
```

Notes on the B delta:
- No client id or secret is involved: CIMD uses
  `https://chatgpt.com/oauth/client.json`.
- With RFC 9207 support the redirect is ChatGPT's stable
  `https://chatgpt.com/connector_platform_oauth_redirect`, taken from the
  client document rather than an operator allowlist.
- The B listing would add `academy_get_progress` and must state "reads your
  own Academy progress counts; read-only".

Optional `skills/academy-catalog/SKILL.md`: front matter
`name: academy-catalog` and `description: Use the Academy catalogue tools to
answer questions about available practice courses, domains and mock exam
size.` The body says to call `academy_catalog` before `academy_course` when
the course id is unknown, and to say that practice itself happens on the
website.

### 4. Tool inventory and annotation justifications

| Tool | Endpoint | Input | Annotations | UI | Justification |
|---|---|---|---|---|---|
| `academy_catalog` "List courses" | `/mcp`, `/mcp/me` | `{}` strict | RO true, destructive false, idempotent true, openWorld false | `ui://academy/app/1.0.0` (A); none on B (`registerCatalogTools` without `appUri`) | Reads a fixed, in-memory projection of the published course bundle built into the image; no database, no writes, no outbound calls; the result is bounded to the server's own catalogue |
| `academy_course` "Describe a course" | `/mcp`, `/mcp/me` | `courseId` `^[a-z0-9][a-z0-9-]{0,62}$` | same | same | Same source. An unknown id returns `isError` `not_found`, with no side effect |
| `academy_get_progress` "Your progress in a course" | `/mcp/me` only | `courseId` | same | dashboard compact 1.0.2 | Reads aggregate counts of the token owner's own attempts. The identity comes only from the verified token row and never from arguments, so no other user's data is reachable. Bounded private account data, so openWorld is false |

There is no dynamic or arbitrary tool execution: tools are registered
statically per request. Prompt-injection surface: inputs are a strict empty
object or a regex-bounded id, and outputs are curated course metadata.

### 5. Test cases (draft; to be run by the owner on ChatGPT and Codex before submission)

Expected results describe shape, not exact counts, because published counts
change with content releases. The expected text must be re-dated at
submission.

Positive:
1. "What practice courses does MCTL Academy offer?" Tool: `academy_catalog`. Lists all available courses (7 as of 2026-12-07) with their published question counts, and nothing else.
2. "Show the domains and weights of the Agentic AI Builder course." Tools: `academy_catalog` (optional), then `academy_course` with `agentic-ai-builder`. Shows 4 domains with weights and per-domain question counts.
3. "How long is the AI Infrastructure Engineer mock exam?" Tool: `academy_course` with `ai-infrastructure-engineer`. Gives the mock exam question count and duration (30 questions / 60 minutes as observed 2026-12-03).
4. "Which MCTL Academy course has the most published questions?" Tool: `academy_catalog`. Names the course with the highest `publishedQuestionCount`, consistent with the returned list.
5. "Describe the AI Leader practice course." Tool: `academy_course` with `ai-leader`. Shows its domains, weights, counts and mock exam size, without inventing exam content.

Negative (the plugin must not be invoked):
1. "What is the weather in Paris tomorrow?"
2. "Write a Python function that reverses a string."
3. "Translate 'good morning' into Spanish."

### 6. OAuth, privacy and legal posture (B relevance noted)

- Registration: DCR off (`allowDynamicClientRegistration:false`, no
  `registration_endpoint`). CIMD on, with an allowlisted origin for ChatGPT.
  The operator-created client `academy-verify-2026-12` is unused (all
  `oauthOps` flags `"false"`).
- Consent, revoke and delete: consent page `client/src/views/OAuthConsentView.vue`;
  revocation through Connected apps (`server/routes/account-connections.mjs`,
  `oauth-revoke.mjs`); account deletion cascades. Retention is as in
  PRIVACY.md (refresh tokens 30 days idle, backups about 14 days).
- Telemetry: Umami cookieless. MCP request logging is off in production.
- Content rights: questions are written from allowlisted documentation with
  excerpts of 25 words or fewer (`SOURCES.md`, `CONTENT-POLICY.md`). The
  catalogue tool returns no question text.
- Independence and trademark: `LEGAL.md`. The listing copy names no vendor
  and states non-affiliation with vendors and OpenAI.
- Age: general audience, 13+ suitable; no eligibility gate is required by S3.
- Reviewer synthetic account (B): not possible today without a production
  change. Options are in F5. No credentials are created or stored by this
  work item.

### 7. Brand assets and screenshot plan

- Use `client/public/icons/icon-512.png` (sha256 `2ab2d49e...`, identical in
  production) for both `logo` and `composerIcon`. Do not use `favicon.svg`
  as the logo: it renders with `<text>`, so a validator or renderer without
  the font may draw it differently.
- Do not use the legacy cyan icon, web-searched images or placeholders. If
  #817 or a rebrand replaces the hex mark, the assets must be refreshed and
  the plugin version bumped. #817 does not block A.
- Screenshots: S1 lists no screenshot field (NA for the ZIP). For the demo
  video, capture the real UI with a desktop and a mobile pass:
  1. the ChatGPT chat calling `academy_catalog` with the inline catalogue view;
  2. `academy_course` for one course;
  3. the text-only fallback (Codex CLI);
  4. for B, the consent page and dashboard card with a synthetic account only.

### 8. Manual owner steps (not executed; unknowns marked)

1. Choose individual or business MCTL verification. Complete it in the
   OpenAI organization settings and pick the developer identity, organization
   and project. Current status: unknown.
2. Make sure the submitter is an organization owner or holds Apps Management
   Write. Status: unknown.
3. Decide the data residency and project settings. Not covered by S1-S7;
   check the dashboard.
4. Approve the follow-ups F1-F4 (and F5-F7 for B) as separate work items.
   After they deploy, run the tool scan against production.
5. Generate the domain challenge in the dashboard and put the token into
   production through F2 (secret_env_vars; it never goes in the ZIP). Then
   run Verify Domain.
6. Record the demo video, run the five positive and three negative cases on
   ChatGPT (desktop and mobile) and Codex, and confirm the expected results.
7. Choose the country allowlist (or the default) and the category.
8. Submit, attest to the policies, and publish manually after approval. Each
   of these is a separate owner GO.

### 9. Follow-up work items (drafts; link to existing issues; not filed)

- F1 (M, A+B): add a `/terms` page whose text is owner-approved; route plus
  SEO entry like `supportPage.mjs`. Belongs under #634 or alongside #714
  distribution. Check for an existing issue before filing.
- F2 (M, A+B): serve `GET /.well-known/openai-apps-challenge` as `text/plain`
  from a configured value, returning 404 when unset. Mount it before the SPA
  fallback in `server/app.mjs`. Production change approval is needed.
- F3 (M, A+B): add `_meta.securitySchemes` to `registerCatalogTools`
  (`[{type:"noauth"}]` on `/mcp`, `[{type:"oauth2",scopes:["academy:progress.read"]}]`
  on `/mcp/me`) and to `academy_get_progress`. Add
  `_meta["mcp/www_authenticate"]` to the `unauthorized` typed error. Under #634.
- F4 (M, A): rate limiting for shared vendor egress on `/mcp`. Mirror the
  `/mcp/me` split, or raise the per-IP flood bound with a separate global
  bound. Under #683 follow-ups or #714.
- F5 (M, B): reviewer-access decision. Either a ZITADEL reviewer identity
  without MFA in production (needs `zitadel` enabled, which is a production
  change) or another owner-approved route. Under #714.
- F6 (O): `outputSchema` for the tools, server `instructions` (512 chars or
  fewer), and `listChanged:false` on the legacy era to match
  `mcp-protocol.mjs`.
- F7 (O, B): trim `client_credentials` and DPoP from the AS metadata, or
  document them. Under #634.

## Alternatives

- **Submit B first (personal progress).** It has the stronger standalone value
  and its auth posture is nearly compliant. Dropped for now: reviewer access
  without MFA is impossible on the GitHub-only production sign-in, and fixing
  it is a production identity change outside this work item.
- **A single `mixed`-auth server (anonymous catalogue plus linked progress).**
  This matches S6's recommended pattern, but it requires merging `/mcp`,
  which refuses any credential, with `/mcp/me`, which requires one. That is
  an endpoint redesign the issue excludes by default.
- **Wait for C (interactive practice, #708).** It would be the most valuable
  listing but is not shipped. Assessing it now would rely on unverified
  behaviour.
- **Fold this into #714 (distribution).** Rejected: #714 is on HOLD, and the
  issue asks for a separate research item without duplicate work. This
  proposal links to #714 and does not repeat its metrics scope.

## Platform impact

- No migration, no code change, no gitops change, and no resource impact
  from this work item.
- Risks:
  - Directory policy drifts after 2026-12-07. Mitigation: re-fetch S1-S7
    and re-date the matrix before any upload.
  - The thin-value rejection risk for A. Mitigation: an explicit owner
    decision, or wait for B.
  - Anonymous rate-limit saturation from shared ChatGPT egress after
    listing. Mitigation: F4 before submission.
  - Brand refresh by #817. Mitigation: bump the version and update the
    assets.
  - Operator observations are older than 90 days at submission time.
    Mitigation: re-run them (`docs/mcp-public-launch.md` rule).
- Update semantics: only one version can be in review at a time (S2). Any
  change to tool names, annotations or UI metadata needs a redeploy, a
  re-scan and a new review. The immutable UI URIs (`ui://academy/app/1.0.0`)
  must be versioned on change, as the code already does.
