"""Ekstrakcja streszczeń (abstract / streszczenie) z body HTML."""

from bs4 import BeautifulSoup, NavigableString, Tag

ABSTRACT_LABELS = {
    "abstract": "en",
    "streszczenie": "pl",
    "streszczenie w języku polskim": "pl",
    "streszczenie w języku angielskim": "en",
    "summary": "en",
}

MIN_ABSTRACT_LENGTH = 20

#: Limity chroniące przed stroną spreparowaną tak, by ekstrakcja trwała
#: kwadratowo długo (zagnieżdżone ``<b>abstract</b><div>…``): każdy tekst
#: czytamy najwyżej do ``MAX_ABSTRACT_LENGTH`` znaków, sprawdzamy najwyżej
#: ``MAX_KANDYDATOW`` nagłówków i zwracamy najwyżej ``MAX_STRESZCZEN``.
MAX_ABSTRACT_LENGTH = 20_000
MAX_DLUGOSC_ETYKIETY = 60
MAX_KANDYDATOW = 500
MAX_STRESZCZEN = 10
#: Ile węzłów drzewa najwyżej oglądamy, czytając etykietę („Abstract”)
#: i treść streszczenia.
MAX_WEZLOW_ETYKIETY = 200
MAX_WEZLOW_TRESCI = 20_000


def _napisy(tag, max_wezlow: int):
    """Napisy z poddrzewa ``tag`` (jak ``tag.strings``), ale po obejrzeniu
    najwyżej ``max_wezlow`` węzłów. Drugi element pary: ``True``, gdy
    poddrzewo było większe i czytanie przerwano.

    Sam limit znaków nie wystarcza: poddrzewo z milionem pustych ``<b>``
    nie ma tekstu, a jego przejście trwa sekundy — dla każdego z
    :data:`MAX_KANDYDATOW` nagłówków."""
    typy = tag.interesting_string_types
    # Własne przejście w głąb zamiast ``tag.descendants``: bs4 przed
    # pierwszym elementem szuka ostatniego potomka, czyli i tak przechodzi
    # całe poddrzewo.
    # Stos iteratorów (nie list dzieci): węzeł z setkami tysięcy dzieci
    # nie jest kopiowany przy każdym wywołaniu.
    stos = [iter(tag.contents)]
    obejrzane = 0
    while stos:
        wezel = next(stos[-1], None)
        if wezel is None:
            stos.pop()
            continue
        if obejrzane >= max_wezlow:
            yield None, True
            return
        obejrzane += 1
        if isinstance(wezel, NavigableString):
            if type(wezel) is typy if isinstance(typy, type) else type(wezel) in typy:
                yield str(wezel), False
        elif isinstance(wezel, Tag):
            stos.append(iter(wezel.contents))


def _tekst_z_limitem(tag, limit: int) -> str | None:
    """``tag.get_text(strip=True)`` czytające najwyżej ``limit`` znaków;
    ``None`` gdy tekst jest dłuższy albo poddrzewo ma więcej niż
    :data:`MAX_WEZLOW_ETYKIETY` węzłów (koszt ograniczony limitami, nie
    rozmiarem poddrzewa)."""
    czesci = []
    dlugosc = 0
    for napis, przerwano in _napisy(tag, MAX_WEZLOW_ETYKIETY):
        if przerwano:
            return None
        kawalek = napis.strip()
        if not kawalek:
            continue
        czesci.append(kawalek)
        dlugosc += len(kawalek)
        if dlugosc > limit:
            return None
    return "".join(czesci)


def _tekst_przyciety(tag, limit: int = MAX_ABSTRACT_LENGTH) -> str:
    """Jak ``get_text(strip=True)``, ale najwyżej ``limit`` znaków
    i :data:`MAX_WEZLOW_TRESCI` obejrzanych węzłów."""
    czesci = []
    dlugosc = 0
    for napis, przerwano in _napisy(tag, MAX_WEZLOW_TRESCI):
        if przerwano:
            break
        kawalek = napis.strip()
        if not kawalek:
            continue
        czesci.append(kawalek)
        dlugosc += len(kawalek)
        if dlugosc >= limit:
            break
    return "".join(czesci)[:limit]


def _extract_body_abstracts(
    soup: BeautifulSoup,
) -> list[dict]:
    """Wyciągnij streszczenia z body HTML.

    Szuka nagłówków (h1-h6, dt, strong, b, label, th)
    pasujących do ABSTRACT_LABELS i pobiera tekst
    z następnego elementu rodzeństwa.
    """
    heading_tags = {"h1", "h2", "h3", "h4", "h5", "h6"}
    label_tags = {"strong", "b", "label"}
    all_tags = heading_tags | label_tags | {"dt", "th"}

    results = []
    seen_texts = set()

    for tag in soup.find_all(all_tags, limit=MAX_KANDYDATOW):
        if len(results) >= MAX_STRESZCZEN:
            break
        text = _tekst_z_limitem(tag, MAX_DLUGOSC_ETYKIETY)
        if text is None:
            continue
        text = text.lower()
        # Usuń dwukropek i białe znaki z końca
        text = text.rstrip(": \t")
        if text not in ABSTRACT_LABELS:
            continue

        language = ABSTRACT_LABELS[text]
        content = _get_abstract_content(tag)

        if not content or len(content) < MIN_ABSTRACT_LENGTH:
            continue

        # Deduplikacja po treści
        if content in seen_texts:
            continue
        seen_texts.add(content)

        results.append({"text": content, "language": language})

    return results


def _get_abstract_content(tag) -> str | None:
    """Pobierz tekst streszczenia z elementu."""
    tag_name = tag.name

    if tag_name == "dt":
        dd = tag.find_next_sibling("dd")
        if dd:
            return _tekst_przyciety(dd)
        return None

    if tag_name == "th":
        return _get_th_content(tag)

    # h1-h6, strong, b, label
    sibling = tag.find_next_sibling()
    if sibling:
        return _tekst_przyciety(sibling)

    # strong/b wewnatrz akapitu -- tekst po tagu
    if tag_name in {"strong", "b"}:
        return _get_inline_tag_trailing_text(tag)

    return None


def _get_th_content(tag) -> str | None:
    """Pobierz tekst z td obok th."""
    td = tag.find_next_sibling("td")
    if not td:
        # Sprobuj w tym samym wierszu
        tr = tag.parent
        if tr and tr.name == "tr":
            td = tr.find("td")
    if td:
        return _tekst_przyciety(td)
    return None


def _get_inline_tag_trailing_text(tag) -> str | None:
    """Pobierz tekst po tagu strong/b w rodzicu."""
    parent = tag.parent
    if not parent:
        return None
    remaining = ""
    found_tag = False
    for child in parent.children:
        if child is tag:
            found_tag = True
            continue
        if found_tag:
            if hasattr(child, "get_text"):
                remaining += _tekst_przyciety(child)
            else:
                remaining += str(child).strip()
            if len(remaining) >= MAX_ABSTRACT_LENGTH:
                remaining = remaining[:MAX_ABSTRACT_LENGTH]
                break
    if remaining.strip():
        return remaining.strip()
    return None
