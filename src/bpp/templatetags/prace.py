import json

from django.template import Library
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from import_common.normalization import normalize_numer_zeszytu

register = Library()


def strip_at_end(ciag, znaki=",."):
    ciag = ciag.strip()
    while ciag:
        if ciag[-1] in znaki:
            ciag = ciag[:-1]
            continue
        break
    return ciag


def strip_at_beginning(ciag, znaki=",."):
    ciag = ciag.strip()
    while ciag:
        if ciag[0] in znaki:
            ciag = ciag[1:]
            continue
        break
    return ciag


def znak_na_koncu(ciag, znak):
    """Wymusza, aby na końcu ciągu znaków był konkretny znak, czyli przecinek
    albo kropka. Wycina wszelkie kropki i przecinki z końca ciągu i stripuje go,
    zwracając
    """
    if ciag is None:
        return

    ciag = strip_at_end(ciag)
    if ciag:
        return ciag + znak
    return ciag


register.filter(znak_na_koncu)


def znak_na_poczatku(ciag, znak):
    """Wymusza, aby na PRZED ciągiem znaków był konkretny znak ORAZ spacja,
    czyli - przykładowo - przecinek albo kropka, jeżeli ciąg jest nie-pusty;
    do tego wycina wszelkie kropki i przecinki z końca i z początku ciągu
    oraz stripuje go.

    Tag używany do uzyskiwania opisu bibliograficznego.
    """
    if ciag is None:
        return ""

    ciag = strip_at_beginning(strip_at_end(ciag))
    if ciag:
        return znak + " " + ciag
    return ciag


register.filter(znak_na_poczatku)


def ladne_numery_prac(arr):
    """Wyświetla ładne numery prac, tzn. tablicę [1, 2, 5, 6, 7, 8, 12]
    przerobi na 1-2, 5-8, 12

    Filtr wykorzystywany do wyświetlania numerków prac w Kronice Uczelni
    """

    # To może być set(), a set() jest nieposortowany
    nu = sorted(arr)

    if not nu:
        return ""

    buf = str(nu[0])
    last_elem = nu[0]
    cont = False

    for elem in nu[1:]:
        if elem == last_elem + 1:
            last_elem = elem
            cont = True
            continue

        if cont:
            buf += "-" + str(last_elem) + ", " + str(elem)
        else:
            buf += ", " + str(elem)

        last_elem = elem
        cont = False

    if cont:
        buf += "-" + str(last_elem)

    return buf


register.filter(ladne_numery_prac)


@register.filter(name="safe_streszczenie")
def safe_streszczenie(value):
    """Wyrenderuj streszczenie bezpiecznie.

    Zamiennik dla ``|safe`` przy treści streszczeń: escape'uje matematyczne
    operatory '<'/'>' wpisane w tekst (np. "<30 IU/dL"), usuwa niedozwolony
    markup (w tym JATS i ewentualny XSS) i oddaje zbalansowany HTML, którego
    minifikator HTML nie zepsuje. Bez tego goły '<' pożerał układ strony.
    """
    from bpp.util import safe_streszczenie_html

    # xss-ok: wynik sanityzacji nh3
    return mark_safe(safe_streszczenie_html(value))


@register.filter(name="safe_szczegoly")
def safe_szczegoly(value):
    """Wyrenderuj pole ``informacje``/``szczegoly``/``uwagi`` bezpiecznie.

    Zamiennik dla ``|safe``: model sanityzuje te pola przy zapisie, ale
    rekordy zapisane wcześniej (albo przez ``QuerySet.update()``) mogą nieść
    niesanityzowany HTML — czyścimy go także przy renderze.
    """
    from bpp.util import safe_html, sanityzuj_jesli_html

    # xss-ok: wynik sanityzacji nh3
    return mark_safe(sanityzuj_jesli_html(value, safe_html) or "")


