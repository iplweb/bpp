"""Operacje redakcji (bez warstwy HTTP): utworzenie, zmiana, plik, historia,
przywrócenie wersji.

Podgląd i zapis to ta sama funkcja: ``_w_transakcji`` uruchamia ją
w ``transaction.atomic()`` i — dla podglądu albo przy błędach — wycofuje
transakcję wyjątkiem-wartownikiem. Podgląd widzi więc triggery bazy (opis
bibliograficzny) i walidację modeli dokładnie tak, jak zobaczy je zapis.
Wycofanie nie obejmuje plików na dysku — dlatego podgląd pliku niczego nie
zapisuje (``dolacz_plik``).
"""

import base64
import binascii
import logging
import os
from dataclasses import dataclass, field

import denorm
from django.conf import settings
from django.contrib.admin import site as admin_site
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.urls import NoReverseMatch, reverse
from django.utils import formats, timezone
from django.utils.html import strip_tags
from reversion.models import Version

from bpp.admin.helpers import (
    poszukaj_duplikatu_pola_www_i_ewentualnie_zmien,
    sprawdz_duplikaty_www_doi,
)
from bpp.admin.helpers.pbn_api.gui import sprobuj_policzyc_sloty
from bpp.admin.helpers.wersje import PrzeszkodaPrzywrocenia
from bpp.const import TRYB_DOSTEPU
from bpp.models import Element_Repozytorium
from bpp.models.sloty.core import IPunktacjaCacher
from bpp.wersjonowanie import zarejestruj_utworzenie, zmiana_rekordu
from import_common.core.publikacja import matchuj_publikacje

from . import autorzy as autorzy_mod
from . import pola as pola_mod
from .typy import typ_modelu

logger = logging.getLogger(__name__)

#: Domyślny limit rozmiaru dołączanego pliku (bajty).
MAKS_ROZMIAR_PLIKU = 50 * 1024 * 1024

DOZWOLONE_ROZSZERZENIA = (
    ".pdf",
    ".doc",
    ".docx",
    ".odt",
    ".rtf",
    ".txt",
    ".jpg",
    ".jpeg",
    ".png",
)

TRYBY_DOSTEPU = {
    "niejawny": TRYB_DOSTEPU.NIEJAWNY.value,
    "tylko_w_sieci": TRYB_DOSTEPU.TYLKO_W_SIECI.value,
    "jawny": TRYB_DOSTEPU.JAWNY.value,
}


class _Wycofaj(Exception):
    """Wartownik: wycofaj transakcję podglądu (albo zapisu z błędami)."""


@dataclass
class Kontekst:
    """Kto i skąd wykonuje operację."""

    user: object
    uczelnia: object
    #: aplikacja OAuth (``request.auth.application``) albo ``None``
    aplikacja: object = None
    #: ``HttpRequest`` — dla pomocników admina (``create_revision``,
    #: ``log_change``)
    request: object = None

    def opis_zrodla(self):
        nazwa = getattr(self.aplikacja, "name", "") or ""
        return f"API / MCP ({nazwa})" if nazwa else "API / MCP"


@dataclass
class Wynik:
    bledy: list = field(default_factory=list)
    ostrzezenia: list = field(default_factory=list)
    dane: dict = field(default_factory=dict)
    #: dopasowania autorów do pokazania (indeks pozycji → kandydaci)
    kandydaci: dict = field(default_factory=dict)


def komunikaty_bledu(e):
    """``ValidationError`` → lista zdań (z nazwą pola, gdy jest)."""
    if hasattr(e, "error_dict"):
        return [
            f"{pole}: {m}" if pole != "__all__" else m
            for pole, bledy in e.message_dict.items()
            for m in bledy
        ]
    return list(e.messages)


