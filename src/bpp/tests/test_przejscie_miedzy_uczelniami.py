"""Przejście zalogowanego użytkownika na inną uczelnię (inną domenę).

Klient testowy Django ma jeden słoik ciasteczek dla wszystkich hostów, więc
„przeglądarkę” udaje ``Przegladarka``: osobny ``Client`` na każdą domenę
(sesja A nie wycieka na B — tak jak w prawdziwej przeglądarce).

Kroki: 0 — POST na A (``przejdz_na_uczelnie``), 1 — start na B
(``przejscie_start``), 2 — token na A (``przejscie_wydaj_token``),
3 — logowanie na B (``przejscie_z_uczelni``).
"""

import html
import re
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

import pytest
from django.contrib.auth import BACKEND_SESSION_KEY, SESSION_KEY
from django.contrib.sites.models import Site
from django.core import signing
from django.test import Client
from django.urls import Resolver404, resolve, reverse
from model_bakery import baker

from bpp import przejscie_miedzy_uczelniami as przejscie
from bpp.models import BppUser, Uczelnia

HASLO = "Przej" + "scie-1234!"
ORCID = "orcid_integration.backends.OrcidAuthenticationBackend"
KROKI_GET = {
    "przejscie_start",
    "przejscie_wydaj_token",
    "przejscie_z_uczelni",
    "przejscie_anuluj",
}
DOMENY = ["uczelnia1.localhost", "uczelnia2.localhost", "uczelnia3.localhost"]
POWROT = "/rok/2020/"


def _endpoint(url):
    try:
        return resolve(urlsplit(url).path).url_name
    except Resolver404:
        return None  # np. ścieżka powrotu, której w testach nie ma


def _token_csrf(html):
    znalezione = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', html or b"")
    assert znalezione, "strona bez tokenu CSRF w formularzu"
    return znalezione.group(1).decode()


def _parametry(url):
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def _z_parametrami(url, **zmiany):
    czesci = urlsplit(url)
    parametry = {**_parametry(url), **zmiany}
    return urlunsplit(czesci._replace(query=urlencode(parametry)))


class Przegladarka:
    """Osobny ``Client`` (ciasteczka, sesja) na każdą domenę."""

    def __init__(self, secure=False, csrf=False):
        self.klienci = {}
        self.secure = secure
        self.csrf = csrf
        self.ostatni_host = None
        self.ostatni_url = None

    def klient(self, host):
        if host not in self.klienci:
            self.klienci[host] = Client(HTTP_HOST=host, enforce_csrf_checks=self.csrf)
        return self.klienci[host]

    def zaloguj(self, user, site, backend=przejscie.DOMYSLNY_BACKEND):
        klient = self.klient(site.domain)
        klient.force_login(user, backend=przejscie.DOMYSLNY_BACKEND)
        if backend != przejscie.DOMYSLNY_BACKEND:
            sesja = klient.session
            sesja[BACKEND_SESSION_KEY] = backend
            sesja.save()

    def _adres(self, url):
        czesci = urlsplit(url)
        host = czesci.netloc or self.ostatni_host
        self.ostatni_host = host
        return host, czesci.path + (f"?{czesci.query}" if czesci.query else "")

    def get(self, url):
        host, adres = self._adres(url)
        self.ostatni_url = url
        return self.klient(host).get(adres, secure=self.secure)

    def post(self, url, dane, tresc_formularza=None):
        """``tresc_formularza`` — HTML strony z formularzem: przy ``csrf=True``
        bierzemy z niej token CSRF i wysyłamy ``Origin`` tej domeny, tak jak
        przeglądarka przy ``Referrer-Policy: same-origin``."""
        host, adres = self._adres(url)
        naglowki = {}
        if self.csrf:
            dane = {**dane, "csrfmiddlewaretoken": _token_csrf(tresc_formularza)}
            schemat = "https" if self.secure else "http"
            naglowki["HTTP_ORIGIN"] = f"{schemat}://{host}"
        return self.klient(host).post(adres, dane, secure=self.secure, **naglowki)

    def kliknij(self, site_a, uczelnia_b, powrot=POWROT):
        """Krok 0: kliknięcie „przejdź na” na A; zwraca odpowiedź (302)."""
        sciezka = reverse("przejdz_na_uczelnie", args=[uczelnia_b.pk])
        strona = self.get(f"http://{site_a.domain}/").content if self.csrf else None
        return self.post(
            f"http://{site_a.domain}{sciezka}",
            {przejscie.PARAMETR_POWROTU: powrot},
            strona,
        )

    def przejdz(self, url, zatrzymaj_na=None, potwierdz=True):
        """Idź za przekierowaniami przez kroki 1–3.

        ``zatrzymaj_na`` — nazwa kroku, którego adres zwrócić zamiast go
        otworzyć (np. żeby „przechwycić” odnośnik). ``potwierdz`` — na stronie
        potwierdzenia (krok 3) kliknij „Przejdź”."""
        while True:
            if _endpoint(url) == zatrzymaj_na:
                return url
            if potwierdz and _endpoint(url) == "przejscie_z_uczelni":
                return self.zatwierdz(url)
            res = self.get(url)
            if res.status_code != 302 or _endpoint(res["Location"]) not in KROKI_GET:
                return res
            url = res["Location"]

    def zatwierdz(self, odnosnik, decyzja="przejdz"):
        """Krok 3: otwórz odnośnik z tokenem i — jeśli pokazała się strona
        potwierdzenia — kliknij „Przejdź” (albo „Anuluj”)."""
        res = self.get(odnosnik)
        if res.status_code != 200:
            return res
        assert b'name="decyzja"' in res.content
        return self.post(
            reverse("przejscie_z_uczelni"),
            {
                przejscie.PARAMETR_TOKENU: _parametry(odnosnik)[
                    przejscie.PARAMETR_TOKENU
                ],
                "decyzja": decyzja,
            },
            res.content,
        )

    def przejdz_na(self, site_a, uczelnia_b, powrot=POWROT, zatrzymaj_na=None):
        """Pełne przejście od kliknięcia na A."""
        res = self.kliknij(site_a, uczelnia_b, powrot)
        assert _endpoint(res["Location"]) == "przejscie_start", res["Location"]
        return self.przejdz(res["Location"], zatrzymaj_na=zatrzymaj_na)

    def zalogowany_na(self, site):
        sesja = self.klient(site.domain).session
        return int(sesja[SESSION_KEY]) if SESSION_KEY in sesja else None

    def kto_na(self, site):
        """Konto widziane przez kolejne żądanie (nie tylko w sesji)."""
        res = self.klient(site.domain).get("/", secure=self.secure)
        user = res.wsgi_request.user
        return user.pk if user.is_authenticated else None

    def backend_na(self, site):
        return self.klient(site.domain).session.get(BACKEND_SESSION_KEY)

    def ciasteczko_stanu(self, site):
        nazwa = (
            przejscie.CIASTECZKO_STANU
            if self.secure
            else przejscie.CIASTECZKO_STANU_HTTP
        )
        ciastko = self.klient(site.domain).cookies.get(nazwa)
        return ciastko.value if ciastko else None


