"""Minifikacja HTML-a stron produkcyjnych.

HTML i CSS minifikuje ``minify-html``. JavaScript wpisany w stronę — osobno
``rjsmin``, bo ``minify-html`` nie tylko skraca, ale PRZEPISUJE składnię na
najnowszą i nie da się tego wyłączyć: ``if (a) { a = null; }`` zamienia na
``a&&=null``. Przeglądarki sprzed ES2021 (Chrome < 85, Safari < 14) odrzucają
wtedy cały blok ``<script>`` — na bpp.umlub.pl psuło to globalne wyszukiwanie
i formularz multiseek. ``rjsmin`` usuwa wyłącznie komentarze i białe znaki.
"""

import re

import minify_html
import rjsmin

# keep_input_type_text_attr: Foundation 6 stylizuje <input> selektorem
# input[type="text"]; bez atrybutu (minifier usuwa go jako domyślny
# per HTML5) selektor się nie dopasowuje i pole traci styling.
# keep_closing_tags: treści z BD (np. <jats:p> w abstraktach) po zrzuceniu
# opcjonalnych </li>, </p> łamią DOM i rozbijają layout (m.in. stopkę).
# minify_js=False: patrz docstring modułu.
MINIFY_ARGS = {
    "minify_css": True,
    "minify_js": False,
    "keep_input_type_text_attr": True,
    "keep_closing_tags": True,
}

# Wartości atrybutu ``type``, przy których treść <script> jest JavaScriptem.
# Reszta (application/json, ld+json, szablony) zostaje nietknięta.
TYPY_JS = {"", "text/javascript", "application/javascript", "module"}

_RE_NAZWA = re.compile(r"/?[a-z][^\s/>]*", re.IGNORECASE)
_RE_KONIEC_LUB_CUDZYSLOW = re.compile(r"""[>"']""")

# Elementy z surową treścią: napis „<script>” w środku nie jest skryptem.
_SUROWE = {"script", "style", "textarea", "title", "noscript", "template"}
_RE_ZAMKNIECIE = {
    nazwa: re.compile(rf"</{nazwa}(?=[\s/>])", re.IGNORECASE) for nazwa in _SUROWE
}

_RE_SRC = re.compile(r"(?:^|\s)src\s*=", re.IGNORECASE)
_RE_TYPE = re.compile(
    r"""(?:^|\s)type\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>"']+))""", re.IGNORECASE
)


def _czy_javascript(atrybuty):
    if _RE_SRC.search(atrybuty):
        return False
    typ = _RE_TYPE.search(atrybuty)
    wartosc = next((g for g in typ.groups() if g is not None), "") if typ else ""
    return wartosc.strip().lower() in TYPY_JS


def _zagniezdzony_szablon(js):
    """Czy w ``${…}`` jest kolejny literał szablonowy (backtick).

    ``rjsmin`` bierze wewnętrzny backtick za koniec zewnętrznego literału
    i może uciąć dalszy kod. W razie wątpliwości lepiej odpowiedzieć „tak”:
    skrypt zostanie wtedy po prostu niezminifikowany.
    """
    if "${" not in js:
        # Bez ``${`` pętla niżej nigdy nie wchodzi w ``${…}`` — wynik to
        # zawsze False. Skrót oszczędza przejście znak po znaku w Pythonie
        # po każdym skrypcie (formularz publikacji w adminie: ~30 skryptów,
        # kilka ms na odpowiedź).
        return False
    glebokosc = 0  # zero = poza ${…}
    i = 0
    while i < len(js):
        if glebokosc:
            if js[i] == "`":
                return True
            glebokosc += (js[i] == "{") - (js[i] == "}")
        elif js.startswith("${", i):
            glebokosc = 1
            i += 1
        i += 1
    return glebokosc > 0


def _koniec_znacznika(html, pozycja):
    """Indeks za ``>`` zamykającym znacznik albo -1 (``>`` w cudzysłowie pomija)."""
    while True:
        m = _RE_KONIEC_LUB_CUDZYSLOW.search(html, pozycja)
        if m is None:
            return -1
        if m[0] == ">":
            return m.end()
        domkniecie = html.find(m[0], m.end())
        if domkniecie < 0:
            return -1
        pozycja = domkniecie + 1


