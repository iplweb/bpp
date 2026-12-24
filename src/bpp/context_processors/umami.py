from django.conf import settings

#: Widoki, których odsłony liczymy. Lista DOZWOLONYCH, nie zakazanych: nowa
#: strona nie jest liczona, dopóki ktoś jej tu świadomie nie dopisze. Dzięki
#: temu adresy z tokenami (reset hasła, linki jednorazowe), logowanie,
#: zgłoszenia i panel administracyjny nigdy nie trafią do statystyk. Wyników
#: wyszukiwania też nie ma — ich tytuł bywa wpisany przez użytkownika.
LICZONE_WIDOKI = frozenset(
    {
        "root",
        "licencje",
        "bpp-multiseek-index",
        "osiagniecia_artystyczne:szczegoly",
        "bpp:root",
        "bpp:browse_artykul",
        "bpp:browse_autor",
        "bpp:browse_autor_powiazania",
        "bpp:browse_autor_powiazania_3d",
        "bpp:browse_autorzy",
        "bpp:browse_autorzy_literka",
        "bpp:browse_deklaracja_dostepnosci",
        "bpp:browse_jednostka",
        "bpp:browse_jednostki",
        "bpp:browse_jednostki_literka",
        "bpp:browse_lata",
        "bpp:browse_praca",
        "bpp:browse_praca_by_slug",
        "bpp:browse_praca_old",
        "bpp:browse_praca_pelny_rekord",
        "bpp:browse_rekord",
        "bpp:browse_rok",
        "bpp:browse_uczelnia",
        "bpp:browse_ulatwienia_dostepu",
        "bpp:browse_wydawca",
        "bpp:browse_wydawca_pk",
        "bpp:browse_wydawcy",
        "bpp:browse_wydawcy_literka",
        "bpp:browse_wydzial",
        "bpp:browse_wydzialy",
        "bpp:browse_wydzialy_literka",
        "bpp:browse_zrodla",
        "bpp:browse_zrodla_literka",
        "bpp:browse_zrodlo",
        "bpp:ranking-autorow",
        "bpp:ranking_autorow_formularz",
    }
)


def umami(request):
    """Dane licznika odsłon (Umami) dla szablonu ``umami.html``.

    Pusty słownik = strona nie jest liczona. Liczymy tylko niezalogowanych
    i tylko widoki z :data:`LICZONE_WIDOKI`, gdy instalacja ma identyfikator
    strony w Umami, a uczelnia nie wyłączyła statystyk.
    """
    if not (settings.UMAMI_ENABLED and settings.UMAMI_WEBSITE_ID):
        return {}

    uczelnia = getattr(request, "_uczelnia", None)
    if uczelnia is None or not uczelnia.licz_odslony:
        return {}

    dopasowanie = getattr(request, "resolver_match", None)
    if dopasowanie is None or dopasowanie.view_name not in LICZONE_WIDOKI:
        return {}

    user = getattr(request, "user", None)
    if user is None or user.is_authenticated:
        return {}

    return {
        "UMAMI": {
            "website_id": settings.UMAMI_WEBSITE_ID,
            "script_url": settings.UMAMI_SCRIPT_URL,
        }
    }
