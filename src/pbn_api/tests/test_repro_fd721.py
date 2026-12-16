"""FD#721 — autor zatrudniony na dwóch uczelniach federacji.

Dr X jest pracownikiem U1 (podstawowe miejsce pracy) i U2. Po imporcie
z PBN dla U2 krok „Przypisywanie rekordów do jednostek” przenosił
wszystkie jego prace — także te afiliowane wyłącznie do U2 — do jednostki
U1, bo brał w ciemno „aktualną jednostkę” autora. Nadpisywał też
prawdziwe jednostki wpisane wcześniej w pracach.
"""

import pytest
from django.core.management import call_command
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Jednostka
from bpp.views.api import jednostka_dla_uczelni


def _jednostka(uczelnia, nazwa, skupia=True):
    return Jednostka.objects.create(
        uczelnia=uczelnia,
        nazwa=nazwa,
        skrot=nazwa[:20],
        skupia_pracownikow=skupia,
    )


@pytest.fixture
def federacja(uczelnia1, uczelnia2, typy_odpowiedzialnosci):
    j1 = _jednostka(uczelnia1, "Wydział Medyczny U1")
    j2 = _jednostka(uczelnia2, "Wydział Nauk o Zdrowiu U2")
    j2_inna = _jednostka(uczelnia2, "Wydział Prawa U2")
    domyslna2 = _jednostka(uczelnia2, "Jednostka Domyślna U2")
    obca1 = _jednostka(uczelnia1, "Obca jednostka U1", skupia=False)
    obca2 = _jednostka(uczelnia2, "Obca jednostka U2", skupia=False)
    for u, obca in ((uczelnia1, obca1), (uczelnia2, obca2)):
        u.obca_jednostka = obca
        u.save()

    autor = baker.make(Autor, nazwisko="Dwuetatowy", imiona="Jan")
    baker.make(
        Autor_Jednostka, autor=autor, jednostka=j2, podstawowe_miejsce_pracy=False
    )
    baker.make(
        Autor_Jednostka, autor=autor, jednostka=j1, podstawowe_miejsce_pracy=True
    )

    return dict(
        autor=autor,
        j1=j1,
        j2=j2,
        j2_inna=j2_inna,
        domyslna2=domyslna2,
        obca1=obca1,
        obca2=obca2,
    )


def _ustaw_aktualna(autor, jednostka):
    """Jak na produkcji: aktualna jednostka = podstawowe miejsce pracy.

    Dodanie autora do pracy z „Jednostką Domyślną” zakłada mu powiązanie
    z tą jednostką, a wyzwalacz w bazie przestawia wtedy aktualną jednostkę
    — ustawiamy ją więc na końcu, po dodaniu prac.
    """
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=jednostka)
    autor.refresh_from_db()


def _praca(autor, jednostka, tytul):
    praca = baker.make("bpp.Wydawnictwo_Ciagle", tytul_oryginalny=tytul, rok=2026)
    praca.dodaj_autora(autor, jednostka, afiliuje=jednostka.skupia_pracownikow)
    return praca.autorzy_set.get(autor=autor)


@pytest.mark.django_db
def test_jednostka_domyslna_drugiej_uczelni_zostaje_na_tej_uczelni(federacja):
    """Praca zaimportowana dla U2 (autor afiliowany do U2) — jednostka U2."""
    wa = _praca(federacja["autor"], federacja["domyslna2"], "Praca U2")
    _ustaw_aktualna(federacja["autor"], federacja["j1"])

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa.refresh_from_db()
    assert wa.jednostka == federacja["j2"]


@pytest.mark.django_db
def test_prawdziwa_jednostka_nie_jest_nadpisywana(federacja):
    """Jednostka wpisana w pracy (np. przez redaktora) zostaje."""
    wa = _praca(federacja["autor"], federacja["j2_inna"], "Praca ręczna")
    _ustaw_aktualna(federacja["autor"], federacja["j1"])

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa.refresh_from_db()
    assert wa.jednostka == federacja["j2_inna"]


@pytest.mark.django_db
def test_obca_jednostka_autora_z_dwoma_uczelniami_zostaje(federacja):
    """Nie wiadomo, której uczelni dotyczy praca — nie zgadujemy."""
    wa = _praca(federacja["autor"], federacja["obca2"], "Praca obca")
    _ustaw_aktualna(federacja["autor"], federacja["j1"])

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa.refresh_from_db()
    assert wa.jednostka == federacja["obca2"]


@pytest.mark.django_db
def test_jedna_uczelnia_dawne_zachowanie(uczelnia1, typy_odpowiedzialnosci):
    """Strażnik: zwykła instalacja — zaślepki nadal trafiają do jednostki."""
    j = _jednostka(uczelnia1, "Katedra U1")
    domyslna = _jednostka(uczelnia1, "Jednostka Domyślna U1")
    obca = _jednostka(uczelnia1, "Obca jednostka U1", skupia=False)
    # Import z PBN bierze obcą jednostkę z rekordu uczelni.
    uczelnia1.obca_jednostka = obca
    uczelnia1.save()
    autor = baker.make(Autor, nazwisko="Zwykly", imiona="Adam")
    baker.make(Autor_Jednostka, autor=autor, jednostka=j)

    wa_d = _praca(autor, domyslna, "Praca domyślna")
    wa_o = _praca(autor, obca, "Praca obca")
    _ustaw_aktualna(autor, j)

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa_d.refresh_from_db()
    wa_o.refresh_from_db()
    assert wa_d.jednostka == j
    assert wa_o.jednostka == j


