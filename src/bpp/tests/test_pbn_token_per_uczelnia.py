"""Tokeny PBN osobne dla każdej uczelni (instalacja wielouczelniana).

Repro błędu z bpp.uafm.edu.pl: logowanie do PBN dla drugiej uczelni
nadpisywało token pierwszej, a wywołania PBN dla pierwszej dostawały 403
„token użytkownika … w ramach aplikacji BPP@UAFM nie istnieje”.
"""

import importlib
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.sites.models import Site
from django.db import connection
from django.utils import timezone
from model_bakery import baker

from bpp.models import BppUser, PBNTokenUzytkownika, Uczelnia

migracja = importlib.import_module("bpp.migrations.0580_pbn_token_per_uczelnia")


@pytest.fixture
def druga_uczelnia(db):
    site, _ = Site.objects.get_or_create(
        domain="druga.testserver", defaults={"name": "druga"}
    )
    return Uczelnia.objects.create(skrot="DR", nazwa="Druga uczelnia", site=site)


@pytest.fixture
def konto(db):
    return baker.make(BppUser, username="redaktor")


@pytest.mark.django_db
def test_logowanie_dla_drugiej_uczelni_nie_nadpisuje_tokenu_pierwszej(
    konto, uczelnia, druga_uczelnia
):
    konto.zapisz_pbn_token(uczelnia, "token-" + "uafm")
    konto.zapisz_pbn_token(druga_uczelnia, "token-" + "vizja")

    konto = BppUser.objects.get(pk=konto.pk)
    assert konto.pbn_token_dla(uczelnia) == "token-" + "uafm"
    assert konto.pbn_token_dla(druga_uczelnia) == "token-" + "vizja"
    assert PBNTokenUzytkownika.objects.filter(user=konto).count() == 2


@pytest.mark.django_db
def test_ponowne_logowanie_nadpisuje_token_tej_samej_uczelni(konto, uczelnia):
    konto.zapisz_pbn_token(uczelnia, "stary")
    konto.zapisz_pbn_token(uczelnia, "nowy")
    assert konto.pbn_token_dla(uczelnia) == "nowy"
    assert PBNTokenUzytkownika.objects.filter(user=konto).count() == 1


@pytest.mark.django_db
def test_token_zapisany_zaszyfrowany(konto, uczelnia):
    konto.zapisz_pbn_token(uczelnia, "jawny-" + "token")
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT token FROM bpp_pbntokenuzytkownika WHERE user_id = %s",
            [konto.pk],
        )
        (surowy,) = cursor.fetchone()
    assert surowy != "jawny-" + "token"


@pytest.mark.django_db
def test_possibly_valid_dla_uczelni(konto, uczelnia, druga_uczelnia):
    konto.zapisz_pbn_token(uczelnia, "t")
    assert konto.pbn_token_possibly_valid(uczelnia)
    assert not konto.pbn_token_possibly_valid(druga_uczelnia)
    assert not konto.pbn_token_possibly_valid(None)

    stary = timezone.now() - timedelta(hours=settings.PBN_TOKEN_HOURS_GRACE_TIME + 1)
    konto.zapisz_pbn_token(uczelnia, "t", stary)
    assert not konto.pbn_token_possibly_valid(uczelnia)


@pytest.mark.django_db
def test_odczyt_dla_braku_uczelni_jest_cichy(konto):
    assert konto.pbn_token_dla(None) == ""
    assert konto.pbn_token_updated_dla(None) is None


@pytest.mark.django_db
def test_zapis_bez_uczelni_jest_glosny(konto):
    with pytest.raises(ValueError):
        konto.zapisz_pbn_token(None, "t")


@pytest.mark.django_db
def test_tokeny_wczytane_jednym_zapytaniem(
    konto, uczelnia, druga_uczelnia, django_assert_num_queries
):
    konto.zapisz_pbn_token(uczelnia, "a")
    konto.zapisz_pbn_token(druga_uczelnia, "b")
    konto = BppUser.objects.get(pk=konto.pk)
    with django_assert_num_queries(1):
        konto.pbn_token_dla(uczelnia)
        konto.pbn_token_possibly_valid(druga_uczelnia)
        konto.pbn_token_dla(uczelnia)


