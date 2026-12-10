"""Niepotwierdzone powiązanie konta z autorem a prawa autora.

Gdy uczelnia wymaga potwierdzenia
(``Uczelnia.wymagaj_potwierdzenia_powiazania_z_autorem``), powiązanie dobrane
automatycznie (po e-mailu albo imieniu i nazwisku,
``autor_potwierdzony=False``) nie pozwala edytować strony autora, zarządzać
jego wyróżnionymi pracami, pobierać oryginału zdjęcia ani oglądać metryk —
dopiero potwierdzenie przez administratora kont. Gdy nie wymaga (domyślnie),
powiązanie dobrane automatycznie daje te prawa.
"""

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Dyscyplina_Naukowa
from bpp.models.profile import BppUser
from bpp.permissions import KOMUNIKAT_AUTOR_NIEPOTWIERDZONY
from ewaluacja_metryki.models import MetrykaAutora

pytestmark = pytest.mark.django_db


@pytest.fixture
def autor():
    return baker.make(Autor, imiona="Anna", nazwisko="Dopasowana")


@pytest.fixture
def wymaga(uczelnia):
    uczelnia.wymagaj_potwierdzenia_powiazania_z_autorem = True
    uczelnia.save()
    return uczelnia


def _konto(autor, potwierdzony):
    return BppUser.objects.create_user(
        username="dopasowane", autor=autor, autor_potwierdzony=potwierdzony
    )


def _komunikaty(res):
    return [str(m) for m in res.context["messages"]] if res.context else []


@pytest.mark.parametrize(
    "url",
    [
        "bpp:profil-edycja",
        "bpp:profil-podglad",
        "bpp:profil-wybrane-publikacje",
    ],
)
def test_strona_autora_wymaga_potwierdzenia(client, autor, wymaga, url):
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(reverse(url), follow=True)

    assert res.redirect_chain[-1][0] == reverse("bpp:profil-uzytkownika")
    assert KOMUNIKAT_AUTOR_NIEPOTWIERDZONY in _komunikaty(res)


def test_strona_autora_po_potwierdzeniu(client, autor):
    client.force_login(_konto(autor, potwierdzony=True))

    res = client.get(reverse("bpp:profil-edycja"))

    assert res.status_code == 200


def test_profil_pokazuje_ze_powiazanie_czeka(client, autor, wymaga):
    client.force_login(_konto(autor, potwierdzony=False))

    tresc = client.get(reverse("bpp:profil-uzytkownika")).content.decode()

    assert "czeka na potwierdzenie" in tresc
    assert reverse("bpp:profil-edycja") not in tresc


@pytest.mark.parametrize("potwierdzony,status", [(False, 404), (True, 200)])
def test_oryginal_zdjecia_wymaga_potwierdzenia(
    client, autor, wymaga, settings, tmp_path, potwierdzony, status
):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.SENDFILE_ROOT = str(tmp_path)
    settings.SENDFILE_BACKEND = "django_sendfile.backends.simple"
    autor.zdjecie.save("z.webp", ContentFile(b"RIFF-zdjecie"), save=True)
    client.force_login(_konto(autor, potwierdzony=potwierdzony))

    res = client.get(reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk]))

    assert res.status_code == status


def test_lista_metryk_wymaga_potwierdzenia(client, autor, wymaga):
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(reverse("ewaluacja_metryki:lista"), follow=True)

    assert res.redirect_chain[-1][0] == reverse("bpp:profil-uzytkownika")
    assert KOMUNIKAT_AUTOR_NIEPOTWIERDZONY in _komunikaty(res)


_POLA_LICZBOWE_METRYKI = [
    f.name
    for f in MetrykaAutora._meta.get_fields()
    if f.get_internal_type() == "DecimalField"
]


def test_szczegoly_metryki_wymagaja_potwierdzenia(client, autor, wymaga):
    dyscyplina = baker.make(Dyscyplina_Naukowa, kod="9.9")
    # Jawne wartości liczbowe: losowe z bakera potrafią przekroczyć precyzję
    # pól (np. procent_wykorzystania_slotow, max_digits=5) i test był niestabilny.
    baker.make(
        MetrykaAutora,
        autor=autor,
        dyscyplina_naukowa=dyscyplina,
        **{pole: 1 for pole in _POLA_LICZBOWE_METRYKI},
    )
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(
        reverse("ewaluacja_metryki:szczegoly", args=[autor.slug, dyscyplina.kod])
    )

    assert res.status_code in (302, 403)
    assert res.status_code != 200


