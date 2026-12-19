"""FD 669: angielska wersja publicznej części BPP z przełącznikiem PL / EN.

Język wybiera się ciasteczkiem (``django_bpp.jezyk``). Bez wyboru strona
jest po polsku — także gdy przeglądarka prosi o angielski
(``Accept-Language``). Panel admina zostaje po polsku zawsze.
"""

import re
from pathlib import Path

import pytest
from babel.messages.pofile import read_po
from django.conf import settings
from django.core.management import call_command
from django.urls import reverse

KATALOG_EN = Path(settings.BASE_DIR) / "locale" / "en" / "LC_MESSAGES"


def _ustaw_jezyk(client, kod):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = kod


def _html_lang(tresc):
    znalezione = re.search(r"<html[^>]*\blang=\"([a-z-]+)\"", tresc)
    assert znalezione, "brak atrybutu lang w <html>"
    return znalezione.group(1)


@pytest.fixture
def strona_glowna(client, uczelnia):
    def pobierz(jezyk=None, **naglowki):
        if jezyk:
            _ustaw_jezyk(client, jezyk)
        odpowiedz = client.get("/", **naglowki)
        assert odpowiedz.status_code == 200
        return odpowiedz.content.decode("utf-8")

    return pobierz


# --- Przełącznik i ciasteczko --------------------------------------------------


@pytest.mark.django_db
def test_set_language_ustawia_ciasteczko_i_wraca_na_next(client, uczelnia):
    odpowiedz = client.post(
        reverse("set_language"), {"language": "en", "next": "/bpp/autorzy/"}
    )
    assert odpowiedz.status_code == 302
    assert odpowiedz["Location"] == "/bpp/autorzy/"
    assert odpowiedz.cookies[settings.LANGUAGE_COOKIE_NAME].value == "en"


@pytest.mark.django_db
def test_set_language_dziala_bez_tokenu_csrf(uczelnia):
    """Formularz przełącznika nie ma tokenu (strony publiczne są cache'owane)."""
    from django.test import Client

    klient = Client(enforce_csrf_checks=True)
    odpowiedz = klient.post(reverse("set_language"), {"language": "en", "next": "/"})
    assert odpowiedz.status_code == 302
    assert odpowiedz.cookies[settings.LANGUAGE_COOKIE_NAME].value == "en"


@pytest.mark.django_db
def test_set_language_nie_przekierowuje_poza_serwis(client, uczelnia):
    odpowiedz = client.post(
        reverse("set_language"),
        {"language": "en", "next": "https://zly.example.com/"},
    )
    assert odpowiedz.status_code == 302
    assert "zly.example.com" not in odpowiedz["Location"]


@pytest.mark.django_db
def test_set_language_przez_get_z_odnosnika(client, uczelnia):
    odpowiedz = client.get(
        reverse("set_language"), {"language": "en", "next": "/bpp/autorzy/"}
    )
    assert odpowiedz.status_code == 302
    assert odpowiedz["Location"] == "/bpp/autorzy/"
    ciasteczko = odpowiedz.cookies[settings.LANGUAGE_COOKIE_NAME]
    assert ciasteczko.value == "en"
    assert int(ciasteczko["max-age"]) > 30 * 24 * 60 * 60


@pytest.mark.django_db
def test_set_language_nieznany_jezyk_nie_ustawia_ciasteczka(client, uczelnia):
    odpowiedz = client.get(reverse("set_language"), {"language": "xx", "next": "/"})
    assert odpowiedz.status_code == 302
    assert settings.LANGUAGE_COOKIE_NAME not in odpowiedz.cookies


@pytest.mark.django_db
def test_set_language_prefetch_nie_zmienia_jezyka(client, uczelnia):
    """Pobieranie z wyprzedzeniem (najechanie kursorem) nie ustawia języka."""
    odpowiedz = client.get(
        reverse("set_language"),
        {"language": "en", "next": "/"},
        HTTP_SEC_PURPOSE="prefetch",
    )
    assert odpowiedz.status_code == 204
    assert settings.LANGUAGE_COOKIE_NAME not in odpowiedz.cookies


def _czesci(html):
    """Teksty części przełącznika (``span.bpp-jezyk__<część>``)."""
    return dict(re.findall(r'<span class="bpp-jezyk__([a-z-]+)">([^<]*)</span>', html))


