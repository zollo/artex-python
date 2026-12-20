---
label: This site
icon: browser
order: 100
templating: false
---

# This site

The documentation is built with [Retype](https://retype.com) from the Markdown files under
`docs/`, and published to GitHub Pages by a GitHub Actions workflow.

## Files

| Path | Purpose |
| --- | --- |
| `retype.yml` | Project settings: title, links, the site address |
| `docs/` | The pages. Each folder has an `index.yml` with its label, icon and position |
| `docs/reference/resource-table.md` | Generated from `SPECS`. Do not edit by hand |
| `scripts/gen_resource_docs.py` | The generator for that page |
| `.github/workflows/docs.yml` | Builds the site, and deploys it from `main` |

## Preview locally

Retype is distributed through npm and needs Node.js.

```bash
npm install --global retypeapp
retype start        # serves the site and reloads on change
```

Or build it once, as the workflow does:

```bash
retype build --output _site
```

## Write a page

A page is a Markdown file with a little front matter:

```markdown
---
label: My page
icon: book
order: 100
---

# My page
```

- `order` sets the position in the sidebar. A higher number comes first.
- `icon` is the name of an [Octicon](https://primer.style/foundations/icons).
- Link to other pages with relative paths, such as `../library/client.md`.

Retype adds components on top of Markdown. The ones used here:

| Component | Syntax |
| --- | --- |
| Callout | A block between two `!!!` lines. `!!!warning Title` sets a style and a title |
| Tabs | `+++ Tab name` starts a tab, and a closing `+++` ends the set |
| Reference link | `[!ref](page.md)` |

Retype reads double curly braces as a template expression. A page that shows them
literally, such as one with a GitHub Actions snippet, sets `templating: false` in its front
matter.

## The resource table

`docs/reference/resource-table.md` is written by a script, so it always matches the code:

```bash
python scripts/gen_resource_docs.py           # rewrite the page
python scripts/gen_resource_docs.py --check   # fail if it is out of date
```

A test and the docs workflow both run the check, so a change to `SPECS` without a
regenerated page fails CI.

## Publishing

The workflow in `.github/workflows/docs.yml`:

1. runs on pull requests that touch the docs, and builds the site to catch errors;
2. runs on every push to `main` that touches the docs, builds the site and deploys it to
   GitHub Pages;
3. can be started by hand from the Actions tab.

It deploys with GitHub's own Pages actions, so the repository's Pages source must be set to
**GitHub Actions** (Settings, Pages, Build and deployment, Source).

The site address is set by `url` in `retype.yml`. Change it there if the site moves to a
custom domain.

### Retype licence key

Retype builds without a key for projects of up to 100 pages. If the project has a Retype
key, add it as a repository secret named `RETYPE_KEY`, and the workflow passes it to the
build.
