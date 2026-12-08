"""FD#706: zakres indeksu autorów na serwerze z kilkoma uczelniami.

Na wspólnej bazie federacji (Vizja + UAFM + MWSL) indeks autorów Vizji
pokazywał autorów obcych pozostałych uczelni (filtr znał tylko jednostkę
obcą uczelni oglądającego) — ok. 10 tys. osób zamiast pracowników.
Teraz zakres jest ustawiany wprost: lista uczelni, których pracowników
pokazujemy, lista uczelni, których autorów z jednostek obcych pokazujemy,
i osobno osoby bez żadnej jednostki.
"""

import pytest
from model_bakery import baker

from bpp.models import Autor_Jednostka, Jednostka
from bpp.models.autor import Autor
from bpp.views.autocomplete.navigation import GlobalNavigationAutocomplete
from bpp.views.browse import AutorzyView
from fixtures.conftest_multisite import make_request_for_site


def _widoczni(site):
    view = AutorzyView()
    view.request = make_request_for_site(site, path="/bpp/autorzy/")
    view.kwargs = {}
    return set(view.get_queryset().values_list("pk", flat=True))


def _obca(uczelnia, wydzial):
    obca = Jednostka.objects.create(
        uczelnia=uczelnia,
        parent=wydzial,
        skrot=f"OBCA-{uczelnia.skrot}",
        nazwa=f"Obca jednostka {uczelnia.skrot}",
        skupia_pracownikow=False,
    )
    uczelnia.obca_jednostka = obca
    uczelnia.save()
    return obca


def _autor(nazwisko, jednostka=None):
    a = baker.make(Autor, imiona="Jan", nazwisko=nazwisko)
    if jednostka is not None:
        Autor_Jednostka.objects.create(autor=a, jednostka=jednostka)
    Autor.objects.filter(pk=a.pk).update(aktualna_jednostka=jednostka)
    return a


@pytest.fixture
def federacja(
    uczelnia1,
    uczelnia2,
    wydzial_uczelnia1,
    wydzial_uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
    settings,
):
    settings.ALLOWED_HOSTS = ["*"]
    obca1 = _obca(uczelnia1, wydzial_uczelnia1)
    obca2 = _obca(uczelnia2, wydzial_uczelnia2)
    return {
        "pracownik1": _autor("Pracownik1", jednostka_uczelnia1),
        "pracownik2": _autor("Pracownik2", jednostka_uczelnia2),
        "obcy1": _autor("Obcy1", obca1),
        "obcy2": _autor("Obcy2", obca2),
        "bez_jednostki": _autor("BezJednostki"),
    }


@pytest.mark.django_db
def test_domyslnie_tylko_pracownicy_tej_uczelni(federacja, site1):
    """Zgłoszenie: na stronie uczelni 1 byli widoczni pracownicy i autorzy
    obcy uczelni 2."""
    widoczni = _widoczni(site1)

    assert federacja["pracownik1"].pk in widoczni
    assert federacja["pracownik2"].pk not in widoczni
    assert federacja["obcy2"].pk not in widoczni
    assert federacja["obcy1"].pk not in widoczni
    # Dotychczasowe zachowanie dla osób bez jednostki zostaje (domyślnie tak).
    assert federacja["bez_jednostki"].pk in widoczni


@pytest.mark.django_db
def test_cala_federacja(federacja, site1, uczelnia1, uczelnia2):
    uczelnia1.indeks_autorow_uczelnie.add(uczelnia2)

    widoczni = _widoczni(site1)

    assert federacja["pracownik1"].pk in widoczni
    assert federacja["pracownik2"].pk in widoczni
    assert federacja["obcy1"].pk not in widoczni
    assert federacja["obcy2"].pk not in widoczni


@pytest.mark.django_db
def test_autorzy_z_jednostek_obcych_wybranej_uczelni(
    federacja, site1, uczelnia1, uczelnia2
):
    uczelnia1.indeks_autorow_obce_uczelnie.add(uczelnia2)

    widoczni = _widoczni(site1)

    assert federacja["obcy2"].pk in widoczni
    assert federacja["obcy1"].pk not in widoczni
    # Autorzy obcy uczelni 2 to nie jej pracownicy.
    assert federacja["pracownik2"].pk not in widoczni


@pytest.mark.django_db
def test_ukrycie_osob_bez_jednostki(federacja, site1, uczelnia1):
    uczelnia1.pokazuj_autorow_bez_jednostki_w_przegladaniu_danych = False
    uczelnia1.save()

    widoczni = _widoczni(site1)

    assert federacja["bez_jednostki"].pk not in widoczni
    assert federacja["pracownik1"].pk in widoczni


@pytest.mark.django_db
def test_pracownik_z_dodatkowa_jednostka_obca_widoczny(
    federacja, site1, uczelnia1, jednostka_uczelnia1
):
    """Pracownik, któremu BPP dopięło też jednostkę obcą, zostaje widoczny."""
    a = _autor("Mieszany", jednostka_uczelnia1)
    Autor_Jednostka.objects.create(autor=a, jednostka=uczelnia1.obca_jednostka)

    assert a.pk in _widoczni(site1)


@pytest.mark.django_db
def test_wszystko_zaznaczone_bez_filtra(federacja, site1, uczelnia1, uczelnia2):
    uczelnia1.indeks_autorow_uczelnie.set([uczelnia1, uczelnia2])
    uczelnia1.indeks_autorow_obce_uczelnie.set([uczelnia1, uczelnia2])

    widoczni = _widoczni(site1)

    assert {a.pk for a in federacja.values()} <= widoczni


@pytest.mark.django_db
def test_nowa_uczelnia_pokazuje_swoich_pracownikow(uczelnia2):
    assert list(uczelnia2.indeks_autorow_uczelnie.all()) == [uczelnia2]
    assert not uczelnia2.indeks_autorow_obce_uczelnie.exists()


@pytest.mark.django_db
def test_skrot_uczelni_w_indeksie(federacja, client, site1, uczelnia1, uczelnia2):
    uczelnia1.indeks_autorow_uczelnie.add(uczelnia2)
    uczelnia1.pokazuj_skrot_uczelni_przy_autorach = True
    uczelnia1.save()

    res = client.get("/bpp/autorzy/", HTTP_HOST=site1.domain)

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "(U1)" in tresc
    assert "(U2)" in tresc


@pytest.mark.django_db
def test_skrot_uczelni_domyslnie_wylaczony(federacja, client, site1):
    res = client.get("/bpp/autorzy/", HTTP_HOST=site1.domain)

    assert res.status_code == 200
    assert "(U1)" not in res.content.decode()


@pytest.mark.django_db
def test_skrot_uczelni_w_wyszukiwarce(federacja, site1, uczelnia1):
    uczelnia1.pokazuj_skrot_uczelni_przy_autorach = True
    uczelnia1.save()

    view = GlobalNavigationAutocomplete()
    view.request = make_request_for_site(site1)
    view.q = "Pracownik1"
    autorzy = [r for r in view.get_queryset() if isinstance(r, Autor)]

    assert autorzy
    assert "(U1)" in view.get_result_label(autorzy[0])
