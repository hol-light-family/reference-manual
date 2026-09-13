# HOL Light reference manual

Sources and built output for the HOL Light reference manual, published at

- <https://hol-light.github.io/references/HTML/index.html>
- <https://hol-light.github.io/references/reference.pdf>

This repository is private. Only `HTML/` and `reference.pdf` are published;
the generator scripts and `make-pdf/` stay here.

### What's here

| Path | What it is |
| --- | --- |
| `hlp2html.py` | Turns `Help/*.hlp` into the crosslinked HTML manual. Names beginning with a dot become `DOT_*.html`, since GitHub Pages does not serve dotfiles. |
| `web/` | The front page's static files, copied verbatim into `HTML/` by `hlp2html.py`. Nothing in here is generated, so edit these directly. |
| `make-pdf/` | LaTeX sources for the one-file PDF manual. |
| `build.sh` | Regenerates both `HTML/` and `reference.pdf`. |
| `HTML/`, `reference.pdf` | Built output, checked in. These are what get published. |

### The front page

`HTML/index.html` shows the entry list on the left, the entry you picked in the
middle, and a search box across the top. It is split between `web/`, which is
copied into `HTML/` untouched, and what `hlp2html.py` generates from the `.hlp`
files:

| In `HTML/` | Where it comes from |
| --- | --- |
| `index.html` | `web/index.html`, verbatim. The page's markup, and nothing else. |
| `manual.css` | `web/manual.css`, verbatim. Layout of the front page only; the entry pages are styled by `hollightref.css` alone. |
| `manual.js` | `web/manual.js`, verbatim. The list, the search and the middle pane. |
| `hollightref.css` | `web/hollightref.css`, verbatim. Shared with every entry page. |
| `entries.js` | Generated: every entry's name, page, synopsis and `SEE ALSO` names, as `window.HOL_LIGHT_ENTRIES`. |
| `all.html` | Generated: the plain list of every entry. |

### How-to

`build.sh` reads the `.hlp` files from a HOL Light checkout at `hol-light/`,
which is gitignored, so clone it first:

```
git clone --depth 1 https://github.com/jrh13/hol-light.git
./build.sh
```

It needs `python3` and a LaTeX installation. Note that it rewrites the date
in `make-pdf/title.tex` on every run, so expect that file to show up as
modified.

Then commit the rebuilt `HTML/` and `reference.pdf` and push to `main`.

### Publishing

Pushing changes to `HTML/` or `reference.pdf` on `main` triggers
`.github/workflows/publish.yml`, which copies them into `references/` of
[hol-light.github.io](https://github.com/hol-light/hol-light.github.io) and
commits. GitHub Pages rebuilds that site automatically.

The workflow authenticates with a write deploy key on the site repository,
held here as the `SITE_DEPLOY_KEY` secret. It can also be run by hand from
the Actions tab.
