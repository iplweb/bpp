"""Niepotwierdzone powiązanie konta z autorem nie daje praw autora.

Powiązanie dobrane automatycznie (po e-mailu albo imieniu i nazwisku,
``autor_potwierdzony=False``) nie pozwala edytować strony autora, zarządzać
jego wyróżnionymi pracami, pobierać oryginału zdjęcia ani oglądać metryk —
dopiero potwierdzenie przez administratora kont.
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
def test_strona_autora_wymaga_potwierdzenia(client, autor, url):
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(reverse(url), follow=True)

    assert res.redirect_chain[-1][0] == reverse("bpp:profil-uzytkownika")
    assert KOMUNIKAT_AUTOR_NIEPOTWIERDZONY in _komunikaty(res)


def test_strona_autora_po_potwierdzeniu(client, autor):
    client.force_login(_konto(autor, potwierdzony=True))

    res = client.get(reverse("bpp:profil-edycja"))

    assert res.status_code == 200


def test_profil_pokazuje_ze_powiazanie_czeka(client, autor):
    client.force_login(_konto(autor, potwierdzony=False))

    tresc = client.get(reverse("bpp:profil-uzytkownika")).content.decode()

    assert "czeka na potwierdzenie" in tresc
    assert reverse("bpp:profil-edycja") not in tresc


@pytest.mark.parametrize("potwierdzony,status", [(False, 404), (True, 200)])
def test_oryginal_zdjecia_wymaga_potwierdzenia(
    client, autor, settings, tmp_path, potwierdzony, status
):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.SENDFILE_ROOT = str(tmp_path)
    settings.SENDFILE_BACKEND = "django_sendfile.backends.simple"
    autor.zdjecie.save("z.webp", ContentFile(b"RIFF-zdjecie"), save=True)
    client.force_login(_konto(autor, potwierdzony=potwierdzony))

    res = client.get(reverse("bpp:oryginal-zdjecia-autora", args=[autor.pk]))

    assert res.status_code == status


def test_lista_metryk_wymaga_potwierdzenia(client, autor):
    client.force_login(_konto(autor, potwierdzony=False))

    res = client.get(reverse("ewaluacja_metryki:lista"), follow=True)

    assert res.redirect_chain[-1][0] == reverse("bpp:profil-uzytkownika")
    assert KOMUNIKAT_AUTOR_NIEPOTWIERDZONY in _komunikaty(res)


_POLA_LICZBOWE_METRYKI = [
    f.name
    for f in MetrykaAutora._meta.get_fields()
    if f.get_internal_type() == "DecimalField"
]


def test_szczegoly_metryki_wymagaja_potwierdzenia(client, autor):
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


def test_moze_ogladac_metryki_autora_wymaga_potwierdzenia(autor):
    from ewaluacja_metryki.views.mixins import moze_ogladac_metryki_autora

    assert not moze_ogladac_metryki_autora(_konto(autor, False), autor)
    BppUser.objects.all().delete()
    assert moze_ogladac_metryki_autora(_konto(autor, True), autor)