def _w_transakcji(fn, *, zatwierdz):
    wynik = Wynik()
    try:
        with transaction.atomic():
            fn(wynik)
            if wynik.bledy or not zatwierdz:
                raise _Wycofaj
    except _Wycofaj:
        pass  # celowe wycofanie: podgląd albo błędy zebrane w ``wynik.bledy``
    except ValidationError as e:
        wynik.bledy.extend(komunikaty_bledu(e))
    except IntegrityError:
        logger.warning(
            "Redakcja przez API: naruszenie ograniczenia bazy", exc_info=True
        )
        wynik.bledy.append(
            "Zapis koliduje z danymi w bazie (np. ten sam autor dwa razy "
            "z tym samym typem odpowiedzialności). Nic nie zapisano."
        )
    return wynik


class _ZbieraczKomunikatow:
    """Udaje ``request._messages`` — pomocniki admina zgłaszają przez
    ``messages`` duplikaty DOI/WWW i stan punktacji; tu zbieramy je jako
    ostrzeżenia dla klienta API."""

    def __init__(self):
        self.komunikaty = []

    def add(self, level, message, extra_tags=""):
        self.komunikaty.append(strip_tags(str(message)))


class _ZadanieKomunikatow:
    def __init__(self, request):
        self._messages = _ZbieraczKomunikatow()
        self._request = request

    def __getattr__(self, nazwa):
        return getattr(self._request, nazwa)


def _pomocniki_admina(obj, ctx, wynik, *, przed_zapisem):
    zadanie = _ZadanieKomunikatow(ctx.request)
    if przed_zapisem:
        poszukaj_duplikatu_pola_www_i_ewentualnie_zmien(zadanie, obj)
    else:
        sprawdz_duplikaty_www_doi(zadanie, obj)
        sprobuj_policzyc_sloty(zadanie, obj)
    wynik.ostrzezenia.extend(zadanie._messages.komunikaty)


def _mozliwy_duplikat(obj, wynik):
    tytul = obj.tytul_oryginalny
    if not tytul or not obj.rok:
        return
    duplikat = matchuj_publikacje(
        type(obj),
        tytul,
        obj.rok,
        doi=obj.doi or None,
        exclude_pks=[obj.pk] if obj.pk else None,
    )
    if duplikat is not None:
        wynik.ostrzezenia.append(
            f"Możliwy duplikat: {duplikat} (ID {duplikat.pk}) — sprawdź, czy ta "
            "praca nie jest już w bazie."
        )


def adresy(obj):
    typ = typ_modelu(type(obj))
    opts = obj._meta
    wynik = {"typ": typ, "id": obj.pk}
    try:
        wynik["url_admin"] = reverse(
            f"admin:{opts.app_label}_{opts.model_name}_change", args=(obj.pk,)
        )
    except NoReverseMatch:
        logger.warning("Brak adresu admina dla %s", opts.label)
    if getattr(obj, "slug", None):
        try:
            wynik["url"] = reverse("bpp:browse_praca_by_slug", args=(obj.slug,))
        except NoReverseMatch:
            logger.warning("Brak adresu strony pracy (bpp:browse_praca_by_slug)")
    return wynik


def _stan(obj):
    obj.refresh_from_db()
    return {
        "rekord": pola_mod.migawka(obj),
        "autorzy": autorzy_mod.opis_autorow(obj),
        "opis_bibliograficzny": strip_tags(obj.opis_bibliograficzny_cache or ""),
    }


def _przelicz_punktacje(obj):
    cacher = IPunktacjaCacher(obj)
    if cacher.canAdapt():
        cacher.removeEntries()
        cacher.rebuildEntries()


def _slowa_kluczowe(obj, dane):
    if pola_mod.SLOWA_KLUCZOWE in dane and isinstance(
        dane[pola_mod.SLOWA_KLUCZOWE], list
    ):
        obj.slowa_kluczowe.set(
            [str(s).strip() for s in dane[pola_mod.SLOWA_KLUCZOWE] if str(s).strip()]
        )


def _waliduj(obj):
    obj.full_clean(exclude=list(pola_mod.POLA_NIEEDYTOWALNE), validate_unique=False)


def _deferred(model):
    return denorm.deferred(f"{model._meta.label}.cached_punkty_dyscyplin")


