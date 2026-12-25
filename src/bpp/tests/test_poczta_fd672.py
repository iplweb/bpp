"""FD#672: nadawca i serwer SMTP maili per uczelnia.

``DEFAULT_FROM_EMAIL_<SKROT>``, ``SERVER_EMAIL_<SKROT>`` i
``EMAIL_URL_<SKROT>`` nadpisują ustawienia ogólne dla uczelni o danym
skrócie; bez nich obowiązują ``DEFAULT_FROM_EMAIL`` / ``SERVER_EMAIL`` /
``EMAIL_URL``.
"""

from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from model_bakery import baker

from bpp import poczta
from bpp.models import Uczelnia
from django_bpp.poczta_env import poczta_uczelni_z_env, sufiks_dla_skrotu

OGOLNY = "BPP <serwer@iplweb.pl>"
OGOLNY_SERWER = "BPP <root@iplweb.pl>"
UAFM = "BPP <bpp@abc.edu.pl>"
UAFM_SERWER = "BPP serwer <bpp-serwer@abc.edu.pl>"

POCZTA = {
    "UAFM": {
        "DEFAULT_FROM_EMAIL": UAFM,
        "SERVER_EMAIL": UAFM_SERWER,
        "POLACZENIE": {
            "host": "smtp.example.edu.pl",
            "port": 25,
            "username": "",
            "password": "",
            "use_tls": True,
            "use_ssl": False,
        },
    }
}

ustawienia = override_settings(
    DEFAULT_FROM_EMAIL=OGOLNY,
    SERVER_EMAIL=OGOLNY_SERWER,
    POCZTA_UCZELNI=POCZTA,
    ADMINS=[("Admin", "admin@example.com")],
    EMAIL_SUBJECT_PREFIX="[BPP] ",
)


# --- parsowanie zmiennych środowiskowych --------------------------------


def test_poczta_uczelni_z_env():
    wynik = poczta_uczelni_z_env(
        {
            "DEFAULT_FROM_EMAIL": OGOLNY,
            "DEFAULT_FROM_EMAIL_UAFM": UAFM,
            "SERVER_EMAIL_UV": "x@vizja.pl",
            "EMAIL_URL_UAFM": "smtp+tls://smtp.example.edu.pl:25",
            "DEFAULT_FROM_EMAIL_MWSL": "  ",
            "DJANGO_BPP_HOSTNAMES": "a,b",
        }
    )

    assert set(wynik) == {"UAFM", "UV"}
    assert wynik["UAFM"]["DEFAULT_FROM_EMAIL"] == UAFM
    assert wynik["UAFM"]["POLACZENIE"] == {
        "host": "smtp.example.edu.pl",
        "port": 25,
        "username": "",
        "password": "",
        "use_tls": True,
        "use_ssl": False,
    }
    assert wynik["UV"] == {"SERVER_EMAIL": "x@vizja.pl"}


@pytest.mark.parametrize(
    "skrot,sufiks",
    [("UAFM", "UAFM"), ("uv", "UV"), ("UŁ-Lek", "UL_LEK"), ("", None), (None, None)],
)
def test_sufiks_dla_skrotu(skrot, sufiks):
    assert sufiks_dla_skrotu(skrot) == sufiks


# --- wybór nadawcy i serwera ----------------------------------------------


@pytest.mark.django_db
@ustawienia
def test_nadawca_uczelni_z_sufiksem():
    uafm = baker.make(Uczelnia, skrot="UAFM")

    assert poczta.nadawca(uafm) == UAFM
    assert poczta.nadawca_serwera(uafm) == UAFM_SERWER


@pytest.mark.django_db
@ustawienia
def test_nadawca_uczelni_bez_sufiksu_bierze_ogolny():
    vizja = baker.make(Uczelnia, skrot="UV")

    assert poczta.nadawca(vizja) == OGOLNY
    assert poczta.nadawca_serwera(vizja) == OGOLNY_SERWER
    assert poczta.polaczenie(vizja) is None


@ustawienia
def test_bez_uczelni_ustawienia_ogolne():
    assert poczta.nadawca(None) == OGOLNY
    assert poczta.nadawca_serwera(None) == OGOLNY_SERWER
    assert poczta.polaczenie(None) is None


@pytest.mark.django_db
@ustawienia
def test_polaczenie_z_email_url_uczelni():
    uafm = baker.make(Uczelnia, skrot="UAFM")

    with mock.patch.object(poczta.mail, "get_connection") as get_connection:
        poczta.polaczenie(uafm)

    # Do backendu (i do argumentów zadania Celery) idzie tylko sufiks.
    get_connection.assert_called_once_with(fail_silently=False, bpp_sufiks="UAFM")


