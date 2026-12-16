"""Ręczny link pracy do repozytorium DSpace w formularzu rekordu, adres
repozytorium wpisywany w formularzu wyszukiwania odpowiedników i opisy
automatu w adminie. Bez sieci — zapytania do DSpace są atrapami."""

from unittest import mock

import pytest
import requests
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker

from dspace_api.links import rozpoznaj_link_do_repozytorium
from dspace_api.wyszukiwanie import normalizuj_adres_api_dspace, sprawdz_api_dspace

UUID = "0f8a2b3c-1111-2222-3333-444455556666"
API = "https://repozytorium.example.org/server/api"


@pytest.fixture
def fernet_key(settings):
    from cryptography.fernet import Fernet

    settings.DSPACE_CREDENTIALS_KEY = Fernet.generate_key().decode()


# --- Rozpoznawanie wklejonego linku ------------------------------------------


@pytest.mark.parametrize(
    "tekst,handle,uuid,url",
    [
        ("11315/31255", "11315/31255", None, ""),
        (" 20.500.12345/678 ", "20.500.12345/678", None, ""),
        (
            "https://hdl.handle.net/11315/31255",
            "11315/31255",
            None,
            "https://hdl.handle.net/11315/31255",
        ),
        (
            "https://repo.pl/handle/11315/31255/",
            "11315/31255",
            None,
            "https://repo.pl/handle/11315/31255/",
        ),
        (f"https://repo.pl/items/{UUID}", "", UUID, f"https://repo.pl/items/{UUID}"),
        (
            f"https://repo.pl/entities/publication/{UUID.upper()}",
            "",
            UUID,
            f"https://repo.pl/entities/publication/{UUID.upper()}",
        ),
        (
            "https://inne.example.org/praca/1",
            "",
            None,
            "https://inne.example.org/praca/1",
        ),
    ],
)
def test_rozpoznaj_link_do_repozytorium(tekst, handle, uuid, url):
    link = rozpoznaj_link_do_repozytorium(tekst)
    assert (link.handle, link.dspace_uuid, link.url) == (handle, uuid, url)


@pytest.mark.parametrize(
    "tekst", ["javascript:alert(1)", "ftp://repo.pl/x", "jakiś tekst", "https://"]
)
def test_rozpoznaj_link_odrzuca_niepoprawne(tekst):
    with pytest.raises(ValidationError):
        rozpoznaj_link_do_repozytorium(tekst)


# --- Normalizacja adresu repozytorium ----------------------------------------


@pytest.mark.parametrize(
    "adres,api",
    [
        ("https://repozytorium.example.org", API),
        ("https://repozytorium.example.org/", API),
        ("repozytorium.example.org", API),
        (API, API),
        (API + "/", API),
        (API + "/core/items", API),
        ("https://repozytorium.example.org/server", API),
        ("https://repozytorium.example.org/home", API),
        (f"https://repozytorium.example.org/items/{UUID}", API),
        ("https://repozytorium.example.org/handle/1/2?x=1", API),
        ("https://uczelnia.pl/repo/items/1", "https://uczelnia.pl/repo/server/api"),
        ("", ""),
    ],
)
def test_normalizuj_adres_api_dspace(adres, api):
    assert normalizuj_adres_api_dspace(adres) == api


def _sesja(odpowiedz=None, wyjatek=None):
    sesja = mock.Mock()
    if wyjatek is not None:
        sesja.get.side_effect = wyjatek
    else:
        res = mock.Mock()
        res.raise_for_status.return_value = None
        res.json.return_value = odpowiedz
        sesja.get.return_value = res
    return sesja


def test_sprawdz_api_dspace_ok():
    sesja = _sesja({"dspaceServer": "https://repozytorium.example.org/server"})
    assert sprawdz_api_dspace(API, session=sesja)["dspaceServer"]
    assert sesja.get.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize(
    "sesja",
    [
        _sesja({"cos": "innego"}),
        _sesja(wyjatek=requests.ConnectionError("brak")),
        _sesja(wyjatek=ValueError("to nie JSON")),
    ],
)
def test_sprawdz_api_dspace_blad(sesja):
    with pytest.raises(ValidationError):
        sprawdz_api_dspace(API, session=sesja)


# --- Ręczny link w formularzu rekordu ----------------------------------------


