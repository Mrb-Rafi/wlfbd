"""Build the Wiki Loves Folklore Bangladesh website from content/*.md.

Usage (from the repository root):
    python tools/build.py

Writes index.html, one folder per page, sitemap.xml and robots.txt at the
repository root, ready for GitHub Pages. See content/README.md for the
Markdown conventions this script understands.
"""
from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path
from urllib.parse import quote

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
TEMPLATE = ROOT / "templates" / "base.html"
SITE_URL = "https://wlfbd.korikath.org"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
COMMONS = "https://commons.wikimedia.org/wiki/"
ASSET_VERSION = "41"

NAV = [("Home", "/"), ("Winners", "/winners/"), ("Gallery", "/gallery/"), ("Take part", "/participate/"), ("Editions", "/editions/"), ("Team", "/team/")]
FOOTER_NAV = NAV + [("Licence", "/licence/")]   # the licence is linked from the footer only
STAT_RE = re.compile(r"^\*\*([~\d][^*]*)\*\*\s*(.*)$")
SHADOWS = ["green", "red", "blue", "yellow", "coral", "navy"]


# ---------- inline ----------

def inline(text: str, heading: bool = False) -> str:
    """Escape text and render links, bold, italics and (in headings) the red keyword."""
    links: list[str] = []

    def keep_link(m: re.Match) -> str:
        label, url = m.group(1), m.group(2)
        ext = url.startswith("http")
        attrs = f' href="{html.escape(url)}"' + (' rel="noopener"' if ext else "")
        links.append(f"<a{attrs}>{inline(label)}</a>")
        return f"\x00{len(links) - 1}\x00"

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", keep_link, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    if heading:
        text = re.sub(r"_(.+?)_", r'<span class="kw">\1</span>', text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: links[int(m.group(1))], text)


# ---------- blocks ----------

def parse_blocks(md: str) -> list[dict]:
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    lines = md.splitlines()
    blocks: list[dict] = []
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if m := re.match(r"^(#{1,3})\s+(.*?)(?:\s+\{\.([\w-]+)\})?$", line):
            blocks.append({"t": f"h{len(m.group(1))}", "text": m.group(2), "cls": m.group(3)})
            i += 1
        elif line.startswith("::"):
            blocks.append({"t": "directive", "name": line[2:].strip()})
            i += 1
        elif line.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(lines[i].lstrip("> ").strip())
                i += 1
            text = re.sub(r"^\*\*Callout:\*\*\s*", "", " ".join(buf))
            blocks.append({"t": "callout", "text": text})
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-*:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            blocks.append({"t": "table", "rows": [r for r in rows if any(r)]})
        elif re.match(r"^([-*]|\d+\.)\s+", line):
            ordered = bool(re.match(r"^\d+\.", line))
            items = []
            while i < len(lines) and re.match(r"^([-*]|\d+\.)\s+", lines[i]):
                items.append(re.sub(r"^([-*]|\d+\.)\s+", "", lines[i]).strip())
                i += 1
            blocks.append({"t": "olist" if ordered else "list", "items": items})
        else:
            buf = []
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#|>|\||[-*]\s|\d+\.\s|::)", lines[i]):
                buf.append(lines[i].strip())
                i += 1
            blocks.extend(split_actions(buf))
    return blocks


def split_actions(buf: list[str]) -> list[dict]:
    """Lines that are only a [[button]](url) or a [text link →](url) become actions."""
    out: list[dict] = []
    para: list[str] = []
    for ln in buf:
        badge = re.fullmatch(r"\[★\s*(.+?)\]\((\S+?)\)", ln)
        if badge:
            if para:
                out.append({"t": "p", "text": " ".join(para)})
                para = []
            out.append({"t": "badge", "text": badge.group(1), "url": badge.group(2)})
            continue
        b = re.fullmatch(r"\[\[(.+?)\]\]\((\S+?)\)", ln)
        s = re.fullmatch(r"\[(.+?)\s*→\]\((\S+?)\)", ln)
        if b or s:
            if para:
                out.append({"t": "p", "text": " ".join(para)})
                para = []
            out.append({"t": "action", "kind": "button" if b else "link", "text": (b or s).group(1), "url": (b or s).group(2)})
        else:
            para.append(ln)
    if para:
        out.append({"t": "p", "text": " ".join(para)})
    return out


# ---------- rendering ----------

def is_eyebrow(b: dict) -> bool:
    """An eyebrow is a short, lowercase, italic-only line just before a heading."""
    return b["t"] == "p" and bool(re.fullmatch(r"\*[a-z0-9][^*]*\*", b["text"]))


def slug(text: str) -> str:
    plain = re.sub(r"[_*]", "", text).lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def heading(level: int, text: str) -> str:
    anchor = f' id="{slug(text)}"' if level == 2 else ""
    return f"<h{level}{anchor}>{inline(text, heading=True)}</h{level}>"


