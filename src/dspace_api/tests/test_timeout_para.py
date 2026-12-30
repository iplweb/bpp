"""BPP-6C: limit czasu podany jako para ``(połączenie, odczyt)``.

Importer publikacji pyta repozytorium DSpace uczelni o DOI z limitem czasu
w postaci pary (``IMPORTER_DRUGIE_ZRODLO_TIMEOUT``, domyślnie ``(5, 15)``).
Wyszukiwarka liczyła z niego termin całego zapytania jako ``2 * timeout``,
co dla pary dawało krotkę i ``TypeError`` w kliencie HTTP — repozytorium nie
było sprawdzane przy żadnym imporcie.
"""

from unittest import mock

import pytest

from dspace_api.tests.odpowiedz import odpowiedz_json
from dspace_api.wyszukiwanie import PublicznyKlientDSpace, _termin_zapytania
from importer_publikacji.zrodla import DOMYSLNY_TIMEOUT_DRUGIEGO_ZRODLA

API = "https://repozytorium.uczelnia.test/server/api"
PUSTY_WYNIK = {"_embedded": {"searchResult": {"_embedded": {"objects": []}}}}


def test_wyszukiwanie_z_limitem_czasu_jako_para():
    session = mock.Mock()
    session.get.return_value = odpowiedz_json(PUSTY_WYNIK)
    klient = PublicznyKlientDSpace(
        API, session=session, timeout=DOMYSLNY_TIMEOUT_DRUGIEGO_ZRODLA
    )

    assert klient.szukaj_po_doi("10.1234/bpp-6c") == []

    assert session.get.call_count == 1
    # Para dociera do połączenia jako para (osobny limit na połączenie
    # i na odczyt), przycięta najwyżej do terminu całego zapytania.
    assert session.get.call_args.kwargs["timeout"] == (5, 15)


@pytest.mark.parametrize(
    "timeout,termin",
    [(30, 60), (2.5, 5.0), ((5, 15), 40), ([5, 15], 40), ((None, 15), 30)],
)
def test_termin_zapytania(timeout, termin):
    assert _termin_zapytania(timeout) == termin
