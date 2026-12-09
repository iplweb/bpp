"""Nie-superużytkownik z prawem edycji użytkowników nadaje innym (i sobie)
tylko te grupy i uczelnie, które sam ma, a pól ``is_staff``,
``is_superuser`` i ``user_permissions`` nie zmienia wcale. Grupy i uczelnie
edytowanego konta, których edytor nie ma, przeżywają zapis formularza.
Superużytkownik — bez ograniczeń."""

import pytest
from django.contrib.auth.models import Group, Permission
from django.urls import reverse

from bpp.models import BppUser
from bpp.tests.test_admin.test_bppuser_superuser import (
    HASLO,
    _staff,
    _zapisz_z_dodatkami,
)


@pytest.fixture
def grupy(db):
    return (
        Group.objects.create(name="wlasna-edytora"),
        Group.objects.create(name="obca-edytorowi"),
    )


@pytest.fixture
def edytor(grupy):
    user = _staff("edytor")
    user.groups.add(grupy[0])
    return user


def _pk(*obiekty):
    return [str(o.pk) for o in obiekty]


@pytest.mark.django_db
def test_nie_superuser_nie_nada_grupy_ktorej_nie_ma(client, edytor, grupy):
    wlasna, obca = grupy
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    client.force_login(edytor)

    url = reverse("admin:bpp_bppuser_change", args=(inny.pk,))
    qs = client.get(url).context["adminform"].form.fields["groups"].queryset
    assert wlasna in qs
    assert obca not in qs

    _zapisz_z_dodatkami(client, inny, groups=_pk(wlasna, obca))

    inny.refresh_from_db()
    assert not inny.groups.filter(pk=obca.pk).exists()


@pytest.mark.django_db
def test_nie_superuser_nadaje_wlasna_grupe(client, edytor, grupy):
    wlasna, _obca = grupy
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    client.force_login(edytor)

    res = _zapisz_z_dodatkami(client, inny, groups=_pk(wlasna))

    assert res.status_code == 302
    assert inny.groups.filter(pk=wlasna.pk).exists()


@pytest.mark.django_db
def test_nie_superuser_zachowuje_obce_grupy_edytowanego(client, edytor, grupy):
    wlasna, obca = grupy
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    inny.groups.add(wlasna, obca)
    client.force_login(edytor)

    # Edytor odbiera grupę, którą sam ma; obcej nie widzi, więc jej nie wysyła.
    res = _zapisz_z_dodatkami(client, inny, groups=[], first_name="Jan")

    assert res.status_code == 302
    inny.refresh_from_db()
    assert inny.first_name == "Jan"
    assert list(inny.groups.all()) == [obca]


@pytest.mark.django_db
def test_nie_superuser_nie_nada_sobie_cudzej_grupy(client, edytor, grupy):
    _wlasna, obca = grupy
    client.force_login(edytor)

    _zapisz_z_dodatkami(client, edytor, groups=_pk(*grupy))

    assert not edytor.groups.filter(pk=obca.pk).exists()


@pytest.mark.django_db
def test_nie_superuser_nie_zmienia_is_staff(client, edytor):
    zwykly = BppUser.objects.create_user(username="zwykly", password=HASLO)
    pracownik = BppUser.objects.create_user(
        username="pracownik", password=HASLO, is_staff=True
    )
    client.force_login(edytor)

    form = (
        client.get(reverse("admin:bpp_bppuser_change", args=(zwykly.pk,)))
        .context["adminform"]
        .form
    )
    assert "is_staff" not in form.fields

    _zapisz_z_dodatkami(client, zwykly, is_staff="on")
    zwykly.refresh_from_db()
    assert not zwykly.is_staff

    # Brak ``is_staff`` w POST nie może zdjąć statusu (pole nie jest w formularzu).
    res = _zapisz_z_dodatkami(client, pracownik, first_name="Jan")
    assert res.status_code == 302
    pracownik.refresh_from_db()
    assert pracownik.is_staff
    assert pracownik.first_name == "Jan"


@pytest.mark.django_db
def test_nie_superuser_nie_zmienia_user_permissions(client, edytor):
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    wlasne = Permission.objects.get(
        codename="view_bppuser", content_type__app_label="bpp"
    )
    client.force_login(edytor)

    form = (
        client.get(reverse("admin:bpp_bppuser_change", args=(inny.pk,)))
        .context["adminform"]
        .form
    )
    assert "user_permissions" not in form.fields

    _zapisz_z_dodatkami(client, inny, user_permissions=_pk(wlasne))
    assert not inny.user_permissions.exists()