def stat_items(pairs: list[tuple[str, str]]) -> str:
    items = "".join(f'<div class="stat"><dt>{html.escape(n)}</dt><dd>{inline(label)}</dd></div>' for n, label in pairs)
    return f'<dl class="stats">{items}</dl>'


def render_action(b: dict) -> str:
    url = html.escape(b["url"])
    ext = ' rel="noopener"' if b["url"].startswith("http") else ""
    if b["kind"] == "button":
        return f'<a class="btn" href="{url}"{ext}>{inline(b["text"])}</a>'
    return f'<a class="text-link" href="{url}"{ext}>{inline(b["text"])} <span aria-hidden="true">→</span></a>'


UPLOAD = "https://upload.wikimedia.org/wikipedia/commons/"

# Every photo placed on the site, as (file, is_winner, page). Winning entries may
# appear wherever prizes are shown; every other photo may appear only once on the
# whole site and never repeat a winner. main() checks this after building.
PLACED: list[tuple[str, bool, str]] = []
PAGE = {"url": "/"}


def place(file: str, winner: bool) -> None:
    PLACED.append((file, winner, PAGE["url"]))


def commons_img(file: str, width: int) -> str:
    """Direct URL on Wikimedia's media server: the original file (width 0) or a thumbnail."""
    name = file.replace(" ", "_")
    h = hashlib.md5(name.encode("utf-8")).hexdigest()
    path = f"{h[0]}/{h[:2]}/{quote(name)}"
    if not width:
        return UPLOAD + path
    thumb = f"{width}px-{quote(name)}" + (".jpg" if name.lower().endswith((".webm", ".ogv")) else "")
    if name.lower().endswith((".webm", ".ogv")):
        thumb = f"{width}px--{quote(name)}.jpg"
    return f"{UPLOAD}thumb/{path}/{thumb}"


def photo(item: dict, n: int, width: int = 960, winner: bool = False) -> str:
    """One photo in the brand style: black and white, with a solid colour shadow behind it."""
    file = item["file"]
    place(file, winner)
    page = COMMONS + "File:" + quote(file.replace(" ", "_"))
    title = item.get("title") or Path(file).stem
    award = f'<span class="award">{html.escape(item["award"])}</span>' if item.get("award") else ""
    return (
        f'<figure class="photo shadow-{SHADOWS[n % len(SHADOWS)]}">'
        f'<a class="photo-frame" href="{page}" rel="noopener">'
        f'<img src="{commons_img(file, width)}" alt="{html.escape(item.get("alt", title))}" loading="lazy" width="{width}" height="{width * 3 // 4}"></a>'
        f'<figcaption>{award}<span class="photo-title">{html.escape(title)}</span>'
        f'<span class="credit">Photo: {html.escape(item["author"])}, '
        f'<a href="{page}" rel="noopener">CC BY-SA 4.0</a>, via Wikimedia Commons</span></figcaption></figure>'
    )


def commons_page(file: str) -> str:
    return COMMONS + "File:" + quote(file.replace(" ", "_"))


MEDAL = {1: "gold", 2: "silver", 3: "bronze"}


def world_item(m: dict, n: int, big: bool = False) -> str:
    """A prize-winning entry: medal ribbon, photo or video, credit."""
    place(m["file"], True)
    page = commons_page(m["file"])
    medal = MEDAL.get(m.get("rank"), "honour")
    if m.get("video"):
        media = (
            f'<div class="photo-frame video-frame"><video controls preload="none" '
            f'poster="{commons_img(m["file"], 1280 if big else 960)}" src="{commons_img(m["file"], 0)}">'
            f'<a href="{page}">Watch {html.escape(m["title"])} on Commons</a></video></div>'
        )
    else:
        media = (
            f'<a class="photo-frame" href="{page}" rel="noopener"><img src="{commons_img(m["file"], 1280 if big else 960)}" '
            f'alt="{html.escape(m["title"])}" loading="lazy" width="960" height="720"></a>'
        )
    return (
        f'<figure class="photo world-item medal-{medal}{" is-big" if big else ""} shadow-{SHADOWS[n % len(SHADOWS)]}">'
        f'<p class="ribbon"><span class="ribbon-year">{m["year"]}</span>{html.escape(m["award"])}</p>{media}'
        f'<figcaption><span class="photo-title">{html.escape(m["title"])}</span>'
        f'<span class="credit">{"Video" if m.get("video") else "Photo"}: {html.escape(m["author"])}, '
        f'<a href="{page}" rel="noopener">CC BY-SA 4.0</a>, via Wikimedia Commons</span></figcaption></figure>'
    )


