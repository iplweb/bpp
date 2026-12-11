import logging

from bpp.zglaszanie_bledow import capture_exception
from django_bpp.celery_tasks import app

logger = logging.getLogger(__name__)


@app.task
def pobierz_dane_polon(uzytkownik_id, rodzaje=None):
    """Zadanie w tle: pobranie danych z API POL-on tokenem użytkownika
    ``uzytkownik_id`` (do uczelni powiązanej z instytucją jego tokena).

    Przebieg i błędy poszczególnych rodzajów danych są zapisywane
    w ``PolonPobranie`` (widoczne w panelu).
    """
    from polon_api.models import NiegotowePolaczenie, PolonToken
    from polon_api.pobieranie import PobieranieJuzTrwa, pobierz_wszystko

    token = (
        PolonToken.objects.select_related("uczelnia", "uzytkownik")
        .filter(uzytkownik_id=uzytkownik_id)
        .first()
    )
    if token is None:
        komunikat = f"Użytkownik {uzytkownik_id} nie jest połączony z POL-on."
        logger.warning("%s", komunikat)
        return komunikat
    try:
        wyniki = pobierz_wszystko(token, rodzaje=rodzaje)
    except (PobieranieJuzTrwa, NiegotowePolaczenie) as e:
        # Nie błąd programu: drugie zlecenie w trakcie pierwszego albo token
        # wygasł / instytucja niezgodna między zleceniem a startem zadania.
        logger.info("%s", e)
        return str(e)
    except Exception:
        capture_exception()
        raise
    return [
        (str(rodzaj), getattr(wynik, "liczba_rekordow", None) or str(wynik))
        for rodzaj, wynik in wyniki
    ]
