# Design: issue-251-q31-correct-the-site-copy-telegram-handl

## Current state

All user-facing copy lives in two kinds of source, and the MCP catalog is
generated from them:

- `src/i18n/ui.ts` holds the dictionary.
  - `heroEyebrow` (line ~85): RU is `Старший платформенный инженер · доставка с AI-агентами`.
  - `heroSubline` (line ~94): says "an internal developer platform" (EN) and
    "внутреннюю платформу разработки" (RU).
  - `aboutParagraphs.{en,ru}[2]` (lines ~123 and ~128) starts
    `Since early 2026 I build and operate mctl.ai in the open: ...` /
    `С начала 2026 года строю и эксплуатирую mctl.ai в открытую: ...`.
  - `statCaptionPrefix` (line ~103) is `Snapshot` / `Снимок`.
  - `contactItems` (lines ~176-189): the Telegram entry has
    `href: 'https://t.me/dmitriimashkov'` and text `... — @dmitriimashkov`.
  - `navColophon` / `footerColophonLabel` are `Colophon` / `Колофон`.
  - `stackChipUntranslated` (line ~451) lists `'OAuth 2.0'` and
    `'OAuth 2.0 PKCE'` (lines ~468-469). `isKnownStackChip` checks every
    project chip against this set or `stackChipRu`.
- `src/lib/seo.ts` `homeJsonLd()` puts `https://t.me/dmitriimashkov` third in
  `sameAs` (line ~114).
- `scripts/check-dist.mjs` holds `HOME_SAME_AS` (line ~306), which checks the
  built home JSON-LD. It still holds the old Telegram URL, so it has to change
  together with `seo.ts`, or `check-dist` fails on the new build.
- `src/pages/index.astro`: the `.stats` section renders four `Stat` tiles and
  `<p class="stat-caption">` with `statCaptionPrefix` + date.
- `src/pages/approach.astro` (lines ~43-51): the `detailsNumbersSummary`
  disclosure renders three `Stat` tiles and the same `<p class="stat-caption">`.
- `src/components/ProjectCard.astro` renders a per-repository caption. It is
  not organisation-wide.
- `src/pages/colophon/index.astro`: `<h1>` is `ui.navColophon`, followed by
  `<p class="subline">` with `colophonIntro`. The home page uses
  `<span class="eyebrow">` above its `<h1>`.
- `src/styles/site.css` line ~298: the `.stat-caption` rule is
  `grid-column: 1 / -1`, font-size xs and muted colour.
- Project content in `src/content/projects/`: `mctl-api.{en,ru}.md` has the
  `OAuth 2.0 PKCE` chip, `mctl-telegram.{en,ru}.md` has `OAuth 2.0` and a
  "submissions to ..." highlight, `seerrsense.{en,ru}.md` has
  "directory submissions" / "заявки в каталоги" and "апстрим",
  `mctl-design.ru.md` has "вендорит", and `mctl-portal.{en,ru}.md` has one
  comma-joined highlight.
- `scripts/build-mcp-catalog.mjs` builds `overview` from `ui` with
  `pair(key)`: `role` from `heroEyebrow`, `subline` from `heroSubline`, and
  `pages[3].title = pair('navColophon')` (line ~172). Projects come from the
  same markdown, so they need no change.
- `public/llms.txt` line 11 already reads `- [Colophon](...): work journal and ADRs`,
  and `test/llms-txt.test.ts` pins it. No change is needed.
- Tests that pin the old values and have to be updated: `test/ui.test.ts`
  (heroEyebrow.ru line ~190, aboutParagraphs ~206/211, contactItems ~263-271),
  `test/home.test.ts` (~349-351, ~415-417), `test/seo.test.ts` (~98-100),
  `test/check-dist.test.ts` (~211-213) and `test/links.test.ts` (~222-243,
  where the URL is only a fixture for an off-origin href).
- Journal schema (`src/content.config.ts`, `src/lib/journal.ts`):
  `in_progress` forbids `release`/`released_at`/`deployed_at`. At most one
  entry may be `in_progress`. `issue_opened_at` must not decrease as the issue
  number grows. The latest entry in the clone is
  `2026-12-07-q28-the-mcp-answers-how-the-platform-is-built.md` (issue 238,
  `status: complete`).

Deployed state checked:
- `/workdir/mctl-gitops/platform-gitops/services/labs/portfolio/values.yaml`:
  the service runs in tenant `labs` at image tag `0.1.66`. This change adds no
  deploy configuration. The Worker `portfolio-mcp` redeploys on the release
  through the repository workflow (AGENTS.md), and nothing here changes that.
- `gh issue view 251`: createdAt `2026-12-07T18:26:31Z`. This is the value for
  `issue_opened_at`.
- `gh issue view 248`: state CLOSED (Q29). The clone has no Q29 journal entry.
- mctl MCP tools were not called. The gitops checkout was enough for the one
  deployed fact this design depends on (no runtime configuration changes).

## Proposed solution

This is a pure content edit. No new component, no new tool and no new schema
field. Each change is made at its single source, and the pages and the MCP
catalog both regenerate from that source at build time.

1. `src/i18n/ui.ts`
   - `heroEyebrow.ru`, `heroSubline.{en,ru}` and `aboutParagraphs.{en,ru}[2]`
     get the exact strings from requirements.md criteria 2-4.
   - `contactItems.{en,ru}[3]` gets `href: 'https://t.me/MashkovD'` and the
     new texts.
   - Add `statAttribution: { en, ru }` right after `statCaptionPrefix`, with a
     comment naming issue #251.
   - Add `colophonGloss: { en: 'work journal and ADRs', ru: 'журнал работы и ADR' }`
     next to `colophonIntro`.
   - In `stackChipUntranslated`, replace `'OAuth 2.0'` with `'OAuth 2.1'` and
     `'OAuth 2.0 PKCE'` with `'OAuth 2.1 PKCE'`, keeping the set's existing
     ordering.