def world(ctx: dict, arg: str) -> str:
    data = ctx["world"]
    if arg == "spotlight":
        items = [m for m in data["media"] if m.get("featured")]
        photos = [m for m in items if not m.get("video")]
        videos = [m for m in items if m.get("video")]
        big, rest = photos[0], photos[1:]
        return (
            f'<div class="spotlight">{world_item(big, 0, big=True)}'
            f'<div class="spotlight-side">{"".join(world_item(m, k + 1) for k, m in enumerate(rest))}</div></div>'
            f'<div class="video-row">{"".join(world_item(m, k + 3) for k, m in enumerate(videos))}</div>'
        )
    if arg == "people":
        cards = "".join(
            f'<li class="honour"><span class="honour-year">{p["year"]}</span>'
            f'<strong>{html.escape(p["award"])}</strong>'
            f'<a href="{COMMONS}User:{quote(p["user"].replace(" ", "_"))}" rel="noopener">{html.escape(p["user"])}</a>'
            f'<span>{html.escape(p["detail"])}</span></li>'
            for p in data["people"]
        )
        return f'<ul class="honours">{cards}</ul>'
    if arg == "all":
        items = data["media"]
    elif arg == "others":
        items = [m for m in data["media"] if not m.get("featured")]
    elif arg == "mentions":
        return gallery([{"file": m["file"], "author": m["author"], "award": f'Honourable mention, {m["year"]}'} for m in data["mentions"]])
    else:
        titled = arg.endswith(" titled")
        year = int(arg.split()[0])
        items = [m for m in data["media"] if m["year"] == year]
        people = [p for p in data["people"] if p["year"] == year]
        if titled:
            body = f'<div class="world-grid">{"".join(world_item(m, k) for k, m in enumerate(items))}</div>'
        else:
            body = collage([sized({**m, "medal": MEDAL.get(m.get("rank"), "honour")}) for m in items], winner=True)
        if people:
            body += '<ul class="honours">' + "".join(
                f'<li class="honour"><span class="honour-year">{p["year"]}</span><strong>{html.escape(p["award"])}</strong>'
                f'<a href="{COMMONS}User:{quote(p["user"].replace(" ", "_"))}" rel="noopener">{html.escape(p["user"])}</a>'
                f'<span>{html.escape(p["detail"])}</span></li>' for p in people) + "</ul>"
        season = data["seasons"][year]
        context = (f'<p class="world-context">Against {season["entries"]:,} entries from {season["countries"]} countries. '
                   f'Bangladesh shared {season["bangladesh"]:,} of them, the 2nd most of any country.</p>')
        return (f'<h3 class="world-year">{year}</h3>{context}' if titled else "") + body
    return f'<div class="world-grid">{"".join(world_item(m, k) for k, m in enumerate(items))}</div>'


def slider(ctx: dict) -> str:
    """Every international and regional prize, one slide each, featured first."""
    data = ctx["world"]
    items = sorted(data["media"], key=lambda m: not m.get("featured"))  # stable: keeps the order in world.yml
    slides = []
    for n, m in enumerate(items):
        season = data["seasons"][m["year"]]
        place(m["file"], True)
        page = commons_page(m["file"])
        if m.get("video"):
            media = (f'<video controls preload="none" poster="{commons_img(m["file"], 1280)}" '
                     f'src="{commons_img(m["file"], 0)}"><a href="{page}">Watch on Commons</a></video>')
        else:
            media = (f'<a href="{page}" rel="noopener" tabindex="-1"><img src="{commons_img(m["file"], 1280)}" '
                     f'alt="{html.escape(m["title"])}" loading="{"eager" if n == 0 else "lazy"}" width="1280" height="853"></a>')
        slides.append(
            f'<figure class="slide medal-{MEDAL.get(m.get("rank"), "honour")}" id="prize-{n + 1}" aria-roledescription="slide" aria-label="{n + 1} of {len(items)}">'
            f'<div class="slide-media shadow-{SHADOWS[n % len(SHADOWS)]}">{media}</div>'
            f'<figcaption class="slide-info"><p class="ribbon"><span class="ribbon-year">{m["year"]}</span>{html.escape(m["award"])}</p>'
            f'<p class="slide-title">{html.escape(m["title"])}</p>'
            f'<p class="slide-context">Chosen from {season["entries"]:,} entries from {season["countries"]} countries.</p>'
            f'<p class="credit">{"Video" if m.get("video") else "Photo"}: {html.escape(m["author"])}, '
            f'<a href="{page}" rel="noopener">CC BY-SA 4.0</a>, via Wikimedia Commons</p></figcaption></figure>'
        )
    dots = "".join(f'<a href="#prize-{k + 1}" class="dot" aria-label="Prize {k + 1}"></a>' for k in range(len(items)))
    return (
        '<div class="slider" data-slider><div class="slides" tabindex="0" aria-label="International and regional prizes won from Bangladesh">'
        + "".join(slides)
        + '</div><div class="slider-nav"><button type="button" class="slider-btn" data-prev aria-label="Previous prize">←</button>'
        f'<div class="dots">{dots}</div>'
        '<button type="button" class="slider-btn" data-next aria-label="Next prize">→</button></div></div>'
    )


