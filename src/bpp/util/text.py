import html
import re

import lxml.html
import nh3
from django.conf import settings
from django.utils.html import strip_tags
from django.utils.text import slugify
from unidecode import unidecode

non_url = re.compile(r"[^\w-]+")

strip_nonalpha_regex = re.compile(r"\W+")
strip_extra_spaces_regex = re.compile(r"\s\s+")


# Znaki, których XML 1.0 nie dopuszcza w żadnej postaci (nawet jako encje);
# lxml rzuca na nich ``ValueError``.
ZNAKI_NIEDOZWOLONE_W_XML = re.compile(
    r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
)


def usun_znaki_niedozwolone_w_xml(s):
    """Usuń znaki sterujące itp., np. wklejone do tytułu z PDF-a."""
    return ZNAKI_NIEDOZWOLONE_W_XML.sub("", s)


def strip_nonalphanumeric(s):
    """Usuń nie-alfanumeryczne znaki z ciągu znaków"""
    if s is None:
        return

    return strip_nonalpha_regex.sub(" ", s)


def strip_extra_spaces(s):
    if s is None:
        return

    return strip_extra_spaces_regex.sub("", s).strip()


def fulltext_tokenize(s):
    if s is None:
        return

    return [
        elem
        for elem in strip_extra_spaces(strip_nonalphanumeric(strip_tags(s))).split(" ")
        if elem
    ]


def tekst_bez_html(value):
    """Czysty tekst: bez znaczników HTML i bez encji (``&amp;`` → ``&``).

    Wynik nie jest oznaczony jako bezpieczny — w szablonie ucieka go
    autoescape (filtr ``tekst_bez_html`` w ``prace``)."""
    return html.unescape(strip_tags(str(value or "")))


# Krótkie słowa pomijane w nazwie pliku .bib (po transliteracji do ASCII).
_SLOWA_POMIJANE_W_NAZWIE = frozenset(
    "a an and at by do dla for i in na o od of on or oraz po przez the to u w we "
    "z za ze".split()
)
MAKS_DLUGOSC_NAZWY_PLIKU = 60
SLOW_TYTULU_W_NAZWIE = 4


def _ascii_slug(tekst):
    return slugify(unidecode(tekst_bez_html(tekst)))


def nazwa_pliku_bib(nazwisko, rok, tytul, pk):
    """Nazwa pliku BibTeX w stylu menedżerów bibliografii, np.
    ``kowalska-2025-udostepnianie-danych-badawczych-otwarta.bib``.

    ASCII, małe litery, myślniki: nazwisko pierwszego autora, rok i kilka
    pierwszych znaczących słów tytułu; pusty człon jest pomijany, całość
    przycięta do ok. 60 znaków na granicy słowa. Gdy nic nie zostanie —
    ``publikacja-<pk>.bib``."""
    slowa_tytulu = [
        slowo
        for slowo in _ascii_slug(tytul).split("-")
        if slowo and slowo not in _SLOWA_POMIJANE_W_NAZWIE
    ][:SLOW_TYTULU_W_NAZWIE]

    slowa = [
        *_ascii_slug(nazwisko).split("-"),
        *(_ascii_slug(rok).split("-") if rok else []),
        *slowa_tytulu,
    ]
    nazwa = ""
    for slowo in filter(None, slowa):
        kandydat = f"{nazwa}-{slowo}" if nazwa else slowo
        if len(kandydat) > MAKS_DLUGOSC_NAZWY_PLIKU:
            if not nazwa:  # jedno bardzo długie słowo — przycinamy je
                nazwa = kandydat[:MAKS_DLUGOSC_NAZWY_PLIKU]
            break
        nazwa = kandydat
    return f"{nazwa or f'publikacja-{pk}'}.bib"


def nazwa_pliku_bibtex(praca):
    """``nazwa_pliku_bib`` dla rekordu publikacji (pierwszy autor wg
    kolejności; prace doktorskie/habilitacyjne mają jednego ``autor``)."""
    nazwisko = ""
    if hasattr(praca, "autorzy_dla_opisu"):
        pierwszy = next(iter(praca.autorzy_dla_opisu()), None)
        if pierwszy is not None:
            nazwisko = pierwszy.autor.nazwisko
    elif getattr(praca, "autor_id", None):
        nazwisko = praca.autor.nazwisko
    return nazwa_pliku_bib(
        nazwisko,
        getattr(praca, "rok", None),
        getattr(praca, "tytul_oryginalny", ""),
        praca.pk,
    )