@register.filter(name="safe_opis")
def safe_opis(value):
    """Wyrenderuj opis edytowany w TinyMCE (np. opis jednostki) bezpiecznie.

    Zamiennik dla ``|safe``; obejmuje też dane zapisane przed wprowadzeniem
    sanityzacji przy zapisie.
    """
    from bpp.util import safe_opis_html, sanityzuj_jesli_html

    # xss-ok: wynik sanityzacji nh3
    return mark_safe(sanityzuj_jesli_html(value, safe_opis_html) or "")


@register.filter(name="safe_tytul")
def safe_tytul(value):
    """Wyrenderuj tytuł publikacji bezpiecznie.

    Zamiennik dla ``|safe`` przy ``tytul``/``tytul_oryginalny``: sanityzuje
    HTML tytułu (wąska allowlista inline — kursywa, pogrubienie, sub/sup),
    usuwając XSS z tytułów pochodzących z importu/zgłoszeń. Stosować jako
    ostatni filtr SANITYZUJĄCY (po ``truncatewords_html``/``znak_na_koncu``).
    Wyjątek: ``oznacz_jezyk`` idzie PO nim — tylko owija wynik, nie wnosi
    treści do sanityzacji.
    """
    from bpp.util import safe_tytul_html

    # xss-ok: wynik sanityzacji nh3
    return mark_safe(safe_tytul_html(value))


@register.filter(name="tekst_bez_html")
def tekst_bez_html(value):
    """Czysty tekst tytułu: bez znaczników HTML i bez encji.

    Dla atrybutów i danych dla skryptów (np. tytuł do udostępnienia) — samo
    ``|striptags`` zostawia encje (``&amp;``), które autoescape uciekałby
    drugi raz. Wynik NIE jest oznaczony jako bezpieczny: autoescape go ucieka.
    """
    from bpp.util import tekst_bez_html as _tekst_bez_html

    return _tekst_bez_html(value)


@register.filter(name="nazwa_pliku_bibtex")
def nazwa_pliku_bibtex(praca):
    """Krótka nazwa pliku .bib (atrybut ``download`` w menu „Udostępnij”);
    ta sama, co w Content-Disposition widoku ``bibtex_view``."""
    from bpp.util import nazwa_pliku_bibtex as _nazwa

    return _nazwa(praca)


class _PolaRekordu(dict):
    """Pola pracy do szablonów strony rekordu: brakujące pole to ``None``.

    Szablony strony rekordu są wspólne dla wszystkich typów publikacji
    i pytają o pola, których dany typ nie ma (np. ``wydawca`` w artykule,
    ``zrodlo`` w książce). Nieudany lookup w szablonie Django jest drogi:
    wyjątek, ``dir()`` całego modelu (setki atrybutów), drugi wyjątek —
    ok. 1,2 ms na stronę lokalnie. Słownik z ``__missing__`` rozwiązuje
    lookup od razu (``obiekt[klucz]`` to pierwsza próba szablonu); wartość
    to ``getattr(praca, nazwa, None)`` zapamiętane na czas renderu.
    """

    __slots__ = ("_praca",)

    def __init__(self, praca):
        super().__init__()
        self._praca = praca

    def __missing__(self, nazwa):
        wartosc = getattr(self._praca, nazwa, None)
        self[nazwa] = wartosc
        return wartosc


@register.filter(name="pola_rekordu")
def pola_rekordu(praca):
    return _PolaRekordu(praca)


@register.simple_tag(takes_context=True)
def metadane_cytowan(context, praca, autorzy, rekord=None):
    """Metadane cytowań rekordu (``bpp.metadane_cytowan.MetadaneCytowan``).

    Wydawnictwo nadrzędne bierzemy wyłącznie z ``nadrzedne_widoczne``
    (kontekst widoku) — bez niego tytuł ukrytej książki nie trafia do
    metadanych rozdziału.
    """
    from bpp.metadane_cytowan import MetadaneCytowan

    return MetadaneCytowan(
        praca,
        autorzy,
        request=context.get("request"),
        nadrzedne=context.get("nadrzedne_widoczne"),
        rekord=rekord,
    )


