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
| `make-pdf/` | LaTeX sources for the one-file PDF manual. |
| `hollightref.css` | Stylesheet, copied into `HTML/` by `build.sh`. |
| `build.sh` | Regenerates both `HTML/` and `reference.pdf`. |
| `HTML/`, `reference.pdf` | Built output, checked in. These are what get published. |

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
