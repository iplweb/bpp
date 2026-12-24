"""System checki aplikacji ``bpp``.

- ``bpp.W001``: konta staff bez przypisanych uczelni (instalacja
  wielouczelniana).
- ``bpp.W101``–``bpp.W104``: szyfrowanie sekretów integracji
  (EncryptedTextField).
- ``bpp.W201``: logowanie Microsoft bez konkretnego katalogu (tenanta).
- ``bpp.W301``: uczelnia bez ustawionej obcej jednostki (FD#640).
- ``bpp.W401``: model ``managed = False`` bez tabeli/widoku w bazie.
- ``bpp.W501``: ``run-site`` nie przebudował motywów z konfiguratora wyglądu
  (tylko lokalnie, ``DEBUG``).

Wszystkie są ostrzeżeniami (Warning) — nie blokują startu, ``migrate`` ani
buildu. Checki zaglądające do bazy mają tag ``Tags.database`` i działają
tylko, gdy Django przekaże listę baz (``migrate``,
``check --database default``), więc zwykłe ``check``/``runserver``/
``collectstatic`` nie dotykają bazy.
"""

import logging

from django.conf import settings
from django.core import checks
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, connections, transaction

logger = logging.getLogger(__name__)

W001_ID = "bpp.W001"

MAKS_LOGINOW = 10


@checks.register(checks.Tags.database)
def konta_staff_bez_uczelni_check(app_configs, databases=None, **kwargs):
    """Ostrzeż o kontach staff bez przypisanych uczelni w instalacji
    wielouczelnianej.

    Pusta relacja ``accessible_uczelnie`` oznacza dostęp do panelu
    administracyjnego wszystkich uczelni (kompatybilność wsteczna). Przy
    więcej niż jednej uczelni operator powinien o tym wiedzieć.
    """
    if not databases:
        return []

    from bpp.konta_bez_uczelni import jest_wiele_uczelni, konta_staff_bez_uczelni

    try:
        if not jest_wiele_uczelni():
            return []

        konta = (
            konta_staff_bez_uczelni()
            .order_by("username")
            .values_list("username", flat=True)
        )
        liczba = konta.count()
        if not liczba:
            return []
        loginy = list(konta[:MAKS_LOGINOW])
    except DatabaseError:
        # Tabele mogą jeszcze nie istnieć (check przed pierwszym ``migrate``)
        # — wtedy nie ma czego sprawdzać.
        return []

    lista = ", ".join(loginy)
    if liczba > len(loginy):
        lista += f" (i {liczba - len(loginy)} innych)"

    return [
        checks.Warning(
            f"W systemie jest więcej niż jedna uczelnia, a {liczba} aktywnych "
            f"kont z dostępem do panelu (is_staff, bez superusera) nie ma "
            f"przypisanych dostępnych uczelni: {lista}.",
            hint="Konta bez przypisanych uczelni mają dostęp do panelu "
            "administracyjnego WSZYSTKICH uczelni. Przypisz im uczelnie "
            "w adminie (edycja użytkownika → sekcja „Dostęp do uczelni”).",
            id=W001_ID,
        )
    ]


W301_ID = "bpp.W301"


@checks.register(checks.Tags.database)
def uczelnia_bez_obcej_jednostki_check(app_configs, databases=None, **kwargs):
    """FD#640: uczelnia bez ``obca_jednostka``. Autora spoza uczelni można
    zgłosić (formularz zgłaszania prac) wyłącznie z obcą jednostką uczelni —
    bez niej takiego autora nie da się zgłosić. Jednostki NIE zakładamy
    automatycznie: redakcja ustawia ją ręcznie."""
    if not databases:
        return []

    from bpp.models import Uczelnia

    try:
        bez_obcej = list(
            Uczelnia.objects.filter(obca_jednostka=None)
            .order_by("nazwa")
            .values_list("nazwa", flat=True)
        )
    except DatabaseError:
        # Tabele mogą jeszcze nie istnieć (check przed pierwszym ``migrate``).
        return []

    return [
        checks.Warning(
            f"Uczelnia „{nazwa}” nie ma ustawionej obcej jednostki — w "
            "formularzu zgłaszania prac nie da się zgłosić autora spoza "
            "uczelni.",
            hint="Ustaw ręcznie w module redagowania: Uczelnia → pole "
            "„Obca jednostka” (jednostka z wyłączonym „Skupia pracowników”).",
            id=W301_ID,
        )
        for nazwa in bez_obcej
    ]


W_BRAK_KLUCZA = "bpp.W101"
W_ZLY_KLUCZ = "bpp.W102"
W_NIEODSZYFROWALNE = "bpp.W103"
W_JAWNE = "bpp.W104"

_PODPOWIEDZ_KLUCZ = (
    'Wygeneruj: python -c "from cryptography.fernet import Fernet; '
    'print(Fernet.generate_key().decode())" i ustaw jako env '
    "DJANGO_BPP_FIELD_ENCRYPTION_KEY (zrób kopię zapasową klucza)."
)


@checks.register(checks.Tags.security)
def klucz_szyfrowania_check(app_configs, **kwargs):
    from bpp.fields import multifernet

    try:
        mf = multifernet()
    except ImproperlyConfigured as e:
        return [checks.Warning(str(e), hint=_PODPOWIEDZ_KLUCZ, id=W_ZLY_KLUCZ)]
    if mf is None:
        return [
            checks.Warning(
                "Brak klucza DJANGO_BPP_FIELD_ENCRYPTION_KEY — sekrety "
                "integracji (tokeny PBN, hasła Clarivate/DSpace, sekret ORCID) "
                "są zapisywane w bazie bez szyfrowania.",
                hint=_PODPOWIEDZ_KLUCZ,
                id=W_BRAK_KLUCZA,
            )
        ]
    return []


