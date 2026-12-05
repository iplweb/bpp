"""``/api/v1/redakcja/`` — podgląd → zapis z tokenem, historia, przywracanie.

Spec: docs/deweloper/spec-redakcja-przez-api-i-mcp.md
"""

import base64
from datetime import timedelta

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group, Permission
from django.utils import timezone
from model_bakery import baker
from oauth2_provider.models import get_access_token_model, get_application_model
from reversion.models import Version

from bpp import const
from bpp.models import Autor, Element_Repozytorium, Wydawnictwo_Ciagle

URL = "/api/v1/redakcja/"
URL_CIAGLE = f"{URL}wydawnictwo_ciagle/"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


@pytest.fixture
def redakcja_wlaczona(uczelnia, obca_jednostka):
    uczelnia.api_v1_redakcja = True
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    return uczelnia


@pytest.fixture
def dane_pracy(standard_data, zrodlo):
    from bpp.models import Charakter_Formalny, Jezyk, Typ_KBN

    return {
        "tytul_oryginalny": "Wpływ kawy na redaktorów bibliografii",
        "rok": 2025,
        "zrodlo": zrodlo.pk,
        "charakter_formalny": Charakter_Formalny.objects.get(skrot="AC").pk,
        "jezyk": Jezyk.objects.get(skrot="pol.").pk,
        "typ_kbn": Typ_KBN.objects.first().pk,
        "tom": "12",
        "strony": "1-10",
        "slowa_kluczowe": ["kawa", "bibliografia"],
    }


@pytest.fixture
def kowalski(autor_jan_kowalski, jednostka):
    jednostka.dodaj_autora(autor_jan_kowalski)
    return autor_jan_kowalski


def _post(client, url, dane):
    return client.post(url, dane, content_type="application/json")


def _podglad_i_zapis(client, url, dane):
    podglad = _post(client, url, dane)
    assert podglad.status_code == 200, podglad.content
    assert podglad.json()["mozna_zatwierdzic"], podglad.json()
    zapis = _post(
        client, url, {**dane, "zatwierdz": True, "token": podglad.json()["token"]}
    )
    return podglad.json(), zapis


@pytest.mark.django_db
def test_redakcja_domyslnie_wylaczona(admin_client, uczelnia):
    res = admin_client.get(URL)
    assert res.status_code == 404
    assert res.json()["powod"] == "grupa_wylaczona"


@pytest.mark.django_db
def test_anonim_nie_redaguje(client, redakcja_wlaczona):
    assert client.get(URL).status_code in (401, 403)


@pytest.mark.django_db
def test_zwykly_uzytkownik_nie_redaguje(client, redakcja_wlaczona, django_user_model):
    client.force_login(baker.make(django_user_model))
    assert client.get(URL).status_code == 403


@pytest.mark.django_db
def test_pola(admin_client, redakcja_wlaczona, standard_data):
    res = admin_client.get(f"{URL}pola/wydawnictwo_ciagle/")
    assert res.status_code == 200
    pola = {p["pole"]: p for p in res.json()["pola"]}
    assert pola["tytul_oryginalny"]["wymagane"]
    assert "wartosci" in pola["charakter_formalny"]
    assert "slowa_kluczowe" in pola
    for wyliczane in ("opis_bibliograficzny_cache", "search_index", "pbn_uid"):
        assert wyliczane not in pola