@pytest.mark.django_db
def test_nie_superuser_nie_nada_uczelni_ktorej_nie_ma(
    client, edytor, uczelnia1, uczelnia2
):
    edytor.accessible_uczelnie.add(uczelnia1)
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    client.force_login(edytor)

    url = reverse("admin:bpp_bppuser_change", args=(inny.pk,))
    pole = client.get(url).context["adminform"].form.fields["accessible_uczelnie"]
    assert uczelnia1 in pole.queryset
    assert uczelnia2 not in pole.queryset

    _zapisz_z_dodatkami(client, inny, accessible_uczelnie=_pk(uczelnia1, uczelnia2))
    assert not inny.accessible_uczelnie.filter(pk=uczelnia2.pk).exists()


@pytest.mark.django_db
def test_nie_superuser_zachowuje_obce_uczelnie_edytowanego(
    client, edytor, uczelnia1, uczelnia2
):
    edytor.accessible_uczelnie.add(uczelnia1)
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    inny.accessible_uczelnie.add(uczelnia1, uczelnia2)
    client.force_login(edytor)

    res = _zapisz_z_dodatkami(client, inny, accessible_uczelnie=[])

    assert res.status_code == 302
    assert list(inny.accessible_uczelnie.all()) == [uczelnia2]


@pytest.mark.django_db
def test_nie_superuser_z_ograniczeniem_nie_zdejmie_ograniczenia_uczelni(
    client, edytor, uczelnia1, uczelnia2
):
    """Puste ``accessible_uczelnie`` = dostęp do wszystkich uczelni
    (``SiteResolutionMiddleware``). Edytor ograniczony do części uczelni nie
    może więc zostawić konta z pustą listą."""
    edytor.accessible_uczelnie.add(uczelnia1)
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    inny.accessible_uczelnie.add(uczelnia1)
    client.force_login(edytor)

    res = _zapisz_z_dodatkami(client, inny, accessible_uczelnie=[])

    assert res.status_code == 200
    assert "accessible_uczelnie" in res.context["adminform"].form.errors
    assert list(inny.accessible_uczelnie.all()) == [uczelnia1]


@pytest.mark.django_db
def test_nie_superuser_bez_ograniczenia_uczelni_nadaje_dowolna(
    client, edytor, uczelnia1, uczelnia2
):
    """Edytor bez listy uczelni ma dostęp do wszystkich — może je nadawać."""
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    client.force_login(edytor)

    res = _zapisz_z_dodatkami(client, inny, accessible_uczelnie=_pk(uczelnia2))

    assert res.status_code == 302
    assert list(inny.accessible_uczelnie.all()) == [uczelnia2]


@pytest.mark.django_db
def test_superuser_nadaje_wszystko(admin_client, grupy, uczelnia1, uczelnia2):
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    perm = Permission.objects.get(
        codename="view_bppuser", content_type__app_label="bpp"
    )

    res = _zapisz_z_dodatkami(
        admin_client,
        inny,
        groups=_pk(*grupy),
        accessible_uczelnie=_pk(uczelnia1, uczelnia2),
        user_permissions=_pk(perm),
        is_staff="on",
    )

    assert res.status_code == 302
    inny.refresh_from_db()
    assert inny.is_staff
    assert inny.groups.count() == 2
    assert inny.accessible_uczelnie.count() == 2
    assert inny.user_permissions.filter(pk=perm.pk).exists()


@pytest.mark.django_db
def test_nie_superuser_nie_zmienia_uprawnien_grupy(client, grupy):
    """Grupa ``administracja`` ma prawo edycji grup — bez tej blokady
    mogłaby dopisać dowolne uprawnienie do grupy, w której sama jest."""
    wlasna, _obca = grupy
    edytor = _staff("edytor", ())
    edytor.groups.add(wlasna)
    edytor.user_permissions.add(
        *Permission.objects.filter(
            codename__in=("change_group", "view_group"),
            content_type__app_label="auth",
        )
    )
    perm = Permission.objects.get(
        codename="delete_bppuser", content_type__app_label="bpp"
    )
    client.force_login(edytor)

    url = reverse("admin:auth_group_change", args=(wlasna.pk,))
    res = client.get(url)
    assert res.status_code == 200
    assert "permissions" not in res.context["adminform"].form.fields

    res = client.post(url, {"name": "nowa-nazwa", "permissions": _pk(perm)})

    assert res.status_code == 302
    wlasna.refresh_from_db()
    assert wlasna.name == "nowa-nazwa"
    assert not wlasna.permissions.exists()


@pytest.mark.django_db
def test_superuser_zmienia_uprawnienia_grupy(admin_client, grupy):
    wlasna, _obca = grupy
    perm = Permission.objects.get(
        codename="delete_bppuser", content_type__app_label="bpp"
    )

    res = admin_client.post(
        reverse("admin:auth_group_change", args=(wlasna.pk,)),
        {"name": wlasna.name, "permissions": _pk(perm)},
    )

    assert res.status_code == 302
    assert wlasna.permissions.filter(pk=perm.pk).exists()