@register.filter(name="jsonify")
def jsonify(value):
    """Convert a value to a JSON literal for use inside a <script> JSON-LD block.

    Zwraca `mark_safe`, więc autoescaping Django NIE zamieni cudzysłowów
    JSON-a na `&quot;` — to było realnym bugiem: HTML5 nie dekoduje encji
    w treści `<script>`, więc `"headline": &quot;...&quot;` dawało
    niepoprawny JSON-LD (Google go odrzucał).

    Skoro pomijamy autoescaping, sami escapujemy znaki groźne wewnątrz
    `<script>` (`<`, `>`, `&` oraz separatory linii U+2028/U+2029) na
    sekwencje `\\uXXXX` — to wciąż poprawny JSON, a zarazem uniemożliwia
    wyłamanie się z taga przez `</script>` (ochrona przed XSS). Ta sama
    technika co `django.utils.html.json_script`.
    """
    if value is None:
        return mark_safe("null")
    # Handle Django model instances by converting them to string
    if hasattr(value, "_meta"):
        value = str(value)
    result = json.dumps(value, ensure_ascii=False)
    result = (
        result.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace(" ", "\\u2028")
        .replace(" ", "\\u2029")
    )
    # xss-ok: <, >, & zamienione na \uXXXX (jak json_script)
    return mark_safe(result)


#: Wartownik odróżniający „filtr zawołany bez argumentu" od „argument podany,
#: ale uczelni nie dało się ustalić". To NIE to samo: pierwsze zostawia
#: legacy-fallback w metodzie modelu, drugie musi zwrócić brak linku.
_UCZELNIA_NIE_PODANA = object()


def _uczelnia_albo_none(uczelnia):
    """Znormalizuj uczelnię z kontekstu szablonu do ``Uczelnia`` albo ``None``.

    Context processor ``bpp.context_processors.uczelnia`` wstawia do kontekstu
    ``NiezdefiniowanaUczelnia`` (placeholder bez ``pk``), gdy z requestu nie da
    się ustalić uczelni. Dla metod modelu to NIE jest uczelnia — przekazanie go
    dalej wysypałoby render na ``pbn_api_root``. Rozpoznajemy po braku ``pk``.
    """
    if getattr(uczelnia, "pk", None) is None:
        return None
    return uczelnia


@register.filter(name="link_do_pi")
def link_do_pi(praca, uczelnia=_UCZELNIA_NIE_PODANA):
    """Zwróć link do Profilu Instytucji rekordu dla danej uczelni.

    Multi-hosted (audyt uczelnia, track 7b): templejt nie umie podać argumentu
    metodzie, więc filtr przekazuje uczelnię oglądającego (z kontekstu) do
    ``praca.link_do_pi(uczelnia)`` — link wskazuje na PBN-root TEJ uczelni i
    rozwiązuje wiersz ``PublikacjaInstytucji_V2`` otagowany TĄ uczelnią.

    Gdy uczelnia zostaje podana, ale nie da się jej ustalić (placeholder
    ``NiezdefiniowanaUczelnia``), zwracamy brak linku BEZ wołania metody.
    Degradacja do ``link_do_pi(None)`` robiłaby lookup nie zawężony do
    uczelni — a w multi-install dwa wiersze ``PublikacjaInstytucji_V2`` na
    jeden ``objectId`` to stan POPRAWNY, więc ``MultipleObjectsReturned``
    wyzwoliłoby fałszywy alarm do Rollbara i mail do adminów za link, który
    i tak zostanie ukryty.
    """
    method = getattr(praca, "link_do_pi", None)
    if method is None:
        return None

    if uczelnia is _UCZELNIA_NIE_PODANA:
        return method()

    uczelnia = _uczelnia_albo_none(uczelnia)
    if uczelnia is None:
        return None
    return method(uczelnia=uczelnia)


