# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this repository is

The source of a personal website and CV: a small static site in plain HTML, CSS and JavaScript. The repository is **public**. The server that hosts the site, and its configuration, live elsewhere (in a separate private repository) and are intentionally not described here; the one exception is the homelab page (rule 1).

## Rules that always apply

1. **This repository is public.** Never commit secrets (tokens, keys, `.env` files), private data (phone number, home address, date of birth, student or ID numbers) or internal network details (IP addresses, hostnames, server configuration). Anything committed stays in the git history, even after it is deleted. If in doubt, ask first.
   - **Exception, agreed on 2026-12-27 and extended on 2026-12-28:** the homelab page, its rows on the projects pages and its teasers on the home pages may describe the server in general terms: the hardware, the names of the software (Proxmox VE, Ubuntu Server, Docker, Caddy, Tailscale, Cloudflare Tunnel), what runs on it, how the live data gets to the site, that the site is public through a Cloudflare Tunnel, from a virtual machine of its own that is kept apart from the rest and without open ports on the router, that the server is managed only through Tailscale or the home network, and what is not built yet. Nothing beyond that: no IP addresses, hostnames, user names, port or version numbers, configuration files or the name of the private repository, and so no GitHub link either. This applies to the rest of this repository too, including commit messages and pull requests. The site's own public address (`wiebemermans.be`) and the contact address on the home pages are public, so they may be used.
2. **No dependencies without asking.** No frameworks, bundlers, package managers, CDN scripts or web fonts. Third-party requests expose visitors' IP addresses; prefer self-hosted files. Ask before adding anything.
3. **Only `public/` is served.** Everything visitors should reach lives in `public/`; docs, config and notes live outside it.
4. **Plan first.** For anything beyond a small fix, describe the plan and wait for agreement before implementing it, with a compact explanation as you go.
5. **Commits and pushing.** Commit per logical change with a clear English message. Never push unless asked.

## Subagents

Subagents may be used whenever they help, without asking first. The main session acts as the orchestrator and normally runs on Opus. Give subagents a smaller model: Haiku for simple lookups and mechanical work, Sonnet for anything that needs judgement (reviews, research, larger edits).

## Commands

| Task | Command |
| --- | --- |
| Preview | `python -m http.server 8000 --directory public`, then open http://localhost:8000 |
| Check the site | `python3 scripts/check_site.py` |
| Test the check | `python3 -m unittest discover scripts` |

There is no build. The check covers links, anchors and icons, both languages, the version numbers, the header and footer, the absolute addresses in the `<head>` and the sitemap, basic HTML, and data files and private addresses in Git; GitHub Actions runs it and its tests on pushes to `main` and on pull requests. It does not open a browser, so after a change also check by hand that the page loads without console errors, looks right at roughly 375, 768 and 1280 px wide in light and dark mode, and can be used with the keyboard only.

## Structure

- `public/index.html` is the English home page and `public/nl/index.html` the Dutch one; `public/projects/index.html` and `public/nl/projects/index.html` are the projects pages (the home page shows only a few teasers that link there). A project with more to show gets its own page under it, in both languages: `public/projects/f1-predictor/index.html`, `public/projects/wrc-predictor/index.html`, `public/projects/oxward/index.html` and `public/projects/homelab/index.html`, with their Dutch versions under `public/nl/projects/`. Oxward also has its privacy policy and terms on a page one level deeper, `public/projects/oxward/legal/index.html`, again in both languages. All pages use `public/css/style.css`, which holds all styles (except `public/404.html`, see URLs below). `public/js/main.js` holds all scripts and `public/assets/` the static files.
- There is no build step, so the header (with the nav) and the footer are copied into every page. A change to one of them must be made on all fourteen pages. On the projects pages the nav links point back to the home sections (`../#skills`) and the current page's link has `aria-current="page"`; on a project's own page the Projects link has `aria-current="true"`.
- `public/assets/icons.svg` is an icon sprite (one `<symbol>` per icon, used with `<use href="assets/icons.svg#name">`, `../assets/...` from `nl/` and `projects/`, `../../assets/...` from `nl/projects/` and a project's page under `projects/`, `../../../assets/...` from a project's page under `nl/projects/`, and one `../` more on the Oxward legal pages). Brand logos come from Simple Icons (CC0): copy the `<path>` of the 24x24 SVG into a new symbol. If there is no logo (as for XGBoost), draw a neutral icon in the style of the generic ones at the end of the file. Remove a symbol that nothing uses any more. SVG files are XML, so a comment in them must not contain two hyphens in a row.
- The links to `style.css` and `main.js` end in a version number (such as `?v=4`), so browsers don't keep using an old copy from their cache. After changing one of these files, raise the number on all fourteen pages.
- Every page except `public/404.html` has absolute URLs in its `<head>`: a canonical link and `og:url` (the page itself) and the `hreflang` links (`en`, `nl` and `x-default`, which is the English page), and `og:image`, the image that a shared link shows (`public/assets/share.png`, the same one on every page, with its size, its `alt` text and `twitter:card` next to it). `public/sitemap.xml` lists the same fourteen pages and `public/robots.txt` points to it. A new page needs all of these too; the site check covers the URLs and the sitemap, not `robots.txt`.
- `scripts/check_site.py` is the site check and `scripts/test_check_site.py` its tests (standard library only).
- `scripts/share-image.html` is the source of `public/assets/share.png`. The commands that render it are in the comment at its top; Playwright is only needed for that and is not a dependency of the site.
- `docs/PLAN.md` has the open decisions, the to-do list and the content checklist. `docs/` is git-ignored on purpose, so the file exists only locally and can be missing in a clone.

