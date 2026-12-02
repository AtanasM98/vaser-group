#!/usr/bin/env python3
"""Generate the VASER GROUP portfolio (HTML + PDF) and the company website.

Input:  СНИМКИ/*.jpg      (sorted by number: 0, 1.1, 1.2 ... 1.10 ... 2.1)
        captions.csv      (file;section;caption — edit in Excel, UTF-8)
Output: portfolio/VASER_GROUP_portfolio.html   (one file, images embedded)
        portfolio/VASER_GROUP_portfolio.pdf
        site/index.html + site/img/ + site/VASER_GROUP_portfolio.pdf

Run:    python build_portfolio.py      (needs: pip install pillow reportlab)
"""
import base64
import csv
import html
import io
import shutil
from pathlib import Path

from PIL import Image, ImageOps
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parent
PHOTOS = ROOT / "СНИМКИ"
OUT = ROOT / "portfolio"
SITE = ROOT / "site"

# ---------------------------------------------------------------- content
C = {
    "name": "ВАСЕР ГРУП ООД",
    "short": "ВАСЕР ГРУП",
    "tagline": "ВиК и пожарни водопроводни инсталации за жилищно и нежилищно строителство",
    "phone": "0899 878 730",
    "phone_link": "+359899878730",
    "email": "",          # TODO: напр. office@vasergroup.bg — празно = не се показва
    "city": "София",
    "about": ("ВАСЕР ГРУП ООД е специализиран изпълнител на ВиК и пожарни водопроводни "
              "инсталации за нови жилищни и нежилищни сгради. Работим като подизпълнител на строителни "
              "компании и инвеститори, като фокусът е върху цялостното изпълнение на обекта."),
    "services": [
        ("Вътрешни ВиК инсталации", "Водопровод и канализация — от изкопа до последния смесител."),
        ("Пожарни водопроводи", "Пожарни кранове, щрангове и захранване по проект."),
        ("Цялостно изпълнение", "Цяла сграда — един екип, един отговорен."),
        ("По проект и задание", "Работим по проекта и графика на възложителя."),
    ],
    "facts": [
        ("4", "опитни ВиК специалисти"),
        ("10", "жилищни блока за „Елегант Билд“"),
        ("1", "цяла сграда наведнъж — без разпиляване"),
    ],
    "equipment": [
        "Професионално оборудване Hilti, REMS и Rothenberger",
        "Собствени служебни автомобили",
    ],
    "models": [
        ("Само труд", "Възложителят осигурява материалите, ние — изпълнението."),
        ("Материали и труд", "Доставяме материалите и изпълняваме. Един договор, една отговорност."),
    ],
    "cta": "Готови сме да обсъдим следващия Ви проект.",
}
# photos shown on the website (subset; all photos go in the portfolio)
SITE_GALLERY = ["1.2", "1.5", "1.6", "1.15", "1.18", "1.22", "1.23", "1.24"]
SITE_HERO = "1.3"

NAVY, ORANGE, INK, MUTED, LIGHT = "#0B2E4A", "#E2641B", "#1C2430", "#5C6773", "#F2F4F6"
MAX_PX, JPEG_Q = 1100, 74   # keeps the PDF/HTML small enough for e-mail


# ---------------------------------------------------------------- photos
def natural_key(p: Path):
    return [int(x) if x.isdigit() else x for x in p.stem.split(".")]


def load_photos():
    meta = {}
    cap = ROOT / "captions.csv"
    if cap.exists():
        with cap.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                meta[row["file"].strip()] = (row.get("section", "").strip(), row.get("caption", "").strip())
    photos = []
    for p in sorted(PHOTOS.glob("*.jp*g"), key=natural_key):
        im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
        native = im.size
        im.thumbnail((MAX_PX, MAX_PX))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=JPEG_Q, optimize=True, progressive=True)
        section, caption = meta.get(p.name, ("", ""))
        photos.append(dict(id=p.stem, name=p.name, jpg=buf.getvalue(), size=im.size,
                           native=native, section=section, caption=caption))
    return photos


# ---------------------------------------------------------------- HTML
def e(s):
    return html.escape(s, quote=True)


