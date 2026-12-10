# Q31: correct the site copy: Telegram handle, role, 'internal', attribution of the numbers

## Context

An external audit and the owner's answers of 2026-12-07 found site copy that is
wrong or ambiguous. The Telegram contact links to an account that is not the
owner's (the owner's handle is `@MashkovD`). The Russian role line says
"доставка" where "разработка" is meant. The hero subline calls mctl.ai an
"internal" platform although it is built in the open. The About paragraph does
not say who built mctl.ai. The organisation-wide numbers read as a personal
count. Two stack chips name OAuth 2.0 where the servers implement OAuth 2.1.
Directory submissions read like acceptances. The mctl-portal card packs four
highlights into one bullet, and two Russian highlights read as translated
rather than written. "Colophon" is an unfamiliar word with no gloss.

The public MCP endpoint reads the same sources (`src/i18n/ui.ts`,
`src/content/projects/*.md`) through `scripts/build-mcp-catalog.mjs`, so the
tools pick up every correction without a new tool or field. The copy below is
the contract and is reproduced character for character from the issue.
Everything not listed stays unchanged.

## User stories

- AS a recruiter or peer reading the site I WANT the Telegram link to reach
  the owner SO THAT a message actually arrives.
- AS a Russian reader I WANT the role, the About paragraph and the project
  highlights to read as written in Russian SO THAT the site does not read as a
  translation.
- AS a reader of the numbers I WANT to be told they count the whole mctlhq
  organisation, agents included SO THAT I do not mistake them for a personal
  output figure.
- AS an AI agent calling `portfolio_overview`, `portfolio_get_project` or
  `portfolio_list_projects` I WANT the same corrected text the pages show SO
  THAT my answer agrees with the site.

## Acceptance criteria (EARS)

### 1. Telegram

- WHEN the home page renders the contact list THE SYSTEM SHALL render the
  Telegram entry of `ui.contactItems` with `href: 'https://t.me/MashkovD'` in
  both languages, EN text `Dmitrii Mashkov on Telegram — @MashkovD` and RU text
  `Дмитрий Машков в Telegram — @MashkovD`. The `label` values (`Telegram`) are
  unchanged.
- WHEN the home page JSON-LD is built THE SYSTEM SHALL list
  `https://t.me/MashkovD` as the third `sameAs` entry in `src/lib/seo.ts`
  (order unchanged: LinkedIn, GitHub, Telegram).
- WHILE the repository builds THE SYSTEM SHALL contain no occurrence of
  `t.me/dmitriimashkov` under `src/` or `public/`. The same URL in
  `scripts/check-dist.mjs` (`HOME_SAME_AS`) and in `test/` is updated to
  `https://t.me/MashkovD` so the dist gate and the tests assert the new value.

### 2. Russian role

- THE SYSTEM SHALL set `ui.heroEyebrow.ru` to
  `Старший платформенный инженер · разработка с AI-агентами`.
  `ui.heroEyebrow.en` stays `Senior platform engineer · AI-native delivery`.

### 3. Subline

- THE SYSTEM SHALL set `ui.heroSubline` to:
  - EN: `I build and run a developer platform where a GitHub issue becomes a reviewed proposal, an agent's pull request, a release and a deployment — with humans at the gates, not at the keyboard.`
  - RU: `Я строю и эксплуатирую платформу разработки, где GitHub-issue становится проверенным предложением, pull request агента, релизом и деплоем — люди стоят на контрольных точках, а не за клавиатурой.`

### 4. Role in mctl

- THE SYSTEM SHALL set the third element of `ui.aboutParagraphs` to the new
  first sentence followed by a single space and the unchanged second sentence:
  - EN: `I am the creator and sole engineer of mctl.ai, which I have built and operated in the open since early 2026: a multi-tenant Kubernetes platform where AI agents carry the delivery work and humans hold the gates. This site is one of the services running on it, and every cycle that changed it is recorded on the colophon.`
  - RU: `Я создатель и единственный инженер mctl.ai: с начала 2026 года строю и эксплуатирую в открытую мультитенантную платформу на Kubernetes, где разработку ведут AI-агенты, а люди стоят на контрольных точках. Этот сайт — один из сервисов на ней, и каждый изменивший его цикл записан в колофоне.`
- The first and second elements of `ui.aboutParagraphs` stay unchanged in both
  languages.

### 5. Attribution of the numbers

- THE SYSTEM SHALL add the key `ui.statAttribution`:
  - EN: `Counted across the whole mctlhq organization, including commits written by AI agents in the DevLoop. Not a personal count.`
  - RU: `Посчитано по всей организации mctlhq, включая коммиты, написанные AI-агентами в DevLoop. Это не личный счётчик.`
- WHEN the home page renders its `.stats` section THE SYSTEM SHALL render
  `ui.statAttribution` as an `.l.en` / `.l.ru` pair in a `<p class="stat-attribution">`
  immediately after the `<p class="stat-caption">` snapshot caption.
- WHEN `/approach/` renders its numbers disclosure (`detailsNumbersSummary`)
  THE SYSTEM SHALL render the same element immediately after its
  `<p class="stat-caption">`.
- The per-repository caption on project cards (`src/components/ProjectCard.astro`)
  is not organisation-wide and does not get the attribution.

### 6. OAuth version

- THE SYSTEM SHALL change the stack chip `OAuth 2.0 PKCE` to `OAuth 2.1 PKCE`
  in `src/content/projects/mctl-api.en.md` and `mctl-api.ru.md`, and the chip
  `OAuth 2.0` to `OAuth 2.1` in `mctl-telegram.en.md` and `mctl-telegram.ru.md`.
- THE SYSTEM SHALL list `OAuth 2.1` and `OAuth 2.1 PKCE` in
  `stackChipUntranslated` (`src/i18n/ui.ts`) and no longer list `OAuth 2.0` or
  `OAuth 2.0 PKCE`.
