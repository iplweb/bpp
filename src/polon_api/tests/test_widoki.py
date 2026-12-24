import uuid
from datetime import timedelta
from unittest import mock

import pytest
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from polon2_client import Institution, Token

from polon_api.models import (
    InstytucjaNiepasujaca,
    PolonInstytucja,
    PolonRekord,
    PolonToken,
    RodzajDanych,
    niezgodnosc_z_uczelnia,
)

from .atrapy import tok
from .conftest import INSTYTUCJA, NAZWA_UCZELNI

INNA_INSTYTUCJA = "00000000-0000-4000-0000-000000000003"


def _token(nazwa="adm"):
    teraz = timezone.now()
    return Token(
        tok("access"),
        tok("refresh-" + nazwa),
        teraz + timedelta(minutes=15),
        teraz + timedelta(days=30),
        "prod",
    )


def _zaloguj(client, uczelnia, login_mock, srodowisko="prod"):
    haslo = "has" + "lo-testowe"
    with mock.patch("polon_api.forms.login", login_mock):
        res = client.post(
            reverse("polon_api:zaloguj"),
            {
                "uczelnia": uczelnia.pk,
                "srodowisko": srodowisko,
                "login": "uzytkownik",
                "haslo": haslo,
                "kod_otp": "123456",
            },
        )
    return res, haslo


def _wybierz(client, *instytucje, nazwa=NAZWA_UCZELNI):
    with mock.patch(
        "polon2_client.PolonClient.institutions",
        return_value=[Institution(i, nazwa) for i in instytucje],
    ):
        return client.get(reverse("polon_api:instytucja"))


@pytest.mark.django_db
def test_logowanie_zapisuje_token_uzytkownika_i_wiaze_uczelnie(
    admin_client, admin_user, uczelnia
):
    login = mock.Mock(return_value=_token())
    res, haslo = _zaloguj(admin_client, uczelnia, login)
    assert res.status_code == 302
    login.assert_called_once_with("uzytkownik", haslo, "123456", "prod")

    token = PolonToken.objects.get()
    assert token.uzytkownik == admin_user
    assert token.refresh_token == tok("refresh-adm")
    assert haslo not in str(PolonToken.objects.values().get())

    # Jedna instytucja → wybierana automatycznie; pierwsze połączenie wiąże
    # uczelnię z instytucją.
    res = _wybierz(admin_client, str(INSTYTUCJA))
    assert res.status_code == 302
    token.refresh_from_db()
    assert token.instytucja_uuid == INSTYTUCJA
    powiazanie = PolonInstytucja.objects.get()
    assert (powiazanie.uczelnia, powiazanie.instytucja_uuid) == (uczelnia, INSTYTUCJA)
    assert token.gotowe

    res = admin_client.get(reverse("polon_api:glowna"))
    tresc = res.content.decode()
    assert "Połączono z POL-on (prod): Testowa uczelnia" in tresc
    assert "Pobierz dane z POL-on" in tresc
    assert tok("refresh-adm") not in tresc


@pytest.mark.django_db
def test_kazdy_uzytkownik_ma_wlasny_token(
    client, admin_client, admin_user, uczelnia, polon_token
):
    inny = baker.make("bpp.BppUser", is_staff=True, is_superuser=True)
    client.force_login(inny)
    res = client.get(reverse("polon_api:glowna"))
    assert "Niepołączone" in res.content.decode()

    _zaloguj(client, uczelnia, mock.Mock(return_value=_token("inny")))
    assert PolonToken.objects.count() == 2
    polon_token.refresh_from_db()
    assert polon_token.refresh_token == tok("refresh-0")
    assert PolonToken.objects.get(uzytkownik=inny).refresh_token == tok("refresh-inny")


@pytest.mark.django_db
def test_sparowana_uczelnia_wybiera_swoja_instytucje(
    client, uczelnia, polon_instytucja
):
    # Uczelnia ma parę — kolejny użytkownik z rolami w obu instytucjach
    # (o tej samej nazwie) dostaje od razu tę sparowaną, bez wyboru.
    inny = baker.make("bpp.BppUser", is_staff=True, is_superuser=True)
    client.force_login(inny)
    _zaloguj(client, uczelnia, mock.Mock(return_value=_token("inny")))
    res = _wybierz(client, INNA_INSTYTUCJA, str(INSTYTUCJA))
    assert res.status_code == 302
    token = PolonToken.objects.get(uzytkownik=inny)
    assert token.instytucja_uuid == INSTYTUCJA
    assert token.gotowe


