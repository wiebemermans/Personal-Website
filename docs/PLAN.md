# Plan

Working document for the website: open decisions, the to-do list and a content checklist. Update it as things get decided. Server and infrastructure details are intentionally not tracked here.

## 1. Decisions

Decided on 2026-12-21:

- [x] **Language of the site:** both. English at the root (`public/index.html`), Dutch under `public/nl/index.html`, with a plain link to switch on every page (no JavaScript, no automatic redirect). Code and docs stay English.
- [x] **Name and photo:** full name, no photo.
- [x] **Contact method:** a link to the GitHub profile and a public email alias (not the main inbox). The alias still has to be chosen; no LinkedIn for now.
- [x] **Licence:** MIT for the code; the written content (CV text) stays all rights reserved. Done: see `LICENSE`.
- [x] **Analytics:** none.
- [x] **GitHub account:** the repository lives on `wiebemermans`. Commits are authored as `WiebeM-2468137`, on purpose.
- [x] **Design:** minimal, with a cream background, warm dark text, a terracotta accent and serif headings from the system fonts. From 768 px wide, a CV-style grid: section headings in a left column, content on the right. Favicon: the initials "WM". The user has shared a few sites they like; the links are kept outside this repository.

Still open:

- [ ] **Domain name:** none yet. It is needed for a normal web address and for HTTPS on the own server.
- [ ] **Email address:** waits for the domain, by choice, so only one address is ever published (a separate mailbox or an alias service would work without a domain). Plan: an address such as `contact@<domain>` that forwards to the normal inbox (free through most registrars or Cloudflare Email Routing). Until then, the contact section shows only GitHub.

## 2. Build the site

### Step 1: a simple page (current state)

- [x] Starter page in `public/`: `index.html`, `css/style.css`, `js/main.js` and `assets/favicon.svg`
- [ ] Preview it locally (see `README.md`)
- [x] Name, licence, Dutch page (`nl/`) and a minimal cream design
- [ ] Replace the remaining placeholders: search both pages for `TODO`
- [ ] Check it on a phone: with the preview server running, open `http://<laptop-ip>:8000` on a phone on the same Wi-Fi (find the laptop's IP with `ipconfig`). Allow Python for private networks only in the Windows firewall prompt, and stop the server afterwards.

### Step 2: the CV content

Suggested sections; add, remove or reorder freely:

- [x] **About:** a short intro (machine learning and the hardware side of computing). A personal side (hobbies) may get its own place later
- [ ] **Projects:** none on the site yet. Coming soon, in this order: F1-Predictor (the main project), WRC-Predictor and Oxward. Per project: what it does, the stack, the result, a link to the repository and maybe a screenshot
- [x] **Skills:** languages and tools
- [x] **Education:** Bachelor in Computer Science, Hasselt University, 2024 – present
- [x] **Experience:** student job at Lidl (store employee), 2024 – present. Add CS-related experience when there is some
- [ ] **Contact:** GitHub link done; the email address follows once there is a domain (section 1)

Do not publish:

- Phone number, home address, date of birth, national registry number, student or ID numbers
- An email address you do not want spammed
- Photos with location data in their EXIF metadata (strip it first)
- Solutions to graded coursework (check your university's rules before showing assignment code)

### Step 3: polish

- [ ] Responsive check at roughly 375, 768 and 1280 px; light and dark mode; keyboard-only navigation
- [ ] Page title, description and Open Graph tags (the preview card when a link is shared)
- [ ] Once the domain is known: `<link rel="alternate" hreflang="...">` in both pages' `<head>` (search engines want absolute URLs there, so it is left out for now)
- [ ] A 404 page and a `robots.txt`
- [ ] Images compressed, with `alt` text
- [ ] The page is still readable with JavaScript turned off

## 3. Live data from F1-Predictor and WRC-Predictor (later)

Goal: show the latest predictions on the site. Build this after the basic site works.

- **Source:** the `output/` folders of the two repositories. F1: `predictions/latest.json`, `prediction_history.json` and `model_comparison.json`. WRC: `predictions/*.json` and `prediction_history.json`. Every file has a `schema_version` (currently 1); the contract is described in each repository's `docs/usage.md`.
- **How it reaches the page:** the server keeps a copy of those folders up to date and serves it from the same origin as the site, so `fetch()` needs no CORS setup. This repository contains no data.
- **Planned URLs (proposal):** `/data/f1/predictions/latest.json` and `/data/wrc/predictions/...`. The final paths are set together with the server configuration.
- **In the page:**
  - [ ] Fetch the JSON and check `schema_version`; show a friendly message if the data is missing or the version is not supported
  - [ ] Show when the data was last updated
  - [ ] Render with plain DOM code (or a `<template>`), no library
- **Local development:** copy an `output/` folder into `public/data/f1/` or `public/data/wrc/`. Both are git-ignored.

## 4. Hosting and going public

What the server needs from this repository:

- Serve `public/` as the web root, and nothing else. Serving the repository root would expose `.git/`.
- No build step: the files are served as they are.
- Updating the live site is a `git pull`.

Before the site goes public:

- [ ] Read through the whole repository once for private data, including the history (`git log -p`)
- [ ] Settle the licence question (section 1)
- [ ] Check the live site over HTTPS on a phone and a desktop browser
- [ ] Fallback: GitHub Pages can host the site if the server is down. A Pages site can only publish the repository root or `/docs` straight from a branch, so publishing `public/` needs a small GitHub Actions workflow (not set up yet). Relative URLs keep this possible.

## 5. Later: mini-projects

Give each mini-project its own folder, for example `public/projects/<name>/`, and link to it from the main page. Reuse the shared stylesheet through a relative path (`../../css/style.css`).
