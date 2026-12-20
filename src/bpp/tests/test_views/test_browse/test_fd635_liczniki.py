"""FD#635 — liczniki na stronie głównej uczelni.

Administrator wybiera liczniki w Uczelni (``liczniki_strony_glownej``),
wygląd — w konfiguratorze wyglądu (opcja ``liczniki_styl``; strona renderuje
markup wszystkich wersji, CSS motywu pokazuje jedną). Domyślnie liczników
nie ma. Liczby dotyczą tylko bieżącej uczelni, pomijają rekordy o statusach
korekty ukrytych w podglądzie, a liczniki z wartością 0 nie są pokazywane.
"""

import re

import pytest
from denorm import denorms
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from bpp import liczniki_strony_glownej as L
from bpp.models import Jednostka, Uczelnia, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from bpp.views.browse import get_uczelnia_context_data

WSZYSTKIE = [klucz for klucz, _ in L.LICZNIKI_CHOICES]
NBSP = "\u00a0"


def _liczniki(uczelnia):
    dane = L.liczniki_do_szablonu(
        get_uczelnia_context_data(uczelnia)["liczniki_policzone"]
    )
    if dane is None:
        return {}
    return {x["klucz"]: x["wartosc"] for x in dane["lista"]}


def _strona_glowna(client, uczelnia):
    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200
    return res.content.decode("utf-8")


def _widoczne_jednostki(uczelnia):
    return Jednostka.objects.filter(uczelnia=uczelnia, widoczna=True).count()


def _praca(model, autor, jednostka, **kw):
    pub = baker.make(model, **kw)
    pub.dodaj_autora(
        autor, jednostka, zapisany_jako="X", afiliuje=jednostka.skupia_pracownikow
    )
    return pub