def _pole(uczelnia):
    return f"dspace_link_{uczelnia.pk}"


def _formularz(app, obj):
    nazwa = obj._meta.model_name
    page = app.get(reverse(f"admin:bpp_{nazwa}_change", args=(obj.pk,)))
    return page, page.forms[f"{nazwa}_form"]


@pytest.mark.django_db
@pytest.mark.parametrize("rekord", ["wydawnictwo_ciagle", "wydawnictwo_zwarte"])
def test_formularz_rekordu_ma_sekcje_z_polem_uczelni_bez_linku_do_automatu(
    rekord, request, uczelnia, admin_app
):
    obj = request.getfixturevalue(rekord)
    page, form = _formularz(admin_app, obj)

    assert form[_pole(uczelnia)].value == ""
    assert "Repozytorium DSpace" in page.text
    assert str(uczelnia) in page.text
    assert "Zobacz w repozytorium" not in page.text
    # Wyszukiwanie dla wszystkich prac jest na zakładce DSpace uczelni.
    assert "Znajdź automatycznie" not in page.text
    assert reverse("admin:dspace_api_dopasowanie_dspace_add") not in page.text


@pytest.mark.django_db
@pytest.mark.parametrize("model", ["Patent", "Praca_Doktorska", "Praca_Habilitacyjna"])
def test_pozostale_rekordy_maja_pole_linku(model, uczelnia, admin_client):
    rec = baker.make(f"bpp.{model}", tytul_oryginalny="Praca")
    res = admin_client.get(reverse(f"admin:bpp_{model.lower()}_change", args=[rec.pk]))
    assert res.status_code == 200
    assert f'name="{_pole(uczelnia)}"' in res.content.decode()


@pytest.mark.django_db
def test_formularz_dodawania_bez_sekcji(uczelnia, admin_client):
    res = admin_client.get(reverse("admin:bpp_patent_add"))
    assert res.status_code == 200
    assert "dspace_link_" not in res.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("rekord", ["wydawnictwo_ciagle", "wydawnictwo_zwarte"])
def test_reczny_link_tworzy_i_usuwa_odpowiednik(rekord, request, uczelnia, admin_app):
    from dspace_api.links import public_links_for_rec
    from dspace_api.models import SPOSOB_DOPASOWANIA, Odpowiednik_DSpace

    obj = request.getfixturevalue(rekord)
    url = f"https://repozytorium.example.org/items/{UUID}"

    _, form = _formularz(admin_app, obj)
    form[_pole(uczelnia)] = url
    res = form.submit()
    assert res.status_code == 302, res.text[:2000]

    odp = Odpowiednik_DSpace.objects.get()
    assert odp.uczelnia == uczelnia
    assert odp.sposob == SPOSOB_DOPASOWANIA.RECZNIE
    assert odp.url == url
    assert str(odp.dspace_uuid) == UUID
    assert public_links_for_rec(obj) == [(uczelnia, url)]

    # Formularz pokazuje zapisany link; zapis bez zmian go nie rusza.
    page, form = _formularz(admin_app, obj)
    assert form[_pole(uczelnia)].value == url
    assert "Wpisany ręcznie" in page.text
    assert "Otwórz w repozytorium" in page.text
    assert form.submit().status_code == 302
    assert Odpowiednik_DSpace.objects.count() == 1

    # Puste pole usuwa odpowiednik.
    _, form = _formularz(admin_app, obj)
    form[_pole(uczelnia)] = ""
    res = form.submit()
    assert res.status_code == 302, res.text[:2000]
    assert not Odpowiednik_DSpace.objects.exists()


@pytest.mark.django_db
def test_reczny_link_nadpisuje_automatyczny_odpowiednik(
    wydawnictwo_ciagle, uczelnia, admin_app
):
    from dspace_api.models import SPOSOB_DOPASOWANIA, Odpowiednik_DSpace

    Odpowiednik_DSpace.objects.create(
        rekord=wydawnictwo_ciagle,
        uczelnia=uczelnia,
        handle="1/1",
        sposob=SPOSOB_DOPASOWANIA.DOI,
    )
    _, form = _formularz(admin_app, wydawnictwo_ciagle)
    form[_pole(uczelnia)] = "https://hdl.handle.net/11315/31255"
    assert form.submit().status_code == 302

    odp = Odpowiednik_DSpace.objects.get()
    assert odp.handle == "11315/31255"
    assert odp.sposob == SPOSOB_DOPASOWANIA.RECZNIE


