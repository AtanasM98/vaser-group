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
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
PHOTOS = SRC / "photos"
VIDEOS = SRC / "videos"
IDENTITY = SRC / "identity"
LOGO, LOGO_WHITE = "logo.png", "logo-white.png"   # in IDENTITY; same names under dist/site/img/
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


def watermark(im):
    """White logo in the bottom-right corner, 80 % opaque, with a faint soft shadow for light backgrounds."""
    side = min(im.size)
    lg = Image.open(IDENTITY / LOGO_WHITE).convert("RGBA")
    lg = lg.crop(lg.getchannel("A").getbbox())
    h = round(side * 0.09)
    lg = lg.resize((round(lg.width * h / lg.height), h), Image.LANCZOS)
    alpha = lg.getchannel("A").point(lambda v: v * 0.8)
    m = round(side * 0.03)
    x, y = im.width - lg.width - m, im.height - lg.height - m
    shadow = Image.new("L", im.size, 0)
    shadow.paste(alpha.point(lambda v: v * 0.5), (x, y))
    im.paste(Image.new("RGB", im.size), (0, 0), shadow.filter(ImageFilter.GaussianBlur(h * 0.08)))
    lg.putalpha(alpha)
    im.paste(lg, (x, y), lg)


def load_photos():
    photos = []
    for p in sorted(PHOTOS.glob("*.jp*g"), key=natural_key):
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        native = im.size
        im.thumbnail((MAX_PX, MAX_PX))
        watermark(im)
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


def intl(number):
    """'0878 555 620' → '+359 878 555 620' (shown on the hero call buttons)."""
    return "+359 " + number.strip().removeprefix("0")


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
    # services (content.json services[].icon) and site controls
    "drop": '<path d="M12 2.7s6 6.4 6 11a6 6 0 0 1-12 0c0-4.6 6-11 6-11z"/>',
    "flame": '<path d="M12 22a7 7 0 0 0 7-7c0-4-3-6-4-9-1 2-2 3-3.5 3.5C11 7 10 5 10 3 7 6 5 10 5 15a7 7 0 0 0 7 7z"/>',
    "building": '<rect x="4" y="3" width="16" height="18"/><path d="M9 7h1M14 7h1M9 11h1M14 11h1M9 15h1M14 15h1M10 21v-3h4v3"/>',
    "plan": '<rect x="5" y="4" width="14" height="17"/><path d="M9 4V2h6v2M9 10h6M9 14h6M9 18h4"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M5 21h14"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "play": '<path d="M8 5.5v13l11-6.5z"/>',
}
FILLED = {"fb", "play"}


def icon(name):
    cls = "ic fill" if name in FILLED else "ic"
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
            + '<div class="box" id="lb" onclick="this.classList.remove(\'on\')"><div><img id="lbi" alt=""><p id="lbc"></p></div></div>'
            "<script>document.querySelectorAll('.gallery a').forEach(a=>a.onclick=ev=>{ev.preventDefault();"
            "const i=a.querySelector('img');lbi.src=i.src;lbc.textContent=i.alt;lb.classList.add('on')})</script>")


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


# ---------------------------------------------------------------- website sections after the hero
SITE_LABELS = {"uslugi": "01 · Какво правим", "opit": "02 · В числа",
               "usloviya": "03 · Как работим заедно", "obekti": "04 · От нашите обекти"}
MORE, LESS = "Вижте още ({})", "Скрий"


def sechead(key, title, sub="", aside=""):
    sub = f'<p class="sub">{e(sub)}</p>' if sub else ""
    return f'<div class="sechead"><div><p class="eyebrow">{e(SITE_LABELS[key])}</p><h2>{e(title)}</h2>{sub}</div>{aside}</div>'


def brand_html():
    """The short name in two colours, as in the site nav: "ВАСЕР <span>ГРУП</span>"."""
    first, _, last = C["short"].rpartition(" ")
    return f'{e(first)} <span>{e(last)}</span>' if first else e(last)


def services_tiles():
    return div("".join(
        f'<div class="svc"><div class="svc-top"><span class="svc-ic">{icon(s["icon"])}</span><span class="svc-n">{i:02d}</span></div>'
        f'<h3>{e(s["title"])}</h3><p>{e(s["text"])}</p></div>' for i, s in enumerate(C["services"], 1)), "svcs")


