"""Przeniesienie konfiguracji aplikacji PBN serwer → lokalna kopia, przy
RÓŻNYCH kluczach szyfrowania po obu stronach."""

import shlex
import subprocess
from io import StringIO
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet, InvalidToken
from django.core.management import CommandError, call_command
from django.db import connection
from model_bakery import baker

from bpp.fields import NieodszyfrowanaWartosc
from bpp.models import PBNTokenUzytkownika, Uczelnia
from bpp.models.profile import BppUser
from pbn_api import konfiguracja_z_serwera as kzs
from pbn_api.exceptions import AccessDeniedException

KLUCZ_SERWERA = Fernet.generate_key().decode()
KLUCZ_LOKALNY = Fernet.generate_key().decode()

TOKEN_APLIKACJI = "tajny-token-aplikacji-PBN"
TOKEN_UZYTKOWNIKA = "tajny-token-uzytkownika-PBN"
DELAY = "pbn_export_queue.tasks.kolejka_ponow_wysylke_prac_po_zalogowaniu.delay"


def _ustaw_klucz(settings, klucz):
    settings.FIELD_ENCRYPTION_KEY = klucz
    settings.DSPACE_CREDENTIALS_KEY = ""


def _surowa(tabela, kolumna, pk, pole_pk="id"):
    with connection.cursor() as cur:
        cur.execute(
            f"SELECT {kolumna} FROM {tabela} WHERE {pole_pk} = %s",  # noqa: S608
            [pk],
        )
        return cur.fetchone()[0]


@pytest.fixture
def serwer(settings, uczelnia):
    """Stan bazy „jak na serwerze": sekrety zaszyfrowane kluczem serwera."""
    _ustaw_klucz(settings, KLUCZ_SERWERA)
    uczelnia.pbn_api_root = "https://pbn.example.org"
    uczelnia.pbn_app_name = "aplikacja-bpp"
    uczelnia.pbn_app_token = TOKEN_APLIKACJI
    uczelnia.pbn_integracja = True
    uczelnia.save()
    user = baker.make(BppUser, username="redaktor", is_active=True)
    user.zapisz_pbn_token(uczelnia, TOKEN_UZYTKOWNIKA)
    return uczelnia, user


def _wyjscie_zdalnego_skryptu(capsys, login="redaktor"):
    """Wykonuje DOKŁADNIE ten kod, który poleci na serwer, tą samą drogą
    (``manage.py shell -c``), i zwraca jego stdout."""
    capsys.readouterr()
    call_command("shell", command=kzs.zdalny_skrypt(login))
    return capsys.readouterr().out


def _odtworz_kopie_lokalnie(settings):
    """Dump serwera odtworzony lokalnie = te same szyfrogramy, inny klucz."""
    _ustaw_klucz(settings, KLUCZ_LOKALNY)


@pytest.mark.django_db
def test_pole_szyfrowane_przy_zlym_kluczu_czyta_sie_jako_puste(serwer, settings):
    """Punkt wyjścia całego narzędzia: zły klucz to nie wyjątek, tylko pusta
    wartość pamiętająca szyfrogram."""
    uczelnia, user = serwer
    _odtworz_kopie_lokalnie(settings)

    uczelnia = Uczelnia.objects.get(pk=uczelnia.pk)
    user = BppUser.objects.get(pk=user.pk)

    for wartosc in (uczelnia.pbn_app_token, user.pbn_token_dla(uczelnia)):
        assert wartosc == ""
        assert not wartosc
        assert isinstance(wartosc, NieodszyfrowanaWartosc)
        assert wartosc.szyfrogram.startswith("gAAAAA")


