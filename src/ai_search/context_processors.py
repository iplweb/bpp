from ai_search import ustawienia
from ai_search.config import is_configured


def ai_search_flags(request):
    """``BPP_AI_SEARCH_CONFIGURED`` — czy wyszukiwanie AI jest GOTOWE do użycia
    w uczelni, której stronę oglądamy. Gdy nie, pozycja menu prowadzi do ekranu
    z instrukcją konfiguracji.

    Funkcja, nie wartość: szablon woła ją tylko tam, gdzie jej używa (menu
    redaktorów), więc pozostałe strony nie płacą zapytaniem do bazy."""

    def skonfigurowane():
        from bpp.models import Uczelnia

        with ustawienia.dla_uczelni(Uczelnia.objects.get_for_request(request)):
            return is_configured()

    return {"BPP_AI_SEARCH_CONFIGURED": skonfigurowane}