@pytest.mark.django_db
def test_polaczenie_uczelni_nie_bierze_loginu_ani_tls_z_ogolnego():
    """Serwer uczelni bez loginu i bez TLS nie dostaje danych serwera ogólnego."""
    konfiguracja = poczta_uczelni_z_env(
        {"EMAIL_URL_UAFM": "smtp://relay.abc.edu.pl:25?timeout=7"}
    )
    uafm = baker.make(Uczelnia, skrot="UAFM")

    with override_settings(
        POCZTA_UCZELNI=konfiguracja,
        EMAIL_BACKEND="bpp.poczta.SMTPUczelniBackend",
        EMAIL_HOST_USER="ogolny@iplweb.pl",
        EMAIL_HOST_PASSWORD="".join(["haslo", "-ogolne"]),  # nie sekret
        EMAIL_USE_TLS=True,
    ):
        polaczenie = poczta.polaczenie(uafm)

    assert isinstance(polaczenie, poczta.SMTPUczelniBackend)
    assert polaczenie.host == "relay.abc.edu.pl"
    assert polaczenie.username == ""
    assert polaczenie.password == ""
    assert polaczenie.use_tls is False
    assert polaczenie.use_ssl is False
    assert polaczenie.timeout == 7


@pytest.mark.parametrize(
    "url,port",
    [
        ("smtp+tls://smtp.abc.edu.pl", 587),
        ("smtp+ssl://smtp.abc.edu.pl", 465),
        ("smtp://smtp.abc.edu.pl", 25),
    ],
)
def test_port_domyslny_dla_schematu(url, port):
    """Bez portu w adresie nie wolno brać portu serwera ogólnego."""
    wynik = poczta_uczelni_z_env({"EMAIL_URL_ABC": url})

    assert wynik["ABC"]["POLACZENIE"]["port"] == port


@pytest.mark.parametrize(
    "url", ["smtp+tls://login:haslo@:587", "smtp://relay:abc", "smtp+tls://"]
)
def test_niepoprawny_email_url_uczelni_zatrzymuje_start(url):
    with pytest.raises(ImproperlyConfigured, match="EMAIL_URL_ABC"):
        poczta_uczelni_z_env({"EMAIL_URL_ABC": url})


def test_haslo_nie_trafia_do_argumentow_zadania_celery():
    """Argumenty zadań Celery widać w zdarzeniach monitoringu (Flower)."""
    from bpp.poczta_kolejka import KolejkaPocztyBackend

    with override_settings(POCZTA_UCZELNI={"ABC": {"POLACZENIE": {"password": "x"}}}):
        backend = KolejkaPocztyBackend(bpp_sufiks="ABC")

    assert backend.init_kwargs == {"bpp_sufiks": "ABC"}


def test_backend_uczelni_bez_konfiguracji_w_workerze():
    with override_settings(POCZTA_UCZELNI={}):
        with pytest.raises(ImproperlyConfigured, match="EMAIL_URL_ABC"):
            poczta.SMTPUczelniBackend(bpp_sufiks="ABC")


@pytest.mark.django_db
@ustawienia
def test_kolizja_sufiksow_uczelni_bierze_ustawienia_ogolne():
    """``UAFM`` i ``uafm`` dają ten sam sufiks — żadna nie dostaje cudzych."""
    uafm = baker.make(Uczelnia, skrot="UAFM")
    baker.make(Uczelnia, skrot="u-afm")
    baker.make(Uczelnia, skrot="uafm")

    assert poczta.nadawca(uafm) == OGOLNY
    assert poczta.polaczenie(uafm) is None


@pytest.mark.django_db
@ustawienia
def test_mail_admins_uczelni_fail_silently_dociera_do_polaczenia():
    uafm = baker.make(Uczelnia, skrot="UAFM")

    with mock.patch.object(poczta.mail, "get_connection") as get_connection:
        poczta.mail_admins_uczelni(uafm, "Temat", "Treść", fail_silently=True)

    assert get_connection.call_args.kwargs["fail_silently"] is True


# --- wysyłka ----------------------------------------------------------------


@pytest.mark.django_db
@ustawienia
def test_wyslij_szablon_od_nadawcy_uczelni():
    uafm = baker.make(Uczelnia, skrot="UAFM")

    poczta.wyslij_szablon(uafm, "test_email", ["ktos@example.com"], {"message": "x"})

    assert len(mail.outbox) == 1
    assert mail.outbox[0].from_email == UAFM
    assert mail.outbox[0].to == ["ktos@example.com"]


