"""Centralna bramka autoryzacji dla operacji redaktorskich (wprowadzanie
danych).

Problem, który to zamyka: w wielu widokach ``login_required`` /
``LoginRequiredMixin`` było traktowane jak uprawnienie redaktorskie. Samo
zalogowanie to jednak *uwierzytelnienie*, nie *autoryzacja* — zwykłe konto
(bez ``is_staff``, bez grup) mogło wywoływać operacje mutujące dane globalne.

Jedno źródło prawdy, domyślnie odmawiające dostępu, w trzech formach:

- :func:`moze_wprowadzac_dane` — predykat (superuser LUB grupa
  ``GR_WPROWADZANIE_DANYCH``),
- :class:`WprowadzanieDanychRequiredMixin` — dla widoków klasowych,
- :func:`wprowadzanie_danych_wymagane` — dekorator dla widoków funkcyjnych.

Semantyka statusów (celowo, spójnie w mixinie i dekoratorze):

- anonim → 302 na stronę logowania (kontrakt ``LoginRequiredMixin``),
- zalogowany-bez-uprawnień → 403 (``PermissionDenied``),
- uprawniony → normalna odpowiedź widoku.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.urls import URLPattern, URLResolver

from bpp.const import GR_INDEKS_AUTOROW, GR_WPROWADZANIE_DANYCH

_KOMUNIKAT = "Brak uprawnień do wprowadzania danych."


def moze_wprowadzac_dane(user) -> bool:
    """Czy ``user`` ma pełne uprawnienia redaktorskie: superuser lub członek
    grupy ``GR_WPROWADZANIE_DANYCH``. Anonim / zwykły użytkownik → ``False``."""
    return bool(
        user.is_authenticated
        and user.is_active
        and (
            user.is_superuser
            or user.groups.filter(name=GR_WPROWADZANIE_DANYCH).exists()
        )
    )


def ma_dostep_do_uczelni(user, uczelnia) -> bool:
    """Czy ``user`` ma dostęp do ``uczelnia`` wg ``accessible_uczelnie``.

    Konwencja jak w ``SiteResolutionMiddleware``: superużytkownik — zawsze;
    puste ``accessible_uczelnie`` — brak ograniczenia (wszystkie uczelnie);
    ``uczelnia is None`` — nie ma czego sprawdzać."""
    if uczelnia is None or user.is_superuser:
        return True
    dostepne = user.accessible_uczelnie.all()
    return not dostepne.exists() or dostepne.filter(pk=uczelnia.pk).exists()


def moze_korzystac_z_podpowiedzi_zgloszen(request) -> bool:
    """Czy oglądający ``request`` może korzystać z podpowiedzi formularza
    zgłaszania publikacji (jednostka, dyscyplina autora).

    Redaktor (``moze_wprowadzac_dane``) — zawsze. Pozostali — tylko gdy
    uczelnia udostępnia im formularz zgłaszania prac (ta sama reguła, co
    ``Zgloszenie_PublikacjiWizard``). Bez ustalonej uczelni — dostęp jak
    dotąd (instalacje bez skonfigurowanej uczelni).
    """
    from bpp.models import Uczelnia

    if moze_wprowadzac_dane(request.user):
        return True
    uczelnia = Uczelnia.objects.get_for_request(request)
    if uczelnia is None:
        return True
    return uczelnia.sprawdz_uprawnienie(
        "formularz_zglaszania_publikacji", request, ignoruj_grupe="ignoruj_grupe"
    )


class WprowadzanieDanychRequiredMixin(LoginRequiredMixin):
    """Mixin dla CBV: anonim → login redirect; zalogowany-bez-uprawnień → 403.

    Kolejność ma znaczenie: dla anonima delegujemy do ``LoginRequiredMixin``
    (przekierowanie na login), a dopiero dla zalogowanych, ale bez uprawnień,
    podnosimy ``PermissionDenied`` (403).
    """

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not moze_wprowadzac_dane(request.user):
            raise PermissionDenied(_KOMUNIKAT)
        return super().dispatch(request, *args, **kwargs)


def wprowadzanie_danych_wymagane(view_func):
    """Dekorator dla FBV z tą samą semantyką co
    :class:`WprowadzanieDanychRequiredMixin`."""

    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not moze_wprowadzac_dane(request.user):
            raise PermissionDenied(_KOMUNIKAT)
        return view_func(request, *args, **kwargs)

    return _wrapped


def group_required(group_name):
    """Dekorator widoku: wymaga członkostwa w grupie ``group_name``.

    Anonim → przekierowanie na logowanie (z powrotem przez ``next``),
    zalogowany bez grupy → 403 (``PermissionDenied``), superuser przechodzi
    zawsze. Dla widoków klasowych:
    ``@method_decorator(group_required(...), name="dispatch")``.
    """

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            if (
                not request.user.is_superuser
                and not request.user.groups.filter(name=group_name).exists()
            ):
                raise PermissionDenied("Nie masz uprawnień do dostępu do tej strony")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def wymagaj_wprowadzania_danych_dla_urlpatterns(urlpatterns):
    """Owija (rekurencyjnie, in-place) każdy wzorzec URL dekoratorem
    :func:`wprowadzanie_danych_wymagane`.

    Służy do bramkowania *całej* aplikacji redaktorskiej na poziomie URLconf —
    dzięki temu każdy nowy widok jest chroniony domyślnie, bez pamiętania o
    dekoratorze na pojedynczej funkcji. Zwraca tę samą listę (dla wygody
    ``urlpatterns = wymagaj_...([...])``).
    """
    for wzorzec in urlpatterns:
        if isinstance(wzorzec, URLResolver):
            wymagaj_wprowadzania_danych_dla_urlpatterns(wzorzec.url_patterns)
        elif isinstance(wzorzec, URLPattern) and wzorzec.callback is not None:
            wzorzec.callback = wprowadzanie_danych_wymagane(wzorzec.callback)
    return urlpatterns


_KOMUNIKAT_INDEKS_AUTOROW = "Brak uprawnień do indeksu autorów."


def moze_edytowac_indeks_autorow(user) -> bool:
    """Czy ``user`` może zmieniać indeks autorów (np. przez importer autorów
    PBN): superuser albo członek grupy ``GR_WPROWADZANIE_DANYCH`` lub
    ``GR_INDEKS_AUTOROW``. Anonim / zwykły użytkownik → ``False``."""
    return bool(
        user.is_authenticated
        and user.is_active
        and (
            user.is_superuser
            or user.groups.filter(
                name__in=[GR_WPROWADZANIE_DANYCH, GR_INDEKS_AUTOROW]
            ).exists()
        )
    )


def indeks_autorow_wymagany(view_func):
    """Dekorator dla FBV/CBV (``as_view()``): anonim → login redirect,
    zalogowany bez :func:`moze_edytowac_indeks_autorow` → 403."""

    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not moze_edytowac_indeks_autorow(request.user):
            raise PermissionDenied(_KOMUNIKAT_INDEKS_AUTOROW)
        return view_func(request, *args, **kwargs)

    return _wrapped


def wymagaj_indeksu_autorow_dla_urlpatterns(urlpatterns):
    """Jak :func:`wymagaj_wprowadzania_danych_dla_urlpatterns`, ale z bramką
    :func:`indeks_autorow_wymagany`."""
    for wzorzec in urlpatterns:
        if isinstance(wzorzec, URLResolver):
            wymagaj_indeksu_autorow_dla_urlpatterns(wzorzec.url_patterns)
        elif isinstance(wzorzec, URLPattern) and wzorzec.callback is not None:
            wzorzec.callback = indeks_autorow_wymagany(wzorzec.callback)
    return urlpatterns


#: Komunikat dla konta, którego powiązanie z autorem dobrano automatycznie
#: (``BppUser.autor_potwierdzony`` = ``False``).
KOMUNIKAT_AUTOR_NIEPOTWIERDZONY = (
    "Powiązanie Twojego konta z autorem czeka na potwierdzenie przez "
    "administratora kont. Do tego czasu nie możesz edytować strony autora "
    "ani oglądać jego metryk."
)


def wymaga_potwierdzenia_powiazania_z_autorem(user, request=None) -> bool:
    """Czy prawa autora (strona autora, oryginał zdjęcia, metryki autora)
    wymagają POTWIERDZONEGO powiązania konta z autorem.

    Decyduje ``Uczelnia.wymagaj_potwierdzenia_powiazania_z_autorem``:

    - żadna uczelnia nie wymaga potwierdzenia → nie (zachowanie domyślne),
    - uczelnia z żądania wymaga → tak,
    - nie da się ustalić uczelni (brak żądania, nieznana domena na
      instalacji wielouczelnianej) → tak, bo któraś uczelnia wymaga,
    - uczelnia z żądania nie wymaga, ale autor jest (lub był) związany
      z jednostką uczelni, która wymaga (aktualna jednostka albo
      ``Autor_Jednostka``, jak w ``AutorQuerySet.autorzy_uczelni``) → tak.
      Inaczej wejście przez domenę innej uczelni omijałoby ustawienie
      uczelni autora.

    Wynik jest zapamiętywany na czas żądania (osobno dla każdego autora —
    dopasowanie przy wejściu może powiązać konto z autorem w trakcie)."""
    autor_id = getattr(user, "autor_id", None)
    zapamietane = None
    if request is not None:
        zapamietane = request.__dict__.setdefault(
            "_bpp_wymaga_potwierdzenia_autora", {}
        )
        if autor_id in zapamietane:
            return zapamietane[autor_id]

    from bpp.models import Autor, Uczelnia

    wymagajace = Uczelnia.objects.filter(
        wymagaj_potwierdzenia_powiazania_z_autorem=True
    )
    if not wymagajace.exists():
        wynik = False
    else:
        uczelnia = (
            Uczelnia.objects.get_for_request(request) if request is not None else None
        )
        if uczelnia is None or uczelnia.wymagaj_potwierdzenia_powiazania_z_autorem:
            wynik = True
        else:
            wynik = autor_id is not None and any(
                # Ta sama definicja afiliacji co na publicznych stronach
                # (``autorzy_uczelni``): aktualna jednostka ALBO przypisanie
                # ``Autor_Jednostka``, bez jednostek sztucznych. Samo
                # ``Autor_Jednostka`` przepuszczało autora, którego z uczelnią
                # wymagającą potwierdzenia łączy tylko ``aktualna_jednostka``.
                # ``global_objects`` — autor w koszu też się liczy (fail-closed).
                Autor.global_objects.filter(pk=autor_id)
                .autorzy_uczelni(wymagajaca)
                .exists()
                for wymagajaca in wymagajace
            )

    if zapamietane is not None:
        zapamietane[autor_id] = wynik
    return wynik


def potwierdzony_autor_id(user, request=None):
    """``autor_id`` konta, jeżeli powiązanie z autorem daje prawa autora.

    Powiązanie dobrane automatycznie (po e-mailu albo imieniu i nazwisku)
    daje prawa autora tylko wtedy, gdy uczelnia nie wymaga potwierdzenia
    (:func:`wymaga_potwierdzenia_powiazania_z_autorem`); dane, po których
    się dopasowuje, edytuje więcej osób niż administrator kont. Brak autora
    albo wymagane, a niepotwierdzone powiązanie — ``None``."""
    autor_id = getattr(user, "autor_id", None)
    if autor_id is None:
        return None
    if getattr(user, "autor_potwierdzony", False):
        return autor_id
    if wymaga_potwierdzenia_powiazania_z_autorem(user, request):
        return None
    return autor_id


def autor_czeka_na_potwierdzenie(user, request=None) -> bool:
    """Konto ma powiązanego autora, ale powiązanie nie daje jeszcze praw
    autora (uczelnia wymaga potwierdzenia, a go nie ma)."""
    return (
        getattr(user, "autor_id", None) is not None
        and potwierdzony_autor_id(user, request) is None
    )