2. `src/lib/seo.ts`: the third `sameAs` entry becomes
   `'https://t.me/MashkovD'`. `scripts/check-dist.mjs` `HOME_SAME_AS` gets the
   same value.
3. `src/pages/index.astro` and `src/pages/approach.astro`: right after each
   `<p class="stat-caption">…</p>`, add
   `<p class="stat-attribution"><Lang en={ui.statAttribution.en} ru={ui.statAttribution.ru} /></p>`.
   `src/styles/site.css`: extend the `.stat-caption` selector to
   `.stat-caption, .stat-attribution` so the new line spans the grid and uses
   the same muted small type. It uses a new class rather than a second
   `stat-caption` so tests that locate the caption stay unambiguous.
4. `src/pages/colophon/index.astro`: add
   `<span class="eyebrow"><Lang en={ui.colophonGloss.en} ru={ui.colophonGloss.ru} /></span>`
   immediately before `<h1>`. The `.eyebrow` class already exists for the
   home page, so no new CSS is needed. Nav, Breadcrumb and Footer are not
   touched.
5. `scripts/build-mcp-catalog.mjs`: the colophon page entry becomes
   `{ title: { en: `${ui.navColophon.en}: ${ui.colophonGloss.en}`, ru: `${ui.navColophon.ru}: ${ui.colophonGloss.ru}` }, url: ... }`.
   This is the only change to that script.
6. Project markdown: the exact line edits from criteria 6-9. `stack` arrays
   keep their order, with only the chip string changed.
7. Tests:
   - Update the pinned old values listed under Current state.
   - Add assertions in `test/ui.test.ts`: `statAttribution`, `colophonGloss`,
     the stack-chip set contains the 2.1 chips and not the 2.0 ones.
   - Add a source-scan test that fails if `t.me/dmitriimashkov` appears under
     `src/` or `public/`, or `OAuth 2.0` appears under `src/`.
   - Home and approach tests assert one `.stat-attribution` in the
     corresponding stats block, carrying both language spans.
   - The colophon test asserts the eyebrow precedes `<h1>` and `<h1>` is still
     `Colophon` / `Колофон`.
   - `test/mcp-catalog.test.ts` (or the overview test in
     `test/mcp-tools.test.ts`) asserts the new colophon page title, the new
     subline/role, and mctl-portal's four highlights in both languages.
   - A test asserts no added availability sentence: the built `dist/index.html`
     contains none of `open to work`, `available for`, `consulting`,
     `открыт к работе`, `консалтинг`.
8. Journal: a new `src/content/journal/<implementation-date>-q31-correct-the-site-copy.md`,
   modelled on the Q28 entry, with the fields listed in criterion 13.
   Proposed `decided`:
   - EN: `The Telegram contact now links to the owner's account, @MashkovD, in the contact list and the JSON-LD sameAs. "internal" is removed from the hero subline, because mctl.ai is built in the open. The Russian role line says разработка, the About paragraph names the owner as creator and sole engineer of mctl.ai, the organisation-wide numbers carry an attribution line, the OAuth chips say 2.1, directory submissions are described as under review, and the colophon gains a gloss. The MCP tools return the same texts because they read the same sources.`
   - RU: `Контакт в Telegram теперь ведёт на аккаунт владельца, @MashkovD, и в списке контактов, и в sameAs разметки JSON-LD. Из подзаголовка убрано слово «внутренняя»: mctl.ai строится в открытую. В русской строке роли теперь «разработка», абзац «Кто я» называет владельца создателем и единственным инженером mctl.ai, числа по организации подписаны, чипы OAuth указывают 2.1, заявки в каталоги описаны как ожидающие решения, а у колофона появилось пояснение. Инструменты MCP возвращают те же тексты, потому что читают те же источники.`

## Alternatives

- **Gloss in the footer link** (`Colophon — work journal and ADRs`).
  Dropped: it would change `footerColophonLabel` or the footer markup, which
  `test/footer.test.ts` pins. It also mixes a gloss into a navigation label,
  which the issue keeps as `Colophon`. The eyebrow on the page itself is
  additive and reuses an existing pattern.
- **Fold the attribution into the snapshot caption**
  (`Snapshot <date>. Counted across ...`). Dropped: it changes the text of
  `.stat-caption`, which several tests locate by its `Snapshot <date>` shape.
  A separate element keeps the caption intact and satisfies "next to".
- **Type the colophon page title as a literal in the catalog script.**
  Dropped: the issue requires the title to be built from `ui.navColophon` and
  `ui.colophonGloss`, so that the two cannot drift.

## Platform impact

- No migration, no schema change, no new dependency, no new tool. The bundle
  size of the Worker catalog grows by a few hundred bytes of text. If
  `test/mcp-catalog-bytes.test.ts` carries a budget, it should still hold. If
  it does not, that is a finding for the reviewer, not a reason to cut copy.
- Backward compatibility: MCP response shapes are unchanged. Only string
  values change. Clients that cached the old Telegram URL get the new one on
  the next call.
- Deployment follows the usual release path (release-please, then
  mctl-gitops `release-deploy`, then the Worker workflow). There is no manual
  step.
- Risk: the dist gate `scripts/check-dist.mjs` pins the `sameAs` list.
  Mitigation: it is updated in the same commit as `seo.ts`, and
  `test/check-dist.test.ts` follows.
- Risk: the one-in-progress journal rule. Mitigation: confirm that no other
  entry is `in_progress` before adding this one (see Open questions in
  requirements.md).
- Risk: the lockfile is not touched, because no dependency changes.