@pytest.fixture(autouse=True)
def _domeny_instalacji(settings):
    """Domeny uczelni z fikstur multisite + host klienta testowego."""
    settings.ALLOWED_HOSTS = [*DOMENY, "alias.localhost", "testserver"]


def _trzecia_uczelnia():
    return baker.make(
        Uczelnia,
        skrot="U3",
        nazwa="Uczelnia Trzecia",
        site=baker.make(Site, domain="uczelnia3.localhost", name="U3"),
    )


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


def _na_logowanie(res):
    return urlsplit(res["Location"]).path == reverse("login_form")


def _odmowa(res):
    """Odmowa kroku 3 kończy się na neutralnej stronie głównej — nie na
    ``login_form`` (przy SSO ten sam adres sam odbija na serwer logowania)."""
    return res.status_code == 302 and res["Location"] == "/"


# --- Przebieg poprawny ---


@pytest.mark.django_db
def test_pelne_przejscie_loguje_na_drugiej_domenie(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    res = p.przejdz_na(site1, uczelnia2)

    assert res.status_code == 302
    assert res["Location"] == POWROT
    assert res["Referrer-Policy"] == "no-referrer"
    assert p.zalogowany_na(site2) == redaktor.pk
    assert p.kto_na(site2) == redaktor.pk
    assert p.backend_na(site2) == przejscie.DOMYSLNY_BACKEND


@pytest.mark.django_db
def test_pelne_przejscie_po_https(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka(secure=True)
    p.zaloguj(redaktor, site1)

    res = p.przejdz_na(site1, uczelnia2)

    assert res["Location"] == POWROT
    assert p.kto_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_https_ignoruje_ciasteczko_bez_prefiksu(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """Przy HTTPS liczy się tylko ``__Host-`` — ciasteczko bez prefiksu (np.
    podrzucone z subdomeny) nie zastąpi go."""
    p = Przegladarka(secure=True)
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    klient_b = p.klient(site2.domain)
    wartosc = klient_b.cookies[przejscie.CIASTECZKO_STANU].value
    del klient_b.cookies[przejscie.CIASTECZKO_STANU]
    klient_b.cookies[przejscie.CIASTECZKO_STANU_HTTP] = wartosc

    p.zatwierdz(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_kroki_ida_tylko_przez_domeny_uczelni(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    krok0 = p.kliknij(site1, uczelnia2)
    krok1 = p.get(krok0["Location"])
    krok2 = p.get(krok1["Location"])

    assert urlsplit(krok0["Location"]).netloc == site2.domain
    assert urlsplit(krok1["Location"]).netloc == site1.domain
    assert urlsplit(krok2["Location"]).netloc == site2.domain
    for res in (krok0, krok1, krok2):
        assert res["Referrer-Policy"] == "no-referrer"
    assert przejscie.PARAMETR_TOKENU in _parametry(krok2["Location"])


@pytest.mark.django_db
def test_port_z_hosta_nie_trafia_do_adresu(
    redaktor, site1, site2, uczelnia1, uczelnia2, settings
):
    settings.DEBUG = False
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.klienci[site1.domain].defaults["HTTP_HOST"] = f"{site1.domain}:9999"

    res = p.kliknij(site1, uczelnia2)

    assert urlsplit(res["Location"]).netloc == site2.domain


@pytest.mark.django_db
def test_ciasteczko_stanu_host_only_https(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka(secure=True)
    p.zaloguj(redaktor, site1)
    res = p.get(p.kliknij(site1, uczelnia2)["Location"])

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

    p.przejdz_na(site1, uczelnia2)

    assert p.backend_na(site2) == ORCID


@pytest.mark.django_db
def test_nieznany_backend_zastapiony_domyslnym(
    redaktor, site1, site2, uczelnia1, uczelnia2, settings
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1, backend=ORCID)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    settings.AUTHENTICATION_BACKENDS = [przejscie.DOMYSLNY_BACKEND]

    p.zatwierdz(odnosnik)

    assert p.backend_na(site2) == przejscie.DOMYSLNY_BACKEND


@pytest.mark.django_db
@pytest.mark.parametrize(
    "powrot,oczekiwany",
    [
        ("//evil.example.org/", "/"),
        ("https://evil.example.org/", "/"),
        ("/szukaj/?next=/rok/2020/", "/szukaj/?next=/rok/2020/"),
    ],
)
def test_sciezka_powrotu(
    redaktor, site1, site2, uczelnia1, uczelnia2, powrot, oczekiwany
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    res = p.przejdz_na(site1, uczelnia2, powrot=powrot)

    assert res["Location"] == oczekiwany
    assert p.zalogowany_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_powtorka_w_tej_samej_przegladarce_bez_bledu(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """Odświeżenie / „wstecz” po udanym przejściu: dalej zalogowany, powrót
    na stronę, bez wyrzucania na logowanie."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    p.zatwierdz(odnosnik)

    res = p.zatwierdz(odnosnik)

    assert res["Location"] == POWROT
    assert p.kto_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_to_samo_konto_juz_zalogowane_na_b(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(redaktor, site2)

    res = p.przejdz_na(site1, uczelnia2)

    assert res["Location"] == POWROT
    assert p.kto_na(site2) == redaktor.pk


# --- Strona potwierdzenia (krok 3) ---


def _post_kroku3(przegladarka, site, odnosnik, decyzja="przejdz"):
    return przegladarka.post(
        f"http://{site.domain}{reverse('przejscie_z_uczelni')}",
        {
            przejscie.PARAMETR_TOKENU: _parametry(odnosnik)[przejscie.PARAMETR_TOKENU],
            "decyzja": decyzja,
        },
    )


@pytest.mark.django_db
def test_otwarcie_odnosnika_nikogo_nie_loguje(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """GET kroku 3 tylko pokazuje stronę z nazwą konta — logowanie dopiero
    po kliknięciu „Przejdź”."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")

    res = p.get(odnosnik)

    assert res.status_code == 200
    assert p.zalogowany_na(site2) is None
    tresc = res.content.decode()
    assert redaktor.username in tresc
    assert uczelnia2.nazwa in tresc
    assert res["X-Frame-Options"] == "DENY"
    # ``no-referrer`` dałby ``Origin: null`` przy wysłaniu formularza.
    assert res["Referrer-Policy"] == "same-origin"
    assert "no-store" in res["Cache-Control"] or "no-cache" in res["Cache-Control"]


@pytest.mark.django_db
def test_anuluj_nie_loguje_i_zuzywa_token(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    stan = p.ciasteczko_stanu(site2)

    res = p.zatwierdz(odnosnik, decyzja="anuluj")

    assert res["Location"] == "/"
    assert p.zalogowany_na(site2) is None
    p.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = stan
    _post_kroku3(p, site2, odnosnik)
    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_potwierdzenie_wymaga_csrf_domeny_docelowej(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    klient = Client(HTTP_HOST=site2.domain, enforce_csrf_checks=True)
    klient.cookies[przejscie.CIASTECZKO_STANU_HTTP] = p.ciasteczko_stanu(site2)

    res = klient.post(
        reverse("przejscie_z_uczelni"),
        {
            przejscie.PARAMETR_TOKENU: _parametry(odnosnik)[przejscie.PARAMETR_TOKENU],
            "decyzja": "przejdz",
        },
    )

    assert res.status_code == 403
    assert SESSION_KEY not in klient.session


@pytest.mark.django_db
def test_post_tokenu_z_innej_przegladarki_odrzucony(
    napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Pominięcie strony potwierdzenia (POST wprost) nic nie daje bez
    ciasteczka stanu przeglądarki, która zaczęła przejście."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    odnosnik = atak.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")

    ofiara = Przegladarka()
    res = _post_kroku3(ofiara, site2, odnosnik)

    assert _odmowa(res)
    assert ofiara.kto_na(site2) is None


@pytest.mark.django_db
def test_za_pozne_klikniecie_przejdz(
    redaktor, site1, site2, uczelnia1, uczelnia2, monkeypatch
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    assert p.get(odnosnik).status_code == 200
    monkeypatch.setattr(przejscie, "CZAS_NA_POTWIERDZENIE", -1)

    res = _post_kroku3(p, site2, odnosnik)

    assert _odmowa(res)
    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
@pytest.mark.parametrize("secure", [False, True])
def test_pelne_przejscie_z_wlaczonym_csrf(
    redaktor, site1, site2, uczelnia1, uczelnia2, secure
):
    """Jak w przeglądarce: CSRF wymuszony na obu domenach, formularze
    wysyłane z tokenem ze strony i nagłówkiem ``Origin``."""
    p = Przegladarka(secure=secure, csrf=True)
    p.zaloguj(redaktor, site1)

    res = p.przejdz_na(site1, uczelnia2)

    assert res["Location"] == POWROT
    assert p.zalogowany_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_potwierdzenie_z_origin_null_odrzucone(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """Dowód, że polityka odsyłacza ma znaczenie: przy ``no-referrer``
    przeglądarka wysłałaby ``Origin: null`` — Django odrzuca taki POST."""
    p = Przegladarka(csrf=True)
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    strona = p.get(odnosnik)
    klient = p.klient(site2.domain)

    res = klient.post(
        reverse("przejscie_z_uczelni"),
        {
            przejscie.PARAMETR_TOKENU: _parametry(odnosnik)[przejscie.PARAMETR_TOKENU],
            "decyzja": "przejdz",
            "csrfmiddlewaretoken": _token_csrf(strona.content),
        },
        HTTP_ORIGIN="null",
    )

    assert res.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    "krok", ["przejscie_anuluj", "przejscie_start", "przejdz_na_uczelnie"]
)
def test_odmowy_ignoruja_powrot_z_adresu(
    redaktor, site1, site2, uczelnia1, uczelnia2, krok
):
    """Podesłany adres z ``powrot=/accounts/login/`` nie może otworzyć strony
    logowania (przy SSO loguje sama i mogłaby podmienić konto)."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(redaktor, site2)
    logowanie = reverse("login_form")
    sciezka = (
        reverse(krok, args=[uczelnia2.pk])
        if krok == "przejdz_na_uczelnie"
        else reverse(krok)
    )
    host = site1.domain if krok == "przejdz_na_uczelnie" else site2.domain

    res = p.get(f"http://{host}{sciezka}?powrot={logowanie}&z=abc")

    assert res["Location"] == "/"


@pytest.mark.django_db
def test_odmowa_kroku2_nie_przenosi_powrotu(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_startowy = atak.kliknij(site1, uczelnia2, powrot=reverse("login_form"))[
        "Location"
    ]

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    krok2 = ofiara.przejdz(link_startowy, zatrzymaj_na="przejscie_wydaj_token")
    anuluj = ofiara.get(krok2)["Location"]

    assert przejscie.PARAMETR_POWROTU not in _parametry(anuluj)
    assert ofiara.get(anuluj)["Location"] == "/"


@pytest.mark.django_db
@pytest.mark.parametrize("krok", ["przejscie_start", "przejscie_z_uczelni"])
def test_kroki_na_aliasie_odrzucone(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2, settings, krok
):
    """Adres bez własnego ``Site`` rozwiązuje się przez ``SITE_ID`` na B,
    ale ciasteczko stanu żyje tylko pod domeną kanoniczną — na aliasie nic
    nie ustawiamy i niczego nie realizujemy."""
    settings.SITE_ID = site2.pk
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    odnosnik = atak.przejdz_na(site1, uczelnia2, zatrzymaj_na=krok)
    czesci = urlsplit(odnosnik)
    na_aliasie = f"http://alias.localhost{czesci.path}?{czesci.query}"

    ofiara = Przegladarka()
    res = ofiara.get(na_aliasie)

    assert res.status_code == 302
    assert res["Location"] == "/"
    ciastko = ofiara.klient("alias.localhost").cookies.get(
        przejscie.CIASTECZKO_STANU_HTTP
    )
    assert ciastko is None or ciastko.value == ""


@pytest.mark.django_db
def test_token_z_ciasteczkiem_na_aliasie_odrzucony(
    redaktor, site1, site2, uczelnia1, uczelnia2, settings
):
    """Nawet z pasującym ciasteczkiem stanu pod aliasem krok 3 odmawia —
    przejście realizuje się tylko pod domeną kanoniczną uczelni."""
    settings.SITE_ID = site2.pk
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    p.klient("alias.localhost").cookies[przejscie.CIASTECZKO_STANU_HTTP] = (
        p.ciasteczko_stanu(site2)
    )
    czesci = urlsplit(odnosnik)

    res = p.get(f"http://alias.localhost{czesci.path}?{czesci.query}")

    assert _odmowa(res)


# --- Cudzy odnośnik nikogo nie loguje (login CSRF / podmiana sesji) ---


@pytest.mark.django_db
def test_odnosnik_z_tokenem_w_innej_przegladarce(
    napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Napastnik przechwytuje własny odnośnik z tokenem i podsyła ofierze."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    odnosnik = atak.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")

    ofiara = Przegladarka()
    res = ofiara.zatwierdz(odnosnik)

    assert ofiara.kto_na(site2) is None
    assert _odmowa(res)


@pytest.mark.django_db
def test_odrzucony_token_jest_zuzyty(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Token, który raz odrzucono (np. w cudzej przeglądarce), nie zadziała
    później — nawet z właściwym ciasteczkiem stanu."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    Przegladarka().zatwierdz(odnosnik)

    res = p.zatwierdz(odnosnik)

    assert p.zalogowany_na(site2) is None
    assert _odmowa(res)


@pytest.mark.django_db
def test_podeslany_link_startowy_nie_podmienia_konta(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Wspólna przeglądarka: Alicja na A, Bob na B. Ktoś podsyła link
    startowy (krok 1) — Bob zostaje Bobem."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_startowy = atak.kliknij(site1, uczelnia2)["Location"]

    wspolna = Przegladarka()
    wspolna.zaloguj(redaktor, site1)
    wspolna.zaloguj(napastnik, site2)
    wspolna.przejdz(link_startowy)

    assert wspolna.kto_na(site2) == napastnik.pk


@pytest.mark.django_db
def test_podeslany_link_startowy_nie_loguje_anonimowego(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_startowy = atak.kliknij(site1, uczelnia2)["Location"]

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    ofiara.przejdz(link_startowy)

    assert ofiara.kto_na(site2) is None


@pytest.mark.django_db
def test_podeslany_link_do_kroku2_nie_wystawia_tokenu(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Napastnik zna swój stan i nonce, wysyła zalogowanej ofierze link do
    kroku 2. Sesja ofiary na A nie ma tego nonce — tokenu nie ma."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_krok2 = atak.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_wydaj_token")

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    res = ofiara.get(link_krok2)

    assert przejscie.PARAMETR_TOKENU not in _parametry(res["Location"])
    assert ofiara.kto_na(site2) is None


@pytest.mark.django_db
def test_link_startowy_z_nonce_napastnika_i_podejrzany_stan(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Napastnik podsyła link startowy ze SWOIM nonce. Ciasteczko ofiary na B
    dostaje nonce napastnika; A odmawia (sesja ofiary go nie ma) i od razu
    anuluje przejście na B. Nawet gdy napastnik podejrzy adres kroku 2 ofiary
    i weźmie na jego podstawie token dla siebie — ofiara nie zostaje nim."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_startowy = atak.kliknij(site1, uczelnia2)["Location"]

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    podejrzany = ofiara.przejdz(link_startowy, zatrzymaj_na="przejscie_wydaj_token")
    res = ofiara.przejdz(podejrzany)
    assert _endpoint(ofiara.ostatni_url) == "przejscie_anuluj"
    assert ofiara.ciasteczko_stanu(site2) in (None, "")

    token_napastnika = atak.get(podejrzany)["Location"]
    assert przejscie.PARAMETR_TOKENU in _parametry(token_napastnika)
    ofiara.zatwierdz(token_napastnika)

    assert ofiara.kto_na(site2) is None
    assert res.status_code == 302


@pytest.mark.django_db
def test_niezalogowany_na_a_nie_zostawia_stanu_w_adresie_logowania(
    napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Niezalogowany na A dostaje anulowanie na B, a nie stronę logowania A
    z hashem stanu w ``?next=`` (który mógłby tam zostać na dłużej)."""
    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_startowy = atak.kliknij(site1, uczelnia2)["Location"]

    ofiara = Przegladarka()
    podejrzany = ofiara.przejdz(link_startowy, zatrzymaj_na="przejscie_wydaj_token")
    res = ofiara.get(podejrzany)

    assert urlsplit(res["Location"]).netloc == site2.domain
    assert _endpoint(res["Location"]) == "przejscie_anuluj"
    ofiara.przejdz(res["Location"])
    assert ofiara.ciasteczko_stanu(site2) in (None, "")


@pytest.mark.django_db
def test_podejrzany_stan_ofiary_nie_loguje_jej_na_konto_napastnika(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Napastnik podejrzał adres kroku 2 ofiary (jej hash stanu i nonce).
    Bierze na A token dla siebie z hashem ofiary (własny nonce) i podsyła
    go ofierze w trakcie jej przejścia — ofiara nie zostaje napastnikiem."""
    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    link_ofiary = ofiara.przejdz_na(
        site1, uczelnia2, zatrzymaj_na="przejscie_wydaj_token"
    )
    stan_ofiary = _parametry(link_ofiary)[przejscie.PARAMETR_STANU]

    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_ataku = atak.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_wydaj_token")
    res = atak.get(
        _z_parametrami(link_ataku, **{przejscie.PARAMETR_STANU: stan_ofiary})
    )
    odnosnik_napastnika = res["Location"]
    assert przejscie.PARAMETR_TOKENU in _parametry(odnosnik_napastnika)

    ofiara.zatwierdz(odnosnik_napastnika)

    assert ofiara.kto_na(site2) is None

    # Nonce ofiary w sesji napastnika nic nie daje.
    res = atak.get(
        _z_parametrami(
            link_ofiary,
            **{przejscie.PARAMETR_INICJACJI: _parametry(link_ofiary)["inicjacja"]},
        )
    )
    assert przejscie.PARAMETR_TOKENU not in _parametry(res["Location"])


@pytest.mark.django_db
def test_wlasne_klikniecie_nie_podmienia_innego_konta_na_b(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Alicja na A sama klika „przejdź na B”, a na B jest zalogowany Bob —
    Bob nie zostaje wylogowany, Alicja dostaje komunikat."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(napastnik, site2)

    res = p.przejdz_na(site1, uczelnia2)

    assert res["Location"] == "/"
    assert p.kto_na(site2) == napastnik.pk


@pytest.mark.django_db
def test_sesja_loginas_na_b_nie_jest_podmieniana(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Na B trwa „zaloguj jako” (tu jako ``napastnik``) — przejście jej nie
    przerywa ani nie podmienia konta."""
    from loginas import settings as la_settings

    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(napastnik, site2)
    sesja = p.klient(site2.domain).session
    sesja[la_settings.USER_SESSION_FLAG] = "1"
    sesja.save()

    p.przejdz_na(site1, uczelnia2)

    assert la_settings.USER_SESSION_FLAG in p.klient(site2.domain).session
    assert p.kto_na(site2) == napastnik.pk


@pytest.mark.django_db
def test_loginas_na_b_na_to_samo_konto_nie_jest_przerywane(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """Na B ktoś jest „zalogowany jako” redaktor (to samo konto, które
    przechodzi z A) — przejście nie może zamienić tej sesji w zwykłą."""
    from loginas import settings as la_settings

    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(redaktor, site2)
    sesja = p.klient(site2.domain).session
    sesja[la_settings.USER_SESSION_FLAG] = "1"
    sesja.save()

    res = p.przejdz_na(site1, uczelnia2)

    assert res["Location"] == "/"
    assert la_settings.USER_SESSION_FLAG in p.klient(site2.domain).session


@pytest.mark.django_db
def test_podglad_jako_gosc_nie_ukrywa_konta_na_b(
    redaktor, superuser_multisite, site1, site2, uczelnia1, uczelnia2
):
    """Podgląd „jako gość” podmienia ``request.user`` na anonimowego, ale
    sesja na B nadal należy do konta — kliknięcie „Przejdź” (POST z adresem
    podglądu) nie może jej podmienić."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(superuser_multisite, site2)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")

    sciezka = reverse("przejscie_z_uczelni")
    res = p.post(
        f"http://{site2.domain}{sciezka}?podglad_motywu=1&podglad_jako=gosc",
        {
            przejscie.PARAMETR_TOKENU: _parametry(odnosnik)[przejscie.PARAMETR_TOKENU],
            "decyzja": "przejdz",
        },
    )

    assert _odmowa(res)
    assert p.zalogowany_na(site2) == superuser_multisite.pk


@pytest.mark.django_db
def test_martwa_sesja_zablokowanego_konta_nie_blokuje_przejscia(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    p.zaloguj(napastnik, site2)
    napastnik.is_active = False
    napastnik.save()

    p.przejdz_na(site1, uczelnia2)

    assert p.zalogowany_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_wymuszona_zmiana_hasla_na_a_nie_zostawia_stanu(
    redaktor, napastnik, site1, site2, uczelnia1, uczelnia2
):
    """Middleware zmiany hasła nie przechwytuje kroku 2 — widok odmawia
    (cudzy nonce) i anuluje stan na B zamiast zostawić go na 120 s."""
    from password_policies.models import PasswordChangeRequired

    atak = Przegladarka()
    atak.zaloguj(napastnik, site1)
    link_startowy = atak.kliknij(site1, uczelnia2)["Location"]

    ofiara = Przegladarka()
    ofiara.zaloguj(redaktor, site1)
    PasswordChangeRequired.objects.create(user=redaktor)
    krok2 = ofiara.przejdz(link_startowy, zatrzymaj_na="przejscie_wydaj_token")

    res = ofiara.get(krok2)

    assert _endpoint(res["Location"]) == "przejscie_anuluj"
    ofiara.przejdz(res["Location"])
    assert ofiara.ciasteczko_stanu(site2) in (None, "")


@pytest.mark.django_db
def test_strona_potwierdzenia_po_anulowaniu_nie_pokazuje_sie(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    stan = p.ciasteczko_stanu(site2)
    p.zatwierdz(odnosnik, decyzja="anuluj")
    p.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = stan

    assert _odmowa(p.get(odnosnik))


@pytest.mark.django_db
def test_strona_potwierdzenia_bez_analityki(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    """Token jest w adresie strony — skrypt analityki by go wysłał."""
    uczelnia2.google_analytics_property_id = "G-PRZEJSCIE1"
    uczelnia2.save()
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    p.klient(site2.domain).cookies["cookielaw_accepted"] = "1"
    # Kontrola: na zwykłej stronie tej uczelni analityka jest.
    assert b"G-PRZEJSCIE1" in p.klient(site2.domain).get("/").content

    res = p.get(odnosnik)

    assert res.status_code == 200
    assert b"G-PRZEJSCIE1" not in res.content


@pytest.mark.django_db
def test_krok0_wymaga_csrf(redaktor, site1, uczelnia2):
    klient = Client(HTTP_HOST=site1.domain, enforce_csrf_checks=True)
    klient.force_login(redaktor, backend=przejscie.DOMYSLNY_BACKEND)

    res = klient.post(reverse("przejdz_na_uczelnie", args=[uczelnia2.pk]))

    assert res.status_code == 403


@pytest.mark.django_db
def test_krok0_get_niczego_nie_rozpoczyna(redaktor, site1, uczelnia2):
    """GET (np. powrót po zalogowaniu, gdy sesja wygasła przed kliknięciem)
    wraca na stronę zamiast zaczynać przejście albo dawać błąd 405."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    sciezka = reverse("przejdz_na_uczelnie", args=[uczelnia2.pk])
    res = p.get(f"http://{site1.domain}{sciezka}?powrot={POWROT}")

    assert res.status_code == 302
    assert res["Location"] == "/"
    assert przejscie.SESJA_INICJACJE not in p.klient(site1.domain).session


@pytest.mark.django_db
def test_krok0_niezalogowany_wraca_po_zalogowaniu_na_strone(site1, uczelnia2):
    res = Przegladarka().kliknij(site1, uczelnia2)

    assert _na_logowanie(res)
    assert _parametry(res["Location"])["next"] == POWROT


@pytest.mark.django_db
def test_krok0_na_aliasie_bez_wlasnego_site(redaktor, site1, uczelnia1, uczelnia2):
    """Host bez własnego ``Site`` (uczelnia z ``SITE_ID``) — sesja z aliasu
    nie przejdzie przez kroki na domenie z ``Site``; nic nie zaczynamy."""
    p = Przegladarka()
    alias = Site(domain="alias.localhost")
    p.zaloguj(redaktor, alias)

    res = p.kliknij(alias, uczelnia2)

    assert res["Location"] == POWROT


# --- Odrzucone tokeny ---


@pytest.mark.django_db
def test_token_jednorazowy(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Ktoś, kto zna i token, i ciasteczko stanu, nie użyje go drugi raz."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    stan = p.ciasteczko_stanu(site2)

    p.zatwierdz(odnosnik)
    assert p.zalogowany_na(site2) == redaktor.pk

    druga = Przegladarka()
    druga.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = stan
    res = druga.zatwierdz(odnosnik)

    assert druga.zalogowany_na(site2) is None
    assert _odmowa(res)


@pytest.mark.django_db
def test_krok3_kasuje_ciasteczko_stanu(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")

    res = p.zatwierdz(odnosnik)

    assert res.cookies[przejscie.CIASTECZKO_STANU_HTTP].value == ""


@pytest.mark.django_db
def test_token_wygasly(redaktor, site1, site2, uczelnia1, uczelnia2, monkeypatch):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    monkeypatch.setattr(przejscie, "CZAS_WAZNOSCI", -1)

    p.zatwierdz(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_token_na_innym_site_odrzucony(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Token wystawiony dla B nie zaloguje na A (nawet z ciasteczkiem stanu)."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    czesci = urlsplit(odnosnik)

    inny = Przegladarka()
    inny.klient(site1.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = (
        p.ciasteczko_stanu(site2)
    )
    inny.zatwierdz(f"http://{site1.domain}{czesci.path}?{czesci.query}")

    assert inny.zalogowany_na(site1) is None


@pytest.mark.django_db
def test_zmieniony_podpis_odrzucony(redaktor, site1, site2, uczelnia1, uczelnia2):
    """Prawdziwy token i ciasteczko, zmieniony tylko podpis → odmowa; ten sam
    token z właściwym podpisem nadal działa (podpis był jedyną przeszkodą)."""
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    token = _parametry(odnosnik)[przejscie.PARAMETR_TOKENU]
    tresc, _, podpis = token.rpartition(":")
    zly = f"{tresc}:{'A' if podpis[0] != 'A' else 'B'}{podpis[1:]}"

    stan = p.ciasteczko_stanu(site2)

    p.zatwierdz(_z_parametrami(odnosnik, **{przejscie.PARAMETR_TOKENU: zly}))
    assert p.zalogowany_na(site2) is None

    # Nieudana próba kasuje ciasteczko stanu — przywracamy je, żeby sprawdzić,
    # że sam token (z dobrym podpisem) był jeszcze ważny.
    p.klient(site2.domain).cookies[przejscie.CIASTECZKO_STANU_HTTP] = stan
    p.zatwierdz(odnosnik)
    assert p.zalogowany_na(site2) == redaktor.pk


@pytest.mark.django_db
def test_podrobiony_token_odrzucony(redaktor, site2, uczelnia2):
    token = signing.dumps({"u": redaktor.pk, "s": site2.pk}, salt="inny-salt")

    p = Przegladarka()
    p.get(f"http://{site2.domain}{reverse('przejscie_z_uczelni')}?token={token}")

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_konto_dezaktywowane_po_wystawieniu(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    BppUser.objects.filter(pk=redaktor.pk).update(is_active=False)

    p.zatwierdz(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_zmiana_hasla_uniewaznia_token(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    redaktor.set_password(HASLO[::-1])  # inne niż poprzednie
    redaktor.save()

    p.zatwierdz(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_odebrany_dostep_po_wystawieniu(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    redaktor.accessible_uczelnie.remove(uczelnia2)

    p.zatwierdz(odnosnik)

    assert p.zalogowany_na(site2) is None


@pytest.mark.django_db
def test_token_nie_zawiera_hasha_sesji(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    odnosnik = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_z_uczelni")
    payload = signing.loads(
        _parametry(odnosnik)[przejscie.PARAMETR_TOKENU], salt=przejscie.SALT
    )

    assert redaktor.get_session_auth_hash() not in payload.values()


# --- Krok 0 i 2 (A) odrzucone ---


@pytest.mark.django_db
def test_krok0_bez_dostepu_do_uczelni(staff_user_uczelnia1, site1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(staff_user_uczelnia1, site1)

    res = p.kliknij(site1, uczelnia2)

    assert res["Location"] == POWROT


@pytest.mark.django_db
def test_krok0_zwykle_konto(site1, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(_konto("autor"), site1)

    res = p.kliknij(site1, uczelnia2)

    assert res["Location"] == POWROT


@pytest.mark.django_db
def test_krok0_sesja_loginas(redaktor, site1, uczelnia2):
    from loginas import settings as la_settings

    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    sesja = p.klient(site1.domain).session
    sesja[la_settings.USER_SESSION_FLAG] = "1"
    sesja.save()

    res = p.kliknij(site1, uczelnia2)

    assert res["Location"] == POWROT


@pytest.mark.django_db
@pytest.mark.parametrize("stan", ["", "x", "A" * 64, "g" * 64])
def test_krok2_bez_poprawnego_stanu(redaktor, site1, site2, uczelnia1, uczelnia2, stan):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    link = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_wydaj_token")

    res = p.get(_z_parametrami(link, **{przejscie.PARAMETR_STANU: stan}))

    assert _endpoint(res["Location"]) == "przejscie_anuluj"
    assert urlsplit(res["Location"]).netloc == site2.domain


@pytest.mark.django_db
def test_krok2_inicjacja_jednorazowa(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    link = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_wydaj_token")

    pierwszy = p.get(link)
    drugi = p.get(link)

    assert przejscie.PARAMETR_TOKENU in _parametry(pierwszy["Location"])
    assert przejscie.PARAMETR_TOKENU not in _parametry(drugi["Location"])


@pytest.mark.django_db
def test_krok2_inicjacja_dla_innej_uczelni(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    trzecia = _trzecia_uczelnia()
    redaktor.accessible_uczelnie.add(trzecia)
    p = Przegladarka()
    p.zaloguj(redaktor, site1)
    link = p.przejdz_na(site1, uczelnia2, zatrzymaj_na="przejscie_wydaj_token")
    czesci = urlsplit(link)
    inny = czesci._replace(
        path=reverse("przejscie_wydaj_token", args=[trzecia.pk])
    ).geturl()

    res = p.get(inny)

    assert przejscie.PARAMETR_TOKENU not in _parametry(res["Location"])


# --- Krok 1 (B) odrzucony ---


@pytest.mark.django_db
@pytest.mark.parametrize("z", ["", "abc", "999999"])
def test_start_z_nieznana_uczelnia_zrodlowa(site2, uczelnia1, uczelnia2, z):
    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"),
        {"z": z, "inicjacja": "x" * 43, "powrot": POWROT},
    )

    assert res["Location"] == "/"
    assert przejscie.CIASTECZKO_STANU_HTTP not in res.cookies


@pytest.mark.django_db
def test_start_ta_sama_uczelnia(site2, uczelnia1, uczelnia2):
    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"), {"z": uczelnia2.pk, "inicjacja": "x" * 43}
    )

    assert res["Location"] == "/"
    assert przejscie.CIASTECZKO_STANU_HTTP not in res.cookies


@pytest.mark.django_db
def test_start_bez_inicjacji(site2, uczelnia1, uczelnia2):
    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"), {"z": uczelnia1.pk}
    )

    assert przejscie.CIASTECZKO_STANU_HTTP not in res.cookies


@pytest.mark.django_db
def test_start_zrodlo_spoza_allowed_hosts(site1, site2, uczelnia1, uczelnia2, settings):
    settings.ALLOWED_HOSTS = [site2.domain]

    res = Client(HTTP_HOST=site2.domain).get(
        reverse("przejscie_start"), {"z": uczelnia1.pk, "inicjacja": "x" * 43}
    )

    assert przejscie.CIASTECZKO_STANU_HTTP not in res.cookies
    assert urlsplit(res["Location"]).netloc == ""


@pytest.mark.parametrize(
    "sciezka,oczekiwana",
    [
        ("/rok/2020/?a=1", "/rok/2020/?a=1"),
        ("https://evil.example.org/", "/"),
        ("//evil.example.org/", "/"),
        ("/\\evil.example.org/", "/"),
        ("javascript:alert(1)", "/"),
        ("/a\r\nLocation: x", "/"),
        ("/" + "a" * 2000, "/"),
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
    trzecia = _trzecia_uczelnia()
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


@pytest.mark.django_db
def test_lista_pomija_domeny_spoza_allowed_hosts(
    superuser_multisite, uczelnia1, uczelnia2, site1, settings
):
    settings.ALLOWED_HOSTS = [site1.domain]

    assert przejscie.uczelnie_do_przejscia(superuser_multisite, uczelnia1) == []


# --- Menu ---


@pytest.mark.django_db
def test_menu_pokazuje_przejscie_w_instalacji_wielouczelnianej(
    redaktor, site1, site2, uczelnia1, uczelnia2
):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    tresc = html.unescape(p.get(f"http://{site1.domain}/").content.decode())

    assert f"przejdź na {uczelnia2.skrot}" in tresc
    assert f"przejdź na {uczelnia1.skrot}" not in tresc
    assert reverse("przejdz_na_uczelnie", args=[uczelnia2.pk]) in tresc
    assert 'method="post"' in tresc


@pytest.mark.django_db
def test_menu_admina_pokazuje_przejscie(redaktor, site1, site2, uczelnia1, uczelnia2):
    p = Przegladarka()
    p.zaloguj(redaktor, site1)

    tresc = p.get(f"http://{site1.domain}{reverse('admin:index')}").content.decode()

    assert f"🏛️ przejdź na {uczelnia2.skrot}" in tresc
    assert reverse("przejdz_na_uczelnie", args=[uczelnia2.pk]) in tresc
    assert f'name="powrot" value="{reverse("admin:index")}"' in tresc


@pytest.mark.django_db
def test_menu_bez_przejscia_przy_jednej_uczelni(admin_client, uczelnia):
    tresc = admin_client.get("/").content.decode()

    assert "przejdź na" not in tresc
    assert "przejscie-miedzy-uczelniami.js" not in tresc


@pytest.mark.django_db
def test_menu_ukryte_na_aliasie_bez_wlasnego_site(
    redaktor, site1, uczelnia1, uczelnia2
):
    p = Przegladarka()
    alias = Site(domain="alias.localhost")
    p.zaloguj(redaktor, alias)

    tresc = p.get("http://alias.localhost/").content.decode()

    assert "przejdź na" not in tresc


def test_ciasteczko_sesji_nie_strict(settings):
    """Krok 2 to nawigacja z innej domeny — ciasteczko sesji A musi wtedy
    dojść (SameSite=Lax). ``Strict`` po cichu zepsułby przejście."""
    assert settings.SESSION_COOKIE_SAMESITE != "Strict"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "domena",
    [
        "uczelnia2.localhost/evil",
        "uczelnia2.localhost:80@evil.example.org",
        "uczelnia2.localhost:x",
        "uczelnia2.localhost.",
        "",
    ],
)
def test_domena_site_walidowana_w_calosci(domena):
    assert not przejscie.domena_dozwolona(Site(domain=domena))


def test_domena_site_dozwolona():
    assert przejscie.domena_dozwolona(Site(domain="uczelnia2.localhost"))


def test_domena_site_z_portem_odrzucona():
    """Middleware szuka ``Site`` po samym hoście — domena z portem nie
    rozwiązałaby się na tę uczelnię."""
    assert not przejscie.domena_dozwolona(Site(domain="uczelnia2.localhost:8000"))