def strip_html(s):
    if not s:
        return s

    return lxml.html.fromstring(str(s)).text_content()


def slugify_function(s):
    s = unidecode(strip_html(s)).replace(" ", "-")
    while s.find("--") >= 0:
        s = s.replace("--", "-")
    return non_url.sub("", s)


#: Najwięcej znaków z tytułu w slugu rekordu publikacji (bez ``-<typ>-<id>``).
DLUGOSC_TYTULU_W_SLUGU = 70


def slug_poczatku_tytulu(tytul, max_dlugosc=DLUGOSC_TYTULU_W_SLUGU):
    """Początek tytułu do sluga rekordu: transliteracja jak w
    :func:`slugify_function`, małe litery, najwyżej ``max_dlugosc`` znaków,
    cięte na granicy słowa (jedno bardzo długie słowo — cięte w środku).

    Pusty albo złożony z samych znaków specjalnych tytuł daje ``""``."""
    tytul = (tytul or "").strip()
    if not tytul:
        return ""
    slug = slugify_function(tytul).lower().strip("-_")
    if len(slug) <= max_dlugosc:
        return slug
    if slug[max_dlugosc] in "-_":
        return slug[:max_dlugosc].rstrip("-_")
    przyciety = slug[:max_dlugosc]
    granica = max(przyciety.rfind("-"), przyciety.rfind("_"))
    if granica > 0:
        przyciety = przyciety[:granica]
    return przyciety.rstrip("-_")


def slugify_wydawca(s):
    """Slug wydawcy — jak ``slugify_function``, ale nigdy z samych cyfr.

    Adres ``/bpp/wydawca/<cyfry>/`` jest zarezerwowany dla starych linków
    po pk (301 na adres ze slugiem), więc wydawca o nazwie np. „1984”
    dostaje slug ``wydawca-1984``. Funkcja jest idempotentna (autoslug
    woła ją dwa razy)."""
    if not s or not str(s).strip():
        return ""
    slug = slugify_function(s)
    if slug.isdigit():
        slug = f"wydawca-{slug}"
    return slug


def zrob_cache(t):
    zle_znaki = [
        " ",
        ":",
        ";",
        "-",
        ",",
        "-",
        ".",
        "(",
        ")",
        "?",
        "!",
        "ę",
        "ą",
        "ł",
        "ń",
        "ó",
        "ź",
        "ż",
    ]
    for znak in zle_znaki:
        t = t.replace(znak, "")
    return t.lower()


isbn_regex = re.compile(
    r"^isbn\s*[0-9]*[-| ][0-9]*[-| ][0-9]*[-| ][0-9]*[-| ][0-9]*X?",
    flags=re.IGNORECASE,
)


def wytnij_isbn_z_uwag(uwagi):
    if uwagi is None:
        return

    if uwagi == "":
        return

    if uwagi.lower().find("isbn-10") >= 0 or uwagi.lower().find("isbn-13") >= 0:
        return None

    res = isbn_regex.search(uwagi)
    if res:
        res = res.group()
        isbn = res.replace("ISBN", "").replace("isbn", "").strip()
        reszta = uwagi.replace(res, "").strip()

        while (
            reszta.startswith(".") or reszta.startswith(";") or reszta.startswith(",")
        ):
            reszta = reszta[1:].strip()

        return isbn, reszta


class safe_html_defaults:
    ALLOWED_TAGS = (
        "a",
        "abbr",
        "acronym",
        "b",
        "blockquote",
        "code",
        "em",
        "i",
        "li",
        "ol",
        "strong",
        "ul",
        "font",
        "div",
        "span",
        "br",
        "strike",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "p",
        "table",
        "tr",
        "td",
        "th",
        "thead",
        "tbody",
        "dl",
        "dd",
        "u",
    )

    ALLOWED_ATTRIBUTES = {
        "*": ["class"],
        "a": ["href", "title", "rel"],
        "abbr": ["title"],
        "acronym": ["title"],
        "font": [
            "face",
            "size",
        ],
        "div": [
            "style",
        ],
        "span": [
            "style",
        ],
        "ul": [
            "style",
        ],
    }

    # Atrybut ``style`` przechodzi wyłącznie z właściwościami formatującymi
    # tekst. Właściwości układu (``position``, ``z-index``, ``display``,
    # ``width``, ``margin``…) są usuwane — w polach rekordu (szczegóły,
    # streszczenie) pozwalałyby przykryć stronę rekordu dowolną treścią.
    ALLOWED_STYLE_PROPERTIES = (
        "text-align",
        "color",
        "background-color",
        "font-weight",
        "font-style",
        "font-family",
        "font-size",
        "text-decoration",
        "padding-left",
    )


