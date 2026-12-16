"""FD#724 — niepełny opis bibliograficzny artykułu.

Opis artykułu w czasopiśmie brał dane wyłącznie z pól tekstowych
„Informacje” i „Szczegóły”. Rekordy z importu z PBN (i z importera
publikacji) mają te pola puste, a wypełnione pola Rok, Tom, Nr zeszytu
i Strony — więc opis kończył się na nazwie źródła.

Teraz, gdy „Informacje” są puste, opis składa się z pól strukturalnych.
Testy-strażnicy (``test_straznik_*``) pilnują, że ręcznie wpisane
„Informacje”/„Szczegóły” zostają tak, jak były (bez dublowania).
"""

import pytest
from denorm import denorms

from fixtures.conftest_publications import _wydawnictwo_ciagle_maker


def _artykul(**kwargs):
    kwargs.setdefault("tytul_oryginalny", "Architektura a natura")
    kwargs.setdefault("rok", 2026)
    kwargs.setdefault("doi", "10.31749/test-702")
    kwargs.setdefault("uwagi", "")
    return _wydawnictwo_ciagle_maker(**kwargs)


def _koncowka(opis):
    """Fragment opisu od nazwy źródła do końca."""
    return opis[opis.index("<i>") :].strip()


@pytest.mark.django_db
def test_repro_fd724_pelne_pola_strukturalne(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(
        informacje="", szczegoly="", tom="26", nr_zeszytu="3", strony="12-34"
    )
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2026, t. 26, nr 3, s. 12-34. "
        "DOI: 10.31749/test-702"
    )


@pytest.mark.django_db
def test_repro_fd724_tylko_rok_i_tom(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    """Przypadek ze zgłoszenia: rok i tom, bez numeru i stron."""
    w = _artykul(informacje="", szczegoly="", tom="26", nr_zeszytu="", strony="")
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2026, t. 26. DOI: 10.31749/test-702"
    )


@pytest.mark.django_db
def test_repro_fd724_bez_doi(jezyki, charaktery_formalne, typy_kbn, statusy_korekt):
    w = _artykul(
        informacje="", szczegoly="", tom="", nr_zeszytu="2", strony="5-9", doi=None
    )
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2026, nr 2, s. 5-9."
    )


@pytest.mark.django_db
def test_repro_fd724_szczegoly_recznie_strony_nie_dublowane(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    """Puste „Informacje”, ręczne „Szczegóły”: dokładamy rok/tom/nr,
    a strony bierzemy z „Szczegółów”, nie z pola Strony."""
    w = _artykul(
        informacje="", szczegoly="s. 12-34", tom="26", nr_zeszytu="", strony="12-34"
    )
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2026, t. 26 s. 12-34. DOI: 10.31749/test-702"
    )


@pytest.mark.django_db
def test_repro_fd724_zmiana_tomu_przelicza_cache(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(informacje="", szczegoly="", tom="", nr_zeszytu="", strony="")
    w.tom = "99"
    w.save()
    denorms.flush()
    w.refresh_from_db()
    assert "2026, t. 99." in w.opis_bibliograficzny_cache


@pytest.mark.django_db
def test_straznik_fd724_reczne_informacje_bez_zmian(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(
        informacje="2026, Vol. 64 (1), pp. 472-492",
        szczegoly="",
        tom="64",
        nr_zeszytu="1",
        strony="472-492",
    )
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2026, Vol. 64 (1), pp. 472-492. "
        "DOI: 10.31749/test-702"
    )


@pytest.mark.django_db
def test_straznik_fd724_reczne_informacje_i_szczegoly_bez_zmian(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(
        informacje="2025, nr 3(44)",
        szczegoly="s. 119-137",
        tom="44",
        nr_zeszytu="3",
        strony="119-137",
    )
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2025, nr 3(44) s. 119-137. DOI: 10.31749/test-702"
    )


@pytest.mark.django_db
def test_repro_fd724_migracja_oznacza_puste_informacje(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    import importlib

    from denorm.models import DirtyInstance

    pusty = _artykul(informacje="", tom="26")
    reczny = _artykul(informacje="2026, Vol. 1")
    denorms.flush()
    DirtyInstance.objects.all().delete()

    mig = importlib.import_module(
        "bpp.migrations.0577_przelicz_opisy_artykulow_fd724"
    )
    mig.przelicz_opisy_artykulow(None, None)

    from django.contrib.contenttypes.models import ContentType

    ct = ContentType.objects.get_for_model(type(pusty))
    oznaczone = {
        str(x)
        for x in DirtyInstance.objects.filter(content_type=ct).values_list(
            "object_id", flat=True
        )
    }
    assert str(pusty.pk) in oznaczone
    assert str(reczny.pk) not in oznaczone


@pytest.mark.django_db
def test_repro_fd724_strony_z_przedrostkiem_bez_dublowania(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(informacje="", szczegoly="", tom="26", strony="s. 55–60")
    assert _koncowka(w.opis_bibliograficzny()) == (
        "<i>Źród. Ciąg. Wyd.</i> 2026, t. 26, s. 55–60. DOI: 10.31749/test-702"
    )


@pytest.mark.django_db
def test_repro_fd724_artykul_bez_zrodla(
    jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(informacje="", szczegoly="", tom="26", nr_zeszytu="3")
    w.zrodlo = None
    w.save()
    opis = w.opis_bibliograficzny()
    assert opis.endswith("2026, t. 26, nr 3. DOI: 10.31749/test-702")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "strony,oczekiwane",
    [
        ("pp. 12-15", "2026, pp. 12-15."),
        ("art. 16579 [1-5]", "2026, art. 16579 [1-5]."),
        ("254-272.", "2026, s. 254-272."),
        ("e329", "2026, e329."),
    ],
)
def test_repro_fd724_strony_rozne_formaty(
    strony, oczekiwane, jezyki, charaktery_formalne, typy_kbn, statusy_korekt
):
    w = _artykul(informacje="", szczegoly="", tom="", strony=strony, doi=None)
    assert _koncowka(w.opis_bibliograficzny()) == (
        f"<i>Źród. Ciąg. Wyd.</i> {oczekiwane}"
    )