SIZES: dict = {}   # file -> [width, height] of prize-winning files, from data/sizes.yml
PLACE_MEDAL = {"first place": "gold", "second place": "silver", "third place": "bronze"}


def collage(items: list[dict], winner: bool = False) -> str:
    """Photos edge to edge with no gaps and no cropping, in rows of one height that fill the
    page width; each photo's width follows its shape. Credits sit in a corner of each photo,
    and prizes in a medal ribbon in the top corner. Items need file, w, h, title and author;
    award, year, medal and video are optional."""
    target = 3.4                     # sum of width/height ratios in a row: about three landscape photos
    ratios = [p["w"] / p["h"] for p in items]
    k = max(1, round(sum(ratios) / target))   # number of rows
    rows: list[list[dict]] = [[] for _ in range(k)]
    run = 0.0
    for p, r in zip(items, ratios):
        # put each photo in the row its middle falls in, so the rows come out evenly balanced
        rows[min(k - 1, int((run + r / 2) / sum(ratios) * k))].append(p)
        run += r
    rows = [row for row in rows if row]
    out = []
    for row in rows:
        total = sum(q["w"] / q["h"] for q in row)
        figs = []
        for p in row:
            place(p["file"], winner)
            page = commons_page(p["file"])
            ratio = p["w"] / p["h"]
            vw = round(100 * ratio / total)
            if p.get("video"):
                media = (f'<video controls preload="none" poster="{commons_img(p["file"], 1280)}" src="{commons_img(p["file"], 0)}">'
                         f'<a href="{page}">Watch {html.escape(p["title"])} on Commons</a></video>')
            else:
                media = (f'<a href="{page}" rel="noopener"><img src="{commons_img(p["file"], 960)}" '
                         f'srcset="{commons_img(p["file"], 500)} 500w, {commons_img(p["file"], 960)} 960w, {commons_img(p["file"], 1280)} 1280w" '
                         f'sizes="(max-width: 600px) 100vw, {vw}vw" alt="{html.escape(p["title"])}" loading="lazy" width="960" height="{round(960 / ratio)}"></a>')
            ribbon = ""
            if p.get("award"):
                year = f'<span class="ribbon-year">{p["year"]}</span>' if p.get("year") else ""
                ribbon = f'<p class="ribbon">{year}{html.escape(p["award"])}</p>'
            medal = f' medal-{p["medal"]}' if p.get("medal") else ""
            video = " is-video" if p.get("video") else ""
            figs.append(
                f'<figure class="mosaic-item{medal}{video}" style="flex-grow:{ratio:.4f};aspect-ratio:{p["w"]}/{p["h"]}">'
                f'{media}{ribbon}<figcaption><span class="photo-title">{html.escape(p["title"])}</span> '
                f'<span class="credit">{html.escape(p["author"])}{", " + str(p["year"]) if p.get("year") and not p.get("award") else ""}, '
                f'<a href="{page}" rel="noopener">CC BY-SA 4.0</a></span></figcaption></figure>'
            )
        out.append(f'<div class="mosaic-row">{"".join(figs)}</div>')
    return f'<div class="mosaic">{"".join(out)}</div>'


def sized(item: dict) -> dict:
    w, h = SIZES[item["file"]]
    return {**item, "w": w, "h": h}


def mosaic(ctx: dict, which: str) -> str:
    """Featured pictures or quality images, as a collage."""
    photos = ctx["gallery"]["photos"]
    if which == "featured":
        photos = [p for p in photos if p["featured"]]
    elif which == "quality":
        photos = [p for p in photos if not p["featured"]]
    photos = [p for p in photos if p["file"] not in ctx["winner_files"]]  # winners are shown with their prizes
    return collage(photos)


def winners_collage(items: list[dict]) -> str:
    """A national edition's winners (front matter `winners:`), as a collage with their places."""
    return collage([
        sized({**it, "title": it.get("title") or Path(it["file"]).stem,
               "medal": PLACE_MEDAL.get(str(it.get("award", "")).lower())})
        for it in items
    ], winner=True)


def gallery(items: list[dict], winner: bool = False) -> str:
    return f'<div class="gallery">{"".join(photo(it, n, winner=winner) for n, it in enumerate(items))}</div>'


# The next edition, shown as a "coming soon" card above the others.
UPCOMING = {
    "year": 2027,
    "title": "The fourth edition",
    "text": "Wiki Loves Folklore Bangladesh 2027 is coming soon. Dates, prizes and how to take part will be announced here and in the "
            "[Facebook group](https://www.facebook.com/groups/korikath/).",
    "logo": "/assets/img/logo/WLFBD27_Year_Logo.svg",
}


