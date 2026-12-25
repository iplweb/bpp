"""Wspólny schemat DjangoQL dla BPP — auto-pickery ``<fk>__rel``.

Trzon współdzielony przez widok „Szukaj zapytaniem" (`bpp.views.zapytanie`) i
adminy z ``DjangoQLSearchMixin`` (ustawiają ``djangoql_schema = BppQLSchema``).

Idea: dla KAŻDEGO klucza obcego (FK) modelu, którego model docelowy ma
pole-etykietę (nazwa/skrot/tytuł/opis bibliograficzny…), auto-generujemy
„picker" pod nazwą ``<fk>__rel``. Wybierasz obiekt z podpowiedzi i filtruje po
jego pk (``lookup_name`` wskazuje realny FK), z fallbackiem free-text (icontains
po polach-etykietach). Notacja z kropką (``zrodlo.nazwa``) zostaje domyślna dla
FK — picker tylko ją uzupełnia.

Lookup nie podpowiada ukrytych: queryset filtruje boolowskie pola widoczności
(``widoczny``/``widoczna``/``widoczne``/``visible``/``enabled``/``pokazuj`` =
True, ``disabled``/``ukryty``… = False). FK do modeli bez pola-etykiety
(np. ``pbn_uid`` → ``Journal``) oraz rodzic ``rekord`` (cache/through) są
pomijane.
"""

import copy
import re

from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.db.models import Q
from django.utils.html import strip_tags
from djangoql.exceptions import DjangoQLSchemaError
from djangoql.extras import AutocompleteField, ExtrasSchema
from djangoql.schema import DjangoQLField, StrField

from bpp.djangoql_soft_delete import WykluczSkasowaneMixin
from bpp.kto_zmienil import SLADY, redaktorzy, szukaj_uzytkownikow
from bpp.models import Charakter_Formalny, Jednostka
from bpp.slowa_kluczowe import ListaSlowField

#: Jedyne pola modelu użytkownika (``settings.AUTH_USER_MODEL``) widoczne
#: w schemacie DjangoQL — pozwalają filtrować po relacjach typu ``utworzyl``
#: (np. ``utworzyl.username = "jan"``). Pozostałe pola (hasło, ``pbn_token``,
#: ``email``, flagi uprawnień, daty logowania) oraz WSZYSTKIE relacje
#: użytkownika są pomijane — użytkownik jest liściem grafu schematu, więc
#: przez niego nie da się przejść do grup, uprawnień, tokenów ani sesji.
POLA_UZYTKOWNIKA_W_SCHEMACIE = ("username", "first_name", "last_name")


def _model_uzytkownika():
    """Model użytkownika (lazy — ``get_user_model`` przy ładowaniu modeli bywa
    przedwczesny, więc nie wołamy go na poziomie modułu)."""
    from django.contrib.auth import get_user_model

    return get_user_model()


#: Aplikacje, których ŻADEN model nie może być osiągalny w DjangoQL: dane
#: uwierzytelniania (tokeny, sesje, hasła, próby logowania), dziennik zdarzeń
#: oraz zserializowane kopie obiektów (historia wersji, audyt CRUD, wyniki
#: zadań, konfiguracja) — te ostatnie zawierają także wartości pól ukrytych
#: niżej po nazwie. Cięcie po ``app_label`` łapie też modele dodane w
#: przyszłych wersjach tych pakietów.
APLIKACJE_WYKLUCZONE_Z_SCHEMATU = frozenset(
    {
        "admin",
        "auth",
        "authtoken",
        "axes",
        "constance",
        "django_celery_results",
        "easyaudit",
        "oauth2_provider",
        "password_policies",
        "reversion",
        "sessions",
    }
)

#: Nazwy pól traktowanych jako poświadczenia — ukrywane na KAŻDYM modelu
#: (np. ``Uczelnia.pbn_app_token``, ``Uczelnia.orcid_client_secret``,
#: ``Uczelnia.dspace_api_password``, ``Uczelnia.clarivate_password``).
#: Dopasowanie podciągu, bez rozróżniania wielkości liter; obejmuje też pola
#: pochodne (``<pole>__year``, ``<pole>__rel``).
_WZORZEC_POLA_Z_SEKRETEM = re.compile(
    r"password|passwd|haslo|hasło|secret|token|api_key|apikey|klucz_api",
    re.IGNORECASE,
)


def model_wykluczony_z_schematu(model):
    """Czy ``model`` jest twardo wycięty z każdego schematu DjangoQL BPP."""
    if model is None:
        return False
    return model._meta.app_label in APLIKACJE_WYKLUCZONE_Z_SCHEMATU


def pole_z_sekretem(name):
    """Czy nazwa pola wskazuje na poświadczenie (hasło, token, sekret…)."""
    return bool(name) and bool(_WZORZEC_POLA_Z_SEKRETEM.search(name))


