"""Konwersja formularza Multiseek -> zapytanie DjangoQL nad Rekord.

Czysta funkcja `multiseek_form_to_djangoql(form_json, registry)` chodzi po
ramkach `form_data` (jak multiseek.logic.get_query_recursive) i renderuje
liscie jako fragmenty DjangoQL. Domyslny dispatcher tlumaczy typowe pola;
pola trudne nadpisuja metode `to_djangoql(value, operation)`. Kazdy fragment
jest walidowany przeciw BppQLSchema(Rekord) — niepoprawne -> warning.
"""

import json
import logging
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.urls import reverse
from djangoql.parser import DjangoQLParser
from multiseek.logic import (
    AND,
    ANDNOT,
    AUTOCOMPLETE,
    CONTAINS,
    DECIMAL,
    DIFFERENT_ALL,
    EQUALITY_OPS_ALL,
    GREATER_OPS_ALL,
    GREATER_OR_EQUAL_OPS_ALL,
    IN_RANGE,
    INTEGER,
    LESSER_OPS_ALL,
    LESSER_OR_EQUAL_OPS_ALL,
    NOT_CONTAINS,
    NOT_IN_RANGE,
    NOT_STARTS_WITH,
    OR,
    STARTS_WITH,
)

from bpp.djangoql_schema import BppQLSchemaOgraniczony, nazwa_z_aliasem
from bpp.models import Rekord
from bpp.multiseek_registry.dawne_etykiety import (
    pole_po_etykiecie,
    przetlumacz_warunek,
)

logger = logging.getLogger(__name__)

# Schema introspekcja jest kosztowna (rekursywny obchod grafu modeli) i bezstanowa
# po zbudowaniu -> jeden wspoldzielony singleton. Parser tworzymy per-call
# (wspoldzielony lexer nie jest thread-safe pod wielowatkowym WSGI).
# Ograniczony (allow-lista) schemat — spojnosc z widokiem "Szukaj zapytaniem":
# fragment wygenerowany z multiseek waliduje sie wobec tego samego schematu,
# ktorym widok go potem uruchomi.
_REKORD_SCHEMA = BppQLSchemaOgraniczony(Rekord)

#: Najdłuższa wartość pojedynczego warunku formularza (po zapisaniu jako
#: JSON — obejmuje też listy, np. zakresy). Formularz z przeglądarki nie
#: ma powodu jej przekraczać; dłuższa to spreparowane dane, które
#: konwerter wielokrotnie kopiowałby (escapowanie, parser, URL edytora).
MAKS_DLUGOSC_WARTOSCI = 1000

#: Najdłuższe wynikowe zapytanie DjangoQL zwracane przez konwerter.
MAKS_DLUGOSC_ZAPYTANIA = 20_000

#: Najdłuższy tekst w strukturze formularza poza wartością: nazwa pola,
#: operator warunku, operator łączący (``prev_op``) i operator grupy.
#: Etykiety pól i operatorów z rejestru mają najwyżej kilkadziesiąt znaków.
MAKS_DLUGOSC_ELEMENTU = 200

#: Najdłuższy surowy formularz (tekst JSON) przyjmowany przez konwerter,
#: sprawdzany przed dekodowaniem. Warunek z przeglądarki to ok. 100 znaków
#: (klucze JSON, pole, operator, ``prev_op``) plus wartość, więc przy
#: limicie liczby warunków (``MULTISEEK_MAX_FIELDS``, domyślnie 500) zostaje
#: ok. 300 znaków na wartość każdego warunku. Formularz z dłuższymi
#: wartościami i tak nie zmieściłby się w ``MAKS_DLUGOSC_ZAPYTANIA``, bo
#: wartości trafiają do zapytania.
MAKS_ROZMIAR_FORMULARZA = 200_000

#: Ostrzeżenia konwertera: najwyżej tyle pozycji, każda przycięta do tylu
#: znaków (łącznie kilkanaście kB niezależnie od formularza).
MAKS_LICZBA_OSTRZEZEN = 50
MAKS_DLUGOSC_OSTRZEZENIA = 300