def upcoming_card() -> str:
    u = UPCOMING
    return (
        f'<article class="edition-card edition-soon" id="wlfbd-{u["year"]}">'
        f'<img class="soon-logo" src="{u["logo"]}" alt="Wiki Loves Folklore Bangladesh {u["year"]}" width="75" height="212">'
        f'<div><p class="soon-tag">Coming soon</p>'
        f'<p class="edition-year">{u["year"]}</p>'
        f'<h3>{html.escape(u["title"])}</h3>'
        f'<p>{inline(u["text"])}</p></div>'
        "</article>"
    )


def edition_cards(editions: list[dict], with_photos: bool = True) -> str:
    cards = [upcoming_card()] if UPCOMING else []
    for n, e in enumerate(editions):
        fm = e["fm"]
        cover = fm.get("card_photo") if with_photos else None
        if cover:
            place(cover["file"], False)
        img = (
            f'<div class="photo shadow-{SHADOWS[n % len(SHADOWS)]}"><a class="photo-frame" href="{e["url"]}" tabindex="-1">'
            f'<img src="{commons_img(cover["file"], 960)}" alt="" loading="lazy" width="640" height="480"></a></div>'
            if cover else ""
        )
        cards.append(
            f'<article class="edition-card">{img}'
            f'<p class="edition-year">{html.escape(str(fm["year"]))}</p>'
            f'<h3><a href="{e["url"]}">{html.escape(fm.get("card_title", fm["title"]))}</a></h3>'
            f'<p>{inline(fm.get("summary", ""))}</p>'
            f'<p class="edition-files"><strong>{html.escape(str(fm.get("files", "")))}</strong> files shared</p>'
            f'<a class="text-link" href="{e["url"]}">more about {fm["year"]} <span aria-hidden="true">→</span></a>'
            "</article>"
        )
    return f'<div class="edition-grid">{"".join(cards)}</div>'


TEAM_COLOURS = ["green", "red", "navy", "coral", "blue", "yellow"]


NL = "\n"


def first_sentence(text: str) -> str:
    m = re.match(r"(.{20,}?[a-z0-9)\"'][.!?])(\s|$)", text.split(NL)[0])
    return m.group(1) if m else text


def initials(name: str) -> str:
    words = [w for w in name.split() if not w.endswith(".") and w != "A.R"]
    return (words[0][0] + words[-1][0]).upper()


def team_pic(m: dict) -> str:
    """The member's 4:5 portrait, or a placeholder with their initials until one is supplied."""
    if m.get("photo"):
        base = f"/assets/img/team/{m['slug']}"
        return (f'<img src="{base}-480.jpg" srcset="{base}-480.jpg 480w, {base}-900.jpg 900w" '
                f'sizes="(max-width: 600px) 46vw, 200px" width="480" height="600" alt="" loading="lazy">')
    return f'<span class="team-placeholder">{initials(m["name"])}</span>'


def team_cards(members: list[dict]) -> str:
    """Cards for the organising team: portrait (or initials placeholder), name, role and a few volunteer titles."""
    cards = []
    for n, m in enumerate(members):
        url = f'/team/{m["slug"]}/'
        cards.append(
            f'<article class="team-card team-{TEAM_COLOURS[n % len(TEAM_COLOURS)]}">'
            f'<a class="team-pic" href="{url}" tabindex="-1" aria-hidden="true">{team_pic(m)}</a>'
            f'<div class="team-body"><h3><a href="{url}">{html.escape(m["name"])}</a></h3>'
            f'<p class="team-role">{html.escape(m["role"])} · {m["edition"]}</p>'
            + '<ul class="team-titles">' + "".join(f"<li>{html.escape(t)}</li>" for t in m.get("titles", [])) + "</ul>"
            + f'<a class="text-link" href="{url}" aria-label="Read the profile of {html.escape(m["name"])}">read profile <span aria-hidden="true">→</span></a></div>'
            "</article>"
        )
    return f'<div class="team-grid">{"".join(cards)}</div>'


def member_nav(members: list[dict], slug: str) -> str:
    """Links to the previous and next team member, wrapping round."""
    i = next(n for n, m in enumerate(members) if m["slug"] == slug)
    prev_m, next_m = members[i - 1], members[(i + 1) % len(members)]
    return (
        '<nav class="member-nav" aria-label="More of the team">'
        f'<a class="member-prev" href="/team/{prev_m["slug"]}/"><span>Previous</span>{html.escape(prev_m["name"])}</a>'
        f'<a class="member-next" href="/team/{next_m["slug"]}/"><span>Next</span>{html.escape(next_m["name"])}</a>'
        "</nav>"
    )