#: Pola-etykiety wg priorytetu — czym opisać i po czym szukać obiekt w pickerze.
#: Opis bibliograficzny jako pierwszy: dla publikacji jest najczytelniejszy.
_LABEL_FIELDS = (
    "opis_bibliograficzny_cache",
    "nazwa",
    "skrot",
    "tytul_oryginalny",
    "nazwisko",
    "imiona",
    "kod",
)
#: Boolowskie pola widoczności: widoczne, gdy True.
_VISIBLE_WHEN_TRUE = (
    "widoczny",
    "widoczna",
    "widoczne",
    "visible",
    "enabled",
    "pokazuj",
)
#: Boolowskie pola „ukrycia": widoczne, gdy False.
_VISIBLE_WHEN_FALSE = ("disabled", "ukryty", "ukryta", "ukryte")
_REL_SUFFIX = "__rel"
#: FK pomijane (rodzic cache/through — pickowanie rodzica nie ma sensu).
_SKIP_FK = ("rekord",)
#: Wirtualne pole: picker po Jednostce dopasowujący rodzinę MPTT.
_SUBUNITS_FIELD = "jednostka_z_podjednostkami__rel"
#: Wirtualne pole: picker po Charakterze Formalnym dopasowujący MPTT-descendants.
_CHARAKTER_SUB_FIELD = "charakter_z_podrzednymi__rel"


def _field_names(model):
    return {f.name for f in model._meta.get_fields() if isinstance(f, models.Field)}


def _label_fields(model):
    """Pola-etykiety modelu (przecięcie z ``_LABEL_FIELDS``, wg priorytetu)."""
    names = _field_names(model)
    return [f for f in _LABEL_FIELDS if f in names]


def _is_bool_field(model, name):
    try:
        return isinstance(model._meta.get_field(name), models.BooleanField)
    except FieldDoesNotExist:
        return False


def _visible_qs(model):
    """Queryset modelu z odfiltrowanymi niewidocznymi pozycjami."""
    qs = model.objects.all()
    for name in _VISIBLE_WHEN_TRUE:
        if _is_bool_field(model, name):
            qs = qs.filter(**{name: True})
    for name in _VISIBLE_WHEN_FALSE:
        if _is_bool_field(model, name):
            qs = qs.filter(**{name: False})
    return qs


def _picker_label(model):
    """Callable ``obj -> etykieta`` dla pickera; dla publikacji preferuje opis
    bibliograficzny (bez HTML). ``None`` → AutocompleteField użyje ``str(obj)``."""
    if "opis_bibliograficzny_cache" in _field_names(model):

        def label(obj):
            return strip_tags(getattr(obj, "opis_bibliograficzny_cache", "") or "")

        return label
    return None


def _picker_fks(model):
    """FK (many_to_one) modelu nadające się na picker — model docelowy ma
    pole-etykietę i nie jest to pomijany rodzic ``rekord``."""
    out = []
    for f in model._meta.get_fields():
        if not (f.is_relation and getattr(f, "many_to_one", False)):
            continue
        if f.related_model is None or f.name in _SKIP_FK:
            continue
        if model_wykluczony_z_schematu(f.related_model):
            continue
        if not _label_fields(f.related_model):
            continue
        out.append(f)
    return out


class JednostkaZPodjednostkamiField(AutocompleteField):
    """Picker po Jednostce: dopasowuje rekordy autorów z tej jednostki ORAZ
    wszystkich jednostek z jej rodziny MPTT (przodkowie+sama+potomkowie).

    Odwzorowuje multiseek EQUAL_PLUS_SUB_FEMALE:
        Q(autorzy__jednostka__in=value.get_family())
    """

    def get_lookup(self, path, operator, value):
        parsed = self.parse_id(value)
        if not isinstance(parsed, int):
            # free-text fallback po nazwie jednostki (best-effort), uwzględnia operator
            q = Q(autorzy__jednostka__nazwa__icontains=str(value))
            return ~q if operator in ("!=", "not in") else q
        try:
            jednostka = Jednostka.objects.get(pk=parsed)
        except Jednostka.DoesNotExist:
            # Pozytywne dopasowanie: nic nie pasuje. Negacja: pasuje wszystko.
            return Q() if operator in ("!=", "not in") else Q(pk__in=[])
        q = Q(autorzy__jednostka__in=jednostka.get_family())
        return ~q if operator in ("!=", "not in") else q


class CharakterZPodrzednymiField(AutocompleteField):
    """Picker po Charakter_Formalny: dopasowuje rekordy o tym charakterze ORAZ
    wszystkich potomkach w drzewie MPTT (sam + descendants).

    Odwzorowuje CharakterFormalnyQueryObject.real_query:
        Q(charakter_formalny__in=value.get_descendants(include_self=True))
    """

    def get_lookup(self, path, operator, value):
        parsed = self.parse_id(value)
        if not isinstance(parsed, int):
            q = Q(charakter_formalny__nazwa__icontains=str(value))
            return ~q if operator in ("!=", "not in") else q
        try:
            ch = Charakter_Formalny.objects.get(pk=parsed)
        except Charakter_Formalny.DoesNotExist:
            return Q() if operator in ("!=", "not in") else Q(pk__in=[])
        q = Q(charakter_formalny__in=ch.get_descendants(include_self=True))
        return ~q if operator in ("!=", "not in") else q


def _has_autorzy_jednostka(model):
    """True, gdy model ma odwrotną relację 'autorzy' z FK 'jednostka'
    (Rekord/cache)."""
    try:
        rel = model._meta.get_field("autorzy")
    except FieldDoesNotExist:
        return False
    related = getattr(rel, "related_model", None)
    if related is None:
        return False
    return "jednostka" in {
        f.name for f in related._meta.get_fields() if isinstance(f, models.Field)
    }


def _has_charakter_formalny(model):
    """True, gdy model ma FK 'charakter_formalny' (Rekord/cache)."""
    try:
        f = model._meta.get_field("charakter_formalny")
    except FieldDoesNotExist:
        return False
    return getattr(f, "many_to_one", False)