@pytest.mark.django_db
def test_sparowana_uczelnia_bez_roli_w_jej_instytucji(
    client, uczelnia, polon_instytucja
):
    inny = baker.make("bpp.BppUser", is_staff=True, is_superuser=True)
    client.force_login(inny)
    _zaloguj(client, uczelnia, mock.Mock(return_value=_token("inny")))
    res = _wybierz(client, INNA_INSTYTUCJA)
    assert res.status_code == 302
    token = PolonToken.objects.get(uzytkownik=inny)
    assert token.instytucja_uuid is None
    tresc = client.get(res["Location"]).content.decode()
    assert "jest sparowana" in tresc
    # Para uczelni bez zmian.
    polon_instytucja.refresh_from_db()
    assert polon_instytucja.instytucja_uuid == INSTYTUCJA


@pytest.mark.django_db
def test_pbn_zna_inny_uuid_polon_blokuje_wybor(admin_client, uczelnia):
    # UUID w polonUid (gdy PBN go tam poda) też liczy się jako UUID z POL-on 2.
    uczelnia.pbn_uid = baker.make("pbn_api.Institution", polonUid=INNA_INSTYTUCJA)
    uczelnia.save()
    _zaloguj(admin_client, uczelnia, mock.Mock(return_value=_token()))
    res = _wybierz(admin_client, str(INSTYTUCJA))
    tresc = admin_client.get(res["Location"]).content.decode()
    assert "nie odpowiada" in tresc
    assert INNA_INSTYTUCJA in tresc
    assert not PolonInstytucja.objects.exists()
    assert PolonToken.objects.get().instytucja_uuid is None


@pytest.mark.django_db
def test_zly_kod_otp(admin_client, uczelnia):
    res = admin_client.post(
        reverse("polon_api:zaloguj"),
        {
            "uczelnia": uczelnia.pk,
            "srodowisko": "prod",
            "login": "u",
            "haslo": "h",
            "kod_otp": "12ab",
        },
    )
    assert res.status_code == 200
    assert "Kod OTP to 6 cyfr" in res.content.decode()
    assert not PolonToken.objects.exists()


@pytest.mark.django_db
def test_pobierz_teraz_zleca_zadanie_z_id_uzytkownika(
    admin_client, admin_user, polon_token, django_capture_on_commit_callbacks
):
    with mock.patch("polon_api.tasks.pobierz_dane_polon.delay") as delay:
        with django_capture_on_commit_callbacks(execute=True):
            res = admin_client.post(reverse("polon_api:pobierz"))
    assert res.status_code == 302
    delay.assert_called_once_with(admin_user.pk)


@pytest.mark.django_db
def test_pobierz_teraz_po_wygasnieciu_prosi_o_logowanie(admin_client, polon_token):
    polon_token.wymaga_ponownego_logowania = True
    polon_token.save()
    with mock.patch("polon_api.tasks.pobierz_dane_polon.delay") as delay:
        res = admin_client.post(reverse("polon_api:pobierz"), follow=True)
    delay.assert_not_called()
    tresc = res.content.decode()
    assert "zaloguj się ponownie" in tresc
    assert "Zaloguj ponownie" in tresc


@pytest.mark.django_db
def test_wyloguj_usuwa_tylko_wlasny_token(admin_client, polon_token, uczelnia):
    inny = baker.make("bpp.BppUser")
    PolonToken.objects.create(uzytkownik=inny, refresh_token=tok("x"))
    res = admin_client.post(reverse("polon_api:wyloguj"))
    assert res.status_code == 302
    assert list(PolonToken.objects.values_list("uzytkownik", flat=True)) == [inny.pk]
    assert PolonInstytucja.objects.exists()


@pytest.mark.django_db
def test_lista_polaczen_dla_superuzytkownika_bez_tokenow(admin_client, polon_token):
    res = admin_client.get(reverse("admin:polon_api_polontoken_changelist"))
    assert res.status_code == 200
    assert tok("refresh-0") not in res.content.decode()