def contact_html():
    out = f'<a href="tel:{C["phone_link"]}">{e(C["phone"])}</a>'
    if C["email"]:
        out += f' · <a href="mailto:{e(C["email"])}">{e(C["email"])}</a>'
    return out + f' · {e(C["city"])}'


BASE_CSS = f"""
*{{box-sizing:border-box}}
body{{margin:0;font-family:"Segoe UI",Roboto,Arial,sans-serif;color:{INK};background:#fff;line-height:1.5}}
a{{color:inherit}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 24px}}
h1,h2,h3{{line-height:1.2;margin:0}}
h2{{font-size:28px;margin-bottom:24px}}
h2::after{{content:"";display:block;width:48px;height:4px;background:{ORANGE};margin-top:10px}}
section{{padding:56px 0}}
.grey{{background:{LIGHT}}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}}
.card{{background:#fff;border-left:4px solid {ORANGE};padding:18px 20px;box-shadow:0 1px 3px #0001}}
.card h3{{font-size:17px;margin-bottom:6px;color:{NAVY}}}
.card p{{margin:0;color:{MUTED};font-size:15px}}
.facts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;margin-bottom:20px}}
.fact b{{display:block;font-size:44px;color:{ORANGE};line-height:1}}
.fact span{{color:{MUTED}}}
ul.ticks{{list-style:none;padding:0;margin:0}}
ul.ticks li{{padding-left:26px;position:relative;margin:6px 0}}
ul.ticks li::before{{content:"✓";position:absolute;left:0;color:{ORANGE};font-weight:700}}
.gallery{{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px}}
.gallery figure{{margin:0;background:#fff;box-shadow:0 1px 3px #0002}}
.gallery a{{display:block;aspect-ratio:3/4;overflow:hidden}}
.gallery img{{width:100%;height:100%;object-fit:cover;display:block;transition:transform .3s}}
.gallery a:hover img{{transform:scale(1.04)}}
.gallery figcaption{{padding:10px 12px;font-size:14px}}
.gallery small{{display:block;color:{ORANGE};font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.04em}}
.box{{position:fixed;inset:0;background:#000d;display:none;align-items:center;justify-content:center;z-index:9;padding:20px}}
.box img{{max-width:100%;max-height:85vh}}
.box p{{color:#fff;text-align:center;margin:10px 0 0}}
.box div{{position:relative;text-align:center}}
footer{{background:{NAVY};color:#fff;padding:40px 0;text-align:center}}
footer .big{{font-size:26px;font-weight:700;margin:8px 0}}
footer a{{color:#fff;text-decoration:none}}
@media print{{.box{{display:none!important}} section{{padding:24px 0;break-inside:avoid}} .gallery figure{{break-inside:avoid}}}}
"""


def gallery_html(photos, src):
    figs = [f'<figure><a href="#"><img src="{src(p)}" alt="{e(p["caption"])}" loading="lazy"></a>'
            f'<figcaption><small>{e(p["section"])}</small>{e(p["caption"])}</figcaption></figure>' for p in photos]
    # one shared lightbox, so each image is embedded only once
    return ('<div class="gallery">' + "".join(figs) + "</div>"
            '<div class="box" id="lb" onclick="this.style.display=\'none\'"><div><img id="lbi" alt=""><p id="lbc"></p></div></div>'
            "<script>document.querySelectorAll('.gallery a').forEach(a=>a.onclick=ev=>{ev.preventDefault();"
            "const i=a.querySelector('img');lbi.src=i.src;lbc.textContent=i.alt;lb.style.display='flex'})</script>")