#: Nazwa pola i operatora w treści ostrzeżenia — przycinana do tylu znaków.
MAKS_DLUGOSC_ETYKIETY_W_OSTRZEZENIU = 100

KOMUNIKAT_WARTOSC_ZA_DLUGA = (
    "Wartość warunku wyszukiwania jest za długa (najwyżej {limit} znaków)."
)
KOMUNIKAT_ELEMENT_ZA_DLUGI = (
    "Nazwa pola albo operator w formularzu wyszukiwania jest za długi "
    "(najwyżej {limit} znaków)."
)
KOMUNIKAT_FORMULARZ_ZA_DLUGI = (
    "Formularz wyszukiwania jest za duży (najwyżej {limit} znaków). "
    "Uprość kryteria wyszukiwania."
)
KOMUNIKAT_ZAPYTANIE_ZA_DLUGIE = (
    "Zapytanie DjangoQL z tego formularza byłoby za długie (najwyżej {limit} "
    "znaków). Uprość kryteria wyszukiwania."
)


def _grupy(grupa):
    """Grupa formularza i wszystkie jej podgrupy (listy)."""
    if not isinstance(grupa, list):
        return
    yield grupa
    for element in grupa[1:]:
        if isinstance(element, list):
            yield from _grupy(element)


def _warunki(grupa):
    """Wszystkie warunki (słowniki) grupy formularza, także z podgrup."""
    for element in grupa[1:] if isinstance(grupa, list) else ():
        if isinstance(element, list):
            yield from _warunki(element)
        elif isinstance(element, dict):
            yield element


def dlugosc_wartosci(value):
    """Długość wartości warunku zapisanej jako JSON; zbyt głęboko
    zagnieżdżona wartość liczy się jako nieskończenie długa. Tekst liczymy
    wprost (bez cudzysłowów i escapowania JSON)."""
    if isinstance(value, str):
        return len(value)
    try:
        return len(json.dumps(value, ensure_ascii=False))
    except (RecursionError, TypeError, ValueError):
        return float("inf")


def za_dluga_wartosc(form_json):
    """Czy któryś warunek formularza (słownik po ``json.loads``) ma wartość
    dłuższą niż ``MAKS_DLUGOSC_WARTOSCI``."""
    return any(
        dlugosc_wartosci(warunek.get("value")) > MAKS_DLUGOSC_WARTOSCI
        for warunek in _warunki(form_json.get("form_data"))
    )


def _za_dlugi_tekst(tekst):
    return isinstance(tekst, str) and len(tekst) > MAKS_DLUGOSC_ELEMENTU


def za_dlugi_element(form_json):
    """Czy w formularzu (słownik po ``json.loads``) jest nazwa pola, operator
    warunku, ``prev_op`` albo operator grupy dłuższy niż
    ``MAKS_DLUGOSC_ELEMENTU``. Wartości warunków sprawdza
    ``za_dluga_wartosc``."""
    form_data = form_json.get("form_data")
    if any(_za_dlugi_tekst(grupa[0]) for grupa in _grupy(form_data) if grupa):
        return True
    return any(
        _za_dlugi_tekst(warunek.get(klucz))
        for warunek in _warunki(form_data)
        for klucz in ("field", "operator", "prev_op")
    )


def _przytnij(tekst, limit):
    tekst = str(tekst)
    return tekst if len(tekst) <= limit else tekst[: limit - 1] + "…"


def _ogranicz_ostrzezenia(warnings):
    """Najwyżej ``MAKS_LICZBA_OSTRZEZEN`` ostrzeżeń, każde przycięte do
    ``MAKS_DLUGOSC_OSTRZEZENIA`` znaków; nadmiar zastępuje jedna pozycja."""
    wynik = [
        _przytnij(w, MAKS_DLUGOSC_OSTRZEZENIA) for w in warnings[:MAKS_LICZBA_OSTRZEZEN]
    ]
    pominiete = len(warnings) - MAKS_LICZBA_OSTRZEZEN
    if pominiete > 0:
        wynik.append(f"… oraz {pominiete} kolejnych ostrzeżeń.")
    return wynik


