"""FD 669: kolejka eksportu do PBN i przypomnienie o tokenie PBN po angielsku.

Wersja polska ma zostać po polsku — i to poprawną polszczyzną (dawniej
etykiety były bez polskich znaków: „Zakonczone pomyslnie”, „Odswiezaj”).
"""

import pytest
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.contrib.messages import get_messages
from django.contrib.messages.middleware import MessageMiddleware
from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory
from django.urls import reverse
from django.utils import translation
from model_bakery import baker

from bpp.context_processors.pbn_token_aktualny import (
    ZNACZNIK_KOMUNIKATU,
    pbn_token_aktualny,
)
from bpp.models import BppUser, Wydawnictwo_Ciagle
from pbn_export_queue.models import PBN_Export_Queue, RodzajBledu

KOMUNIKAT_HISTORII = (
    "2025-12-04 10:20:30.123456+00:00\n"
    "========\n"
    "Błąd wysyłki: HttpException 400\n"
)


def _pobierz(client, url, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    odpowiedz = client.get(url)
    assert odpowiedz.status_code == 200, url
    return odpowiedz.content.decode("utf-8")


@pytest.fixture
def kolejka(admin_user, wydawnictwo_ciagle):
    """Wpisy, przy których lista pokazuje wszystkie przyciski akcji."""
    baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        komunikat=KOMUNIKAT_HISTORII,
    )
    baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        rekord_do_wysylki=baker.make(Wydawnictwo_Ciagle),
        zakonczono_pomyslnie=None,
        retry_after_user_authorised=True,
        wysylke_podjeto=None,
        wysylke_zakonczono=None,
    )


@pytest.fixture
def wpis_z_bledem(admin_user, wydawnictwo_ciagle):
    from pbn_api.models.sentdata import SentData

    wpis = baker.make(
        PBN_Export_Queue,
        zamowil=admin_user,
        rekord_do_wysylki=wydawnictwo_ciagle,
        zakonczono_pomyslnie=False,
        rodzaj_bledu=RodzajBledu.TECHNICZNY,
        komunikat=KOMUNIKAT_HISTORII,
    )
    baker.make(
        SentData,
        content_type=ContentType.objects.get_for_model(wydawnictwo_ciagle),
        object_id=wydawnictwo_ciagle.pk,
        data_sent={"test": "data"},
        exception='(400, "/api/v1/publications", \'{"message": "Error"}\')',
        api_response_status=400,
    )
    return wpis


LISTA_EN = (
    "Completed (",
    "All errors (",
    "Content errors (",
    "Technical errors (records: ",
    ", entries: ",
    "In progress / pending (",
    "Excluded (",
    "Refresh every 5 seconds",
    "Reset",
    "Send visible records",
    "Resend technical errors (",
    "Send waiting (",
    "Start sending (",
    "Are you sure you want to send the visible records (max. 100)?",
    "Sent by",
    "Last update",
    "Attempts",
    "Actions",
)
LISTA_PL = (
    "Zakończone pomyślnie (",
    "Wszystkie błędy (",
    "Błędy merytoryczne (",
    "Błędy techniczne (rekordy: ",
    "W trakcie / oczekujące (",
    "Odświeżaj co 5 sekund",
    "Resetuj",
    "Wyślij widoczne rekordy",
    "Wyślij ponownie błędy techniczne (",
    "Obudź wysyłkę (",
    "Wysłał",
    "Liczba prób",
)
LISTA_STARE_PL = (
    "Zakonczone pomyslnie",
    "Wszystkie bledy",
    "Bledy merytoryczne",
    "Bledy techniczne",
    "oczekujace",
    "Odswiezaj",
    "Wyslij",
    "Wyslal",
    "Ilosc prob",
    "rekordow",
)


@pytest.mark.django_db
def test_lista_kolejki_po_angielsku(admin_client, uczelnia, kolejka):
    tresc = _pobierz(
        admin_client, reverse("pbn_export_queue:export-queue-list"), "en"
    )
    for tekst in LISTA_EN:
        assert tekst in tresc, tekst
    for tekst in LISTA_PL + LISTA_STARE_PL + ("Resetuj", "Akcje"):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_lista_kolejki_po_polsku_poprawna_polszczyzna(
    admin_client, uczelnia, kolejka
):
    tresc = _pobierz(
        admin_client, reverse("pbn_export_queue:export-queue-list"), "pl"
    )
    for tekst in LISTA_PL:
        assert tekst in tresc, tekst
    for tekst in LISTA_STARE_PL + ("Refresh every 5 seconds", "Content errors"):
        assert tekst not in tresc, tekst