@checks.register(checks.Tags.database)
def sekrety_w_bazie_check(app_configs, databases=None, **kwargs):
    if not databases or "default" not in databases:
        return []

    from bpp.fields import multifernet
    from bpp.sekrety import kolumny_szyfrowane, stan_kolumny

    try:
        jest_klucz = multifernet() is not None
    except ImproperlyConfigured:
        return []  # zgłasza to klucz_szyfrowania_check

    connection = connections["default"]
    nieodszyfrowalne = []
    jawne = []
    try:
        with transaction.atomic(using="default"):
            for tabela, kolumna in kolumny_szyfrowane():
                stan = stan_kolumny(connection, tabela, kolumna)
                if stan.nieodszyfrowalne:
                    nieodszyfrowalne.append(
                        f"{tabela}.{kolumna} ({stan.nieodszyfrowalne})"
                    )
                if stan.jawne:
                    jawne.append(f"{tabela}.{kolumna} ({stan.jawne})")
    except DatabaseError as e:
        # Baza niedostępna albo jeszcze niezmigrowana — nic do sprawdzenia.
        logger.debug("Pomijam sprawdzenie sekretów w bazie: %s", e)
        return []

    wynik = []
    if nieodszyfrowalne:
        wynik.append(
            checks.Warning(
                "W bazie są zaszyfrowane sekrety integracji, których nie da "
                "się odszyfrować aktualnym kluczem: "
                + ", ".join(nieodszyfrowalne)
                + ". Integracje będą traktować je jak puste.",
                hint="Przywróć poprzedni klucz (można podać kilka, po "
                "przecinku, w DJANGO_BPP_FIELD_ENCRYPTION_KEY) albo wpisz "
                "sekrety ponownie w module Redagowania (użytkownicy ponownie "
                "autoryzują się w PBN).",
                id=W_NIEODSZYFROWALNE,
            )
        )
    if jawne and jest_klucz:
        wynik.append(
            checks.Warning(
                "Klucz szyfrowania jest ustawiony, ale w bazie są jeszcze "
                "niezaszyfrowane sekrety integracji: " + ", ".join(jawne) + ".",
                hint="Uruchom: python src/manage.py zaszyfruj_sekrety "
                "(przy pierwszym migrate z kluczem zrobi to też migracja "
                "0496 — wtedy ostrzeżenie można zignorować).",
                id=W_JAWNE,
            )
        )
    return wynik


W401_ID = "bpp.W401"


@checks.register(checks.Tags.database)
def relacje_modeli_unmanaged_check(app_configs, databases=None, **kwargs):
    """Model ``managed = False`` bez tabeli/widoku w bazie (np. widok
    skasowany przez ``DROP ... CASCADE`` w migracji) — strona, która go
    czyta, kończy się błędem 500. Patrz ``bpp.relacje_unmanaged``."""
    if not databases or "default" not in databases:
        return []

    from bpp.relacje_unmanaged import brakujace_relacje, opis_brakow

    try:
        braki = brakujace_relacje("default")
    except DatabaseError as e:
        # Baza niedostępna — nic do sprawdzenia.
        logger.debug("Pomijam sprawdzenie relacji modeli unmanaged: %s", e)
        return []
    if not braki:
        return []

    return [
        checks.Warning(
            "W bazie brakuje tabel/widoków modeli unmanaged: "
            + opis_brakow(braki)
            + ". Strony, które z nich czytają, zwrócą błąd 500.",
            hint="Przed ``migrate`` ostrzeżenie może zniknąć po migracji "
            "(część widoków odtwarza sygnał post_migrate). Jeśli zostaje po "
            "migracji: relację skasowała migracja i nic jej nie odtworzyło.",
            id=W401_ID,
        )
    ]


@checks.register(checks.Tags.security)
def microsoft_tenant_check(app_configs, **kwargs):
    """Ostrzeż, gdy logowanie Microsoft nie wskazuje konkretnego katalogu."""
    from django.conf import settings

    from bpp.auth.microsoft_conf import (
        TENANT_HINT,
        W_TENANT_ID,
        microsoft_tenant_warning,
    )

    tresc = microsoft_tenant_warning(
        getattr(settings, "MICROSOFT_AUTH_CLIENT_ID", None),
        getattr(settings, "MICROSOFT_AUTH_TENANT_ID", None),
        getattr(settings, "MICROSOFT_AUTH_MULTI_TENANT_ALLOW_LINKING", False),
    )
    if not tresc:
        return []
    return [checks.Warning(tresc, hint=TENANT_HINT, id=W_TENANT_ID)]


W501_ID = "bpp.W501"


@checks.register()
def nieodswiezone_motywy_check(app_configs, **kwargs):
    """Pokaż w logu runservera, że hook ``run-site`` nie przebudował motywów.

    Sam hook nie może tego wypisać — patrz
    ``django_bpp.runsite_hooks.PLIK_BLEDU_MOTYWOW``.
    """
    if not settings.DEBUG:
        return []

    from django_bpp.runsite_hooks import PLIK_BLEDU_MOTYWOW

    try:
        blad = PLIK_BLEDU_MOTYWOW.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []  # ostatni start run-site przebudował motywy (albo go nie było)

    return [
        checks.Warning(
            "run-site nie przebudował motywów z konfiguratora wyglądu — strona "
            f"może mieć stary wygląd. {blad}",
            hint="Uruchom `make assets`, a potem `uv run bin/run-site-manage.py "
            "odswiez_motywy --wszystkie` (pokaże pełny błąd). Ostrzeżenie "
            "zniknie po następnym udanym starcie run-site.",
            id=W501_ID,
        )
    ]