def services_site():
    return sechead("uslugi", "Услуги", aside=f'<p class="aside">{e(C["site"]["services_intro"])}</p>') + services_tiles()


def crew_stats(team, src):
    """Team photo with a cutout tab and the facts card over its lower edge (no photo: just the card)."""
    stats = "".join(div(f'<b>{e(x["number"])}</b><span>{e(x["text"])}</span>', "stat") for x in C["facts"])
    photo = (f'<figure class="crew"><img src="{src(team)}" alt="{e(team["caption"])}" loading="lazy">'
             f'<figcaption class="cutout">{e(team["caption"])}</figcaption></figure>') if team else ""
    return photo + div(stats, "stats lift" if team else "stats")


def equipment_chips():
    eq = C["site"]["equipment"]
    return div(f'<span class="chips-label">{e(eq["label"])}</span>' + "".join(f"<span>{e(b)}</span>" for b in eq["brands"]), "chips")


def experience_site(team, src=lambda p: f"img/{p['name']}"):
    """Team photo with a cutout tab, the facts card over its lower edge, equipment brands below.
    src: photo → image URL (site: img/ file; print view: data URI)."""
    return sechead("opit", "Опит и възможности") + div(crew_stats(team, src) + equipment_chips(), "exp")


def models_site():
    panels = "".join(
        f'<div class="model{" dark" if i else ""}"><div><h3>{e(m["title"])}</h3><p>{e(m["text"])}</p></div><dl>'
        + "".join(f'<dt>{e(r["label"])}</dt><dd>{e(r["value"])}</dd>' for r in m.get("rows", [])) + "</dl></div>"
        for i, m in enumerate(C["models"]))
    cta = (f'<div class="ctabar"><p>{e(C["cta"])}</p>'
           f'<a class="btn" href="tel:{tel(MAIN_PHONES[0])}">{icon("phone")}{e(MAIN_PHONES[0])}</a></div>')
    return sechead("usloviya", "Гъвкави условия") + div(panels, "models") + cta


def stages_site(photos, pdf_name):
    """One timeline row per stage (site.stages.order); the first site.stages.show tiles are visible,
    the rest open with the "show more" button. Videos go first in the stage their "section" names."""
    st, videos = C["site"]["stages"], C["site"].get("videos", [])
    groups = []
    for name in st["order"]:
        figs = [f'<figure><a class="vid" href="video/{e(v["file"])}" data-video="video/{e(v["file"])}" '
                f'data-caption="{e(v["caption"])}" aria-label="Пусни видеото: {e(v["caption"])}">'
                f'<img src="video/{e(v["poster"])}" alt="" loading="lazy"><span class="play">{icon("play")}</span></a>'
                f'<figcaption>{e(v["caption"])}</figcaption></figure>' for v in videos if v.get("section") == name]
        figs += [f'<figure><a href="img/{p["name"]}" data-caption="{e(p["caption"])}">'
                 f'<img src="img/{p["name"]}" alt="{e(p["caption"])}" loading="lazy"></a>'
                 f'<figcaption>{e(p["caption"])}</figcaption></figure>' for p in photos if p["section"] == name]
        if figs:
            groups.append((name, figs))
    rows = []
    for n, (name, figs) in enumerate(groups, 1):
        figs = [f if i < st["show"] else f.replace("<figure>", '<figure class="extra">', 1) for i, f in enumerate(figs)]
        extra = len(figs) - st["show"]
        more = (f'<button class="more" type="button" aria-expanded="false" data-more="{e(MORE.format(extra))}">'
                f'<span>{e(MORE.format(extra))}</span>{icon("chevron")}</button>') if extra > 0 else ""
        rows.append(f'<li class="stage"><span class="stage-n">{n}</span>'
                    f'<div class="stage-h"><h3>{e(name)}</h3><p>Етап {n} от {len(groups)}</p></div>'
                    f'<div class="stage-b"><div class="shots">{"".join(figs)}</div>{more}</div></li>')
    pdf = f'<a class="btn-line" href="{pdf_name}">{icon("download")}Цялото портфолио (PDF)</a>'
    return sechead("obekti", "Обекти", st["intro"], pdf) + f'<ol class="stages">{"".join(rows)}</ol>'


