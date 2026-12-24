"""Sesje przeglądarki: okno, skrypty startowe, logowanie.

``_hide_pbn_queue_message`` przestawia punkt wejścia przed każdym scenariuszem:
zawsze przez moduł (``przegladarka._hide_pbn_queue_message = …``), nigdy przez
``from … import``, bo to by zmieniło tylko lokalną kopię.
"""

from __future__ import annotations

from playwright.sync_api import Page

from narzedzia.dane_demo import DEMO_USER

VIEWPORT = {"width": 1280, "height": 800}

# The Freshdesk "Pomoc" launcher floats over whatever we're explaining.
# #pbn-automaty-stan: stan automatów PBN, tylko na lokalnej instancji
# (settings/local.py) — użytkownik go nie zobaczy.
HIDE_HELP_LAUNCHER = (
    "document.addEventListener('DOMContentLoaded', () => {"
    " const s = document.createElement('style');"
    " s.textContent = '#freshworks-container, #launcher-frame, #bppSupportButton,"
    " #pbn-automaty-stan { display: none !important }';"
    " document.head.appendChild(s); });"
)

# bin/zrzuty/dane/pbn.py leaves records in the PBN export queue of the demo
# editor, so every page shows him "W kolejce na wysłanie do PBN czeka …".
# Only the PBN scenario is about it; everywhere else it is noise, removed here.
HIDE_PBN_QUEUE_MESSAGE = r"""
(() => {
  const TEKST = 'W kolejce na wysłanie do PBN czeka';
  const usun = () => {
    // admin: server-rendered list items; site: messages added by JS
    for (const el of document.querySelectorAll(
        'ul.grp-messagelist > li, .callout, .alert-box, [data-closable]')) {
      if (el.textContent.includes(TEKST) && !el.querySelector('.callout, li')) {
        const lista = el.parentElement;
        el.remove();
        if (lista && lista.matches('ul.grp-messagelist') && !lista.children.length)
          lista.remove();
      }
    }
  };
  document.addEventListener('DOMContentLoaded', () => {
    usun();
    new MutationObserver(usun).observe(document.body, {childList: true, subtree: true});
  });
})();
"""

# Scenarios that keep that message (main() switches it per scenario).
SCENARIOS_WITH_PBN_QUEUE_MESSAGE = {"pbn-wysylka-i-synchronizacja"}
_hide_pbn_queue_message = True


def add_init_scripts(ctx) -> None:
    ctx.add_init_script(HIDE_HELP_LAUNCHER)
    if _hide_pbn_queue_message:
        ctx.add_init_script(HIDE_PBN_QUEUE_MESSAGE)


def login(page: Page, base: str, user: str = DEMO_USER) -> None:
    url = f"{base}/accounts/login/"
    # With institutional login (OIDC/Microsoft) on, this URL bounces to the
    # identity provider; the BPP form then lives under /accounts/login/local/.
    if page.request.get(url, max_redirects=0).status in (301, 302):
        url = f"{base}/accounts/login/local/"
    page.goto(url)
    page.fill("input[name=username]", user)
    page.fill("input[name=password]", user)  # demo accounts: password == login
    page.locator("form [type=submit]").first.click()
    page.wait_for_load_state("networkidle")
    if "/accounts/login/" in page.url:
        raise SystemExit(
            f"Login as {user!r} failed - create the demo account first "
            "(docs/deweloper/zrzuty-ekranu.md)."
        )
    close_cookie_banner(page)


def close_cookie_banner(page: Page) -> None:
    """The cookie banner would cover the lower part of every full-page shot."""
    agree = page.get_by_role("button", name="Zgadzam się")
    if agree.count():
        agree.first.click()


def new_session(page: Page, base: str, user: str | None = None) -> Page:
    """A separate browser session: anonymous (user=None) or logged in as user."""
    ctx = page.context.browser.new_context(
        viewport=VIEWPORT, device_scale_factor=2, locale="pl-PL"
    )
    add_init_scripts(ctx)
    other = ctx.new_page()
    if user:
        login(other, base, user)
    else:
        other.goto(f"{base}/")
        other.wait_for_load_state("networkidle")
        close_cookie_banner(other)
    return other