@register.simple_tag(takes_context=True, name="link_do_pbn")
def link_do_pbn(context, obiekt):
    """Zwróć link do rekordu w PBN dla uczelni oglądającego.

    Użycie: ``{% link_do_pbn praca as pbn_url %}``.

    Multi-hosted: szablon nie umie podać argumentu metodzie, więc
    ``{{ praca.link_do_pbn }}`` wołało ją bez uczelni →
    ``get_single_uczelnia_or_none()`` przy >1 uczelni zwraca ``None`` →
    metoda zwraca ``None`` → Django renderuje dosłownie napis ``None``.

    Dlaczego TAG z ``takes_context``, a nie filtr z argumentem ``uczelnia``:
    Django rozwija argumenty filtrów zachłannie i poza blokiem ``try``, więc
    ``{% with x=praca|link_do_pbn:uczelnia %}`` wysypuje się przez
    ``VariableDoesNotExist`` wszędzie tam, gdzie ``uczelnia`` nie ma
    w kontekście. A jest taki render: ``opis_bibliograficzny()`` renderuje
    wariant szablonu kontekstem ``dict(praca=..., links=...)``, bez requestu
    i bez context processorów. Tag czyta kontekst sam, więc brak zmiennej to
    zwykłe „nie ma uczelni", a nie błąd.

    Brak uczelni → ``None`` (szablon ma wtedy nie renderować linku). Dla
    ``opis_bibliograficzny_cache`` to jedyne poprawne zachowanie w
    multi-install: opis jest cache'owany PER REKORD, nie per uczelnia, więc
    link zależny od uczelni oglądającego przeciekłby między tenantami.
    """
    method = getattr(obiekt, "link_do_pbn", None)
    if method is None:
        return None
    return method(uczelnia=_uczelnia_albo_none(context.get("uczelnia")))


@register.simple_tag
def opis_bibliograficzny_cache(pk):
    from bpp.models.cache import Rekord

    try:
        # xss-ok: opis_bibliograficzny_cache sanityzowany przez nh3
        return mark_safe(Rekord.objects.get(pk=pk).opis_bibliograficzny_cache)
    except Rekord.DoesNotExist:
        pass

    return "(brak danych)"