SITE_SCRIPT = ("<div class=\"box\" id=\"lb\"><div><img id=\"lbi\" alt=\"\"><video id=\"lbv\" controls playsinline></video>"
               "<p id=\"lbc\"></p></div></div><script>"
               "const lb=document.getElementById('lb'),lbi=document.getElementById('lbi'),lbv=document.getElementById('lbv'),"
               "lbc=document.getElementById('lbc');"
               "function lbClose(){lb.classList.remove('on');lbv.pause();lbv.removeAttribute('src');lbv.load()}"
               "document.querySelectorAll('.shots a').forEach(a=>a.onclick=ev=>{ev.preventDefault();const v=a.dataset.video;"
               "lbi.style.display=v?'none':'block';lbv.style.display=v?'block':'none';"
               "if(v){lbv.poster=a.querySelector('img').src;lbv.src=v}else{lbi.src=a.querySelector('img').src}"
               "lbc.textContent=a.dataset.caption;lb.classList.add('on');if(v)lbv.play()});"
               "lb.onclick=ev=>{if(ev.target!==lbv)lbClose()};"
               "document.addEventListener('keydown',ev=>{if(ev.key==='Escape'&&lb.classList.contains('on'))lbClose()});"
               "document.querySelectorAll('.more').forEach(b=>b.onclick=()=>{const o=b.closest('.stage').classList.toggle('open');"
               f"b.setAttribute('aria-expanded',o);b.firstChild.textContent=o?'{LESS}':b.dataset.more}})"
               "</script>")


def site_sections(photos, team, pdf_name):
    return f"""
<section id="uslugi" class="sec grey"><div class="wrap">{services_site()}</div></section>
<section id="opit" class="sec"><div class="wrap">{experience_site(team)}</div></section>
<section id="usloviya" class="sec grey"><div class="wrap">{models_site()}</div></section>
<section id="obekti" class="sec"><div class="wrap">{stages_site(photos, pdf_name)}</div></section>
{SITE_SCRIPT}
{footer_html("img/" + LOGO_WHITE)}"""


def split_team(photos):
    team = next((p for p in photos if p["id"] == "0"), None)
    return team, [p for p in photos if p is not team]


def build_portfolio_html(photos):
    team, work = split_team(photos)
    hero_img = f'<img class="team" src="{data_uri(team)}" alt="Екипът">' if team else ""
    body = f"""<header class="cover"><div class="wrap"><div><h1>{e(C["name"])}</h1><div class="tag">{e(C["tagline"])}</div>
<p>{e(C["about"])}</p><p><b>{"<br>".join(contact_lines())}</b></p></div>{hero_img}</div></header>
{body_sections(gallery_html(work, data_uri), "data:image/png;base64," + base64.b64encode(logo_png(LOGO_WHITE, 112)[0]).decode())}"""
    buf = io.BytesIO()
    square_logo(64).save(buf, "PNG", optimize=True)
    icon_tag = f'<link rel="icon" href="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'
    return page(f'{C["name"]} — портфолио', body, head=icon_tag)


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


def css_color(name):
    """An RGB tuple from a palette variable in style.css :root, so colours stay defined only there."""
    m = re.search(rf"--{name}:#([0-9A-Fa-f]{{6}})", CSS)
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))


