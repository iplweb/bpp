"""Uczelnia z wyłączonym dopisywaniem dyscyplin autorom
(``Uczelnia.dopisuj_dyscypliny_w_imporcie_prac=False``) — importer publikacji nie
zakłada ``Autor_Dyscyplina`` autorowi bez przypisania na rok pracy, tylko
blokuje utworzenie pracy z czytelnym komunikatem."""

import pytest
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Autor_Jednostka
from importer_publikacji.dyscypliny import (
    autorzy_bez_przypisania_do_dopisania,
    waliduj_dyscypliny_sesji,
)
from importer_publikacji.models import ImportedAuthor
from importer_publikacji.tests.test_views_create_publication import (
    _make_session_for_publication,
)
from importer_publikacji.views import _create_publication

ROK = 2024  # rok z _make_session_for_publication


@pytest.fixture
def sesja(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
):
    return _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )


@pytest.fixture
def autor(jednostka):
    autor = baker.make(Autor, nazwisko="Gromek", imiona="Paweł")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    return autor


@pytest.fixture
def bez_dopisywania(jednostka):
    uczelnia = jednostka.uczelnia
    uczelnia.dopisuj_dyscypliny_w_imporcie_prac = False
    uczelnia.save()
    return uczelnia


def _dopasuj(sesja, autor, jednostka, dyscyplina):
    return baker.make(
        ImportedAuthor,
        session=sesja,
        order=0,
        family_name="Gromek",
        given_name="Paweł",
        match_status=ImportedAuthor.MatchStatus.MANUAL,
        matched_autor=autor,
        matched_jednostka=jednostka,
        matched_dyscyplina=dyscyplina,
        zapisany_jako="Gromek Paweł",
    )


@pytest.mark.django_db
def test_domyslnie_dopisywanie_wlaczone(jednostka):
    assert jednostka.uczelnia.dopisuj_dyscypliny_w_imporcie_prac is True
    assert jednostka.uczelnia.dopisuj_dyscypliny_w_zgloszeniach is True


@pytest.mark.django_db
def test_wylaczone_tylko_w_zgloszeniach_importer_dopisuje(
    sesja, autor, jednostka, dyscyplina1
):
    """Ustawienia są niezależne: blokada w zgłoszeniach nie dotyczy
    importera."""
    uczelnia = jednostka.uczelnia
    uczelnia.dopisuj_dyscypliny_w_zgloszeniach = False
    uczelnia.save()
    _dopasuj(sesja, autor, jednostka, dyscyplina1)

    _create_publication(sesja)

    assert Autor_Dyscyplina.objects.get(autor=autor, rok=ROK).dyscyplina_naukowa == (
        dyscyplina1
    )


@pytest.mark.django_db
def test_autocomplete_importera_wg_ustawienia_importera(
    admin_app, autor, jednostka, dyscyplina1
):
    import json

    from django.urls import reverse

    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK - 1, dyscyplina_naukowa=dyscyplina1
    )
    uczelnia = jednostka.uczelnia
    uczelnia.dopisuj_dyscypliny_w_zgloszeniach = False
    uczelnia.save()
    url = reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete")
    fwd = {"autor": str(autor.pk), "rok": str(ROK), "typowe": True}

    importer = dict(fwd, miejsce="importer")
    res = admin_app.get(url, {"forward": json.dumps(importer)}).json
    assert "brak_przypisania" in res

    uczelnia.dopisuj_dyscypliny_w_imporcie_prac = False
    uczelnia.save()
    res = admin_app.get(url, {"forward": json.dumps(importer)}).json
    assert "brak_przypisania" not in res


@pytest.mark.django_db
def test_wylaczone_blokuje_utworzenie_pracy(
    sesja, autor, jednostka, dyscyplina1, bez_dopisywania
):
    _dopasuj(sesja, autor, jednostka, dyscyplina1)

    with pytest.raises(ValidationError, match="wyłączone dopisywanie dyscyplin"):
        waliduj_dyscypliny_sesji(sesja)
    with pytest.raises(ValidationError, match="wyłączone dopisywanie dyscyplin"):
        _create_publication(sesja)

    assert not Autor_Dyscyplina.objects.filter(autor=autor).exists()


@pytest.mark.django_db
def test_wylaczone_autor_z_przypisaniem_bez_zmian(
    sesja, autor, jednostka, dyscyplina1, bez_dopisywania
):
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK, dyscyplina_naukowa=dyscyplina1
    )
    _dopasuj(sesja, autor, jednostka, dyscyplina1)

    record = _create_publication(sesja)

    assert record.autorzy_set.get().dyscyplina_naukowa == dyscyplina1
    assert Autor_Dyscyplina.objects.filter(autor=autor).count() == 1