def _identyfikatory_masek(tresc):
    return re.findall(r'<mask id="([^"]+)"', tresc)


def _przelaczniki(tresc):
    """Wszystkie wystąpienia przełącznika (pasek tytułowy i pasek menu)."""
    return [
        k.split(">", 1)[1].split("</ul>")[0]
        for k in tresc.split('class="dropdown menu bpp-jezyk"')[1:]
    ]


@pytest.mark.django_db
def test_przelacznik_na_stronie_glownej(strona_glowna):
    tresc = strona_glowna()
    przelaczniki = _przelaczniki(tresc)
    # Telefon (pasek tytułowy) i komputer (pasek menu, obok trybu kolorów).
    assert len(przelaczniki) == 2
    adres = reverse("set_language")
    for przelacznik in przelaczniki:
        # Jeden przycisk: w wersji polskiej prowadzi do angielskiej.
        assert f'href="{adres}?language=en&amp;next=/"' in przelacznik
        assert "language=pl" not in przelacznik
        assert 'lang="en"' in przelacznik
        assert 'hreflang="en"' in przelacznik
        assert 'rel="nofollow"' in przelacznik
        assert 'aria-label="English"' in przelacznik
        # Wszystkie części wariantów z konfiguratora wyglądu; które widać,
        # decyduje CSS. Treść odnośnika jest ukryta przed czytnikiem
        # (nazwę daje aria-label), bieżący język — cały.
        assert _czesci(przelacznik) == {
            "kod": "EN",
            "nazwa": "English",
            "biezacy-kod": "PL",
        }
        assert 'class="bpp-jezyk__wnetrze" aria-hidden="true"' in przelacznik
        assert 'class="bpp-jezyk__biezacy" tabindex="-1" aria-hidden="true"' in (
            przelacznik
        )
        # Flaga jako tło z CSS-a (emoji flag nie działają na Windows).
        assert 'class="bpp-jezyk__flaga bpp-jezyk__flaga--en"' in przelacznik
        assert "<form" not in przelacznik
    # Przełącznika nie ma już w menu górnym.
    assert 'class="bpp-przelacznik-jezyka"' not in tresc


@pytest.mark.django_db
def test_przelacznik_ma_unikalne_maski_svg(strona_glowna):
    """Dwie kopie (telefon, komputer): maska z ukrytej kopii nie zadziała."""
    maski = _identyfikatory_masek(strona_glowna())
    assert len(maski) == 6
    assert len(set(maski)) == 6
    assert "bpp-jezyk-segment-telefon" in maski
    assert "bpp-jezyk-segment-komputer" in maski


@pytest.mark.django_db
def test_przelacznik_wraca_na_te_sama_strone(client, uczelnia):
    odpowiedz = client.get("/bpp/autorzy/?litera=A")
    przelacznik = _przelaczniki(odpowiedz.content.decode("utf-8"))[0]
    assert "language=en&amp;next=/bpp/autorzy/%3Flitera%3DA" in przelacznik


@pytest.mark.django_db
def test_przelacznik_po_angielsku_prowadzi_do_polskiej(strona_glowna):
    tresc = strona_glowna("en")
    # Bieżący język dla CSS-a (kolejność „PL | EN” w wariancie segmentu).
    assert tresc.count('class="dropdown menu bpp-jezyk" data-jezyk="en"') == 2
    for przelacznik in _przelaczniki(tresc):
        assert "language=pl&amp;next=/" in przelacznik
        assert "language=en" not in przelacznik
        assert 'lang="pl"' in przelacznik
        assert 'aria-label="Polski"' in przelacznik
        assert _czesci(przelacznik) == {
            "kod": "PL",
            "nazwa": "Polski",
            "biezacy-kod": "EN",
        }
        assert 'class="bpp-jezyk__flaga bpp-jezyk__flaga--pl"' in przelacznik


# --- Język strony --------------------------------------------------------------


@pytest.mark.django_db
def test_html_lang_domyslnie_pl(strona_glowna):
    assert _html_lang(strona_glowna()) == "pl"


@pytest.mark.django_db
def test_html_lang_en_z_ciasteczka(strona_glowna):
    assert _html_lang(strona_glowna("en")) == "en"