class RelPickerSchemaMixin:
    """Mixin auto-generujący pickery ``<fk>__rel`` (patrz docstring modułu)."""

    def get_fields(self, model):
        fields = list(super().get_fields(model))
        fields += [f.name + _REL_SUFFIX for f in _picker_fks(model)]
        if _has_autorzy_jednostka(model):
            fields.append(_SUBUNITS_FIELD)
        if _has_charakter_formalny(model):
            fields.append(_CHARAKTER_SUB_FIELD)
        return fields

    def get_field_instance(self, model, field_name):
        if field_name == _SUBUNITS_FIELD:
            return JednostkaZPodjednostkamiField(
                model=model,
                name=_SUBUNITS_FIELD,
                nullable=True,
                queryset=_visible_qs(Jednostka),
                search_fields=_label_fields(Jednostka),
            )
        if field_name == _CHARAKTER_SUB_FIELD:
            return CharakterZPodrzednymiField(
                model=model,
                name=_CHARAKTER_SUB_FIELD,
                nullable=True,
                queryset=_visible_qs(Charakter_Formalny),
                search_fields=_label_fields(Charakter_Formalny),
            )
        if field_name.endswith(_REL_SUFFIX):
            fk_name = field_name[: -len(_REL_SUFFIX)]
            try:
                fk = model._meta.get_field(fk_name)
            except FieldDoesNotExist:
                fk = None
            if fk is not None and fk.is_relation and fk.related_model is not None:
                related = fk.related_model
                return AutocompleteField(
                    model=model,
                    name=field_name,
                    lookup_name=fk_name,
                    nullable=getattr(fk, "null", False),
                    queryset=_visible_qs(related),
                    search_fields=_label_fields(related),
                    label=_picker_label(related),
                )
        return super().get_field_instance(model, field_name)


class SekretyWykluczoneSchemaMixin:
    """Twarde cięcie poświadczeń ze schematu DjangoQL.

    1. ``excluded()`` — modele z :data:`APLIKACJE_WYKLUCZONE_Z_SCHEMATU` nie
       są osiągalne żadną ścieżką (djangoql pomija relacje do wykluczonych
       modeli).
    2. ``get_fields()`` — model użytkownika wystawia WYŁĄCZNIE pola z
       :data:`POLA_UZYTKOWNIKA_W_SCHEMACIE` (bez relacji, więc introspekcja
       djangoql nie idzie od niego dalej); z KAŻDEGO modelu znikają pola
       o nazwach poświadczeń (:func:`pole_z_sekretem`) oraz pola pochodne
       wskazujące na wykluczony model (agregat ``<rel>__count``).

    Musi być PIERWSZĄ bazą schematu, żeby filtrować finalną listę pól (już po
    pickerach/agregatach/częściach dat dokładanych przez klasy niżej w MRO).
    Wykluczenie robimy w ``excluded()``, a NIE przez atrybut ``exclude``, bo
    schematy z allow-listą ustawiają ``include`` — a djangoql zabrania
    ``include`` i ``exclude`` naraz.
    """

    def excluded(self, model):
        if model_wykluczony_z_schematu(model):
            return True
        return super().excluded(model)

    def resolve_unknown(self, model_cls, prev_relation, name_part):
        """Agregaty w składni z kropką (``<rel>.<pole>__sum`` itp.) są
        syntetyzowane przez djangoql poza ``get_fields()`` — dopuszczamy je
        tylko po polach, które ``get_fields()`` modelu docelowego wystawia
        (biała lista użytkownika, bez pól-poświadczeń, bez wykluczonych
        modeli)."""
        field = super().resolve_unknown(model_cls, prev_relation, name_part)
        source = getattr(field, "source_field", None)
        if source is None:
            return field
        related = getattr(field, "related_model", None)
        if related is None or self.excluded(related):
            return None
        if pole_z_sekretem(source):
            return None
        if source not in {_field_name(f) for f in self.get_fields(related)}:
            return None
        return field

    def get_fields(self, model):
        if model is _model_uzytkownika():
            return [
                f
                for f in super().get_fields(model)
                if _field_name(f) in POLA_UZYTKOWNIKA_W_SCHEMACIE
            ]
        return [
            f
            for f in super().get_fields(model)
            if not pole_z_sekretem(_field_name(f))
            and not model_wykluczony_z_schematu(getattr(f, "related_model", None))
        ]


#: FD#527: nowe nazwy pól w zapytaniach — ``alias: nazwa pola w modelu``.
#: KBN nie istnieje od lat, więc w zapytaniach można pisać ``punkty_mnisw``
#: i ``typ_mnisw``; dawne ``punkty_kbn`` i ``typ_kbn`` działają bez zmian
#: (zapytania zapisane w bazach instalacji ich używają). Kolumny w bazie
#: nazywają się po staremu — alias istnieje wyłącznie w języku zapytań.
ALIASY_POL = {
    "punkty_mnisw": "punkty_kbn",
    "typ_mnisw": "typ_kbn",
}


def _bez_aliasu(nazwa):
    """``punkty_mnisw`` → ``punkty_kbn``; także nazwy pochodne z ``__``
    (``typ_mnisw__rel``, ``punkty_mnisw__sum``). Inne nazwy bez zmian."""
    rdzen, separator, reszta = nazwa.partition("__")
    return ALIASY_POL.get(rdzen, rdzen) + separator + reszta


def nazwa_z_aliasem(nazwa):
    """Odwrotność :func:`_bez_aliasu`: nazwa-alias dla pola albo ``None``."""
    rdzen, separator, reszta = nazwa.partition("__")
    for alias, pole in ALIASY_POL.items():
        if rdzen == pole:
            return alias + separator + reszta
    return None