def body_sections(gallery, gallery_title="Изпълнени обекти"):
    services = "".join(f'<div class="card"><h3>{e(t)}</h3><p>{e(d)}</p></div>' for t, d in C["services"])
    facts = "".join(f'<div class="fact"><b>{e(n)}</b><span>{e(t)}</span></div>' for n, t in C["facts"])
    equip = "".join(f"<li>{e(x)}</li>" for x in C["equipment"])
    models = "".join(f'<div class="card"><h3>{e(t)}</h3><p>{e(d)}</p></div>' for t, d in C["models"])
    return f"""
<section id="uslugi"><div class="wrap"><h2>Услуги</h2><div class="cards">{services}</div></div></section>
<section id="opit" class="grey"><div class="wrap"><h2>Опит и възможности</h2><div class="facts">{facts}</div>
<ul class="ticks">{equip}</ul></div></section>
<section id="usloviya"><div class="wrap"><h2>Гъвкави условия</h2><div class="cards">{models}</div></div></section>
<section id="obekti" class="grey"><div class="wrap"><h2>{gallery_title}</h2>{gallery}</div></section>
<footer id="kontakt"><div class="wrap"><div>{e(C["cta"])}</div><div class="big">{e(C["name"])}</div>
<div>{contact_html()}</div></div></footer>"""


def build_portfolio_html(photos):
    def src(p):
        return "data:image/jpeg;base64," + base64.b64encode(p["jpg"]).decode()
    team = next((p for p in photos if p["id"] == "0"), None)
    work = [p for p in photos if p is not team]
    hero_img = f'<img class="team" src="{src(team)}" alt="Екипът">' if team else ""
    css = BASE_CSS + f"""
.cover{{background:{NAVY};color:#fff;padding:48px 0}}
.cover .wrap{{display:grid;grid-template-columns:1.3fr 1fr;gap:32px;align-items:center}}
.cover h1{{font-size:44px}} .cover .tag{{color:{ORANGE};font-weight:600;margin:10px 0 18px;font-size:18px}}
.cover p{{opacity:.9}} .team{{width:100%;border:4px solid #fff}}
@media(max-width:720px){{.cover .wrap{{grid-template-columns:1fr}} .cover h1{{font-size:34px}}}}"""
    return f"""<!DOCTYPE html><html lang="bg"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(C["name"])} — портфолио</title><style>{css}</style></head><body>
<header class="cover"><div class="wrap"><div><h1>{e(C["name"])}</h1><div class="tag">{e(C["tagline"])}</div>
<p>{e(C["about"])}</p><p><b>{contact_html()}</b></p></div>{hero_img}</div></header>
{body_sections(gallery_html(work, src))}</body></html>"""


def build_site(photos, pdf_name):
    img = SITE / "img"
    img.mkdir(parents=True, exist_ok=True)
    for p in photos:
        (img / p["name"]).write_bytes(p["jpg"])
    by_id = {p["id"]: p for p in photos}
    gal = [by_id[i] for i in SITE_GALLERY if i in by_id]
    hero = by_id.get(SITE_HERO)
    gallery = gallery_html(gal, lambda p: "img/" + p["name"]) + \
        f'<p style="margin-top:20px"><a href="{pdf_name}" style="color:{ORANGE};font-weight:600">' \
        f'Цялото портфолио (PDF) →</a></p>'
    hero_bg = f"background:linear-gradient(90deg,{NAVY}f2 40%,{NAVY}99),url(img/{hero['name']}) center/cover;" if hero else ""
    css = BASE_CSS + f"""
nav{{position:sticky;top:0;background:#fff;box-shadow:0 1px 4px #0002;z-index:5}}
nav .wrap{{display:flex;justify-content:space-between;align-items:center;height:60px}}
nav b{{color:{NAVY};font-size:20px}} nav b span{{color:{ORANGE}}}
nav .links a{{margin-left:20px;text-decoration:none;font-weight:600;font-size:15px}}
nav .links a:hover{{color:{ORANGE}}}
.hero{{{hero_bg}color:#fff;padding:110px 0}}
.hero h1{{font-size:46px;max-width:640px}} .hero p{{max-width:560px;font-size:18px;opacity:.92}}
.btn{{display:inline-block;background:{ORANGE};color:#fff;padding:14px 26px;font-weight:700;text-decoration:none;margin-top:14px}}
@media(max-width:720px){{nav .links{{display:none}} .hero{{padding:70px 0}} .hero h1{{font-size:32px}}}}"""
    desc = e(C["about"])
    return f"""<!DOCTYPE html><html lang="bg"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(C["name"])} — {e(C["tagline"])}</title>
<meta name="description" content="{desc}">
<meta property="og:title" content="{e(C["name"])}"><meta property="og:description" content="{desc}">
{f'<meta property="og:image" content="img/{hero["name"]}">' if hero else ''}
<style>{css}</style></head><body>
<nav><div class="wrap"><b>ВАСЕР <span>ГРУП</span></b><div class="links">
<a href="#uslugi">Услуги</a><a href="#opit">Опит</a><a href="#obekti">Обекти</a><a href="#kontakt">Контакт</a></div></div></nav>
<header class="hero"><div class="wrap"><h1>{e(C["tagline"])}</h1><p>{desc}</p>
<a class="btn" href="tel:{C["phone_link"]}">Обадете се: {e(C["phone"])}</a></div></header>
{body_sections(gallery, "От нашите обекти")}</body></html>"""