@pytest.mark.django_db
def test_refresh_from_db_odswieza_tokeny(konto, uczelnia):
    assert konto.pbn_token_dla(uczelnia) == ""
    BppUser.objects.get(pk=konto.pk).zapisz_pbn_token(uczelnia, "z-innej-instancji")
    konto.refresh_from_db()
    assert konto.pbn_token_dla(uczelnia) == "z-innej-instancji"


@pytest.mark.django_db
def test_ma_jakikolwiek_token_pbn(konto, uczelnia):
    assert not konto.ma_jakikolwiek_token_pbn()

    konto.stary_pbn_token = "stary"
    konto.save()
    assert konto.ma_jakikolwiek_token_pbn()

    konto.stary_pbn_token = ""
    konto.save()
    konto.zapisz_pbn_token(uczelnia, "nowy")
    assert konto.ma_jakikolwiek_token_pbn()


@pytest.mark.django_db
def test_ma_jakikolwiek_token_pbn_liczy_nieodszyfrowany(konto, uczelnia):
    """Token zaszyfrowany innym kluczem czyta się jako pusty, ale istnieje."""
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE bpp_bppuser SET pbn_token = %s WHERE id = %s",
            ["gAAAAAinny-klucz-szyfrogram", konto.pk],
        )
    konto = BppUser.objects.get(pk=konto.pk)
    assert not konto.stary_pbn_token
    assert konto.ma_jakikolwiek_token_pbn()


@pytest.mark.django_db
def test_zmiana_aplikacji_pbn_uczelni_kasuje_jej_tokeny(
    konto, uczelnia, druga_uczelnia
):
    konto.zapisz_pbn_token(uczelnia, "a")
    konto.zapisz_pbn_token(druga_uczelnia, "b")

    uczelnia.pbn_app_name = "BPP@NOWA"
    uczelnia.save()

    konto.odswiez_tokeny_pbn()
    assert konto.pbn_token_dla(uczelnia) == ""
    assert konto.pbn_token_dla(druga_uczelnia) == "b"


@pytest.mark.django_db
def test_zapis_uczelni_bez_zmiany_aplikacji_zostawia_tokeny(konto, uczelnia):
    konto.zapisz_pbn_token(uczelnia, "a")
    uczelnia.nazwa = "Inna nazwa"
    uczelnia.save()
    konto.odswiez_tokeny_pbn()
    assert konto.pbn_token_dla(uczelnia) == "a"


# --- migracja danych ------------------------------------------------------


class _SchemaEditor:
    connection = connection


def _ustaw_stary_token(user, wartosc, updated=None):
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE bpp_bppuser SET pbn_token = %s, pbn_token_updated = %s "
            "WHERE id = %s",
            [wartosc, updated, user.pk],
        )


def _surowe_tokeny():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT user_id, uczelnia_id, token, updated "
            "FROM bpp_pbntokenuzytkownika ORDER BY user_id"
        )
        return cursor.fetchall()


@pytest.mark.django_db
def test_migracja_jedna_uczelnia_przenosi_szyfrogram_1_do_1(konto, uczelnia):
    bez_tokenu = baker.make(BppUser)
    kiedy = timezone.now() - timedelta(days=3)
    # Szyfrogram, którego bieżący klucz nie odszyfruje — ORM by go zgubił.
    _ustaw_stary_token(konto, "gAAAAAobcy-klucz", kiedy)

    migracja.przenies_tokeny(None, _SchemaEditor())

    assert _surowe_tokeny() == [(konto.pk, uczelnia.pk, "gAAAAAobcy-klucz", kiedy)]
    assert not PBNTokenUzytkownika.objects.filter(user=bez_tokenu).exists()


@pytest.mark.django_db
def test_migracja_zachowuje_brak_daty(konto, uczelnia):
    _ustaw_stary_token(konto, "jawny", None)
    migracja.przenies_tokeny(None, _SchemaEditor())
    assert _surowe_tokeny() == [(konto.pk, uczelnia.pk, "jawny", None)]