@pytest.mark.django_db
def test_podpowiedz_jednostki_dla_uczelni_pracy(federacja, uczelnia2, uczelnia1):
    """Dodawanie autora / importer publikacji: praca U2 → jednostka w U2."""
    autor = federacja["autor"]
    _ustaw_aktualna(autor, federacja["j1"])
    assert (
        jednostka_dla_uczelni(autor.aktualna_jednostka, uczelnia2, autor=autor)
        == federacja["j2"]
    )
    # Praca U1 — podstawowe miejsce pracy, bez zmian.
    assert (
        jednostka_dla_uczelni(autor.aktualna_jednostka, uczelnia1, autor=autor)
        == federacja["j1"]
    )


@pytest.mark.django_db
def test_obca_jednostka_autora_jednej_uczelni(federacja, uczelnia2):
    """Autor nieafiliowany do U2, pracujący tylko w U1 → jednostka U1
    (dawne zachowanie, zgodne z afiliacją)."""
    autor = baker.make(Autor, nazwisko="Jednoetatowy", imiona="Piotr")
    baker.make(Autor_Jednostka, autor=autor, jednostka=federacja["j1"])
    wa = _praca(autor, federacja["obca2"], "Praca U2, autor z U1")
    _ustaw_aktualna(autor, federacja["j1"])

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa.refresh_from_db()
    assert wa.jednostka == federacja["j1"]


@pytest.mark.django_db
def test_jednostka_domyslna_wydzialu_to_prawdziwa_jednostka(
    uczelnia1, typy_odpowiedzialnosci
):
    """„Jednostka Domyślna - Wydział” (``zaloz_jednostki_domyslne``) to
    prawdziwa jednostka — nie jest nadpisywana i bywa jednostką docelową."""
    wydzialowa = _jednostka(uczelnia1, "Jednostka Domyślna - Wydział Prawa")
    inna = _jednostka(uczelnia1, "Katedra Inna")
    obca = _jednostka(uczelnia1, "Obca jednostka U1", skupia=False)
    uczelnia1.obca_jednostka = obca
    uczelnia1.save()
    autor = baker.make(Autor, nazwisko="Wydzialowy", imiona="Ewa")
    baker.make(Autor_Jednostka, autor=autor, jednostka=inna)
    wa_wydzial = _praca(autor, wydzialowa, "Praca w JD wydziału")

    autor2 = baker.make(Autor, nazwisko="TylkoJD", imiona="Olga")
    baker.make(Autor_Jednostka, autor=autor2, jednostka=wydzialowa)
    wa_obca = _praca(autor2, obca, "Praca obca autora JD")
    _ustaw_aktualna(autor, inna)
    _ustaw_aktualna(autor2, wydzialowa)

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa_wydzial.refresh_from_db()
    wa_obca.refresh_from_db()
    assert wa_wydzial.jednostka == wydzialowa
    assert wa_obca.jednostka == wydzialowa


@pytest.mark.django_db
def test_doktoranci_nie_sa_nadpisywani(uczelnia1, typy_odpowiedzialnosci):
    """Jednostka „Doktoranci” (nie skupia pracowników, ale nie jest obcą
    jednostką uczelni) zostaje."""
    j = _jednostka(uczelnia1, "Katedra U1")
    doktoranci = _jednostka(uczelnia1, "Doktoranci", skupia=False)
    obca = _jednostka(uczelnia1, "Obca jednostka U1", skupia=False)
    uczelnia1.obca_jednostka = obca
    uczelnia1.save()
    autor = baker.make(Autor, nazwisko="Doktorant", imiona="Marek")
    baker.make(Autor_Jednostka, autor=autor, jednostka=j)
    wa = _praca(autor, doktoranci, "Praca doktoranta")
    _ustaw_aktualna(autor, j)

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa.refresh_from_db()
    assert wa.jednostka == doktoranci


@pytest.mark.django_db
def test_obca_jednostka_zatrudnienie_w_jednostce_bez_afiliacji(federacja, uczelnia2):
    """Autor pracuje w U1 i w U2, ale jednostka U2 nie przyjmuje afiliacji
    (np. węzeł „Wydział”). Nadal ma dwie uczelnie — obca U2 zostaje."""
    from bpp.models import RodzajJednostki

    bez_afiliacji = _jednostka(uczelnia2, "Wydział Węzeł U2")
    bez_afiliacji.rodzaj = baker.make(RodzajJednostki, autor_moze_afiliowac=False)
    bez_afiliacji.save()
    autor = baker.make(Autor, nazwisko="Wezlowy", imiona="Jan")
    baker.make(Autor_Jednostka, autor=autor, jednostka=federacja["j1"])
    baker.make(Autor_Jednostka, autor=autor, jednostka=bez_afiliacji)
    wa = _praca(autor, federacja["obca2"], "Praca obca U2")
    _ustaw_aktualna(autor, federacja["j1"])

    call_command("przypisz_rekordy_aktualnym_jednostkom_autorow")

    wa.refresh_from_db()
    assert wa.jednostka == federacja["obca2"]


@pytest.mark.django_db
def test_podpowiedz_gdy_aktualna_to_zaslepka_tej_uczelni(federacja, uczelnia2):
    autor = federacja["autor"]
    _ustaw_aktualna(autor, federacja["domyslna2"])
    assert (
        jednostka_dla_uczelni(autor.aktualna_jednostka, uczelnia2, autor=autor)
        == federacja["j2"]
    )