def member_page(m: dict, members: list[dict]) -> dict:
    """A generated page for one team member, built from data/team.yml."""
    words = m["name"].split()
    heading = " ".join(words[:-1] + [f"_{words[-1]}_"])
    md = NL.join([
        f"*{m['edition']} organising team*", "",
        f"# {heading}", "",
        m["bio"], "",
        "[[Meet the whole team]](/team/)", "",
        f"::member-nav {m['slug']}", "",
    ])
    fm = {
        "title": m["name"],
        "hero": "member",
        "portrait": m if m.get("photo") else None,
        "description": f"{m['name']}, {m['role'].lower()} of Wiki Loves Folklore Bangladesh {m['edition']}. {first_sentence(m['bio'])}",
    }
    return {"path": None, "fm": fm, "md": md, "url": f"/team/{m['slug']}/"}


def render_blocks(blocks: list[dict], ctx: dict) -> str:
    out: list[str] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        t = b["t"]
        nxt = blocks[i + 1]["t"] if i + 1 < len(blocks) else None
        if t == "p" and re.fullmatch(r"\*[^*]+\*", b["text"]):
            prev = blocks[i - 1]["t"] if i > 0 else None
            if nxt in ("h1", "h2", "h3") and prev not in ("h1", "h2", "h3") and is_eyebrow(b):
                out.append(f'<p class="eyebrow">{html.escape(b["text"].strip("*"))}</p>')
            else:
                out.append(f'<p class="note">{inline(b["text"].strip("*"))}</p>')
        elif t == "p":
            out.append(f"<p>{inline(b['text'])}</p>")
        elif t in ("h1", "h2", "h3"):
            out.append(heading(int(t[1]), b["text"]))
        elif t == "action":
            group = []
            while i < len(blocks) and blocks[i]["t"] == "action":
                group.append(render_action(blocks[i]))
                i += 1
            out.append(f'<div class="actions">{"".join(group)}</div>')
            continue
        elif t == "badge":
            out.append(f'<a class="hero-badge" href="{html.escape(b["url"])}">{inline(b["text"])}</a>')
        elif t == "callout":
            out.append(f'<p class="callout">{inline(b["text"])}</p>')
        elif t == "table":
            rows = b["rows"]
            if rows and all(len(r) == 2 and STAT_RE.match(r[0] + " ") for r in rows):
                out.append(stat_items([(STAT_RE.match(r[0]).group(1), r[1]) for r in rows]))
            else:
                head, *body = rows
                th = "".join(f'<th scope="col">{inline(c)}</th>' for c in head)
                tb = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
                out.append(f'<div class="table-wrap"><table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table></div>')
        elif t == "list":
            items = b["items"]
            if all(STAT_RE.match(it) for it in items):
                out.append(stat_items([STAT_RE.match(it).groups() for it in items]))
            else:
                out.append("<ul>" + "".join(f"<li>{inline(it)}</li>" for it in items) + "</ul>")
        elif t == "olist":
            out.append('<ol class="steps">' + "".join(f"<li>{inline(it)}</li>" for it in b["items"]) + "</ol>")
        elif t == "directive":
            name = b["name"]
            if name == "editions":
                out.append(edition_cards(ctx["editions"]))
            elif name == "editions text":
                out.append(edition_cards(ctx["editions"], with_photos=False))
            elif name == "world slider":
                out.append(slider(ctx))
            elif name.startswith("mosaic"):
                out.append(mosaic(ctx, name.split(None, 1)[1] if " " in name else "all"))
            elif name.startswith("world"):
                out.append(world(ctx, name.split(None, 1)[1] if " " in name else "all"))
            elif name.startswith("member-nav"):
                out.append(member_nav(ctx["team"], name.split()[1]))
            elif name == "team":
                out.append(team_cards(ctx["team"]))
            elif name.startswith("gallery"):
                key = name.split(None, 1)[1] if " " in name else "gallery"
                items = ctx["fm"].get(key) or []
                out.append(winners_collage(items) if key == "winners" else gallery(items))
        i += 1
    return "\n".join(out)


def render_section_body(blocks: list[dict], ctx: dict) -> str:
    """Inside a section, two or more h3 groups become a grid of cards."""
    h3s = [k for k, b in enumerate(blocks) if b["t"] == "h3"]
    if len(h3s) < 2:
        return render_blocks(blocks, ctx)
    head = render_blocks(blocks[: h3s[0]], ctx)
    cards = []
    for n, start in enumerate(h3s):
        end = h3s[n + 1] if n + 1 < len(h3s) else len(blocks)
        cards.append(f'<article class="card">{heading(3, blocks[start]["text"])}{render_blocks(blocks[start + 1:end], ctx)}</article>')
    return f'{head}<div class="card-grid">{"".join(cards)}</div>'


HERO_SECONDS = 3.5   # time each photo is on screen, crossfade included