def _tekst(html):
    """HTML → tekst bez znaczników i z pojedynczymi spacjami."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(html))).strip()


# --- odmiana i zdania --------------------------------------------------------


@pytest.mark.parametrize(
    "liczba,forma",
    [
        (1, "publikacja"),
        (2, "publikacje"),
        (4, "publikacje"),
        (5, "publikacji"),
        (11, "publikacji"),
        (12, "publikacji"),
        (14, "publikacji"),
        (21, "publikacji"),
        (22, "publikacje"),
        (24, "publikacje"),
        (25, "publikacji"),
        (112, "publikacji"),
        (122, "publikacje"),
        (2452, "publikacje"),
        (0, "publikacji"),
    ],
)
def test_odmiana_liczebnika(liczba, forma):
    assert (
        L.odmiana_liczebnika(liczba, "publikacja", "publikacje", "publikacji") == forma
    )


def test_formatuj_liczbe():
    assert L.formatuj_liczbe(7) == "7"
    assert L.formatuj_liczbe(12345) == f"12{NBSP}345"
    assert L.formatuj_liczbe(1234567) == f"1{NBSP}234{NBSP}567"


def _po_kluczu(jez="pl", **liczby):
    """Liczniki jak z ``liczniki_do_szablonu`` — z podanych wartości."""
    wartosci = dict(liczby)
    lata = wartosci.pop("lata", None)
    wynik = {}
    for klucz in wartosci:
        x = L._licznik(klucz, wartosci, jez)
        if x:
            wynik[klucz] = x
    if lata:
        wynik["lata"] = L._licznik("lata", {"rok_od": lata[0], "rok_do": lata[1]}, jez)
    return wynik


def _zdanie(jez="pl", **liczby):
    p = _po_kluczu(jez, **liczby)
    return " ".join(
        t
        for t in (
            _tekst(L.zdanie_o_publikacjach(p, jez)),
            _tekst(L.zdanie_o_strukturze(p, jez)),
        )
        if t
    ).replace(NBSP, " ")


@pytest.mark.parametrize(
    "liczby,oczekiwane",
    [
        (
            dict(rekordy=2452, lata=(2003, 2027), artykuly=1330, ksiazki=1121),
            "Baza obejmuje 2 452 publikacje z lat 2003–2027, w tym 1 330 "
            "artykułów i 1 121 książek i rozdziałów.",
        ),
        (dict(rekordy=1), "Baza obejmuje 1 publikację."),
        (
            dict(rekordy=12, lata=(2020, 2020)),
            "Baza obejmuje 12 publikacji z roku 2020.",
        ),
        (
            dict(artykuly=22, doktoraty=1, habilitacje=3),
            "Baza obejmuje 22 artykuły, 1 pracę doktorską i 3 prace habilitacyjne.",
        ),
        (dict(lata=(1990, 2025)), "Baza obejmuje publikacje z lat 1990–2025."),
        (
            dict(autorzy=1, jednostki=1, zrodla=1, wydawcy=1),
            "Znajdziesz w niej 1 autora, 1 jednostkę, 1 czasopismo i 1 wydawcę.",
        ),
        (
            dict(rekordy=5, autorzy=164, jednostki=43),
            "Baza obejmuje 5 publikacji. Znajdziesz w niej 164 autorów i 43 jednostki.",
        ),
        (dict(zrodla=281), "Znajdziesz w niej 281 czasopism."),
        # Zero nie trafia do zdania.
        (dict(rekordy=7, ksiazki=0), "Baza obejmuje 7 publikacji."),
        (dict(rekordy=0), ""),
    ],
)
def test_zdanie_gramatyczne_dla_podzbioru(liczby, oczekiwane):
    assert _zdanie(**liczby) == oczekiwane


@pytest.mark.parametrize(
    "liczby,oczekiwane",
    [
        (
            dict(rekordy=2452, lata=(2003, 2027), artykuly=1330, ksiazki=1121),
            "The database covers 2,452 publications from 2003–2027, including "
            "1,330 articles and 1,121 books and chapters.",
        ),
        (dict(rekordy=1), "The database covers 1 publication."),
        (
            dict(rekordy=12, lata=(2020, 2020)),
            "The database covers 12 publications from 2020.",
        ),
        (
            dict(artykuly=22, doktoraty=1, habilitacje=3),
            "The database covers 22 articles, 1 doctoral thesis and "
            "3 habilitation theses.",
        ),
        (
            dict(lata=(1990, 2025)),
            "The database covers publications from 1990–2025.",
        ),
        (
            dict(autorzy=1, jednostki=1, zrodla=1, wydawcy=1),
            "It includes 1 author, 1 unit, 1 journal and 1 publisher.",
        ),
        (
            dict(rekordy=5, autorzy=164, jednostki=43),
            "The database covers 5 publications. It includes 164 authors and 43 units.",
        ),
        (dict(rekordy=0), ""),
    ],
)
def test_zdanie_po_angielsku(liczby, oczekiwane):
    assert _zdanie("en", **liczby) == oczekiwane


def test_jezyk_strony():
    with translation.override("en"):
        assert L.jezyk() == "en"
    with translation.override("en-gb"):
        assert L.jezyk() == "en"
    with translation.override("pl"):
        assert L.jezyk() == "pl"


def test_liczniki_do_szablonu_w_jezyku_strony():
    """Te same liczby z cache'a dają teksty w języku bieżącego żądania."""
    policzone = {
        "klucze": [L.REKORDY, L.AUTORZY, L.LATA],
        "wartosci": {L.REKORDY: 2452, L.AUTORZY: 1, "rok_od": 2003, "rok_do": 2027},
    }
    with translation.override("pl"):
        pl = L.liczniki_do_szablonu(policzone)
    with translation.override("en"):
        en = L.liczniki_do_szablonu(policzone)

    assert pl["naglowek"] == "Baza w liczbach"
    assert en["naglowek"] == "Database in numbers"
    assert [x["opis"] for x in pl["lista"]] == ["publikacje", "autor", "lata"]
    assert [x["opis"] for x in en["lista"]] == ["publications", "author", "years"]
    assert [x["tytul"] for x in en["lista"]] == ["Publications", "Authors", "Years"]
    assert en["po_kluczu"][L.REKORDY]["wartosc"] == "2,452"
    assert pl["po_kluczu"][L.REKORDY]["wartosc"] == f"2{NBSP}452"
    assert _tekst(en["zdanie"]) == (
        "The database covers 2,452 publications from 2003–2027. It includes 1 author."
    )
    assert L.liczniki_do_szablonu(None) is None


def test_etykiety_po_angielsku_dla_kazdego_licznika():
    """Każdy licznik ma tytuł i obie formy po angielsku."""
    assert set(L.WYGLAD_EN) == set(WSZYSTKIE)
    for klucz in WSZYSTKIE:
        if klucz == L.LATA:
            continue
        assert L._licznik(klucz, {klucz: 1}, "en")["opis"] == L.WYGLAD_EN[klucz][1]
        assert L._licznik(klucz, {klucz: 7}, "en")["opis"] == L.WYGLAD_EN[klucz][2]


