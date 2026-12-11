"""Rola „indeks autorów” nie może nadać funkcji „kierownik” autorowi
powiązanemu z własnym kontem — kierownik widzi „Metryki jednostek”
(imienne oceny pracowników), do których ta rola nie ma dostępu."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker

from bpp.admin.helpers.funkcja_kierownika import KOMUNIKAT_WLASNY_KIEROWNIK
from bpp.const import GR_INDEKS_AUTOROW, GR_WPROWADZANIE_DANYCH
from bpp.models import Autor, Autor_Jednostka, Funkcja_Autora
from bpp.models.profile import BppUser
from bpp.system import odtworz_grupy
from ewaluacja_metryki.dostep_jednostek import (
    jednostki_do_wgladu,
    moze_ogladac_metryki_jednostki,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def funkcja_kierownika():
    return Funkcja_Autora.objects.get_or_create(
        nazwa="kierownik", defaults={"skrot": "kier."}
    )[0]


@pytest.fixture
def funkcja_inna():
    return Funkcja_Autora.objects.get_or_create(
        nazwa="adiunkt", defaults={"skrot": "adi."}
    )[0]


@pytest.fixture
def wlasny_autor(jednostka, funkcja_inna):
    autor = baker.make(Autor, nazwisko="Indeksowa", imiona="Ewa")
    Autor_Jednostka.objects.create(
        autor=autor, jednostka=jednostka, funkcja=funkcja_inna
    )
    return autor


def _zaloguj(webtest_app, user):
    """Sesja przez ``force_login`` (bez hasła) przekazana webtestowi."""
    from django.conf import settings
    from django.test import Client

    client = Client()
    client.force_login(user)
    webtest_app.set_cookie(
        settings.SESSION_COOKIE_NAME,
        client.cookies[settings.SESSION_COOKIE_NAME].value,
    )
    return webtest_app


def _uzytkownik(autor, grupa):
    odtworz_grupy()
    user = BppUser.objects.create_user(username="indeks", is_staff=True)
    user.autor = autor
    user.autor_potwierdzony = True
    user.save()
    user.groups.add(Group.objects.get(name=grupa))
    return user


@pytest.fixture
def indeks_user(wlasny_autor):
    return _uzytkownik(wlasny_autor, GR_INDEKS_AUTOROW)


@pytest.fixture
def indeks_app(webtest_app, indeks_user):
    return _zaloguj(webtest_app, indeks_user)


def _formularz_autora(app, autor):
    res = app.get(reverse("admin:bpp_autor_change", args=(autor.pk,)))
    return res.forms["autor_form"]


def test_indeks_autorow_nie_ustawi_sobie_kierownika(
    indeks_app, indeks_user, uczelnia, jednostka, wlasny_autor, funkcja_kierownika
):
    form = _formularz_autora(indeks_app, wlasny_autor)
    form["autor_jednostka_set-0-funkcja"] = funkcja_kierownika.pk

    res = form.submit(expect_errors=True)

    assert res.status_code == 200
    assert "Nie możesz ustawić funkcji „kierownik”" in res.text
    aj = Autor_Jednostka.objects.get(autor=wlasny_autor)
    assert aj.funkcja.nazwa != "kierownik"
    assert not moze_ogladac_metryki_jednostki(indeks_user, jednostka)
    assert not jednostki_do_wgladu(indeks_user).exists()


def test_indeks_autorow_nie_doda_sobie_zatrudnienia_kierownika(
    indeks_app,
    indeks_user,
    uczelnia,
    druga_jednostka,
    wlasny_autor,
    funkcja_kierownika,
):
    form = _formularz_autora(indeks_app, wlasny_autor)
    i = int(form["autor_jednostka_set-INITIAL_FORMS"].value)
    form[f"autor_jednostka_set-{i}-jednostka"].force_value(druga_jednostka.pk)
    form[f"autor_jednostka_set-{i}-funkcja"] = funkcja_kierownika.pk

    res = form.submit(expect_errors=True)

    assert res.status_code == 200
    assert not Autor_Jednostka.objects.filter(
        autor=wlasny_autor, jednostka=druga_jednostka
    ).exists()
    assert not moze_ogladac_metryki_jednostki(indeks_user, druga_jednostka)


def test_indeks_autorow_ustawia_kierownika_innemu_autorowi(
    indeks_app, uczelnia, jednostka, funkcja_inna, funkcja_kierownika
):
    """Strażnik przepływu redakcji: kierownika innego autora rola nadal
    ustawia."""
    inny = baker.make(Autor, nazwisko="Kierowniczy", imiona="Jan")
    Autor_Jednostka.objects.create(
        autor=inny, jednostka=jednostka, funkcja=funkcja_inna
    )

    form = _formularz_autora(indeks_app, inny)
    form["autor_jednostka_set-0-funkcja"] = funkcja_kierownika.pk

    assert form.submit().status_code == 302
    assert Autor_Jednostka.objects.get(autor=inny).funkcja == funkcja_kierownika


def test_indeks_autorow_moze_odebrac_sobie_kierownika(
    indeks_app, uczelnia, jednostka, wlasny_autor, funkcja_kierownika, funkcja_inna
):
    Autor_Jednostka.objects.filter(autor=wlasny_autor).update(
        funkcja=funkcja_kierownika
    )

    form = _formularz_autora(indeks_app, wlasny_autor)
    form["autor_jednostka_set-0-funkcja"] = funkcja_inna.pk

    assert form.submit().status_code == 302
    assert Autor_Jednostka.objects.get(autor=wlasny_autor).funkcja == funkcja_inna


def test_wprowadzanie_danych_ustawia_kierownika_takze_sobie(
    webtest_app, uczelnia, jednostka, wlasny_autor, funkcja_kierownika
):
    user = _uzytkownik(wlasny_autor, GR_WPROWADZANIE_DANYCH)
    app = _zaloguj(webtest_app, user)

    form = _formularz_autora(app, wlasny_autor)
    form["autor_jednostka_set-0-funkcja"] = funkcja_kierownika.pk

    assert form.submit().status_code == 302
    assert Autor_Jednostka.objects.get(autor=wlasny_autor).funkcja == funkcja_kierownika


def test_formset_blokuje_bez_wzgledu_na_widok(
    rf, indeks_user, jednostka, wlasny_autor, funkcja_kierownika
):
    """Ta sama blokada w inline zatrudnień w adminie jednostki."""
    from django.contrib.admin.sites import site

    from bpp.admin.jednostka import Autor_JednostkaInline
    from bpp.models import Jednostka

    request = rf.get("/")
    request.user = indeks_user
    inline = Autor_JednostkaInline(Jednostka, site)
    FormSet = inline.get_formset(request, jednostka)
    aj = Autor_Jednostka.objects.get(autor=wlasny_autor)
    prefix = FormSet.get_default_prefix()
    dane = {
        f"{prefix}-TOTAL_FORMS": "1",
        f"{prefix}-INITIAL_FORMS": "1",
        f"{prefix}-0-id": str(aj.pk),
        f"{prefix}-0-jednostka": str(jednostka.pk),
        f"{prefix}-0-funkcja": str(funkcja_kierownika.pk),
    }

    formset = FormSet(dane, instance=jednostka, prefix=prefix)

    assert not formset.is_valid()
    assert KOMUNIKAT_WLASNY_KIEROWNIK in str(formset.errors)
