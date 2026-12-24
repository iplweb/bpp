"""Lokalny BPP pod adresem „uczelni” (PUBLIC_BPP), także sesja REST API."""

from __future__ import annotations

import base64

from playwright.sync_api import Page

from narzedzia.przegladarka import VIEWPORT, add_init_scripts

# What readers should see as "your university's BPP" in URLs and code snippets.
# Requests to it are proxied to the local stack (see proxy_public_bpp).
PUBLIC_BPP = "https://bpp.twoja-uczelnia.pl"


def proxy_public_bpp(page: Page, base: str) -> None:
    """Answer PUBLIC_BPP requests from the local stack, so screenshots show a
    realistic address instead of http://localhost:PORT. It also keeps every
    request same-scheme (https page -> https "server"), so Chromium's
    mixed-content and local-network checks never trigger."""

    def handle(route):
        local = base + route.request.url[len(PUBLIC_BPP) :]
        resp = route.fetch(url=local)
        body = resp.body().replace(base.encode(), PUBLIC_BPP.encode())
        route.fulfill(response=resp, body=body)

    page.route(PUBLIC_BPP + "/**", handle)


def api_session(page: Page, base: str, user: str | None = None) -> Page:
    """A browser session on the browsable API at PUBLIC_BPP.

    The slot-report endpoints accept HTTP Basic auth only (no session
    cookie), so a logged-in user is passed as an Authorization header."""
    headers = {}
    if user:
        token = base64.b64encode(f"{user}:{user}".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    ctx = page.context.browser.new_context(
        viewport=VIEWPORT,
        device_scale_factor=2,
        locale="pl-PL",
        extra_http_headers=headers,
    )
    add_init_scripts(ctx)
    other = ctx.new_page()
    proxy_public_bpp(other, base)
    # The dev server's live-reload stream never ends; proxying it would leave
    # a route in flight and break closing the context.
    other.route(f"{PUBLIC_BPP}/__dev_reload__/**", lambda route: route.abort())
    return other


def close_api_session(other: Page) -> None:
    other.unroute_all(behavior="ignoreErrors")
    other.context.close()
