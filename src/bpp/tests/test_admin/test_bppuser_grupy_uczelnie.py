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
    inny.accessible_uczelnie.add(uczelnia1)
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


def _edytor_grup(grupa):
    """Staff z pełnymi prawami modelowymi do grup (jak ``administracja``)."""
    edytor = _staff("edytor", ())
    edytor.groups.add(grupa)
    edytor.user_permissions.add(
        *Permission.objects.filter(
            codename__in=("add_group", "change_group", "delete_group", "view_group"),
            content_type__app_label="auth",
        )
    )
    return edytor


@pytest.fixture(params=["superuzytkownik", "edytor-grup"])
def klient_grup(request, client, admin_user, grupy):
    """Grupy są zarządzane przez system — w adminie tylko do podglądu dla
    wszystkich, także dla superużytkownika."""
    if request.param == "superuzytkownik":
        client.force_login(admin_user)
    else:
        client.force_login(_edytor_grup(grupy[0]))
    return client


@pytest.mark.django_db
def test_grupy_lista_i_podglad_dostepne(klient_grup, grupy):
    wlasna, _obca = grupy
    perm = Permission.objects.get(
        codename="delete_bppuser", content_type__app_label="bpp"
    )
    wlasna.permissions.add(perm)

    res = klient_grup.get(reverse("admin:auth_group_changelist"))
    assert res.status_code == 200
    assert wlasna.name in res.content.decode()

    res = klient_grup.get(reverse("admin:auth_group_change", args=(wlasna.pk,)))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert not res.context["adminform"].form.fields
    assert 'name="_save"' not in tresc
    assert str(perm) in tresc


@pytest.mark.django_db
def test_grupy_nie_mozna_zmienic(klient_grup, grupy):
    wlasna, _obca = grupy
    perm = Permission.objects.get(
        codename="delete_bppuser", content_type__app_label="bpp"
    )

    res = klient_grup.post(
        reverse("admin:auth_group_change", args=(wlasna.pk,)),
        {"name": "nowa-nazwa", "permissions": _pk(perm)},
    )

    assert res.status_code == 403
    wlasna.refresh_from_db()
    assert wlasna.name == "wlasna-edytora"
    assert not wlasna.permissions.exists()


@pytest.mark.django_db
def test_grupy_nie_mozna_dodac(klient_grup):
    url = reverse("admin:auth_group_add")

    assert klient_grup.get(url).status_code == 403
    assert klient_grup.post(url, {"name": "nowa-grupa"}).status_code == 403
    assert not Group.objects.filter(name="nowa-grupa").exists()


@pytest.mark.django_db
def test_grupy_nie_mozna_usunac(klient_grup, grupy):
    _wlasna, obca = grupy

    res = klient_grup.post(
        reverse("admin:auth_group_delete", args=(obca.pk,)), {"post": "yes"}
    )
    assert res.status_code == 403

    url = reverse("admin:auth_group_changelist")
    assert "delete_selected" not in klient_grup.get(url).content.decode()
    klient_grup.post(
        url,
        {"action": "delete_selected", "_selected_action": _pk(obca), "post": "yes"},
    )
    assert Group.objects.filter(pk=obca.pk).exists()


@pytest.mark.django_db
def test_nie_superuser_z_ograniczeniem_zachowuje_dostep_do_wszystkich_uczelni(
    client, edytor, uczelnia1, uczelnia2
):
    """Konto z pustą listą uczelni (dostęp do wszystkich) edytowane przez
    edytora ograniczonego do części uczelni: zapis innego pola nie wymaga
    wyboru uczelni i nie zawęża zakresu konta."""
    edytor.accessible_uczelnie.add(uczelnia1)
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    client.force_login(edytor)

    url = reverse("admin:bpp_bppuser_change", args=(inny.pk,))
    form = client.get(url).context["adminform"].form
    assert "accessible_uczelnie" not in form.fields

    res = _zapisz_z_dodatkami(client, inny, first_name="Jan")
    assert res.status_code == 302
    inny.refresh_from_db()
    assert inny.first_name == "Jan"
    assert not inny.accessible_uczelnie.exists()

    # Uczelnia dopisana do POST-u jest ignorowana.
    res = _zapisz_z_dodatkami(client, inny, accessible_uczelnie=_pk(uczelnia1))
    assert res.status_code == 302
    assert not inny.accessible_uczelnie.exists()


@pytest.mark.django_db
def test_nie_superuser_bez_ograniczenia_zmienia_zakres_konta_bez_uczelni(
    client, edytor, uczelnia1, uczelnia2
):
    """Edytor z dostępem do wszystkich uczelni może zawęzić takie konto."""
    inny = BppUser.objects.create_user(username="inny", password=HASLO)
    client.force_login(edytor)

    res = _zapisz_z_dodatkami(client, inny, accessible_uczelnie=_pk(uczelnia1))

    assert res.status_code == 302
    assert list(inny.accessible_uczelnie.all()) == [uczelnia1]
