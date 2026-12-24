"""Nakładki okolicznościowe: żałoba, święta, własna okazja."""

import datetime

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from bpp import okolicznosci
from bpp.const import GR_WEB
from bpp.models import OkolicznoscWygladu

D = datetime.date
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'


def _dodaj(uczelnia, rodzaj, **pola):
    pola.setdefault("wlaczona", True)
    return OkolicznoscWygladu.objects.create(uczelnia=uczelnia, rodzaj=rodzaj, **pola)


@pytest.fixture
def client_web(db):
    """Obsługa z grupy „web” — konfigurator tak, superużytkownik nie."""
    user = baker.make("bpp.BppUser", is_staff=True, is_superuser=False)
    user.groups.add(Group.objects.get_or_create(name=GR_WEB)[0])
    klient = Client()
    klient.force_login(user)
    return klient


# --- okresy ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "rodzaj, dzis, oczekiwane",
    [
        ("wielkanoc", D(2027, 1, 1), (D(2027, 3, 25), D(2027, 3, 29))),
        ("wielkanoc", D(2027, 3, 29), (D(2027, 3, 25), D(2027, 3, 29))),
        ("wielkanoc", D(2027, 3, 30), (D(2028, 4, 13), D(2028, 4, 17))),
        ("nowy_rok", D(2026, 12, 31), (D(2026, 12, 31), D(2027, 1, 2))),
        ("nowy_rok", D(2027, 1, 2), (D(2026, 12, 31), D(2027, 1, 2))),
        ("nowy_rok", D(2027, 1, 3), (D(2027, 12, 31), D(2028, 1, 2))),
        ("boze_narodzenie", D(2026, 12, 28), (D(2027, 12, 20), D(2027, 12, 27))),
    ],
)
def test_okres_trwajacy_albo_najblizszy(rodzaj, dzis, oczekiwane):
    assert okolicznosci.okres(rodzaj, dzis) == oczekiwane


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dzis, widac",
    [
        (D(2026, 12, 14), False),
        (D(2026, 12, 15), True),
        (D(2027, 1, 6), True),
        (D(2027, 1, 7), False),
    ],
)
def test_swieta_przesuniete_przez_granice_roku(uczelnia, dzis, widac):
    _dodaj(uczelnia, "boze_narodzenie", dni_wczesniej=5, dni_dluzej=10)
    assert bool(okolicznosci.aktywna(uczelnia, dzis)) is widac


# --- wybór ----------------------------------------------------------------------


@pytest.mark.django_db
def test_domyslnie_nic(uczelnia):
    assert okolicznosci.aktywna(uczelnia, D(2026, 12, 24)) is None


@pytest.mark.django_db
def test_wylaczona_sie_nie_pokazuje(uczelnia):
    _dodaj(uczelnia, "boze_narodzenie", wlaczona=False)
    assert okolicznosci.aktywna(uczelnia, D(2026, 12, 24)) is None


@pytest.mark.django_db
def test_pierwszenstwo(uczelnia):
    dzis = D(2026, 12, 24)
    _dodaj(uczelnia, "boze_narodzenie")
    assert okolicznosci.aktywna(uczelnia, dzis).rodzaj == "boze_narodzenie"

    dlugie = dict(koniec=D(2026, 12, 31), nazwa="x", komunikat="x")
    pozniejsza = _dodaj(uczelnia, "wlasna", poczatek=D(2026, 12, 20), **dlugie)
    _dodaj(uczelnia, "wlasna", poczatek=D(2026, 12, 1), **dlugie)
    assert okolicznosci.aktywna(uczelnia, dzis).pk == pozniejsza.pk

    zaloba = _dodaj(
        uczelnia, "zaloba", poczatek=D(2026, 12, 23), koniec=D(2026, 12, 24)
    )
    assert okolicznosci.aktywna(uczelnia, dzis).pk == zaloba.pk
    assert okolicznosci.aktywna(uczelnia, D(2026, 12, 25)).pk == pozniejsza.pk