def _dozwolone_wlasciwosci_stylu():
    return set(
        getattr(
            settings,
            "ALLOWED_STYLE_PROPERTIES",
            safe_html_defaults.ALLOWED_STYLE_PROPERTIES,
        )
    )


def safe_html(html):
    html = html or ""

    ALLOWED_TAGS = getattr(settings, "ALLOWED_TAGS", safe_html_defaults.ALLOWED_TAGS)
    ALLOWED_ATTRIBUTES = getattr(
        settings, "ALLOWED_ATTRIBUTES", safe_html_defaults.ALLOWED_ATTRIBUTES
    )
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        attributes={k: set(v) for k, v in ALLOWED_ATTRIBUTES.items()},
        filter_style_properties=_dozwolone_wlasciwosci_stylu(),
        clean_content_tags=set(),
        link_rel=None,
    )


# Litery greckie wpisywane przez autorów jako pseudo-znaczniki (``<beta>``,
# ``<Delta>``, ``<alfa>``) — to NIE jest HTML, tylko nazwa litery w nawiasach
# ostrokątnych. Bez konwersji sanitizer (nh3) wyrzuciłby je jako nieznany tag,
# gubiąc literę. Zamieniamy je na właściwy znak Unicode ZANIM zadziała nh3.
# Nazwa z wielkiej litery (``<Delta>``) → majuskuła (Δ) tam, gdzie majuskuła
# różni się wizualnie od łacińskiej; inaczej minuskuła.
_GREEK_LOWER = {
    "alfa": "α",
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ε",
    "zeta": "ζ",
    "eta": "η",
    "theta": "θ",
    "iota": "ι",
    "kappa": "κ",
    "lambda": "λ",
    "my": "μ",
    "mu": "μ",
    "ny": "ν",
    "nu": "ν",
    "ksi": "ξ",
    "xi": "ξ",
    "omikron": "ο",
    "omicron": "ο",
    "pi": "π",
    "rho": "ρ",
    "ro": "ρ",
    "sigma": "σ",
    "tau": "τ",
    "ypsilon": "υ",
    "upsilon": "υ",
    "ipsilon": "υ",
    "fi": "φ",
    "phi": "φ",
    "chi": "χ",
    "khi": "χ",
    "psi": "ψ",
    "omega": "ω",
}
_GREEK_UPPER = {
    # tylko majuskuły wizualnie różne od łacińskich
    "gamma": "Γ",
    "delta": "Δ",
    "theta": "Θ",
    "lambda": "Λ",
    "ksi": "Ξ",
    "xi": "Ξ",
    "pi": "Π",
    "sigma": "Σ",
    "fi": "Φ",
    "phi": "Φ",
    "psi": "Ψ",
    "omega": "Ω",
}
_PSEUDO_GREEK_RE = re.compile(
    r"<(" + "|".join(sorted(_GREEK_LOWER, key=len, reverse=True)) + r")>",
    re.IGNORECASE,
)


def zamien_pseudotagi_na_greke(text):
    """Zamień pseudo-znaczniki liter greckich (``<beta>`` → ``β``) na Unicode."""
    if not text or "<" not in text:
        return text or ""

    def _repl(m):
        name = m.group(1)
        low = name.lower()
        if name[:1].isupper() and low in _GREEK_UPPER:
            return _GREEK_UPPER[low]
        return _GREEK_LOWER.get(low, m.group(0))

    return _PSEUDO_GREEK_RE.sub(_repl, text)


class safe_tytul_defaults:
    # Tytuły publikacji: wyłącznie formatowanie inline typowe dla bibliografii —
    # kursywa (nazwy gatunków, obce zwroty), pogrubienie, indeks górny/dolny
    # (wzory: "H<sub>2</sub>O", "CD4<sup>+</sup>", "m<sup>2</sup>") i
    # podkreślenie. Bez linków, tabel, bloków i BEZ atrybutów — tytuł nie ma
    # powodu ich nieść, a ich brak dodatkowo domyka wektory (onerror, style).
    ALLOWED_TAGS = ("i", "em", "b", "strong", "sub", "sup", "u")