@pytest.mark.django_db
def test_sam_handle_bez_adresu_repozytorium_odrzucony(
    wydawnictwo_ciagle, uczelnia, admin_app
):
    from dspace_api.models import Odpowiednik_DSpace

    assert not uczelnia.dspace_api_endpoint
    _, form = _formularz(admin_app, wydawnictwo_ciagle)
    form[_pole(uczelnia)] = "11315/31255"
    res = form.submit()
    assert res.status_code == 200
    assert "Z samego handle nie da się zbudować linku" in res.text
    assert not Odpowiednik_DSpace.objects.exists()


@pytest.mark.django_db
def test_sam_handle_z_adresem_repozytorium(
    wydawnictwo_ciagle, uczelnia, admin_app, fernet_key
):
    from dspace_api.links import public_links_for_rec
    from dspace_api.models import Odpowiednik_DSpace

    uczelnia.dspace_api_endpoint = API
    uczelnia.save()
    _, form = _formularz(admin_app, wydawnictwo_ciagle)
    form[_pole(uczelnia)] = "11315/31255"
    assert form.submit().status_code == 302
    assert Odpowiednik_DSpace.objects.get().handle == "11315/31255"
    assert public_links_for_rec(wydawnictwo_ciagle) == [
        (uczelnia, "https://repozytorium.example.org/handle/11315/31255")
    ]


@pytest.mark.django_db
def test_niepoprawny_link_odrzucony(wydawnictwo_ciagle, uczelnia, admin_app):
    _, form = _formularz(admin_app, wydawnictwo_ciagle)
    form[_pole(uczelnia)] = "javascript:alert(1)"
    res = form.submit()
    assert res.status_code == 200
    assert "Wklej pełny adres pracy w repozytorium" in res.text


@pytest.mark.django_db
def test_tylko_podglad_bez_pola_recznego(uczelnia, client, django_user_model):
    rec = baker.make("bpp.Patent", tytul_oryginalny="Wynalazek")
    user = django_user_model.objects.create_user(
        username="podglad", password="x", is_staff=True
    )
    user.user_permissions.add(
        Permission.objects.get(
            codename="view_patent",
            content_type=ContentType.objects.get_for_model(rec),
        )
    )
    client.force_login(user)
    res = client.get(reverse("admin:bpp_patent_change", args=[rec.pk]))
    assert res.status_code == 200
    assert "dspace_link_" not in res.content.decode()


def _wyslij(rec, uczelnia, handle="11089/777"):
    from dspace_api.models import SentToDSpace

    SentToDSpace.objects.create_or_update_before_upload(rec, uczelnia, {"x": 1})
    SentToDSpace.objects.mark_as_successful(rec, uczelnia, dspace_handle=handle)


@pytest.mark.django_db
def test_praca_wyslana_z_bpp_jeden_wiersz_z_linkiem_bez_pustego_pola(
    wydawnictwo_ciagle, uczelnia, admin_app, fernet_key
):
    from dspace_api.links import public_links_for_rec

    uczelnia.dspace_api_endpoint = API
    uczelnia.save()
    _wyslij(wydawnictwo_ciagle, uczelnia)
    url = "https://repozytorium.example.org/handle/11089/777"

    page, form = _formularz(admin_app, wydawnictwo_ciagle)
    assert _pole(uczelnia) not in form.fields
    assert page.text.count(f'href="{url}"') == 1
    assert "wysłano z BPP" in page.text
    assert "Zobacz w repozytorium" not in page.text
    # Ten sam link co na stronie pracy.
    assert public_links_for_rec(wydawnictwo_ciagle) == [(uczelnia, url)]
    assert form.submit().status_code == 302