def utworz(model, tresc, ctx, *, zatwierdz):
    """Utwórz rekord ``model`` z ``tresc`` (``dane`` + ``autorzy``)."""
    dane = tresc.get("dane") or {}
    lista_autorow = tresc.get("autorzy") or []

    def wykonaj(wynik):
        if not isinstance(dane, dict):
            wynik.bledy.append("dane: oczekiwano obiektu z polami rekordu.")
            return
        obj = model()
        pola_mod.ustaw_pola(obj, dane, wynik.bledy)
        pola_mod.uzupelnij_domyslne(obj)
        if not obj.adnotacje:
            obj.adnotacje = f"Dodano przez {ctx.opis_zrodla()}"
        pozycje = autorzy_mod.rozwiaz_autorow(
            lista_autorow,
            model=model,
            rekord=None,
            rok=obj.rok,
            uczelnia=ctx.uczelnia,
            bledy=wynik.bledy,
            ostrzezenia=wynik.ostrzezenia,
            kandydaci=wynik.kandydaci,
        )
        if not lista_autorow:
            wynik.ostrzezenia.append("Rekord nie ma autorów.")
        if wynik.bledy:
            return
        _waliduj(obj)
        _pomocniki_admina(obj, ctx, wynik, przed_zapisem=True)
        with _deferred(model):
            obj.save()
            _slowa_kluczowe(obj, dane)
            autorzy_mod.zapisz_autorow(obj, pozycje, ctx.user)
        _przelicz_punktacje(obj)
        _mozliwy_duplikat(obj, wynik)
        _pomocniki_admina(obj, ctx, wynik, przed_zapisem=False)
        zarejestruj_utworzenie(ctx.user, obj, f"Utworzono przez {ctx.opis_zrodla()}")
        wynik.dane = {**_stan(obj), **adresy(obj)}
        nowi = [p for p in pozycje if p.nowy_autor]
        if nowi:
            wynik.ostrzezenia.append(
                "Zostaną dodani nowi autorzy: "
                + ", ".join(
                    f"{p.nowy_autor['nazwisko']} {p.nowy_autor['imiona']}" for p in nowi
                )
            )

    return _w_transakcji(wykonaj, zatwierdz=zatwierdz)


def zmien(obj, tresc, ctx, *, zatwierdz):
    """Zmień pola (``zmiany``) i/lub listę autorów (``autorzy``) ``obj``."""
    zmiany = tresc.get("zmiany") or {}
    lista_autorow = tresc.get("autorzy")
    model = type(obj)

    def wykonaj(wynik):
        if not isinstance(zmiany, dict):
            wynik.bledy.append("zmiany: oczekiwano obiektu z polami rekordu.")
            return
        if not zmiany and lista_autorow is None:
            wynik.bledy.append("Podaj „zmiany” (pola) i/lub „autorzy” (pełna lista).")
            return
        przed = _stan(obj)
        with zmiana_rekordu(
            ctx.user, obj, f"Zmieniono przez {ctx.opis_zrodla()}"
        ) as zmiana:
            pola_mod.ustaw_pola(obj, zmiany, wynik.bledy)
            pozycje = None
            if lista_autorow is not None:
                pozycje = autorzy_mod.rozwiaz_autorow(
                    lista_autorow,
                    model=model,
                    rekord=obj,
                    rok=obj.rok,
                    uczelnia=ctx.uczelnia,
                    bledy=wynik.bledy,
                    ostrzezenia=wynik.ostrzezenia,
                    kandydaci=wynik.kandydaci,
                )
            if wynik.bledy:
                zmiana.pomin = True
                return
            _waliduj(obj)
            _pomocniki_admina(obj, ctx, wynik, przed_zapisem=True)
            with _deferred(model):
                obj.save()
                _slowa_kluczowe(obj, zmiany)
                if pozycje is not None:
                    autorzy_mod.zapisz_autorow(obj, pozycje, ctx.user)
            _przelicz_punktacje(obj)
            po = _stan(obj)
            zmiany_pol = pola_mod.roznice(przed["rekord"], po["rekord"], model)
            zmiany_autorow = autorzy_mod.roznice_autorow(
                przed["autorzy"], po["autorzy"]
            )
            if not zmiany_pol and not zmiany_autorow:
                zmiana.pomin = True
                wynik.ostrzezenia.append("Nic się nie zmienia.")
            else:
                opis = [z["etykieta"] for z in zmiany_pol]
                if zmiany_autorow:
                    opis.append("autorzy")
                zmiana.komentarz += f". Zmieniono: {', '.join(opis)}."
            _pomocniki_admina(obj, ctx, wynik, przed_zapisem=False)
        wynik.dane = {
            **po,
            **adresy(obj),
            "zmiany": zmiany_pol,
            "zmiany_autorow": zmiany_autorow,
            "opis_bibliograficzny_przed": przed["opis_bibliograficzny"],
        }

    return _w_transakcji(wykonaj, zatwierdz=zatwierdz)