@pytest.mark.django_db
def test_migracja_kilka_uczelni_nie_zgaduje(konto, uczelnia, druga_uczelnia):
    _ustaw_stary_token(konto, "jawny", timezone.now())
    migracja.przenies_tokeny(None, _SchemaEditor())
    assert _surowe_tokeny() == []
    # Stary token zostaje w starej kolumnie (pbn_przypisz_stare_tokeny).
    assert BppUser.objects.get(pk=konto.pk).stary_pbn_token == "jawny"


@pytest.mark.django_db
def test_migracja_nie_liczy_uczelni_w_koszu(konto, uczelnia, druga_uczelnia):
    druga_uczelnia.delete()  # soft-delete: do kosza
    assert Uczelnia.global_objects.filter(pk=druga_uczelnia.pk).exists()
    _ustaw_stary_token(konto, "jawny", None)
    migracja.przenies_tokeny(None, _SchemaEditor())
    assert _surowe_tokeny() == [(konto.pk, uczelnia.pk, "jawny", None)]


@pytest.mark.django_db
def test_migracja_bez_uczelni_nic_nie_robi(konto):
    _ustaw_stary_token(konto, "jawny", None)
    migracja.przenies_tokeny(None, _SchemaEditor())
    assert _surowe_tokeny() == []


@pytest.mark.django_db
def test_migracja_wsteczna_przy_jednej_uczelni(konto, uczelnia):
    konto.zapisz_pbn_token(uczelnia, "nowy")
    migracja.oddaj_tokeny(None, _SchemaEditor())
    assert BppUser.objects.get(pk=konto.pk).stary_pbn_token == "nowy"


@pytest.mark.django_db
def test_migracja_wsteczna_nie_wskrzesza_skasowanego_tokenu(konto, uczelnia):
    """Po zmianie aplikacji PBN (tokeny skasowane) cofnięcie migracji nie
    może zostawić w starej kolumnie tokenu sprzed wdrożenia."""
    BppUser.objects.filter(pk=konto.pk).update(stary_pbn_token="sprzed-wdrozenia")
    migracja.oddaj_tokeny(None, _SchemaEditor())
    konto = BppUser.objects.get(pk=konto.pk)
    assert konto.stary_pbn_token == ""
    assert konto.stary_pbn_token_updated is None


@pytest.mark.django_db
def test_migracja_wsteczna_przy_kilku_uczelniach_niczego_nie_zgaduje(
    konto, uczelnia, druga_uczelnia
):
    """Stratne z założenia: jedna kolumna nie pomieści tokenów dwóch
    aplikacji PBN — stara kolumna zostaje, jaka była."""
    BppUser.objects.filter(pk=konto.pk).update(stary_pbn_token="sprzed")
    konto.zapisz_pbn_token(uczelnia, "a")
    konto.zapisz_pbn_token(druga_uczelnia, "b")
    migracja.oddaj_tokeny(None, _SchemaEditor())
    assert BppUser.objects.get(pk=konto.pk).stary_pbn_token == "sprzed"


# --- data tokenu -----------------------------------------------------------


@pytest.mark.django_db
def test_jawne_none_jako_data_zostaje_bez_daty(konto, uczelnia):
    """Przeniesienie tokenu bez daty nie może go odmłodzić do „teraz”."""
    konto.zapisz_pbn_token(uczelnia, "t", None)
    assert konto.pbn_token_updated_dla(uczelnia) is None
    assert not konto.pbn_token_possibly_valid(uczelnia)


@pytest.mark.django_db
def test_domyslna_data_to_teraz(konto, uczelnia):
    konto.zapisz_pbn_token(uczelnia, "t")
    assert konto.pbn_token_possibly_valid(uczelnia)


# --- uczelnia: zapis, kosz --------------------------------------------------


