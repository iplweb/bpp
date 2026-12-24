"""Oznaczenia na stronie: ramki, strzałki, podpisy i położenie elementów."""

from __future__ import annotations

from playwright.sync_api import Page

# One shared look for every screenshot: red (#e8173c) 4px highlight box,
# 5px curved arrow, bold label in a white rounded pill, drop shadow on both
# arrow and pill so labels stay readable on any background.
OVERLAY_JS = r"""
([marks]) => {
  document.getElementById('kb-overlay')?.remove();
  const W = document.documentElement.scrollWidth, H = document.documentElement.scrollHeight;
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.id = 'kb-overlay';
  svg.setAttribute('width', W); svg.setAttribute('height', H);
  svg.style.cssText = 'position:absolute;left:0;top:0;pointer-events:none;z-index:2147483647';
  // userSpaceOnUse: with the default objectBoundingBox units a perfectly
  // straight (zero-height) arrow gets a zero-height filter region and vanishes.
  svg.innerHTML = `<defs><marker id="kbh" viewBox="0 0 10 10" refX="8" refY="5"
      markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M0,0 L10,5 L0,10 z" fill="#e8173c"/></marker>
      <filter id="kbs" filterUnits="userSpaceOnUse" x="0" y="0" width="${W}" height="${H}">
        <feDropShadow dx="0" dy="3" stdDeviation="3.5" flood-color="#000" flood-opacity="0.45"/>
      </filter></defs>`;
  document.body.appendChild(svg);  // must be in the DOM before getBBox()
  const set = (el, attrs) => Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
  for (const m of marks) {
    // m.text: pick the first m.sel element whose text contains it (for
    // sections that only differ by their heading).
    const el = m.text
      ? [...document.querySelectorAll(m.sel)].find(e => e.textContent.includes(m.text))
      : document.querySelector(m.sel);
    if (!el) throw new Error('no element: ' + m.sel + (m.text ? ' / ' + m.text : ''));
    const r = el.getBoundingClientRect();
    const x = r.left + scrollX - 6, y = r.top + scrollY - 6, w = r.width + 12, h = r.height + 12;
    const rect = document.createElementNS(ns, 'rect');
    set(rect, {x, y, width: w, height: h, rx: 8, fill: 'none', stroke: '#e8173c', 'stroke-width': 4});
    svg.appendChild(rect);
    if (!m.arrow) continue;
    // m.arrow = side the arrow comes FROM; m.dx/m.dy move the label start
    // point to steer it into empty space.
    const cx = x + w / 2, cy = y + h / 2, d = 110, ox = m.dx || 0, oy = m.dy || 0;
    const [sx, sy, ex, ey] = {
      left:  [x - d + ox, cy + 40 + oy, x - 8, cy],
      right: [x + w + d + ox, cy + 40 + oy, x + w + 8, cy],
      below: [cx + 60 + ox, y + h + d + oy, cx, y + h + 8],
      above: [cx + 60 + ox, y - d + oy, cx, y - 8],
    }[m.arrow];
    const p = document.createElementNS(ns, 'path');
    set(p, {d: `M${sx},${sy} Q${(sx + ex) / 2},${sy} ${ex},${ey}`, fill: 'none',
            stroke: '#e8173c', 'stroke-width': 5, 'stroke-linecap': 'round',
            'marker-end': 'url(#kbh)', filter: 'url(#kbs)'});
    svg.appendChild(p);
    if (!m.label) continue;
    const t = document.createElementNS(ns, 'text');
    set(t, {x: m.arrow === 'left' ? sx - 6 : sx + 6, y: sy + 8,
            'text-anchor': m.arrow === 'left' ? 'end' : 'start'});
    t.style.cssText = 'font:700 22px system-ui,sans-serif;fill:#e8173c';
    t.textContent = m.label;
    svg.appendChild(t);
    const b = t.getBBox(), pad = 8;
    const bg = document.createElementNS(ns, 'rect');
    set(bg, {x: b.x - pad, y: b.y - pad / 2, width: b.width + 2 * pad, height: b.height + pad,
             rx: 10, fill: '#fff', stroke: '#e8173c', 'stroke-width': 3, filter: 'url(#kbs)'});
    svg.insertBefore(bg, t);
  }
}
"""

# Formularz z zakładkami (grp_tabs, np. uczelnia): element w nieaktywnej
# zakładce ma zerowy rozmiar — najpierw trzeba pokazać jego zakładkę.
ZAKLADKA_JS = """([sel, text]) => {
    const el = text ? [...document.querySelectorAll(sel)].find(e => e.textContent.includes(text))
                    : document.querySelector(sel);
    if (el && window.grappelli && grappelli.showTabFor) grappelli.showTabFor(el);
    // Zrzut przycisków z paska „Zapisz” (np. „Zapisz i wyślij do PBN”):
    // pasek musi zostać.
    if (el && el.closest('.grp-fixed-footer')) return;
    // Krótszy formularz: przyklejony pasek „Zapisz” wypadałby w środku kadru.
    if (document.querySelector('.grp-tabs') && !document.getElementById('kb-bez-stopki')) {
        const st = document.createElement('style');
        st.id = 'kb-bez-stopki';
        st.textContent = '.grp-fixed-footer{display:none!important}';
        document.head.appendChild(st);
    } }"""


def pokaz_zakladke(page: Page, sel: str, text: str | None = None) -> None:
    """Select the change-form tab holding the element (no-op without tabs)."""
    page.evaluate(ZAKLADKA_JS, [sel, text])


def pokaz_stopke(page: Page) -> None:
    """Bring back the bottom "Zapisz" bar hidden by pokaz_zakladke() (to click it)."""
    page.evaluate("document.getElementById('kb-bez-stopki')?.remove()")


def mark(page: Page, marks: list[dict]) -> None:
    """Draw highlight boxes/arrows/labels. Each mark: sel, text?, arrow?, label?, dx?, dy?"""
    for m in marks:
        if "sel" in m:
            pokaz_zakladke(page, m["sel"], m.get("text"))
    page.evaluate(OVERLAY_JS, [marks])


def page_box(page: Page, sel: str, text: str | None = None) -> dict:
    """Element box in *page* coordinates (bounding_box() is viewport-relative,
    which is wrong for full_page clips once the page has scrolled)."""
    pokaz_zakladke(page, sel, text)
    return page.evaluate(
        """([sel, text]) => {
        const el = text ? [...document.querySelectorAll(sel)].find(e => e.textContent.includes(text))
                        : document.querySelector(sel);
        const r = el.getBoundingClientRect();
        return {x: r.left + scrollX, y: r.top + scrollY, width: r.width, height: r.height}; }""",
        [sel, text],
    )


def bottom_of(page: Page, sel: str, margin: float = 20) -> float:
    box = page_box(page, sel)
    return box["y"] + box["height"] + margin