def test_etykiety_odmienione():
    p = _po_kluczu(rekordy=2452, autorzy=164, jednostki=43, zrodla=281, wydawcy=2)
    assert {k: v["opis"] for k, v in p.items()} == {
        "rekordy": "publikacje",
        "autorzy": "autorów",
        "jednostki": "jednostki",
        "zrodla": "czasopism",
        "wydawcy": "wydawców",
    }


# --- strona główna ------------------------------------------------------------


@pytest.mark.django_db
def test_domyslnie_brak_licznikow(client, uczelnia):
    assert Uczelnia.objects.get(pk=uczelnia.pk).liczniki_strony_glownej == []
    assert get_uczelnia_context_data(uczelnia)["liczniki_policzone"] is None
    content = _strona_glowna(client, uczelnia)
    assert "uczelnia__liczniki" not in content
    assert "liczniki-kafle" not in content


@pytest.fixture
def uczelnia_z_licznikami(uczelnia, autor_jan_kowalski, jednostka, zrodlo):
    wydawca = baker.make("bpp.Wydawca")
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2018, zrodlo=zrodlo)
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2021, zrodlo=zrodlo)
    _praca(Wydawnictwo_Zwarte, autor_jan_kowalski, jednostka, rok=2020, wydawca=wydawca)
    denorms.flush()
    uczelnia.liczniki_strony_glownej = WSZYSTKIE
    uczelnia.pokazuj_tylko_jednostki_nadrzedne = False
    uczelnia.save()
    return uczelnia


@pytest.mark.django_db
def test_wszystkie_wersje_w_html(client, uczelnia_z_licznikami):
    """Markup każdej z sześciu wersji jest na stronie (CSS pokazuje jedną)."""
    content = _strona_glowna(client, uczelnia_z_licznikami)
    tekst = _tekst(content).replace(NBSP, " ")
    n = len(_liczniki(uczelnia_z_licznikami))

    # 1. karty, 3. pasek, 6. pigułki — odmienione etykiety, linki
    for wersja in ("karty", "pasek", "pigulki"):
        assert f'class="liczniki liczniki-{wersja}' in content
    assert f"liczniki-karty--n{n}" in content
    assert content.count('class="liczniki-karty__karta"') == n
    autorzy = reverse("bpp:browse_autorzy")
    assert f'href="{autorzy}" class="liczniki-karty__karta"' in content
    assert f'href="{autorzy}" class="liczniki-pasek__pozycja"' in content
    assert f'href="{autorzy}" class="liczniki-pigulki__pigulka"' in content
    assert "3 publikacje" in tekst
    # 4. zdanie
    assert '<p class="liczniki liczniki-zdanie">' in content
    assert (
        "Baza obejmuje 3 publikacje z lat 2018–2021, w tym 2 artykuły i 1 książkę "
        "lub rozdział. Znajdziesz w niej 1 autora, "
    ) in tekst
    assert "1 czasopismo i 1 wydawcę." in tekst
    # 5. duża liczba z proporcjami artykuły / książki
    assert 'class="liczniki liczniki-duza' in content
    assert "liczniki-duza__proporcje" in content
    assert 'style="width: 67%"' in content
    # 2. w kafelkach — liczby w kaflach i zdanie nad nimi
    assert content.count('class="liczniki-kafle__liczba') == 5
    assert 'liczniki-kafle__liczba--lata">2018–2021<' in content
    assert '<p class="liczniki liczniki-kafle">' in content


@pytest.mark.django_db
def test_cache_kontekstu_bez_tekstow(uczelnia_z_licznikami):
    """Kontekst strony głównej (cache wspólny dla PL i EN) trzyma same
    liczby — teksty powstają przy każdym żądaniu w jego języku."""
    kontekst = get_uczelnia_context_data(uczelnia_z_licznikami)
    assert "liczniki" not in kontekst
    policzone = kontekst["liczniki_policzone"]
    assert policzone["klucze"] == WSZYSTKIE
    assert all(isinstance(v, int) or v is None for v in policzone["wartosci"].values())