@pytest.mark.django_db
def test_rekordy_tylko_do_odczytu_z_podgladem_json(admin_client, uczelnia):
    rekord = PolonRekord.objects.create(
        uczelnia=uczelnia,
        instytucja_uuid=uuid.UUID(INNA_INSTYTUCJA),
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator="e1",
        dane={"employeeId": "e1", "surname": "Zażółć"},
        pierwsze_pobranie="2026-12-01T00:00Z",
        ostatnie_pobranie="2026-12-01T00:00Z",
    )
    lista = admin_client.get(
        reverse("admin:polon_api_polonrekord_changelist") + "?rodzaj=pracownik"
    )
    assert lista.status_code == 200
    assert "Zażółć" in lista.content.decode()

    res = admin_client.get(
        reverse("admin:polon_api_polonrekord_change", args=[rekord.pk])
    )
    assert res.status_code == 200
    assert "&quot;surname&quot;: &quot;Zażółć&quot;" in res.content.decode()

    res = admin_client.post(
        reverse("admin:polon_api_polonrekord_change", args=[rekord.pk]), {}
    )
    assert res.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    "nazwa",
    [
        "admin:polon_api_polonrekord_changelist",
        "admin:polon_api_polontoken_changelist",
        "polon_api:glowna",
        "polon_api:zaloguj",
        "admin:polon_api_poloninstytucja_changelist",
    ],
)
def test_zwykly_redaktor_nie_ma_dostepu(staff_client, nazwa):
    assert staff_client.get(reverse(nazwa)).status_code == 403


@pytest.mark.django_db
def test_odrzucone_logowanie_po_polsku(admin_client, uczelnia):
    from polon2_client import PolonLoginError

    blad = PolonLoginError("rejected", "Invalid user credentials")
    res, _ = _zaloguj(admin_client, uczelnia, mock.Mock(side_effect=blad))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "MCL OPI odrzucił logowanie" in tresc
    assert "Invalid user credentials" in tresc
    assert not PolonToken.objects.exists()


@pytest.mark.django_db
def test_stary_identyfikator_polon_z_pbn_nie_ostrzega(admin_client, uczelnia):
    # PBN podaje identyfikator starego POL-on (nie UUID) — nieporównywalny
    # z UUID instytucji w API POL-on 2, więc bez ostrzeżenia.
    uczelnia.pbn_uid = baker.make(
        "pbn_api.Institution", polonUid="bkIJHJpQNKsrvtM8Wh9DD9w"
    )
    uczelnia.save()
    _zaloguj(admin_client, uczelnia, mock.Mock(return_value=_token()))
    res = _wybierz(admin_client, str(INSTYTUCJA))
    tresc = admin_client.get(res["Location"]).content.decode()
    assert "według danych z PBN" not in tresc


@pytest.mark.django_db
def test_zgodny_uuid_z_pbn_nie_ostrzega(admin_client, uczelnia):
    uczelnia.pbn_uid = baker.make(
        "pbn_api.Institution", polonUid=str(INSTYTUCJA).upper()
    )
    uczelnia.save()
    _zaloguj(admin_client, uczelnia, mock.Mock(return_value=_token()))
    res = _wybierz(admin_client, str(INSTYTUCJA))
    tresc = admin_client.get(res["Location"]).content.decode()
    assert "według danych z PBN" not in tresc


@pytest.mark.django_db
@pytest.mark.parametrize(
    "stary,nowy",
    [
        ("admin:polon_api_polontoken_moje", "polon_api:glowna"),
        ("admin:polon_api_polontoken_zaloguj", "polon_api:zaloguj"),
        ("admin:polon_api_polontoken_import_autorow", "polon_api:import_autorow"),
        ("admin:polon_api_polontoken_add", "polon_api:zaloguj"),
    ],
)
def test_dawne_adresy_w_adminie_przekierowuja_na_strone(admin_client, stary, nowy):
    res = admin_client.get(reverse(stary))
    assert res.status_code == 302
    assert res["Location"] == reverse(nowy)


@pytest.mark.django_db
def test_zakladka_polon_w_menu_tylko_dla_uprawnionych(admin_client, staff_client):
    adres = reverse("polon_api:glowna")
    assert adres in admin_client.get("/").content.decode()
    assert adres not in staff_client.get("/").content.decode()