def _skrypty(html):
    """Zakresy ``(atrybuty, początek, koniec)`` treści elementów ``<script>``.

    Skaner jest liniowy: każde nieudane szukanie (niedomknięty komentarz,
    cudzysłów, element) kończy przegląd, a reszta dokumentu zostaje bez zmian.
    Wyrażenie regularne byłoby tu kwadratowe — streszczenia i treść artykułów
    trafiają na stronę jako HTML, więc złośliwy fragment wieszałby serwer.
    """
    pozycja = 0
    while (pozycja := html.find("<", pozycja)) >= 0:
        if html.startswith("<!--", pozycja):
            koniec = html.find("-->", pozycja + 4)
            if koniec < 0:
                return
            pozycja = koniec + 3
            continue

        nazwa = _RE_NAZWA.match(html, pozycja + 1)
        if nazwa is None:  # np. „<30 IU/dL” w streszczeniu
            pozycja += 1
            continue
        tresc = _koniec_znacznika(html, nazwa.end())
        if tresc < 0:
            return
        pozycja = tresc

        element = nazwa[0].lower()
        if element in _SUROWE:
            zamkniecie = _RE_ZAMKNIECIE[element].search(html, tresc)
            if zamkniecie is None:
                return
            if element == "script":
                yield html[nazwa.end() : tresc - 1], tresc, zamkniecie.start()
            # Sam znacznik zamykający (także „</script x>”) zje następny obrót.
            pozycja = zamkniecie.start()


def minifikuj_js_inline(html):
    """Skróć skrypty inline w ``html`` bez zmiany ich składni."""
    czesci, skopiowane = [], 0
    for atrybuty, poczatek, koniec in _skrypty(html):
        js = html[poczatek:koniec]
        if not _czy_javascript(atrybuty) or _zagniezdzony_szablon(js):
            continue
        czesci += [html[skopiowane:poczatek], rjsmin.jsmin(js)]
        skopiowane = koniec
    czesci.append(html[skopiowane:])
    return "".join(czesci)


def minifikuj_html(html, **argumenty):
    """Zminifikuj kompletny dokument HTML (argumenty jak ``minify_html``)."""
    return minify_html.minify(minifikuj_js_inline(html), **(argumenty or MINIFY_ARGS))


#: Atrybut odpowiedzi: treść jest już zminifikowana — middleware ma jej nie
#: ruszać. Ustawia go ``cache_publiczny``, który minifikuje stronę raz, przed
#: zapisem do cache'a, zamiast przy każdym trafieniu.
ZMINIFIKOWANA = "_bpp_html_zminifikowany"


def powinna_byc_zminifikowana(request, response):
    """Czy ``response`` to kompletny dokument HTML do minifikacji."""
    if getattr(response, ZMINIFIKOWANA, False):
        return False
    # HTMX swap-uje fragmenty przez hx-swap="innerHTML"; minify-html jest
    # zaprojektowane do pełnych dokumentów (z <html>/<body>) i na samych
    # fragmentach potrafi rozjechać strukturę DOM (m.in. usuwa puste
    # elementy, restrukturyzuje listy). Skutek: stopka strony lądowała
    # między pagerem a tabelą po htmx-owym refreshu /pbn_export_queue.
    if request.headers.get("HX-Request") == "true":
        return False
    # Dalej — te same warunki co ``MinifyHtmlMiddleware.should_minify``.
    resolver_match = getattr(request, "resolver_match", None)
    return (
        not getattr(response, "streaming", False)
        and (
            resolver_match is None
            or getattr(resolver_match.func, "should_minify_html", True)
        )
        and response.get("Content-Encoding", "") == ""
        and response.get("Content-Type", "").split(";", 1)[0] == "text/html"
    )


def minifikuj_odpowiedz(request, response, argumenty=None):
    """Zminifikuj ``response`` w miejscu (o ile to dokument HTML) i oznacz ją
    jako zminifikowaną."""
    if not powinna_byc_zminifikowana(request, response):
        return
    tresc = response.content.decode(response.charset)
    response.content = minifikuj_html(tresc, **(argumenty or MINIFY_ARGS))
    if "Content-Length" in response:
        response["Content-Length"] = len(response.content)
    setattr(response, ZMINIFIKOWANA, True)