@pytest.mark.django_db
def test_strona_glowna_uczelni_i_korzen(client, uczelnia_z_licznikami):
    """Liczniki są i na stronie uczelni, i pod „/” (ten sam szablon)."""
    tekst = _tekst(_strona_glowna(client, uczelnia_z_licznikami))
    assert "Baza obejmuje 3 publikacje" in tekst.replace(NBSP, " ")
    res = client.get("/")
    assert res.status_code == 200
    assert 'aria-label="Baza w liczbach"' in res.content.decode("utf-8")


@pytest.mark.django_db
def test_zera_ukryte_we_wszystkich_wersjach(client, uczelnia_z_licznikami):
    content = _strona_glowna(client, uczelnia_z_licznikami)
    # Brak prac doktorskich i habilitacyjnych — nigdzie ich nie ma.
    assert "doktorsk" not in content
    assert "habilitacyj" not in content
    assert ">0<" not in content


@pytest.mark.django_db
def test_kafel_wydzialy_bez_liczby_jednostek(client, uczelnia_z_licznikami):
    """Kafel „Wydziały” nie dostaje liczby jednostek (to inna liczba)."""
    uczelnia_z_licznikami.kafel_wydzialy_zamiast_jednostek = True
    uczelnia_z_licznikami.save()
    content = _strona_glowna(client, uczelnia_z_licznikami)
    assert content.count('class="liczniki-kafle__liczba') == 4


@pytest.mark.django_db
def test_wartosci_licznikow(
    uczelnia, autor_jan_kowalski, jednostka, obca_jednostka, zrodlo
):
    wydawca = baker.make("bpp.Wydawca")
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2018, zrodlo=zrodlo)
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2021, zrodlo=zrodlo)
    _praca(Wydawnictwo_Zwarte, autor_jan_kowalski, jednostka, rok=2020, wydawca=wydawca)
    # Autor zapisany tylko na jednostkę obcą nie jest „autorem z uczelni”.
    obcy = baker.make("bpp.Autor", nazwisko="Obcy", imiona="Ktoś")
    _praca(Wydawnictwo_Zwarte, obcy, obca_jednostka, rok=2019, wydawca=wydawca)
    baker.make(
        "bpp.Praca_Doktorska",
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        rok=2015,
    )
    denorms.flush()
    uczelnia.liczniki_strony_glownej = WSZYSTKIE
    uczelnia.pokazuj_tylko_jednostki_nadrzedne = False
    uczelnia.save()

    wynik = _liczniki(uczelnia)

    assert wynik[L.REKORDY] == "5"
    assert wynik[L.ARTYKULY] == "2"
    assert wynik[L.KSIAZKI] == "2"
    assert wynik[L.DOKTORATY] == "1"
    assert L.HABILITACJE not in wynik  # zero — pominięte
    assert wynik[L.AUTORZY] == "1"
    assert wynik[L.ZRODLA] == "1"
    assert wynik[L.WYDAWCY] == "1"
    assert wynik[L.LATA] == "2015–2021"
    assert wynik[L.JEDNOSTKI] == str(_widoczne_jednostki(uczelnia))


@pytest.mark.django_db
def test_kolejnosc_z_choices(uczelnia, autor_jan_kowalski, jednostka):
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2020)
    denorms.flush()
    uczelnia.liczniki_strony_glownej = [L.LATA, L.REKORDY]
    uczelnia.save()
    assert list(_liczniki(uczelnia)) == [L.REKORDY, L.LATA]


@pytest.mark.django_db
def test_bez_rekordow_brak_licznikow(uczelnia):
    uczelnia.liczniki_strony_glownej = [L.LATA, L.REKORDY]
    uczelnia.save()
    assert _liczniki(uczelnia) == {}


@pytest.mark.django_db
def test_ukryte_statusy_wykluczone(
    uczelnia, autor_jan_kowalski, jednostka, przed_korekta, zrodlo
):
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2020)
    _praca(
        Wydawnictwo_Ciagle,
        autor_jan_kowalski,
        jednostka,
        rok=2031,
        zrodlo=zrodlo,
        status_korekty=przed_korekta,
    )
    denorms.flush()
    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)
    uczelnia.liczniki_strony_glownej = [L.REKORDY, L.ARTYKULY, L.ZRODLA, L.LATA]
    uczelnia.save()

    assert _liczniki(uczelnia) == {
        L.REKORDY: "1",
        L.ARTYKULY: "1",
        L.LATA: "2020",
    }


