"""Admin uczelni: liczby N pogrupowane po okresach ewaluacji, starsze
okresy zwinięte; opis pola „Linki … hdl.handle.net” bez znaczników HTML."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Uczelnia
from ewaluacja_common.models import OkresEwaluacji
from ewaluacja_liczba_n.models import LiczbaNDlaUczelni


@pytest.fixture
def okresy(db):
    stary, _ = OkresEwaluacji.objects.get_or_create(
        rok_od=2022, defaults={"rok_do": 2025}
    )
    nowy, _ = OkresEwaluacji.objects.get_or_create(
        rok_od=2026, defaults={"rok_do": 2030}
    )
    return stary, nowy


@pytest.mark.django_db
def test_liczby_n_osobno_dla_okresow_wszystkie_zwiniete(admin_client, uczelnia, okresy):
    stary, nowy = okresy
    for okres in okresy:
        LiczbaNDlaUczelni.objects.create(
            uczelnia=uczelnia,
            dyscyplina_naukowa=baker.make("bpp.Dyscyplina_Naukowa"),
            liczba_n=12,
            okres=okres,
        )

    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    html = res.content.decode()

    assert res.status_code == 200
    naglowek_nowy = f"Liczby N dla uczelni — okres ewaluacji {nowy}"
    naglowek_stary = f"Liczby N dla uczelni — okres ewaluacji {stary}"
    assert naglowek_nowy in html and naglowek_stary in html
    # Najnowszy okres pierwszy.
    assert html.index(naglowek_nowy) < html.index(naglowek_stary)
    inlines = {
        type(i).verbose_name_plural: i
        for i in res.context["inline_admin_formsets"]
        and [f.opts for f in res.context["inline_admin_formsets"]]
    }
    assert "grp-closed" in inlines[naglowek_stary].classes
    assert "grp-closed" in inlines[naglowek_nowy].classes
    # Skrypt rozwijający sekcje z danymi nie może ich otworzyć.
    for naglowek in (naglowek_nowy, naglowek_stary):
        assert "grp-never-open-automatically" in inlines[naglowek].classes


@pytest.mark.django_db
def test_bez_liczb_n_nie_ma_grup(admin_client, uczelnia, okresy):
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    assert "Liczby N dla uczelni — okres ewaluacji" not in res.content.decode()


def test_opis_pola_hdl_bez_znacznikow_html():
    opis = str(Uczelnia._meta.get_field("dspace_link_przez_hdl").help_text)
    assert "<" not in opis and ">" not in opis