@pytest.mark.django_db
def test_niezalogowany_trafia_na_logowanie(client):
    res = client.get(reverse("polon_api:glowna"))
    assert res.status_code == 302
    assert "login" in res["Location"]


def _instytucja_pbn(polon_uuid, nazwa="Inna nazwa w PBN"):
    return baker.make(
        "pbn_api.Institution",
        name=nazwa,
        versions=[{"current": True, "object": {"polonUuid": polon_uuid}}],
    )


@pytest.mark.django_db
def test_uuid_polon_z_pbn_rozstrzyga_mimo_innej_nazwy(uczelnia):
    uczelnia.pbn_uid = _instytucja_pbn(str(INSTYTUCJA))
    uczelnia.save()
    assert niezgodnosc_z_uczelnia(uczelnia, INSTYTUCJA, "Zupełnie inna") == ""
    blad = niezgodnosc_z_uczelnia(uczelnia, INNA_INSTYTUCJA, NAZWA_UCZELNI)
    assert "według PBN" in blad
    assert str(INSTYTUCJA) in blad


@pytest.mark.django_db
def test_bez_uuid_z_pbn_decyduje_nazwa(uczelnia):
    assert niezgodnosc_z_uczelnia(uczelnia, INSTYTUCJA, "  TESTOWA  Uczelnia ") == ""
    assert niezgodnosc_z_uczelnia(uczelnia, INSTYTUCJA, "Uniwersytet Medyczny")
    # Nazwa instytucji uczelni w PBN też się liczy (stary polonUid — nie UUID).
    uczelnia.pbn_uid = baker.make(
        "pbn_api.Institution", name="Akademia Pożarnicza", polonUid="bkIJHJpQ"
    )
    uczelnia.save()
    assert niezgodnosc_z_uczelnia(uczelnia, INSTYTUCJA, "akademia pozarnicza") == ""


@pytest.mark.django_db
def test_wybor_pokazuje_tylko_instytucje_uczelni(admin_client, uczelnia):
    _zaloguj(admin_client, uczelnia, mock.Mock(return_value=_token()))
    with mock.patch(
        "polon2_client.PolonClient.institutions",
        return_value=[
            Institution(str(INSTYTUCJA), NAZWA_UCZELNI),
            Institution(INNA_INSTYTUCJA, "Uniwersytet Medyczny"),
        ],
    ):
        res = admin_client.get(reverse("polon_api:instytucja"))
    # Pasuje tylko jedna — wybrana automatycznie.
    assert res.status_code == 302
    assert PolonToken.objects.get().instytucja_uuid == INSTYTUCJA


@pytest.mark.django_db
def test_zadna_instytucja_nie_pasuje(admin_client, uczelnia):
    _zaloguj(admin_client, uczelnia, mock.Mock(return_value=_token()))
    res = _wybierz(admin_client, INNA_INSTYTUCJA, nazwa="Uniwersytet Medyczny")
    tresc = admin_client.get(res["Location"]).content.decode()
    assert "nie odpowiada uczelni" in tresc
    assert "Uniwersytet Medyczny" in tresc
    assert not PolonInstytucja.objects.exists()


@pytest.mark.django_db
def test_wybierz_instytucje_odrzuca_niepasujaca(polon_token):
    with pytest.raises(InstytucjaNiepasujaca):
        polon_token.wybierz_instytucje(INNA_INSTYTUCJA, "Uniwersytet Medyczny")
    polon_token.refresh_from_db()
    assert polon_token.instytucja_uuid == INSTYTUCJA


@pytest.mark.django_db
def test_zapisana_niepasujaca_instytucja_blokuje_pobieranie(polon_token):
    # Np. powiązanie sprzed zabezpieczenia.
    polon_token.instytucja_nazwa = "Uniwersytet Medyczny"
    polon_token.save()
    assert not polon_token.gotowe
    assert "Pobieranie zablokowane" in polon_token.status()