def _zamien_aliasy_w_nazwie(name, uzyte):
    """Podmienia aliasy w częściach nazwy (w miejscu); do ``uzyte`` dopisuje
    ``{prawdziwa nazwa: to, co wpisał użytkownik}``."""
    for i, czesc in enumerate(name.parts):
        prawdziwa = _bez_aliasu(czesc)
        if prawdziwa != czesc:
            uzyte[prawdziwa] = czesc
            name.parts[i] = prawdziwa


def _zamien_aliasy_w_drzewie(node, uzyte):
    """Podmienia aliasy w nazwach pól całego drzewa zapytania (w miejscu)."""
    from djangoql.ast import Logical, Name

    if isinstance(node.operator, Logical):
        _zamien_aliasy_w_drzewie(node.left, uzyte)
        _zamien_aliasy_w_drzewie(node.right, uzyte)
    elif isinstance(node.left, Name):
        _zamien_aliasy_w_nazwie(node.left, uzyte)


def _blad_z_nazwami_uzytkownika(blad, uzyte):
    """Ten sam błąd schematu, ale z nazwami pól w postaci wpisanej przez
    użytkownika (``typ_mnisw__rel``, nie ``typ_kbn__rel``)."""
    if not uzyte:
        return blad
    wzorzec = re.compile(
        r"(?<![\w.])(" + "|".join(re.escape(n) for n in uzyte) + r")(?![\w])"
    )
    komunikat = wzorzec.sub(lambda m: uzyte[m.group(1)], str(blad))
    if komunikat == str(blad):
        return blad
    wartosc = getattr(blad, "value", None)
    return type(blad)(komunikat, value=uzyte.get(wartosc, wartosc))


class AliasyPolSchemaMixin:
    """Aliasy nazw pól w zapytaniach DjangoQL (:data:`ALIASY_POL`).

    Alias jest podmieniany na prawdziwą nazwę pola w drzewie zapytania, zanim
    schemat cokolwiek z nim zrobi — dalej (walidacja, filtr ORM, adnotacje,
    odsiewanie kosza) wszystko działa na prawdziwych nazwach. djangoql buduje
    ścieżkę lookupu ORM wprost z części nazwy, więc podmiana „w locie" samej
    instancji pola nie wystarczyłaby dla relacji (``typ_mnisw.nazwa``).

    Musi być PIERWSZĄ bazą schematu. ``aliasy_w_podpowiedziach`` decyduje,
    czy aliasy trafiają na listę pól (podpowiedzi edytora); zapytania
    z aliasami są przyjmowane niezależnie od tej flagi.
    """

    aliasy_w_podpowiedziach = True

    def __init__(self, model):
        # Przed ``super()``: konstruktor bazy robi introspekcję schematu.
        self._aliasy_uzyte = {}
        self._glebokosc_validate_aliasow = 0
        super().__init__(model)

    def validate(self, node):
        # ``validate()`` rekuruje po sobie; aliasy z zapytania zbieramy na
        # węźle najwyższym (instancja schematu bywa długowieczna, więc słownik
        # jest zerowany przy każdym nowym zapytaniu).
        self._glebokosc_validate_aliasow += 1
        try:
            if self._glebokosc_validate_aliasow == 1:
                self._aliasy_uzyte = {}
                _zamien_aliasy_w_drzewie(node, self._aliasy_uzyte)
            return super().validate(node)
        except DjangoQLSchemaError as e:
            if self._glebokosc_validate_aliasow != 1:
                raise
            poprawiony = _blad_z_nazwami_uzytkownika(e, self._aliasy_uzyte)
            if poprawiony is e:
                raise
            raise poprawiony from e
        finally:
            self._glebokosc_validate_aliasow -= 1

    def resolve_name(self, name):
        # ``djangoql.breakdown`` woła ``build_filter`` z pominięciem
        # ``validate()`` — stąd podmiana także tutaj.
        _zamien_aliasy_w_nazwie(name, self._aliasy_uzyte)
        return super().resolve_name(name)

    def get_fields(self, model):
        fields = list(super().get_fields(model))
        if not self.aliasy_w_podpowiedziach:
            return fields
        aliasy = []
        for field in fields:
            alias = nazwa_z_aliasem(_field_name(field))
            if alias is None:
                continue
            if not isinstance(field, DjangoQLField):
                field = self.get_field_instance(model, field)
            if field is None:
                continue
            kopia = copy.copy(field)
            kopia.name = alias
            aliasy.append(kopia)
        return fields + aliasy


class ListaSlowQLField(StrField):
    """Lista słów w jednym polu (``slowa_kluczowe_eng``) pytana jak tekst.

    Warunek jest spełniony, gdy pasuje choć JEDNO słowo z listy; przeczenia
    (``!=``, ``!~``, ``not in``) — gdy nie pasuje żadne. Tak samo zachowuje się
    ``slowa_kluczowe.name`` dla słów polskich. ``= None`` znaczy „brak słów”
    (pusta kolumna albo pusta lista, którą zapisuje formularz).
    """

    _LOOKUPY = {
        "=": "contains",
        "in": "overlap",
        "~": "element_icontains",
        "startswith": "element_istartswith",
        "endswith": "element_iendswith",
    }
    _PRZECZENIA = {
        "!=": "=",
        "!~": "~",
        "not in": "in",
        "not startswith": "startswith",
        "not endswith": "endswith",
    }

    def get_lookup(self, path, operator, value):
        prosty = self._PRZECZENIA.get(operator, operator)
        if prosty not in self._LOOKUPY:
            raise DjangoQLSchemaError(
                f'Pole "{self.name}" to lista słów — nie można jej porównać '
                f'operatorem "{operator}".'
            )
        pole = "__".join([*path, self.get_lookup_name()])
        if value is None:
            q = Q(**{f"{pole}__isnull": True}) | Q(**{pole: []})
        else:
            if prosty == "=":
                value = [value]
            q = Q(**{f"{pole}__{self._LOOKUPY[prosty]}": value})
        return q if prosty == operator else ~q


