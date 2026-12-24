import pytest
from denorm.models import DirtyInstance
from django.core.exceptions import ValidationError
from django.db import DatabaseError

from bpp.models import Autor_Dyscyplina

# RAISE EXCEPTION z triggera (SQLSTATE P0001): psycopg2 zgłaszał go jako
# InternalError, psycopg (3) jako ProgrammingError — wspólny rodzic to
# DatabaseError, więc sprawdzamy go razem z treścią komunikatu.


def test_autor_dyscyplina_save_ta_sama_clean(
    autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    """Sprawdź funkcjonowanie triggera bazodanowego przy wrzuceniu tej samej
    dyscypliny do Autor_Dyscyplina (czyli nie 'save' tylko testujemy trigger
    po stronie bazy danych)."""
    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    ad.subdyscyplina_naukowa = dyscyplina1

    with pytest.raises(ValidationError):
        ad.clean()


def test_autor_dyscyplina_save_str(autor_jan_kowalski, dyscyplina1, dyscyplina2, rok):
    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )
    assert "Kowalski" in str(ad)


def test_autor_dyscyplina_save_ta_sama_clean_nie_wpisano(
    autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    """Sprawdź funkcjonowanie funkcji 'clean' gdy nie wpisano dyscypliny"""
    ad = Autor_Dyscyplina(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=None,
        subdyscyplina_naukowa=None,
    )

    ad.clean()


def test_autor_dyscyplina_save_ta_sama_trigger(
    autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    """Sprawdź funkcjonowanie triggera bazodanowego przy wrzuceniu tej samej
    dyscypliny do Autor_Dyscyplina (czyli nie 'save' tylko testujemy trigger
    po stronie bazy danych)."""

    with pytest.raises(DatabaseError, match="Dyscypliny muszą być różne"):
        Autor_Dyscyplina.objects.create(
            rok=rok,
            autor=autor_jan_kowalski,
            dyscyplina_naukowa=dyscyplina1,
            subdyscyplina_naukowa=dyscyplina1,
        )


def test_autor_dyscyplina_procent_ponad(
    autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        procent_dyscypliny=100,
        subdyscyplina_naukowa=dyscyplina2,
        procent_subdyscypliny=1,
    )

    with pytest.raises(ValidationError):
        ad.clean()


def test_autor_dyscyplina_dopisanie_regula_nr_1(
    autor_jan_kowalski,
    dyscyplina1,
    dyscyplina2,
    wydawnictwo_ciagle,
    rok,
    jednostka,
    typy_odpowiedzialnosci,
):
    wydawnictwo_ciagle.rok = rok
    wydawnictwo_ciagle.save()

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor_jan_kowalski, jednostka, dyscyplina_naukowa=None
    )

    Autor_Dyscyplina.objects.create(
        autor=autor_jan_kowalski,
        rok=rok,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    assert wca.dyscyplina_naukowa is None
    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa is None


def test_autor_dyscyplina_zmiana_dyscypliny_regula_2(
    autor_jan_kowalski,
    jednostka,
    dyscyplina1,
    dyscyplina2,
    dyscyplina3,
    rok,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    typy_odpowiedzialnosci,
):
    """Sprawdź, czy zmiana przypisania Autor_Dyscyplina na dany rok pociągnie zmianę w wydawnictwach
    ciągłych, zwartych i patentach. Skasowanie przypisania z kolei ustawi przypisanie na NULL."""

    Autor_Dyscyplina.objects.create(
        rok=rok + 50,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
    )

    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    wydawnictwo_zwarte.rok = rok + 50
    wydawnictwo_zwarte.save()

    wza = wydawnictwo_zwarte.dodaj_autora(
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        zapisany_jako="Tu sie nie zmieni bo bedzie inny rok",
        dyscyplina_naukowa=dyscyplina1,
    )

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        zapisany_jako="J. Kowalski",
        dyscyplina_naukowa=dyscyplina1,
    )

    ad.dyscyplina_naukowa = dyscyplina3
    ad.save()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa == dyscyplina3

    wza.refresh_from_db()
    assert wza.dyscyplina_naukowa == dyscyplina1

    ad.delete()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa is None

    wza.refresh_from_db()
    assert wza.dyscyplina_naukowa == dyscyplina1


def test_autor_dyscyplina_zmiana_subdyscypliny_na_pusta_regula_3(
    autor_jan_kowalski,
    jednostka,
    dyscyplina1,
    dyscyplina2,
    rok,
    wydawnictwo_ciagle,
    typy_odpowiedzialnosci,
):
    """Sprawdź, czy zmiana przypisania Autor_Dyscyplina na dany rok pociągnie zmianę w wydawnictwach
    ciągłych. Zmieniamy subdyscypline na pusta. Wydawnictwa powiazane maja miec ustawione
    NULL"""

    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        zapisany_jako="J. Kowalski",
        dyscyplina_naukowa=dyscyplina2,
    )

    ad.subdyscyplina_naukowa = None
    ad.save()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa is None