@register.simple_tag
def generate_coins(praca, autorzy):  # noqa
    """Generate COinS (ContextObjects in Spans) metadata for bibliography managers.
    This allows Zotero, Mendeley and other tools to automatically detect and import citations.
    """
    from urllib.parse import quote

    # Build the OpenURL KEV format string
    coins_data = []

    # Context version
    coins_data.append("ctx_ver=Z39.88-2004")

    # Format - determine if it's a book or article
    if hasattr(praca, "charakter_formalny") and praca.charakter_formalny:
        if (
            "książ" in praca.charakter_formalny.nazwa.lower()
            or "book" in praca.charakter_formalny.nazwa.lower()
        ):
            coins_data.append("rft_val_fmt=info:ofi/fmt:kev:mtx:book")
            coins_data.append("rft.genre=book")
        else:
            coins_data.append("rft_val_fmt=info:ofi/fmt:kev:mtx:journal")
            coins_data.append("rft.genre=article")
    else:
        coins_data.append("rft_val_fmt=info:ofi/fmt:kev:mtx:journal")
        coins_data.append("rft.genre=article")

    # Title
    if praca.tytul_oryginalny:
        coins_data.append(f"rft.title={quote(praca.tytul_oryginalny)}")

    # Authors
    if autorzy:
        for autor in autorzy[:5]:  # Limit to first 5 authors for COinS
            if hasattr(autor, "autor"):
                full_name = f"{autor.autor.nazwisko}, {autor.autor.imiona}"
                coins_data.append(f"rft.au={quote(full_name)}")

    # Publication year
    if praca.rok:
        coins_data.append(f"rft.date={praca.rok}")

    # Journal/Source title
    if hasattr(praca, "zrodlo") and praca.zrodlo:
        coins_data.append(f"rft.jtitle={quote(str(praca.zrodlo))}")

    # Volume
    if hasattr(praca, "tom") and praca.tom:
        coins_data.append(f"rft.volume={quote(str(praca.tom))}")

    # Issue
    # „0” = tryb ciągły, nie numer zeszytu (FD#742).
    if nr_zeszytu := normalize_numer_zeszytu(getattr(praca, "nr_zeszytu", None)):
        coins_data.append(f"rft.issue={quote(nr_zeszytu)}")

    # Pages — pierwsza_strona/ostatnia_strona to metody, więc trzeba je
    # wywołać; bez () do title= wyciekał repr bound-methody (FD#420).
    if hasattr(praca, "pierwsza_strona"):
        spage = praca.pierwsza_strona()
        if spage:
            coins_data.append(f"rft.spage={quote(str(spage))}")
    if hasattr(praca, "ostatnia_strona"):
        epage = praca.ostatnia_strona()
        if epage:
            coins_data.append(f"rft.epage={quote(str(epage))}")

    # Identifiers
    if hasattr(praca, "doi") and praca.doi:
        coins_data.append(f"rft_id=info:doi/{quote(praca.doi)}")
    if hasattr(praca, "isbn") and praca.isbn:
        coins_data.append(f"rft.isbn={quote(praca.isbn)}")
    if hasattr(praca, "issn") and praca.issn:
        coins_data.append(f"rft.issn={quote(praca.issn)}")

    # Publisher
    if hasattr(praca, "wydawca") and praca.wydawca:
        coins_data.append(f"rft.pub={quote(str(praca.wydawca))}")

    # Language
    if hasattr(praca, "jezyk") and praca.jezyk:
        lang = praca.jezyk.skrot if hasattr(praca.jezyk, "skrot") else "pl"
        coins_data.append(f"rft.language={quote(str(lang))}")

    # Join all parts with &
    coins_string = "&".join(coins_data)

    # Return the complete COinS span
    # xss-ok: każda wartość przez urllib.parse.quote
    return mark_safe(f'<span class="Z3988" title="{coins_string}"></span>')


def czy_zwijac_liste_autorow(request, uczelnia):
    """Rozstrzyga, czy zwijać długie listy autorów dla danego żądania.

    Kolejność: świadoma preferencja zalogowanego użytkownika (ZAWSZE/NIGDY)
    → ustawienie oglądanej uczelni → domyślnie ``True``. Użytkownik z
    preferencją „jak uczelnia" (oraz anonim / brak żądania) dziedziczy
    ustawienie uczelni.
    """
    from bpp.models.profile import ZwijanieAutorow

    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        pref = user.zwijaj_dlugie_listy_autorow
        if pref == ZwijanieAutorow.ZAWSZE:
            return True
        if pref == ZwijanieAutorow.NIGDY:
            return False
        # DOMYSLNE → dziedziczymy z uczelni (poniżej)
    return bool(getattr(uczelnia, "zwijaj_dlugie_listy_autorow", True))


@register.simple_tag(takes_context=True)
def autorzy_skrocony(context, praca, uczelnia=None):
    """Skrócony widok listy autorów (``autorzy_dla_opisu_skrocony``) z przekazaną
    oglądającą uczelnią, tak by wyróżnienie "naszego" autora było host-aware.

    Metoda modelu nie może dostać argumentu przez ``{% with %}``/``{{ }}``,
    więc owijamy ją w simple_tag wywoływany jako
    ``{% autorzy_skrocony praca uczelnia as box %}``. ``uczelnia`` pochodzi
    z context processora (``Uczelnia.objects.get_for_request``). Zwijanie
    długiej listy jest rozstrzygane per-żądanie (preferencja zalogowanego
    użytkownika nadpisuje ustawienie uczelni) — dlatego ``takes_context``.
    """
    zwijaj = czy_zwijac_liste_autorow(context.get("request"), uczelnia)
    return praca.autorzy_dla_opisu_skrocony(uczelnia=uczelnia, zwijaj=zwijaj)


