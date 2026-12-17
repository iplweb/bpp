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
from pbn_api.management.commands.util import PBNBaseCommand


@pytest.fixture
def druga_uczelnia(uczelnia):
    return Uczelnia.objects.create(
        skrot="DR",
        nazwa="Druga uczelnia",
        site=Site.objects.create(domain="druga.testserver", name="druga"),
    )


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
    assert "Tokeny PBN (osobne dla każdej uczelni)" in tresc
    assert "zapisany" in tresc
    assert "tajny-token-w-adminie" not in tresc
    # Tylko podgląd: bez dodawania i usuwania tokenów z poziomu admina.
    (inline,) = [
        f
        for f in res.context["inline_admin_formsets"]
        if f.opts.model.__name__ == "PBNTokenUzytkownika"
    ]
    assert not inline.has_add_permission
    assert not inline.formset.can_delete


@pytest.mark.django_db
def test_admin_zapis_konta_nie_wymaga_danych_tokenow_i_ich_nie_rusza(
    admin_client, admin_user, uczelnia
):
    """Inline z tokenami jest tylko do odczytu: zapis formularza konta bez
    danych jego formsetu przechodzi i tokeny zostają."""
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
    )
    res = admin_client.post(url, dane)

    assert res.status_code == 302, res.context["adminform"].form.errors
    admin_user.refresh_from_db()
    assert admin_user.pbn_token_dla(uczelnia) == "token-zostaje"