@pytest.mark.django_db
def test_wysylka_ma_pierwszenstwo_przed_odpowiednikiem(
    wydawnictwo_ciagle, uczelnia, admin_app, fernet_key
):
    from dspace_api.models import Odpowiednik_DSpace

    uczelnia.dspace_api_endpoint = API
    uczelnia.save()
    _wyslij(wydawnictwo_ciagle, uczelnia)
    Odpowiednik_DSpace.objects.create(
        rekord=wydawnictwo_ciagle,
        uczelnia=uczelnia,
        url="https://inne.example.org/praca/1",
    )
    page, form = _formularz(admin_app, wydawnictwo_ciagle)
    assert _pole(uczelnia) not in form.fields
    assert "https://repozytorium.example.org/handle/11089/777" in page.text
    assert "https://inne.example.org/praca/1" not in page.text
    assert "ma pierwszeństwo" in page.text


@pytest.mark.django_db
def test_odpowiednik_znaleziony_automatycznie_mozna_zmienic_i_usunac(
    wydawnictwo_ciagle, uczelnia, admin_app
):
    from dspace_api.models import SPOSOB_DOPASOWANIA, Odpowiednik_DSpace

    url = f"https://repozytorium.example.org/items/{UUID}"
    Odpowiednik_DSpace.objects.create(
        rekord=wydawnictwo_ciagle,
        uczelnia=uczelnia,
        url=url,
        sposob=SPOSOB_DOPASOWANIA.DOI,
    )
    page, form = _formularz(admin_app, wydawnictwo_ciagle)
    assert form[_pole(uczelnia)].value == url
    assert "Znaleziony automatycznie: zgodny DOI" in page.text

    nowy = "https://repozytorium.example.org/handle/11315/1"
    form[_pole(uczelnia)] = nowy
    assert form.submit().status_code == 302
    assert Odpowiednik_DSpace.objects.get().url == nowy

    _, form = _formularz(admin_app, wydawnictwo_ciagle)
    form[_pole(uczelnia)] = ""
    assert form.submit().status_code == 302
    assert not Odpowiednik_DSpace.objects.exists()


@pytest.mark.django_db
def test_link_innej_uczelni_tylko_do_odczytu(wydawnictwo_ciagle, uczelnia, admin_app):
    from dspace_api.models import Odpowiednik_DSpace

    inna = baker.make("bpp.Uczelnia", nazwa="Inna uczelnia", skrot="IU")
    Odpowiednik_DSpace.objects.create(
        rekord=wydawnictwo_ciagle, uczelnia=inna, url="https://inne.example.org/1"
    )
    page, form = _formularz(admin_app, wydawnictwo_ciagle)
    assert form[_pole(uczelnia)].value == ""
    assert _pole(inna) not in form.fields
    assert "Inna uczelnia" in page.text
    assert 'href="https://inne.example.org/1"' in page.text
    assert form.submit().status_code == 302
    assert Odpowiednik_DSpace.objects.get().uczelnia == inna


@pytest.mark.django_db
def test_tylko_podglad_widzi_link(uczelnia, client, django_user_model):
    from dspace_api.models import Odpowiednik_DSpace

    rec = baker.make("bpp.Patent", tytul_oryginalny="Wynalazek")
    Odpowiednik_DSpace.objects.create(
        rekord=rec, uczelnia=uczelnia, url="https://repo.example.org/items/1"
    )
    user = django_user_model.objects.create_user(
        username="podglad", password="x", is_staff=True
    )
    user.user_permissions.add(
        Permission.objects.get(
            codename="view_patent",
            content_type=ContentType.objects.get_for_model(rec),
        )
    )
    client.force_login(user)
    res = client.get(reverse("admin:bpp_patent_change", args=[rec.pk]))
    tresc = res.content.decode()
    assert res.status_code == 200
    assert 'name="dspace_link_' not in tresc
    assert 'href="https://repo.example.org/items/1"' in tresc


# --- Przycisk wyszukiwania na zakładce DSpace uczelni -------------------------


@pytest.mark.django_db
def test_uczelnia_przycisk_znajdz_linki_gdy_jest_adres_api(
    uczelnia, admin_client, fernet_key
):
    uczelnia.dspace_api_endpoint = API
    uczelnia.save()
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert "Znajdź linki do prac w repozytorium" in tresc
    assert f"{reverse(ADD)}?uczelnia={uczelnia.pk}" in tresc


@pytest.mark.django_db
def test_uczelnia_bez_adresu_api_informacja_zamiast_przycisku(uczelnia, admin_client):
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert "Znajdź linki do prac w repozytorium" not in tresc
    assert "najpierw podaj adres API DSpace" in tresc