@pytest.mark.django_db
def test_izolacja_uczelni(uczelnia):
    inna = baker.make("bpp.Uczelnia", skrot="INNA")
    _dodaj(inna, "boze_narodzenie")
    assert okolicznosci.aktywna(uczelnia, D(2026, 12, 24)) is None


@pytest.mark.django_db
def test_komunikat_angielski_z_powrotem_do_polskiego(uczelnia):
    from django.utils.translation import override

    dni = dict(poczatek=D(2026, 12, 1), koniec=D(2026, 12, 2))
    o = _dodaj(uczelnia, "zaloba", komunikat="Żegnamy", **dni)
    with override("en"):
        assert okolicznosci.aktywna(uczelnia, D(2026, 12, 1)).tekst == "Żegnamy"
        o.komunikat_en = "In memoriam"
        o.save()
        assert okolicznosci.aktywna(uczelnia, D(2026, 12, 1)).tekst == "In memoriam"


@pytest.fixture
def prawdziwy_cache(settings):
    """Domyślny cache w testach to DummyCache, który niczego nie pamięta."""
    from django.core.cache import cache

    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-okolicznosci",
        },
    }
    cache.clear()
    yield cache
    cache.clear()


# --- strona ---------------------------------------------------------------------


@pytest.mark.django_db
def test_strona_bez_nakladki_bez_sladu(client, uczelnia):
    assert "okoliczno" not in client.get("/").content.decode()


@pytest.mark.django_db
def test_zaloba_na_stronie(client, admin_client, uczelnia):
    dzis = okolicznosci.localdate()
    _dodaj(uczelnia, "zaloba", poczatek=dzis, koniec=dzis, komunikat="<b>Żegnamy</b>")

    html = client.get("/").content.decode()
    assert 'data-okolicznosc="zaloba"' in html
    assert "data-okolicznosc-szarosci" in html
    assert "scss/okolicznosci" in html
    assert "okolicznosci/zaloba" in html
    assert "&lt;b&gt;Żegnamy&lt;/b&gt;" in html

    # Obsługa: strona główna bez koloru, pozostałe z kolorami narzędzi.
    assert "data-okolicznosc-szarosci" in admin_client.get("/").content.decode()
    obsluga = admin_client.get(reverse("bpp:browse_autorzy")).content.decode()
    assert 'data-okolicznosc="zaloba"' in obsluga
    assert "data-okolicznosc-szarosci" not in obsluga


@pytest.mark.django_db
def test_polnoc_w_warszawie_mimo_cache_stron(
    client, uczelnia, monkeypatch, prawdziwy_cache
):
    """Strona anonima jest w cache'u 10 minut, a nakładka zmienia się o północy
    czasu polskiego (23:00 UTC), bez żadnego zapisu w bazie."""
    _dodaj(uczelnia, "boze_narodzenie")
    adres = reverse("bpp:browse_autorzy")

    def widac(dzien, godzina, minuta):
        chwila = datetime.datetime(
            2026, 12, dzien, godzina, minuta, tzinfo=datetime.UTC
        )
        monkeypatch.setattr(
            okolicznosci, "localdate", lambda: timezone.localdate(chwila)
        )
        html = client.get(adres).content.decode()
        return 'data-okolicznosc="boze_narodzenie"' in html

    assert not widac(19, 22, 59)
    assert widac(19, 23, 1)
    assert widac(27, 22, 59)
    assert not widac(27, 23, 1)


@pytest.mark.django_db
def test_wlaczenie_i_wylaczenie_widac_od_razu_mimo_cache(
    client, uczelnia, prawdziwy_cache, django_capture_on_commit_callbacks
):
    adres = reverse("bpp:browse_autorzy")
    slad = 'data-okolicznosc="zaloba"'
    dzis = okolicznosci.localdate()
    assert slad not in client.get(adres).content.decode()
    with django_capture_on_commit_callbacks(execute=True):
        o = _dodaj(uczelnia, "zaloba", poczatek=dzis, koniec=dzis)
    assert slad in client.get(adres).content.decode()
    with django_capture_on_commit_callbacks(execute=True):
        o.wlaczona = False
        o.save()
    assert slad not in client.get(adres).content.decode()