def safe_tytul_html(tytul):
    """Zwróć bezpieczny HTML tytułu publikacji.

    Zamiennik dla ``|safe`` przy tytułach (``tytul``/``tytul_oryginalny``),
    które bywają importowane z niezaufanych źródeł (WWW, zgłoszenia anonimowe)
    i renderowane w publicznych widokach. Escape'uje gołe operatory '<'/'>'
    (notacja matematyczna w tytule) i przepuszcza wynik przez nh3 z wąską
    allowlistą inline, usuwając ``<script>``, atrybuty zdarzeń i pozostały XSS.
    Pseudo-znaczniki liter greckich (``<beta>``) są wcześniej zamieniane na
    Unicode (β), a nie wyrzucane jak nieznany tag.

    Sanityzujemy WYŁĄCZNIE gdy tytuł zawiera ``<`` — inaczej zwracamy go bez
    zmian, żeby nh3 nie zakodował podwójnie ``&`` (korupcja danych w
    fulltext/eksporcie).
    """
    if not tytul or "<" not in tytul:
        return tytul

    html = zamien_pseudotagi_na_greke(tytul)
    html = _escape_bare_angle_brackets(html)

    ALLOWED_TAGS = getattr(
        settings, "TYTUL_ALLOWED_TAGS", safe_tytul_defaults.ALLOWED_TAGS
    )
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        attributes={},
        # Usuń także TREŚĆ tych tagów (nie tylko znaczniki), żeby w tytule nie
        # zostawał goły ``alert(1)`` po wyciętym ``<script>``.
        clean_content_tags={"script", "style"},
        link_rel=None,
    )


class safe_opis_bibliograficzny_defaults:
    # Opis bibliograficzny składa się z tytułu (sanityzowanego jak wyżej) oraz
    # inline'owego formatowania cytowania; w wariancie linkowanym niesie też
    # odnośniki autorów (``<a href>``). Dopuszczamy TE SAME tagi co tytuł plus
    # ``<a>`` z samym ``href``/``rel``/``title`` oraz ``<span>`` WYŁĄCZNIE
    # z ``lang`` — bez tagów blokowych, bez ``style``/``class``.
    #
    # ``span``/``lang`` są tu dla WCAG 3.1.2 (Language of Parts): generator
    # opisu owija tytuł obcojęzyczny znacznikiem języka, a bez tego wpisu nh3
    # wyciąłby go i poprawka cicho by nie działała. ``lang`` jest atrybutem
    # deklaratywnym — nie wykonuje kodu, nie ładuje zasobów, nie wpływa na
    # układ; ``span`` bez ``style``/``class`` nie pozwala nadpisać wyglądu.
    ALLOWED_TAGS = safe_tytul_defaults.ALLOWED_TAGS + ("a", "span")
    ALLOWED_ATTRIBUTES = {"a": ["href", "title", "rel"], "span": ["lang"]}


def safe_opis_bibliograficzny_html(html):
    """Zwróć bezpieczny HTML opisu bibliograficznego.

    Opis jest budowany z (potencjalnie niezaufanego) tytułu i renderowany
    ``|safe`` na publicznych stronach oraz cache'owany w
    ``opis_bibliograficzny_cache``. Sanityzujemy wynik złożenia, żeby żaden
    ``<script>`` z tytułu nie przeżył — zachowując kursywę, sub/sup oraz
    odnośniki autorów (``<a href>``). Pseudo-znaczniki liter greckich
    (``<beta>``) są wcześniej zamieniane na Unicode (β).
    """
    html = zamien_pseudotagi_na_greke(html or "")
    html = _escape_bare_angle_brackets(html)
    ALLOWED_TAGS = getattr(
        settings,
        "OPIS_BIBLIOGRAFICZNY_ALLOWED_TAGS",
        safe_opis_bibliograficzny_defaults.ALLOWED_TAGS,
    )
    ALLOWED_ATTRIBUTES = getattr(
        settings,
        "OPIS_BIBLIOGRAFICZNY_ALLOWED_ATTRIBUTES",
        safe_opis_bibliograficzny_defaults.ALLOWED_ATTRIBUTES,
    )
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        attributes={k: set(v) for k, v in ALLOWED_ATTRIBUTES.items()},
        clean_content_tags={"script", "style"},
        link_rel=None,
    )


