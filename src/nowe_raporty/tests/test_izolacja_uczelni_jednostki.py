"""Raport jednostki/wydziału: tylko widoczne jednostki uczelni z domeny,
a dane raportu tylko z prac tej uczelni (multi-hosted).

Raporty jednostek i wydziałów są domyślnie dla zalogowanych z uprawnieniami
— stąd ``admin_client``; ukrycie/obcość jednostki ma dawać 404 nawet jemu."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jednostka
from nowe_raporty.models import DefinicjaRaportu
from nowe_raporty.poziomy import POZIOMY
from nowe_raporty.tests.pomocnicze import (
    seed_raporty_bez_weryfikacji as seed_default_reports,
)


def _url(slug, jednostka):
    return reverse(
        "nowe_raporty:raport_generuj", args=[slug, jednostka.pk, 2020, 2020]
    )


@pytest.fixture
def raporty(db, settings):
    settings.ALLOWED_HOSTS = ["*"]
    seed_default_reports()


@pytest.mark.django_db
def test_generuj_raport_jednostki_obcej_uczelni_404(
    admin_client, raporty, site1, jednostka_uczelnia1, jednostka_uczelnia2
):
    res = admin_client.get(
        _url("raport-jednostek", jednostka_uczelnia1), HTTP_HOST=site1.domain
    )
    assert res.status_code == 200

    res = admin_client.get(
        _url("raport-jednostek", jednostka_uczelnia2), HTTP_HOST=site1.domain
    )
    assert res.status_code == 404


@pytest.mark.django_db
def test_generuj_raport_wydzialu_obcej_uczelni_404(
    admin_client, raporty, site1, wydzial_uczelnia1, wydzial_uczelnia2
):
    res = admin_client.get(
        _url("raport-wydzialow", wydzial_uczelnia1), HTTP_HOST=site1.domain
    )
    assert res.status_code == 200

    res = admin_client.get(
        _url("raport-wydzialow", wydzial_uczelnia2), HTTP_HOST=site1.domain
    )
    assert res.status_code == 404


@pytest.mark.django_db
def test_generuj_raport_jednostki_ukrytej_404(admin_client, raporty, jednostka):
    jednostka.widoczna = False
    jednostka.save()

    assert admin_client.get(_url("raport-jednostek", jednostka)).status_code == 404


@pytest.mark.django_db
def test_formularz_raportu_jednostki_odrzuca_obca(
    admin_client, raporty, site1, jednostka_uczelnia1, jednostka_uczelnia2
):
    def post(jednostka):
        return admin_client.post(
            reverse("nowe_raporty:raport_form", args=["raport-jednostek"]),
            {
                "obiekt": jednostka.pk,
                "od_roku": 2020,
                "do_roku": 2020,
                "_export": "html",
                "sortowanie": "domyslne",
                "tylko_z_jednostek_uczelni": "on",
            },
            HTTP_HOST=site1.domain,
        )

    assert post(jednostka_uczelnia1).status_code == 302
    res = post(jednostka_uczelnia2)
    assert res.status_code == 200
    assert "obiekt" in res.context["form"].errors


@pytest.mark.django_db
def test_obiekt_queryset_jednostki_widoczne_z_uczelni(
    uczelnia1, uczelnia2, jednostka_uczelnia1, jednostka_uczelnia2
):
    ukryta = Jednostka.objects.create(
        uczelnia=uczelnia1,
        parent=jednostka_uczelnia1,
        skrot="UKR",
        nazwa="Ukryta",
        widoczna=False,
    )

    pks = set(
        POZIOMY[DefinicjaRaportu.POZIOM_JEDNOSTKA]
        .obiekt_queryset(uczelnia1)
        .values_list("pk", flat=True)
    )

    assert jednostka_uczelnia1.pk in pks
    assert jednostka_uczelnia2.pk not in pks
    assert ukryta.pk not in pks


@pytest.mark.django_db
def test_raport_autora_bez_prac_innej_uczelni(
    client,
    raporty,
    site1,
    uczelnia1,
    uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    autor_uczelnia1,
    typ_odpowiedzialnosci_autor,
    monkeypatch,
):
    """Autor związany z dwiema uczelniami: raport na domenie U1 nie obejmuje
    prac, w których podpisał się wyłącznie jednostką U2."""
    from nowe_raporty.views import RaportGenerujView

    moja = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="PRACA-U1-RAP", rok=2020
    )
    moja.dodaj_autora(autor_uczelnia1, jednostka_uczelnia1)
    obca = baker.make(
        "bpp.Wydawnictwo_Ciagle", tytul_oryginalny="PRACA-U2-RAP", rok=2020
    )
    obca.dodaj_autora(autor_uczelnia1, jednostka_uczelnia2)

    zebrane = {}
    oryginal = RaportGenerujView.get_context_data

    def podgladaj(self, **kwargs):
        ctx = oryginal(self, **kwargs)
        report = ctx.get("report")
        if report is not None:
            zebrane["qs"] = report.base_queryset
        return ctx

    monkeypatch.setattr(RaportGenerujView, "get_context_data", podgladaj)
    res = client.get(
        reverse(
            "nowe_raporty:raport_generuj",
            args=["raport-autorow", autor_uczelnia1.pk, 2020, 2020],
        )
        + "?_tzju=False",
        HTTP_HOST=site1.domain,
    )

    assert res.status_code == 200
    tytuly = set(zebrane["qs"].values_list("tytul_oryginalny", flat=True))
    assert "PRACA-U1-RAP" in tytuly
    assert "PRACA-U2-RAP" not in tytuly
