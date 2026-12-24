"""Budowanie formularza multiwyszukiwarki ze stron przeglądania."""

import json

from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import RedirectView
from multiseek.logic import AND, OR, get_ordering_key_name
from multiseek.util import make_field
from multiseek.views import MULTISEEK_SESSION_KEY, MULTISEEK_SESSION_KEY_REMOVED

from bpp.multiseek_registry import (
    CharakterFormalnyQueryObject,
    CharakterOgolnyQueryObject,
    JednostkaNadrzednaQueryObject,
    JednostkaQueryObject,
    NazwiskoIImieQueryObject,
    RodzajWydawnictwaQueryObject,
    RokQueryObject,
    TypRekorduObject,
    WydawcaQueryObject,
    WydzialQueryObject,
    ZakresLatQueryObject,
    ZrodloQueryObject,
    registry,
)
from bpp.multiseek_registry.fields.constants import UNION_NONE
from bpp.util import sanitize_multiseek_title

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse


def zrob_box(values, name, qo, op=None):
    ret = []
    po = None
    for value in values:
        ret.append(make_field(qo, op or qo.ops[0], value, prev_op=po))
        po = OR
    return ret


def zrob_box_z_requestu(dct, name, qo, op=None):
    if dct.get(name):
        return zrob_box(dct.getlist(name), name, qo, op=op)
    return []


#: Zakres szerszy niż tyle lat to śmieci z POST — nie rozwijamy go na pola.
MAKS_ROZPIETOSC_ZAKRESU_LAT = 300


def _przedzialy_lat(request, zakres_qo):
    """``rok`` i ``zakres_lat`` z POST → posortowane przedziały ``(od, do)``.

    Przedziały nakładające się albo stykające scalamy: 2020 + 2022–2025
    + 2021 → 2020–2025. Niepoprawne wartości pomijamy (jak multiseek)."""
    przedzialy = []
    for rok in request.POST.getlist("rok"):
        try:
            przedzialy.append((int(rok), int(rok)))
        except ValueError:
            continue
    for z in request.POST.getlist("zakres_lat"):
        try:
            wartosc = zakres_qo.value_from_web(z)
        except ValueError:  # json.loads na śmieciach z POST
            wartosc = None
        if wartosc is None:
            continue
        od, do = sorted(wartosc)
        if do - od <= MAKS_ROZPIETOSC_ZAKRESU_LAT:
            przedzialy.append((od, do))

    scalone = []
    for od, do in sorted(przedzialy):
        if scalone and od <= scalone[-1][1] + 1:
            scalone[-1] = (scalone[-1][0], max(scalone[-1][1], do))
        else:
            scalone.append((od, do))
    return scalone


def zrob_box_lat(request):
    """Lata z POST (pojedyncze ``rok`` + zakresy ``zakres_lat=[od,do]``) jako
    JEDNA grupa łączona OR, chronologicznie — „2017 lub 2020–2024”, nie AND
    (pusty wynik). Kolejne lata i stykające się zakresy są „kompresowane” do
    jednego pola „Zakres lat”; samotny rok zostaje polem „Rok”.

    Zakresy produkuje selektor lat (zakres-lat.js) na stronach autora,
    jednostki i źródła. Gdy pole „Zakres lat” jest dla użytkownika ukryte
    w multiseeku, wszystko idzie jako pojedyncze lata — formularz
    z niewidocznym polem by się nie wczytał."""
    zakres_qo = ZakresLatQueryObject()
    przedzialy = _przedzialy_lat(request, zakres_qo)
    # Widoczność pola (zapytanie do bazy) sprawdzamy tylko, gdy jest zakres.
    zakres_widoczny = any(od != do for od, do in przedzialy) and zakres_qo.enabled(
        request
    )

    pola = []
    for od, do in przedzialy:
        if od == do or not zakres_widoczny:
            pola.extend((RokQueryObject, str(rok)) for rok in range(od, do + 1))
        else:
            pola.append((ZakresLatQueryObject, f"[{od},{do}]"))

    ret = []
    for qo, wartosc in pola:
        ret.append(make_field(qo, qo.ops[0], wartosc, prev_op=OR if ret else None))
    return ret


