"""FD 697: pracownik zgłasza osiągnięcie artystyczne, redaktor akceptuje."""

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from bpp.const import GR_ZGLOSZENIA_PUBLIKACJI
from osiagniecia_artystyczne.models import (
    Osiagniecie_Artystyczne,
    StatusOsiagniecia,
)

URL = reverse("osiagniecia_artystyczne:zglos")


def _formset(prefiks, wiersze):
    dane = {
        f"{prefiks}-TOTAL_FORMS": str(len(wiersze)),
        f"{prefiks}-INITIAL_FORMS": "0",
        f"{prefiks}-MIN_NUM_FORMS": "0",
        f"{prefiks}-MAX_NUM_FORMS": "1000",
    }
    for i, wiersz in enumerate(wiersze):
        for pole, wartosc in wiersz.items():
            dane[f"{prefiks}-{i}-{pole}"] = wartosc
    return dane


def _post(dyscyplina, rodzaj, typ, kraj, zasieg, autorzy, linki=(), tytul="Spektakl"):
    dane = {
        "tytul": tytul,
        "dyscyplina": dyscyplina.pk,
        "rodzaj": rodzaj.pk,
        "typ": typ.pk,
        "rok_realizacji": "2025",
        "kraj_realizacji": kraj.pk,
        "rok_upublicznienia": "",
        "kraj_upublicznienia": "",
        "zasieg": zasieg.pk,
        "nazwa_wydawcy": "",
        "charakterystyka": "Premiera w Teatrze Starym.",
        "widoczne_publicznie": "on",
        "uwagi_zglaszajacego": "Zdjęcia są w eRIKA.",
    }
    dane.update(
        _formset(
            "autorzy",
            [{"autor": a.pk, "typ_autora": "EMPLOYEE"} for a in autorzy],
        )
    )
    dane.update(
        _formset(
            "nagrody",
            [{"nazwa_konkursu": "Złota Maska", "rok": "2025", "kraj": kraj.pk}],
        )
    )
    dane.update(_formset("kolekcje", []))
    dane.update(_formset("linki", [{"adres": a, "opis": "eRIKA"} for a in linki]))
    return dane


@pytest.fixture
def slowniki(
    dyscyplina_filmowa, rodzaj_filmowy, typ_filmowy, polska, zasieg_miedzynarodowy
):
    return (
        dyscyplina_filmowa,
        rodzaj_filmowy,
        typ_filmowy,
        polska,
        zasieg_miedzynarodowy,
    )


@pytest.mark.django_db
def test_formularz_wylaczony_domyslnie(client, uczelnia, normal_django_user):
    client.force_login(normal_django_user)
    assert client.get(URL).status_code == 404


@pytest.mark.django_db
def test_formularz_wymaga_logowania(client, uczelnia_ze_zglaszaniem):
    res = client.get(URL)
    assert res.status_code == 302
    assert "login" in res["Location"]


@pytest.mark.django_db
def test_zgloszenie_tworzy_rekord_do_akceptacji(
    client,
    uczelnia_ze_zglaszaniem,
    normal_django_user,
    slowniki,
    autor,
    autor_jan_kowalski,
    mailoutbox,
):
    redaktor = type(normal_django_user).objects.create(
        username="redaktor", email="redakcja@example.com"
    )
    redaktor.groups.add(Group.objects.get_or_create(name=GR_ZGLOSZENIA_PUBLIKACJI)[0])
    normal_django_user.email = "pracownik@example.com"
    normal_django_user.save()
    client.force_login(normal_django_user)

    assert client.get(URL).status_code == 200
    res = client.post(
        URL,
        _post(
            *slowniki,
            autorzy=[autor_jan_kowalski, autor],
            linki=["20.500.12128/99"],
        ),
    )
    assert res.status_code == 302, res.context and [
        f["formset"].errors for f in res.context["formsety"]
    ]

    obj = Osiagniecie_Artystyczne.objects.get()
    assert obj.status == StatusOsiagniecia.ZGLOSZONE
    assert obj.zglosil == normal_django_user
    assert obj.uwagi_zglaszajacego == "Zdjęcia są w eRIKA."
    assert [a.autor for a in obj.autorzy_dla_opisu()] == [autor_jan_kowalski, autor]
    assert obj.nagrody.get().nazwa_konkursu == "Złota Maska"
    assert obj.linki.get().url == "https://hdl.handle.net/20.500.12128/99"

    assert [m.to for m in mailoutbox] == [["redakcja@example.com"]]
    assert "Spektakl" in mailoutbox[0].subject

    # Zgłoszenie nie jest publiczne, dopóki redaktor go nie zaakceptuje.
    client.logout()
    assert client.get(obj.get_absolute_url()).status_code == 404
    assert "Spektakl" not in client.get(autor.get_absolute_url()).content.decode()


