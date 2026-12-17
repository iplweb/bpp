"""Tokeny PBN osobne dla każdej uczelni — komendy, admin, context processor.

Instalacja wielouczelniana (np. UAFM + VIZJA + MWSL na jednym serwerze):
każda uczelnia ma własną aplikację w PBN, a PBN wydaje token w ramach
aplikacji. Token jednej uczelni nie działa dla drugiej.
"""

import json
from io import StringIO
from unittest.mock import patch

import pytest
from django.contrib.sites.models import Site
from django.core.management import CommandError, call_command
from django.urls import reverse
from model_bakery import baker

from bpp.models import BppUser, Uczelnia
from pbn_api.exceptions import AccessDeniedException
from pbn_api.management.commands.util import PBNBaseCommand

SPRAWDZ_TOKEN = "pbn_api.logowanie_lokalne.sprawdz_token"
STARY = "stary-" + "token-pbn"


@pytest.fixture
def druga_uczelnia(uczelnia):
    return Uczelnia.objects.create(
        skrot="DR",
        nazwa="Druga uczelnia",
        site=Site.objects.create(domain="druga.testserver", name="druga"),
    )


def _z_aplikacja_pbn(uczelnia, nazwa):
    uczelnia.pbn_app_name = nazwa
    uczelnia.pbn_app_token = "tok" + "en-aplikacji"
    uczelnia.pbn_api_root = "https://pbn.invalid/"
    uczelnia.save()
    return uczelnia


def _przyjmuje_tylko(skrot):
    """Atrapa PBN: token przyjmuje wyłącznie aplikacja uczelni ``skrot``."""

    def sprawdz(uczelnia, token):
        if uczelnia.skrot != skrot:
            raise AccessDeniedException("/api/v1/user", "token nie istnieje")

    return sprawdz


# --- pbn_przypisz_stare_tokeny --------------------------------------------


@pytest.fixture
def dwie_aplikacje(uczelnia, druga_uczelnia):
    return _z_aplikacja_pbn(uczelnia, "APP-TE"), _z_aplikacja_pbn(
        druga_uczelnia, "APP-DR"
    )


@pytest.fixture
def konto_ze_starym_tokenem(db):
    return baker.make(BppUser, username="redaktor", stary_pbn_token=STARY)