def sanitize_multiseek_title(value):
    """Sanityzuj tytuł raportu multiseek zapisywany do sesji.

    Wartość jest renderowana ``|safe`` w szablonie tytułu, więc musi być
    oczyszczona z XSS. Wspólne dla AJAX-owego ``update_multiseek_title`` i
    formularza wyszukiwania (``suggested-title``) — obie ścieżki piszą do
    ``session['MULTISEEK_TITLE']`` i muszą sanityzować tak samo.
    """
    if not value:
        return ""
    return nh3.clean(
        value.replace("\r\n", "\n").replace("\n", "<br/>"),
        tags=set(getattr(settings, "ALLOWED_TAGS", [])) | {"hr", "p", "br"},
        clean_content_tags=set(),
        link_rel=None,
    )


# Streszczenia (abstrakty) bywają importowane z zewnętrznych źródeł (Crossref,
# PBN) i mieszają prawdziwy markup (JATS/HTML) z matematycznymi operatorami
# porównania wpisanymi wprost w tekst ("<30 IU/dL", "ct<or ≥15K", ">= 1%").
# Pojedynczy "goły" '<' bez zamykającego '>' (np. "<30IU/dL ...") sprawia, że
# parser HTML — a w produkcji minifikator django-minify-html — połyka wszystko
# aż do następnego '>', niszcząc układ strony (regresja: tekst streszczenia
# pożerał prawą kolumnę rekordu i całość zlewała się w jedną kolumnę). Dlatego
# najpierw escape'ujemy gołe nawiasy ostrokątne, a dopiero potem czyścimy resztę
# sanitizerem nh3.
#
# Znacznik uznajemy za poprawny tylko gdy ma nazwę i zamykający '>' bez '<' w
# środku oraz albo NIE ma atrybutów (``<sup>``, ``</sup>``, ``<br/>``), albo
# zawiera prawdziwy atrybut z '=' (``<jats:italic toggle="yes">``). Proza typu
# ``<b and c>`` tych warunków nie spełnia, więc jej '<' trafia do encji zamiast
# otwierać element (brak fałszywego pogrubienia i utraty tekstu).
_WELL_FORMED_TAG_RE = re.compile(r"</?[a-zA-Z][\w:-]*(?:\s+[^<>]*=[^<>]*)?\s*/?>")


def _escape_bare_angle_brackets(text):
    """Escape '<'/'>' które nie tworzą poprawnego, domkniętego znacznika."""
    out = []
    pos = 0
    for m in _WELL_FORMED_TAG_RE.finditer(text):
        start, end = m.span()
        out.append(text[pos:start].replace("<", "&lt;").replace(">", "&gt;"))
        out.append(text[start:end])
        pos = end
    out.append(text[pos:].replace("<", "&lt;").replace(">", "&gt;"))
    return "".join(out)