@pytest.mark.django_db
def test_accept_language_ignorowany(strona_glowna):
    """Bez wyboru w przełączniku zostaje polski, nawet dla angielskiej przeglądarki."""
    tresc = strona_glowna(HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
    assert _html_lang(tresc) == "pl"


@pytest.mark.django_db
def test_nieznany_jezyk_w_ciasteczku_daje_polski(strona_glowna):
    assert _html_lang(strona_glowna("xx")) == "pl"


@pytest.mark.django_db
def test_admin_zawsze_po_polsku(admin_client):
    _ustaw_jezyk(admin_client, "en")
    odpowiedz = admin_client.get("/admin/")
    assert odpowiedz.status_code == 200
    assert _html_lang(odpowiedz.content.decode("utf-8")) == "pl"


# --- Plik tłumaczeń ------------------------------------------------------------


def test_plik_en_ma_angielskie_liczby_mnogie():
    with (KATALOG_EN / "django.po").open("rb") as plik:
        katalog = read_po(plik)
    assert katalog.plural_forms == "nplurals=2; plural=(n != 1);"


def test_plik_en_kompiluje_sie_bez_bledow_formatu(tmp_path, monkeypatch, settings):
    """Każde tłumaczenie z ``python-format`` ma te same zmienne co msgid."""
    with (KATALOG_EN / "django.po").open("rb") as plik:
        katalog = read_po(plik)
    # Wpisy „fuzzy” nie trafiają do .mo, więc ich nie sprawdzamy.
    bledy = [
        (wpis.id, bledy_wpisu)
        for wpis, bledy_wpisu in katalog.check()
        if "fuzzy" not in wpis.flags
    ]
    assert bledy == []

    # Kompilujemy KOPIĘ (chdir), żeby nie ruszać .mo w drzewie źródeł.
    monkeypatch.chdir(tmp_path)
    kopia = tmp_path / "locale" / "en" / "LC_MESSAGES"
    kopia.mkdir(parents=True)
    (kopia / "django.po").write_bytes((KATALOG_EN / "django.po").read_bytes())
    settings.LOCALE_PATHS = [str(tmp_path / "locale")]
    call_command("compilemessages", locale=["en"], verbosity=0)
    assert (kopia / "django.mo").stat().st_size > 0


# --- Wspólne elementy strony (menu, stopka, okno wyszukiwania) ----------------


@pytest.mark.django_db
def test_wspolne_elementy_po_angielsku(strona_glowna):
    tresc = strona_glowna("en")
    for tekst in (
        "Skip to main content",
        "Main navigation",
        "> browse</a>",
        "authors</a>",
        "units</a>",
        "Global search",
        "How to search?",
        ">licences</a>",
        "Bibliography of Staff Publications (BPP)",
    ):
        assert tekst in tresc, tekst


@pytest.mark.django_db
def test_wspolne_elementy_po_polsku_bez_zmian(strona_glowna):
    for tresc in (strona_glowna(), strona_glowna("pl")):
        for tekst in (
            "Przejdź do głównej zawartości",
            "Główna nawigacja",
            "> przeglądaj</a>",
            "autorzy</a>",
            "jednostki</a>",
            "Wyszukiwanie globalne",
            "Jak wyszukiwać?",
        ):
            assert tekst in tresc, tekst
        assert "Skip to main content" not in tresc


@pytest.mark.parametrize(
    "jezyk,lemat,liczba,oczekiwane",
    [
        ("en", "jednostka", "mnoga", "units"),
        ("en", "wydział", None, "faculty"),
        ("en", "Katedra", "mnoga", "departments"),
        ("en", "coś-nieznanego", None, "coś-nieznanego"),
        ("pl", "jednostka", "mnoga", "jednostki"),
    ],
)
def test_odmiana_zalezna_od_jezyka(jezyk, lemat, liczba, oczekiwane):
    from django.template import Context, Template
    from django.utils import translation

    szablon = Template(
        '{% load odmiana %}{% odmien lemat "mianownik" liczba=liczba %}'
        if liczba
        else '{% load odmiana %}{% odmien lemat "mianownik" %}'
    )
    with translation.override(jezyk):
        wynik = szablon.render(Context({"lemat": lemat, "liczba": liczba}))
    assert wynik == oczekiwane
