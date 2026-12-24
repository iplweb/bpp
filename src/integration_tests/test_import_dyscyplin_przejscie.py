"""Import dyscyplin z XLS: strona sama przechodzi dalej po każdym etapie.

Zadania Celery wykonuje tu serwer testowy (tryb „eager”), a przekierowanie
idzie prawdziwą drogą: powiadomienie w bazie → Redis → gniazdo → przeglądarka.
"""

import re
from pathlib import Path

import openpyxl
import pytest
from channels_broadcast.core import convert_obj_to_channel_name
from channels_broadcast.models import Notification
from django.contrib.auth.models import Group
from django.urls import reverse
from model_bakery import baker
from playwright.sync_api import Page, expect

import import_dyscyplin
from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import Autor_Dyscyplina
from import_dyscyplin.models import Import_Dyscyplin

PLIK = Path(import_dyscyplin.__file__).parent / "tests" / "test1.xlsx"
STAN = Import_Dyscyplin.STAN
CZAS = 20000


@pytest.fixture
def strona(preauth_page: Page, uczelnia, channels_live_server):
    """Strona redaktora (nie superużytkownika) + lista wczytanych adresów."""
    preauth_page.authorized_user.groups.add(
        Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0]
    )
    preauth_page.adres = lambda nazwa, *args: (
        channels_live_server.url + reverse(f"import_dyscyplin:{nazwa}", args=args)
    )
    preauth_page.wczytane = []
    preauth_page.on(
        "framenavigated",
        lambda ramka: (
            ramka == preauth_page.main_frame and preauth_page.wczytane.append(ramka.url)
        ),
    )
    return preauth_page


def _wyslij_plik(page, plik):
    page.goto(page.adres("create"))
    page.locator("input[type=file][name=plik]").set_input_files(plik)
    page.locator("form:has([name=plik]) [type=submit]").click()


def _sprawdz_ze_strona_stoi(page):
    """Żadnych dalszych przekierowań i nic, co by je wywołało później."""
    ile = len(page.wczytane)
    page.wait_for_timeout(3000)
    assert page.wczytane[ile:] == []
    assert not Notification.objects.unacknowledged().exists()


@pytest.mark.django_db(transaction=True)
def test_caly_import_bez_odswiezania(strona: Page, autor_jan_kowalski, dyscyplina1):
    page = strona
    _wyslij_plik(page, PLIK)

    # Etap 1: odczytanie kolumn → formularz kolumn.
    page.wait_for_url(re.compile("/okresl-kolumny/"), timeout=CZAS)
    _sprawdz_ze_strona_stoi(page)

    # Etap 2: analiza pliku.
    page.get_by_role("button", name="Zatwierdź i przejdź dalej").click()
    page.wait_for_url(re.compile(r"/detail/\d+/\?notification=1"), timeout=CZAS)
    integruj = page.locator("[data-integrate-action]")
    expect(integruj).to_be_visible(timeout=CZAS)
    _sprawdz_ze_strona_stoi(page)

    # Etap 3: integracja.
    page.once("dialog", lambda d: d.accept())
    integruj.click()
    expect(page.locator("#panel3")).to_be_visible(timeout=CZAS)
    expect(page.locator("body")).to_contain_text("Stan: zintegrowany")
    _sprawdz_ze_strona_stoi(page)
    assert Autor_Dyscyplina.objects.filter(autor=autor_jan_kowalski).exists()


@pytest.mark.django_db(transaction=True)
def test_zadanie_skonczone_przed_podlaczeniem_przegladarki(strona: Page):
    page = strona
    imp = baker.make(Import_Dyscyplin, owner=page.authorized_user, stan=STAN.NOWY)
    adres = page.adres("detail", imp.pk)
    podlaczenia = []

    def zakoncz_i_podlacz(gniazdo):
        # Strona już wczytana, gniazdo jeszcze nie: zadanie właśnie się kończy
        # i nikt nie słucha.
        if not podlaczenia:
            Import_Dyscyplin.objects.filter(pk=imp.pk).update(stan=STAN.ZINTEGROWANY)
            Notification.objects.create(
                channel_name=convert_obj_to_channel_name(imp),
                values={"url": f"{adres}?notification=1"},
            )
        podlaczenia.append(gniazdo)
        gniazdo.connect_to_server()

    page.route_web_socket(re.compile("/asgi/notifications/"), zakoncz_i_podlacz)
    page.route("**/api/stworz-kolumny/**", lambda r: r.fulfill(json={"status": "ok"}))

    page.goto(adres)

    page.wait_for_url(f"{adres}?notification=1", timeout=CZAS)
    expect(page.locator("#panel3")).to_be_visible(timeout=CZAS)
    _sprawdz_ze_strona_stoi(page)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "stan, widok",
    [
        (STAN.OKRESLANIE_OPCJI_IMPORTU, "okresl_kolumny"),
        (STAN.ZINTEGROWANY, "detail"),
    ],
)
def test_zalegle_powiadomienia_nie_ruszaja_strony(strona: Page, stan, widok):
    page = strona
    imp = baker.make(Import_Dyscyplin, owner=page.authorized_user, stan=stan)
    for _ in range(3):
        Notification.objects.create(
            channel_name=convert_obj_to_channel_name(imp),
            values={"url": page.adres("detail", imp.pk) + "?notification=1"},
        )

    page.goto(page.adres(widok, imp.pk))

    _sprawdz_ze_strona_stoi(page)
    assert page.url == page.adres(widok, imp.pk)


@pytest.mark.django_db(transaction=True)
def test_nieudane_zadanie_nie_zapetla_strony(strona: Page, tmp_path):
    """Nagłówek dłuższy niż pole w bazie: błąd bazy cofa zapis stanu, więc import
    zostaje „nowy” — a w tym stanie strona sama zleca zadanie."""
    page = strona
    skoroszyt = openpyxl.load_workbook(PLIK)
    arkusz = skoroszyt.active
    arkusz.cell(1, arkusz.max_column + 1).value = "x" * 300
    plik = tmp_path / "dlugi_naglowek.xlsx"
    skoroszyt.save(plik)

    _wyslij_plik(page, plik)

    page.wait_for_url(re.compile(r"/detail/\d+/\?notification=1"), timeout=CZAS)
    expect(page.locator(".callout.alert")).to_contain_text("Nie udało się przetworzyć")
    assert Import_Dyscyplin.objects.get().stan == STAN.NOWY
    _sprawdz_ze_strona_stoi(page)
