import logging

from django.contrib.auth import get_user_model

from bpp.zglaszanie_bledow import capture_exception
from django_bpp.celery_tasks import app

logger = logging.getLogger(__name__)


@app.task
def pobierz_dane_polon(polaczenie_id, rodzaje=None, uzytkownik_id=None):
    """Zadanie w tle: zrzut danych z API POL-on dla jednego połączenia.

    Przebieg i błędy poszczególnych rodzajów danych są zapisywane
    w ``PolonPobranie`` (widoczne w panelu).
    """
    from polon_api.models import PolonPolaczenie
    from polon_api.pobieranie import PobieranieJuzTrwa, pobierz_wszystko

    polaczenie = PolonPolaczenie.objects.select_related("uczelnia").get(
        pk=polaczenie_id
    )
    uzytkownik = (
        get_user_model().objects.filter(pk=uzytkownik_id).first()
        if uzytkownik_id
        else None
    )
    try:
        wyniki = pobierz_wszystko(polaczenie, rodzaje=rodzaje, uzytkownik=uzytkownik)
    except PobieranieJuzTrwa as e:
        # Nie błąd: drugie zlecenie w trakcie pierwszego — pomijamy je.
        logger.info("%s", e)
        return str(e)
    except Exception:
        capture_exception()
        raise
    return [
        (str(rodzaj), getattr(wynik, "liczba_rekordow", None) or str(wynik))
        for rodzaj, wynik in wyniki
    ]
