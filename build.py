#!/usr/bin/env python3
"""Generate the VASER GROUP portfolio (HTML + PDF) and the company website.

Input:  src/content.json   all texts + photo captions (photo without entry → no caption)
        src/style.css      one stylesheet for site, HTML portfolio and print view
        src/photos/*.jpg   sorted by number: 0, 1.1, 1.2 ... 1.10 ... 2.1
Output: dist/portfolio/VASER_GROUP_portfolio.html   (one file, images embedded)
        dist/portfolio/VASER_GROUP_portfolio.pdf    (print view → headless Edge/Chrome)
        dist/site/index.html + img/ + VASER_GROUP_portfolio.pdf   (static site, deploy as is)

Run:    python build.py      (needs: pip install -r requirements.txt; Microsoft Edge or Chrome)
"""
import base64
import datetime
import html
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
PHOTOS = SRC / "photos"
VIDEOS = SRC / "videos"
IDENTITY = SRC / "identity"
OUT = ROOT / "dist" / "portfolio"
SITE = ROOT / "dist" / "site"
C = json.loads((SRC / "content.json").read_text(encoding="utf-8"))
CSS = (SRC / "style.css").read_text(encoding="utf-8")
MAX_PX, JPEG_Q = 1100, 74   # keeps the PDF/HTML small enough for e-mail
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "msedge", "google-chrome", "chromium", "chrome",
]


# ---------------------------------------------------------------- photos
def natural_key(p: Path):
    return [int(x) if x.isdigit() else x for x in p.stem.split(".")]


def load_photos():
    photos = []
    for p in sorted(PHOTOS.glob("*.jp*g"), key=natural_key):
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        native = im.size
        im.thumbnail((MAX_PX, MAX_PX))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=JPEG_Q, optimize=True, progressive=True)
        meta = C["photos"].get(p.name, {})
        photos.append({"id": p.stem, "name": p.name, "jpg": buf.getvalue(), "native": native,
                       "section": meta.get("section", ""), "caption": meta.get("caption", "")})
    return photos


def data_uri(p):
    return "data:image/jpeg;base64," + base64.b64encode(p["jpg"]).decode()


# ---------------------------------------------------------------- shared template parts
def e(s):
    return html.escape(s, quote=True)


def div(inner, cls=""):
    attr = f' class="{cls}"' if cls else ""
    return f"<div{attr}>{inner}</div>"