@pytest.mark.django_db
def test_autorzy_tylko_z_widocznych_prac(
    uczelnia, autor_jan_kowalski, jednostka, przed_korekta
):
    _praca(
        Wydawnictwo_Ciagle,
        autor_jan_kowalski,
        jednostka,
        status_korekty=przed_korekta,
    )
    denorms.flush()
    uczelnia.liczniki_strony_glownej = [L.AUTORZY]
    uczelnia.save()
    assert _liczniki(uczelnia) == {L.AUTORZY: "1"}

    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)
    assert _liczniki(uczelnia) == {}


@pytest.mark.django_db
def test_izolacja_uczelni(
    uczelnia1,
    uczelnia2,
    autor_uczelnia1,
    autor_uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
):
    zrodlo1 = baker.make("bpp.Zrodlo")
    zrodlo2 = baker.make("bpp.Zrodlo")
    _praca(
        Wydawnictwo_Ciagle,
        autor_uczelnia1,
        jednostka_uczelnia1,
        rok=2010,
        zrodlo=zrodlo1,
    )
    for rok in (1990, 2025):
        _praca(
            Wydawnictwo_Ciagle,
            autor_uczelnia2,
            jednostka_uczelnia2,
            rok=rok,
            zrodlo=zrodlo2,
        )
    _praca(
        Wydawnictwo_Zwarte,
        autor_uczelnia2,
        jednostka_uczelnia2,
        rok=2000,
        wydawca=baker.make("bpp.Wydawca"),
    )
    baker.make("bpp.Jednostka", uczelnia=uczelnia2, nazwa="Dodatkowa U2")
    denorms.flush()
    for u in (uczelnia1, uczelnia2):
        u.liczniki_strony_glownej = WSZYSTKIE
        u.pokazuj_tylko_jednostki_nadrzedne = False
        u.save()

    wynik1 = _liczniki(uczelnia1)
    assert wynik1[L.REKORDY] == "1"
    assert wynik1[L.ARTYKULY] == "1"
    assert L.KSIAZKI not in wynik1
    assert L.WYDAWCY not in wynik1
    assert wynik1[L.AUTORZY] == "1"
    assert wynik1[L.ZRODLA] == "1"
    assert wynik1[L.LATA] == "2010"
    assert wynik1[L.JEDNOSTKI] == str(_widoczne_jednostki(uczelnia1))

    wynik2 = _liczniki(uczelnia2)
    assert wynik2[L.REKORDY] == "3"
    assert wynik2[L.WYDAWCY] == "1"
    assert wynik2[L.LATA] == "1990–2025"
    assert int(wynik2[L.JEDNOSTKI]) > int(wynik1[L.JEDNOSTKI])


@pytest.mark.django_db
def test_admin_pole_liczniki(admin_client, admin_user, rf, uczelnia):
    from django.contrib import admin

    request = rf.get("/")
    request.user = admin_user
    form_class = admin.site._registry[Uczelnia].get_form(request, uczelnia)
    pole = form_class(instance=uczelnia).fields["liczniki_strony_glownej"]
    assert [k for k, _ in pole.choices] == WSZYSTKIE
    assert pole.clean([L.AUTORZY, L.REKORDY]) == [L.AUTORZY, L.REKORDY]
    assert pole.clean([]) == []

    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,)))
    assert res.status_code == 200
    assert 'name="liczniki_strony_glownej"' in res.content.decode("utf-8")


# --- linki do wyszukiwania precyzyjnego i animacja ---------------------------


