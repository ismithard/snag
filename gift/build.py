"""Builds the printable gift card: gift/card.html (QR inlined), then gift/snag-gift-card.pdf and .png via Playwright.

    .venv/bin/python gift/build.py      (needs: pip install segno; web/node_modules installed)
"""
import subprocess
from pathlib import Path

import segno

HERE = Path(__file__).resolve().parent
URL = "https://snag-tau.vercel.app"

qr = segno.make(URL, error="m")
svg = qr.svg_inline(scale=1, border=0, dark="#1b2230", light=None, omitsize=True)
html = (HERE / "card.template.html").read_text().replace("<!--QR-->", svg)
(HERE / "card.html").write_text(html)

render = """
import { chromium } from "%s/web/node_modules/@playwright/test/index.mjs";
const b = await chromium.launch({ channel: "chrome" });
const p = await b.newPage({ viewport: { width: 480, height: 672 }, deviceScaleFactor: 3 });
await p.goto("file://%s/card.html");
await p.evaluate(() => document.fonts.ready);
await p.pdf({ path: "%s/snag-gift-card.pdf", width: "5in", height: "7in", printBackground: true });
await p.screenshot({ path: "%s/snag-gift-card.png" });
await b.close();
""" % (HERE.parent, HERE, HERE, HERE)
script = HERE / ".render.mjs"
script.write_text(render)
try:
    subprocess.run(["node", str(script)], check=True)
finally:
    script.unlink()
print("wrote gift/card.html, gift/snag-gift-card.pdf, gift/snag-gift-card.png")