def page(title, body, body_class="", head=""):
    cls = f' class="{body_class}"' if body_class else ""
    return (f'<!DOCTYPE html><html lang="bg"><head><meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f'<title>{e(title)}</title>{head}<style>{CSS}</style></head><body{cls}>\n{body}\n</body></html>')


MAIN_PHONES = C["phones"][0]["numbers"]   # first group = specialists; shown on cover, footer, call button


def tel(number):
    return "+359" + "".join(ch for ch in number if ch.isdigit())[1:]


def phone_group(g):
    links = " · ".join(f'<a href="tel:{tel(n)}">{e(n)}</a>' for n in g["numbers"])
    return f'{e(g["label"])}: {links}'


def facebook_link():
    url = C["facebook"]
    text = url.split("://", 1)[-1].removeprefix("www.").rstrip("/")
    return f'<a href="{e(url)}" target="_blank" rel="noopener">{e(text)}</a>'


# inline SVG icons (24×24, stroke = currentColor; "fb" is filled)
ICONS = {
    "phone": '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 '
             '2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 '
             '2.1-.4c.9.3 1.9.6 2.8.7a2 2 0 0 1 1.7 2z"/>',
    "mail": '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 6-10 7L2 6"/>',
    "pin": '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0z"/><circle cx="12" cy="10" r="3"/>',
    "fb": '<path d="M14 8V6.5c0-.8.2-1.5 1.5-1.5H17V2h-2.6C11.5 2 10.6 3.9 10.6 6.2V8H8v3h2.6v11H14V11h2.6l.5-3z"/>',
}


def icon(name):
    cls = "ic fill" if name == "fb" else "ic"
    return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true">{ICONS[name]}</svg>'


def contact_lines():
    """Phones, e-mail, address, Facebook — one HTML line each with an icon (empty fields are skipped)."""
    lines = [icon("phone") + phone_group(g) for g in C["phones"]]
    if C["email"]:
        lines.append(icon("mail") + f'<a href="mailto:{e(C["email"])}">{e(C["email"])}</a>')
    addr = C["address"] or C["city"]
    maps = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(addr)
    lines.append(icon("pin") + f'<a href="{e(maps)}" target="_blank" rel="noopener">{e(addr)}</a>')
    if C["facebook"]:
        lines.append(icon("fb") + facebook_link())
    return lines


def cards_html(items, cls="cards"):
    return div("".join(div(f'<h3>{e(x["title"])}</h3><p>{e(x["text"])}</p>', "card") for x in items), cls)


def facts_html():
    return div("".join(div(f'<b>{e(x["number"])}</b><span>{e(x["text"])}</span>', "fact") for x in C["facts"]), "facts")


def equipment_html():
    return '<ul class="ticks">' + "".join(f"<li>{e(x)}</li>" for x in C["equipment"]) + "</ul>"


def caption_html(p):
    if not (p["section"] or p["caption"]):
        return ""
    small = f'<small>{e(p["section"])}</small>' if p["section"] else ""
    return f"<figcaption>{small}{e(p['caption'])}</figcaption>"


def img_html(p, src, cls=""):
    # never show a small photo larger than its native pixel size (1 CSS px = 0.75 pt ≈ 96 dpi)
    w, h = p["native"]
    c = f' class="{cls}"' if cls else ""
    return f'<img{c} src="{src}" alt="{e(p["caption"])}" style="max-width:min(100%,{w}px);max-height:min(100%,{h}px)">'


# ---------------------------------------------------------------- screen (site + HTML portfolio)
def gallery_html(photos, src):
    figs = "".join(f'<figure><a href="#"><img src="{src(p)}" alt="{e(p["caption"])}" loading="lazy"></a>'
                   f'{caption_html(p)}</figure>' for p in photos)
    # one shared lightbox, so each image is embedded only once
    return (div(figs, "gallery")
            + '<div class="box" id="lb" onclick="this.style.display=\'none\'"><div><img id="lbi" alt=""><p id="lbc"></p></div></div>'
            "<script>document.querySelectorAll('.gallery a').forEach(a=>a.onclick=ev=>{ev.preventDefault();"
            "const i=a.querySelector('img');lbi.src=i.src;lbc.textContent=i.alt;lb.style.display='flex'})</script>")


def footer_html(logo_src):
    """Site-style footer: brand column, phones, other contacts; copyright bar."""
    brand = (f'<img class="flogo" src="{logo_src}" alt="">'
             f'<div class="big">{e(C["name"])}</div><p>{e(C["cta"])}</p>')
    phones = "<h4>Телефони</h4>" + "".join(
        div(e(g["label"]), "flabel") + "".join(div(f'<a href="tel:{tel(n)}">{e(n)}</a>') for n in g["numbers"])
        for g in C["phones"])
    other = "<h4>Контакти</h4>" + "".join(div(x) for x in contact_lines()[len(C["phones"]):])
    year = datetime.date.today().year
    return (f'<footer id="kontakt"><div class="wrap"><div class="fcols">{div(brand)}{div(phones)}{div(other)}</div>'
            f'<div class="fbottom">© {year} {e(C["name"])}</div></div></footer>')


def body_sections(gallery, logo_src, gallery_title="Изпълнени обекти", extra=""):
    return f"""
<section id="uslugi"><div class="wrap"><h2>Услуги</h2>{cards_html(C["services"])}</div></section>
<section id="opit" class="grey"><div class="wrap"><h2>Опит и възможности</h2>{facts_html()}{equipment_html()}</div></section>
<section id="usloviya"><div class="wrap"><h2>Гъвкави условия</h2>{cards_html(C["models"])}</div></section>
<section id="obekti" class="grey"><div class="wrap"><h2>{gallery_title}</h2>{gallery}</div></section>{extra}
{footer_html(logo_src)}"""


def videos_html(videos):
    figs = "".join(
        f'<figure><video controls preload="none" playsinline poster="video/{e(v["poster"])}" '
        f'src="video/{e(v["file"])}"></video><figcaption>{e(v["caption"])}</figcaption></figure>' for v in videos)
    return f'<section id="video"><div class="wrap"><h2>Видео от обект</h2><div class="videos">{figs}</div></div></section>'


def split_team(photos):
    team = next((p for p in photos if p["id"] == "0"), None)
    return team, [p for p in photos if p is not team]


def build_portfolio_html(photos):
    team, work = split_team(photos)
    hero_img = f'<img class="team" src="{data_uri(team)}" alt="Екипът">' if team else ""
    body = f"""<header class="cover"><div class="wrap"><div><h1>{e(C["name"])}</h1><div class="tag">{e(C["tagline"])}</div>
<p>{e(C["about"])}</p><p><b>{"<br>".join(contact_lines())}</b></p></div>{hero_img}</div></header>
{body_sections(gallery_html(work, data_uri), "data:image/png;base64," + base64.b64encode(logo_png("logo-white.png", 112)[0]).decode())}"""
    return page(f'{C["name"]} — портфолио', body)


def logo_png(name, px):
    """Logo trimmed to its visible part (the source has a wide transparent margin), px high (2x the shown size)."""
    im = Image.open(IDENTITY / name).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    im = im.resize((round(im.width * px / im.height), px), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue(), im.size


def save_logo(name, path, px):
    png, size = logo_png(name, px)
    path.write_bytes(png)
    return size


def highlight(text, phrases):
    """Escaped text with each phrase wrapped in <span class="hl">."""
    out = e(text)
    for ph in phrases:
        out = out.replace(e(ph), f'<span class="hl">{e(ph)}</span>', 1)
    return out


def build_site(photos, pdf_name):
    img = SITE / "img"
    img.mkdir(parents=True, exist_ok=True)
    lw, lh = save_logo("logo.png", img / "logo.png", 80)          # nav: 40 px
    hw, hh = save_logo("logo-white.png", img / "logo-white.png", 560)   # hero: 280 px
    for p in photos:
        (img / p["name"]).write_bytes(p["jpg"])
    by_id = {p["id"]: p for p in photos}
    gal = [by_id[i] for i in C["site"]["gallery"] if i in by_id]
    hero = by_id.get(C["site"]["hero"])
    gallery = gallery_html(gal, lambda p: "img/" + p["name"]) + \
        f'<p style="margin-top:20px"><a class="link" href="{pdf_name}">Цялото портфолио (PDF) →</a></p>'
    hero_style = (f' style="--hero-img:url(img/{hero["name"]})"'
                  if hero else "")
    videos = C["site"].get("videos", [])
    if videos:
        (SITE / "video").mkdir(exist_ok=True)
        for v in videos:
            for f in (v["file"], v["poster"]):
                shutil.copy(VIDEOS / f, SITE / "video" / f)
    video_link = '<a href="#video">Видео</a>' if videos else ""
    desc = e(C["about"])
    head = (f'\n<meta name="description" content="{desc}">\n'
            f'<meta property="og:title" content="{e(C["name"])}"><meta property="og:description" content="{desc}">\n'
            + (f'<meta property="og:image" content="img/{hero["name"]}">\n' if hero else ""))
    body = f"""<nav><div class="wrap"><b><img class="logo" src="img/logo.png" alt="" width="{lw // 2}" height="{lh // 2}">ВАСЕР <span>ГРУП</span></b><div class="links">
<a href="#uslugi">Услуги</a><a href="#opit">Опит</a><a href="#obekti">Обекти</a>{video_link}<a href="#kontakt">Контакт</a></div></div></nav>
<header class="hero"{hero_style}><div class="wrap"><div><h1>{highlight(C["tagline"], C["site"].get("hero_highlight", []))}</h1><p>{desc}</p>
<a class="btn" href="tel:{tel(MAIN_PHONES[0])}">{icon("phone")}Обадете се: {e(MAIN_PHONES[0])}</a></div>
<img class="hero-logo" src="img/logo-white.png" alt="{e(C["name"])}" width="{hw // 2}" height="{hh // 2}"></div></header>
{body_sections(gallery, "img/logo-white.png", "От нашите обекти", videos_html(videos) if videos else "")}"""
    return page(f'{C["name"]} — {C["tagline"]}', body, head=head)


# ---------------------------------------------------------------- print view → PDF
def build_print_html(photos):
    team, work = split_team(photos)
    pages = []

    def add(inner, cls="", footer=True):
        n = len(pages) + 1
        parts = [C["name"], *MAIN_PHONES] + ([C["email"]] if C["email"] else [])
        foot = ('<div class="foot"><div>' + "".join(f"<span>{e(x)}</span>" for x in parts)
                + f'</div><div>{n}</div></div>') if footer else ""
        pages.append(f'<div class="page {cls}">{inner}{foot}</div>')

    team_html = ""
    if team:
        team_html = f'<div class="team center">{img_html(team, data_uri(team))}</div>'
        if team["caption"]:
            team_html += f'<div class="cap">{e(team["caption"])}</div>'
    add(f'<div class="band"><h1>{e(C["name"])}</h1><div class="tag">{e(C["tagline"])}</div>'
        f'<div class="label">ПОРТФОЛИО</div></div>{team_html}'
        f'<div class="phone">{icon("phone")}{" &nbsp;·&nbsp; ".join(map(e, MAIN_PHONES))}'
        f' &nbsp; &nbsp;{icon("pin")}{e(C["city"])}</div>', "p-cover")
    add(f'<h2>За нас</h2><p class="about">{e(C["about"])}</p>'
        f'<h2>Услуги</h2>{cards_html(C["services"])}'
        f'<h2>Опит и възможности</h2>{facts_html()}{equipment_html()}'
        f'<h2>Гъвкави условия за сътрудничество</h2>{cards_html(C["models"], "cards dark")}')
    for i in range(0, len(work), 4):
        figs = "".join(f'<figure><div class="center">{img_html(p, data_uri(p))}</div>{caption_html(p)}</figure>'
                       for p in work[i:i + 4])
        add(f'<h2>Изпълнени обекти</h2><div class="grid2">{figs}</div>')
    phones = "".join(
        div(div(icon("phone") + e(g["label"]), "plabel")
            + "".join(div(f'<a href="tel:{tel(n)}">{e(n)}</a>', "phone") for n in g["numbers"]), "pgroup")
        for g in C["phones"])
    other = contact_lines()[len(C["phones"]):]   # e-mail, address, Facebook — with icons and links
    add(f'<div class="cta">{e(C["cta"])}</div><div class="big">{e(C["name"])}</div>{phones}'
        f'<div class="rest">' + "".join(f'<div class="small">{x}</div>' for x in other) + '</div>',
        "end center", footer=False)
    return page(f'{C["name"]} — портфолио', "\n".join(pages), "doc")


def find_browser():
    for b in BROWSERS:
        if Path(b).is_file() or shutil.which(b):
            return shutil.which(b) or b
    raise SystemExit("Няма Microsoft Edge или Chrome за печат на PDF.")


def wait_for_file(path, timeout=60):
    """msedge.exe can exit before the headless browser has written the file: wait until its size stops changing."""
    size, deadline = -1, time.monotonic() + timeout
    while time.monotonic() < deadline:
        new = path.stat().st_size if path.exists() else -1
        if new > 0 and new == size:
            return True
        size = new
        time.sleep(0.5)
    return False


def print_pdf(doc_html, pdf):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "print.html"
        src.write_text(doc_html, encoding="utf-8")
        out = Path(tmp) / "out.pdf"
        subprocess.run([find_browser(), "--headless", "--disable-gpu", "--no-first-run",
                        "--no-default-browser-check", f"--user-data-dir={Path(tmp) / 'profile'}",
                        "--no-pdf-header-footer", "--print-to-pdf-no-header",
                        f"--print-to-pdf={out}", src.as_uri()],
                       check=True, capture_output=True, timeout=180)
        if not wait_for_file(out):
            raise SystemExit("Браузърът не създаде PDF.")
        shutil.move(out, pdf)


# ---------------------------------------------------------------- main
def main():
    sys.stdout.reconfigure(encoding="utf-8")
    photos = load_photos()
    OUT.mkdir(parents=True, exist_ok=True)
    SITE.mkdir(parents=True, exist_ok=True)
    pdf = OUT / "VASER_GROUP_portfolio.pdf"
    print_pdf(build_print_html(photos), pdf)
    (OUT / "VASER_GROUP_portfolio.html").write_text(build_portfolio_html(photos), encoding="utf-8")
    shutil.copy(pdf, SITE / pdf.name)
    (SITE / "index.html").write_text(build_site(photos, pdf.name), encoding="utf-8")
    missing = [p["name"] for p in photos if not p["caption"]]
    print(f"{len(photos)} снимки. Без надпис: {', '.join(missing) or 'няма'}")
    for f in (pdf, OUT / "VASER_GROUP_portfolio.html", SITE / "index.html"):
        print(f"{f.relative_to(ROOT)}  {f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
