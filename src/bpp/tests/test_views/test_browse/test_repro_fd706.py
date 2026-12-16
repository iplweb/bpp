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


@pytest.mark.django_db
def test_byly_pracownik_widoczny(federacja, site1, jednostka_uczelnia1):
    """Były pracownik (jedno zakończone przypisanie, bez aktualnej jednostki)
    jest autorem uczelni — indeks go pokazuje."""
    a = _autor("Byly", jednostka_uczelnia1)
    Autor.objects.filter(pk=a.pk).update(aktualna_jednostka=None)

    assert a.pk in _widoczni(site1)


@pytest.mark.django_db
def test_admin_dodanie_uczelni_zostawia_ja_na_wlasnej_liscie(rf, admin_user, site2):
    """Formularz dodawania nie może zaznaczyć nieistniejącej uczelni, a
    ``save_m2m`` czyści wpis z sygnału — admin musi go przywrócić."""
    from django.contrib.admin.sites import site as admin_site

    from bpp.admin.uczelnia import UczelniaAdmin
    from bpp.models import Uczelnia

    nowa = Uczelnia.objects.create(skrot="NOWA", nazwa="Nowa", site=site2)

    class _Formularz:
        instance = nowa

        def save_m2m(self):
            nowa.indeks_autorow_uczelnie.set([])

    request = rf.post("/")
    request.user = admin_user
    UczelniaAdmin(Uczelnia, admin_site).save_related(
        request, _Formularz(), [], change=False
    )

    assert list(nowa.indeks_autorow_uczelnie.all()) == [nowa]


def _byly_pracownik(nazwisko, jednostka):
    """Autor z jednym zakończonym zatrudnieniem — trigger zostawia mu
    pustą aktualną jednostkę."""
    from datetime import date

    a = baker.make(Autor, imiona="Jan", nazwisko=nazwisko)
    Autor_Jednostka.objects.create(
        autor=a,
        jednostka=jednostka,
        rozpoczal_prace=date(2010, 1, 1),
        zakonczyl_prace=date(2015, 1, 1),
    )
    a.refresh_from_db()
    assert a.aktualna_jednostka_id is None
    return a


@pytest.mark.django_db
def test_byly_pracownik_domyslnie_widoczny(federacja, site1, jednostka_uczelnia1):
    """Domyślnie (jak od wersji 202612.1422) były pracownik jest w indeksie."""
    byly = _byly_pracownik("Byly", jednostka_uczelnia1)

    assert byly.pk in _widoczni(site1)


@pytest.mark.django_db
def test_ukryj_bylych_pracownikow(federacja, site1, uczelnia1, jednostka_uczelnia1):
    byly = _byly_pracownik("Byly", jednostka_uczelnia1)
    uczelnia1.indeks_autorow_ukryj_bylych_pracownikow = True
    uczelnia1.save()

    widoczni = _widoczni(site1)

    assert byly.pk not in widoczni
    # Obecni pracownicy i osoby bez żadnego przypisania bez zmian.
    assert federacja["pracownik1"].pk in widoczni
    assert federacja["bez_jednostki"].pk in widoczni
    assert federacja["pracownik2"].pk not in widoczni


@pytest.mark.django_db
def test_ukryj_bylych_razem_z_osobami_bez_jednostki(
    federacja, site1, uczelnia1, jednostka_uczelnia1
):
    byly = _byly_pracownik("Byly", jednostka_uczelnia1)
    uczelnia1.indeks_autorow_ukryj_bylych_pracownikow = True
    uczelnia1.pokazuj_autorow_bez_jednostki_w_przegladaniu_danych = False
    uczelnia1.save()

    widoczni = _widoczni(site1)

    assert byly.pk not in widoczni
    assert federacja["bez_jednostki"].pk not in widoczni
    assert federacja["pracownik1"].pk in widoczni


@pytest.mark.django_db
def test_ukryj_bylych_nie_dotyczy_autorow_obcych(
    federacja, site1, uczelnia1, uczelnia2
):
    uczelnia1.indeks_autorow_obce_uczelnie.add(uczelnia2)
    uczelnia1.indeks_autorow_ukryj_bylych_pracownikow = True
    uczelnia1.save()

    assert federacja["obcy2"].pk in _widoczni(site1)


@pytest.mark.django_db
def test_ukryj_bylych_omija_skrot_wszystko_zaznaczone(
    federacja, site1, uczelnia1, uczelnia2, jednostka_uczelnia1
):
    """Przy wszystkim zaznaczonym filtr był pomijany — nowa opcja musi go
    i tak włączyć."""
    byly = _byly_pracownik("Byly", jednostka_uczelnia1)
    uczelnia1.indeks_autorow_uczelnie.set([uczelnia1, uczelnia2])
    uczelnia1.indeks_autorow_obce_uczelnie.set([uczelnia1, uczelnia2])
    uczelnia1.indeks_autorow_ukryj_bylych_pracownikow = True
    uczelnia1.save()

    widoczni = _widoczni(site1)

    assert byly.pk not in widoczni
    assert {
        federacja[k].pk
        for k in ("pracownik1", "pracownik2", "obcy1", "obcy2", "bez_jednostki")
    } <= widoczni


@pytest.mark.django_db
def test_ukryj_bylych_zatrudniony_w_dwoch_uczelniach(
    federacja, site1, uczelnia1, jednostka_uczelnia1, jednostka_uczelnia2
):
    """Trwające zatrudnienie w A i B, aktualna jednostka w B — autor zostaje
    w indeksie A (trigger wybiera tylko jedną aktualną jednostkę)."""
    from datetime import date

    a = baker.make(Autor, imiona="Jan", nazwisko="Dwuetatowy")
    Autor_Jednostka.objects.create(autor=a, jednostka=jednostka_uczelnia1)
    Autor_Jednostka.objects.create(
        autor=a, jednostka=jednostka_uczelnia2, podstawowe_miejsce_pracy=True
    )
    a.refresh_from_db()
    assert a.aktualna_jednostka_id == jednostka_uczelnia2.pk
    # Zatrudnienie kończące się dziś jeszcze trwa (data końca włącznie).
    dzis = baker.make(Autor, imiona="Jan", nazwisko="KoniecDzis")
    Autor_Jednostka.objects.create(
        autor=dzis, jednostka=jednostka_uczelnia1, zakonczyl_prace=date.today()
    )
    byly = _byly_pracownik("Byly", jednostka_uczelnia1)
    uczelnia1.indeks_autorow_ukryj_bylych_pracownikow = True
    uczelnia1.save()

    widoczni = _widoczni(site1)

    assert a.pk in widoczni
    assert dzis.pk in widoczni
    assert byly.pk not in widoczni