# FD#739: CrossRef podaje streszczenia w JATS (``<jats:title>Abstract</jats:title>
# <jats:p>…</jats:p>``, ``<jats:italic>``). W BPP zostaje oryginał (inaczej
# każde porównanie z CrossRef pokazywałoby różnicę); znaczniki zdejmujemy przy
# wysyłce do PBN i przy porównaniu. Nagłówek „Abstract” na początku jest zbędny
# (to tylko podpis sekcji); nagłówki części streszczenia strukturalnego
# („Background”, „Methods”) zostają jako osobne akapity.
# Nagłówek może stać w otwierających elementach (``<jats:abstract>``,
# ``<jats:sec>`` — tak bywa w danych CrossRef) i być sformatowany
# (``<jats:title><jats:bold>Abstract</jats:bold>:</jats:title>``). Bez tego
# „Abstract” szedłby do PBN jako pierwszy akapit, a porównanie z tym samym
# tekstem z PBN pokazywałoby różnicę (recenzja PR 1495).
_JATS_NAGLOWEK_RE = re.compile(
    r"^\s*(?:<(?:jats:)?(?:abstract|sec)\b[^<>]*>\s*)*<(?:jats:)?title\b[^<>]*>\s*"
    r"(?:<[a-zA-Z][^<>]*>\s*)*(?:abstract|summary|streszczenie)\s*[.:]?\s*"
    r"(?:</[a-zA-Z][^<>]*>\s*)*[.:]?\s*</(?:jats:)?title\s*>",
    re.IGNORECASE,
)
# Indeks górny: po samym zdjęciu znaczników „10<sup>3</sup>” zmieniłoby się
# w „103” — inną liczbę. To samo dla wzoru MathML ``<mml:msup>``.
_JATS_INDEKS_GORNY_RE = re.compile(
    r"<(?:jats:)?sup\b[^<>]*>(.*?)</(?:jats:)?sup\s*>", re.IGNORECASE | re.DOTALL
)
_MATHML_POTEGA_RE = re.compile(
    r"<(?:mml:)?msup\b[^<>]*>\s*<(?:mml:)?(\w+)\b[^<>]*>(.*?)</(?:mml:)?\1\s*>"
    r"(.*?)</(?:mml:)?msup\s*>",
    re.IGNORECASE | re.DOTALL,
)
# Ułamek MathML: bez tego licznik i mianownik skleiłyby się w jedną liczbę.
_MATHML_ULAMEK_RE = re.compile(
    r"<(?:mml:)?mfrac\b[^<>]*>\s*<(?:mml:)?(\w+)\b[^<>]*>(.*?)</(?:mml:)?\1\s*>"
    r"(.*?)</(?:mml:)?mfrac\s*>",
    re.IGNORECASE | re.DOTALL,
)
# ``<jats:alternatives>`` niesie ten sam wzór dwa razy (TeX i MathML) —
# zostawiamy MathML, inaczej wzór w tekście byłby zdublowany.
_JATS_TEX_RE = re.compile(
    r"<(?:jats:)?tex-math\b[^<>]*>.*?</(?:jats:)?tex-math\s*>",
    re.IGNORECASE | re.DOTALL,
)
_ZNAKI_INDEKSU = "0123456789+-\u2212=()"
_ZNAKI_INDEKSU_GORNEGO = str.maketrans(_ZNAKI_INDEKSU, "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾")


def _bez_znacznikow(tekst):
    return "".join(html.unescape(_WELL_FORMED_TAG_RE.sub("", tekst)).split())


def _jako_indeks_gorny(tresc):
    """Treść indeksu górnego w czystym tekście.

    Cyfry i znaki mają odpowiedniki w Unicode (``10³``, ``Ca²⁺``, ``10⁻⁶``).
    Gdy są w niej też inne znaki, ale jest cyfra (``3.5``, przypisy ``1,2``),
    zapis ``^(3.5)`` — liczba nie może zlać się z poprzedzającą. Same litery
    (``19<sup>th</sup>``, ®, TM) to zwykły tekst: „19th” czyta się poprawnie,
    a „19^(th)” byłoby dziwne."""
    if not tresc:
        return ""
    if all(z in _ZNAKI_INDEKSU for z in tresc):
        return tresc.translate(_ZNAKI_INDEKSU_GORNEGO)
    if any(z.isdigit() for z in tresc):
        return f"^({tresc})"
    return tresc


def _indeks_gorny(m):
    return _jako_indeks_gorny(_bez_znacznikow(m.group(1)))


def _potega_mathml(m):
    return _bez_znacznikow(m.group(2)) + _jako_indeks_gorny(_bez_znacznikow(m.group(3)))


def _ulamek_mathml(m):
    return f"{_bez_znacznikow(m.group(2))}/{_bez_znacznikow(m.group(3))}"


# Koniec akapitu, tytułu, sekcji i elementu listy — inaczej sąsiednie
# elementy listy bez ``<jats:p>`` skleiłyby się w jedno słowo.
_JATS_KONIEC_AKAPITU_RE = re.compile(
    r"</(?:jats:)?(?:p|title|sec|list-item)\s*>|<(?:jats:)?(?:break|br)\s*/?>",
    re.IGNORECASE,
)