class ListaSlowSchemaMixin:
    """Podpina :class:`ListaSlowQLField` pod pola ``ListaSlowField``."""

    def get_field_cls(self, field):
        if isinstance(field, ListaSlowField):
            return ListaSlowQLField
        return super().get_field_cls(field)


class BppQLSchema(
    AliasyPolSchemaMixin,
    SekretyWykluczoneSchemaMixin,
    WykluczSkasowaneMixin,
    RelPickerSchemaMixin,
    ListaSlowSchemaMixin,
    ExtrasSchema,
):
    """ExtrasSchema (agregaty + części dat) + auto-pickery ``<fk>__rel``.

    Wspólny dla widoku „Szukaj zapytaniem" i adminów (``djangoql_schema =
    BppQLSchema``). Mapa modeli jest budowana lazy per-model, więc ten sam
    schemat obsługuje dowolny model (Rekord, Autor, Wydawnictwo_*, Patent,
    Praca_Doktorska/Habilitacyjna, …).

    ``WykluczSkasowaneMixin`` domyślnie odsiewa kosz (soft-delete) —
    kontrakt „jak zobaczyć kosz" w ``bpp/djangoql_soft_delete.py``.
    """

    # Biała lista pól modelu użytkownika, wykluczenie modeli uwierzytelniania
    # i pól z poświadczeniami: patrz ``SekretyWykluczoneSchemaMixin``.


# ---------------------------------------------------------------------------
# Ograniczony schemat (allow-lista) — rdzeń bibliograficzny.
#
# Wspólny dla: widoku „Szukaj zapytaniem", walidacji eksportu
# multiseek→DjangoQL oraz eksportu schematu dla LLM. Adminy zostają na pełnym
# ``BppQLSchema``. Szczegóły i uzasadnienie doboru modeli:
# docs/superpowers/specs/2026-07-10-djangoql-schema-dla-llm-design.md
# ---------------------------------------------------------------------------

#: Allow-lista modeli DjangoQL osiągalnych z ``Rekord``: rdzeń bibliograficzny
#: + świadome „ratunki" (identyfikatory PBN, źródło informacji, zatrudnienie).
#: Trzymana jako etykiety ``app_label.Model`` (nie klasy) i rozwiązywana leniwie
#: przez ``apps.get_model`` — dzięki temu nie robimy top-level importów modeli
#: ``pbn_api``/``ewaluacja_common`` (uniknięcie cykli importów).
_SEARCH_ALLOWLIST_LABELS = (
    # rekord + typy publikacji
    "bpp.Rekord",
    "bpp.Wydawnictwo_Ciagle",
    "bpp.Wydawnictwo_Zwarte",
    "bpp.Patent",
    "bpp.Praca_Doktorska",
    "bpp.Praca_Habilitacyjna",
    # autorstwo
    "bpp.Autorzy",
    "bpp.Wydawnictwo_Ciagle_Autor",
    "bpp.Wydawnictwo_Zwarte_Autor",
    "bpp.Patent_Autor",
    "bpp.Autor",
    "bpp.Autor_Dyscyplina",
    "bpp.Autor_Jednostka",
    "bpp.Typ_Odpowiedzialnosci",
    "bpp.Funkcja_Autora",
    "bpp.Tytul",
    "bpp.Plec",
    # struktura organizacyjna (Faza C #438: „wydział" = Jednostka top-level,
    # osobny model Wydzial nie istnieje)
    "bpp.Jednostka",
    "bpp.Uczelnia",
    "bpp.RodzajJednostki",
    # źródło / miejsce wydania / wydawca
    "bpp.Zrodlo",
    "bpp.Konferencja",
    "bpp.Seria_Wydawnicza",
    "bpp.Wydawca",
    "bpp.Poziom_Wydawcy",
    "bpp.Rodzaj_Zrodla",
    "bpp.Zasieg_Zrodla",
    # słowniki klasyfikacyjne
    "bpp.Charakter_Formalny",
    "bpp.Typ_KBN",
    "bpp.Jezyk",
    "bpp.Dyscyplina_Naukowa",
    "bpp.Status_Korekty",
    # open access
    "bpp.Tryb_OpenAccess_Wydawnictwo_Ciagle",
    "bpp.Tryb_OpenAccess_Wydawnictwo_Zwarte",
    "bpp.Licencja_OpenAccess",
    "bpp.Wersja_Tekstu_OpenAccess",
    "bpp.Czas_Udostepnienia_OpenAccess",
    # patenty
    "bpp.Rodzaj_Prawa_Patentowego",
    # streszczenia i tytuły obcojęzyczne
    "bpp.Wydawnictwo_Ciagle_Streszczenie",
    "bpp.Wydawnictwo_Ciagle_Tytul",
    "bpp.Wydawnictwo_Zwarte_Streszczenie",
    "bpp.Wydawnictwo_Zwarte_Tytul",
    # zewnętrzne bazy danych (widok ZewnetrzneBazyDanychView to rekordowa
    # ścieżka zapytań multiseek „Zewnętrzna baza danych": zewnetrzne_bazy.baza)
    "bpp.Zewnetrzna_Baza_Danych",
    "bpp.ZewnetrzneBazyDanychView",
    "bpp.Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych",
    "bpp.Wydawnictwo_Zwarte_Zewnetrzna_Baza_Danych",
    # słowa kluczowe
    "taggit.Tag",
    # nagrody
    "bpp.Nagroda",
    "bpp.OrganPrzyznajacyNagrody",
    # identyfikatory PBN (ratunek A) + dane dyscyplin
    "pbn_api.Publication",
    "pbn_api.Scientist",
    "pbn_api.Institution",
    "pbn_api.Language",
    "pbn_api.Conference",
    "pbn_api.Publisher",
    "pbn_api.Journal",
    "bpp.Cache_Punktacja_Autora",
    # źródło informacji (ratunek B)
    "bpp.Zrodlo_Informacji",
    # zatrudnienie (ratunek C)
    "bpp.Grupa_Pracownicza",
    "bpp.Wymiar_Etatu",
    "bpp.Kierunek_Studiow",
    # nisze (ratunek D)
    "bpp.Charakter_PBN",
    "ewaluacja_common.Rodzaj_Autora",
)