@pytest.mark.django_db
def test_przeniesienie_miedzy_roznymi_kluczami(
    serwer, settings, capsys, django_capture_on_commit_callbacks
):
    uczelnia, user = serwer
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)
    assert not Uczelnia.objects.get(pk=uczelnia.pk).pbn_app_token

    # execute=True: ponowienie kolejki jest zlecane w on_commit — bez
    # wykonania tych callbacków asercja „nie ruszono kolejki" byłaby pusta.
    with patch(DELAY) as delay, django_capture_on_commit_callbacks(execute=True):
        raport = kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie))

    uczelnia = Uczelnia.objects.get(pk=uczelnia.pk)
    user = BppUser.objects.get(pk=user.pk)
    assert uczelnia.pbn_app_token == TOKEN_APLIKACJI
    assert uczelnia.pbn_app_name == "aplikacja-bpp"
    assert uczelnia.pbn_api_root == "https://pbn.example.org"
    assert user.pbn_token_dla(uczelnia) == TOKEN_UZYTKOWNIKA

    # W bazie leży szyfrogram LOKALNEGO klucza, nie serwera i nie jawny tekst.
    for surowa, jawna in (
        (_surowa("bpp_uczelnia", "pbn_app_token", uczelnia.pk), TOKEN_APLIKACJI),
        (
            _surowa("bpp_pbntokenuzytkownika", "token", user.pk, "user_id"),
            TOKEN_UZYTKOWNIKA,
        ),
    ):
        assert surowa != jawna
        assert Fernet(KLUCZ_LOKALNY).decrypt(surowa.encode()).decode() == jawna
        with pytest.raises(InvalidToken):
            Fernet(KLUCZ_SERWERA).decrypt(surowa.encode())

    # Przeniesienie tokenu to nie „zalogowanie" — kolejka eksportu nie rusza.
    delay.assert_not_called()
    # Raport nie zawiera sekretów.
    tekst = "\n".join(raport)
    assert TOKEN_APLIKACJI not in tekst
    assert TOKEN_UZYTKOWNIKA not in tekst
    assert "aplikacja-bpp" in tekst


@pytest.mark.django_db
def test_wyjscie_z_szumem_powloki_django(serwer, settings, capsys):
    """Nowsze Django dopisuje do stdout `shell` własne komunikaty — bierzemy
    tylko wiersz ze znacznikiem."""
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    zaszumione = "12 objects imported automatically.\n\n" + wyjscie + "\nbye\n"

    dane = kzs.rozbierz_odpowiedz(zaszumione)

    assert dane["uczelnie"][0]["pbn_app_token"] == TOKEN_APLIKACJI
    assert dane["uzytkownik"]["tokeny"] == [
        {
            "skrot": "TE",
            "pbn_token": TOKEN_UZYTKOWNIKA,
            "pbn_token_updated": dane["uzytkownik"]["tokeny"][0]["pbn_token_updated"],
        }
    ]


@pytest.mark.django_db
def test_serwer_sam_nie_umie_odszyfrowac(serwer, settings, capsys):
    """Serwer ze zgubionym kluczem zwraca puste wartości → czytelny błąd,
    lokalna konfiguracja nietknięta."""
    _ustaw_klucz(settings, Fernet.generate_key().decode())
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)

    with pytest.raises(kzs.BladPrzenoszenia, match="nie zwrócił kompletnej"):
        kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie))


@pytest.mark.django_db
def test_brak_uzytkownika_na_serwerze_nie_blokuje_konfiguracji(
    serwer, settings, capsys
):
    uczelnia, _ = serwer
    wyjscie = _wyjscie_zdalnego_skryptu(capsys, login="nie-ma-takiego")
    _odtworz_kopie_lokalnie(settings)

    raport = "\n".join(kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie)))

    assert Uczelnia.objects.get(pk=uczelnia.pk).pbn_app_token == TOKEN_APLIKACJI
    assert "UWAGA: na serwerze nie ma użytkownika 'nie-ma-takiego'" in raport


@pytest.fixture
def serwer_z_dwiema_uczelniami(serwer):
    """Instalacja z kilkoma uczelniami: każda ma własną aplikację PBN."""
    from django.contrib.sites.models import Site

    druga = baker.make(
        Uczelnia,
        skrot="DRUGA",
        site=Site.objects.create(domain="druga.example.org", name="druga"),
        pbn_api_root="https://pbn.example.org",
        pbn_app_name="aplikacja-drugiej",
        pbn_app_token="tajny-token-aplikacji-DRUGIEJ",
        pbn_integracja=True,
    )
    return serwer[0], druga


@pytest.mark.django_db
def test_kilka_uczelni_kazda_dostaje_swoja_aplikacje(
    serwer_z_dwiema_uczelniami, settings, capsys
):
    pierwsza, druga = serwer_z_dwiema_uczelniami
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)
    assert not Uczelnia.objects.get(pk=druga.pk).pbn_app_token

    raport = "\n".join(kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie)))

    pierwsza = Uczelnia.objects.get(pk=pierwsza.pk)
    druga = Uczelnia.objects.get(pk=druga.pk)
    assert (pierwsza.pbn_app_name, pierwsza.pbn_app_token) == (
        "aplikacja-bpp",
        TOKEN_APLIKACJI,
    )
    assert (druga.pbn_app_name, druga.pbn_app_token) == (
        "aplikacja-drugiej",
        "tajny-token-aplikacji-DRUGIEJ",
    )
    assert "uczelni TE: zapisana" in raport
    assert "uczelni DRUGA: zapisana" in raport
    assert "tajny-token" not in raport