def _build_scalar_op_map():
    diff_strs = {str(o) for o in DIFFERENT_ALL}
    m = {}
    for o in EQUALITY_OPS_ALL:
        key = str(o)
        m[key] = "!=" if key in diff_strs else "="
    for o in GREATER_OPS_ALL:
        m[str(o)] = ">"
    for o in GREATER_OR_EQUAL_OPS_ALL:
        m[str(o)] = ">="
    for o in LESSER_OPS_ALL:
        m[str(o)] = "<"
    for o in LESSER_OR_EQUAL_OPS_ALL:
        m[str(o)] = "<="
    m[str(CONTAINS)] = "~"
    m[str(NOT_CONTAINS)] = "!~"
    m[str(STARTS_WITH)] = "startswith"
    m[str(NOT_STARTS_WITH)] = "not startswith"
    return m


def scalar_operator_to_djangoql(operator):
    """DjangoQL-owy operator dla skalarnej operacji multiseek, lub None.

    Mapa jest budowana przy kazdym wywolaniu (tanio: ~20 wpisow), aby
    str() na stałych lazy-gettext rozwiazal sie pod AKTYWNYM jezykiem
    w momencie wywolania — identycznym z jezykiem formularza Multiseek.
    Cache bylby bledny: pierwszy call mrozi jezyk-kluczy na caly czas
    zycia procesu.
    """
    return _build_scalar_op_map().get(str(operator))


def range_operators() -> frozenset:
    """Zbior stringowych nazw operatorow zakresu pod aktywnym jezykiem.

    Analogicznie do scalar_operator_to_djangoql — budowane per-call,
    bez cache, aby lazy-gettext rozwiazalo sie pod biezacym jezykiem.
    """
    return frozenset({str(IN_RANGE), str(NOT_IN_RANGE)})


def render_value(value):
    """Literal DjangoQL dla wartosci skalarnej."""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, (int, Decimal, float)):
        return str(value)
    s = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def _orm_path_to_djangoql(field_name):
    """field_name multiseek (ORM, '__') -> sciezka DjangoQL ('.').

    FD#527: pola punktów i typu MNiSW wychodzą pod nowymi nazwami
    (``punkty_mnisw``, ``typ_mnisw``) — w interfejsie nie pokazujemy już
    ``…_kbn``; schemat rozumie obie formy."""
    return (nazwa_z_aliasem(field_name) or field_name).replace("__", ".")


def is_valid_rekord_djangoql(fragment):
    """Czy fragment parsuje sie i waliduje wzgledem BppQLSchema(Rekord)."""
    try:
        ast = DjangoQLParser().parse(fragment)
        _REKORD_SCHEMA.validate(ast)
    except Exception:  # noqa: BLE001 — best-effort validity gate (klasyfikuje, nie tlumi)
        # Niepoprawny fragment to oczekiwany wynik walidacji, nie błąd serwera —
        # debug z tracebackiem, bez Rollbara.
        logger.debug(
            "Niepoprawny fragment DjangoQL (fragment=%r)", fragment, exc_info=True
        )
        return False
    return True


def _orm_name(field):
    """Realna ścieżka ORM pola: djangoql_field_name (override) albo field_name."""
    return getattr(field, "djangoql_field_name", None) or getattr(
        field, "field_name", None
    )


def _autocomplete_leaf(field, value, operation):
    """value to pk; resolwujemy obiekt i emitujemy '<sciezka>__rel = "L [pk]"'."""
    op = str(operation)
    diff_strs = {str(o) for o in DIFFERENT_ALL}
    equal_strs = {str(o) for o in EQUALITY_OPS_ALL} - diff_strs
    if op in diff_strs:
        rel_op = "!="
    elif op in equal_strs:
        rel_op = "="
    else:
        return None
    name = _orm_name(field)
    if not name:
        return None
    rel_path = _orm_path_to_djangoql(name) + "__rel"
    if value in (None, ""):
        # Pusty autocomplete (brak wybranego obiektu) -> filtr is-null.
        return f"{rel_path} = None" if rel_op == "=" else f"{rel_path} != None"
    try:
        obj = field.value_from_web(value)
    except Exception:  # noqa: BLE001 — nieoczekiwany blad resolucji pk -> nieprzekladalne
        logger.debug(
            "value_from_web zawiodlo dla pola %r (value=%r)",
            getattr(field, "label", field),
            value,
            exc_info=True,
        )
        return None
    if obj is None:
        return None
    label = str(obj).replace("\\", "\\\\").replace('"', '\\"')
    return f'{rel_path} {rel_op} "{label} [{obj.pk}]"'