def _resolve_search_allowlist():
    """Rozwiąż etykiety allow-listy na klasy modeli (leniwie, przez rejestr)."""
    from django.apps import apps

    return tuple(apps.get_model(label) for label in _SEARCH_ALLOWLIST_LABELS)


#: Wspólne źródło prawdy dla obu ograniczonych schematów. Rozwiązywane przy
#: imporcie modułu (a ten importowany jest dopiero po zapełnieniu rejestru
#: aplikacji — z adminów/widoków, nigdy z ``models.py``).
SEARCH_ALLOWLIST = _resolve_search_allowlist()


#: Modele, dla których w schemacie wyszukiwania udostępniamy TYLKO wskazane pola.
#: Uczelnia trzyma hasła (dspace/pbn/clarivate/orcid) i dziesiątki pól-ustawień —
#: w języku zapytań sens ma jedynie identyfikujące nazwa/skrot.
_RESTRICTED_FIELDS_LABELS = {
    "bpp.Uczelnia": ("nazwa", "skrot"),
}


def _restricted_fields():
    """Mapa {klasa modelu: {dozwolone pola}} rozwiązana z etykiet (leniwie)."""
    from django.apps import apps

    return {
        apps.get_model(label): set(names)
        for label, names in _RESTRICTED_FIELDS_LABELS.items()
    }


def _field_name(field):
    """Nazwa pola z pozycji ``get_fields`` — to bywa albo string (nazwa pola),
    albo instancja DjangoQLField (np. ``CountField`` z agregatów)."""
    return field if isinstance(field, str) else getattr(field, "name", "")


def _is_deprecated_field(model, name):
    """Pole do pominięcia w schemacie: ``legacy`` w nazwie albo marker
    „o znaczeniu historycznym" / „[Przestarzałe]" w help_text/verbose_name.

    Nazwy pickerów/agregatów/części dat (``<fk>__rel``, ``<pole>__year``) nie
    mają odpowiednika w ``_meta`` → nie są tykane.
    """
    if not name:
        return False
    if "legacy" in name.lower():
        return True
    try:
        field = model._meta.get_field(name)
    except FieldDoesNotExist:
        return False
    help_text = str(getattr(field, "help_text", "") or "").lower()
    verbose = str(getattr(field, "verbose_name", "") or "").lower()
    return "znaczeniu historyczn" in help_text or "przestarzał" in verbose


class DeprecatedAndRestrictedFieldsMixin:
    """Docina wynik ``get_fields`` KAŻDEGO modelu:

    1. modele z ``_RESTRICTED_FIELDS_LABELS`` (Uczelnia) pokazują tylko wskazane
       pola — bez haseł i ustawień;
    2. pola przestarzałe / ``legacy`` / „o znaczeniu historycznym" znikają
       zewsząd.

    Musi być PIERWSZĄ bazą schematu, żeby filtrować finalną listę pól (już po
    pickerach/agregatach dokładanych przez klasy niżej w MRO). ``get_fields``
    zwraca pozycje mieszane (stringi i instancje pól) — filtrujemy po nazwie,
    zachowując oryginalną pozycję.
    """

    #: Blocklist pól per model — ``{etykieta_modelu: {nazwy_pól}}``. Ukrywane
    #: PONAD deprecated/restricted. Domyślnie puste; ustawiane WYŁĄCZNIE na
    #: schematach agent-facing (``RekordLLMSchema``), NIE na web-edytorze — bo
    #: kontrakt web-edytora dla redaktorów świadomie wystawia np. ``email``.
    hidden_fields_labels = {}

    def _hidden_fields(self, model):
        """Nazwy pól do ukrycia dla ``model`` (z ``hidden_fields_labels``)."""
        from django.apps import apps

        return {
            name
            for label, names in self.hidden_fields_labels.items()
            if apps.get_model(label) is model
            for name in names
        }

    def get_fields(self, model):
        fields = list(super().get_fields(model))
        allowed = _restricted_fields().get(model)
        if allowed is not None:
            return [f for f in fields if _field_name(f) in allowed]
        hidden = self._hidden_fields(model)
        return [
            f
            for f in fields
            if _field_name(f) not in hidden
            and not _is_deprecated_field(model, _field_name(f))
        ]