def hero_slideshow(files: list[str], ctx: dict) -> str:
    """Hero slideshow of hand-picked colourful entries. slider.js runs it: it shows a photo only
    once that photo has fully loaded, so there is never an empty frame. Without JavaScript the
    first photo stays on screen. Each slide credits its author."""
    by_file = {p["file"]: p for p in ctx["gallery"]["photos"] + ctx["gallery"].get("more", [])}
    slides = []
    for k, f in enumerate(files):
        p = by_file[f]
        place(f, False)
        page = commons_page(f)
        src, srcset = commons_img(f, 1280), f"{commons_img(f, 1280)} 1280w, {commons_img(f, 1920)} 1920w"
        # Only the first photo loads with the page; the script fetches the others in order.
        attrs = (f'src="{src}" srcset="{srcset}" fetchpriority="high"' if k == 0
                 else f'data-src="{src}" data-srcset="{srcset}"')
        focus = ' style="object-position:50% 30%"' if p["h"] > p["w"] else ""   # tall photos: keep the faces
        slides.append(
            f'<figure class="hero-slide{" is-on" if k == 0 else ""}">'
            f'<img {attrs} sizes="100vw" alt="{html.escape(p["title"])}" width="1280" height="{round(1280 * p["h"] / p["w"])}"{focus}>'
            f'<figcaption><a href="{page}" rel="noopener">{html.escape(p["title"])}</a>'
            f'<span>{html.escape(p["author"])}, CC BY-SA 4.0</span></figcaption></figure>'
        )
    return (
        f'<div class="hero-slides" data-seconds="{HERO_SECONDS}" aria-label="Photos from Wiki Loves Folklore Bangladesh">'
        f'{"".join(slides)}</div>'
    )


PORTRAIT_SIZES = {slug: (900, 1125) for slug in ("josepha-elizabeth", "tasmim-wadud-surma", "iftekhar-hossain-iftee", "wasiul-bahar", "avik-dey-samya", "nafiz-ahmed", "ahnaf-tahmid-manan", "fahima-musharrat", "a-r-tawfique-hasan", "raida-tasnim", "maliha-tahsin", "afiya-ibnath-ayshi", "mariea-amzad-sawda")}  # all portraits: 4:5, head and shoulders


def photo_copyright(m: dict) -> str:
    """The copyright holder of a member's photo: the member, unless data/team.yml names another (photo_copyright)."""
    return m.get("photo_copyright") or m["name"]


def portrait(m: dict) -> str:
    """A team member's own photo (cropped 4:5, head and shoulders) in the site's offset-colour frame.
    These photos are NOT under CC BY-SA: they belong to their copyright holders and are used with permission."""
    slug, name = m["slug"], m["name"]
    w, h = PORTRAIT_SIZES[slug]
    base = f"/assets/img/team/{slug}"
    return (
        f'<figure class="photo portrait shadow-green"><span class="photo-frame">'
        f'<img src="{base}-900.jpg" srcset="{base}-480.jpg 480w, {base}-900.jpg 900w" sizes="(max-width: 860px) 300px, 420px" '
        f'width="{w}" height="{h}" alt="{html.escape(name)}" fetchpriority="high"></span>'
        f'<figcaption><span class="credit">Photograph © {html.escape(photo_copyright(m))}. All rights reserved. Used with permission. '
        f'<a href="/licence/#excluded-material">Not licensed under CC BY-SA 4.0</a>.</span></figcaption></figure>'
    )


def hero_art(fm: dict, ctx: dict) -> str:
    if fm.get("hero") == "home":
        return hero_slideshow(fm.get("hero_slides") or [], ctx)
    if fm.get("portrait"):
        return portrait(fm["portrait"])
    if fm.get("hero_photo"):
        return photo(fm["hero_photo"], 0)
    return ""


def fill(md: str, ctx: dict) -> str:
    """Replace {{countries 2025}}, {{entries 2025}} and {{bangladesh 2025}} with figures from data/world.yml."""
    seasons = ctx["world"]["seasons"]

    def figure(m: re.Match) -> str:
        key, year = m.group(1), int(m.group(2))
        return f"{seasons[year][key]:,}"

    return re.sub(r"\{\{(countries|entries|bangladesh|rank) (\d{4})\}\}", figure, md)


