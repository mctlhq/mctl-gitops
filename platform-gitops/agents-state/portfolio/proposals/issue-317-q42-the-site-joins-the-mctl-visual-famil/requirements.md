# Q42: the site joins the MCTL visual family (ink palette, shared header and type, no numbers block on home)

## Context
Issue mctlhq/portfolio#317 asks that dmitriimashkov.com adopt the look of the other public MCTL sites while remaining a personal site: ink accent instead of terracotta, the paper and dark palettes given in the issue, a full-width header with the owner's name as wordmark, Space Grotesk headings (Onest fallback for Cyrillic), and a 1160px grid. The organisation-wide numbers block is removed from the home page. It supersedes #302.

The vendored `mctl.css`, `global.css` and `prose.css` stay at 0.5.0; every new value is an override in `src/styles/site.css`. No MCTL wordmark, no Apps menu, no new client-side script, no change under `.github/`, no runtime dependency.

## User stories
- AS a visitor I WANT the site to look consistent with the other MCTL sites SO THAT it reads as part of one family.
- AS a visitor I WANT the name in the header as a link home SO THAT navigation is compact and recognisable.
- AS the owner I WANT the home page free of the org-wide numbers SO THAT it presents me, not the organisation.
- AS a reader using print, dark or light theme I WANT text and focus ring contrast to hold SO THAT the restyle does not regress accessibility.

## Acceptance criteria (EARS)
- WHEN `src/styles/site.css` or `public/og.svg` is read THE SYSTEM SHALL contain neither `#e25a3c` nor `#b83d28`, and `site.css` SHALL resolve `--accent`, `--accent-highlight` and `--focus-ring` to `#191a1c` (light) and `#f6f5f2` (dark), `--accent-fg` to `#faf9f6` / `#111316`, plus the surface tokens `--surface-bg` `#faf9f6`/`#111316`, `--surface-elevated` `#efeee9`/`#25292e`, `--surface-card` `#ffffff`/`#1a1d21`, `--surface-line` `#dfdfda`/`#35393e`, `--surface-fg` `#191a1c`/`#f6f5f2`, `--surface-fg-muted` `#555962`/`#b8bcc3`. A test covers this, including built `dist/` pages.
- WHEN any page using the base layout is rendered THE SYSTEM SHALL show in the header a link to `/` containing `Lang` of `ui.heroName` (EN `Dmitrii Mashkov`, RU `Дмитрий Машков`), followed by Work, Approach and Colophon, with no `Home` link; `ui.navHome` SHALL remain in `ui.ts`.
- WHEN the path is `/` THE SYSTEM SHALL set `aria-current="page"` on the name link.
- WHILE any viewport width applies THE SYSTEM SHALL NOT hide the three links with any rule, and `site.css` SHALL contain a `max-width: 930px` rule moving them to a second row. A test covers this.
- WHEN `/` is built THE SYSTEM SHALL contain no `<Stat`, snapshot caption or attribution line in `src/pages/index.astro` and no `class="stats"` in `dist/index.html`; numbers on `/approach/`, `/work/`, `/mcp-app/` and in the MCP server SHALL be unchanged.
- WHILE `/approach/`, project cards or `scripts/build-mcp-catalog.mjs` use a `ui` string THE SYSTEM SHALL keep it with unchanged text.
- WHEN Space Grotesk 5.3.1 (weights 300, 400, 500, normal, subsets latin and latin-ext, tarball SHA-256 pinned) is vendored THE SYSTEM SHALL serve it from this origin, ship its licence in `public/assets/fonts/LICENSES/`, and `VENDOR_FORCE_OFFLINE=1 npm run vendor` SHALL pass on the committed tree. The heading stack SHALL be `'Space Grotesk', Onest, system-ui, sans-serif`, declared as a new `--font-heading` token and used only by headings (`h1`-`h3`, `.hero-name`, Details summaries that act as headings), the header name and `.stat-value`. `--font-display` SHALL stay unchanged: in this repository it is the body font (`global.css` and `prose.css` set the document's `font-family` from it), so body text, navigation, buttons and links stay in Onest.
- WHEN `scripts/check-contrast.mjs` runs THE SYSTEM SHALL read the colours `site.css` overrides declare (not the vendored terracotta tokens) and require 4.5:1 for text pairs and 3:1 for the focus ring in dark, light and print.
- WHILE JavaScript is disabled THE SYSTEM SHALL render English with the new styles; the inline head script, the CSP and the set of `.js` files in `dist/` (only `mcp-app/host.js`) SHALL be unchanged.
- THE SYSTEM SHALL declare no `animation` or `transition` in `site.css`.
- THE SYSTEM SHALL lay out the header bar, `main` and footer on `min(1160px, 89vw)` with the header's bottom border full viewport width; header name Space Grotesk 500 1.15rem; hero eyebrow JetBrains Mono 500 0.75rem uppercase letter-spacing 0.12em; hero name weight 300 `clamp(2.4rem, 5vw, 4rem)` line-height 1.1 letter-spacing -0.06em; `h2` weight 400 `clamp(1.5rem, 2.4vw, 2rem)`; from 860px `#about`, `#capabilities`, `#contact` in two columns `1fr 2fr` with heading first; buttons radius 6px weight 600, primary filled with `--accent`, secondary outlined with `--surface-line`; links in `main` text colour with 1px underline, 2px on hover, so that colour alone never marks a link.
- THE SYSTEM SHALL render `public/og.svg` with background `#111316`, name and domain `#f6f5f2`, tagline `#b8bcc3`, from which `npm run build` renders `dist/og.png` through `scripts/render-og.mjs`. `dist/` is git-ignored, so no rendered image is committed.
- THE SYSTEM SHALL add a new ADR under `src/content/adr/` recording: palette and type follow MCTL; the site stays personal without MCTL wordmark or Apps menu; shared rules are copied into `site.css` rather than loading `ecosystem.css`. A journal entry for this cycle SHALL be added.
- THE SYSTEM SHALL keep class names `site-header`, `site-nav`, `toggle-bar`, `icon-toggle`, `site-footer`, `hero-name`, `eyebrow`, `ctas`, `cta`, default dark theme, default English, and current touch target minimums.
- WHEN `npm test`, `npm run check` and `npm run build` run THE SYSTEM SHALL pass; no file under `.github/` changes and no runtime dependency is added.

## Out of scope
- MCTL wordmark, Apps menu or any link to the MCTL product family in the header.
- `/mcp-app/view.html`, the MCP server, the resume PDF.
- Page copy, project cards, numbers on `/approach/`.
- `AGENTS.md` (owner adds Space Grotesk to its font list separately).
- Bumping vendored `@mctlhq/css` beyond 0.5.0 (#302 superseded).

## Open questions
None blocking. Interpretations taken: (1) `--accent-highlight` and `--focus-ring` are overridden in both `:root` dark default and the light theme selector; (2) the print block's `--accent` override (previously `#b83d28`) becomes `#191a1c`, which is already print-safe; (3) the `Stat` component and `snapshotDate` import stay if still used by other pages, otherwise unused imports are removed from `index.astro` only.