def test_autor_dyscyplina_change_trigger_subdys_from_none_bug(
    autor_jan_kowalski, dyscyplina1, dyscyplina2, rok
):
    """Sprawdź, czy zmiana przypisania Autor_Dyscyplina na dany rok pociągnie zmianę w wydawnictwach
    ciągłych, zwartych i patentach. Skasowanie przypisania z kolei ustawi przypisanie na NULL."""

    ad = Autor_Dyscyplina.objects.create(
        rok=rok + 5,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=None,
    )

    ad.subdyscyplina_naukowa = dyscyplina2
    ad.save()  # Tu był bug przy zmianie z None na coś.


def test_autor_dyscyplina_zmiana_dyscypliny_regula_4(
    autor_jan_kowalski,
    jednostka,
    dyscyplina1,
    dyscyplina2,
    rok,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    typy_odpowiedzialnosci,
):
    """Sprawdź, czy zmiana przypisania Autor_Dyscyplina na dany rok pociągnie zmianę w wydawnictwach
    ciągłych, zwartych.

    Skasowanie przypisania na dany rok ustawi dyscypliny na NULL."""

    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    wza = wydawnictwo_zwarte.dodaj_autora(
        autor=autor_jan_kowalski, jednostka=jednostka, dyscyplina_naukowa=dyscyplina1
    )

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor=autor_jan_kowalski, jednostka=jednostka, dyscyplina_naukowa=dyscyplina2
    )

    ad.delete()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa is None

    wza.refresh_from_db()
    assert wza.dyscyplina_naukowa is None


def test_autor_dyscyplina_change_trigger_double(
    autor_jan_kowalski,
    jednostka,
    dyscyplina1,
    dyscyplina2,
    rok,
    wydawnictwo_ciagle,
    wydawnictwo_zwarte,
    patent,
    typy_odpowiedzialnosci,
):
    """Sprawdź, czy zmiana przypisania Autor_Dyscyplina na dany rok pociągnie zmianę w wydawnictwach
    ciągłych, zwartych i patentach. Skasowanie przypisania z kolei ustawi przypisanie na NULL."""

    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        zapisany_jako="J. Kowalski",
        dyscyplina_naukowa=dyscyplina1,
    )

    wza = wydawnictwo_zwarte.dodaj_autora(
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        zapisany_jako="Kowalski Jan",
        dyscyplina_naukowa=dyscyplina2,
    )

    ad.dyscyplina_naukowa = dyscyplina2
    ad.subdyscyplina_naukowa = dyscyplina1
    ad.save()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa == dyscyplina2

    wza.refresh_from_db()
    assert wza.dyscyplina_naukowa == dyscyplina1


def test_autor_dyscyplina_zmiana_roku(autor_jan_kowalski, dyscyplina1, rok):
    """Sprawdź funkcjonowanie triggera bazodanowego przy wrzuceniu tej samej
    dyscypliny do Autor_Dyscyplina (czyli nie 'save' tylko testujemy trigger
    po stronie bazy danych)."""

    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
    )

    ad.rok = rok + 50
    with pytest.raises(DatabaseError, match="Zmiana roku NIE jest obsługiwana"):
        ad.save()


