"""The owner's checklist for every update as a PDF, to tick on the screen or on paper.

    python build.py OUTPUT_FOLDER

`content.json` holds the words. Chromium sets the pages, then reportlab puts real boxes and
fields where the page left room for them. Needs reportlab, pypdf and Playwright (node); nothing
of it belongs to the app. The finished PDF holds no artwork of the game.
"""

import html
import json
import subprocess
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas

HERE, OUT = Path(__file__).parent, Path(sys.argv[1]).resolve()
WIDTH, HEIGHT = 794, 1123  # A4 at 96 dots per inch
GOLD, LINE = HexColor("#A87A1E"), HexColor("#B9B4A6")

SHOT = """
const {chromium} = require('playwright');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({viewport: {width: %d, height: %d}});
  await page.goto('file://' + process.argv[2]);
  await page.emulateMedia({media: 'print'});
  const found = await page.evaluate(() => {
    const pages = [...document.querySelectorAll('.page')];
    return {
      over: pages.map(p => p.querySelector('main').getBoundingClientRect().bottom
                      - p.querySelector('footer').getBoundingClientRect().top),
      fields: [...document.querySelectorAll('[data-f]')].map(e => {
        const own = e.closest('.page'), top = own.getBoundingClientRect(),
              r = e.getBoundingClientRect();
        return {page: pages.indexOf(own), kind: e.dataset.f, tip: e.dataset.tip,
                x: r.x - top.x, y: r.y - top.y, w: r.width, h: r.height};
      })};
  });
  console.log(JSON.stringify(found));
  await page.pdf({path: process.argv[3], width: '%dpx', height: '%dpx', printBackground: true});
  await browser.close();
})();
""" % (WIDTH, HEIGHT, WIDTH, HEIGHT)


def text(words: str) -> str:
    """Plain words; **bold** stays bold."""
    parts = html.escape(words).split("**")
    return "".join(f"<b>{part}</b>" if n % 2 else part for n, part in enumerate(parts))


def item(entry) -> str:
    entry = {"check": entry} if isinstance(entry, str) else entry
    tip = html.escape(entry["check"].replace("**", ""), quote=True)
    field = ("<div>" + "".join(f'<span class="fill"><i>{html.escape(name)}</i><u data-f="line" data-tip='
                     f'"{html.escape(name, quote=True)}"></u></span>' for name in entry["fill"]) + "</div>"
             if "fill" in entry else "")
    more = f"<small>{text(entry['more'])}</small>" if "more" in entry else ""
    return (f'<li><span class="box" data-f="box" data-tip="{tip}"></span>'
            f'<div>{text(entry["check"])}{more}{field}</div></li>')


def block(part) -> str:
    note = f'<p class="note">{text(part["note"])}</p>' if "note" in part else ""
    if "area" in part:
        body = (f'<div class="area" style="height:{part["area"]}px" data-f="area" '
                f'data-tip="{html.escape(part["title"], quote=True)}"></div>')
    else:
        body = "<ul>" + "".join(map(item, part["items"])) + "</ul>"
    return f'<section><h2>{text(part["title"])}</h2>{note}{body}</section>'


def main() -> None:
    told = json.loads((HERE / "content.json").read_text(encoding="utf-8"))
    logo = (HERE / "../../src/draftiqe7/assets/logo.svg").read_text(encoding="utf-8")
    pages = []
    for number, page in enumerate(told["pages"], 1):
        head = "".join(f'<span class="fill"><i>{name}</i><u data-f="line" data-tip="{name}"></u>'
                       "</span>" for name in page.get("head", ()))
        pages.append(
            f'<div class="page"><header><div class="logo">{logo}</div><div><h1>{text(page["title"])}'
            f'</h1><p>{text(page["intro"])}</p></div></header><main><div class="head">{head}</div>'
            + "".join(map(block, page["parts"])) + f'</main><footer><span>{text(told["foot"])}</span>'
            f'<span>{number} / {len(told["pages"])}</span></footer></div>')
    (OUT / "page.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>DRAFTIQ update check</title><style>'
        + (HERE / "style.css").read_text(encoding="utf-8") + "</style>" + "".join(pages),
        encoding="utf-8")
    (OUT / "shot.js").write_text(SHOT, encoding="utf-8")
    done = subprocess.run(["node", OUT / "shot.js", OUT / "page.html", OUT / "back.pdf"],
                          capture_output=True, text=True, check=True)
    found = json.loads(done.stdout)
    if (worst := max(found["over"])) > 0:
        sys.exit(f"A page is {worst:.0f} too long.")

    scale = 0.75  # dots to points
    form = canvas.Canvas(str(OUT / "form.pdf"), pagesize=(WIDTH * scale, HEIGHT * scale))
    for number in range(len(pages)):
        for place, f in enumerate(found["fields"]):
            if f["page"] != number:
                continue
            x, y = f["x"] * scale, (HEIGHT - f["y"] - f["h"]) * scale
            common = {"name": f"{f['kind']}{place}", "tooltip": f["tip"], "x": x, "y": y,
                      "borderColor": GOLD if f["kind"] == "box" else LINE, "fillColor": white,
                      "textColor": HexColor("#1B1A17"), "forceBorder": True}
            if f["kind"] == "box":
                form.acroForm.checkbox(size=f["w"] * scale, buttonStyle="check",
                                       borderWidth=1.2, **common)
            else:
                form.acroForm.textfield(
                    width=f["w"] * scale, height=f["h"] * scale, fontSize=10, borderWidth=0.6,
                    maxlen=2000, fieldFlags="multiline" if f["kind"] == "area" else "", **common)
        form.showPage()
    form.save()
    writer = PdfWriter(clone_from=str(OUT / "form.pdf"))
    for page, back in zip(writer.pages, PdfReader(OUT / "back.pdf").pages, strict=True):
        page.merge_page(back, over=False)
        page.compress_content_streams()
    writer.add_metadata({"/Title": "DRAFTIQ update check", "/Author": "DRAFTIQ"})
    writer.write(OUT / "DRAFTIQ_update_check.pdf")
    print(len(pages), "pages,", len(found["fields"]), "fields, room left",
          [round(-over) for over in found["over"]])


main()