@pytest.mark.django_db
def test_zgloszenie_bez_autora_odrzucone(
    client, uczelnia_ze_zglaszaniem, normal_django_user, slowniki
):
    client.force_login(normal_django_user)
    res = client.post(URL, _post(*slowniki, autorzy=[]))
    assert res.status_code == 200
    assert "co najmniej jednego autora" in res.content.decode()
    assert not Osiagniecie_Artystyczne.objects.exists()


@pytest.mark.django_db
def test_poprawa_tylko_wlasnego_nieprzyjetego(
    client,
    uczelnia_ze_zglaszaniem,
    normal_django_user,
    admin_user,
    autor,
    zrob_osiagniecie,
):
    obj = zrob_osiagniecie(
        autor, status=StatusOsiagniecia.ZWROCONE, zglosil=normal_django_user
    )
    url = reverse("osiagniecia_artystyczne:edycja", args=(obj.pk,))
    client.force_login(normal_django_user)
    assert client.get(url).status_code == 200

    obj.status = StatusOsiagniecia.ZAAKCEPTOWANE
    obj.save()
    assert client.get(url).status_code == 404

    obj.status = StatusOsiagniecia.ZGLOSZONE
    obj.zglosil = admin_user
    obj.save()
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_moje_zgloszenia(client, normal_django_user, autor, zrob_osiagniecie):
    zrob_osiagniecie(autor, tytul="Moje", zglosil=normal_django_user)
    zrob_osiagniecie(autor, tytul="Cudze")
    client.force_login(normal_django_user)
    tresc = client.get(reverse("osiagniecia_artystyczne:moje")).content.decode()
    assert "Moje" in tresc
    assert "Cudze" not in tresc


@pytest.mark.django_db
def test_admin_akceptacja_wysyla_mail(
    admin_client, normal_django_user, autor, zrob_osiagniecie, mailoutbox
):
    normal_django_user.email = "pracownik@example.com"
    normal_django_user.save()
    obj = zrob_osiagniecie(
        autor, status=StatusOsiagniecia.ZGLOSZONE, zglosil=normal_django_user
    )
    url = reverse("admin:osiagniecia_artystyczne_osiagniecie_artystyczne_changelist")
    res = admin_client.post(
        url,
        {"action": "zaakceptuj", "_selected_action": [obj.pk]},
    )
    assert res.status_code == 302
    obj.refresh_from_db()
    assert obj.status == StatusOsiagniecia.ZAAKCEPTOWANE
    assert [m.to for m in mailoutbox] == [["pracownik@example.com"]]
    assert "przyjęte" in mailoutbox[0].subject


@pytest.mark.django_db
def test_admin_zwrot_wymaga_uwag_i_wysyla_mail(
    admin_app, normal_django_user, autor, zrob_osiagniecie, mailoutbox
):
    normal_django_user.email = "pracownik@example.com"
    normal_django_user.save()
    obj = zrob_osiagniecie(
        autor, status=StatusOsiagniecia.ZGLOSZONE, zglosil=normal_django_user
    )
    url = reverse(
        "admin:osiagniecia_artystyczne_osiagniecie_artystyczne_change",
        args=(obj.pk,),
    )
    form = admin_app.get(url).forms["osiagniecie_artystyczne_form"]
    form["status"] = StatusOsiagniecia.ZWROCONE
    res = form.submit()
    assert res.status_code == 200
    assert "Napisz zgłaszającemu" in res.text

    form = res.forms["osiagniecie_artystyczne_form"]
    form["przyczyna_zwrotu"] = "Proszę dopisać rok upublicznienia."
    assert form.submit().status_code == 302
    obj.refresh_from_db()
    assert obj.status == StatusOsiagniecia.ZWROCONE
    assert len(mailoutbox) == 1
    assert "Proszę dopisać rok upublicznienia." in mailoutbox[0].body
    assert reverse("osiagniecia_artystyczne:edycja", args=(obj.pk,)) in (
        mailoutbox[0].body
    )