def _przypisz(*args):
    out = StringIO()
    call_command("pbn_przypisz_stare_tokeny", *args, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_przypisz_stare_tokeny_podglad_niczego_nie_zapisuje(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    with patch(SPRAWDZ_TOKEN, side_effect=_przyjmuje_tylko("DR")):
        out = _przypisz()

    assert "działa dla uczelni DR" in out
    assert "Do zapisania" in out
    assert not konto_ze_starym_tokenem.tokeny_pbn.exists()
    assert STARY not in out


@pytest.mark.django_db
def test_przypisz_stare_tokeny_zapisuje_tylko_tam_gdzie_pbn_przyjmuje(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    te, dr = dwie_aplikacje
    with patch(SPRAWDZ_TOKEN, side_effect=_przyjmuje_tylko("DR")):
        out = _przypisz("--zapisz")

    konto = BppUser.objects.get(pk=konto_ze_starym_tokenem.pk)
    assert konto.pbn_token_dla(dr) == STARY
    assert konto.pbn_token_updated_dla(dr) is not None
    assert konto.pbn_token_dla(te) == ""
    assert STARY not in out


@pytest.mark.django_db
def test_przypisz_stare_tokeny_nie_nadpisuje_nowszego(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    te, dr = dwie_aplikacje
    konto_ze_starym_tokenem.zapisz_pbn_token(dr, "nowszy-z-logowania")

    with patch(SPRAWDZ_TOKEN, side_effect=_przyjmuje_tylko("DR")) as sprawdz:
        _przypisz("--zapisz")

    # DR pominięta (ma już token) — PBN pytany tylko o TE.
    assert [c.args[0].skrot for c in sprawdz.call_args_list] == ["TE"]
    assert konto_ze_starym_tokenem.pbn_token_dla(dr) == "nowszy-z-logowania"


@pytest.mark.django_db
def test_przypisz_stare_tokeny_wygasly_nigdzie(dwie_aplikacje, konto_ze_starym_tokenem):
    with patch(SPRAWDZ_TOKEN, side_effect=_przyjmuje_tylko("NIKT")):
        out = _przypisz("--zapisz")

    assert "nie przyjmuje starego tokenu" in out
    assert not konto_ze_starym_tokenem.tokeny_pbn.exists()


@pytest.mark.django_db
def test_przypisz_stare_tokeny_bez_aplikacji_pbn(uczelnia, konto_ze_starym_tokenem):
    with pytest.raises(CommandError, match="Brak uczelni"):
        _przypisz()


@pytest.mark.django_db
def test_przypisz_stare_tokeny_nie_nadpisuje_wiersza_nieczytelnego(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    """Wiersz, którego token nie daje się odczytać (inny klucz) — to wciąż
    nowszy token tej uczelni; komenda go nie rusza i nie pyta o nią PBN."""
    from bpp.models import PBNTokenUzytkownika

    te, dr = dwie_aplikacje
    PBNTokenUzytkownika.objects.create(user=konto_ze_starym_tokenem, uczelnia=dr)

    with patch(SPRAWDZ_TOKEN, side_effect=_przyjmuje_tylko("DR")) as sprawdz:
        _przypisz("--zapisz")

    assert [c.args[0].skrot for c in sprawdz.call_args_list] == ["TE"]
    assert PBNTokenUzytkownika.objects.get(uczelnia=dr).token == ""


@pytest.mark.django_db
def test_przypisz_stare_tokeny_logowanie_w_trakcie_wygrywa(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    te, dr = dwie_aplikacje

    def zalogowal_sie_w_trakcie(uczelnia, token):
        if uczelnia.skrot != "DR":
            raise AccessDeniedException("/api/v1/user", "token nie istnieje")
        BppUser.objects.get(pk=konto_ze_starym_tokenem.pk).zapisz_pbn_token(
            dr, "swiezy-z-logowania"
        )

    with patch(SPRAWDZ_TOKEN, side_effect=zalogowal_sie_w_trakcie):
        out = _przypisz("--zapisz")

    konto = BppUser.objects.get(pk=konto_ze_starym_tokenem.pk)
    assert konto.pbn_token_dla(dr) == "swiezy-z-logowania"
    assert "ma już nowszy" in out
    assert "Zapisano: 0 przypisań" in out


@pytest.mark.django_db
def test_przypisz_stare_tokeny_brak_odpowiedzi_pbn_to_nie_wygasniecie(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    from pbn_api.exceptions import HttpException, PraceSerwisoweException

    # Mock rzuca kolejne wyjątki z listy: 500 dla TE, prace serwisowe dla DR.
    bledy = [HttpException(500, "/u", "blad"), PraceSerwisoweException()]
    with patch(SPRAWDZ_TOKEN, side_effect=bledy):
        out = _przypisz("--zapisz")

    assert out.count("nie udało się sprawdzić") == 2
    assert "nie przyjmuje starego tokenu" not in out
    assert not konto_ze_starym_tokenem.tokeny_pbn.exists()


@pytest.mark.django_db
def test_przypisz_stare_tokeny_data_teraz_bo_pbn_potwierdzil(
    dwie_aplikacje, konto_ze_starym_tokenem
):
    """Stary token sprzed tygodnia, który PBN właśnie przyjął, nie może być
    w BPP od razu uznany za wygasły (heurystyka 24 h)."""
    from datetime import timedelta

    from django.utils import timezone

    te, dr = dwie_aplikacje
    BppUser.objects.filter(pk=konto_ze_starym_tokenem.pk).update(
        stary_pbn_token_updated=timezone.now() - timedelta(days=7)
    )
    with patch(SPRAWDZ_TOKEN, side_effect=_przyjmuje_tylko("DR")):
        _przypisz("--zapisz")

    konto = BppUser.objects.get(pk=konto_ze_starym_tokenem.pk)
    assert konto.pbn_token_possibly_valid(dr)


# --- dump_pbn_token / load_pbn_token ----------------------------------------


@pytest.mark.django_db
def test_dump_i_load_przenosza_tokeny_kazdej_uczelni(uczelnia, druga_uczelnia, capsys):
    zrodlo = baker.make(BppUser, username="redaktor")
    zrodlo.zapisz_pbn_token(uczelnia, "token-" + "te")
    zrodlo.zapisz_pbn_token(druga_uczelnia, "token-" + "dr")

    call_command("dump_pbn_token", user="redaktor")
    zrzut = json.loads(capsys.readouterr().out)
    assert {t["uczelnia"] for t in zrzut["tokeny"]} == {"TE", "DR"}

    cel = baker.make(BppUser, username="lokalny")
    with patch("sys.stdin", StringIO(json.dumps(zrzut))):
        call_command("load_pbn_token", user="lokalny", stdout=StringIO())

    cel = BppUser.objects.get(pk=cel.pk)
    assert cel.pbn_token_dla(uczelnia) == "token-te"
    assert cel.pbn_token_dla(druga_uczelnia) == "token-dr"


@pytest.mark.django_db
def test_load_odrzuca_stary_format_bez_uczelni(uczelnia):
    baker.make(BppUser, username="redaktor")
    stary = {"username": "redaktor", "pbn_token": "x", "pbn_token_updated": None}
    with patch("sys.stdin", StringIO(json.dumps(stary))):
        with pytest.raises(CommandError, match="starym formacie"):
            call_command("load_pbn_token", user="redaktor")


# --- PBNBaseCommand ---------------------------------------------------------


@pytest.mark.django_db
def test_komenda_pbn_bierze_token_konta_dla_wybranej_uczelni(uczelnia, druga_uczelnia):
    konto = baker.make(BppUser)
    konto.zapisz_pbn_token(uczelnia, "token-" + "te")
    for u in (uczelnia, druga_uczelnia):
        Uczelnia.objects.filter(pk=u.pk).update(pbn_api_user=konto)

    opcje = {
        "uczelnia_id": druga_uczelnia.pk,
        "app_id": None,
        "app_token": None,
        "base_url": None,
        "user_token": None,
    }
    PBNBaseCommand()._fill_pbn_credentials(opcje)

    # Konto ma token tylko dla TE — dla DR nie wolno użyć tokenu TE.
    assert opcje["user_token"] == ""


# --- context processor pbn_token_aktualny -----------------------------------


@pytest.mark.django_db
def test_komunikat_o_kolejce_dotyczy_uczelni_ze_strony(
    client, uczelnia, druga_uczelnia, admin_user, wydawnictwo_ciagle, settings
):
    settings.ALLOWED_HOSTS = ["testserver", "druga.testserver"]
    from django.contrib.messages import get_messages

    from pbn_export_queue.models import PBN_Export_Queue

    baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        uczelnia=druga_uczelnia,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zakonczono_pomyslnie=None,
    )
    client.force_login(admin_user)

    # Strona uczelni TE: wpis należy do DR, więc nie ma o czym przypominać.
    res = client.get(reverse("admin:index"))
    assert res.status_code == 200
    assert not [
        m for m in get_messages(res.wsgi_request) if "W kolejce" in str(m.message)
    ]

    # Strona uczelni DR: przypomnienie, z nazwą uczelni.
    res = client.get(reverse("admin:index"), HTTP_HOST="druga.testserver")
    assert res.status_code == 200
    komunikaty = [str(m.message) for m in get_messages(res.wsgi_request)]
    assert any("W kolejce" in m and "Druga uczelnia" in m for m in komunikaty)


@pytest.mark.django_db
def test_context_processor_bez_uczelni_dla_domeny_nie_wywala_strony(
    client, uczelnia, druga_uczelnia, admin_user, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    client.force_login(admin_user)

    res = client.get(reverse("admin:index"), HTTP_HOST="nieznana.example")

    assert res.status_code == 200


# --- admin: podgląd tokenów konta -------------------------------------------


@pytest.mark.django_db
def test_admin_konta_pokazuje_stan_tokenow_bez_wartosci(
    admin_client, admin_user, uczelnia
):
    admin_user.zapisz_pbn_token(uczelnia, "tajny-" + "token-w-adminie")

    res = admin_client.get(reverse("admin:bpp_bppuser_change", args=[admin_user.pk]))

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "zapisany" in tresc
    assert "tajny-token-w-adminie" not in tresc


@pytest.mark.django_db
def test_admin_zapis_konta_nie_wymaga_danych_tokenow_i_ich_nie_rusza(
    admin_client, admin_user, uczelnia
):
    """Podgląd tokenów jest polem tylko do odczytu, nie formsetem: zwykły
    POST formularza konta przechodzi i tokeny zostają."""
    admin_user.zapisz_pbn_token(uczelnia, "token-" + "zostaje")
    url = reverse("admin:bpp_bppuser_change", args=[admin_user.pk])
    res = admin_client.get(url)
    dane = {
        k: v
        for k, v in res.context["adminform"].form.initial.items()
        if v is not None and not hasattr(v, "__iter__") or isinstance(v, str)
    }
    dane.update(
        username=admin_user.username,
        date_joined_0="2020-01-01",
        date_joined_1="00:00:00",
        zwijaj_dlugie_listy_autorow="0",
        tokeny_pbn_stan="podmienione",
    )
    res = admin_client.post(url, dane)

    assert res.status_code == 302, res.context["adminform"].form.errors
    admin_user.refresh_from_db()
    assert admin_user.pbn_token_dla(uczelnia) == "token-zostaje"