# --- Adres repozytorium w formularzu wyszukiwania -----------------------------


def _uczelnia(endpoint="", haslo=""):
    u = baker.make("bpp.Uczelnia")
    u.dspace_api_endpoint = endpoint
    u.dspace_api_password = haslo
    u.save()
    return u


@pytest.fixture
def redaktor(client, django_user_model):
    """Staff bez superusera, z prawami do wyszukiwania odpowiedników."""
    user = django_user_model.objects.create_user(
        username="redaktor_dspace", password="x", is_staff=True
    )
    from dspace_api.models import Dopasowanie_DSpace

    user.user_permissions.add(
        *Permission.objects.filter(
            content_type=ContentType.objects.get_for_model(Dopasowanie_DSpace)
        )
    )
    client.force_login(user)
    return client


ADD = "admin:dspace_api_dopasowanie_dspace_add"


def _post(c, uczelnia, adres):
    with (
        mock.patch("dspace_api.admin.waliduj_url_integracji") as waliduj,
        mock.patch(
            "dspace_api.admin.sprawdz_api_dspace", return_value={"dspaceServer": "x"}
        ) as sprawdz,
        mock.patch("dspace_api.admin.wyszukaj_odpowiedniki_w_dspace.delay"),
    ):
        res = c.post(
            reverse(ADD), {"uczelnia": uczelnia.pk, "adres_repozytorium": adres}
        )
    return res, waliduj, sprawdz


@pytest.mark.django_db
def test_formularz_wyszukiwania_ma_pole_adresu_z_wartoscia_uczelni(
    admin_client, fernet_key
):
    u = _uczelnia(API)
    res = admin_client.get(reverse(ADD) + f"?uczelnia={u.pk}")
    tresc = res.content.decode()
    assert "Adres repozytorium DSpace" in tresc
    assert f'value="{API}"' in tresc
    assert "tylko czytane" in tresc


@pytest.mark.django_db
def test_adres_strony_normalizowany_i_zapisany_w_uczelni(admin_client, fernet_key):
    from dspace_api.models import Dopasowanie_DSpace

    u = _uczelnia()
    res, waliduj, sprawdz = _post(admin_client, u, "https://repozytorium.example.org")
    assert res.status_code == 302, res.content.decode()[:2000]
    waliduj.assert_called_once_with(API)
    sprawdz.assert_called_once_with(API, adres_ip="")
    u.refresh_from_db()
    assert u.dspace_api_endpoint == API
    assert Dopasowanie_DSpace.objects.get().uczelnia == u


@pytest.mark.django_db
def test_niezmieniony_adres_nie_jest_sprawdzany(admin_client, fernet_key):
    u = _uczelnia(API)
    res, waliduj, sprawdz = _post(admin_client, u, "https://repozytorium.example.org")
    assert res.status_code == 302
    waliduj.assert_not_called()
    sprawdz.assert_not_called()


@pytest.mark.django_db
def test_brak_adresu_komunikat_mowi_co_zrobic(admin_client, fernet_key):
    from dspace_api.models import Dopasowanie_DSpace

    u = _uczelnia()
    res, _w, _s = _post(admin_client, u, "")
    assert res.status_code == 200
    assert "Wpisz adres repozytorium DSpace uczelni w tym polu" in (
        res.content.decode()
    )
    assert not Dopasowanie_DSpace.objects.exists()


@pytest.mark.django_db
def test_adres_niebedacy_api_dspace_odrzucony(admin_client, fernet_key):
    u = _uczelnia()
    with (
        mock.patch("dspace_api.admin.waliduj_url_integracji"),
        mock.patch(
            "dspace_api.admin.sprawdz_api_dspace",
            side_effect=ValidationError("Pod adresem nie odpowiada API"),
        ),
    ):
        res = admin_client.post(
            reverse(ADD), {"uczelnia": u.pk, "adres_repozytorium": "https://x.pl"}
        )
    assert res.status_code == 200
    assert "Pod adresem nie odpowiada API" in res.content.decode()
    u.refresh_from_db()
    assert u.dspace_api_endpoint == ""