DETALE_EN = (
    "PBN export details #",
    "Back to the list",
    "Basic information",
    "Sent by:",
    "Sending started:",
    "Attempts:",
    "Finished with an error",
    "Send to PBN",
    "Remove from queue",
    "Are you sure you want to remove this item from the queue?",
    "Report to PBN helpdesk",
    "Sent data JSON",
    "Copied to clipboard!",
    "Message history",
    "Toggle view (formatted/raw)",
    "4 December 2025, 10:20:30",
)
DETALE_PL = (
    "Szczegóły eksportu do PBN #",
    "Informacje podstawowe",
    "Wysyłkę podjęto:",
    "Liczba prób:",
    "Zakończono z błędem",
    "Wyślij do PBN",
    "Zgłoszenie do helpdesku PBN",
    "Skopiowano do schowka!",
    "Historia komunikatów",
    "Przełącz widok (sformatowany/surowy)",
    "4 grudnia 2025, 10:20:30",
)


@pytest.mark.django_db
def test_szczegoly_wpisu_po_angielsku(admin_client, uczelnia, wpis_z_bledem):
    url = reverse("pbn_export_queue:export-queue-detail", args=[wpis_z_bledem.pk])
    tresc = _pobierz(admin_client, url, "en")
    for tekst in DETALE_EN:
        assert tekst in tresc, tekst
    for tekst in DETALE_PL + ("Szczegoly eksportu", "Przelacz widok"):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_szczegoly_wpisu_po_polsku(admin_client, uczelnia, wpis_z_bledem):
    url = reverse("pbn_export_queue:export-queue-detail", args=[wpis_z_bledem.pk])
    tresc = _pobierz(admin_client, url, "pl")
    for tekst in DETALE_PL:
        assert tekst in tresc, tekst
    for tekst in ("Basic information", "Message history", "Szczegoly eksportu"):
        assert tekst not in tresc, tekst


@pytest.mark.django_db
def test_etykiety_bledu_pbn_po_angielsku():
    from pbn_export_queue.templatetags.pbn_queue_extras import format_pbn_error

    blad = (
        "pbn_api.exceptions.HttpException: (400, '/api/v1/publications', "
        '\'{"message": "Bad", "description": "Opis z PBN", '
        '"details": {"isbn": "zly"}}\')'
    )
    with translation.override("en"):
        wynik = format_pbn_error(blad)
    assert "<strong>Message:</strong>" in wynik
    assert "<strong>Description:</strong>" in wynik
    assert "<strong>Details:</strong>" in wynik
    # Treść z PBN zostaje bez zmian — to dane, nie tekst interfejsu.
    assert "Opis z PBN" in wynik
    with translation.override("pl"):
        assert "<strong>Wiadomość:</strong>" in format_pbn_error(blad)


# --- przypomnienie o tokenie PBN (context processor) ------------------------


def _request(uzytkownik):
    request = RequestFactory().get("/")
    request.user = uzytkownik
    SessionMiddleware(lambda r: None).process_request(request)
    MessageMiddleware(lambda r: None).process_request(request)
    return request


def _przypomnienia(request):
    komunikaty = [
        m
        for m in get_messages(request)
        if ZNACZNIK_KOMUNIKATU in (m.extra_tags or "").split()
    ]
    return [str(m.message) for m in komunikaty]


def _czekajace(uzytkownik, rekord, ile):
    # Jeden aktywny wpis na rekord — każdy kolejny wpis to inny rekord.
    for nr in range(ile):
        baker.make(
            PBN_Export_Queue,
            zamowil=uzytkownik,
            rekord_do_wysylki=rekord if nr == 0 else baker.make(Wydawnictwo_Ciagle),
            zakonczono_pomyslnie=None,
        )