## Conventions

- **Language:** code, comments, commit messages and docs in English. The visible site text is bilingual: English at the root (`public/index.html`, `lang="en"`), Dutch under `public/nl/` (`lang="nl"`). Keep both versions in step: a content change in one needs the same change in the other. Each page links to its counterpart (with `hreflang`); there is no automatic language redirect.
- **HTML:** semantic elements and landmarks, exactly one `h1`, headings in order, `alt` text on images, `lang` on `<html>`.
- **CSS:** mobile-first; colours and spacing as custom properties in `:root`; support `prefers-color-scheme` and `prefers-reduced-motion`; keep text contrast readable.
- **JavaScript:** plain JS without globals (an IIFE or a module). The page must stay readable without JavaScript, except for widgets that only exist to show live data.
- **Content-Security-Policy:** the public server sends one that only allows the site's own files, so the browser blocks everything else: no scripts, styles or event handlers in the HTML itself (`<script>` with code, `<style>`, `style=""`, `onclick=""`) and no external files. The one exception is the styles in `public/404.html`. The local preview doesn't send this policy.
- **URLs:** relative URLs for the site's own files (`css/style.css`, not `/css/style.css`), so the site also works under a sub-path such as a GitHub Pages project page. There are three exceptions: the live data under `/data/` (below); `public/404.html`, which the server shows at any missing path, so it links home with `/` and `/nl/` and keeps its styles inline; and the URLs for search engines and link previews (in the `<head>`, `sitemap.xml` and `robots.txt`), which must be absolute and start with `https://wiebemermans.be/`.
- **Files:** lowercase names with hyphens, UTF-8, LF line endings (`.editorconfig` and `.gitattributes` enforce this).

## Live data

The F1-Predictor page shows live data (the latest prediction, the Elo ranking and all scored races), served by the server under `/data/f1/`. The WRC-Predictor page shows the latest prediction and all scored rallies from `/data/wrc/`: `predictions/latest.json` and `prediction_history.json` (contract: WRC-Predictor's `docs/usage.md`). Before the first prediction there is no `latest.json` and the history has no events; that is the normal state, and the page then says there is no prediction yet. `public/data/` is git-ignored on purpose: never commit data files. Read section 3 of `docs/PLAN.md` before working on the widgets: it has the data contract, local setup and how the F1 blocks work.

The rest of the F1-Predictor page is written by hand from that repository's `docs/model.md` and `docs/history/`: the test results, the shares in "What the model looks at" and the entries of "How the model evolved". When the model changes, update them on both language versions; the test result is also in the F1 row of both projects pages.

On the WRC-Predictor page, all of "How it works" is written by hand from that repository's `docs/` (`model.md`, `mode_b.md`, `evaluation.md`, `features.md` and `automation.md`), on both language versions; the test result is also in the WRC row of both projects pages. When the trained model goes live, the texts about the simple rules must change: in "How it works" and in the `data-msg-rule*` attributes.

The Oxward page has no live data. All of it is written by hand from that repository's `README.md` and `docs/` (`ROADMAP.md`, `architecture.md`, `measurements.md`, `resize-spike.md` and `recording.md`), on both language versions. When they change there, update the memory numbers and their test dates (the table, the Porofessor comparison, the renderer comparison and the resize spike), the status section (what works and what is not built yet) and the legal notice. The idle memory use and the number of tests are also in the Oxward row of both projects pages. The status section also says that Oxward is only for the maker's own use, with their own key, because a personal key from Riot allows no public use; change that when others start using it.

`public/riot.txt` is for Riot's site verification, which asks for it at the root of the domain. The site was verified for Oxward's personal key on 2026-12-31 and the file was removed, as Riot asks. If Riot asks for a new verification, for example for a production key, add it again. It may hold only the code from Riot's developer portal, without a newline at the end (`.editorconfig` has an exception for it). That code is public, unlike a Riot API key (`RGAPI-...`), which never belongs in this repository.

The Oxward legal pages (privacy policy and terms) promise how the app handles data, so every statement on them must be true for its code. Change both language versions, and the date at the top, when Oxward stores, sends or logs something new, gets a server, an account, an installer, an updater or a licence, or can be downloaded. The "Legal" block on both Oxward pages says there is no download yet; that changes then too.

The homelab page has no live data of its own. It is written by hand, on both language versions, and follows the exception to rule 1. When the server changes, update the page, the homelab row of both projects pages and the teaser on both home pages. In particular, the texts that say there are no tested backups yet ("Status" on the page, the result line in the row) must change once there are.