@pytest.mark.django_db
def test_zapis_czesciowy_starej_instancji_nie_kasuje_tokenow(konto, uczelnia):
    """Proces z nieaktualną instancją uczelni (sprzed zmiany aplikacji PBN)
    zapisuje inne pole — tokeny wydane przez NOWĄ aplikację zostają."""
    stara = Uczelnia.objects.get(pk=uczelnia.pk)
    uczelnia.pbn_app_name = "BPP@NOWA"
    uczelnia.save()
    konto.zapisz_pbn_token(uczelnia, "token-nowej-aplikacji")

    stara.nazwa = "Nowa nazwa"
    stara.save(update_fields=["nazwa"])

    konto.odswiez_tokeny_pbn()
    assert konto.pbn_token_dla(uczelnia) == "token-nowej-aplikacji"


@pytest.mark.django_db
def test_koncowy_ukosnik_w_adresie_api_nie_zmienia_aplikacji(konto, uczelnia):
    Uczelnia.objects.filter(pk=uczelnia.pk).update(
        pbn_api_root="https://pbn.example.org"
    )
    uczelnia.refresh_from_db()
    konto.zapisz_pbn_token(uczelnia, "t")

    uczelnia.pbn_api_root = "https://pbn.example.org/"
    uczelnia.save()

    konto.odswiez_tokeny_pbn()
    assert konto.pbn_token_dla(uczelnia) == "t"


@pytest.mark.django_db
def test_token_nie_blokuje_kosza_uczelni_i_przetrwa_przywrocenie(
    konto, uczelnia, druga_uczelnia
):
    konto.zapisz_pbn_token(druga_uczelnia, "t")

    druga_uczelnia.delete()
    druga_uczelnia = Uczelnia.global_objects.get(pk=druga_uczelnia.pk)
    druga_uczelnia.restore()

    konto.odswiez_tokeny_pbn()
    assert konto.pbn_token_dla(druga_uczelnia) == "t"


# --- kolejka eksportu: dla_uczelni ------------------------------------------


@pytest.mark.django_db
def test_kolejka_jednej_uczelni_bez_wpisow_uczelni_w_koszu(
    konto, uczelnia, druga_uczelnia
):
    from bpp.models import Wydawnictwo_Ciagle
    from pbn_export_queue.models import PBN_Export_Queue

    wlasny, legacy, z_kosza = (
        baker.make(
            PBN_Export_Queue,
            zamowil=konto,
            uczelnia=u,
            rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        )
        for u in (uczelnia, None, druga_uczelnia)
    )
    druga_uczelnia.delete()  # do kosza — została jedna aktywna

    widoczne = set(PBN_Export_Queue.objects.dla_uczelni(uczelnia))
    assert widoczne == {wlasny, legacy}


# --- strażnik -------------------------------------------------------------

#: Pliki, w których nazwa ``pbn_token`` występuje świadomie: zdalny skrypt
#: dla starych serwerów (atrybut ich modelu), formaty JSON i lista kluczy
#: maskowanych w Sentry, komenda testowa Sentry.
DOZWOLONE = {
    "pbn_api/konfiguracja_z_serwera.py",
    "django_bpp/settings/base.py",
    "bpp/management/commands/test_sentry.py",
}

#: Odczyt/zapis starego pola jako atrybutu albo ``getattr(..., "pbn_token")``
#: — po przejściu na tokeny osobne dla każdej uczelni to cichy błąd
#: (``getattr`` z domyślną wartością zwracałby „niezalogowany”).
WZORZEC = re.compile(
    r"\.pbn_token\b(?!_)|\.pbn_token_updated\b|getattr\([^)]*[\"']pbn_token[\"']"
    r"|pbn_token_possibly_valid\(\)|\bpbn_token=\"[^\"]"
)


def test_kod_nie_uzywa_starego_pola_pbn_token():
    src = Path(__file__).resolve().parents[2]
    znalezione = []
    for plik in src.rglob("*.py"):
        wzgledna = plik.relative_to(src).as_posix()
        if "/migrations/" in wzgledna or wzgledna in DOZWOLONE:
            continue
        if wzgledna == "bpp/tests/test_pbn_token_per_uczelnia.py":
            continue
        for nr, linia in enumerate(plik.read_text(encoding="utf-8").splitlines(), 1):
            if WZORZEC.search(linia):
                znalezione.append(f"{wzgledna}:{nr}: {linia.strip()}")
    assert znalezione == [], "\n".join(znalezione)