def test_moze_ogladac_metryki_autora_wymaga_potwierdzenia(autor, wymaga):
    from ewaluacja_metryki.views.mixins import moze_ogladac_metryki_autora

    assert not moze_ogladac_metryki_autora(_konto(autor, False), autor)
    BppUser.objects.all().delete()
    assert moze_ogladac_metryki_autora(_konto(autor, True), autor)


# --- uczelnia nie wymaga potwierdzenia (domyślnie) ---------------------------


@pytest.mark.parametrize(
    "url",
    [
        "bpp:profil-edycja",
        "bpp:profil-podglad",
        "bpp:profil-wybrane-publikacje",
    ],
)
def test_bez_wymogu_strona_autora_dostepna(client, autor, uczelnia, url):
    assert not uczelnia.wymagaj_potwierdzenia_powiazania_z_autorem
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(reverse(url))

    assert res.status_code == 200


def test_bez_wymogu_profil_pokazuje_autora(client, autor, uczelnia):
    client.force_login(_konto(autor, potwierdzony=False))

    tresc = client.get(reverse("bpp:profil-uzytkownika")).content.decode()

    assert "czeka na potwierdzenie" not in tresc
    assert reverse("bpp:profil-edycja") in tresc


def test_bez_wymogu_oryginal_zdjecia(client, autor, uczelnia, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.SENDFILE_ROOT = str(tmp_path)
    settings.SENDFILE_BACKEND = "django_sendfile.backends.simple"
    autor.zdjecie.save("z.webp", ContentFile(b"RIFF-zdjecie"), save=True)
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk]))

    assert res.status_code == 200


def test_bez_wymogu_metryki_autora(client, autor, uczelnia):
    from ewaluacja_metryki.views.mixins import moze_ogladac_metryki_autora

    dyscyplina = baker.make(Dyscyplina_Naukowa, kod="9.9")
    baker.make(
        MetrykaAutora,
        autor=autor,
        dyscyplina_naukowa=dyscyplina,
        uczelnia=uczelnia,
        **{pole: 1 for pole in _POLA_LICZBOWE_METRYKI},
    )
    konto = _konto(autor, potwierdzony=False)
    client.force_login(konto)

    assert client.get(reverse("ewaluacja_metryki:lista")).status_code == 200
    res = client.get(
        reverse("ewaluacja_metryki:szczegoly", args=[autor.slug, dyscyplina.kod])
    )
    assert res.status_code == 200
    assert moze_ogladac_metryki_autora(konto, autor)


# --- instalacja wielouczelniana ----------------------------------------------


def _zadanie(rf, uczelnia):
    request = rf.get("/")
    # Uczelnia ustalona dla żądania (jak SiteResolutionMiddleware).
    request._uczelnia = uczelnia
    return request


@pytest.fixture
def druga_uczelnia(db):
    from bpp.models import Uczelnia

    return baker.make(Uczelnia, skrot="DR", nazwa="Druga uczelnia")


def test_wielouczelniana_rozstrzyga_uczelnia_zadania(rf, autor, uczelnia, wymaga):
    from bpp.models import Uczelnia
    from bpp.permissions import potwierdzony_autor_id

    nie_wymaga = baker.make(Uczelnia, skrot="NW", nazwa="Nie wymaga")
    konto = _konto(autor, potwierdzony=False)

    assert potwierdzony_autor_id(konto, _zadanie(rf, wymaga)) is None
    assert potwierdzony_autor_id(konto, _zadanie(rf, nie_wymaga)) == autor.pk


def test_wielouczelniana_autor_z_uczelni_wymagajacej(
    rf, autor, uczelnia, wymaga, druga_uczelnia
):
    """Wejście przez domenę uczelni bez wymogu nie omija ustawienia uczelni,
    z której jednostką autor jest związany."""
    from bpp.models import Autor_Jednostka, Jednostka
    from bpp.permissions import potwierdzony_autor_id

    jednostka = baker.make(Jednostka, uczelnia=wymaga)
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    konto = _konto(autor, potwierdzony=False)

    assert potwierdzony_autor_id(konto, _zadanie(rf, druga_uczelnia)) is None