@pytest.mark.django_db
@ustawienia
def test_wyslij_szablon_przez_polaczenie_uczelni():
    uafm = baker.make(Uczelnia, skrot="UAFM")
    polaczenie = object()

    with (
        mock.patch.object(poczta, "polaczenie", return_value=polaczenie) as p,
        mock.patch.object(poczta, "templated_get_connection") as szablony,
    ):
        poczta.wyslij_szablon(uafm, "test_email", ["ktos@example.com"], {})

    p.assert_called_once_with(uafm)
    assert szablony.return_value.send.call_args.kwargs["connection"] is polaczenie


@pytest.mark.django_db
@ustawienia
def test_mail_admins_uczelni():
    uafm = baker.make(Uczelnia, skrot="UAFM")

    poczta.mail_admins_uczelni(uafm, "Temat", "Treść")

    assert len(mail.outbox) == 1
    wiadomosc = mail.outbox[0]
    assert wiadomosc.from_email == UAFM_SERWER
    assert wiadomosc.to == ["admin@example.com"]
    assert wiadomosc.subject == "[BPP] Temat"


@pytest.mark.django_db
@ustawienia
def test_reset_hasla_od_nadawcy_uczelni(rf):
    from django_bpp.forms import BppPasswordResetForm

    uafm = baker.make(Uczelnia, skrot="UAFM")
    uzytkownik = baker.make(get_user_model(), email="ktos@example.com")
    uzytkownik.set_password("dlugie haslo do testu")
    uzytkownik.save()

    form = BppPasswordResetForm({"email": "ktos@example.com"})
    assert form.is_valid()
    with mock.patch.object(Uczelnia.objects, "get_for_request", return_value=uafm):
        form.save(request=rf.get("/"))

    assert len(mail.outbox) == 1
    assert mail.outbox[0].from_email == UAFM
    assert mail.outbox[0].to == ["ktos@example.com"]


@pytest.mark.django_db
@ustawienia
def test_potwierdzenie_zgloszenia_od_nadawcy_uczelni():
    from zglos_publikacje.models import Zgloszenie_Publikacji
    from zglos_publikacje.powiadomienia import wyslij_potwierdzenie_odbioru

    uafm = baker.make(Uczelnia, skrot="UAFM")
    zgloszenie = baker.make(
        Zgloszenie_Publikacji, email="autor@example.com", tytul_oryginalny="T"
    )
    zgloszenie._uczelnia = uafm

    assert wyslij_potwierdzenie_odbioru(zgloszenie, "nauka.uafm.edu.pl")

    assert mail.outbox[0].from_email == UAFM


@pytest.mark.django_db
@ustawienia
def test_przyjecie_zgloszenia_uczelnia_z_domeny_strony():
    """Importer i admin nie mają ``_uczelnia`` — uczelnia z domeny strony."""
    from django.contrib.sites.models import Site

    from zglos_publikacje.models import Zgloszenie_Publikacji
    from zglos_publikacje.powiadomienia import wyslij_powiadomienie_o_przyjeciu

    baker.make(Uczelnia, skrot="UV")  # druga uczelnia: brak „jedynej”
    site = baker.make(Site, domain="nauka.uafm.edu.pl")
    baker.make(Uczelnia, skrot="UAFM", site=site)
    zgloszenie = baker.make(
        Zgloszenie_Publikacji, email="autor@example.com", tytul_oryginalny="T"
    )

    assert wyslij_powiadomienie_o_przyjeciu(zgloszenie, "nauka.uafm.edu.pl")

    assert mail.outbox[0].from_email == UAFM


# --- EMAIL_REPLY_TO --------------------------------------------------------

BIBLIOTEKA = "Biblioteka <biblioteka@example.edu.pl>"


@pytest.mark.parametrize(
    "ustawienie, sufiks, wlasne, oczekiwane",
    [
        (BIBLIOTEKA, None, {}, [BIBLIOTEKA]),
        ("", None, {}, []),
        (BIBLIOTEKA, None, {"reply_to": ["a@example.org"]}, ["a@example.org"]),
        (BIBLIOTEKA, None, {"headers": {"reply-to": "a@example.org"}}, []),
        (BIBLIOTEKA, "UAFM", {}, []),
    ],
)
def test_adres_odpowiedzi(ustawienie, sufiks, wlasne, oczekiwane):
    """Mail z własnym adresem odpowiedzi (np. do zgłaszającego) go zachowuje."""
    wiadomosc = mail.EmailMessage("t", "x", OGOLNY, ["do@example.org"], **wlasne)
    with (
        override_settings(EMAIL_REPLY_TO=ustawienie, POCZTA_UCZELNI=POCZTA),
        mock.patch("smtplib.SMTP") as smtp,
    ):
        poczta.SMTPUczelniBackend(bpp_sufiks=sufiks).send_messages([wiadomosc])
    assert smtp.return_value.sendmail.called or smtp.return_value.send_message.called
    assert wiadomosc.reply_to == oczekiwane