def test_autor_dyscyplina_zmiana_autora(
    autor_jan_kowalski, autor_jan_nowak, dyscyplina1, rok
):
    ad = Autor_Dyscyplina.objects.create(
        rok=rok,
        autor=autor_jan_kowalski,
        dyscyplina_naukowa=dyscyplina1,
    )

    ad.autor = autor_jan_nowak
    with pytest.raises(DatabaseError, match="Zmiana ID autora nie jest obsługiwana"):
        ad.save()


def test_autor_dyscyplina_zmiana_z_none_na_cos(
    autor_jan_kowalski, autor_jan_nowak, dyscyplina1, dyscyplina2, rok
):
    ad = Autor_Dyscyplina.objects.create(
        rok=rok, autor=autor_jan_kowalski, dyscyplina_naukowa=dyscyplina1
    )

    ad.subdyscyplina_naukowa = dyscyplina2
    ad.save()


def test_autor_dyscyplina_cacher_zmiana(
    autor_jan_kowalski,
    jednostka,
    wydawnictwo_ciagle,
    rok,
    dyscyplina1,
    dyscyplina2,
    denorms,
):

    ad = Autor_Dyscyplina.objects.create(
        rok=rok, autor=autor_jan_kowalski, dyscyplina_naukowa=dyscyplina1
    )

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor_jan_kowalski, jednostka, dyscyplina_naukowa=dyscyplina1
    )

    ad.dyscyplina_naukowa = dyscyplina2
    denorms.flush()
    ad.save()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa == dyscyplina2
    # denorm 1.11+ dedupuje powtorzone enqueue przez UNIQUE
    # denorm_dirtyinstance_unique — identyczny (content_type_id, object_id,
    # func_name) jest wstawiany raz. Wczesniej duplikat dawal 3 wiersze.
    assert DirtyInstance.objects.count() == 2


def test_autor_dyscyplina_cacher_skasowanie(
    autor_jan_kowalski,
    jednostka,
    wydawnictwo_ciagle,
    rok,
    dyscyplina1,
    dyscyplina2,
    denorms,
):
    ad = Autor_Dyscyplina.objects.create(
        rok=rok, autor=autor_jan_kowalski, dyscyplina_naukowa=dyscyplina1
    )

    wca = wydawnictwo_ciagle.dodaj_autora(
        autor_jan_kowalski, jednostka, dyscyplina_naukowa=dyscyplina1
    )

    denorms.flush()
    ad.delete()

    wca.refresh_from_db()
    assert wca.dyscyplina_naukowa is None
    # denorm 1.11+ dedupuje powtorzone enqueue przez UNIQUE
    # denorm_dirtyinstance_unique — identyczny (content_type_id, object_id,
    # func_name) jest wstawiany raz. Wczesniej duplikat dawal 3 wiersze.
    assert DirtyInstance.objects.count() == 2


@pytest.mark.django_db
def test_autor_dyscyplina_str_usuniety_autor_bez_raportu(dyscyplina1, mocker):
    """Rollbar #5357: ``__str__`` dla przypisania, którego autor został już
    usunięty (np. przy kaskadowym kasowaniu), nie raportuje wyjątku."""
    zaloguj = mocker.patch("bpp.models.dyscyplina_naukowa.zaloguj_polkniety_wyjatek")
    ad = Autor_Dyscyplina(autor_id=999999999, rok=2022, dyscyplina_naukowa=dyscyplina1)

    tekst = str(ad)

    assert "999999999" in tekst
    assert "2022" in tekst
    assert dyscyplina1.nazwa in tekst
    zaloguj.assert_not_called()


@pytest.mark.django_db
def test_autor_dyscyplina_str_usunieta_dyscyplina_bez_raportu(
    autor_jan_kowalski, mocker
):
    zaloguj = mocker.patch("bpp.models.dyscyplina_naukowa.zaloguj_polkniety_wyjatek")
    ad = Autor_Dyscyplina(
        autor=autor_jan_kowalski,
        rok=2022,
        dyscyplina_naukowa_id=999999998,
        subdyscyplina_naukowa_id=999999997,
    )

    tekst = str(ad)

    assert "Kowalski" in tekst
    assert "999999998" in tekst
    assert "999999997" in tekst
    zaloguj.assert_not_called()