def square_logo(px, bg=None):
    """The colour logo centred on a px×px square (transparent, or on bg), for favicons and app icons."""
    im = Image.open(IDENTITY / LOGO).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    pad = 0.12 if bg else 0.04
    im.thumbnail((round(px * (1 - 2 * pad)),) * 2, Image.LANCZOS)
    sq = Image.new("RGBA", (px, px), bg + (255,) if bg else (0, 0, 0, 0))
    sq.paste(im, ((px - im.width) // 2, (px - im.height) // 2), im)
    return sq


def save_icons(folder):
    """favicon.ico (16/32/48), favicon.png (192) and apple-touch-icon.png (180, on the page background)."""
    square_logo(256).save(folder / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    square_logo(192).save(folder / "favicon.png", optimize=True)
    square_logo(180, css_color("bg")).convert("RGB").save(folder / "apple-touch-icon.png", optimize=True)


def og_image(hero, path):
    """1200×630 share image: the hero photo (clean source) cropped to the Open Graph ratio, then watermarked."""
    im = ImageOps.fit(ImageOps.exif_transpose(Image.open(PHOTOS / hero["name"])).convert("RGB"), (1200, 630), Image.LANCZOS)
    watermark(im)
    im.save(path, "JPEG", quality=82, optimize=True, progressive=True)


def json_ld(url):
    """schema.org Plumber (a LocalBusiness) — name, contacts, address, Facebook — for search engines."""
    street, = [x.strip() for x in C["address"].split(",", 1)[1:]]
    data = {
        "@context": "https://schema.org", "@type": "Plumber",
        "name": C["name"], "alternateName": C["short"], "description": C["about"],
        "telephone": [tel(n) for g in C["phones"] for n in g["numbers"]],
        "email": C["email"],
        "address": {"@type": "PostalAddress", "streetAddress": street, "postalCode": re.search(r"\d{4}", C["address"]).group(),
                    "addressLocality": C["city"], "addressCountry": "BG"},
        "areaServed": C["city"], "sameAs": [C["facebook"]],
        "knowsAbout": [s["title"] for s in C["services"]],
    }
    if url:
        data |= {"url": url, "logo": url + "img/" + LOGO, "image": url + "img/og.jpg"}
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + "</script>")


def site_head(title, desc, url):
    """Description, icons, theme colour, canonical, Open Graph / Twitter card and JSON-LD for the site."""
    tags = [
        f'<meta name="description" content="{e(desc)}">',
        '<meta name="robots" content="index,follow">',
        '<meta name="theme-color" content="#%02X%02X%02X">' % css_color("primary-deep"),
        '<link rel="icon" href="favicon.ico" sizes="48x48">',
        '<link rel="icon" href="favicon.png" type="image/png" sizes="192x192">',
        '<link rel="apple-touch-icon" href="apple-touch-icon.png">',
        *([f'<link rel="canonical" href="{e(url)}">', f'<meta property="og:url" content="{e(url)}">'] if url else []),
        '<meta property="og:type" content="website">',
        '<meta property="og:locale" content="bg_BG">',
        f'<meta property="og:site_name" content="{e(C["short"])}">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:image" content="{url}img/og.jpg">',
        '<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">',
        '<meta name="twitter:card" content="summary_large_image">',
        json_ld(url),
    ]
    return "\n" + "\n".join(tags) + "\n"


def save_crawler_files(url):
    """robots.txt always; sitemap.xml only when the site address (site.url in content.json) is known."""
    robots = "User-agent: *\nAllow: /\n"
    if url:
        robots += f"Sitemap: {url}sitemap.xml\n"
        (SITE / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{e(url)}</loc><lastmod>{datetime.date.today()}</lastmod></url></urlset>\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(robots, encoding="utf-8")


def build_site(photos, pdf_name):
    img = SITE / "img"
    img.mkdir(parents=True, exist_ok=True)
    lw, lh = save_logo(LOGO, img / LOGO, 80)          # nav: 40 px
    hw, hh = save_logo(LOGO_WHITE, img / LOGO_WHITE, 560)   # hero: 280 px
    for p in photos:
        (img / p["name"]).write_bytes(p["jpg"])
    by_id = {p["id"]: p for p in photos}
    hero = by_id.get(C["site"]["hero"])
    hero_style = (f' style="--hero-img:url(img/{hero["name"]})"'
                  if hero else "")
    videos = C["site"].get("videos", [])
    if videos:
        (SITE / "video").mkdir(exist_ok=True)
        for v in videos:
            for f in (v["file"], v["poster"]):
                shutil.copy(VIDEOS / f, SITE / "video" / f)
    url = C["site"].get("url", "").rstrip("/") + "/" if C["site"].get("url") else ""
    title = C["site"].get("title") or f'{C["name"]} — {C["tagline"]}'
    save_icons(SITE)
    if hero:
        og_image(hero, img / "og.jpg")
    save_crawler_files(url)
    head = site_head(title, C["site"].get("description") or C["about"], url)
    desc = e(C["about"])
    body = f"""<nav><div class="wrap"><b><img class="logo" src="img/{LOGO}" alt="" width="{lw // 2}" height="{lh // 2}">{brand_html()}</b><div class="links">
<a href="#uslugi">Услуги</a><a href="#opit">Опит</a><a href="#obekti">Обекти</a><a href="#kontakt">Контакт</a></div></div></nav>
<header class="hero"{hero_style}><div class="wrap"><div><h1>{highlight(C["tagline"], C["site"].get("hero_highlight", []))}</h1><p>{desc}</p>
<div class="hero-btns">{"".join(f'<a class="btn" href="tel:{tel(n)}">{icon("phone")}Обадете се: {e(intl(n))}</a>' for n in MAIN_PHONES)}</div></div>
<img class="hero-logo" src="img/{LOGO_WHITE}" alt="{e(C["name"])}" width="{hw // 2}" height="{hh // 2}"></div></header>
{site_sections(photos, by_id.get(C["site"].get("team")), pdf_name)}"""
    return page(title, body, head=head)


# ---------------------------------------------------------------- print view → PDF
# Same look as the website sections; A4 pages, sizes in pt (style.css, "print view").
# Photo pages: justified rows, nothing cropped. Each row has one height and fills the text width,
# every photo keeps its own aspect ratio. These sizes must match .doc .stage-hd / .doc .jrow in style.css.
PRINT_W, PRINT_GAP = 511, 8               # text width (A4 minus 2 × 42 pt), gap between photos in a row
PRINT_CAP, PRINT_HEAD = 736, 66           # usable page height; stage header 38 + 14 + stage margin 14
PRINT_CAPTION, PRINT_ROW_GAP = 26, 10     # caption box under each row, space between rows
PRINT_ROW_MIN, PRINT_ROW_MAX = 185, 420  # row height range tried when filling a page (smaller = more photos per row)
SMALL_PX = 600                            # photos below this native width are never shown larger than native size


def print_stages(work):
    """Photos grouped by section, sections in order of their first photo → [(n, name, photos)]."""
    names = list(dict.fromkeys(p["section"] for p in work if p["section"]))
    return [(n, name, [p for p in work if p["section"] == name]) for n, name in enumerate(names, 1)]


def aspect(p):
    w, h = p["native"]
    return w / h


def justify(ps, target):
    """Rows of photos → [(photos, height)]. A row grows until its full-width height drops to target;
    of the two candidate breaks the one closer to the target wins. The last row is not stretched past target."""
    def height(row):
        return (PRINT_W - PRINT_GAP * (len(row) - 1)) / sum(aspect(p) for p in row)

    rows, cur = [], []
    for p in ps:
        if cur and height(cur + [p]) <= target:
            before, after = height(cur), height(cur + [p])
            if before - target < target - after:
                rows.append((cur, before))
                cur = [p]
            else:
                rows.append((cur + [p], after))
                cur = []
        else:
            cur.append(p)
    if cur:
        rows.append((cur, min(height(cur), target)))
    return rows


def page_layout(items, target):
    """items: [(n, name, first_of_stage, photo)] on one page → (height used, [(n, name, cont, rows)])."""
    blocks = []
    for n, name, first, p in items:
        if not blocks or blocks[-1][0] != n:
            blocks.append((n, name, not first, []))
        blocks[-1][3].append(p)
    blocks = [(n, name, cont, justify(ps, target)) for n, name, cont, ps in blocks]
    used = sum(PRINT_HEAD + sum(h + PRINT_CAPTION + PRINT_ROW_GAP for _, h in rows) for *_, rows in blocks)
    return used, blocks


def paginate(stages):
    """Each page takes as many of the next photos as fit at some row height in PRINT_ROW_MIN…MAX,
    then uses the row height that fills the page best. → [[(n, name, cont, rows)]]"""
    seq = [(n, name, i == 0, p) for n, name, ps in stages for i, p in enumerate(ps)]
    pages, pos = [], 0
    while pos < len(seq):
        take, best = 1, page_layout(seq[pos:pos + 1], PRINT_ROW_MIN)   # one photo always goes, even if too tall
        for k in range(1, len(seq) - pos + 1):
            fits = [f for t in range(PRINT_ROW_MIN, PRINT_ROW_MAX + 1, 5)
                    if (f := page_layout(seq[pos:pos + k], t))[0] <= PRINT_CAP]
            if not fits:
                break
            take, best = k, max(fits, key=lambda f: f[0])
        pages.append(best[1])
        pos += take
    return pages


def shot_html(p, h):
    w = aspect(p) * h
    small = p["native"][0] < SMALL_PX
    img = img_html(p, data_uri(p)) if small else f'<img src="{data_uri(p)}" alt="{e(p["caption"])}">'
    cap = f'<figcaption>{e(p["caption"])}</figcaption>' if p["caption"] else ""
    return (f'<figure style="width:{w:.2f}pt"><div class="ph{" small" if small else ""}" style="height:{h:.2f}pt">{img}</div>'
            f'{cap}</figure>')


def rows_html(rows):
    return "".join(f'<div class="jrow">{"".join(shot_html(p, h) for p in ps)}</div>' for ps, h in rows)


def build_print_html(photos):
    team, work = split_team(photos)
    by_id = {p["id"]: p for p in photos}
    logo = "data:image/png;base64," + base64.b64encode(logo_png(LOGO_WHITE, 600)[0]).decode()
    pages = []

    def add(inner, cls="", footer=True):
        n = len(pages) + 1
        parts = [C["name"], *MAIN_PHONES] + ([C["email"]] if C["email"] else [])
        foot = ('<div class="foot"><div>' + "".join(f"<span>{e(x)}</span>" for x in parts)
                + f'</div><div>{n}</div></div>') if footer else ""
        pages.append(f'<div class="page {cls}">{inner}{foot}</div>')

    # 1 · cover — the site hero as the top band (photo under the overlay, faded logo, name, tagline),
    #     then the team photo with the facts card over it and the main phones
    hero = by_id.get(C["site"]["hero"])
    bg = f' style="--hero-img:url({data_uri(hero)})"' if hero else ""
    other = contact_lines()[len(C["phones"]):]
    add(f'<div class="band"{bg}><img class="cv-logo" src="{logo}" alt=""><p class="eyebrow">Портфолио</p>'
        f'<h1>{e(C["name"])}</h1><div class="tag">{highlight(C["tagline"], C["site"].get("hero_highlight", []))}</div></div>'
        + div(crew_stats(team, data_uri), "exp")
        + f'<div class="phone">{icon("phone")}{" &nbsp;·&nbsp; ".join(map(e, MAIN_PHONES))}'
        f' &nbsp; &nbsp;{icon("pin")}{e(C["city"])}</div>', "p-cover")

    # 2 · one page: about, services, equipment, cooperation models + CTA
    add(f'<div class="sechead"><div><p class="eyebrow">За нас</p><h2 class="brand">{brand_html()}</h2></div></div>'
        f'<p class="about">{e(C["about"])}</p>{services_tiles()}{equipment_chips()}' + models_site(), "p-info grey")

    stages = print_stages(work)
    ppages = paginate(stages)

    # 3 … · photo pages: stage header (number, name, "Етап n от N") and justified rows of uncropped photos
    for pg in ppages:
        blocks = "".join(
            f'<div class="stage"><div class="stage-hd"><span class="stage-n">{n}</span><h3>{e(name)}</h3>'
            f'<span>Етап {n} от {len(stages)}{" · продължение" if cont else ""}</span></div>'
            f'{rows_html(rows)}</div>'
            for n, name, cont, rows in pg)
        add(blocks)

    # last · contact — photo band with the CTA and call button, phone and contact cards, faded logo
    end_photo = work[-1] if work else hero
    ebg = f' style="--hero-img:url({data_uri(end_photo)})"' if end_photo else ""
    phones = "".join(
        div(f'<span class="ecard-ic">{icon("phone")}</span>' + div(e(g["label"]), "plabel")
            + "".join(div(f'<a href="tel:{tel(n)}">{e(n)}</a>', "phone") for n in g["numbers"]), "ecard")
        for g in C["phones"])
    infos = "".join(div(x, "ecard info") for x in other)
    pages.append(
        f'<div class="page p-end"><img class="cv-logo" src="{logo}" alt="">'
        f'<div class="end-band"{ebg}><div class="end-brand"><img src="{logo}" alt="">{e(C["name"])}</div>'
        f'<div class="end-head"><p class="eyebrow">Контакти</p><h2>{e(C["cta"])}</h2></div></div>'
        f'<div class="end-grid"><div class="end-phones">{phones}</div><div class="end-info">{infos}</div></div>'
        f'<div class="cv-foot"><span>© {datetime.date.today().year} {e(C["name"])}</span>'
        f'<span>{e(C["tagline"])}</span></div></div>')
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
