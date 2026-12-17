"""Multiwyszukiwarka w instalacji wielouczelnianej i ukryte statusy.

- wyniki, eksport i panel „usunięte ręcznie” pokazują tylko rekordy uczelni
  z domeny żądania;
- rekordy o statusach ukrytych w kanale „multiwyszukiwarka” widzi tylko
  redaktor (``moze_wprowadzac_dane``) i superużytkownik — zwykłe zalogowane
  konto ma je ukryte tak jak anonim.
"""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker
from multiseek.views import MULTISEEK_SESSION_KEY_REMOVED

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Status_Korekty, Ukryj_Status_Korekty
from bpp.models.cache import Rekord


@pytest.fixture
def prace_dwoch_uczelni(
    uczelnia1,
    uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    autor_uczelnia1,
    autor_uczelnia2,
    typ_odpowiedzialnosci_autor,
    denorms,
    settings,
):
    settings.ALLOWED_HOSTS = ["*"]
    ukryty = baker.make(Status_Korekty, nazwa="ukryty-w-wyszukiwarce-izolacja")
    Ukryj_Status_Korekty.objects.create(
        uczelnia=uczelnia1, status_korekty=ukryty, multiwyszukiwarka=True
    )

    moja = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="PRACA-MOJA-QWE", rok=2020
    )
    moja.dodaj_autora(autor_uczelnia1, jednostka_uczelnia1)
    obca = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="PRACA-OBCA-QWE", rok=2020
    )
    obca.dodaj_autora(autor_uczelnia2, jednostka_uczelnia2)
    tajna = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        tytul_oryginalny="PRACA-TAJNA-QWE",
        rok=2020,
        status_korekty=ukryty,
    )
    tajna.dodaj_autora(autor_uczelnia1, jednostka_uczelnia1)
    denorms.flush()
    return {
        "moja": Rekord.objects.get_original(moja),
        "obca": Rekord.objects.get_original(obca),
        "tajna": Rekord.objects.get_original(tajna),
    }


def _zwykly_user(django_user_model):
    return django_user_model.objects.create_user(
        username="zwykly-izolacja", password="x" + "y1"
    )


def _redaktor(django_user_model):
    user = django_user_model.objects.create_user(
        username="redaktor-izolacja", password="x" + "y1"
    )
    user.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    return user


@pytest.mark.django_db
def test_wyniki_tylko_z_uczelni_z_domeny(client, site1, prace_dwoch_uczelni):
    res = client.get(reverse("multiseek:results"), HTTP_HOST=site1.domain)

    tresc = res.content.decode()
    assert res.status_code == 200
    assert "PRACA-MOJA-QWE" in tresc
    assert "PRACA-OBCA-QWE" not in tresc


@pytest.mark.django_db
@pytest.mark.parametrize("fmt", ["csv", "html"])
def test_eksport_tylko_z_uczelni_z_domeny(
    client, site1, prace_dwoch_uczelni, django_user_model, fmt
):
    # XLSX/DOCX/BibTeX idą przez ten sam queryset — patrz
    # ``test_queryset_eksportu_zawezony``.
    client.force_login(_zwykly_user(django_user_model))

    res = client.get(
        reverse("multiseek-export", kwargs={"export_format": fmt}),
        HTTP_HOST=site1.domain,
    )

    assert res.status_code == 200
    tresc = b"".join(res).decode("utf-8", errors="replace")
    assert "PRACA-MOJA-QWE" in tresc
    assert "PRACA-OBCA-QWE" not in tresc


@pytest.mark.django_db
def test_queryset_eksportu_zawezony(client, site1, prace_dwoch_uczelni):
    from bpp.views.mymultiseek import MyMultiseekExport
    from fixtures.conftest_multisite import make_request_for_site

    view = MyMultiseekExport(registry="bpp.multiseek_registry")
    request = make_request_for_site(site1, path="/multiseek/export/xlsx/")
    request.session = client.session
    view.request = request
    view.kwargs = {}

    pks = set(view.get_queryset_for_current_mode().values_list("pk", flat=True))

    assert prace_dwoch_uczelni["moja"].pk in pks
    assert prace_dwoch_uczelni["obca"].pk not in pks


@pytest.mark.django_db
def test_panel_usunietych_bez_obcej_uczelni(client, site1, prace_dwoch_uczelni):
    session = client.session
    session[MULTISEEK_SESSION_KEY_REMOVED] = [
        list(prace_dwoch_uczelni["moja"].pk),
        list(prace_dwoch_uczelni["obca"].pk),
    ]
    session.save()

    res = client.get(
        reverse("multiseek:results") + "?print-removed=1", HTTP_HOST=site1.domain
    )

    tresc = res.content.decode()
    assert "PRACA-MOJA-QWE" in tresc
    assert "PRACA-OBCA-QWE" not in tresc


@pytest.mark.django_db
def test_zwykly_zalogowany_nie_widzi_ukrytego_statusu(
    client, site1, prace_dwoch_uczelni, django_user_model
):
    client.force_login(_zwykly_user(django_user_model))

    tresc = client.get(
        reverse("multiseek:results"), HTTP_HOST=site1.domain
    ).content.decode()

    assert "PRACA-MOJA-QWE" in tresc
    assert "PRACA-TAJNA-QWE" not in tresc


@pytest.mark.django_db
def test_redaktor_widzi_ukryty_status(
    client, site1, prace_dwoch_uczelni, django_user_model
):
    client.force_login(_redaktor(django_user_model))

    tresc = client.get(
        reverse("multiseek:results"), HTTP_HOST=site1.domain
    ).content.decode()

    assert "PRACA-TAJNA-QWE" in tresc


@pytest.mark.django_db
def test_cache_agregatow_rozroznia_redaktora_od_zalogowanego(
    client, site1, prace_dwoch_uczelni, django_user_model, monkeypatch
):
    """Klucz cache liczników nie może być wspólny dla zwykłego zalogowanego
    i redaktora — inaczej zwykłe konto dostałoby liczbę z ukrytymi."""
    from bpp.views.mymultiseek import MyMultiseekResults
    from fixtures.conftest_multisite import make_request_for_site

    # W testach cache bywa nietrwały, więc generacja zmieniałaby się
    # między wywołaniami — ustalamy ją.
    monkeypatch.setattr("bpp.views.mymultiseek.generacja", lambda: "g")

    def klucz(user):
        view = MyMultiseekResults(registry="bpp.multiseek_registry")
        request = make_request_for_site(site1, user=user)
        request.session = client.session
        view.request = request
        view.kwargs = {}
        # Ten sam formularz dla obu kont — domyślny zależy od uprawnień
        # (pola widoczne tylko dla redaktora), a tu badamy sam wpływ roli.
        view.get_multiseek_data = lambda: None
        return view._aggregate_cache_key()

    # Najpierw oba konta — zapis użytkownika może podbić generację cache.
    zwykly = _zwykly_user(django_user_model)
    redaktor = _redaktor(django_user_model)
    assert klucz(zwykly) != klucz(redaktor)
