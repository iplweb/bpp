"""Przejście zalogowanego użytkownika na inną uczelnię (inną domenę).

Klient testowy Django ma jeden słoik ciasteczek dla wszystkich hostów, więc
„przeglądarkę” udaje ``Przegladarka``: osobny ``Client`` na każdą domenę
(sesja A nie wycieka na B — tak jak w prawdziwej przeglądarce).
"""

import html
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from django.contrib.auth import BACKEND_SESSION_KEY, SESSION_KEY
from django.core import signing
from django.test import Client
from django.urls import Resolver404, resolve, reverse
from model_bakery import baker

from bpp import przejscie_miedzy_uczelniami as przejscie
from bpp.models import BppUser, Uczelnia

HASLO = "Przej" + "scie-1234!"
ORCID = "orcid_integration.backends.OrcidAuthenticationBackend"
ENDPOINTY = {"przejscie_start", "przejdz_na_uczelnie", "przejscie_z_uczelni"}


def _endpoint(url):
    try:
        return resolve(urlsplit(url).path).url_name
    except Resolver404:
        return None  # np. ścieżka powrotu, której w testach nie ma


class Przegladarka:
    """Osobny ``Client`` (ciasteczka, sesja) na każdą domenę."""

    def __init__(self):
        self.klienci = {}
        self.ostatni_host = None

    def klient(self, host):
        return self.klienci.setdefault(host, Client(HTTP_HOST=host))

    def zaloguj(self, user, site, backend=przejscie.DOMYSLNY_BACKEND):
        klient = self.klient(site.domain)
        klient.force_login(user, backend=przejscie.DOMYSLNY_BACKEND)
        if backend != przejscie.DOMYSLNY_BACKEND:
            sesja = klient.session
            sesja[BACKEND_SESSION_KEY] = backend
            sesja.save()

    def get(self, url):
        czesci = urlsplit(url)
        host = czesci.netloc or self.ostatni_host
        self.ostatni_host = host
        adres = czesci.path + (f"?{czesci.query}" if czesci.query else "")
        return self.klient(host).get(adres)

    def przejdz(self, url, zatrzymaj_na=None):
        """Idź za przekierowaniami przez endpointy przejścia.

        ``zatrzymaj_na`` — nazwa endpointu, którego adres zwrócić zamiast
        go otworzyć (np. żeby „przechwycić” odnośnik z tokenem)."""
        while True:
            if _endpoint(url) == zatrzymaj_na:
                return url
            res = self.get(url)
            if res.status_code != 302 or _endpoint(res["Location"]) not in ENDPOINTY:
                return res
            url = res["Location"]

    def zalogowany_na(self, site):
        sesja = self.klient(site.domain).session
        return int(sesja[SESSION_KEY]) if SESSION_KEY in sesja else None

    def backend_na(self, site):
        return self.klient(site.domain).session.get(BACKEND_SESSION_KEY)


@pytest.fixture(autouse=True)
def _dowolne_domeny(settings):
    settings.ALLOWED_HOSTS = ["*"]


def _konto(nazwa, **pola):
    user = baker.make(BppUser, username=nazwa, is_active=True, **pola)
    user.set_password(HASLO)
    user.save()
    return user


@pytest.fixture
def redaktor(uczelnia1, uczelnia2):
    """Staff z dostępem do obu uczelni."""
    user = _konto("redaktor_obu", is_staff=True)
    user.accessible_uczelnie.add(uczelnia1, uczelnia2)
    return user


@pytest.fixture
def napastnik(uczelnia1, uczelnia2):
    """Inny redaktor z dostępem do obu uczelni."""
    user = _konto("napastnik", is_staff=True)
    user.accessible_uczelnie.add(uczelnia1, uczelnia2)
    return user


def _start(site_b, uczelnia_a, next_="/rok/2020/"):
    zapytanie = urlencode({"z": uczelnia_a.pk, "next": next_})
    return f"http://{site_b.domain}{reverse('przejscie_start')}?{zapytanie}"


def _odnosnik_z_tokenem(przegladarka, site2, uczelnia1, **kw):
    """Kroki 1–2 w ``przegladarka``; zwraca (nieotwarty) adres kroku 3."""
    return przegladarka.przejdz(
        _start(site2, uczelnia1, **kw), zatrzymaj_na="przejscie_z_uczelni"
    )


# --- Przebieg poprawny ---