def zrob_formularz(*args, **extra):
    """Zwraca JSON formularza multiseeka dla sesji. ``extra`` (np. ``ordering``,
    ``report_type``) trafia obok ``form_data``."""
    ret = [None]

    prev_op = None

    for arg in [x for x in args if x]:
        if len(arg) > 1:
            lst = [prev_op]
            lst.extend(arg)
            ret.append(lst)
        else:
            arg[0]["prev_op"] = prev_op
            ret.append(arg[0])

        prev_op = AND

    return json.dumps({"form_data": ret, **extra})


def ustawienia_typu_raportu(request, raport):
    """``{"report_type": <indeks>}`` dla typu raportu o id ``raport`` — tylko
    gdy ten typ jest dostępny dla requestu (np. raporty niepubliczne
    anonim nie dostanie); w przeciwnym razie ``{}`` (domyślny typ)."""
    if not raport:
        return {}
    report_types = [x.id for x in registry.get_report_types(request)]
    if raport not in report_types:
        return {}
    return {"report_type": str(report_types.index(raport))}


def ustawienia_najnowszych_prac(request):
    """Rodzaj raportu „lista" + sortowanie po „utworzono" malejąco — dla
    przycisku „Przeglądaj najnowsze prace" ze strony głównej. Indeksy liczymy
    z rejestru (a nie na sztywno), bo lista raportów zależy od requestu."""
    report_types = [x.id for x in registry.get_report_types(request)]
    orderings = [x.field for x in registry.ordering]
    key, key_dir = get_ordering_key_name(0)
    return {
        "report_type": str(report_types.index("list")),
        "ordering": {key: str(orderings.index("utworzono")), key_dir: "1"},
    }


# Wartość pola ``cel`` w POST do ``BuildSearch``: przekieruj na listę wyników.
CEL_WYNIKI = "wyniki"


@never_cache
@require_GET
def token_build_search(request):
    """Token CSRF dla formularzy wysyłanych do ``BuildSearch``.

    Strony przeglądania (autor, jednostka, źródło, wydawca, uczelnia) są
    współdzielone przez ``cache_publiczny``, więc nie mogą nieść tokenu
    CSRF w HTML-u (token jednego odwiedzającego trafiłby do wszystkich,
    a bezpiecznik ``_ZAWIERA_CSRF`` wyrzuciłby stronę z cache'a). Skrypt
    ``token-wyszukiwania.js`` pobiera token stąd tuż przed wysłaniem
    formularza i dokleja go jako ``csrfmiddlewaretoken``. Odpowiedź jest
    ``never_cache`` — token (i ewentualne ciasteczko ``csrftoken``)
    dotyczy wyłącznie bieżącego odwiedzającego.
    """
    return JsonResponse({"token": get_token(request)})


