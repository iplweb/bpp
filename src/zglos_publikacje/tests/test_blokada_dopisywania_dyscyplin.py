"""Uczelnia z wyłączonym dopisywaniem dyscyplin autorom
(``Uczelnia.dopisuj_dyscypliny_w_zgloszeniach=False``) — formularz zgłaszania prac
nie podpowiada dyscyplin autorowi bez przypisania na rok pracy i przyjmuje
wyłącznie dyscyplinę już przypisaną mu na ten rok."""

import json

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Dyscyplina, Autor_Jednostka
from zglos_publikacje.forms import Zgloszenie_Publikacji_AutorForm

ROK = 2020


@pytest.fixture
def autor(jednostka):
    autor = baker.make(Autor, nazwisko="Gromek", imiona="Paweł")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    return autor


@pytest.fixture
def bez_dopisywania(jednostka):
    uczelnia = jednostka.uczelnia
    uczelnia.dopisuj_dyscypliny_w_zgloszeniach = False
    uczelnia.save()
    return uczelnia


def _form(autor, jednostka, dyscyplina, uczelnia):
    return Zgloszenie_Publikacji_AutorForm(
        data={
            "autor": autor.pk,
            "jednostka": jednostka.pk,
            "dyscyplina_naukowa": dyscyplina.pk if dyscyplina else "",
            "rok": ROK,
        },
        uczelnia=uczelnia,
    )


@pytest.mark.django_db
def test_propozycja_odrzucona(autor, jednostka, dyscyplina1, bez_dopisywania):
    # Ta sama sytuacja przy włączonym dopisywaniu przechodzi (FD#620).
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK - 1, dyscyplina_naukowa=dyscyplina1
    )

    form = _form(autor, jednostka, dyscyplina1, bez_dopisywania)

    assert not form.is_valid()
    assert "nie ma przypisania na" in str(form.errors["dyscyplina_naukowa"])
    assert "wyłącznie dyscyplinę przypisaną" in (
        form.fields["dyscyplina_naukowa"].help_text
    )


@pytest.mark.django_db
def test_propozycja_przyjeta_gdy_wlaczone(autor, jednostka, dyscyplina1, uczelnia):
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK - 1, dyscyplina_naukowa=dyscyplina1
    )
    assert _form(autor, jednostka, dyscyplina1, jednostka.uczelnia).is_valid()


@pytest.mark.django_db
def test_przypisana_dyscyplina_i_pusta_przechodza(
    autor, jednostka, dyscyplina1, bez_dopisywania
):
    # Bez przypisania na rok — puste pole jest w porządku.
    assert _form(autor, jednostka, None, bez_dopisywania).is_valid()

    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK, dyscyplina_naukowa=dyscyplina1
    )
    assert _form(autor, jednostka, dyscyplina1, bez_dopisywania).is_valid()


@pytest.mark.django_db
def test_autocomplete_bez_podpowiedzi(webtest_app, autor, dyscyplina1, bez_dopisywania):
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK - 1, dyscyplina_naukowa=dyscyplina1
    )
    fwd = json.dumps({"autor": str(autor.pk), "rok": str(ROK), "typowe": True})

    res = webtest_app.get(
        reverse("bpp:dyscyplina-naukowa-przypisanie-autocomplete"), {"forward": fwd}
    ).json

    assert res["results"] == [{"id": None, "text": f"Brak przypisania dla roku {ROK}"}]
    assert "brak_przypisania" not in res


@pytest.mark.django_db
def test_wylaczone_tylko_w_imporcie_formularz_podpowiada(
    autor, jednostka, dyscyplina1
):
    """Ustawienia są niezależne: blokada w importerze nie dotyczy
    formularza zgłoszeń."""
    uczelnia = jednostka.uczelnia
    uczelnia.dopisuj_dyscypliny_w_imporcie_prac = False
    uczelnia.save()
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK - 1, dyscyplina_naukowa=dyscyplina1
    )
    assert _form(autor, jednostka, dyscyplina1, uczelnia).is_valid()


def test_widget_wysyla_miejsce_zgloszenie():
    widget = Zgloszenie_Publikacji_AutorForm.base_fields["dyscyplina_naukowa"].widget
    miejsce = [f for f in widget.forward if getattr(f, "dst", None) == "miejsce"]
    assert [m.val for m in miejsce] == ["zgloszenie"]
