"""Dane testowe budowane raz na moduł — odpowiednik ``setUpTestData`` z Django.

pytest-django nie ma fikstury bazy o zasięgu modułu. Fikstura modułowa może
jednak sama otworzyć transakcję na czas modułu i w niej zbudować dane: atomic
każdego testu (fikstura ``db``) staje się w niej savepointem, więc rollback po
teście cofa tylko zmiany testu, a rollback na końcu modułu — same dane.
pytest-django pomija w zwykłych testach ``TestCase.setUpClass`` właśnie po to,
żeby dało się tak opakowywać testy transakcją wyższego zasięgu.

Użycie::

    @pytest.fixture(scope="module")
    def _dane_modulu(request, django_db_setup, django_db_blocker):
        yield from dane_na_modul(request, django_db_blocker, zbuduj_dane)

Ograniczenia (sprawdź, zanim użyjesz):

- W module NIE może być testów transakcyjnych (``transactional_db``, live
  server, ``django_db(transaction=True)``) — ich flush (TRUNCATE) czekałby na
  blokady otwartej transakcji. :func:`dane_na_modul` to sprawdza.
- Dane widzą WSZYSTKIE testy modułu, które biegną, póki fikstura żyje — także
  te, które jej nie biorą (pytest zwija fiksturę modułową dopiero po ostatnim
  teście modułu). Test liczący wiersze albo szukający obiektu po kluczu
  naturalnym (np. fikstura ``uczelnia`` po skrócie) dostanie cudze dane —
  takie testy trzymaj w innym module albo nadpisz w module fiksturę.
- Obiekty Pythona z fikstury modułowej są wspólne dla testów: test, który
  zmieni obiekt, zostawi go zmienionego w pamięci, choć rollback cofnie bazę.
  Daj testom świeże instancje (``_base_manager.get(pk=...)``) w lekkiej
  fiksturze o zasięgu funkcji.
- Stan poza bazą (cache Django/Redis, cache w pamięci procesu, pliki) nie
  jest cofany — ani po teście, ani po module.
- ``transaction.on_commit`` z budowania danych nigdy się nie wykona (commitu
  nie ma), tak jak w zwykłym teście ``db``.
"""

import sys

from fixtures.kolejnosc_xdist import transakcyjny


def dane_na_modul(request, django_db_blocker, zbuduj):
    """Generator dla fikstury ``scope="module"``: transakcja na czas modułu,
    w niej ``zbuduj()``; zwraca jego wynik, na końcu modułu rollback."""
    from django.db import transaction

    modul = request.node
    transakcyjne = [
        item.nodeid
        for item in request.session.items
        if item.getparent(type(modul)) is modul and transakcyjny(item)
    ]
    assert not transakcyjne, (
        "Dane modułowe w module z testami transakcyjnymi: "
        + ", ".join(transakcyjne[:3])
    )

    with django_db_blocker.unblock():
        atomic = transaction.atomic()
        atomic.__enter__()
        try:
            dane = zbuduj()
        except BaseException:
            atomic.__exit__(*sys.exc_info())
            raise
    try:
        yield dane
    finally:
        with django_db_blocker.unblock():
            transaction.set_rollback(True)
            atomic.__exit__(None, None, None)