@pytest.mark.django_db
def test_lista_okolicznosci_z_cache_bez_zapytan(
    uczelnia, prawdziwy_cache, django_assert_num_queries
):
    okolicznosci.aktywna(uczelnia)
    with django_assert_num_queries(0):
        okolicznosci.aktywna(uczelnia)


@pytest.mark.django_db
@pytest.mark.parametrize("dzis", [D(2026, 12, 20), D(2026, 12, 31), D(2027, 1, 5)])
def test_nowy_rok_pokazuje_rok_ktory_sie_zaczyna(client, uczelnia, monkeypatch, dzis):
    _dodaj(uczelnia, "nowy_rok", dni_wczesniej=14, dni_dluzej=14)
    monkeypatch.setattr(okolicznosci, "localdate", lambda: dzis)
    html = client.get("/").content.decode()
    assert ">2027</text>" in html


# --- podgląd --------------------------------------------------------------------


@pytest.mark.django_db
def test_podglad_tylko_dla_konfiguratora(client, client_web, uczelnia):
    adres = "/?podglad_motywu=1&podglad_okolicznosci=wielkanoc"
    assert "data-okolicznosc" not in client.get(adres).content.decode()
    assert 'data-okolicznosc="wielkanoc"' in client_web.get(adres).content.decode()


@pytest.mark.django_db
def test_podglad_jako_gosc_ma_szarosci(client_web, uczelnia):
    adres = reverse("bpp:browse_autorzy")
    adres += "?podglad_motywu=1&podglad_okolicznosci=zaloba"
    assert "okolicznosc-szarosci" not in client_web.get(adres).content.decode()
    adres += "&podglad_jako=gosc"
    assert "okolicznosc-szarosci" in client_web.get(adres).content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("wartosc", ["wlasna", "wlasna-0", "wlasna-x", "nieznana"])
def test_podglad_nieznanej_nic_nie_pokazuje(client_web, uczelnia, wartosc):
    odp = client_web.get(f"/?podglad_motywu=1&podglad_okolicznosci={wartosc}")
    assert odp.status_code == 200
    assert "data-okolicznosc" not in odp.content.decode()


@pytest.mark.django_db
def test_podglad_wlasnej_innej_uczelni(client_web, uczelnia):
    inna = baker.make("bpp.Uczelnia", skrot="INNA")
    dni = dict(poczatek=D(2026, 1, 1), koniec=D(2026, 1, 2))
    o = _dodaj(inna, "wlasna", nazwa="x", komunikat="x", **dni)
    odp = client_web.get(f"/?podglad_motywu=1&podglad_okolicznosci=wlasna-{o.pk}")
    assert "data-okolicznosc" not in odp.content.decode()


# --- zapis ----------------------------------------------------------------------

ZAPISZ = "bpp:konfigurator_okolicznosci_zapisz"


@pytest.mark.django_db
def test_konfigurator_pokazuje_krok(client_web, uczelnia):
    html = client_web.get(reverse("bpp:konfigurator_wygladu")).content.decode()
    assert 'data-krok="okolicznosci"' in html


@pytest.mark.django_db
def test_grupa_web_wlacza_i_wylacza_zalobe(client_web, uczelnia):
    dzis = okolicznosci.localdate().isoformat()
    dane = {"rodzaj": "zaloba", "wlaczona": "on", "poczatek": dzis, "koniec": dzis}
    odp = client_web.post(reverse(ZAPISZ), dane)
    assert odp.status_code == 200, odp.content
    aktywna = odp.json()["stan"]["aktywna"]
    assert aktywna["mozna_zmienic"]

    # Drugi zapis zmienia ten sam wpis.
    assert client_web.post(reverse(ZAPISZ), dane).json()["id"] == aktywna["id"]

    adres = reverse("bpp:konfigurator_okolicznosci_wylacz", args=(aktywna["id"],))
    assert client_web.post(adres).json()["stan"]["aktywna"] is None
    assert okolicznosci.aktywna(uczelnia) is None