@pytest.mark.django_db
def test_utworz_podglad_nic_nie_zapisuje_a_zapis_tworzy(
    admin_client, redakcja_wlaczona, dane_pracy, kowalski
):
    tresc = {
        "dane": dane_pracy,
        "autorzy": [{"nazwisko": "Kowalski", "imiona": "Jan"}],
    }
    podglad, zapis = _podglad_i_zapis(admin_client, URL_CIAGLE, tresc)

    assert podglad["podglad"] is True
    assert podglad["autorzy"][0]["autor"]["id"] == kowalski.pk
    assert "Wpływ kawy" in podglad["opis_bibliograficzny"]

    assert zapis.status_code == 201, zapis.content
    wynik = zapis.json()
    assert wynik["zapisano"] is True
    rekord = Wydawnictwo_Ciagle.objects.get(pk=wynik["id"])
    assert Wydawnictwo_Ciagle.objects.count() == 1
    assert rekord.tom == "12"
    assert sorted(rekord.slowa_kluczowe.names()) == ["bibliografia", "kawa"]
    assert rekord.autorzy_set.get().afiliuje is True

    wersja = Version.objects.get_for_object(rekord).get()
    assert wersja.revision.zrodlo_zmiany.zrodlo == "api"
    assert LogEntry.objects.filter(object_id=str(rekord.pk)).exists()


@pytest.mark.django_db
def test_zapis_bez_tokenu_albo_ze_zmieniona_trescia_odrzucony(
    admin_client, redakcja_wlaczona, dane_pracy
):
    tresc = {"dane": dane_pracy}
    res = _post(admin_client, URL_CIAGLE, {**tresc, "zatwierdz": True})
    assert res.status_code == 400
    assert "Brak tokenu" in res.json()["bledy"][0]

    token = _post(admin_client, URL_CIAGLE, tresc).json()["token"]
    zmieniona = {"dane": {**dane_pracy, "tom": "13"}}
    res = _post(
        admin_client, URL_CIAGLE, {**zmieniona, "zatwierdz": True, "token": token}
    )
    assert res.status_code == 400
    assert "różni się" in res.json()["bledy"][0]
    assert not Wydawnictwo_Ciagle.objects.exists()


@pytest.mark.django_db
def test_nieznany_autor_blokuje_a_utworz_autora_dodaje(
    admin_client, redakcja_wlaczona, dane_pracy
):
    autor = {"nazwisko": "Zupełnienowy", "imiona": "Ktoś"}
    res = _post(admin_client, URL_CIAGLE, {"dane": dane_pracy, "autorzy": [autor]})
    assert res.status_code == 200
    assert res.json()["mozna_zatwierdzic"] is False
    assert "nie ma takiego autora" in res.json()["bledy"][0]
    assert "token" not in res.json()

    tresc = {"dane": dane_pracy, "autorzy": [{**autor, "utworz_autora": True}]}
    podglad, zapis = _podglad_i_zapis(admin_client, URL_CIAGLE, tresc)
    assert any("nowi autorzy" in o for o in podglad["ostrzezenia"])
    assert zapis.status_code == 201
    nowy = Autor.objects.get(nazwisko="Zupełnienowy")
    rekord = Wydawnictwo_Ciagle.objects.get()
    wiersz = rekord.autorzy_set.get()
    assert wiersz.autor == nowy
    assert wiersz.jednostka == redakcja_wlaczona.obca_jednostka
    assert wiersz.afiliuje is False


@pytest.mark.django_db
def test_niejednoznaczny_autor_zwraca_kandydatow(
    admin_client, redakcja_wlaczona, dane_pracy, jednostka, tytuly
):
    for _ in range(2):
        jednostka.dodaj_autora(baker.make(Autor, nazwisko="Nowak", imiona="Anna"))
    res = _post(
        admin_client,
        URL_CIAGLE,
        {"dane": dane_pracy, "autorzy": [{"nazwisko": "Nowak", "imiona": "Anna"}]},
    )
    wynik = res.json()
    assert wynik["mozna_zatwierdzic"] is False
    assert len(wynik["kandydaci_autorow"]["autor 1"]) == 2