@pytest.mark.django_db
def test_pelne_przejscie_loguje_na_drugiej_domenie(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    res = p.przejdz(_start(site2, uczelnia1))

    assert res.status_code == 302
    assert res["Location"] == "/rok/2020/"
    assert res["Referrer-Policy"] == "no-referrer"
    assert p.zalogowany_na(site2) == redaktor.pk
    assert p.backend_na(site2) == przejscie.DOMYSLNY_BACKEND


@pytest.mark.django_db
def test_kroki_ida_tylko_przez_domeny_uczelni(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    krok1 = p.get(_start(site2, uczelnia1))
    krok2 = p.get(krok1["Location"])

    assert urlsplit(krok1["Location"]).netloc == site1.domain
    assert urlsplit(krok2["Location"]).netloc == site2.domain
    assert krok1["Referrer-Policy"] == krok2["Referrer-Policy"] == "no-referrer"


@pytest.mark.django_db
def test_ciasteczko_stanu_host_only_https(site1, site2, uczelnia1, uczelnia2):
    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"), {"z": uczelnia1.pk}, secure=True
    )

    ciastko = res.cookies[przejscie.CIASTECZKO_STANU]
    assert ciastko["secure"]
    assert ciastko["httponly"]
    assert ciastko["path"] == "/"
    assert ciastko["domain"] == ""
    assert ciastko["samesite"] == "Lax"


@pytest.mark.django_db
def test_backend_zachowany(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Konto z logowania zewnętrznego (tu ORCID) zostaje na B przy tym samym
    backendzie — np. bez wymuszania polityki haseł."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1, backend=ORCID)

    p.przejdz(_start(site2, uczelnia1))

    assert p.backend_na(site2) == ORCID


@pytest.mark.django_db
def test_nieznany_backend_zastapiony_domyslnym(
    redaktor, site1, site2, uczelnia1, uczelnia2, settings
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1, backend=ORCID)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    settings.AUTHENTICATION_BACKENDS = [przejscie.DOMYSLNY_BACKEND]

    p.get(odnosnik)

    assert p.backend_na(site2) == przejscie.DOMYSLNY_BACKEND


@pytest.mark.django_db
def test_obcy_next_nie_wychodzi_poza_domene(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    res = p.przejdz(_start(site2, uczelnia1, next_="//evil.example.org/"))

    assert res["Location"] == "/"
    assert p.zalogowany_na(site2) == redaktor.pk


# --- Login CSRF: cudzy odnośnik nie loguje ---


@pytest.mark.django_db
def test_cudzy_odnosnik_nie_loguje_w_innej_przegladarce(
    napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Napastnik przechwytuje własny odnośnik z tokenem i podsyła go ofierze."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    odnosnik = _odnosnik_z_tokenem(atak, site2, uczelnia1)

    ofiara = Przegladarka()
    res = ofiara.get(odnosnik)

    assert ofiara.zalogowany_na(site2) is None
    assert urlsplit(res["Location"]).path == reverse("login_form")


@pytest.mark.django_db
def test_cudzy_odnosnik_nie_podmienia_konta_ofiary(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Ofiara ma własne, świeże ciasteczko stanu i jest zalogowana na B jako
    ona — odnośnik napastnika nadal nic nie zmienia."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    odnosnik = _odnosnik_z_tokenem(atak, site2, uczelnia1)

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    ofiara.przejdz(_start(site2, uczelnia1))
    ofiara.get(_start(site2, uczelnia1))  # świeże ciasteczko stanu ofiary
    ofiara.get(odnosnik)

    assert ofiara.zalogowany_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_wymuszony_krok2_nie_loguje_ofiary(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """Napastnik zna hash swojego stanu i wysyła ofierze link do kroku 2 na A.
    Token wystawi się dla OFIARY i trafi tylko do jej przeglądarki (napastnik
    go nie zobaczy), a tam nie pasuje do jej stanu — nikt nie jest logowany."""
    atak = Przegladarka()
    link_do_kroku2 = atak.get(_start(site2, uczelnia1))["Location"]

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    res = ofiara.przejdz(link_do_kroku2)

    assert ofiara.zalogowany_na(site2) is None
    assert urlsplit(res["Location"]).path == reverse("login_form")


# --- Odrzucone tokeny ---


@pytest.mark.django_db
def test_token_jednorazowy(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Ponowne użycie odrzuca ``last_login`` — nawet ktoś, kto zna i token,
    i stan (np. powtórka przechwyconego żądania)."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    stan = p.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP].value

    p.get(odnosnik)
    assert p.zalogowany_na(site2) == redaktor.pk

    druga = Przegladarka()
    druga.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = stan
    res = druga.get(odnosnik)

    assert druga.zalogowany_na(site2) is None
    assert urlsplit(res["Location"]).path == reverse("login_form")


@pytest.mark.django_db
def test_krok3_kasuje_ciasteczko_stanu(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)

    res = p.get(odnosnik)

    assert res.cookies[przejscie.CIASTECZKO_STANU_HTTP].value == ""


@pytest.mark.django_db
def test_token_wygasly(redaktor, site1, site2, uczelnia1, uczelnia2, monkeypatch):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    monkeypatch.setattr(przejscie, "CZAS_WAZNOSCI", -1)

    p.get(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_token_na_innym_site_odrzucony(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Token wystawiony dla B nie zaloguje na A (ani na żadnej innej domenie)."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    czesci = urlsplit(odnosnik)
    stan = p.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP].value

    inny = Przegladarka()
    inny.klient(site1.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = stan
    inny.get(f"http://{site1.domain}{czesci.path}?{czesci.query}")

    assert inny.zalogowany_na(site1) is None


@pytest.mark.django_db
def test_podrobiony_token_odrzucony(redaktor, site2, uczelnia2):
    token = signing.dumps({"u": redaktor.pk, "s": site2.pk}, salt="inny-salt")

    p = Przegladarka()
    p.get(f"http://{site2.domain}{reverse('przejscie_z_uczelni')}?t={token}")

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_konto_dezaktywowane_po_wystawieniu(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    BppUser.objects.filter(pk=redaktor.pk).update(is_active=False)

    p.get(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_zmiana_hasla_uniewaznia_token(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    redaktor.set_password(HASLO[::-1])  # inne niż poprzednie
    redaktor.save()

    p.get(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_odebrany_dostep_po_wystawieniu(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = _odnosnik_z_tokenem(p, site2, uczelnia1)
    redaktor.accessible_uczelnie.remove(uczelnia2)

    p.get(odnosnik)

    assert p.zalogowany_na(site2) is None


# --- Krok 2 (A) odrzucony ---


def _krok2(site, uczelnia, stan="a" * 64, next_="/rok/2020/"):
    zapytanie = urlencode({przejscie.PARAMETR_STANU: stan, "next": next_})
    sciezka = reverse("przejdz_na_uczelnie", args=[uczelnia.pk])
    return f"http://{site.domain}{sciezka}?{zapytanie}"


@pytest.mark.django_db
def test_krok2_bez_dostepu_do_uczelni(staff_user_uczelnia1, site1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(staff_user_uczelnia1, site1)

    res = p.get(_krok2(site1, uczelnia2))

    assert res["Location"] == "/rok/2020/"


@pytest.mark.django_db
def test_krok2_zwykle_konto(site1, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(_konto("autor"), site1)

    res = p.get(_krok2(site1, uczelnia2))

    assert res["Location"] == "/rok/2020/"


@pytest.mark.django_db
@pytest.mark.parametrize("stan", ["", "x", "A" * 64, "g" * 64])
def test_krok2_bez_poprawnego_stanu(redaktor, site1, uczelnia2, stan):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    res = p.get(_krok2(site1, uczelnia2, stan=stan))

    assert res["Location"] == "/rok/2020/"


@pytest.mark.django_db
def test_krok2_niezalogowany_idzie_na_logowanie(site1, uczelnia2):
    res = Przegladarka().get(_krok2(site1, uczelnia2))

    assert urlsplit(res["Location"]).netloc == ""
    assert urlsplit(res["Location"]).path == reverse("login_form")


@pytest.mark.django_db
def test_krok2_sesja_loginas(redaktor, site1, uczelnia2):
    from loginas import settings as la_settings

    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    sesja = p.klient(site1.domain).session
    sesja[la_settings.USER_SESSION_FLAG] = "1"
    sesja.save()

    res = p.get(_krok2(site1, uczelnia2))

    assert res["Location"] == "/rok/2020/"


# --- Krok 1 (B) odrzucony ---


@pytest.mark.django_db
@pytest.mark.parametrize("z", ["", "abc", "999999"])
def test_start_z_nieznana_uczelnia_zrodlowa(site2, uczelnia1, uczelnia2, z):
    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"), {"z": z, "next": "/rok/2020/"}
    )

    assert res["Location"] == "/rok/2020/"
    assert przejscie.CIASTECZKO_STANU_HTTP not in res.cookies


@pytest.mark.django_db
def test_start_ta_sama_uczelnia(site2, uczelnia1, uczelnia2):
    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"), {"z": uczelnia2.pk}
    )

    assert res["Location"] == "/"
    assert przejscie.CIASTECZKO_STANU_HTTP not in res.cookies


@pytest.mark.parametrize(
    "sciezka,oczekiwana",
    [
        ("/rok/2020/?a=1", "/rok/2020/?a=1"),
        ("https://evil.example.org/", "/"),
        ("//evil.example.org/", "/"),
        ("/\\evil.example.org/", "/"),
        ("javascript:alert(1)", "/"),
        ("/a\r\nLocation: x", "/"),
        ("", "/"),
        (None, "/"),
    ],
)
def test_bezpieczna_sciezka(sciezka, oczekiwana):
    assert przejscie.bezpieczna_sciezka(sciezka) == oczekiwana


# --- Kto może przejść gdzie ---


@pytest.mark.django_db
def test_lista_superuser_wszystkie_poza_biezaca(
    superuser_multisite, uczelnia1, uczelnia2
):
    assert przejscie.uczelnie_do_przejscia(superuser_multisite, uczelnia1) == [
        uczelnia2
    ]


@pytest.mark.django_db
def test_lista_staff_tylko_przypisane(uczelnia1, uczelnia2, site1):
    trzecia = baker.make(Uczelnia, skrot="U3", nazwa="Uczelnia Trzecia")
    user = baker.make(BppUser, is_staff=True, is_active=True)
    user.accessible_uczelnie.add(uczelnia1, trzecia)

    assert przejscie.uczelnie_do_przejscia(user, uczelnia1) == [trzecia]


@pytest.mark.django_db
def test_lista_staff_bez_przypisanych_uczelni_wszystkie(uczelnia1, uczelnia2):
    user = baker.make(BppUser, is_staff=True, is_active=True)

    assert przejscie.uczelnie_do_przejscia(user, uczelnia1) == [uczelnia2]


@pytest.mark.django_db
def test_lista_pusta_dla_zwyklego_i_nieaktywnego(uczelnia1, uczelnia2):
    zwykly = baker.make(BppUser, is_staff=False, is_active=True)
    nieaktywny = baker.make(BppUser, is_staff=True, is_active=False)

    assert przejscie.uczelnie_do_przejscia(zwykly, uczelnia1) == []
    assert przejscie.uczelnie_do_przejscia(nieaktywny, uczelnia1) == []


@pytest.mark.django_db
def test_lista_pomija_uczelnie_w_koszu(superuser_multisite, uczelnia1, uczelnia2):
    uczelnia2.delete()

    assert przejscie.uczelnie_do_przejscia(superuser_multisite, uczelnia1) == []


# --- Menu ---


def _start_w_menu(tresc, site2):
    tresc = html.unescape(tresc)
    prefiks = f"http://{site2.domain}{reverse('przejscie_start')}?"
    assert prefiks in tresc
    return parse_qs(tresc.split(prefiks, 1)[1].split('"', 1)[0])


@pytest.mark.django_db
def test_menu_pokazuje_przejscie_w_instalacji_wielouczelnianej(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    tresc = p.get(f"http://{site1.domain}/").content.decode()

    assert f"przejdź na {uczelnia2.skrot}" in tresc
    assert f"przejdź na {uczelnia1.skrot}" not in tresc
    assert _start_w_menu(tresc, site2)["z"] == [str(uczelnia1.pk)]


@pytest.mark.django_db
def test_menu_admina_pokazuje_przejscie(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    tresc = p.get(f"http://{site1.domain}{reverse('admin:index')}").content.decode()

    assert f"🏛️ przejdź na {uczelnia2.skrot}" in tresc
    assert _start_w_menu(tresc, site2)["next"] == [reverse("admin:index")]


@pytest.mark.django_db
def test_menu_bez_przejscia_przy_jednej_uczelni(admin_client, uczelnia):
    tresc = admin_client.get("/").content.decode()

    assert "przejdź na" not in tresc