def _imie_nazwisko_z_tytulem(osoba):
    """„Imię Nazwisko” z tytułem do dymka: po polsku cały tytuł przed
    imieniem („dr Jan Kowalski”), po angielsku wg
    ``Tytul.skroty_przy_nazwisku`` („Prof. Jan Kowalski, PhD”)."""
    tytul = getattr(osoba, "tytul", None)
    przed, po = ("", "")
    if tytul is not None:
        przed, po = tytul.skroty_przy_nazwisku()
        if get_language() != "en":
            przed, po = po, ""
    czesci = [przed, osoba.imiona or "", osoba.nazwisko or ""]
    pelne = " ".join(c for c in czesci if c)
    if pelne and po:
        pelne += ", " + po
    return pelne


def opis_afiliacji_autora(autor):
    """Linie dymka przy nazwisku autora na stronie rekordu (FD#671):
    pełne imię i nazwisko z tytułem naukowym, afiliacja autora W TEJ PRACY
    (jednostka i uczelnia z przypisania autor–rekord, nie bieżące
    zatrudnienie), dyscyplina, jeśli jest, oraz ORCID, jeśli jest.

    Zwraca listę napisów (pusta = nie ma czego pokazać). Czyta wyłącznie
    pola relacji, które strona rekordu ma już dociągnięte (``autor.tytul``,
    ``jednostka``, ``jednostka.uczelnia``, ``dyscyplina_naukowa``) — bez
    dodatkowych zapytań.
    ``getattr`` z domyślnymi wartościami, bo doktorat/habilitacja podsuwają
    sztucznego autora bez części tych pól.
    """
    linie = []
    osoba = getattr(autor, "autor", None)
    if osoba is not None:
        # Na liście autor bywa zapisany z inicjałem — w dymku pełne dane.
        pelne = _imie_nazwisko_z_tytulem(osoba)
        if pelne:
            linie.append(pelne)

    jednostka = getattr(autor, "jednostka", None)
    if jednostka is not None:
        if jednostka.skupia_pracownikow:
            uczelnia = getattr(jednostka, "uczelnia", None)
            miejsce = jednostka.nazwa_wyswietlana
            if uczelnia is not None:
                miejsce = f"{miejsce}, {uczelnia.nazwa_wyswietlana}"
            if getattr(autor, "afiliuje", True):
                linie.append(_("Afiliacja: %(miejsce)s") % {"miejsce": miejsce})
            else:
                linie.append(
                    _("Jednostka: %(miejsce)s (bez afiliacji)") % {"miejsce": miejsce}
                )
        else:
            # Obca jednostka — przypisanie do uczelni byłoby mylące.
            linie.append(
                _("Jednostka: %(miejsce)s") % {"miejsce": jednostka.nazwa_wyswietlana}
            )

    dyscyplina = getattr(autor, "dyscyplina_naukowa", None)
    if dyscyplina is not None:
        tekst = _("Dyscyplina: %(nazwa)s") % {"nazwa": dyscyplina.nazwa_wyswietlana}
        if not getattr(autor, "przypieta", True):
            tekst += " " + _("(odpięta)")
        linie.append(tekst)

    orcid = getattr(osoba, "orcid", None) if osoba is not None else None
    if orcid:
        linie.append(f"ORCID: {orcid}")
    return linie


def _href_autora(autor, links):
    """Adres, do którego prowadzi nazwisko autora na liście (albo ``None``)."""
    from django.urls import reverse

    if links == "admin":
        return reverse("admin:bpp_autor_change", args=[autor.autor.pk])
    if links == "normal" and autor.autor.pokazuj_strone_autora:
        # Autor ze schowaną stroną: samo nazwisko, bez linku do 404.
        return reverse("bpp:browse_autor", args=[autor.autor.slug])
    return None


