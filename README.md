# ВАСЕР ГРУП — портфолио и сайт

Генерира PDF портфолио (за имейл), HTML портфолио и статичен сайт от едни и същи текстове и снимки.

## Структура

```
build.py              генератор (единствен скрипт)
requirements.txt      Python зависимости (pillow)
src/
  content.json        всички текстове + надписи на снимките
  style.css           един CSS за сайта, HTML портфолиото и PDF; цветовете са само в :root
                      палитра: src/identity/color-codes.jpeg
  photos/             снимки, сортирани по номер (0, 1.1, 1.2 … 1.10); 1.x = Обект 1
  photos-original/    неизрязани оригинали (само локално, не са в git)
  videos/             видеа за сайта (уеб версия + poster), не влизат в PDF
docs/reference/       стари версии на портфолиото
dist/                 генериран изход (не е в git)
  portfolio/          VASER_GROUP_portfolio.pdf + .html
  site/               index.html + img/ + PDF — качва се като статичен сайт
```

## Build

```
pip install -r requirements.txt
python build.py
```

PDF се печата от HTML с headless Microsoft Edge (fallback Chrome). Файловете в `dist/` не се редактират на ръка.

## Публикуване

Всеки push в `main` пуска `.github/workflows/pages.yml`: build на Windows (Edge) → GitHub Pages.
Сайт: https://atanasm98.github.io/vaser-group/
