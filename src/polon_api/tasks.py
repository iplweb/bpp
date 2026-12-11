from django.contrib.auth import get_user_model

from bpp.zglaszanie_bledow import capture_exception
from django_bpp.celery_tasks import app


@app.task
def pobierz_dane_polon(polaczenie_id, rodzaje=None, uzytkownik_id=None):
    """Zadanie w tle: zrzut danych z API POL-on dla jednego połączenia.

    Przebieg i błędy poszczególnych rodzajów danych są zapisywane
    w ``PolonPobranie`` (widoczne w panelu).
    """
    from polon_api.models import PolonPolaczenie
    from polon_api.pobieranie import pobierz_wszystko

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
    except Exception:
        capture_exception()
        raise
    return [
        (str(rodzaj), getattr(wynik, "liczba_rekordow", None) or str(wynik))
        for rodzaj, wynik in wyniki
    ]