def _is_union(operation):
    """True gdy operator multiseek to wariant UNION (równy+wspólny…)."""
    from bpp.multiseek_registry.fields.constants import UNION_OPS_ALL

    s = str(operation)
    return s in {str(o) for o in UNION_OPS_ALL}


_UNION_WARNING = (
    'Operator „wspólny" przełożono jak zwykłą równość — w DjangoQL może objąć '
    "inny wiersz autora niż pozostałe kryteria."
)


def _wartosc_kanoniczna_slownika(field, value, value_field):
    """Wartość z formularza w wersji angielskiej (``nazwa_en``) → polska
    nazwa ze słownika, tak jak ją zapisuje baza (FD 669)."""
    value_from_web = getattr(field, "value_from_web", None)
    if not value or value_from_web is None:
        return value
    try:
        obj = value_from_web(value)
    except ObjectDoesNotExist:
        return value
    if isinstance(obj, models.Model):
        return getattr(obj, value_field, value)
    return value


def _value_list_leaf(field, value, operation):
    """value-list (lista stringów) -> '<sciezka>.<pole> = "wartosc"'.

    Aktywne tylko dla pól z atrybutem `djangoql_value_field`. UNION → '='
    z ostrzeżeniem. Pusta wartość → '= ""'.
    """
    name = _orm_name(field)
    value_field = getattr(field, "djangoql_value_field", None)
    if not name or not value_field:
        return None
    op = str(operation)
    diff_strs = {str(o) for o in DIFFERENT_ALL}
    if op in diff_strs:
        dql_op = "!="
    elif op in {str(o) for o in EQUALITY_OPS_ALL} - diff_strs or _is_union(op):
        dql_op = "="
    else:
        return None
    path = _orm_path_to_djangoql(name)
    value = _wartosc_kanoniczna_slownika(field, value, value_field)
    frag = f"{path}.{value_field} {dql_op} {render_value(value or '')}"
    if _is_union(op):
        return frag, _UNION_WARNING
    return frag