class KtoZmienilField(AutocompleteField):
    """``utworzyl`` / ``ostatnio_zmienil`` na ``Rekord``: osoba z historii
    admina (:mod:`bpp.kto_zmienil`), wybrana z podpowiedzi albo wpisana
    (nazwisko, imię, login). ``= None``: prace bez wpisu w historii."""

    _PRZECZENIA = ("!=", "!~", "not in", "not startswith", "not endswith")

    def __init__(self, slad, **kwargs):
        super().__init__(
            name=slad.klucz, nullable=True, get_queryset=redaktorzy, **kwargs
        )
        self.slad = slad

    def get_lookup(self, path, operator, value):
        if operator in (">", ">=", "<", "<="):
            raise DjangoQLSchemaError(
                f'Pole "{self.name}" to osoba — nie można jej porównać '
                f'operatorem "{operator}".'
            )
        if value is None:
            q = self.slad.warunek(None, path)
        else:
            pasuje = Q(pk__in=[])
            for osoba in value if isinstance(value, list) else [value]:
                pk = self.parse_id(osoba)
                if isinstance(pk, int):
                    pasuje |= Q(pk=pk)
                elif osoba.strip():
                    pasuje |= Q(pk__in=szukaj_uzytkownikow(osoba).values("pk"))
            osoby = _model_uzytkownika().objects.filter(pasuje).values("pk")
            q = self.slad.warunek(osoby, path)
        return ~q if operator in self._PRZECZENIA else q


class KtoZmienilSchemaMixin:
    """Dokłada do ``Rekord`` pola :class:`KtoZmienilField`. Tylko w schematach
    dostępnych wyłącznie dla redakcji."""

    #: Podpowiedzi to nazwiska pracowników: opis bazy dla modelu AI ich nie ma.
    podpowiadaj_osoby = True

    def get_fields(self, model):
        fields = list(super().get_fields(model))
        if model._meta.label != "bpp.Rekord":
            return fields
        for slad in SLADY:
            pole = KtoZmienilField(slad, model=model)
            if not self.podpowiadaj_osoby:
                pole.suggest_options = False
                pole.object_reference = False
            fields.append(pole)
        return fields


class BppQLSchemaOgraniczony(
    DeprecatedAndRestrictedFieldsMixin, KtoZmienilSchemaMixin, BppQLSchema
):
    """``BppQLSchema`` (pickery ``<fk>__rel`` + agregaty) zawężony allow-listą do
    rdzenia bibliograficznego.

    Używany przez widok „Szukaj zapytaniem" oraz walidację eksportu
    multiseek→DjangoQL. Autocomplete i podpowiedzi obejmują tylko modele
    bibliograficzne — bez szumu z pipeline'ów PBN/importu/dedupu/ewaluacji.
    """

    include = SEARCH_ALLOWLIST


#: Modele-słowniki, których wartości WOLNO osadzić w commitowanym artefakcie:
#: standardowe tablice referencyjne BPP — identyczne między instalacjami,
#: niewrażliwe, o wysokiej wartości dydaktycznej dla LLM (uczą dopuszczalnych
#: wartości zapytań). Wszystko poza tą listą (tytuły publikacji, abstrakty,
#: nazwiska, nazwy jednostek, encje PBN) NIE osadza wartości — inaczej do repo
#: open-source trafiłyby dane konkretnej instytucji.
_SAFE_VALUE_TARGET_LABELS = (
    "bpp.Charakter_Formalny",
    "bpp.Typ_KBN",
    "bpp.Jezyk",
    "bpp.Dyscyplina_Naukowa",
    "bpp.Status_Korekty",
    "bpp.Typ_Odpowiedzialnosci",
    "bpp.Funkcja_Autora",
    "bpp.Tytul",
    "bpp.Plec",
    "bpp.RodzajJednostki",
    "bpp.Rodzaj_Zrodla",
    "bpp.Zasieg_Zrodla",
    "bpp.Poziom_Wydawcy",
    "bpp.Rodzaj_Prawa_Patentowego",
    "bpp.Tryb_OpenAccess_Wydawnictwo_Ciagle",
    "bpp.Tryb_OpenAccess_Wydawnictwo_Zwarte",
    "bpp.Licencja_OpenAccess",
    "bpp.Wersja_Tekstu_OpenAccess",
    "bpp.Czas_Udostepnienia_OpenAccess",
    "bpp.Zewnetrzna_Baza_Danych",
    "bpp.Zrodlo_Informacji",
    "bpp.Grupa_Pracownicza",
    "bpp.Wymiar_Etatu",
    "bpp.Kierunek_Studiow",
    "bpp.Charakter_PBN",
    "ewaluacja_common.Rodzaj_Autora",
)


#: Per-relacyjny limit osadzanych wartości dla bezpiecznych słowników. Liczba
#: (a nie ``True``!) omija w djangoql-iplweb >= 0.31.1 zarówno twardy cap
#: ``MAX_SUGGESTED_VALUES`` (20 — tyle dałoby ``True``), jak i globalny próg
#: ``--max-fk-options`` (0 w komendzie). Dzięki temu do artefaktu trafiają PEŁNE
#: słowniki (np. wszystkie ~487 języków, komplet dyscyplin), a nie tylko pierwsze
#: 20 alfabetycznie. Wartość jest górnym ograniczeniem bezpieczeństwa: żaden
#: standardowy słownik referencyjny BPP nie zbliża się do tej liczności, więc
#: nic realnie nie jest ucinane; gdyby jednak tabela urosła ponad limit, djangoql
#: zwyczajnie pominie ją (zamiast wysypać ogromną listę w prompt).
_EMBED_ALL_VALUES = 10_000