@pytest.mark.django_db
def test_zmien_historia_i_przywroc(
    admin_client, redakcja_wlaczona, dane_pracy, kowalski, autor_jan_nowak, jednostka
):
    jednostka.dodaj_autora(autor_jan_nowak)
    tresc = {
        "dane": dane_pracy,
        "autorzy": [{"autor": kowalski.pk}, {"autor": autor_jan_nowak.pk}],
    }
    _, zapis = _podglad_i_zapis(admin_client, URL_CIAGLE, tresc)
    pk = zapis.json()["id"]
    wiersze = zapis.json()["autorzy"]

    url_zmien = f"{URL_CIAGLE}{pk}/zmien/"
    zmiana = {
        "zmiany": {"tom": "99"},
        "autorzy": [{"id_autorstwa": wiersze[1]["id_autorstwa"]}],
    }
    podglad = _post(admin_client, url_zmien, zmiana).json()
    assert {"pole": "tom", "etykieta": "tom", "bylo": "12", "bedzie": "99"} in (
        podglad["zmiany"]
    )
    assert any(z.startswith("usunięty") for z in podglad["zmiany_autorow"])
    assert Wydawnictwo_Ciagle.objects.get(pk=pk).tom == "12"  # podgląd wycofany
    assert Wydawnictwo_Ciagle.objects.get(pk=pk).autorzy_set.count() == 2

    zapis = _post(
        admin_client,
        url_zmien,
        {**zmiana, "zatwierdz": True, "token": podglad["token"]},
    )
    assert zapis.status_code == 200, zapis.content
    rekord = Wydawnictwo_Ciagle.objects.get(pk=pk)
    assert rekord.tom == "99"
    assert list(rekord.autorzy_set.values_list("autor", flat=True)) == [
        autor_jan_nowak.pk
    ]

    historia = admin_client.get(f"{URL_CIAGLE}{pk}/historia/").json()["wersje"]
    assert len(historia) == 2
    assert historia[0]["aktualna"] and historia[0]["zrodlo"] == "API / MCP"
    pierwsza = historia[1]["wersja"]

    url_przywroc = f"{URL_CIAGLE}{pk}/przywroc/"
    podglad, zapis = _podglad_i_zapis(admin_client, url_przywroc, {"wersja": pierwsza})
    assert {"pole": "tom", "etykieta": "tom", "bylo": "99", "bedzie": "12"} in (
        podglad["zmiany"]
    )
    assert zapis.status_code == 200, zapis.content
    rekord.refresh_from_db()
    assert rekord.tom == "12"
    assert rekord.autorzy_set.count() == 2


@pytest.mark.django_db
def test_token_niewazny_po_rownoleglej_zmianie(
    admin_client, redakcja_wlaczona, dane_pracy
):
    _, zapis = _podglad_i_zapis(admin_client, URL_CIAGLE, {"dane": dane_pracy})
    pk = zapis.json()["id"]
    url = f"{URL_CIAGLE}{pk}/zmien/"
    tresc = {"zmiany": {"tom": "5"}}
    token = _post(admin_client, url, tresc).json()["token"]

    rekord = Wydawnictwo_Ciagle.objects.get(pk=pk)
    rekord.strony = "2-3"
    rekord.save()

    res = _post(admin_client, url, {**tresc, "zatwierdz": True, "token": token})
    assert res.status_code == 400
    assert "w międzyczasie" in res.json()["bledy"][0]


@pytest.mark.django_db
def test_dolacz_plik_base64(admin_client, redakcja_wlaczona, dane_pracy):
    _, zapis = _podglad_i_zapis(admin_client, URL_CIAGLE, {"dane": dane_pracy})
    pk = zapis.json()["id"]
    url = f"{URL_CIAGLE}{pk}/plik/"
    tresc = {
        "plik_base64": base64.b64encode(PDF).decode(),
        "nazwa_pliku": "praca.pdf",
    }
    podglad, zapis = _podglad_i_zapis(admin_client, url, tresc)
    assert podglad["plik"]["rozmiar"] == len(PDF)
    assert zapis.status_code == 200, zapis.content
    element = Element_Repozytorium.objects.get()
    assert element.nazwa_pliku == "praca.pdf"
    assert element.tryb_dostepu == const.TRYB_DOSTEPU.NIEJAWNY.value
    assert element.plik.read() == PDF


