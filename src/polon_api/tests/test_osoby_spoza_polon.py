"""Uproszczone warunki zatrudnienia i działania dla osób spoza POL-on."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Autor_Jednostka
from import_polon.core.import_polon import KLUCZE_PARTYCJI
from import_polon.models import (
    DecyzjaSpozaPolon,
    WierszImportuPlikuPolon,
    ZapisWybranychOsob,
)
from polon_api.models import ImportAutorowPolon

ROK = 2025
Stan = WierszImportuPlikuPolon.Stan


def _wpis(autor, dyscyplina, rodzaj, rok=ROK):
    return Autor_Dyscyplina.objects.create(
        autor=autor,
        rok=rok,
        dyscyplina_naukowa=dyscyplina,
        rodzaj_autora=rodzaj,
        wymiar_etatu=Decimal("1.00"),
        procent_dyscypliny=Decimal("100.00"),
    )


def _uprosc(rekord, *, z_oswiadczeniem=False):
    grupa = rekord.szczegoly["warunki_zatrudnienia"]["myInstEmploymentConditions"][0]
    for w in grupa["conditions"]:
        w["isSimple"] = True
    if not z_oswiadczeniem:
        rekord.szczegoly["oswiadczenia_dyscypliny"] = {}
        rekord.szczegoly["oswiadczenia_n"] = {}
    rekord.save()
    return grupa["conditions"]


@pytest.fixture
def import_pomijajacy(uruchom):
    def zrob(**pola):
        imp = uruchom()
        imp.on_restart()
        for pole, wartosc in {"pomin_uproszczone": True, **pola}.items():
            setattr(imp, pole, wartosc)
        imp.save()
        imp.run(MockProgress(imp))
        imp.refresh_from_db()
        imp.finished_successfully = True
        imp.save()
        return imp

    return zrob


@pytest.fixture
def nasza_jednostka(jednostka, polon_token):
    jednostka.uczelnia = polon_token.uczelnia
    jednostka.skupia_pracownikow = True
    jednostka.save()
    return jednostka


@pytest.fixture
def odszedl(nasza_jednostka, slowniki, rodzaj_autora_n):
    """Osoba z dyscypliną za 2025, której nie ma w POL-on."""
    autor = baker.make(Autor, nazwisko="Odeszły", imiona="Jan")
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=nasza_jednostka, rozpoczal_prace=date(2015, 1, 1)
    )
    _wpis(autor, slowniki[0], rodzaj_autora_n)
    autor.refresh_from_db()
    assert autor.aktualna_jednostka == nasza_jednostka
    return autor


def _lista(client, imp):
    return client.get(
        reverse("import_polon:importplikupolon-results", args=[imp.pk]),
        {"widok": "spoza"},
    )


def _akcja(client, imp, akcja, autorzy, **dane):
    return client.post(
        reverse("import_polon:importplikupolon-osoby-spoza", args=[imp.pk]),
        {"akcja": akcja, "autor": [a.pk for a in autorzy], **dane},
        follow=True,
    )


# --- uproszczone warunki ---------------------------------------------------


@pytest.mark.django_db
def test_uproszczone_pomijane_a_z_dyscyplina_do_sprawdzenia(
    osoba, import_pomijajacy, slowniki, rodzaj_autora_n
):
    zwykly, _ = osoba("e0", "Zwykly")
    prowadzacy, rekord = osoba("e1", "Prowadzacy")
    _uprosc(rekord)
    z_oswiadczeniem, rekord = osoba("e2", "Zoswiadczeniem")
    _uprosc(rekord, z_oswiadczeniem=True)
    z_wpisem, rekord = osoba("e3", "Zwpisem")
    _uprosc(rekord)
    _wpis(z_wpisem, slowniki[0], rodzaj_autora_n)
    # Zwykła umowa obok uproszczonej — nie pomijamy.
    mieszany, rekord = osoba("e4", "Mieszany")
    warunki = _uprosc(rekord, z_oswiadczeniem=True)
    warunki.append({**warunki[0], "conditionId": "w2", "isSimple": False})
    rekord.save()

    imp = import_pomijajacy()

    stany = {w.autor: w for w in imp.get_details_set()}
    assert stany[zwykly].stan == Stan.ZMIANA
    assert stany[prowadzacy].stan == Stan.POMINIETY
    assert "Uproszczone warunki" in stany[prowadzacy].rezultat
    assert stany[z_oswiadczeniem].stan == Stan.SPRAWDZ
    assert "oświadczenie w POL-on" in stany[z_oswiadczeniem].rezultat
    assert stany[z_wpisem].stan == Stan.SPRAWDZ
    assert "wpis w BPP za 2025" in stany[z_wpisem].rezultat
    assert stany[mieszany].stan == Stan.ZMIANA
    # Pominięci nie są osobami spoza POL-on.
    assert not imp.autorzy_niezmatchowani().exists()
    s = imp.statystyki
    assert s["uproszczonych"] == 1
    assert sum(s[k] or 0 for k in KLUCZE_PARTYCJI) == s["wierszy_w_pliku"]


@pytest.mark.django_db
def test_uproszczone_bez_opcji_ida_zwykla_sciezka(osoba, uruchom, slowniki):
    _, rekord = osoba("e1", "Prowadzacy")
    _uprosc(rekord, z_oswiadczeniem=True)
    assert uruchom().get_details_set().get().stan == Stan.ZMIANA


@pytest.mark.django_db
def test_uproszczone_bez_autora_widoczne_mimo_ukrywania(
    osoba, import_pomijajacy, slowniki
):
    osoba("e0", "Zwykly")
    autor, rekord = osoba("e1", "Obcy")
    _uprosc(rekord)
    autor.delete()
    imp = import_pomijajacy(ukryj_niezmatchowanych_autorow=True)
    w = imp.get_details_set().get(dane_z_xls__NAZWISKO="Obcy")
    assert (w.autor, w.stan) == (None, Stan.POMINIETY)


@pytest.mark.django_db
@pytest.mark.parametrize("pomin, stan", [(True, "pominiety"), (False, "zmiany")])
def test_import_autorow_pomija_uproszczone(
    pomin, stan, osoba, polon_token, admin_user, slowniki
):
    autor, rekord = osoba("e1", "Prowadzacy")
    Autor.objects.filter(pk=autor.pk).update(polon_id=None, orcid=None)
    _uprosc(rekord)
    imp = baker.make(
        ImportAutorowPolon,
        owner=admin_user,
        uczelnia=polon_token.uczelnia,
        pomin_uproszczone=pomin,
    )
    imp.run(MockProgress(imp))
    assert imp.wiersze.get().status == stan

    # Niepobrane oświadczenia to nie „brak oświadczeń”.
    rekord.szczegoly["_bledy"] = {"oswiadczenia_dyscypliny": "HTTP 403"}
    rekord.save()
    imp.on_restart()
    imp.run(MockProgress(imp))
    assert imp.wiersze.get().status != "pominiety"


# --- osoby spoza POL-on ----------------------------------------------------


@pytest.mark.django_db
def test_sprawdzone_znika_z_listy_takze_w_kolejnym_imporcie(
    osoba, uruchom, slowniki, admin_client, odszedl
):
    osoba("e1", "Pracujacy")
    imp = uruchom()
    przed = Autor_Dyscyplina.objects.filter(autor=odszedl).values().get()
    assert [o.autor for o in _lista(admin_client, imp).context["spoza_importu"]] == [
        odszedl
    ]

    # Bez powodu — nic.
    _akcja(admin_client, imp, "zostaw", [odszedl])
    assert not DecyzjaSpozaPolon.objects.exists()

    res = _akcja(admin_client, imp, "zostaw", [odszedl], powod="emerytura")
    assert res.context["spoza_importu"] == []
    assert [o.autor for o in res.context["spoza_zalatwione"]] == [odszedl]
    assert "spoza POL-on (0)" in res.content.decode()
    assert Autor_Dyscyplina.objects.filter(autor=odszedl).values().get() == przed

    assert _lista(admin_client, uruchom()).context["spoza_importu"] == []

    res = _akcja(admin_client, imp, "przywroc", [odszedl])
    assert [o.autor for o in res.context["spoza_importu"]] == [odszedl]


@pytest.mark.django_db
def test_zakoncz_zatrudnienie_i_cofnij(
    osoba, uruchom, slowniki, admin_client, odszedl, nasza_jednostka
):
    osoba("e1", "Pracujacy")
    imp = uruchom()

    res = _akcja(admin_client, imp, "zakoncz", [odszedl], powod="smierc")
    assert "Tak, zakończ zatrudnienie" in res.content.decode()
    aj = Autor_Jednostka.objects.get(autor=odszedl)
    assert aj.zakonczyl_prace is None

    pole = f"data-{odszedl.pk}"
    jutro = timezone.localdate() + timedelta(days=1)
    for zla, tekst in (
        ("", "Podaj datę"),
        (jutro.isoformat(), "z przyszłości"),
        ("2015-01-01", "podaj późniejszą"),
    ):
        res = _akcja(
            admin_client,
            imp,
            "zakoncz",
            [odszedl],
            powod="smierc",
            potwierdzam="1",
            **{pole: zla},
        )
        assert tekst in res.content.decode()
        aj.refresh_from_db()
        assert aj.zakonczyl_prace is None

    dane = {"powod": "smierc", "potwierdzam": "1", pole: "2025-06-30"}
    res = _akcja(admin_client, imp, "zakoncz", [odszedl], **dane)
    aj.refresh_from_db()
    odszedl.refresh_from_db()
    assert aj.zakonczyl_prace == date(2025, 6, 30)
    assert odszedl.aktualna_jednostka is None
    assert res.context["spoza_importu"] == []
    assert "zakończono zatrudnienie osób" in res.content.decode()

    url = reverse(
        "import_polon:zapis-cofnij", args=[ZapisWybranychOsob.objects.get().pk]
    )
    assert "zakończono zatrudnienie" in admin_client.get(url).content.decode()
    admin_client.post(url)
    aj.refresh_from_db()
    odszedl.refresh_from_db()
    assert aj.zakonczyl_prace is None
    assert odszedl.aktualna_jednostka == nasza_jednostka
    assert [o.autor for o in _lista(admin_client, imp).context["spoza_importu"]] == [
        odszedl
    ]


@pytest.mark.django_db
def test_dzialania_tylko_dla_osob_z_listy(
    osoba, uruchom, slowniki, admin_client, nasza_jednostka, rodzaj_autora_n
):
    pracuje, _ = osoba("e1", "Pracujacy")
    Autor_Jednostka.objects.create(autor=pracuje, jednostka=nasza_jednostka)
    _wpis(pracuje, slowniki[0], rodzaj_autora_n)
    dane = {
        "powod": "inny",
        "potwierdzam": "1",
        f"data-{pracuje.pk}": "2025-06-30",
    }
    imp = uruchom()
    for akcja in ("zostaw", "zakoncz"):
        _akcja(admin_client, imp, akcja, [pracuje], **dane)
    assert Autor_Jednostka.objects.get(autor=pracuje).zakonczyl_prace is None
    assert not DecyzjaSpozaPolon.objects.exists()