def _coerce_range_bound(value):
    """Granica zakresu (rok) -> int, albo None gdy nie-liczbowa.

    Multiseek serializuje granice jako stringi ("2000"), a
    ``RangeQueryObject.value_from_web`` wymusza na nich ``int()``. Robimy to
    samo przy renderowaniu, by goly literal liczbowy przeszedl walidacje
    schematu (np. ``rok`` to IntegerField) — bez tego wychodzil cudzyslowiony
    ``rok >= "2000"``, ktorego DjangoQL nie przyjmuje. None -> lisc pomijany,
    spojnie z multiseek (ktory tez zwraca None dla nie-liczbowej granicy).
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (ValueError, TypeError):
        return None


def _render_scalar(field, value):
    """Literal DjangoQL dla skalarnego porownania, z normalizacja liczb.

    Multiseek trzyma wartosci formularza jako stringi ("5", "0.5"); renderowane
    doslownie trafialyby w cudzyslow ('impact_factor > "5"'), co DjangoQL
    odrzuca dla liczbowych pol modelu. Dla pol INTEGER/DECIMAL przepuszczamy
    wartosc przez ``value_from_web`` (tak jak ``real_query``), wiec wychodzi goly
    literal liczbowy. None -> lisc nieprzekladalny (spojnie z tym, ze multiseek
    tez by go nie dopasowal, np. pusta/niepoprawna liczba).
    """
    if getattr(field, "type", None) in (INTEGER, DECIMAL):
        try:
            coerced = field.value_from_web(value)
        except (ValueError, TypeError, InvalidOperation):
            return None
        if coerced is None:
            return None
        return render_value(coerced)
    return render_value(value)


def _range_leaf(name, value, operation):
    """IN_RANGE/NOT_IN_RANGE: value to [low, high]."""
    if not (isinstance(value, (list, tuple)) and len(value) == 2):
        return None
    if str(operation) == str(NOT_IN_RANGE):
        return None  # brak unary not(...) w DjangoQL -> warning (Task 5/6)
    low, high = _coerce_range_bound(value[0]), _coerce_range_bound(value[1])
    if low is None or high is None:
        return None
    path = _orm_path_to_djangoql(name)
    return f"({path} >= {render_value(low)} and {path} <= {render_value(high)})"


def _default_leaf(field, value, operation):
    op = str(operation)
    if getattr(field, "type", None) == AUTOCOMPLETE:
        return _autocomplete_leaf(field, value, operation)
    if getattr(field, "djangoql_value_field", None):
        return _value_list_leaf(field, value, operation)
    name = _orm_name(field)
    if not name:
        return None
    if op in range_operators():
        return _range_leaf(name, value, operation)
    dql_op = scalar_operator_to_djangoql(op)
    if dql_op is None:
        return None
    rendered = _render_scalar(field, value)
    if rendered is None:
        return None
    return f"{_orm_path_to_djangoql(name)} {dql_op} {rendered}"


def leaf_to_djangoql(registry, leaf, warnings=None):
    """Fragment DjangoQL dla pojedynczego warunku, albo None (nieprzekladalny).

    Wartosc z dispatchera moze byc str, (str, warning) albo None. Ostrzezenie
    (jesli jest i podano `warnings`) trafia do listy. None gdy: nieznane pole,
    nieobslugiwana operacja, albo fragment nie waliduje sie wzgledem schematu.
    """
    if not isinstance(leaf, dict):
        return None
    field = pole_po_etykiecie(leaf.get("field"), registry)
    if field is None:
        return None
    # Operator i stała wartość w bieżącym języku interfejsu (FD 669) — tak
    # porównuje je kod pól.
    leaf = dict(leaf)
    przetlumacz_warunek(leaf, registry)
    value = leaf.get("value")
    operation = leaf.get("operator")
    if operation is None:
        return None
    override = getattr(field, "to_djangoql", None)
    if callable(override):
        result = override(value, operation)
    else:
        result = _default_leaf(field, value, operation)
    frag, warn = result if isinstance(result, tuple) else (result, None)
    if warn and warnings is not None:
        warnings.append(warn)
    if frag is None:
        return None
    return frag if is_valid_rekord_djangoql(frag) else None


@dataclass
class ConversionResult:
    query: str
    warnings: list = dataclass_field(default_factory=list)

    @property
    def editor_url(self):
        base = reverse("bpp:zapytanie")
        if not self.query:
            return f"{base}?{urlencode({'model': 'rekord'})}"
        return f"{base}?{urlencode({'model': 'rekord', 'query': self.query})}"


def _logical_keyword(prev_op):
    """'and'/'or' dla operatora laczacego multiseek; None gdy nie AND/OR.

    AND/OR to zwykle stringi w multiseek.logic; str() jest defensywne,
    nie lokalizacyjne.
    """
    s = str(prev_op)
    if s == str(AND):
        return "and"
    if s == str(OR):
        return "or"
    return None


def _is_andnot(prev_op):
    return prev_op is not None and str(prev_op) == str(ANDNOT)


def _leaf_label(leaf):
    limit = MAKS_DLUGOSC_ETYKIETY_W_OSTRZEZENIU
    return _przytnij(f"{leaf.get('field')} {leaf.get('operator')}".strip(), limit)


def _join_parts(parts):
    """Łączy fragmenty LEWOSTRONNIE, zgodnie z multiseek (ret = ret & q / | q).

    DjangoQL daje `and` wyższy priorytet niż `or`, więc płaskie złączenie
    `A or B and C` znaczyłoby `A or (B and C)`. Multiseek liczy `(A or B) and C`.
    Dlatego nawiasujemy lewy akumulator, gdy dołączamy `and`, a akumulator ma
    na szczycie `or`. Czysty łańcuch `and`/`or` zostaje bez zbędnych nawiasów.
    parts: list[(joiner, fragment)]; joiner pierwszego elementu jest ignorowany,
    a `frag` to atom (pojedyncze porównanie) albo już-nawiasowana podramka.
    """
    if not parts:
        return ""
    out = parts[0][1]
    has_top_or = False
    for joiner, frag in parts[1:]:
        j = joiner or "and"
        if j == "and" and has_top_or:
            out = f"({out})"
            has_top_or = False
        out = f"{out} {j} {frag}"
        if j == "or":
            has_top_or = True
    return out


_INVERT = {
    "=": "!=",
    "!=": "=",
    "~": "!~",
    "!~": "~",
    ">": "<=",
    ">=": "<",
    "<": ">=",
    "<=": ">",
    "startswith": "not startswith",
    "not startswith": "startswith",
}


def _invert_fragment(frag):
    """Zaneguj fragment-liścia podmieniając operator (De Morgan na pojedynczym
    porównaniu). Zwraca zanegowany fragment albo None, gdy się nie da.

    Fragmenty złożone (zakres `(a >= x and a <= y)`, grupy) nie podlegają
    prostej inwersji operatora -> None. Operator jest zakotwiczony tuż za LHS
    (ścieżka pola nie zawiera spacji), więc znaki operatorowe wewnątrz wartości
    (np. `~ "a = b"`) nie mylą parsera.
    """
    if frag.startswith("("):
        return None
    try:
        lhs, rest = frag.split(" ", 1)
    except ValueError:
        return None
    for op in sorted(_INVERT, key=len, reverse=True):
        prefix = op + " "
        if rest.startswith(prefix):
            return f"{lhs} {_INVERT[op]} {rest[len(prefix) :]}"
    return None


def _append_leaf(registry, leaf, parts, warnings):
    prev_op = leaf.get("prev_op")
    if _is_andnot(prev_op):
        frag = leaf_to_djangoql(registry, leaf, warnings)
        if frag is None:
            warnings.append(
                f"Pominięto zanegowany warunek: {_leaf_label(leaf)} (nieprzekładalny)"
            )
            return
        inverted = _invert_fragment(frag)
        if inverted is None:
            warnings.append(
                f"Pominięto zanegowany warunek: {_leaf_label(leaf)} "
                "(nie da się odwrócić operatora)"
            )
            return
        parts.append(("and", inverted))
        return
    frag = leaf_to_djangoql(registry, leaf, warnings)
    if frag is None:
        warnings.append(f"Pominięto warunek: {_leaf_label(leaf)} (nieprzekładalny)")
        return
    kw = _logical_keyword(prev_op)
    if prev_op is not None and kw is None:
        warnings.append(
            f"Nieznany operator łączący {prev_op!r} dla: {_leaf_label(leaf)} "
            "— przyjęto 'and'"
        )
    parts.append((kw, frag))


def _append_subframe(registry, subframe, parts, warnings):
    prev_op = subframe[0] if subframe else None
    if _is_andnot(prev_op):
        warnings.append(
            "Pominięto zanegowaną grupę warunków (DjangoQL nie ma `not(...)`)"
        )
        return
    sub = _walk_frame(registry, subframe, warnings)
    if not sub:
        return
    kw = _logical_keyword(prev_op)
    if prev_op is not None and kw is None:
        warnings.append(
            f"Nieznany operator łączący {prev_op!r} dla grupy warunków — przyjęto 'and'"
        )
    parts.append((kw, f"({sub})"))


def _walk_frame(registry, frame, warnings):
    """Zwraca fragment DjangoQL dla ramki (lub '' gdy nic przekladalnego).

    frame[0] to operator ramki (lub None); frame[1:] to liscie/podramki.
    """
    parts = []
    for idx, element in enumerate(frame):
        if idx == 0:
            continue
        if isinstance(element, dict):
            _append_leaf(registry, element, parts, warnings)
        elif isinstance(element, list):
            _append_subframe(registry, element, parts, warnings)
    return _join_parts(parts)


def multiseek_form_to_djangoql(form_json, registry):
    """Glowne API: dict z 'form_data' -> ConversionResult(query, warnings)."""
    warnings = []
    form_data = form_json.get("form_data") or [None]
    query = _walk_frame(registry, form_data, warnings)
    return ConversionResult(query=query, warnings=_ogranicz_ostrzezenia(warnings))
