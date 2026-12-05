"""Strona wyboru źródła docelowego: kolejność grup i przycisk „Wybierz”."""

import pytest
from django.urls import reverse
from model_bakery import baker


def _journal(status, title, mnisw=None, issn="1111-2222"):
    return baker.make(
        "pbn_api.Journal",
        status=status,
        title=title,
        mniswId=mnisw,
        issn=issn,
        eissn="",
        websiteLink="",
    )


@pytest.fixture
def skasowane(db):
    zrodlo = baker.make(
        "bpp.Zrodlo",
        nazwa="Roczniki Testowe",
        pbn_uid=_journal("DELETED", "Roczniki Testowe"),
        issn="1111-2222",
    )
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)
    return zrodlo


def _url(zrodlo):
    return reverse("przemapuj_zrodla_pbn:przemapuj_zrodlo", args=[zrodlo.pk])


def test_najlepsze_z_pbn_przed_akceptowalnymi_z_bpp(admin_client, skasowane):
    baker.make(
        "bpp.Zrodlo",
        nazwa="Rocznik Testowy",
        pbn_uid=_journal("ACTIVE", "Rocznik Testowy", issn="9999-0000"),
        issn="9999-0000",
        e_issn="",
    )
    cel = _journal("ACTIVE", "Roczniki Testowe", mnisw=7)

    resp = admin_client.get(_url(skasowane))

    grupy = resp.context["grupy"]
    assert [g["tytul"] for g in grupy] == [
        "Najlepsze dopasowania",
        "Akceptowalne dopasowania",
    ]
    assert grupy[0]["pozycje"][0]["pk"] == cel.pk
    assert grupy[1]["zwijana"] and not grupy[1]["otwarta"]
    tresc = resp.content.decode()
    assert "<details" in tresc and "<summary" in tresc
    assert tresc.count("> Wybierz</button>") == 2


def test_jedyna_grupa_akceptowalna_jest_otwarta(admin_client, skasowane):
    baker.make(
        "bpp.Zrodlo",
        nazwa="Rocznik Testowy",
        pbn_uid=_journal("ACTIVE", "Rocznik Testowy", issn="9999-0000"),
        issn="9999-0000",
        e_issn="",
    )

    (grupa,) = admin_client.get(_url(skasowane)).context["grupy"]

    assert grupa["zwijana"] and grupa["otwarta"]


def test_wybierz_prowadzi_do_podgladu(admin_client, skasowane):
    cel = _journal("ACTIVE", "Roczniki Testowe", mnisw=7)

    resp = admin_client.post(
        _url(skasowane),
        {"typ_wyboru": "journal", "journal_docelowy": cel.pk, "preview": "1"},
    )

    assert resp.context["preview"] is True
    assert resp.context["journal_docelowy"] == cel
    assert "Potwierdź i wykonaj przemapowanie" in resp.content.decode()


def test_zrodlo_bez_prac_ma_informacje(admin_client, skasowane):
    skasowane.wydawnictwo_ciagle_set.all().delete()

    assert (
        "nie ma już żadnych prac" in admin_client.get(_url(skasowane)).content.decode()
    )


def _potwierdz(klient, zrodlo, journal_pk, co="confirm"):
    return klient.post(
        _url(zrodlo),
        {"typ_wyboru": "journal", "journal_docelowy": journal_pk, co: "1"},
    )


@pytest.fixture
def periodyk(db):
    from bpp.models import Rodzaj_Zrodla

    return Rodzaj_Zrodla.objects.get_or_create(nazwa="periodyk")[0]


def test_powtorzone_potwierdz_nie_tworzy_drugiego_zrodla(
    admin_client, skasowane, periodyk
):
    cel = _journal("ACTIVE", "Roczniki Testowe", mnisw=7)

    _potwierdz(admin_client, skasowane, cel.pk)
    _potwierdz(admin_client, skasowane, cel.pk)

    assert cel.zrodlo_set.count() == 1


def test_formularz_przyjety_ale_zrodlo_juz_powstalo(
    admin_client, skasowane, periodyk, monkeypatch
):
    """Równoczesne „Potwierdź”: walidacja przeszła, zanim pierwsze żądanie
    utworzyło źródło."""
    from przemapuj_zrodla_pbn import forms

    cel = _journal("ACTIVE", "Roczniki Testowe", mnisw=7)
    baker.make("bpp.Zrodlo", nazwa="Już jest", pbn_uid=cel)
    monkeypatch.setattr(
        forms.PrzeMapowanieZrodlaForm,
        "clean",
        lambda self: self.cleaned_data,
    )

    _potwierdz(admin_client, skasowane, cel.pk)

    assert cel.zrodlo_set.count() == 1
    assert skasowane.wydawnictwo_ciagle_set.count() == 1


@pytest.mark.parametrize("co", ["confirm", "preview"])
def test_czasopismo_spoza_podpowiedzi_odrzucone(admin_client, skasowane, periodyk, co):
    obcy_skasowany = _journal("DELETED", "Inny skasowany", issn="3333-4444")

    for pk in ("nie-ma-takiego", obcy_skasowany.pk, skasowane.pbn_uid_id):
        resp = _potwierdz(admin_client, skasowane, pk, co)
        assert resp.status_code == 200
        assert resp.context["preview"] is False
        assert "nie ma wśród podpowiedzi" in resp.content.decode()

    assert not obcy_skasowany.zrodlo_set.exists()
    assert skasowane.wydawnictwo_ciagle_set.count() == 1


def test_bez_prac_nic_nie_powstaje(admin_client, skasowane, periodyk):
    cel = _journal("ACTIVE", "Roczniki Testowe", mnisw=7)
    skasowane.wydawnictwo_ciagle_set.all().delete()

    _potwierdz(admin_client, skasowane, cel.pk)

    assert not cel.zrodlo_set.exists()


def test_formularze_wyboru_sa_kompletne(admin_client, skasowane, periodyk):
    """Wysłanie pól dokładnie z formularza na stronie prowadzi do podglądu."""
    from lxml import html

    cel = _journal("ACTIVE", "Roczniki Testowe", mnisw=7)
    strona = html.fromstring(admin_client.get(_url(skasowane)).content.decode())
    (formularz,) = [f for f in strona.forms if f.xpath('.//button[@name="preview"]')]
    pola = dict(formularz.form_values())
    assert pola.pop("csrfmiddlewaretoken")

    resp = admin_client.post(_url(skasowane), {**pola, "preview": "1"})

    assert resp.context["journal_docelowy"] == cel


def test_brak_podobnych_odsyla_do_zwyklego_przemapowania(admin_client, skasowane):
    resp = admin_client.get(_url(skasowane))

    assert resp.context["grupy"] == []
    adres = reverse("przemapuj_zrodlo:przemapuj", args=[skasowane.slug])
    assert f'href="{adres}"' in resp.content.decode()