# ---------------------------------------------------------------- PDF
def register_fonts():
    pairs = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ]
    for reg, bold in pairs:
        if Path(reg).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("F", reg))
            pdfmetrics.registerFont(TTFont("FB", bold))
            return
    raise SystemExit("Няма шрифт с кирилица (DejaVu Sans / Segoe UI / Arial).")


def build_pdf(photos, path):
    register_fonts()
    W, H = A4
    M = 42
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f'{C["name"]} — портфолио')
    c.setAuthor(C["name"])
    navy, orange, ink, muted, light = map(HexColor, (NAVY, ORANGE, INK, MUTED, LIGHT))
    st = lambda size, color=ink, font="F", lead=None: ParagraphStyle(
        "s", fontName=font, fontSize=size, leading=lead or size * 1.35, textColor=color)

    def para(text, style, x, y_top, w):
        p = Paragraph(html.escape(text), style)
        _, h = p.wrap(w, 1000)
        p.drawOn(c, x, y_top - h)
        return y_top - h

    def draw_img(p, x, y, w, h):
        """Fit image in box (x,y bottom-left), never upscale small photos past ~96 dpi."""
        iw, ih = p["native"]
        s = min(w / p["size"][0], h / p["size"][1], iw * 0.75 / p["size"][0])
        dw, dh = p["size"][0] * s, p["size"][1] * s
        c.drawImage(ImageReader(io.BytesIO(p["jpg"])), x + (w - dw) / 2, y + (h - dh) / 2, dw, dh)

    page_no = [0]

    def footer():
        page_no[0] += 1
        c.setFillColor(muted)
        c.setFont("F", 8.5)
        c.drawString(M, 24, f'{C["name"]}  ·  {C["phone"]}' + (f'  ·  {C["email"]}' if C["email"] else ""))
        c.drawRightString(W - M, 24, str(page_no[0]))

    def heading(text, y):
        c.setFillColor(navy)
        c.setFont("FB", 20)
        c.drawString(M, y, text)
        c.setFillColor(orange)
        c.rect(M, y - 10, 40, 3.5, fill=1, stroke=0)
        return y - 30

    team = next((p for p in photos if p["id"] == "0"), None)
    work = [p for p in photos if p is not team]

    # 1 — cover
    c.setFillColor(navy)
    c.rect(0, H - 250, W, 250, fill=1, stroke=0)
    c.setFillColor(white)
    c.setFont("FB", 38)
    c.drawString(M, H - 120, C["name"])
    para(C["tagline"], st(15, orange, "FB"), M, H - 140, W - 2 * M)
    c.setFillColor(white)
    c.setFont("F", 11)
    c.drawString(M, H - 215, "ПОРТФОЛИО")
    if team:
        draw_img(team, M, 120, W - 2 * M, H - 250 - 150)
        c.setFillColor(muted)
        c.setFont("F", 9)
        c.drawCentredString(W / 2, 104, team["caption"])
    c.setFillColor(navy)
    c.setFont("FB", 14)
    c.drawCentredString(W / 2, 64, f'{C["phone"]}  ·  {C["city"]}')
    footer()
    c.showPage()

    # 2 — about / services / experience / terms
    y = heading("За нас", H - M - 20)
    y = para(C["about"], st(12.5), M, y, W - 2 * M) - 40
    y = heading("Услуги", y)
    cw, gap = (W - 2 * M - 14) / 2, 14
    for i, (t, d) in enumerate(C["services"]):
        x = M + (i % 2) * (cw + gap)
        top = y - (i // 2) * 88
        c.setFillColor(light)
        c.rect(x, top - 76, cw, 76, fill=1, stroke=0)
        c.setFillColor(orange)
        c.rect(x, top - 76, 4, 76, fill=1, stroke=0)
        yy = para(t, st(12.5, navy, "FB"), x + 14, top - 14, cw - 24)
        para(d, st(10.5, muted), x + 14, yy - 3, cw - 24)
    y -= 2 * 88 + 36
    y = heading("Опит и възможности", y)
    fw = (W - 2 * M) / len(C["facts"])
    for i, (n, t) in enumerate(C["facts"]):
        x = M + i * fw
        c.setFillColor(orange)
        c.setFont("FB", 36)
        c.drawString(x, y - 32, n)
        para(t, st(10.5, muted), x, y - 42, fw - 14)
    y -= 96
    for item in C["equipment"]:
        c.setFillColor(orange)
        c.rect(M, y - 10, 7, 7, fill=1, stroke=0)
        y = para(item, st(12), M + 18, y, W - 2 * M - 18) - 6
    y -= 36
    y = heading("Гъвкави условия за сътрудничество", y)
    for i, (t, d) in enumerate(C["models"]):
        x = M + i * (cw + gap)
        c.setFillColor(navy)
        c.rect(x, y - 86, cw, 86, fill=1, stroke=0)
        yy = para(t, st(13, orange, "FB"), x + 14, y - 16, cw - 28)
        para(d, st(10.5, white), x + 14, yy - 3, cw - 28)
    footer()
    c.showPage()

    # 3.. — gallery, 2x2 per page
    top_y, bottom_y = H - M - 40, 50
    cell_w = (W - 2 * M - 16) / 2
    cell_h = (top_y - bottom_y - 20) / 2
    cap_h = 40
    for start in range(0, len(work), 4):
        heading("Изпълнени обекти", H - M - 20)
        for j, p in enumerate(work[start:start + 4]):
            x = M + (j % 2) * (cell_w + 16)
            yt = top_y - (j // 2) * (cell_h + 20)
            draw_img(p, x, yt - cell_h + cap_h, cell_w, cell_h - cap_h)
            yy = para(p["section"].upper(), st(7.5, orange, "FB"), x, yt - cell_h + cap_h - 6, cell_w)
            para(p["caption"], st(9.5), x, yy - 1, cell_w)
        footer()
        c.showPage()

    # last — contact
    c.setFillColor(navy)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(white)
    c.setFont("F", 14)
    c.drawCentredString(W / 2, H / 2 + 80, C["cta"])
    c.setFont("FB", 34)
    c.drawCentredString(W / 2, H / 2 + 20, C["name"])
    c.setFillColor(orange)
    c.setFont("FB", 26)
    c.drawCentredString(W / 2, H / 2 - 30, C["phone"])
    c.setFillColor(white)
    c.setFont("F", 13)
    if C["email"]:
        c.drawCentredString(W / 2, H / 2 - 64, C["email"])
    c.drawCentredString(W / 2, H / 2 - 88, C["city"])
    c.showPage()
    c.save()


# ---------------------------------------------------------------- main
def main():
    photos = load_photos()
    OUT.mkdir(exist_ok=True)
    SITE.mkdir(exist_ok=True)
    pdf = OUT / "VASER_GROUP_portfolio.pdf"
    build_pdf(photos, pdf)
    (OUT / "VASER_GROUP_portfolio.html").write_text(build_portfolio_html(photos), encoding="utf-8")
    shutil.copy(pdf, SITE / pdf.name)
    (SITE / "index.html").write_text(build_site(photos, pdf.name), encoding="utf-8")
    missing = [p["name"] for p in photos if not p["caption"]]
    print(f"{len(photos)} снимки. Без надпис: {', '.join(missing) or 'няма'}")
    for f in (pdf, OUT / "VASER_GROUP_portfolio.html", SITE / "index.html"):
        print(f"{f.relative_to(ROOT)}  {f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