@pytest.mark.django_db
def test_grupa_web_nie_rusza_swiat_ani_wlasnych(client_web, uczelnia):
    for rodzaj in ("boze_narodzenie", "nowy_rok", "wielkanoc", "wlasna"):
        assert client_web.post(reverse(ZAPISZ), {"rodzaj": rodzaj}).status_code == 403
    o = _dodaj(uczelnia, "wielkanoc")
    for co in ("wylacz", "usun"):
        adres = reverse(f"bpp:konfigurator_okolicznosci_{co}", args=(o.pk,))
        assert client_web.post(adres).status_code == 403
    o.refresh_from_db()
    assert o.wlaczona


@pytest.mark.django_db
def test_anonim_nie_zapisuje(client, uczelnia):
    assert client.post(reverse(ZAPISZ), {"rodzaj": "zaloba"}).status_code == 302
    assert not OkolicznoscWygladu.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dane, pole",
    [
        ({"rodzaj": "zaloba", "poczatek": "2026-12-22"}, "koniec"),
        (
            {"rodzaj": "zaloba", "poczatek": "2026-12-22", "koniec": "2026-12-21"},
            "koniec",
        ),
        (
            {"rodzaj": "wielkanoc", "dni_wczesniej": "15", "dni_dluzej": "0"},
            "dni_wczesniej",
        ),
        (
            {
                "rodzaj": "wlasna",
                "nazwa": "x",
                "poczatek": "2026-12-22",
                "koniec": "2026-12-22",
            },
            "komunikat",
        ),
        ({"rodzaj": "inna"}, "rodzaj"),
    ],
)
def test_bledne_dane(admin_client, uczelnia, dane, pole):
    odp = admin_client.post(reverse(ZAPISZ), dane)
    assert odp.status_code == 400
    assert pole in odp.json()["bledy"]
    assert not OkolicznoscWygladu.objects.exists()


@pytest.mark.django_db
def test_wlasna_z_grafika(admin_client, uczelnia, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    dzis = okolicznosci.localdate().isoformat()
    dane = {
        "rodzaj": "wlasna",
        "wlaczona": "on",
        "nazwa": "Jubileusz",
        "poczatek": dzis,
        "koniec": dzis,
    }
    zla = SimpleUploadedFile("a.svg", SVG.replace(b"/>", b' onload="x()"/>'))
    odp = admin_client.post(reverse(ZAPISZ), {**dane, "grafika": zla})
    assert odp.status_code == 400
    assert "grafika" in odp.json()["bledy"]

    dobra = SimpleUploadedFile("a.svg", SVG)
    odp = admin_client.post(reverse(ZAPISZ), {**dane, "grafika": dobra})
    assert odp.status_code == 200, odp.content
    pk = odp.json()["id"]
    grafika = OkolicznoscWygladu.objects.get(pk=pk).grafika.url
    assert f'src="{grafika}"' in admin_client.get("/").content.decode()

    # Zapis bez nowego pliku zostawia obecny.
    odp = admin_client.post(reverse(ZAPISZ), {**dane, "id": pk})
    assert odp.json()["stan"]["wlasne"][0]["grafika_url"] == grafika

    adres = reverse("bpp:konfigurator_okolicznosci_usun", args=(pk,))
    assert admin_client.post(adres).json()["stan"]["wlasne"] == []


@pytest.mark.django_db
def test_cudzej_uczelni_nie_da_sie_zmienic(admin_client, uczelnia):
    inna = baker.make("bpp.Uczelnia", skrot="INNA")
    dni = dict(poczatek=D(2026, 1, 1), koniec=D(2026, 1, 2))
    o = _dodaj(inna, "wlasna", nazwa="x", komunikat="x", **dni)
    for co in ("wylacz", "usun"):
        adres = reverse(f"bpp:konfigurator_okolicznosci_{co}", args=(o.pk,))
        assert admin_client.post(adres).status_code == 404
    odp = admin_client.post(reverse(ZAPISZ), {"rodzaj": "wlasna", "id": o.pk})
    assert odp.status_code == 404