@pytest.mark.django_db
def test_admin_strony(admin_client, autor, zrob_osiagniecie):
    obj = zrob_osiagniecie(autor)
    for nazwa, args in (
        ("changelist", ()),
        ("add", ()),
        ("change", (obj.pk,)),
        ("history", (obj.pk,)),
    ):
        url = reverse(
            f"admin:osiagniecia_artystyczne_osiagniecie_artystyczne_{nazwa}",
            args=args,
        )
        assert admin_client.get(url).status_code == 200, nazwa
    url = reverse("admin:osiagniecia_artystyczne_osiagniecie_artystyczne_changelist")
    res = admin_client.get(url, {"q": 'tytul ~ "Krakow"'})
    assert res.status_code == 200
    for model in (
        "rodzaj_osiagniecia",
        "typ_osiagniecia",
        "zasieg_osiagniecia",
        "kraj",
    ):
        url = reverse(f"admin:osiagniecia_artystyczne_{model}_changelist")
        assert admin_client.get(url).status_code == 200, model


@pytest.mark.django_db
def test_autocomplete_rodzaju_zawezony_do_dyscypliny(admin_client, dyscyplina_filmowa):
    import json

    url = reverse("osiagniecia_artystyczne:rodzaj-autocomplete")
    res = admin_client.get(
        url, {"forward": json.dumps({"dyscyplina": str(dyscyplina_filmowa.pk)})}
    )
    teksty = [r["text"] for r in res.json()["results"]]
    assert teksty
    assert all(not t.startswith("1.1 autorstwo utworu muzycznego") for t in teksty)

    url = reverse("osiagniecia_artystyczne:typ-autocomplete")
    assert admin_client.get(url).json()["results"] == []


def _formset_edycji(prefiks, wiersze, poczatkowe):
    dane = _formset(prefiks, wiersze)
    dane[f"{prefiks}-INITIAL_FORMS"] = str(poczatkowe)
    return dane


@pytest.mark.django_db
def test_poprawa_zamiana_autorow_i_ponowne_dopisanie(
    client,
    uczelnia_ze_zglaszaniem,
    normal_django_user,
    slowniki,
    autor,
    autor_jan_kowalski,
):
    """Recenzja PR: zamiana autorów miejscami oraz usunięcie i ponowne
    dopisanie tego samego autora nie mogą kończyć się błędem 500
    (unikalność autora w rekordzie)."""
    from datetime import date

    obj = Osiagniecie_Artystyczne.objects.create(
        tytul="Spektakl",
        dyscyplina=slowniki[0],
        rodzaj=slowniki[1],
        rok_realizacji=2025,
        status=StatusOsiagniecia.ZWROCONE,
        przyczyna_zwrotu="Dopisz rok.",
        zglosil=normal_django_user,
    )
    a1 = obj.autorzy_set.create(
        autor=autor, kolejnosc=0, data_oswiadczenia=date(2025, 1, 2)
    )
    a2 = obj.autorzy_set.create(autor=autor_jan_kowalski, kolejnosc=1)
    url = reverse("osiagniecia_artystyczne:edycja", args=(obj.pk,))
    client.force_login(normal_django_user)

    def wyslij(autorzy_dane, poczatkowe):
        dane = _post(*slowniki, autorzy=[])
        for klucz in [k for k in dane if k.startswith("autorzy-")]:
            del dane[klucz]
        dane.update(_formset_edycji("autorzy", autorzy_dane, poczatkowe))
        res = client.post(url, dane)
        assert res.status_code == 302, res.content.decode()[:2000]

    # Zamiana miejscami.
    wyslij(
        [
            {"id": a1.pk, "autor": autor_jan_kowalski.pk, "typ_autora": "EMPLOYEE"},
            {"id": a2.pk, "autor": autor.pk, "typ_autora": "EMPLOYEE"},
        ],
        2,
    )
    obj.refresh_from_db()
    assert [a.autor for a in obj.autorzy_dla_opisu()] == [autor_jan_kowalski, autor]
    assert obj.status == StatusOsiagniecia.ZGLOSZONE
    assert obj.przyczyna_zwrotu == ""

    # Usunięcie autora i dopisanie go od nowa (inny typ autora).
    a1, a2 = obj.autorzy_dla_opisu()
    wyslij(
        [
            {"id": a1.pk, "autor": a1.autor_id, "typ_autora": "EMPLOYEE"},
            {
                "id": a2.pk,
                "autor": a2.autor_id,
                "typ_autora": "EMPLOYEE",
                "DELETE": "on",
            },
            {"autor": autor.pk, "typ_autora": "PHD_STUDENT"},
        ],
        2,
    )
    wiersze = list(obj.autorzy_dla_opisu())
    assert [(w.autor, w.typ_autora, w.kolejnosc) for w in wiersze] == [
        (autor_jan_kowalski, "EMPLOYEE", 0),
        (autor, "PHD_STUDENT", 1),
    ]