def streszczenie_bez_jats(tekst):
    """Streszczenie w JATS (z CrossRef) jako czysty tekst: bez znaczników,
    z encjami zamienionymi na znaki, akapity rozdzielone pustą linią.

    Indeks górny (także potęga i ułamek MathML) zapisywany jest tak, żeby nie
    zmienić liczb (``10³``, ``1/2``). Tekst bez znaczników ``<jats:…>`` zwracany jest bez zmian — np.
    streszczenia z PBN z zakodowanym HTML-em mają wrócić do PBN takie, jakie
    przyszły. Usuwane są tylko poprawne, domknięte znaczniki — „p <0,05” czy
    „<30 IU/dL” w treści zostają (ta sama reguła co przy wyświetlaniu)."""
    if not tekst or "<jats:" not in str(tekst):
        return tekst
    tekst = _JATS_NAGLOWEK_RE.sub("", str(tekst))
    tekst = _JATS_TEX_RE.sub("", tekst)
    tekst = _MATHML_POTEGA_RE.sub(_potega_mathml, tekst)
    tekst = _MATHML_ULAMEK_RE.sub(_ulamek_mathml, tekst)
    tekst = _JATS_INDEKS_GORNY_RE.sub(_indeks_gorny, tekst)
    tekst = _JATS_KONIEC_AKAPITU_RE.sub("\n\n", tekst)
    tekst = html.unescape(_WELL_FORMED_TAG_RE.sub("", tekst))
    akapity = (" ".join(a.split()) for a in re.split(r"\n\s*\n", tekst))
    return "\n\n".join(a for a in akapity if a)


# Streszczenia z PBN potrafią nieść HTML zakodowany jako tekst, np.
# ``<ns3:p>&lt;p style="..."&gt;&lt;span&gt;...`` (wydawca wkleił HTML z Worda
# w swoim panelu, a PBN zapisał go jako tekst). W bazie zostaje oryginał (inaczej
# rekord wyglądałby na „zmienione streszczenie” przy porównaniu z PBN); do
# wyświetlenia rozkodowujemy go, a sanityzacja robi resztę.
_ZAKODOWANY_ZNACZNIK_RE = re.compile(r"&lt;/?[a-zA-Z][\w:-]*(?:\s|/?&gt;)")


def rozkoduj_zakodowany_html(tekst):
    """Rozkoduj HTML zapisany jako tekst (``&lt;p&gt;`` → ``<p>``).

    Tylko gdy w tekście jest zakodowany znacznik; zwykłe encje (``&lt;30``,
    ``&amp;``) bez znaczników zostają nietknięte. Wynik NIE jest bezpieczny:
    musi przejść przez sanityzację (``safe_streszczenie_html``) albo zdjęcie
    znaczników (``tekst_bez_html``).
    """
    if tekst and _ZAKODOWANY_ZNACZNIK_RE.search(tekst):
        return html.unescape(tekst)
    return tekst


class safe_streszczenie_defaults:
    # Te same tagi co `safe_html`, plus sub/sup typowe dla notacji naukowej
    # (np. "CD4<sup>+</sup>", "H<sub>2</sub>O", "m<sup>2</sup>").
    ALLOWED_TAGS = safe_html_defaults.ALLOWED_TAGS + ("sub", "sup")


class safe_biogram_defaults:
    # Biogram autora jest treścią blokową (akapity, nagłówki, listy, linki),
    # więc dozwolony zestaw jest znacznie szerszy niż globalny ``safe_html``.
    # Świadomie pomijamy ``img`` (tracking-piksele / mixed content) oraz
    # ``style``/``class`` (spoofing wyglądu strony) — można dodać później.
    ALLOWED_TAGS = (
        "p",
        "br",
        "hr",
        "strong",
        "b",
        "em",
        "i",
        "u",
        "strike",
        "sub",
        "sup",
        "a",
        "ul",
        "ol",
        "li",
        "blockquote",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "code",
        "pre",
        "table",
        "thead",
        "tbody",
        "tr",
        "td",
        "th",
        "dl",
        "dt",
        "dd",
    )
    ALLOWED_ATTRIBUTES = {"a": ["href", "title"]}


def safe_biogram_html(html):
    """Zwróć bezpieczny HTML biogramu autora.

    W odróżnieniu od ``safe_html``: (a) bogatszy zestaw tagów blokowych,
    (b) ``clean_content_tags`` usuwa treść ``script``/``style`` (nie zostawia
    jej jako tekst), (c) linki dostają ``rel="nofollow noopener noreferrer"``.
    """
    html = html or ""

    ALLOWED_TAGS = getattr(
        settings, "BIOGRAM_ALLOWED_TAGS", safe_biogram_defaults.ALLOWED_TAGS
    )
    ALLOWED_ATTRIBUTES = getattr(
        settings, "BIOGRAM_ALLOWED_ATTRIBUTES", safe_biogram_defaults.ALLOWED_ATTRIBUTES
    )
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        attributes={k: set(v) for k, v in ALLOWED_ATTRIBUTES.items()},
        clean_content_tags={"script", "style"},
        link_rel="nofollow noopener noreferrer",
    )


