"""Wycinki strony i sklejanie kilku kadrów w jeden obrazek."""

from __future__ import annotations

import base64
from pathlib import Path

from playwright.sync_api import Page

from narzedzia.przegladarka import VIEWPORT

# "Torn paper" gap between two parts of one long page, so a single image can
# show both where you are (top) and what to click (far below).
STITCH_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
 body{margin:0;background:#fff;width:__W__px}
 img{display:block;width:__W__px}
 .cut{position:relative;height:64px;background:#e9e9ee;
   display:flex;align-items:center;justify-content:center;
   font:600 18px system-ui,sans-serif;color:#555}
 .cut svg{position:absolute;left:0;width:100%;height:14px}
 .cut .t{top:0} .cut .b{bottom:0;transform:scaleY(-1)}
</style></head><body>__PARTS__</body></html>"""
CUT = (
    '<div class="cut">'
    + "".join(
        f'<svg class="{c}" viewBox="0 0 100 14" preserveAspectRatio="none">'
        '<polygon fill="#fff" points="0,0 100,0 '
        + " ".join(f"{100 - i},{10 if i % 4 else 2}" for i in range(0, 101, 2))
        + '"/></svg>'
        for c in ("t", "b")
    )
    + "✂&nbsp; __LABEL__ &nbsp;✂</div>"
)


def stitch(page: Page, parts: list[bytes], path: Path, label: str) -> None:
    """Save parts (PNG bytes, top to bottom) as one image joined by torn-edge gaps."""
    imgs = [
        f'<img src="data:image/png;base64,{base64.b64encode(b).decode()}">'
        for b in parts
    ]
    html = STITCH_HTML.replace("__W__", str(VIEWPORT["width"])).replace(
        "__PARTS__", CUT.replace("__LABEL__", label).join(imgs)
    )
    tmp = page.context.new_page()
    tmp.set_content(html)
    tmp.screenshot(path=path, full_page=True)
    tmp.close()


def shot(page: Page, path: Path | None, y: float, height: float) -> bytes:
    """Full-width slice of the page, in page coordinates."""
    # Scroll home first: a sticky top bar is painted where the viewport is,
    # so after a click lower down it would show up in the middle of the slice.
    page.evaluate("window.scrollTo(0, 0)")
    return page.screenshot(
        path=path,
        full_page=True,
        # a full-page shot resizes the page and restarts CSS animations (the
        # search box under the bar was caught half-faded): jump to their end
        animations="disabled",
        clip={"x": 0, "y": max(0, y), "width": VIEWPORT["width"], "height": height},
    )