@register.simple_tag
def autor_nazwa(autor, links="", pokaz_pozycje=False, prefiks="a"):
    """Renderuje pojedynczego autora na liście na stronie rekordu: nazwisko
    (opcjonalnie linkowane do admina/strony autora), z wyróżnieniem "naszego"
    autora oraz opcjonalnym numerem pozycji.

    Zwraca bezpieczny HTML bez otaczających białych znaków — w przeciwieństwie
    do ``{% include %}``, które (przez wymuszony przez pre-commit newline na
    końcu pliku) wstawiało spację przed przecinkiem między autorami.

    Gdy znamy afiliację/dyscyplinę autora w tej pracy, nazwisko dostaje dymek
    (FD#671): widoczny po najechaniu myszą, po przejściu klawiaturą (focus)
    i po stuknięciu (obsługa dotyku w JS strony rekordu), powiązany z
    nazwiskiem przez ``aria-describedby``, więc czytnik ekranu odczyta go
    jako opis. ``prefiks`` rozróżnia identyfikatory dymków, gdy ten sam autor
    jest renderowany na dwóch listach (skróconej i pełnej).
    """
    klasa = "author-name"
    if not links:
        klasa += " praca-mono__author-name"
    if getattr(autor, "czy_nasz", False):
        klasa += " praca-mono__author-name--nasz"

    linie = opis_afiliacji_autora(autor)
    dymek_id = None
    if linie:
        numer = getattr(autor, "pk", None) or getattr(autor, "pozycja", None) or 0
        dymek_id = f"afiliacja-{prefiks}-{numer}"

    tekst = (autor.zapisany_jako or "").upper()
    href = _href_autora(autor, links)

    if href is not None:
        nazwa = format_html('<span class="{}">{}</span>', klasa, tekst)
        if dymek_id:
            nazwa = format_html(
                '<a href="{}" aria-describedby="{}">{}</a>', href, dymek_id, nazwa
            )
        else:
            nazwa = format_html('<a href="{}">{}</a>', href, nazwa)
    elif dymek_id:
        # Bez linku nazwisko musi być osiągalne klawiaturą, żeby dymek dało
        # się otworzyć fokusem.
        nazwa = format_html(
            '<span class="{}" tabindex="0" aria-describedby="{}">{}</span>',
            klasa,
            dymek_id,
            tekst,
        )
    else:
        nazwa = format_html('<span class="{}">{}</span>', klasa, tekst)

    pozycja = getattr(autor, "pozycja", None)
    if pokaz_pozycje and pozycja:
        nazwa = format_html(
            '{} <span class="praca-mono__author-pozycja">({}.)</span>', nazwa, pozycja
        )

    if dymek_id:
        tresc = format_html_join(
            " ", '<span class="author-tip__linia">{}</span>', ((x,) for x in linie)
        )
        nazwa = format_html(
            '<span class="author-tip" data-author-tip>{}'
            '<span class="author-tip__dymek" role="tooltip" id="{}">{}</span>'
            "</span>",
            nazwa,
            dymek_id,
            tresc,
        )
    return nazwa


@register.filter(name="oznacz_jezyk")
def oznacz_jezyk(wartosc, jezyk):
    """Owiń tytuł w ``<span lang="…">`` na podstawie ``Jezyk.kod_bcp47``.

    WCAG 2.2 AA, kryterium 3.1.2 (Language of Parts): tytuł obcojęzyczny na
    stronie ``lang="pl"`` musi nieść własny znacznik języka, inaczej czytnik
    ekranu odczyta go polską fonetyką.

    Gdy kod języka jest pusty (``kod_bcp47`` jest ``blank=True``) albo relacja
    ``jezyk`` nie istnieje, atrybut NIE jest dodawany. ``lang=""`` byłby
    gorszy niż jego brak: pusta wartość znaczy "język nieznany" i unieważnia
    dziedziczenie z ``<html lang="pl">``.

    Stosować jako filtr OSTATNI — po ``safe_tytul``/``safe``, bo te
    sanityzują wąską allowlistą, która ``<span>`` by wycięła.
    """
    kod = getattr(jezyk, "kod_bcp47", None)
    if not kod:
        return wartosc
    return format_html('<span lang="{}">{}</span>', kod, wartosc)