@pytest.mark.django_db
def test_akcje_admina_wymagaja_uprawnienia_zmiany(
    client, autor, zrob_osiagniecie, django_user_model
):
    from django.contrib.auth.models import Permission

    obj = zrob_osiagniecie(autor, status=StatusOsiagniecia.ZGLOSZONE)
    ogladajacy = django_user_model.objects.create(username="podglad", is_staff=True)
    ogladajacy.user_permissions.add(
        Permission.objects.get(codename="view_osiagniecie_artystyczne")
    )
    client.force_login(ogladajacy)
    url = reverse("admin:osiagniecia_artystyczne_osiagniecie_artystyczne_changelist")
    client.post(url, {"action": "zaakceptuj", "_selected_action": [obj.pk]})
    obj.refresh_from_db()
    assert obj.status == StatusOsiagniecia.ZGLOSZONE


@pytest.mark.django_db
def test_akceptacja_masowa_w_historii(admin_client, autor, zrob_osiagniecie):
    from reversion.models import Version

    obj = zrob_osiagniecie(autor, status=StatusOsiagniecia.ZGLOSZONE)
    url = reverse("admin:osiagniecia_artystyczne_osiagniecie_artystyczne_changelist")
    admin_client.post(url, {"action": "zaakceptuj", "_selected_action": [obj.pk]})
    wersja = Version.objects.get_for_object(obj).first()
    assert wersja.field_dict["status"] == StatusOsiagniecia.ZAAKCEPTOWANE


@pytest.mark.django_db
def test_admin_edycja_z_nieaktualnym_zasiegiem(
    admin_app, autor, zrob_osiagniecie, zasieg_miedzynarodowy
):
    obj = zrob_osiagniecie(autor, zasieg=zasieg_miedzynarodowy)
    zasieg_miedzynarodowy.aktualny = False
    zasieg_miedzynarodowy.save()
    url = reverse(
        "admin:osiagniecia_artystyczne_osiagniecie_artystyczne_change",
        args=(obj.pk,),
    )
    form = admin_app.get(url).forms["osiagniecie_artystyczne_form"]
    assert form.submit().status_code == 302


@pytest.mark.django_db
def test_autor_dopisany_w_miedzyczasie_to_blad_formularza(
    client, uczelnia_ze_zglaszaniem, normal_django_user, slowniki, autor
):
    """Formularz otwarty, zanim ktoś inny dopisał tego samego autora — błąd
    formularza, a nie 500 z constraintu (rekord, autor)."""
    obj = Osiagniecie_Artystyczne.objects.create(
        tytul="Spektakl",
        dyscyplina=slowniki[0],
        rodzaj=slowniki[1],
        rok_realizacji=2025,
        status=StatusOsiagniecia.ZWROCONE,
        zglosil=normal_django_user,
    )
    obj.autorzy_set.create(autor=autor, kolejnosc=0)
    client.force_login(normal_django_user)

    dane = _post(*slowniki, autorzy=[])
    for klucz in [k for k in dane if k.startswith("autorzy-")]:
        del dane[klucz]
    dane.update(
        _formset_edycji("autorzy", [{"autor": autor.pk, "typ_autora": "EMPLOYEE"}], 0)
    )
    res = client.post(reverse("osiagniecia_artystyczne:edycja", args=(obj.pk,)), dane)

    assert res.status_code == 200
    assert res.context["formsety"][0]["formset"].non_form_errors()
    assert obj.autorzy_set.count() == 1