def _wywolaj_dwa_razy(uzytkownik, jezyk):
    request = _request(uzytkownik)
    with translation.override(jezyk):
        pbn_token_aktualny(request)
        # Drugie wywołanie (np. kolejny szablon / kolejne żądanie przed
        # wyświetleniem) nie może dołożyć drugiego przypomnienia.
        pbn_token_aktualny(request)
        return _przypomnienia(request)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ile,oczekiwany",
    [
        (1, "1 record you edited is waiting to be sent to PBN, but you are "),
        (3, "3 records you edited are waiting to be sent to PBN, but you are "),
    ],
)
def test_przypomnienie_o_tokenie_po_angielsku(
    admin_user, uczelnia, wydawnictwo_ciagle, ile, oczekiwany
):
    _czekajace(admin_user, wydawnictwo_ciagle, ile)

    komunikaty = _wywolaj_dwa_razy(admin_user, "en")

    assert len(komunikaty) == 1, komunikaty
    assert oczekiwany in komunikaty[0]
    assert "not logged in to PBN for Testowa uczelnia." in komunikaty[0]
    assert "Click here to log in to PBN</a>" in komunikaty[0]
    assert "W kolejce" not in komunikaty[0]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ile,oczekiwany",
    [
        (1, "czeka 1 wyedytowany przez Ciebie rekord, ale"),
        (3, "czekają 3 wyedytowane przez Ciebie rekordy, ale"),
        (5, "czeka 5 wyedytowanych przez Ciebie rekordów, ale"),
    ],
)
def test_przypomnienie_o_tokenie_po_polsku(
    admin_user, uczelnia, wydawnictwo_ciagle, ile, oczekiwany
):
    _czekajace(admin_user, wydawnictwo_ciagle, ile)

    komunikaty = _wywolaj_dwa_razy(admin_user, "pl")

    assert len(komunikaty) == 1, komunikaty
    assert "W kolejce na wysłanie do PBN " + oczekiwany in komunikaty[0]
    assert "zalogowany/a do PBN dla uczelni Testowa uczelnia." in komunikaty[0]
    assert "Kliknij tutaj, aby autoryzować się w PBN</a>" in komunikaty[0]


@pytest.mark.django_db
def test_przypomnienie_nie_dubluje_sie_po_zmianie_jezyka(
    admin_user, uczelnia, wydawnictwo_ciagle
):
    """Przypomnienie dodane po polsku nie wraca drugi raz po przełączeniu
    strony na angielski (i odwrotnie) — rozpoznajemy je po znaczniku."""
    _czekajace(admin_user, wydawnictwo_ciagle, 2)
    request = _request(admin_user)
    with translation.override("pl"):
        pbn_token_aktualny(request)
    with translation.override("en"):
        pbn_token_aktualny(request)

    assert len(_przypomnienia(request)) == 1


@pytest.mark.django_db
def test_przypomnienie_o_tokenie_innego_konta(uczelnia, wydawnictwo_ciagle):
    wysylajacy = baker.make(BppUser, username="wysylajacy")
    redaktor = baker.make(
        BppUser, username="redaktor", przedstawiaj_w_pbn_jako=wysylajacy
    )
    _czekajace(redaktor, wydawnictwo_ciagle, 2)

    (en,) = _wywolaj_dwa_razy(redaktor, "en")
    assert (
        "2 records you edited are waiting to be sent to PBN, but wysylajacy, "
        "whose account you use to send to PBN, is not logged in to PBN for "
        "Testowa uczelnia. Remind this user to log in to PBN."
    ) == en

    (pl,) = _wywolaj_dwa_razy(redaktor, "pl")
    assert "czekają 2 wyedytowane przez Ciebie rekordy, ale wysylajacy," in pl
    assert "Przypomnij temu użytkownikowi, aby dokonał autoryzacji." in pl
    assert "Przypomij" not in pl


@pytest.mark.django_db
def test_przypomnienie_widoczne_na_stronie_po_angielsku(
    admin_client, uczelnia, admin_user, wydawnictwo_ciagle
):
    _czekajace(admin_user, wydawnictwo_ciagle, 2)
    tresc = _pobierz(admin_client, "/", "en")
    assert "2 records you edited are waiting to be sent to PBN" in tresc
    assert "W kolejce na wysłanie do PBN" not in tresc