def _build_llm_fk_options():
    """``fk_options`` dla eksportu LLM: dla każdego FK/​O2O w allow-liście, którego
    cel to bezpieczny słownik (:data:`_SAFE_VALUE_TARGET_LABELS`), wymuś
    osadzenie KOMPLETU wartości (``_EMBED_ALL_VALUES``). Reszta relacji przy
    ``--max-fk-options 0`` nie osadza nic → artefakt jest deterministyczny
    i wolny od danych instytucji.
    """
    from django.apps import apps

    safe = {apps.get_model(label) for label in _SAFE_VALUE_TARGET_LABELS}
    options = {}
    for owner in SEARCH_ALLOWLIST:
        for field in owner._meta.get_fields():
            is_fk = getattr(field, "many_to_one", False) or getattr(
                field, "one_to_one", False
            )
            if is_fk and not field.auto_created and field.related_model in safe:
                options.setdefault(owner, {})[field.name] = _EMBED_ALL_VALUES
    return options


#: Pola ukrywane w schemacie AGENT-FACING (API ``/api/v1/zapytanie/`` + eksport
#: LLM), świadomie NIE w web-edytorze ``/zapytanie/`` (BppQLSchemaOgraniczony):
#: redaktor w przeglądarce ma pełny kontrakt (np. filtr po ``email``). Cel:
#: ograniczyć powierzchnię FILTROWANIA (atak-wyrocznia) dla zautomatyzowanego
#: dostępu przez API/MCP — pola nie są zwracane w odpowiedzi, ale dałyby się
#: oracle-ować przez ``~``/``=``/``startswith``. Wolnotekstowe notatki
#: (``adnotacje``), kontaktowe PII (``email``, ``telefon``) oraz data urodzenia
#: (``urodzony`` — filtr ``=``/zakres jako wyrocznia po dacie urodzenia) —
#: poza zasięgiem agenta. Świadomie zachowane (decyzja): ``system_kadrowy_id``,
#: ``pbn_uid`` (trawersacja do PBN), ``poprzednie_nazwiska``.
#:
#: ``punktacja_wewnetrzna`` jest ukryta z innego powodu: uczelnie jej nie
#: używają, a modele AI myliły ją z punktami ministerialnymi (``punkty_kbn``).
_LLM_HIDDEN_FIELDS_LABELS = {
    "bpp.Autor": {"email", "telefon", "adnotacje", "urodzony"},
    "bpp.Autor_Jednostka": {"telefon"},
    "bpp.Jednostka": {"email"},
    "bpp.Rekord": {"adnotacje", "punktacja_wewnetrzna"},
    "bpp.Wydawnictwo_Ciagle": {"adnotacje", "punktacja_wewnetrzna"},
    "bpp.Wydawnictwo_Zwarte": {"adnotacje", "punktacja_wewnetrzna"},
    "bpp.Patent": {"adnotacje", "punktacja_wewnetrzna"},
    "bpp.Praca_Doktorska": {"adnotacje", "punktacja_wewnetrzna"},
    "bpp.Praca_Habilitacyjna": {"adnotacje", "punktacja_wewnetrzna"},
}


class RekordLLMSchema(
    AliasyPolSchemaMixin,
    WykluczSkasowaneMixin,
    DeprecatedAndRestrictedFieldsMixin,
    KtoZmienilSchemaMixin,
    SekretyWykluczoneSchemaMixin,
    ListaSlowSchemaMixin,
    ExtrasSchema,
):
    """Schemat dla eksportu opisu DjangoQL do promptu LLM.

    Baza ``ExtrasSchema`` (agregaty + części dat), **bez** pickerów
    ``<fk>__rel`` z ``BppQLSchema`` — te generują szum (``FieldError`` w logu,
    puste object_reference) i dla LLM są zbędne (uczymy notacji z kropką).
    Ta sama ``SEARCH_ALLOWLIST`` co widok, więc zapytania napisane wg tego
    schematu są poprawne wobec pełniejszego schematu widoku.

    ``fk_options`` wymusza osadzanie wartości tylko dla bezpiecznych słowników;
    w połączeniu z ``--max-fk-options 0`` (domyślnie w komendzie) daje
    deterministyczny, wolny od danych instytucji artefakt.
    """

    include = SEARCH_ALLOWLIST
    hidden_fields_labels = _LLM_HIDDEN_FIELDS_LABELS
    podpowiadaj_osoby = False
    #: Zapytania z aliasami (``punkty_mnisw``) są przyjmowane, ale opis schematu
    #: dla LLM wymienia każde pole raz — duplikaty tylko puchłyby w prompcie.
    aliasy_w_podpowiedziach = False
    fk_options = _build_llm_fk_options()
    #: Twarda lista celów, których nazwy NIGDY nie trafiają do artefaktu —
    #: niezależnie od fk_options i --max-fk-options (wymaga djangoql-iplweb
    #: >= 0.30.3). Nazwy jednostek, wydziałów i uczelni to dane instytucji,
    #: nie standardowe słowniki — nie mają prawa wyciec nawet przy regeneracji
    #: z --max-fk-options > 0. Faza C (#438): wydziały to jednostki top-level,
    #: więc ``bpp.Jednostka`` zakrywa też ich nazwy.
    no_value_targets = ("bpp.Jednostka", "bpp.Uczelnia")