@pytest.mark.django_db
def test_liczniki_publikacji_linkuja_do_wyszukiwania(client, uczelnia_z_licznikami):
    """„Publikacje”, „Artykuły”, „Książki i rozdziały” prowadzą do formularza
    wyszukiwania precyzyjnego: link wskazuje ukryty formularz POST do
    ``BuildSearch`` z rodzajem wydawnictwa (pusty = cała baza)."""
    content = _strona_glowna(client, uczelnia_z_licznikami)
    multiseek = reverse("bpp-multiseek-index")
    build_search = reverse("bpp:browse_build_search")
    for klucz, rodzaj in (
        (L.REKORDY, None),
        (L.ARTYKULY, "wydawnictwo ciągłe"),
        (L.KSIAZKI, "wydawnictwo zwarte"),
    ):
        id_formularza = f"liczniki-szukaj-{klucz}"
        for klasa in (
            "liczniki-karty__karta",
            "liczniki-pasek__pozycja",
            "liczniki-pigulki__pigulka",
        ):
            assert (
                f'href="{multiseek}" data-liczniki-szukaj="{id_formularza}" '
                f'class="{klasa}"'
            ) in content
        formularz = re.search(
            rf'<form id="{id_formularza}" method="post" data-bez-blokady '
            rf'action="{build_search}" hidden>(.*?)</form>',
            content,
            re.S,
        )
        assert formularz, klucz
        if rodzaj:
            assert f'name="rodzaj_wydawnictwa" value="{rodzaj}"' in formularz.group(1)
        else:
            assert "rodzaj_wydawnictwa" not in formularz.group(1)
        assert "csrfmiddlewaretoken" not in formularz.group(1)
    # Zdanie: liczby publikacji też są linkami do wyszukiwania.
    assert f'data-liczniki-szukaj="liczniki-szukaj-{L.ARTYKULY}"><span' in content
    # Brak prac doktorskich — brak też ich formularza.
    assert f"liczniki-szukaj-{L.DOKTORATY}" not in content
    assert "bpp/js/liczniki-strony-glownej." in content


@pytest.mark.django_db
def test_liczby_z_data_liczba_do_animacji(client, uczelnia_z_licznikami):
    content = _strona_glowna(client, uczelnia_z_licznikami)
    assert '<span class="liczniki__liczba" data-liczba="3">3</span>' in content
    # Zakres lat nie jest liczbą do odliczania.
    assert 'data-liczba="2018' not in content


@pytest.mark.django_db
@pytest.mark.parametrize(
    "rodzaj,oczekiwane",
    [
        (None, {"Artykuł 2018", "Artykuł 2021", "Książka 2020"}),
        ("wydawnictwo ciągłe", {"Artykuł 2018", "Artykuł 2021"}),
        ("wydawnictwo zwarte", {"Książka 2020"}),
    ],
)
def test_klik_w_licznik_daje_tyle_wynikow_co_licznik(
    client, uczelnia, autor_jan_kowalski, jednostka, zrodlo, rodzaj, oczekiwane
):
    """Wyszukiwanie z formularza licznika zwraca dokładnie te rekordy, które
    licznik policzył (pole multiseeka „Rodzaj wydawnictwa”)."""
    for rok in (2018, 2021):
        _praca(
            Wydawnictwo_Ciagle,
            autor_jan_kowalski,
            jednostka,
            rok=rok,
            zrodlo=zrodlo,
            tytul_oryginalny=f"Artykuł {rok}",
        )
    _praca(
        Wydawnictwo_Zwarte,
        autor_jan_kowalski,
        jednostka,
        rok=2020,
        tytul_oryginalny="Książka 2020",
    )
    denorms.flush()

    dane = {"suggested-title": "Licznik"}
    if rodzaj:
        dane["rodzaj_wydawnictwa"] = rodzaj
    res = client.post(reverse("bpp:browse_build_search"), dane)
    assert res.status_code == 302
    assert res["Location"].endswith(reverse("multiseek:index"))

    tresc = client.get(reverse("multiseek:results")).content.decode("utf-8")
    wszystkie = {"Artykuł 2018", "Artykuł 2021", "Książka 2020"}
    assert {t for t in wszystkie if t in tresc} == oczekiwane


@pytest.mark.django_db
@pytest.mark.parametrize("jezyk", ["pl", "en"])
def test_pole_rodzaj_wydawnictwa_po_angielsku(jezyk):
    from multiseek import logic

    from bpp.models import Rekord
    from bpp.multiseek_registry.fields import RodzajWydawnictwaQueryObject

    pole = RodzajWydawnictwaQueryObject()
    with translation.override(jezyk):
        wartosc = str(pole.values[0])
    assert pole.value_from_web(wartosc) == "wydawnictwo ciągłe"
    # Zapytanie buduje się bez błędu dla każdej wartości i operatora.
    for w in pole.values:
        for op in (logic.EQUAL, logic.DIFFERENT):
            Rekord.objects.filter(pole.real_query(str(w), op)).count()