class BuildSearch(RedirectView):
    """Widok przyjmuje zmienne w request.POST i buduje w sesji formularz
    wyszukiwawczy dla multiseek.

    OCHRONA CSRF
    ============

    ``post()`` nadpisuje zapytanie wyszukiwarki i tytuł raportu w sesji
    requestującego, więc wymaga tokenu CSRF — inaczej obca strona mogłaby
    podmienić użytkownikowi wyszukiwanie. Formularze na stronach
    przeglądania NIE renderują ``{% csrf_token %}`` (te strony są w
    ``cache_publiczny``, patrz jego docstring); token dosyła skrypt
    ``token-wyszukiwania.js``, pobierając go z ``token_build_search``
    w momencie wysyłki.
    """

    def get_redirect_url(self, **kwargs):
        # ``cel=wyniki`` (przyciski „Pokaż wszystkie prace/publikacje”): od razu
        # pełnostronicowa lista wyników zamiast formularza wyszukiwarki — na
        # telefonie formularz zasłaniał cały ekran, a wyniki były dopiero po
        # kliknięciu „Wyszukaj”. Bez ``cel`` (formularze z filtrami) jak dotąd
        # formularz multiseek z podglądem wyników.
        if self.request.POST.get("cel") == CEL_WYNIKI:
            nazwa = "multiseek:results"
        else:
            nazwa = "multiseek:index"
        url = self.request.build_absolute_uri(reverse(nazwa))
        scheme = self.request.META.get("HTTP_X_SCHEME", "").lower()
        if scheme == "https":
            url = url.replace("http://", "https://").replace("HTTP://", "HTTPS://")
        return url

    def post(self, *args, **kw):
        zrodla_box = zrob_box_z_requestu(self.request.POST, "zrodlo", ZrodloQueryObject)
        wydawcy_box = zrob_box_z_requestu(
            self.request.POST, "wydawca", WydawcaQueryObject
        )
        typy_box = zrob_box_z_requestu(self.request.POST, "typ", TypRekorduObject)
        # Strona wydawcy: „książka” / „rozdział” / … (charakter ogólny).
        charakter_ogolny_box = zrob_box_z_requestu(
            self.request.POST, "charakter_ogolny", CharakterOgolnyQueryObject
        )
        # Liczniki strony głównej: „Artykuły”, „Książki i rozdziały”… (typ rekordu).
        rodzaj_wydawnictwa_box = zrob_box_z_requestu(
            self.request.POST, "rodzaj_wydawnictwa", RodzajWydawnictwaQueryObject
        )
        lata_box = zrob_box_lat(self.request)
        jednostki_box = zrob_box_z_requestu(
            self.request.POST, "jednostka", JednostkaQueryObject
        )
        autorzy_box = zrob_box_z_requestu(
            self.request.POST, "autor", NazwiskoIImieQueryObject
        )

        # Klik w „Statystyki wg charakteru" na podstronie autora POST-uje nazwę
        # charakteru — CharakterFormalnyQueryObject.value_from_web rozwiązuje ją
        # po `nazwa` (z potomkami MPTT).
        # Klik w nazwisko współautora na podstronie autora: WSPÓLNE prace
        # (autor AND współautor). Każdy współautor to osobny box łączony AND;
        # operator „równe+wspólne” (podzapytanie ``pk__in``) — dwa warunki
        # „równe” na tej samej relacji ``autorzy`` w jednym ``filter()``
        # dzieliłyby JOIN i wymagałyby tego samego wiersza (pusty wynik).
        wspolautorzy_boxy = [
            zrob_box(
                [wartosc],
                "wspolautor",
                NazwiskoIImieQueryObject,
                op=UNION_NONE,
            )
            for wartosc in self.request.POST.getlist("wspolautor")
            if wartosc
        ]

        charakter_box = zrob_box_z_requestu(
            self.request.POST, "charakter_formalny", CharakterFormalnyQueryObject
        )

        # #438: oba pola „poddrzewowe" (Wydział / Jednostka nadrzędna) budujemy
        # BEZWARUNKOWO. Gdy danego parametru nie ma w POST, ``zrob_box_z_
        # requestu`` zwraca [], a ``zrob_formularz`` pomija puste boxy (no-op),
        # więc obecność obu w wywołaniu nie dokłada nic dla uczelni, która ich
        # nie używa. Dzięki temu POST z przycisku „Pokaż wszystkie publikacje"
        # (``wydzial`` gdy uczelnia używa wydziałów, ``jednostka_nadrzedna`` gdy
        # nie) jest ZAWSZE honorowany — wcześniej gałąź ``not uzywaj_wydzialow``
        # po cichu wyrzucała wartość, dając pusty raport.
        wydzialy_box = zrob_box_z_requestu(
            self.request.POST, "wydzial", WydzialQueryObject
        )
        jednostki_nadrzedne_box = zrob_box_z_requestu(
            self.request.POST, "jednostka_nadrzedna", JednostkaNadrzednaQueryObject
        )

        # Klik w wykres punktów na podstronie autora prosi o raport „tabela”
        # (kolumny IF/PK) — o ile użytkownik ma go do wyboru. „Najnowsze”
        # (strona główna) ma pierwszeństwo — słownik, nie podwójny kwarg.
        ustawienia = ustawienia_typu_raportu(
            self.request, self.request.POST.get("raport")
        )
        if self.request.POST.get("najnowsze"):
            ustawienia.update(ustawienia_najnowszych_prac(self.request))

        self.request.session[MULTISEEK_SESSION_KEY] = zrob_formularz(
            zrodla_box,
            wydawcy_box,
            autorzy_box,
            *wspolautorzy_boxy,
            typy_box,
            rodzaj_wydawnictwa_box,
            charakter_ogolny_box,
            charakter_box,
            jednostki_box,
            wydzialy_box,
            jednostki_nadrzedne_box,
            lata_box,
            **ustawienia,
        )

        self.request.session["MULTISEEK_TITLE"] = sanitize_multiseek_title(
            self.request.POST.get("suggested-title", "")
        )

        # Usuń listę ręcznie wyrzuconych rekordów, ponieważ wchodzimy na świeże
        # wyszukiwanie (#325)
        self.request.session.pop(MULTISEEK_SESSION_KEY_REMOVED, None)

        return super().post(*args, **kw)