@pytest.mark.django_db
def test_adres_wewnetrzny_odrzucony_przez_walidacje_ssrf(admin_client, fernet_key):
    u = _uczelnia()
    with mock.patch("dspace_api.admin.sprawdz_api_dspace") as sprawdz:
        res = admin_client.post(
            reverse(ADD), {"uczelnia": u.pk, "adres_repozytorium": "https://10.0.0.5"}
        )
    assert res.status_code == 200
    sprawdz.assert_not_called()
    u.refresh_from_db()
    assert u.dspace_api_endpoint == ""


@pytest.mark.django_db
def test_redaktor_ustawia_adres_gdy_brak_hasla(redaktor, fernet_key):
    u = _uczelnia("https://stary.example.org/server/api")
    res, _w, _s = _post(redaktor, u, "https://repozytorium.example.org")
    assert res.status_code == 302, res.content.decode()[:2000]
    u.refresh_from_db()
    assert u.dspace_api_endpoint == API


@pytest.mark.django_db
def test_redaktor_nie_zmieni_adresu_gdy_uczelnia_ma_haslo(redaktor, fernet_key):
    from dspace_api.models import Dopasowanie_DSpace

    stary = "https://stary.example.org/server/api"
    u = _uczelnia(stary, haslo="taj" + "ne")

    res = redaktor.get(reverse(ADD) + f"?uczelnia={u.pk}")
    tresc = res.content.decode()
    assert "Adresu nie można tu zmienić" in tresc

    # Pole jest tylko do odczytu: wysłana wartość jest ignorowana, wyszukiwanie
    # rusza na adresie zapisanym w uczelni.
    res, waliduj, _s = _post(redaktor, u, "https://zly.example.org")
    assert res.status_code == 302, res.content.decode()[:2000]
    waliduj.assert_not_called()
    u.refresh_from_db()
    assert u.dspace_api_endpoint == stary
    assert Dopasowanie_DSpace.objects.count() == 1


@pytest.mark.django_db
def test_redaktor_ustawia_adres_gdy_pusty_mimo_hasla(redaktor, fernet_key):
    u = _uczelnia("", haslo="taj" + "ne")
    res, _w, _s = _post(redaktor, u, "https://repozytorium.example.org")
    assert res.status_code == 302, res.content.decode()[:2000]
    u.refresh_from_db()
    assert u.dspace_api_endpoint == API


@pytest.mark.django_db
def test_formularz_odrzuca_zmiane_adresu_gdy_zablokowany_a_pole_aktywne(fernet_key):
    """Druga uczelnia wybrana w formularzu: pole nie zostało wyłączone
    (uczelnia początkowa bez hasła), ale wybrana ma hasło — zmiana adresu
    odrzucona w ``clean``."""
    from types import SimpleNamespace

    from dspace_api.admin import Dopasowanie_DSpaceForm

    bez_hasla = _uczelnia()
    z_haslem = _uczelnia("https://stary.example.org/server/api", haslo="taj" + "ne")
    user = SimpleNamespace(is_superuser=False)
    Form = type(
        "F",
        (Dopasowanie_DSpaceForm,),
        {"request_user": user, "uczelnia_poczatkowa": bez_hasla},
    )
    form = Form(
        data={"uczelnia": z_haslem.pk, "adres_repozytorium": "https://zly.example.org"}
    )
    assert not form.is_valid()
    assert "Nie możesz zmienić adresu" in str(form.errors["adres_repozytorium"])


# --- Opisy automatu ----------------------------------------------------------


@pytest.mark.django_db
def test_lista_wyszukiwan_ma_opis_automatu(admin_client):
    res = admin_client.get(reverse("admin:dspace_api_dopasowanie_dspace_changelist"))
    tresc = res.content.decode()
    assert res.status_code == 200
    assert "najpierw po DOI, potem po tytule i roku" in tresc
    assert "dopiero po zatwierdzeniu" in tresc


@pytest.mark.django_db
def test_uczelnia_fieldset_dspace_przemianowany(uczelnia, admin_client):
    from bpp.admin.uczelnia import FIELDSETY_INTEGRACJI, UczelniaAdmin

    nazwa = "Repozytorium DSpace (eksport i linki)"
    assert nazwa in FIELDSETY_INTEGRACJI
    assert nazwa in [fs[0] for fs in UczelniaAdmin.fieldsets]
    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk]))
    tresc = res.content.decode()
    assert nazwa in tresc
    assert "/admin/dspace_api/dopasowanie_dspace/add/" in tresc