@pytest.mark.django_db
def test_kilka_uczelni_zawezenie_do_jednej(
    serwer_z_dwiema_uczelniami, settings, capsys
):
    pierwsza, druga = serwer_z_dwiema_uczelniami
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)

    kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie), skrot="DRUGA")

    assert Uczelnia.objects.get(pk=druga.pk).pbn_app_token
    assert not Uczelnia.objects.get(pk=pierwsza.pk).pbn_app_token

    with pytest.raises(kzs.BladPrzenoszenia, match="'NIE-MA'"):
        kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie), skrot="NIE-MA")


@pytest.mark.django_db
def test_uczelnia_bez_integracji_na_serwerze_jest_pomijana(
    serwer_z_dwiema_uczelniami, settings, capsys
):
    """Jedna uczelnia bez aplikacji PBN nie blokuje pozostałych."""
    pierwsza, druga = serwer_z_dwiema_uczelniami
    druga.pbn_app_token = ""
    druga.save()
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)

    raport = "\n".join(kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie)))

    assert Uczelnia.objects.get(pk=pierwsza.pk).pbn_app_token == TOKEN_APLIKACJI
    assert "UWAGA: uczelnia DRUGA" in raport


@pytest.mark.django_db
def test_rozne_skroty_po_obu_stronach(serwer_z_dwiema_uczelniami, settings, capsys):
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)
    Uczelnia.objects.filter(skrot="TE").update(skrot="INNA1")
    Uczelnia.objects.filter(skrot="DRUGA").update(skrot="INNA2")

    with pytest.raises(kzs.BladPrzenoszenia, match="skróty uczelni"):
        kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie))


def test_brak_znacznika_w_odpowiedzi():
    with pytest.raises(kzs.BladPrzenoszenia, match="nie ma konfiguracji PBN"):
        kzs.rozbierz_odpowiedz("Error: No such service: appserver\n")


def test_uszkodzony_json_nie_cytuje_tresci():
    with pytest.raises(kzs.BladPrzenoszenia) as e:
        kzs.rozbierz_odpowiedz(kzs.ZNACZNIK + '{"pbn_app_token": "sekret-urw')
    assert "sekret-urw" not in str(e.value)


def test_zdalne_polecenie_przechodzi_przez_powloke_bez_zmian():
    """Polecenie jedzie przez ssh → powłokę serwera; po rozbiorze przez
    powłokę ostatni argument musi być bajt w bajt naszym skryptem."""
    polecenie = kzs.zdalne_polecenie("o'brien", "~/moj deploy", "appserver")

    argumenty = shlex.split(polecenie)

    assert argumenty[:3] == ["cd", "~/moj deploy", "&&"]
    assert argumenty[3:11] == [
        "docker", "compose", "exec", "-T", "appserver",
        "python", "src/manage.py", "shell",
    ]  # fmt: skip
    assert argumenty[11] == "-c"
    assert argumenty[12] == kzs.zdalny_skrypt("o'brien")
    assert polecenie.startswith("cd ~/'moj deploy' && ")
    compile(argumenty[12], "<zdalny skrypt>", "exec")


@pytest.mark.parametrize(
    "zrodlo,oczekiwane",
    [
        ("admin@serwer", ("admin", "serwer")),
        ("jan@uczelnia.example@serwer", ("jan@uczelnia.example", "serwer")),
        ("serwer", (None, "serwer")),
    ],
)
def test_rozbierz_zrodlo(zrodlo, oczekiwane):
    assert kzs.rozbierz_zrodlo(zrodlo) == oczekiwane


@pytest.mark.parametrize("zrodlo", ["@serwer", "admin@", "", "admin@-oProxyCommand=x"])
def test_rozbierz_zrodlo_odrzuca(zrodlo):
    with pytest.raises(kzs.BladPrzenoszenia):
        kzs.rozbierz_zrodlo(zrodlo)


