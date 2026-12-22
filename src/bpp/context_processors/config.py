from django.conf import settings
from django.urls import reverse
from django.utils.functional import SimpleLazyObject

# Tryb konfiguratora → domyślny tryb motywu (atrybut <html data-tryb-domyslny>).
_TRYB_Z_KONFIGU = {"automatyczny": "auto", "jasny": "jasny", "ciemny": "ciemny"}


def tryb_kolorow_domyslny(theme, uczelnia):
    """Co widać bez wyboru odwiedzającego: „jasny”, „ciemny” albo „auto”
    (wg ustawień systemu).

    Każdy motyw ma obie wersje; ta druga włącza się pigułką ☀ | ☾ na pasku
    menu (``<html data-tryb-kolorow>``). Domyślny tryb mówi pigułce, którą
    połówkę podświetlić bez wyboru i kiedy wybór oznacza „wróć do
    domyślnego” (tryb_kolorow_pigulka.html, _tryb-kolorow-przelacznik.scss).
    """
    from bpp.models.motyw_wlasny import MOTYW_WLASNY, MotywWlasny
    from django_bpp.motywy_z_konfiguracji import tryb_kolorow_motywu

    if theme == MOTYW_WLASNY:
        tryb = MotywWlasny.tryb_kolorow_dla(uczelnia.pk) if uczelnia else None
        return _TRYB_Z_KONFIGU.get(tryb, "jasny")
    if theme.endswith("-auto"):
        return "auto"
    if theme.endswith("-ciemny"):
        return "ciemny"
    return _TRYB_Z_KONFIGU.get(tryb_kolorow_motywu(theme), "jasny")


def przelacznik_trybu_kolorow(podglad_motywu, przymiarka):
    """Czy pokazać pigułkę ☀ | ☾ na pasku menu — zawsze, poza podglądem
    konfiguratora i przymiarką motywu (tam tryb wybiera konfigurator)."""
    return not (podglad_motywu or przymiarka)


def bpp_configuration(request):
    from bpp.favicon_wersja import wersja as favicon_wersja
    from bpp.konfigurator_dostep import moze_konfigurowac_wyglad
    from bpp.models.abstract import POLA_PUNKTACJI
    from bpp.models.motyw_wlasny import MOTYW_WLASNY, MotywWlasny
    from bpp.okolicznosci import dla_zadania as okolicznosc_dla_zadania
    from bpp.przymiarka_motywu import aktywna as przymiarka_aktywna

    uczelnia = getattr(request, "_uczelnia", None)
    if uczelnia and hasattr(uczelnia, "theme_name") and uczelnia.theme_name:
        theme = uczelnia.theme_name
    else:
        theme = settings.THEME_NAME

    # Motyw z konfiguratora wyglądu: CSS z bazy (bpp:motyw_wlasny_css),
    # dołączany w bare.html poza {% compress %}. Bez zapisanego motywu —
    # motyw domyślny.
    motyw_wlasny_url = None
    # Motyw sprzed przełącznika języka (FD 669) — bare.html dokłada wygląd
    # domyślny przełącznika, dopóki motyw nie zostanie przebudowany.
    motyw_bez_przelacznika_jezyka = False
    if theme == MOTYW_WLASNY:
        skrot = MotywWlasny.skrot_dla(uczelnia.pk) if uczelnia else None
        if skrot:
            motyw_wlasny_url = reverse("bpp:motyw_wlasny_css", args=(skrot,))
            motyw_bez_przelacznika_jezyka = MotywWlasny.bez_przelacznika_jezyka(skrot)
        else:
            theme = settings.THEME_NAME

    # Tryb podglądu konfiguratora wyglądu: strona w ramce konfiguratora
    # dostaje pusty <style>, do którego konfigurator wstawia skompilowany
    # motyw (bare.html). Tylko dla obsługi — zwykły użytkownik zawsze widzi
    # motyw uczelni.
    user = getattr(request, "user", None)
    podglad_motywu = bool(
        request is not None
        and "podglad_motywu" in request.GET
        and moze_konfigurowac_wyglad(user)
    ) or bool(getattr(request, "podglad_motywu", False))

    # Przymiarka (tylko ta sesja obsługi) wygrywa z motywem uczelni.
    przymiarka = przymiarka_aktywna(request) if request is not None else None
    if przymiarka:
        motyw_wlasny_url = reverse("bpp:motyw_przymiarka_css", args=(przymiarka,))
        # Przymiarkę buduje bieżący SCSS — przełącznik zna.
        motyw_bez_przelacznika_jezyka = False

    return {
        "TRYB_KOLOROW_PRZELACZNIK": przelacznik_trybu_kolorow(
            podglad_motywu, przymiarka
        ),
        "TRYB_KOLOROW_DOMYSLNY": tryb_kolorow_domyslny(theme, uczelnia),
        "PODGLAD_MOTYWU": podglad_motywu,
        # Żałoba, święta… (bare.html, base.html, top_bar.html). Leniwie: panel
        # administracyjny i fragmenty htmx jej nie pokazują.
        "OKOLICZNOSC": SimpleLazyObject(
            lambda: okolicznosc_dla_zadania(request, uczelnia, podglad_motywu)
        ),
        # Link „Konfigurator wyglądu” w menu „redagowanie” (top_bar.html).
        "MOZE_KONFIGUROWAC_WYGLAD": SimpleLazyObject(
            lambda: moze_konfigurowac_wyglad(user)
        ),
        # FD 697: „moje osiągnięcia artystyczne” w menu „konto” (top_bar.html).
        "ZGLASZANIE_OSIAGNIEC_ARTYSTYCZNYCH": SimpleLazyObject(
            lambda: bool(
                uczelnia is not None
                and request is not None
                and uczelnia.sprawdz_uprawnienie(
                    "formularz_zglaszania_osiagniec_artystycznych",
                    request,
                    "ignoruj_grupe",
                )
            )
        ),
        "PRZYMIARKA_MOTYWU": bool(przymiarka) and not podglad_motywu,
        "FAVICON_WERSJA": favicon_wersja(),
        "MOTYW_WLASNY_URL": motyw_wlasny_url,
        "MOTYW_BEZ_PRZELACZNIKA_JEZYKA": motyw_bez_przelacznika_jezyka,
        "THEME_NAME": "scss/" + theme + ".css",
        "THEME_NAME_RAW": theme,
        "ENABLE_NEW_REPORTS": settings.ENABLE_NEW_REPORTS,
        "MAX_NO_AUTHORS_ON_BROWSE_JEDNOSTKA_PAGE": settings.MAX_NO_AUTHORS_ON_BROWSE_JEDNOSTKA_PAGE,
        "BPP_POLA_PUNKTACJI": POLA_PUNKTACJI,
        "DJANGO_BPP_ENABLE_TEST_CONFIGURATION": getattr(
            settings, "DJANGO_BPP_ENABLE_TEST_CONFIGURATION", False
        ),
    }