def render_page(fm: dict, md: str, ctx: dict) -> str:
    blocks = parse_blocks(fill(md, ctx))
    first_h2 = next((k for k, b in enumerate(blocks) if b["t"] == "h2"), len(blocks))
    hero_blocks, rest = blocks[:first_h2], blocks[first_h2:]
    art = hero_art(fm, ctx)
    kind = {"home": " hero-home", "member": " hero-member"}.get(fm.get("hero"), "")
    hero_text = render_blocks(hero_blocks, ctx)
    if kind == " hero-home":
        hero_text = re.sub(r'<h1>([^<]+?)\s*<span class="kw">', r'<h1><span class="h1-lead">\1</span> <span class="kw">', hero_text, count=1)
        if UPCOMING:
            hero_text = (f'<a class="soon-badge" href="/editions/#wlfbd-{UPCOMING["year"]}">'
                         f'<span>{UPCOMING["year"]} edition</span> coming soon <span aria-hidden="true">→</span></a>') + hero_text
    grid = " hero-grid" if art else ""
    parts = [
        f'<section class="hero{kind}"><div class="container{grid}">'
        f'<div class="hero-text">{hero_text}</div>'
        + (f'<div class="hero-art">{art}</div>' if art else "")
        + "</div></section>"
    ]
    sections: list[list[dict]] = []
    for b in rest:
        if b["t"] == "h2" or not sections:
            if sections and sections[-1] and is_eyebrow(sections[-1][-1]):
                sections.append([sections[-1].pop(), b])
            else:
                sections.append([b])
        else:
            sections[-1].append(b)
    for sec in sections:
        h2 = next((b for b in sec if b["t"] == "h2"), None)
        cls = f" section-{h2['cls']}" if h2 and h2.get("cls") else ""
        parts.append(f'<section class="section{cls}"><div class="container">{render_section_body(sec, ctx)}</div></section>')
    return "\n".join(parts)


# ---------- site ----------

def read(path: Path) -> tuple[dict, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, flags=re.S)
    return (yaml.safe_load(m.group(1)) or {}, m.group(2)) if m else ({}, text)


def url_for(path: Path) -> str:
    rel = path.relative_to(CONTENT).with_suffix("")
    parts = [p for p in rel.parts if p != "index"]
    return "/" + "".join(f"{p}/" for p in parts)


def out_path(url: str) -> Path:
    return ROOT / url.strip("/") / "index.html" if url != "/" else ROOT / "index.html"


def nav_html(url: str, links: list = NAV) -> str:
    items = []
    for label, href in links:
        current = url == href or (href != "/" and url.startswith(href))
        aria = ' aria-current="page"' if current else ""
        items.append(f'<li><a href="{href}"{aria}>{label}</a></li>')
    return "".join(items)


def check_repeats(winner_files: set[str]) -> None:
    """Stop the build if a non-winning photo is used twice, or repeats a winner."""
    from collections import defaultdict
    where: dict[str, list[str]] = defaultdict(list)
    for file, winner, url in PLACED:
        if not winner:
            where[file].append(url)
    problems = [f"  {f}: {', '.join(urls)}" + (" (also a winner)" if f in winner_files else "")
                for f, urls in where.items() if len(urls) > 1 or f in winner_files]
    if problems:
        raise SystemExit("Photos used more than once:\n" + "\n".join(problems))
    print(f"photos: {len(where)} non-winning photos, each used once")


def main() -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    pages = []
    for path in sorted(CONTENT.rglob("*.md")):
        if path.name == "README.md":
            continue
        fm, md = read(path)
        pages.append({"path": path, "fm": fm, "md": md, "url": url_for(path)})
    world_data = yaml.safe_load((ROOT / "data" / "world.yml").read_text(encoding="utf-8"))
    gallery_data = yaml.safe_load((ROOT / "data" / "gallery.yml").read_text(encoding="utf-8"))
    SIZES.update(yaml.safe_load((ROOT / "data" / "sizes.yml").read_text(encoding="utf-8")))
    team = yaml.safe_load((ROOT / "data" / "team.yml").read_text(encoding="utf-8"))["members"]
    pages += [member_page(m, team) for m in team]
    editions = sorted((p for p in pages if p["fm"].get("year")), key=lambda p: -int(p["fm"]["year"]))
    winner_files = {m["file"] for m in world_data["media"]} | {w["file"] for p in pages for w in p["fm"].get("winners", [])}
    for p in pages:
        fm = p["fm"]
        PAGE["url"] = p["url"]
        ctx = {"editions": editions, "fm": fm, "world": world_data, "gallery": gallery_data, "winner_files": winner_files, "team": team}
        title = fm["title"] if p["url"] == "/" else f'{fm["title"]} · Wiki Loves Folklore Bangladesh'
        page = (
            template.replace("{{title}}", html.escape(title))
            .replace("{{description}}", html.escape(fill(fm.get("description", ""), ctx)))
            .replace("{{canonical}}", SITE_URL + p["url"])
            .replace("{{licence}}", LICENCE_URL)
            .replace("{{v}}", ASSET_VERSION)
            .replace("{{footer_nav}}", nav_html(p["url"], FOOTER_NAV))
            .replace("{{nav}}", nav_html(p["url"]))
            .replace("{{body}}", render_page(fm, p["md"], ctx))
        )
        dest = out_path(p["url"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(page, encoding="utf-8", newline="\n")
        print("wrote", dest.relative_to(ROOT))
    check_repeats(winner_files)
    urls = "".join(f"<url><loc>{SITE_URL}{p['url']}</loc></url>" for p in pages)
    (ROOT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8",
    )
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    print("wrote sitemap.xml, robots.txt")


if __name__ == "__main__":
    main()