def _falszywe_ssh(stdout, returncode=0, stderr=""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


@pytest.mark.django_db
def test_komenda_przez_ssh_najpierw_bezpiecznik(serwer, settings, capsys):
    uczelnia, user = serwer
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)
    settings.DEBUG = True
    out = StringIO()

    with (
        patch("pbn_export_queue.bezpiecznik.host_bazy", return_value="localhost"),
        patch.object(kzs.subprocess, "run", return_value=_falszywe_ssh(wyjscie)) as ssh,
    ):
        call_command("pbn_konfiguracja_z_serwera", "redaktor@serwer-x", stdout=out)

    argv = ssh.call_args.args[0]
    assert argv[:2] == ["ssh", "serwer-x"]
    assert TOKEN_APLIKACJI not in argv[2]
    assert Uczelnia.objects.get(pk=uczelnia.pk).pbn_app_token == TOKEN_APLIKACJI
    assert BppUser.objects.get(pk=user.pk).pbn_token_dla(uczelnia) == TOKEN_UZYTKOWNIKA
    raport = out.getvalue()
    assert "Kolejka eksportu do PBN: zamknięto" in raport
    assert TOKEN_APLIKACJI not in raport
    assert TOKEN_UZYTKOWNIKA not in raport


@pytest.mark.django_db
def test_komenda_na_nielokalnej_instancji_niczego_nie_pobiera(serwer, settings):
    settings.DEBUG = False

    with patch.object(kzs.subprocess, "run") as ssh:
        with pytest.raises(CommandError, match="ODMOWA"):
            call_command("pbn_konfiguracja_z_serwera", "redaktor@serwer-x")

    ssh.assert_not_called()


@pytest.mark.django_db
def test_komenda_blad_ssh_bez_stdout_w_komunikacie(serwer, settings):
    settings.DEBUG = True
    odpowiedz = _falszywe_ssh(
        kzs.ZNACZNIK + '{"pbn_app_token": "wyciek"}', 255, "Permission denied"
    )

    with (
        patch("pbn_export_queue.bezpiecznik.host_bazy", return_value="localhost"),
        patch.object(kzs.subprocess, "run", return_value=odpowiedz),
    ):
        with pytest.raises(CommandError) as e:
            call_command(
                "pbn_konfiguracja_z_serwera", "redaktor@serwer-x", stdout=StringIO()
            )

    assert "Permission denied" in str(e.value)
    assert "wyciek" not in str(e.value)


@pytest.mark.django_db
def test_hook_run_site_przekazuje_zrodlo_i_nie_wywraca_stacku(serwer, settings):
    from django_bpp import runsite_hooks

    settings.DEBUG = True
    with (
        patch("pbn_export_queue.bezpiecznik.host_bazy", return_value="localhost"),
        patch.object(
            kzs.subprocess, "run", return_value=_falszywe_ssh("", 255, "no route")
        ) as ssh,
    ):
        runsite_hooks.fetch_pbn_token({"opts": {}})
        ssh.assert_not_called()

        runsite_hooks.fetch_pbn_token(
            {
                "opts": {
                    "pbn_ssh_source": "redaktor@serwer-x",
                    "pbn_remote_deploy_path": "~/inny-deploy",
                    "pbn_remote_compose_service": "appserver",
                }
            }
        )

    argv = ssh.call_args.args[0]
    assert argv[:2] == ["ssh", "serwer-x"]
    assert argv[2].startswith("cd ~/inny-deploy && docker compose exec -T appserver ")


# --- tokeny PBN osobne dla każdej uczelni ---------------------------------


@pytest.mark.django_db
def test_kilka_uczelni_kazdy_token_do_swojej(
    serwer_z_dwiema_uczelniami, settings, capsys
):
    pierwsza, druga = serwer_z_dwiema_uczelniami
    user = BppUser.objects.get(username="redaktor")
    user.zapisz_pbn_token(druga, "tajny-token-" + "drugiej")
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)

    raport = "\n".join(kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie)))

    user = BppUser.objects.get(pk=user.pk)
    assert user.pbn_token_dla(pierwsza) == TOKEN_UZYTKOWNIKA
    assert user.pbn_token_dla(druga) == "tajny-token-" + "drugiej"
    assert "dla uczelni TE: zapisany" in raport
    assert "dla uczelni DRUGA: zapisany" in raport
    assert "tajny-token" not in raport


@pytest.mark.django_db
def test_zawezenie_do_uczelni_nie_rusza_tokenu_innej(
    serwer_z_dwiema_uczelniami, settings, capsys
):
    pierwsza, druga = serwer_z_dwiema_uczelniami
    user = BppUser.objects.get(username="redaktor")
    user.zapisz_pbn_token(druga, "na-serwerze")
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)
    user.zapisz_pbn_token(pierwsza, "lokalny")

    kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie), skrot="DRUGA")

    user = BppUser.objects.get(pk=user.pk)
    assert user.pbn_token_dla(druga) == "na-serwerze"
    assert user.pbn_token_dla(pierwsza) == "lokalny"