- WHILE the repository builds THE SYSTEM SHALL contain no occurrence of
  `OAuth 2.0` under `src/`.

### 7. Submissions are not acceptances

- THE SYSTEM SHALL replace the last highlight line of each file with exactly:
  - `mctl-telegram.en.md`: `- submitted to ChatGPT Apps and Claude connectors, under review`
  - `mctl-telegram.ru.md`: `- заявки в каталоги ChatGPT Apps и коннекторов Claude поданы и ждут решения`
- THE SYSTEM SHALL replace the third highlight line (currently
  `- directory submissions` / `- заявки в каталоги`) with exactly:
  - `seerrsense.en.md`: `- directory submissions filed, under review`
  - `seerrsense.ru.md`: `- заявки в каталоги поданы и ждут решения`

### 8. mctl-portal

- THE SYSTEM SHALL replace the single highlight of `mctl-portal.en.md` with
  four lines, in this order:
  - `- multi-tenancy`
  - `- OIDC federation`
  - `- Vault-delivered secrets`
  - `- live Kubernetes resource views`
- THE SYSTEM SHALL replace the single highlight of `mctl-portal.ru.md` with
  four lines, in this order:
  - `- мультитенантность`
  - `- федерация OIDC`
  - `- доставка секретов из Vault`
  - `- живые представления ресурсов Kubernetes`

### 9. Russian wording

- THE SYSTEM SHALL replace `- этот сайт вендорит дизайн-систему` in
  `mctl-design.ru.md` with `- этот сайт использует локальную копию дизайн-системы`.
- THE SYSTEM SHALL replace `- один апстрим — Seerr, и уже он управляет Radarr и Sonarr`
  in `seerrsense.ru.md` with `- один источник — Seerr, и уже он управляет Radarr и Sonarr`.

### 10. Colophon

- THE SYSTEM SHALL add the key `ui.colophonGloss` with EN `work journal and ADRs`
  and RU `журнал работы и ADR`.
- WHEN `/colophon/` renders THE SYSTEM SHALL render `ui.colophonGloss` as an
  `.l.en` / `.l.ru` pair in a `<span class="eyebrow">` placed immediately
  before the page `<h1>` (the same eyebrow pattern the home page uses above
  its `<h1>`). The `<h1>` stays `Colophon` / `Колофон` (`ui.navColophon`), and
  the navigation, breadcrumb and footer labels are unchanged.
- WHEN `scripts/build-mcp-catalog.mjs` builds `overview.pages` THE SYSTEM SHALL
  set the colophon entry's `title` to `{ en: 'Colophon: work journal and ADRs', ru: 'Колофон: журнал работы и ADR' }`,
  computed as `` `${ui.navColophon.<lang>}: ${ui.colophonGloss.<lang>}` ``,
  not typed as a literal. The other three page titles are unchanged.
- `public/llms.txt` already reads `[Colophon](...): work journal and ADRs` and
  stays unchanged.

### 11. Intent

- WHILE this change is applied THE SYSTEM SHALL NOT add any sentence about
  being open to work, hiring or consulting, in any file. (The existing
  `ui.contactIntro` relocation sentence is not touched.)

### 12. MCP parity

- WHEN `npm test` runs after `npm run build` THE SYSTEM SHALL have
  `portfolio_overview`, `portfolio_get_project` and `portfolio_list_projects`
  return the new texts in both languages (they read the regenerated catalog),
  the existing tests that compare the tools with the built pages SHALL pass,
  and every project SHALL have equal EN and RU highlight counts (mctl-portal:
  4 and 4).

### 13. Journal

- THE SYSTEM SHALL add `src/content/journal/<YYYY-MM-DD>-q31-correct-the-site-copy.md`
  with `status: in_progress`, `visibility: public`, `indexing: noindex`,
  `issue: https://github.com/mctlhq/portfolio/issues/251`,
  `proposal_slug: issue-251-q31-correct-the-site-copy-telegram-handl`,
  `issue_opened_at: '2026-12-07T18:26:31Z'`, `interventions: []`, no
  `release`, `released_at` or `deployed_at`, and a bilingual `decided` text
  that names the Telegram correction (the contact now links to `@MashkovD`)
  and the removal of "internal" from the subline.

## Out of scope

- New MCP tools or fields (mctlhq/portfolio#250).
- The other occurrences of "доставка" in `ui.ts` (`capabilityItems`), the
  agent role names in `mctl-agents.ru.md`, the `runbook` apostrophe.
- Any number, employer name, city, team size or measured outcome.
- Changes outside this repository (READMEs and code comments of mctl-api and
  mctl-telegram).
- The `ui.heroEyebrow.en` value, the `<title>` element, `ui.homeDescription`,
  the JSON-LD `jobTitle`, `ui.contactIntro`.
- The project-card per-repository snapshot caption.
- Any availability or "open to work" statement.

## Open questions

- Placement of `ui.colophonGloss` on the site is the investigator's call per
  the issue. This proposal places it as an eyebrow above the `/colophon/`
  `<h1>`. A reviewer who prefers it in the footer link instead should send the
  proposal back; nothing else depends on the placement.
- mctlhq/portfolio#248 (Q29) is closed, and no Q29 journal entry exists in the
  clone at `9404441`. If a Q29 entry with `status: in_progress` lands before
  this cycle, `checkJournalCollection` will refuse two in-progress entries; the
  implementer must not change another cycle's entry and should treat that as
  a blocker.
- The issue says "the second sentence of that paragraph is unchanged". This
  proposal reads that as: the third About paragraph is the new first sentence,
  one space, then the existing second sentence verbatim (spelled out in
  criterion 4).
