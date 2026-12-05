# Wiki Loves Folklore Bangladesh website

The website of Wiki Loves Folklore Bangladesh, organised by Project Korikath with the support of Korikath Knowledge. Built to the [WLF Bangladesh brand guidelines](https://commons.wikimedia.org/wiki/File:Wiki_Loves_Folklore_Bangladesh_Brand_Guidelines.pdf). Served at https://wlfbd.korikath.org.

All content is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Photos are loaded from Wikimedia Commons and credited to their authors.

## How it works

Pages are written in Markdown in `content/` and turned into plain HTML by one Python script. The output is static HTML and CSS, ready for GitHub Pages (served from the repository root). One small script, `assets/js/slider.js`, adds buttons and autoplay to the winners slider; without it the slider still scrolls sideways.

| Path | What it holds |
|---|---|
| `content/` | The page text, one Markdown file per page. Conventions are in `content/README.md`. |
| `content/editions/` | One page per edition. A page with `year:` in its front matter appears in the edition cards. |
| `templates/base.html` | The shared page: head, header, footer and licence notice. |
| `assets/css/site.css` | Brand tokens (colour, type) and every component style. |
| `assets/img/` | WLF Bangladesh logos and the mandala pattern (taken from the official banner). |
| `data/world.yml` | International and regional prizes won from Bangladesh, and each year's country and entry counts. |
| `data/gallery.yml` | Featured pictures and quality images from the Bangladesh editions, shown on the home and gallery pages. |
| `tools/build.py` | Builds the site. |
| `index.html`, `winners/`, `gallery/`, `participate/`, `editions/`, `licence/`, `sitemap.xml`, `robots.txt` | Built output. Don't edit these by hand. |

## Brand

- Colours: light `#F4F4F4` and green `#339966` (primary); red `#C6182D` and navy `#001A49` (secondary); coral, grey, yellow and blue (tertiary).
- Type: headings in Bebas Neue (the brand's fallback for Sacco, which isn't a web font), body in Roboto.
- Pattern: the faint mandala behind heroes and dark bands.
- Logo: only on light backgrounds (the header and the light footer); the 2026 year mark is the favicon, as the brand book asks for small sizes.
- Photos: decorative photos are black and white with a solid colour shadow behind them, as in the brand book, and turn to colour on hover. Prize winners, featured pictures and quality images are shown in full colour, because they are the entries themselves.
- Only the brand palette is used; medals use yellow, grey and coral.

## Build

Needs Python 3 with PyYAML.

```
python tools/build.py
```

After changing `assets/css/site.css`, raise `ASSET_VERSION` in `tools/build.py` so browsers fetch the new file.

## Preview locally

```
python -m http.server 8091
```

Then open http://localhost:8091.

## Publishing

GitHub Pages serves the `main` branch at https://wlfbd.korikath.org (set by `CNAME`). It needs a `wlfbd` CNAME record pointing to `mrb-rafi.github.io.` on the korikath.org DNS.