@pytest.mark.django_db
def test_plik_nie_pdf_odrzucony(admin_client, redakcja_wlaczona, dane_pracy):
    _, zapis = _podglad_i_zapis(admin_client, URL_CIAGLE, {"dane": dane_pracy})
    url = f"{URL_CIAGLE}{zapis.json()['id']}/plik/"
    res = _post(
        admin_client,
        url,
        {"plik_base64": base64.b64encode(b"MZ...").decode(), "nazwa_pliku": "x.pdf"},
    )
    assert res.json()["mozna_zatwierdzic"] is False


@pytest.mark.django_db
def test_dopasuj(admin_client, redakcja_wlaczona, kowalski, zrodlo):
    res = _post(
        admin_client,
        f"{URL}dopasuj/",
        {
            "autorzy": [{"nazwisko": "Kowalski", "imiona": "Jan"}],
            "zrodlo": {"tytul": zrodlo.nazwa},
        },
    )
    wynik = res.json()
    assert wynik["autorzy"][0]["dopasowany"]["id"] == kowalski.pk
    assert wynik["zrodlo"]["kandydaci"][0]["id"] == zrodlo.pk


@pytest.mark.django_db
def test_redaktor_z_grupy_potrzebuje_uprawnien_modelu(
    client, redakcja_wlaczona, dane_pracy, django_user_model
):
    user = baker.make(django_user_model)
    grupa, _ = Group.objects.get_or_create(name=const.GR_WPROWADZANIE_DANYCH)
    grupa.permissions.clear()
    user.groups.add(grupa)
    client.force_login(user)
    assert _post(client, URL_CIAGLE, {"dane": dane_pracy}).status_code == 403

    user.user_permissions.add(Permission.objects.get(codename="add_wydawnictwo_ciagle"))
    _, zapis = _podglad_i_zapis(client, URL_CIAGLE, {"dane": dane_pracy})
    assert zapis.status_code == 201
    wersja = Version.objects.get_for_object(Wydawnictwo_Ciagle.objects.get()).get()
    assert wersja.revision.user == user


def _token(user, scope):
    Application = get_application_model()
    app = Application.objects.create(
        user=user,
        client_type=Application.CLIENT_PUBLIC,
        authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        redirect_uris="https://claude.ai/callback",
        name="Claude",
    )
    return get_access_token_model().objects.create(
        user=user,
        application=app,
        token=f"tok-{scope.replace(' ', '-')}",
        expires=timezone.now() + timedelta(hours=1),
        scope=scope,
    )


@pytest.mark.django_db
def test_bearer_bez_zakresu_write_nie_zapisuje(
    client, redakcja_wlaczona, dane_pracy, admin_user
):
    tok = _token(admin_user, "read")
    res = client.post(
        URL_CIAGLE,
        {"dane": dane_pracy},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {tok.token}",
    )
    assert res.status_code == 403
    assert res.json()["powod"] == "brak_zakresu_write"


@pytest.mark.django_db
def test_bearer_z_write_zapisuje_tylko_w_redakcji(
    client, redakcja_wlaczona, dane_pracy, admin_user
):
    tok = _token(admin_user, "read write")
    naglowek = {"HTTP_AUTHORIZATION": f"Bearer {tok.token}"}
    podglad = client.post(
        URL_CIAGLE, {"dane": dane_pracy}, content_type="application/json", **naglowek
    )
    assert podglad.status_code == 200, podglad.content
    zapis = client.post(
        URL_CIAGLE,
        {"dane": dane_pracy, "zatwierdz": True, "token": podglad.json()["token"]},
        content_type="application/json",
        **naglowek,
    )
    assert zapis.status_code == 201, zapis.content
    rewizja = Version.objects.get_for_object(Wydawnictwo_Ciagle.objects.get()).get()
    assert rewizja.revision.user == admin_user
    assert rewizja.revision.zrodlo_zmiany.aplikacja_nazwa == "Claude"

    # Poza /api/v1/redakcja/ token z ``write`` dalej jest tylko do odczytu.
    res = client.post(
        "/api/v1/raport_slotow_uczelnia/",
        {},
        content_type="application/json",
        **naglowek,
    )
    assert res.status_code == 403