class safe_opis_defaults:
    # Opisy edytowane w TinyMCE (opis jednostki, tytuł strony głównej
    # i deklaracja dostępności uczelni): te same tagi blokowe co biogram plus
    # ``h1``, neutralne kontenery ``div``/``span`` oraz obrazki (wtyczka
    # ``image`` edytora). ``style`` jest dopuszczony wyłącznie z bezpiecznymi
    # właściwościami (wyrównanie, kolory, wcięcie); bez ``class``, bez
    # ``iframe``/``video`` (wtyczka ``media``) i bez atrybutów zdarzeń.
    ALLOWED_TAGS = safe_biogram_defaults.ALLOWED_TAGS + ("h1", "div", "span", "img")
    ALLOWED_ATTRIBUTES = {
        "*": ["style"],
        "a": ["href", "title"],
        "img": ["src", "alt", "title", "width", "height"],
    }
    ALLOWED_STYLE_PROPERTIES = (
        "text-align",
        "color",
        "background-color",
        "padding-left",
        "text-decoration",
    )


def safe_opis_html(html):
    """Zwróć bezpieczny HTML opisu edytowanego w TinyMCE.

    Usuwa ``<script>``/``<style>`` wraz z treścią, atrybuty zdarzeń oraz
    niedozwolone schematy URL (np. ``javascript:``) w ``href``/``src``.
    """
    html = html or ""

    ALLOWED_TAGS = getattr(
        settings, "OPIS_ALLOWED_TAGS", safe_opis_defaults.ALLOWED_TAGS
    )
    ALLOWED_ATTRIBUTES = getattr(
        settings, "OPIS_ALLOWED_ATTRIBUTES", safe_opis_defaults.ALLOWED_ATTRIBUTES
    )
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        attributes={k: set(v) for k, v in ALLOWED_ATTRIBUTES.items()},
        filter_style_properties=set(safe_opis_defaults.ALLOWED_STYLE_PROPERTIES),
        clean_content_tags={"script", "style"},
        link_rel="nofollow noopener noreferrer",
    )


def sanityzuj_jesli_html(value, sanitizer=safe_html):
    """Przepuść ``value`` przez ``sanitizer`` tylko, gdy zawiera znacznik.

    Wartość bez ``<`` nie może nieść znacznika HTML, więc zwracamy ją bez
    zmian (także ``None``) — tanio i bez zamiany ``&`` na ``&amp;`` przy
    każdym zapisie (korupcja danych w eksporcie i wyszukiwaniu).
    """
    if not value or "<" not in value:
        return value
    return sanitizer(value)


def safe_streszczenie_html(html):
    """Zwróć bezpieczny, zbalansowany HTML streszczenia.

    0. Rozkodowuje HTML zapisany jako tekst (``rozkoduj_zakodowany_html``),
       oryginał w bazie zostaje bez zmian.
    1. Escape'uje gołe operatory porównania '<'/'>' z treści streszczenia, aby
       nie były interpretowane jako początek znacznika (i nie psuły układu
       strony w minifikatorze).
    2. Przepuszcza wynik przez nh3: usuwa niedozwolone tagi (w tym JATS,
       zachowując ich tekst) oraz potencjalny XSS, oddając poprawny HTML.
    """
    html = _escape_bare_angle_brackets(rozkoduj_zakodowany_html(html or ""))

    ALLOWED_TAGS = getattr(
        settings,
        "STRESZCZENIE_ALLOWED_TAGS",
        safe_streszczenie_defaults.ALLOWED_TAGS,
    )
    ALLOWED_ATTRIBUTES = getattr(
        settings, "ALLOWED_ATTRIBUTES", safe_html_defaults.ALLOWED_ATTRIBUTES
    )
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        attributes={k: set(v) for k, v in ALLOWED_ATTRIBUTES.items()},
        filter_style_properties=_dozwolone_wlasciwosci_stylu(),
        clean_content_tags=set(),
        link_rel=None,
    )