@pytest.mark.django_db
def test_po_polaczeniu_krotka_informacja_i_szczegoly_osobno(admin_client, polon_token):
    tresc = admin_client.get(reverse("polon_api:glowna")).content.decode()
    assert "Szczegóły połączenia" in tresc
    assert "Login w MCL OPI" not in tresc
    assert "Wybierz instytucję" not in tresc
    szczegoly = admin_client.get(reverse("polon_api:polaczenie")).content.decode()
    assert "Login w MCL OPI" in szczegoly
    assert "Wyloguj z POL-on" in szczegoly
    assert "Wybierz instytucję" not in szczegoly  # uczelnia ma parę


@pytest.mark.django_db
def test_postep_pobierania(admin_client, polon_token, polon_instytucja):
    from django.utils import timezone as tz

    from polon_api.models import PolonPobranie

    polon_instytucja.zajmij_pobieranie()
    PolonPobranie.objects.create(
        uczelnia=polon_token.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        liczba_rekordow=200,
        liczba_szczegolow=50,
        postep={
            "etap": "szczegoly",
            "gotowe": 50,
            "z": 200,
            "zapytania": 550,
            "zapytan_na_osobe": 11,
            "naraz": 8,
            "od": (tz.now() - tz.timedelta(minutes=10)).isoformat(),
        },
    )
    res = admin_client.get(reverse("polon_api:postep") + "?trwalo=1")
    tresc = res.content.decode()
    assert "szczegóły pracowników: 50 z 200" in tresc
    assert "wysłano 550 z ok. 2200 zapytań do POL-on, 8 naraz" in tresc
    assert 'value="25"' in tresc
    assert "koniec ok." in tresc
    assert "polon-kolko" in tresc
    assert "every 2s" in tresc
    assert (
        "Pobierz dane z POL-on"
        not in admin_client.get(reverse("polon_api:glowna")).content.decode()
    )

    # Koniec pobierania — strona przeładowuje się sama.
    polon_instytucja.zwolnij_pobieranie()
    res = admin_client.get(reverse("polon_api:postep") + "?trwalo=1")
    assert res["HX-Refresh"] == "true"


@pytest.mark.django_db
def test_po_zleceniu_czeka_na_start_zadania(admin_client, polon_token):
    from django.utils import timezone as tz

    url = reverse("polon_api:glowna") + f"?zlecono={tz.now().timestamp():.0f}"
    tresc = admin_client.get(url).content.decode()
    assert "Uruchamianie pobierania" in tresc
    assert "every 2s" in tresc


@pytest.mark.django_db
def test_para_na_stronie_uczelni_w_adminie(admin_client, uczelnia, polon_instytucja):
    url = reverse("admin:bpp_uczelnia_change", args=[uczelnia.pk])
    tresc = admin_client.get(url).content.decode()
    assert "Para z instytucją w POL-on" in tresc
    assert str(INSTYTUCJA) in tresc


@pytest.mark.django_db
def test_postep_listy(admin_client, polon_token, polon_instytucja):
    from polon_api.models import PolonPobranie

    polon_instytucja.zajmij_pobieranie()
    PolonPobranie.objects.create(
        uczelnia=polon_token.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        liczba_stron=2,
        liczba_rekordow=200,
        postep={"etap": "lista", "strona": 3, "stron": 5},
    )
    tresc = admin_client.get(reverse("polon_api:postep")).content.decode()
    assert "lista: strona 3 z 5, pobrano 200 rekordów" in tresc


@pytest.mark.django_db
def test_logowanie_bez_kodu_otp(admin_client, uczelnia):
    """Logowanie dwuetapowe w MCL nie jest obowiązkowe — pusty kod OTP
    przechodzi do MCL, a odmowa podpowiada, że kod może być potrzebny."""
    from polon2_client import PolonLoginError

    dane = {
        "uczelnia": uczelnia.pk,
        "srodowisko": "prod",
        "login": "u",
        "haslo": "h" + "aslo",
        "kod_otp": "",
    }
    login_mock = mock.Mock(side_effect=PolonLoginError("Invalid user credentials"))
    with mock.patch("polon_api.forms.login", login_mock):
        res = admin_client.post(reverse("polon_api:zaloguj"), dane)
    assert login_mock.call_args.args[2] == ""
    tresc = res.content.decode()
    assert "podaj też kod OTP" in tresc
    assert "Kod OTP to 6 cyfr" not in tresc
