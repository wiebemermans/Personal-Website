# Personal-Website

My personal website and CV, built with plain HTML, CSS and JavaScript: no framework and no build step.

The site is bilingual: English at the root and Dutch under `nl/`.

**Status:** work in progress. Some sections still have placeholder content (marked `TODO`).

## Preview locally

You need a modern browser and Python 3 (used only as a small static file server).

```bash
git clone https://github.com/wiebemermans/Personal-Website.git
cd Personal-Website
python -m http.server 8000 --directory public
```

Open <http://localhost:8000>. On Windows, use `py` instead of `python` if the command is not found.

Use the server rather than double-clicking `index.html`: some browser features, such as `fetch()`, do not work on `file://` URLs.

## Project structure

```text
Personal-Website/
├── public/            the website; the only folder that is ever served
│   ├── index.html     English home page
│   ├── projects/      English projects page
│   ├── nl/            Dutch home page and nl/projects/
│   ├── css/style.css
│   ├── js/main.js
│   └── assets/        icons, images and other static files
├── docs/
│   └── PLAN.md        decisions, to-do list and content checklist
├── CLAUDE.md          context and rules for Claude Code
├── LICENSE
└── README.md
```

## Hosting

The site is fully static, so any static host can serve it: point the web root at `public/` and nothing else. Do not serve the repository root, or `.git/` would be reachable. Updating the live site means pulling the latest commit; there is nothing to build.

## Conventions

- Plain HTML, CSS and JavaScript; ask before adding any dependency.
- Relative URLs for the site's own files, so the site also works under a sub-path.
- Code, comments, commit messages and docs are in English.
- The repository is public: never commit secrets or private details. See `CLAUDE.md` for the full rules.

## Licence

The code (HTML, CSS and JavaScript) is released under the [MIT License](LICENSE). The written content of the site, such as the CV and project descriptions, and any images are not: all rights reserved.

The brand logos in `public/assets/icons.svg` come from [Simple Icons](https://simpleicons.org) (CC0 1.0); the brands themselves remain trademarks of their owners.
