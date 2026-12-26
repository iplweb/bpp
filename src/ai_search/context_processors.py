from ai_search import ustawienia
from ai_search.config import is_configured


def ai_search_flags(request):
    """``AI_MENU``: co pokazać w menu uczelni, której stronę oglądamy.

    ``wyszukiwanie`` i ``czat``: czy uczelnia udostępnia daną funkcję;
    ``skonfigurowane``: czy AI jest gotowe do użycia. Gdy nie jest, pozycje menu
    prowadzą do ekranu z instrukcją konfiguracji.

    Funkcja, nie wartość: szablon woła ją tylko tam, gdzie jej używa (menu
    redaktorów), więc pozostałe strony nie płacą zapytaniem do bazy."""

    def menu():
        from bpp.models import Uczelnia

        with ustawienia.dla_uczelni(Uczelnia.objects.get_for_request(request)):
            biezace = ustawienia.biezace()
            dostepne = not biezace.wylaczone_przez_uczelnie
            return {
                "wyszukiwanie": dostepne and biezace.wyszukiwanie,
                "czat": dostepne and biezace.czat,
                "skonfigurowane": is_configured(),
            }

    return {"AI_MENU": menu}