@pytest.fixture
def stary_serwer(monkeypatch):
    """Serwer na wersji sprzed tokenów osobnych dla każdej uczelni: nie ma
    ``PBNTokenUzytkownika``, a konto ma atrybuty ``pbn_token*``."""
    import bpp.models

    monkeypatch.delattr(bpp.models, "PBNTokenUzytkownika")
    monkeypatch.setattr(BppUser, "pbn_token", "stary-" + "token", raising=False)
    monkeypatch.setattr(BppUser, "pbn_token_updated", None, raising=False)


@pytest.mark.django_db
def test_stary_serwer_jedna_uczelnia(serwer, stary_serwer, settings, capsys):
    uczelnia, user = serwer
    PBNTokenUzytkownika.objects.all().delete()
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    dane = kzs.rozbierz_odpowiedz(wyjscie)
    assert "tokeny" not in dane["uzytkownik"]
    assert dane["uzytkownik"]["pbn_token"] == "stary-" + "token"

    kzs.zastosuj(dane)

    assert BppUser.objects.get(pk=user.pk).pbn_token_dla(uczelnia) == (
        "stary-" + "token"
    )


def _dane_starego_serwera(*skroty):
    return {
        "wersja": 2,
        "blad": None,
        "uczelnie": [
            {
                "skrot": skrot,
                "pbn_api_root": "https://pbn.example.org",
                "pbn_app_name": f"aplikacja-{skrot}",
                "pbn_app_token": "tajny-token-aplikacji",
            }
            for skrot in skroty
        ],
        "uzytkownik": {
            "username": "redaktor",
            "istnieje": True,
            "pbn_token": "stary-" + "token",
            "pbn_token_updated": None,
        },
    }


@pytest.mark.django_db
def test_stary_serwer_kilka_uczelni_przypisuje_tam_gdzie_pbn_przyjmuje(
    serwer_z_dwiema_uczelniami, settings
):
    pierwsza, druga = serwer_z_dwiema_uczelniami
    PBNTokenUzytkownika.objects.all().delete()

    def sprawdz(uczelnia, token):
        if uczelnia.skrot != "DRUGA":
            raise AccessDeniedException("url", "odmowa")
        return 1

    with patch("pbn_api.logowanie_lokalne.sprawdz_token", side_effect=sprawdz):
        kzs.zastosuj(_dane_starego_serwera("TE", "DRUGA"))

    user = BppUser.objects.get(username="redaktor")
    assert user.pbn_token_dla(druga) == "stary-" + "token"
    assert user.pbn_token_dla(pierwsza) == ""


@pytest.mark.django_db
def test_stary_serwer_kilka_uczelni_lokalnie_jedna_tez_sprawdza(
    serwer_z_dwiema_uczelniami, settings
):
    """Lokalnie dopasowała się jedna uczelnia, ale na serwerze były dwie —
    token mogła wydać aplikacja tej drugiej, więc też sprawdzamy w PBN."""
    pierwsza, _ = serwer_z_dwiema_uczelniami
    PBNTokenUzytkownika.objects.all().delete()

    with patch(
        "pbn_api.logowanie_lokalne.sprawdz_token",
        side_effect=AccessDeniedException("url", "odmowa"),
    ) as sprawdz:
        raport = "\n".join(
            kzs.zastosuj(_dane_starego_serwera("TE", "DRUGA"), skrot="TE")
        )

    sprawdz.assert_called_once()
    assert BppUser.objects.get(username="redaktor").pbn_token_dla(pierwsza) == ""
    assert "nie przyjął go dla żadnej" in raport


# --- stary token na serwerze z nową wersją -----------------------------------


