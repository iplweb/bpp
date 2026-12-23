"""Skrót „Ustawienia dla uczelni” u góry strony głównej."""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

ZNACZNIK = "data-ustawienia-uczelni"


def _strona_glowna(client, uczelnia):
    # Bez list wydziałów i jednostek: skrót nie może od nich zależeć.
    uczelnia.pokazuj_wydzialy_na_pierwszej_stronie = False
    uczelnia.pokazuj_jednostki_na_pierwszej_stronie = False
    uczelnia.save()
    odpowiedz = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert odpowiedz.status_code == 200
    return odpowiedz.content.decode()


@pytest.mark.django_db
def test_superuzytkownik_ma_skrot_do_biezacej_uczelni(admin_client, uczelnia):
    html = _strona_glowna(admin_client, uczelnia)
    assert html.count(ZNACZNIK) == 1
    assert reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,)) in html


@pytest.mark.django_db
def test_anonim_nie_widzi_skrotu(client, uczelnia):
    assert ZNACZNIK not in _strona_glowna(client, uczelnia)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "is_staff,uprawnienie,widac",
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_skrot_wymaga_dostepu_do_panelu_i_prawa_zmiany_uczelni(
    client, django_user_model, uczelnia, is_staff, uprawnienie, widac
):
    user = django_user_model.objects.create_user(username="zagloba", is_staff=is_staff)
    if uprawnienie:
        user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="bpp", codename="change_uczelnia"
            )
        )
    client.force_login(user)
    assert (ZNACZNIK in _strona_glowna(client, uczelnia)) is widac