def zawartosc_pliku(tresc, plik_przeslany):
    """``(bajty, nazwa)`` z multipart albo z ``plik_base64`` + ``nazwa_pliku``.
    ``ValidationError``, gdy brak pliku albo base64 jest błędny."""
    if plik_przeslany is not None:
        return plik_przeslany.read(), plik_przeslany.name
    zakodowany = tresc.get("plik_base64")
    if not zakodowany:
        raise ValidationError(
            "Brak pliku: wyślij multipart z polem „plik” albo JSON z "
            "„plik_base64” i „nazwa_pliku”."
        )
    try:
        bajty = base64.b64decode(zakodowany, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValidationError("plik_base64: niepoprawne kodowanie base64.") from e
    return bajty, str(tresc.get("nazwa_pliku") or "plik.pdf")


def dolacz_plik(obj, tresc, bajty, nazwa, ctx, *, zatwierdz):
    """Dołącz plik do rekordu jako element repozytorium."""
    wynik = Wynik()
    nazwa = os.path.basename(nazwa or "").strip() or "plik.pdf"
    rozszerzenie = os.path.splitext(nazwa)[1].lower()
    maks = getattr(settings, "REDAKCJA_MAKS_ROZMIAR_PLIKU", MAKS_ROZMIAR_PLIKU)
    if rozszerzenie not in DOZWOLONE_ROZSZERZENIA:
        wynik.bledy.append(
            f"Niedozwolony typ pliku {rozszerzenie or '(brak rozszerzenia)'} — "
            f"dozwolone: {', '.join(DOZWOLONE_ROZSZERZENIA)}."
        )
    if not bajty:
        wynik.bledy.append("Plik jest pusty.")
    elif len(bajty) > maks:
        wynik.bledy.append(
            f"Plik ma {len(bajty) // (1024 * 1024)} MB — limit to "
            f"{maks // (1024 * 1024)} MB."
        )
    if rozszerzenie == ".pdf" and bajty and not bajty.startswith(b"%PDF"):
        wynik.bledy.append("Plik nie wygląda na PDF (brak nagłówka %PDF).")
    tryb = tresc.get("tryb_dostepu") or "niejawny"
    if tryb not in TRYBY_DOSTEPU:
        wynik.bledy.append(
            f"tryb_dostepu: jedno z {', '.join(TRYBY_DOSTEPU)} (domyślnie niejawny)."
        )
    rodzaj = str(tresc.get("rodzaj") or "pełny tekst")[:200]
    wynik.dane = {
        **adresy(obj),
        "plik": {
            "nazwa_pliku": nazwa,
            "rozmiar": len(bajty or b""),
            "rodzaj": rodzaj,
            "tryb_dostepu": tryb,
        },
        "pliki_rekordu": [
            {"nazwa_pliku": e.nazwa_pliku, "rodzaj": e.rodzaj}
            for e in Element_Repozytorium.objects.filter(
                content_type=ContentType.objects.get_for_model(obj),
                object_id=obj.pk,
            )
        ],
    }
    if wynik.bledy or not zatwierdz:
        return wynik
    with (
        transaction.atomic(),
        zmiana_rekordu(
            ctx.user,
            obj,
            f"Dołączono plik „{nazwa}” przez {ctx.opis_zrodla()}",
        ),
    ):
        Element_Repozytorium.objects.create(
            rekord=obj,
            rodzaj=rodzaj,
            nazwa_pliku=nazwa[:200],
            tryb_dostepu=TRYBY_DOSTEPU[tryb],
            plik=ContentFile(bajty, name=nazwa),
        )
    return wynik


def historia(obj):
    """Wersje rekordu (najnowsza pierwsza)."""
    wersje = (
        Version.objects.get_for_object(obj)
        .select_related("revision", "revision__user", "revision__zrodlo_zmiany")
        .order_by("-revision__date_created", "-pk")
    )
    wynik = []
    for i, v in enumerate(wersje):
        rewizja = v.revision
        zrodlo = getattr(rewizja, "zrodlo_zmiany", None)
        wynik.append(
            {
                "wersja": v.pk,
                "aktualna": i == 0,
                "data": timezone.localtime(rewizja.date_created).isoformat(),
                "uzytkownik": str(rewizja.user) if rewizja.user else None,
                "komentarz": rewizja.get_comment(),
                "zrodlo": zrodlo.get_zrodlo_display() if zrodlo else None,
                "aplikacja": (zrodlo.aplikacja_nazwa or None) if zrodlo else None,
            }
        )
    return wynik


def admin_modelu(model):
    return admin_site._registry[model]


def przywroc(obj, wersja_pk, ctx, *, zatwierdz):
    """Przywróć wersję ``wersja_pk`` rekordu — ta sama logika co przycisk
    „Przywróć tę wersję” w adminie (``HistoriaWersjiMixin``)."""
    wynik = Wynik()
    model = type(obj)
    adm = admin_modelu(model)
    wersja = (
        Version.objects.get_for_model(model)
        .filter(pk=wersja_pk, object_id=str(obj.pk))
        .select_related("revision")
        .first()
    )
    if wersja is None:
        wynik.bledy.append(
            f"Brak wersji {wersja_pk} tego rekordu (lista: …/historia/)."
        )
        return wynik
    if getattr(obj, "deleted_at", None) is not None:
        wynik.bledy.append("Rekord jest w koszu — najpierw przywróć go z kosza.")
        return wynik
    aktualna_pk = adm._aktualna_wersja_pk(str(obj.pk))
    data = formats.date_format(
        timezone.localtime(wersja.revision.date_created), "j E Y, H:i"
    )
    if wersja.pk == aktualna_pk or adm._tresc_jak_aktualna(obj, wersja, aktualna_pk):
        wynik.bledy.append(
            f"Wersja z {data} ma taką samą treść jak obecny stan rekordu — "
            "nie ma czego przywracać."
        )
        return wynik
    przed = _stan(obj)

    def wykonaj(w):
        try:
            rezultat = adm.przywroc_wersje(ctx.request, obj, wersja)
        except PrzeszkodaPrzywrocenia as e:
            w.bledy.append(e.komunikat())
            return
        swiezy = rezultat.rekord
        po = _stan(swiezy)
        if rezultat.pominiete_w_koszu:
            w.ostrzezenia.append(
                "Nie zostaną przywrócone pozycje z kosza: "
                + ", ".join(rezultat.pominiete_w_koszu)
            )
        w.dane = {
            **po,
            **adresy(swiezy),
            "wersja_przywracana": {"wersja": wersja.pk, "data": data},
            "zmiany": pola_mod.roznice(przed["rekord"], po["rekord"], model),
            "zmiany_autorow": autorzy_mod.roznice_autorow(
                przed["autorzy"], po["autorzy"]
            ),
            "komentarz": rezultat.komentarz,
        }

    return _w_transakcji(wykonaj, zatwierdz=zatwierdz)