@pytest.mark.django_db
def test_nowy_serwer_kilka_uczelni_stary_token_po_migracji(
    serwer_z_dwiema_uczelniami, settings, capsys
):
    """Serwer z kilkoma uczelniami tuż po wdrożeniu: tabela tokenów pusta,
    token leży w starej kolumnie — przechodzi i trafia tam, gdzie PBN go
    przyjmie."""
    pierwsza, druga = serwer_z_dwiema_uczelniami
    PBNTokenUzytkownika.objects.all().delete()
    BppUser.objects.filter(username="redaktor").update(
        stary_pbn_token="stary-" + "token"
    )
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)
    dane = kzs.rozbierz_odpowiedz(wyjscie)
    assert dane["uzytkownik"]["tokeny"] == []

    def sprawdz(uczelnia, token):
        if uczelnia.skrot != "DRUGA":
            raise AccessDeniedException("url", "odmowa")
        return 1

    with patch("pbn_api.logowanie_lokalne.sprawdz_token", side_effect=sprawdz):
        raport = "\n".join(kzs.zastosuj(dane))

    user = BppUser.objects.get(username="redaktor")
    assert user.pbn_token_dla(druga) == "stary-" + "token"
    assert user.pbn_token_dla(pierwsza) == ""
    assert "stary-token" not in raport


@pytest.mark.django_db
def test_nowy_serwer_jedna_uczelnia_stary_token_tez_sprawdza_w_pbn(
    serwer, settings, capsys
):
    """Na nowszym serwerze stary token to resztka sprzed migracji (np. po
    zmianie aplikacji PBN) — nie przypisujemy go na ślepo."""
    uczelnia, user = serwer
    PBNTokenUzytkownika.objects.all().delete()
    BppUser.objects.filter(pk=user.pk).update(stary_pbn_token="resztka")
    wyjscie = _wyjscie_zdalnego_skryptu(capsys)
    _odtworz_kopie_lokalnie(settings)

    with patch(
        "pbn_api.logowanie_lokalne.sprawdz_token",
        side_effect=AccessDeniedException("url", "odmowa"),
    ) as sprawdz:
        kzs.zastosuj(kzs.rozbierz_odpowiedz(wyjscie))

    sprawdz.assert_called_once()
    assert BppUser.objects.get(pk=user.pk).pbn_token_dla(uczelnia) == ""


@pytest.mark.django_db
def test_nowy_kod_bez_migracji_tabeli_tokenow_daje_stary_token(
    serwer, settings, capsys
):
    """Okno wdrożenia: kod ma już model, baza jeszcze nie ma tabeli."""
    from django.db import ProgrammingError

    uczelnia, user = serwer
    BppUser.objects.filter(pk=user.pk).update(stary_pbn_token="stary-" + "token")
    with patch.object(
        PBNTokenUzytkownika.objects,
        "filter",
        side_effect=ProgrammingError("relation does not exist"),
    ):
        dane = kzs.rozbierz_odpowiedz(_wyjscie_zdalnego_skryptu(capsys))

    assert "tokeny" not in dane["uzytkownik"]
    assert dane["uzytkownik"]["pbn_token"] == "stary-" + "token"


@pytest.mark.django_db
def test_bardzo_stary_serwer_bez_daty_tokenu(serwer, monkeypatch, settings, capsys):
    """Serwer sprzed migracji 0365: konto ma ``pbn_token``, ale nie ma
    ``pbn_token_updated`` — skrypt nie może się wywrócić."""
    import bpp.models

    uczelnia, user = serwer
    PBNTokenUzytkownika.objects.all().delete()
    monkeypatch.delattr(bpp.models, "PBNTokenUzytkownika")
    monkeypatch.setattr(BppUser, "pbn_token", "stary-" + "token", raising=False)

    dane = kzs.rozbierz_odpowiedz(_wyjscie_zdalnego_skryptu(capsys))

    assert dane["uzytkownik"]["pbn_token"] == "stary-" + "token"
    assert dane["uzytkownik"]["pbn_token_updated"] is None
    kzs.zastosuj(dane)
    user = BppUser.objects.get(pk=user.pk)
    assert user.pbn_token_dla(uczelnia) == "stary-" + "token"
    # Bez daty na serwerze — bez daty lokalnie (nie odmładzamy tokenu).
    assert user.pbn_token_updated_dla(uczelnia) is None


@pytest.mark.django_db
def test_stary_serwer_brak_odpowiedzi_pbn_to_nie_odrzucenie(
    serwer_z_dwiema_uczelniami, settings
):
    from pbn_api.exceptions import PraceSerwisoweException

    PBNTokenUzytkownika.objects.all().delete()
    with patch(
        "pbn_api.logowanie_lokalne.sprawdz_token",
        side_effect=PraceSerwisoweException(),
    ):
        raport = "\n".join(kzs.zastosuj(_dane_starego_serwera("TE", "DRUGA")))

    assert "nie udało się sprawdzić w PBN" in raport
    assert "nie przyjął go" not in raport
