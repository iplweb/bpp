"""FD#561: zgłaszający bez uprawnień redaktorskich może zgłosić autora
ukrytego w wyszukiwaniu (``pokazuj_w_wyszukiwaniu=False``), który ma
przypisaną dyscyplinę na rok pracy — podpowiedź dyscypliny nie zwraca mu
danych takiego autora, więc dyscyplina jest opcjonalna (uzupełni ją
redakcja). Komunikat walidacji nie zdradza przypisań autora."""

import pytest
from django.urls import reverse

from bpp.models import Autor_Dyscyplina
from zglos_publikacje.forms import Zgloszenie_Publikacji_AutorForm
from zglos_publikacje.models import KOMUNIKAT_DYSCYPLINA_UKRYTEGO
from zglos_publikacje.tests.test_zglos_publikacje import (
    _autor_uczelni_do_zgloszenia,
    _krok2_dane,
    _przejdz_do_kroku_danych,
)

ROK = 2020  # rok z _krok2_dane


@pytest.fixture
def ukryty_autor(uczelnia, dyscyplina1):
    autor, jednostka = _autor_uczelni_do_zgloszenia()
    autor.pokazuj_w_wyszukiwaniu = False
    autor.save()
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK, dyscyplina_naukowa=dyscyplina1
    )
    return autor, jednostka


def _form(autor, jednostka, dyscyplina=None, **kw):
    return Zgloszenie_Publikacji_AutorForm(
        data={
            "autor": autor.pk,
            "jednostka": jednostka.pk,
            "dyscyplina_naukowa": dyscyplina.pk if dyscyplina else "",
            "rok": ROK,
        },
        **kw,
    )


@pytest.mark.django_db
def test_ukryty_autor_bez_dyscypliny_przechodzi(ukryty_autor):
    assert _form(*ukryty_autor).is_valid()


@pytest.mark.parametrize("ktora", ["przypisana", "inna"])
@pytest.mark.django_db
def test_ukryty_autor_z_dyscyplina_neutralny_komunikat(
    ukryty_autor, dyscyplina1, dyscyplina2, ktora
):
    """Ten sam komunikat niezależnie od tego, czy dyscyplina jest przypisana
    — walidacja nie może służyć do sprawdzania przypisań."""
    dyscyplina = dyscyplina1 if ktora == "przypisana" else dyscyplina2
    form = _form(*ukryty_autor, dyscyplina=dyscyplina)

    assert not form.is_valid()
    assert form.errors["dyscyplina_naukowa"] == [KOMUNIKAT_DYSCYPLINA_UKRYTEGO]


@pytest.mark.django_db
def test_redaktor_walidacja_scisla(ukryty_autor):
    """Redaktor widzi dane ukrytych autorów — dyscyplina nadal wymagana."""
    form = _form(*ukryty_autor, ukryj_dane_ukrytych_autorow=False)

    assert not form.is_valid()
    assert "dyscyplina_naukowa" in form.errors


@pytest.mark.django_db
def test_kreator_anonim_zglasza_ukrytego_autora_bez_dyscypliny(
    webtest_app, ukryty_autor
):
    autor, jednostka = ukryty_autor
    page = _krok2_dane(
        _przejdz_do_kroku_danych(webtest_app), strona_www="https://example.com/"
    )
    page2 = page.forms[0].submit()
    page2.forms[0]["3-0-autor"].force_value(autor.pk)
    page2.forms[0]["3-0-jednostka"].force_value(jednostka.pk)

    page3 = page2.forms[0].submit()

    assert "4-opl_pub_cost_free" in page3.forms[0].fields
    assert "przypisaną przynajmniej jedną dyscyplinę" not in page3.text


def _formularz(page, pole):
    """Formularz kreatora na stronie (zalogowany ma w nagłówku inne formularze)."""
    return next(f for f in page.forms.values() if pole in f.fields)


@pytest.mark.django_db
def test_kreator_redaktor_ukryty_autor_wymaga_dyscypliny(
    webtest_app, admin_user, ukryty_autor
):
    autor, jednostka = ukryty_autor
    url = reverse("zglos_publikacje:nowe_zgloszenie") + "?bez_pdf=1"
    page = webtest_app.get(url, user=admin_user)
    f = _formularz(page, "0-rodzaj")
    f["0-rodzaj"] = "ARTYKUL"
    page = f.submit(user=admin_user)
    f = _formularz(page, "1-forma_dostepu")
    f["1-forma_dostepu"] = "OTWARTY"
    page = f.submit(user=admin_user)
    f = _formularz(page, "2-tytul_oryginalny")
    f["2-tytul_oryginalny"] = "Test"
    f["2-rok"] = str(ROK)
    f["2-email"] = "test@test.pl"
    f["2-strona_www"] = "https://example.com/"
    page = f.submit(user=admin_user)
    f = _formularz(page, "3-0-autor")
    f["3-0-autor"].force_value(autor.pk)
    f["3-0-jednostka"].force_value(jednostka.pk)

    page = f.submit(user=admin_user)

    assert "przypisaną przynajmniej jedną dyscyplinę" in page.text