@pytest.mark.django_db
def test_wylaczone_autor_bez_dyscypliny_przechodzi(
    sesja, autor, jednostka, bez_dopisywania
):
    _dopasuj(sesja, autor, jednostka, None)

    record = _create_publication(sesja)

    assert record.autorzy_set.get().dyscyplina_naukowa is None
    assert not Autor_Dyscyplina.objects.filter(autor=autor).exists()


@pytest.mark.django_db
def test_wlaczone_lista_do_dopisania_pusta(sesja, autor, jednostka, dyscyplina1):
    _dopasuj(sesja, autor, jednostka, dyscyplina1)
    assert autorzy_bez_przypisania_do_dopisania(sesja) == []


@pytest.mark.django_db
def test_wiersz_autora_pokazuje_brak_przypisania(
    sesja, autor, jednostka, dyscyplina1, bez_dopisywania
):
    imported = _dopasuj(sesja, autor, jednostka, dyscyplina1)

    html = render_to_string(
        "importer_publikacji/partials/author_row.html",
        {"session": sesja, "author": imported},
    )

    assert f"brak przypisania na rok {ROK}" in html
    assert "przypiszę na rok" not in html


@pytest.mark.django_db
def test_prefill_ze_zgloszenia_pomija_dyscypline_bez_przypisania(
    importer_user, autor, jednostka, dyscyplina1, dyscyplina2, bez_dopisywania
):
    """Propozycja ze zgłoszenia dla autora bez przypisania na rok pracy
    nie trafia do importu — zablokowałaby utworzenie pracy. Autor
    z przypisaniem dostaje dyscyplinę jak dotąd."""
    from importer_publikacji.models import ImportSession
    from importer_publikacji.views import _prefill_dyscypliny_z_zgloszen

    drugi = baker.make(Autor, nazwisko="Kowalski", imiona="Jan")
    Autor_Jednostka.objects.create(autor=drugi, jednostka=jednostka)

    sesja = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/blokada",
        raw_data={},
        normalized_data={
            "title": "Praca do blokady",
            "doi": "10.1234/blokada",
            "year": ROK,
            "authors": [],
        },
    )
    zgl = baker.make(
        "zglos_publikacje.Zgloszenie_Publikacji",
        doi="10.1234/blokada",
        tytul_oryginalny="Praca do blokady",
        status=0,
        rok=ROK,
        rodzaj_zglaszanej_publikacji=1,
    )
    from zglos_publikacje.models import Zgloszenie_Publikacji_Autor

    for a, d in ((autor, dyscyplina1), (drugi, dyscyplina2)):
        zpa = baker.make(
            Zgloszenie_Publikacji_Autor,
            rekord=zgl,
            autor=a,
            jednostka=jednostka,
            rok=ROK,
        )
        # Propozycja zapisana przez formularz (z podpowiedzi) — z pominięciem
        # walidacji modelu, która jej nie przyjmuje poza formularzem.
        Zgloszenie_Publikacji_Autor.objects.filter(pk=zpa.pk).update(
            dyscyplina_naukowa=d
        )
    Autor_Dyscyplina.objects.create(
        autor=drugi, rok=ROK, dyscyplina_naukowa=dyscyplina2
    )
    bez = ImportedAuthor.objects.create(
        session=sesja,
        order=0,
        family_name="Gromek",
        given_name="Paweł",
        matched_autor=autor,
        match_status=ImportedAuthor.MatchStatus.AUTO_EXACT,
    )
    z = ImportedAuthor.objects.create(
        session=sesja,
        order=1,
        family_name="Kowalski",
        given_name="Jan",
        matched_autor=drugi,
        match_status=ImportedAuthor.MatchStatus.AUTO_EXACT,
    )

    _prefill_dyscypliny_z_zgloszen(sesja)

    bez.refresh_from_db()
    z.refresh_from_db()
    assert bez.matched_dyscyplina is None
    assert z.matched_dyscyplina == dyscyplina2


@pytest.mark.django_db
def test_oswiadczenie_pbn_autora_bez_przypisania_nie_przyjete(
    sesja, autor, jednostka, dyscyplina1, bez_dopisywania
):
    from importer_publikacji.zrodla import (
        BEZ_DOPISYWANIA,
        _przeszkoda_dla_dyscypliny,
    )

    imported = _dopasuj(sesja, autor, jednostka, None)

    assert (
        _przeszkoda_dla_dyscypliny(sesja, imported, dyscyplina1, ROK) == BEZ_DOPISYWANIA
    )

    bez_dopisywania.dopisuj_dyscypliny_w_imporcie_prac = True
    bez_dopisywania.save()
    imported = ImportedAuthor.objects.get(pk=imported.pk)
    assert _przeszkoda_dla_dyscypliny(sesja, imported, dyscyplina1, ROK) is None