@pytest.mark.parametrize("ktoras_wymaga", [True, False])
def test_bez_ustalonej_uczelni_wymaga_gdy_ktorakolwiek_wymaga(
    rf, autor, uczelnia, druga_uczelnia, ktoras_wymaga
):
    from bpp.permissions import potwierdzony_autor_id

    druga_uczelnia.wymagaj_potwierdzenia_powiazania_z_autorem = ktoras_wymaga
    druga_uczelnia.save()
    konto = _konto(autor, potwierdzony=False)

    wynik = potwierdzony_autor_id(konto, _zadanie(rf, None))
    assert wynik == (None if ktoras_wymaga else autor.pk)
    # Bez żądania (np. ``user_passes_test``) — tak samo.
    assert potwierdzony_autor_id(konto) == wynik


def test_potwierdzone_powiazanie_zawsze_daje_prawa_autora(rf, autor, wymaga):
    from bpp.permissions import potwierdzony_autor_id

    konto = _konto(autor, potwierdzony=True)

    assert potwierdzony_autor_id(konto, _zadanie(rf, wymaga)) == autor.pk
    assert potwierdzony_autor_id(konto) == autor.pk


def test_wielouczelniana_autor_tylko_z_aktualna_jednostka_uczelni_wymagajacej(
    rf, autor, uczelnia, wymaga, druga_uczelnia
):
    """Autor związany z uczelnią wymagającą potwierdzenia WYŁĄCZNIE przez
    ``aktualna_jednostka`` (bez wpisu ``Autor_Jednostka``) — wejście przez
    domenę drugiej uczelni nie omija wymogu."""
    from bpp.models import Autor_Jednostka, Jednostka
    from bpp.permissions import potwierdzony_autor_id

    jednostka = baker.make(Jednostka, uczelnia=wymaga)
    Autor.objects.filter(pk=autor.pk).update(aktualna_jednostka=jednostka)
    assert not Autor_Jednostka.objects.filter(autor=autor).exists()
    autor.refresh_from_db()
    konto = _konto(autor, potwierdzony=False)

    assert potwierdzony_autor_id(konto, _zadanie(rf, druga_uczelnia)) is None


def test_wielouczelniana_jednostka_sztuczna_nie_wymusza_potwierdzenia(
    rf, autor, uczelnia, wymaga, druga_uczelnia
):
    """Jednostka obca uczelni wymagającej (jednostka sztuczna) nie czyni
    autora jej autorem — tak samo jak w ``autorzy_uczelni``."""
    from bpp.models import Autor_Jednostka, Jednostka
    from bpp.permissions import potwierdzony_autor_id

    obca = baker.make(Jednostka, uczelnia=wymaga, skupia_pracownikow=False)
    wymaga.obca_jednostka = obca
    wymaga.save()
    Autor_Jednostka.objects.create(autor=autor, jednostka=obca)
    konto = _konto(autor, potwierdzony=False)

    assert potwierdzony_autor_id(konto, _zadanie(rf, druga_uczelnia)) == autor.pk


@pytest.mark.parametrize(
    "nazwa_url",
    ["ewaluacja_metryki:status_generowania", "ewaluacja_metryki:status_partial"],
)
def test_status_generowania_metryk_liczony_dla_uczelni_zadania(
    client, uczelnia1, uczelnia2, site1, site2, settings, nazwa_url
):
    """Endpointy statusu generowania metryk rozstrzygają wymóg potwierdzenia
    dla uczelni z żądania — jak lista metryk. Przy ``user_passes_test``
    (bez żądania) wymóg uczelni 1 blokował niepotwierdzonego autora
    uczelni 2."""
    settings.ALLOWED_HOSTS = ["*"]
    uczelnia1.wymagaj_potwierdzenia_powiazania_z_autorem = True
    uczelnia1.save()
    autor = baker.make(Autor, imiona="Anna", nazwisko="Dopasowana")
    konto = _konto(autor, potwierdzony=False)
    client.force_login(konto)

    url = reverse(nazwa_url)
    assert client.get(url, HTTP_HOST=site2.domain).status_code == 200
    assert client.get(url, HTTP_HOST=site1.domain).status_code == 403
