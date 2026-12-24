"""Kontrakt: strona potwierdzenia kasowania NIE wypisuje wszystkiego, co
poleci kaskadą.

``BaseBppAdminMixin.delete_confirmation_max_display`` (Django >= 6.1) tnie
wyliczankę obiektów zależnych do 100 pozycji i dokleja na końcu „…i N innych
obiektów". Dla ``Autor``, ``Zrodlo`` czy masowego ``delete_selected`` na
przefiltrowanej changeliście różnica to kilkanaście MB HTML-a, którego
przeglądarka i tak nie renderuje sensownie.

Testy tutaj pilnują rzeczy, których łatwo NIE zauważyć:

1. sama wartość jest sensowna z punktu widzenia Django (``admin.E041``),
2. obcinanie NAPRAWDĘ się dzieje na wyrenderowanej stronie — a to wcale nie
   wynika z ustawienia atrybutu. Aktywną skórką admina jest grappelli, której
   szablony renderują listę filtrem ``|unordered_list`` (bez obcinania).
   Gdyby ktoś skasował nadpisania z ``src/django_bpp/templates/admin/``,
   atrybut zostałby ustawiony, checki Django przeszłyby — a strona dalej
   wypisywałaby wszystko. Dlatego testujemy przez klienta HTTP, na realnym
   łańcuchu szablonów, a nie przez ``assert admin.delete_confirmation_max_display``,
3. obcinana jest WYŁĄCZNIE wyliczanka obiektów. Sekcja „Podsumowanie"
   (pełne liczniki per model) i lista blokad ``protected`` muszą zostać
   nietknięte — inaczej obcinanie ukrywałoby informacje, po które użytkownik
   na tę stronę przyszedł.

Testy strony używają modeli BEZ kosza: publikacje i autorzy mają własną
stronę „Przenieś do kosza” (``admin/bpp/kosz_delete_confirmation.html``),
która obiektów zależnych nie wylicza.
"""

import re
from unittest import mock

import pytest
from django.contrib import admin as dj_admin
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils.translation import ngettext
from model_bakery import baker

from bpp.admin.charakter_formalny import Charakter_FormalnyAdmin
from bpp.admin.core import MAKSYMALNA_LICZBA_OBIEKTOW_NA_STRONIE_KASOWANIA
from bpp.admin.projekt import ProjektAdmin
from bpp.models import (
    Autor,
    BppUser,
    Charakter_Formalny,
    Jednostka,
    Projekt,
    Projekt_Autor,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)

LICZBA_AUTOROW = 6
"""Ilu autorów doczepiamy do rekordu w testach obcinania.

Musi być zauważalnie większa od podstawianego limitu (2), żeby różnica
„z limitem / bez limitu" była jednoznaczna, i na tyle mała, żeby test nie
kosztował sekundy na samym zapisie do bazy.
"""

LIMIT_TESTOWY = 2
"""Limit podstawiany na czas testu. Produkcyjnych 100 nie da się sensownie
sprawdzić bez tworzenia >100 obiektów — a testujemy MECHANIZM, nie liczbę
(liczbę pilnuje ``test_wartosc_limitu_jest_ta_udokumentowana``)."""


@pytest.fixture
def administracja_client(client, db):
    """Zalogowany superuser w grupie ``administracja`` — obie przesłanki
    ``has_delete_permission`` w adminach BPP spełnione naraz."""
    grupa, _ = Group.objects.get_or_create(name="administracja")
    user = baker.make(BppUser, is_superuser=True, is_staff=True)
    user.groups.add(grupa)
    client.force_login(user)
    return client


@pytest.fixture
def projekt_z_autorami(jednostka) -> tuple[Projekt, list]:
    """Projekt z ``LICZBA_AUTOROW`` wykonawcami (kasowani kaskadą).

    Nazwiska są unikalne i „nieżyciowe", żeby dało się je jednoznacznie
    wyszukać w HTML-u strony potwierdzenia (``Projekt_Autor.__str__``
    zaczyna się od ``str(autor)``)."""
    projekt = baker.make(Projekt, tytul="Projekt testowy", jednostka=jednostka)
    nazwiska = []
    for i in range(LICZBA_AUTOROW):
        nazwisko = f"Obcinalski{i:02d}"
        autor = baker.make(Autor, nazwisko=nazwisko, imiona="Test")
        Projekt_Autor.objects.create(projekt=projekt, autor=autor, rola="wykonawca")
        nazwiska.append(nazwisko)
    return projekt, nazwiska


def _widoczne(nazwiska: list[str], html: str) -> list[str]:
    return [nazwisko for nazwisko in nazwiska if nazwisko in html]


def _komunikat_o_ukrytych(html: str) -> int | None:
    """Zwraca liczbę obiektów zgłoszonych jako ukryte, albo ``None``.

    Wzorzec budujemy z ``ngettext`` zamiast wpisywać tekst na sztywno — dzięki
    temu test nie pęknie, gdy Django dorzuci polskie tłumaczenie tego (nowego
    w 6.1) komunikatu."""
    szablon = ngettext(
        "…and %(count)d more object.",
        "…and %(count)d more objects.",
        LICZBA_AUTOROW,
    )
    wzorzec = re.escape(szablon).replace(re.escape("%(count)d"), r"(\d+)")
    dopasowanie = re.search(wzorzec, html)
    return int(dopasowanie.group(1)) if dopasowanie else None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model", [Autor, Jednostka, Projekt, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte]
)
def test_opcja_przechodzi_walidacje_django(model):
    """Django waliduje tę opcję własnym checkiem (``admin.E041``: musi być
    nieujemnym intem albo ``None``). Odpalamy checki admina w całości, więc
    test złapie też przypadek, w którym ktoś wpisze tam np. string albo -1.

    Sięgamy po ZAREJESTROWANĄ instancję admina, a nie po klasę — dopiero ona
    ma podpięty model i realny ``admin_site``."""
    bledy = [b.id for b in dj_admin.site.get_model_admin(model).check()]
    assert "admin.E041" not in bledy, bledy


def test_wartosc_limitu_jest_ta_udokumentowana():
    """Wartość jest uzasadniona (2× ``list_per_page``, przykład z docstringu
    filtra Django) — jeżeli ktoś ją zmienia, ma zaktualizować uzasadnienie
    przy stałej w ``bpp/admin/core.py``, a nie tylko liczbę."""
    assert MAKSYMALNA_LICZBA_OBIEKTOW_NA_STRONIE_KASOWANIA == 100
    assert ProjektAdmin.delete_confirmation_max_display == (
        MAKSYMALNA_LICZBA_OBIEKTOW_NA_STRONIE_KASOWANIA
    )


@pytest.mark.django_db
def test_lista_obiektow_zaleznych_jest_obcinana(
    administracja_client, projekt_z_autorami
):
    """Realna strona potwierdzenia (szablon grappelli + nadpisanie BPP)
    pokazuje MNIEJ obiektów, niż jest do skasowania, i mówi ile ukryła."""
    projekt, nazwiska = projekt_z_autorami
    url = reverse("admin:bpp_projekt_delete", args=(projekt.pk,))

    with mock.patch.object(
        ProjektAdmin, "delete_confirmation_max_display", LIMIT_TESTOWY
    ):
        html = administracja_client.get(url).content.decode()

    widoczne = _widoczne(nazwiska, html)
    assert len(widoczne) < LICZBA_AUTOROW, (
        "Lista nie została obcięta — sprawdź, czy nadpisania szablonów w "
        "src/django_bpp/templates/admin/ nadal używają "
        "|truncated_unordered_list:delete_confirmation_max_display"
    )

    ukryte = _komunikat_o_ukrytych(html)
    assert ukryte, "Brak informacji o tym, ile obiektów ukryto"


@pytest.mark.django_db
def test_bez_limitu_lista_jest_pelna(administracja_client, projekt_z_autorami):
    """Kontrola negatywna: ``None`` = „bez ograniczeń" (zachowanie sprzed
    Django 6.1). Bez tego testu poprzedni przechodziłby również wtedy, gdyby
    szablon gubił obiekty z zupełnie innego powodu."""
    projekt, nazwiska = projekt_z_autorami
    url = reverse("admin:bpp_projekt_delete", args=(projekt.pk,))

    with mock.patch.object(ProjektAdmin, "delete_confirmation_max_display", None):
        html = administracja_client.get(url).content.decode()

    assert _widoczne(nazwiska, html) == nazwiska
    assert _komunikat_o_ukrytych(html) is None


@pytest.mark.django_db
def test_podsumowanie_pokazuje_pelne_liczniki(administracja_client, projekt_z_autorami):
    """Obcinamy wyliczankę, ale NIE liczniki.

    To jest cała przesłanka, dla której obcinanie jest bezpieczne: sekcja
    „Podsumowanie" nad listą (``model_count``) nadal podaje dokładnie, ile
    obiektów każdego typu zniknie."""
    projekt, nazwiska = projekt_z_autorami
    url = reverse("admin:bpp_projekt_delete", args=(projekt.pk,))

    with mock.patch.object(
        ProjektAdmin, "delete_confirmation_max_display", LIMIT_TESTOWY
    ):
        html = administracja_client.get(url).content.decode()

    etykieta = str(Projekt_Autor._meta.verbose_name_plural).capitalize()
    assert f"{etykieta}: {LICZBA_AUTOROW}" in html


@pytest.mark.django_db
def test_kasowanie_masowe_tez_obcina(administracja_client, projekt_z_autorami):
    """``delete_selected`` renderuje INNY szablon
    (``admin/delete_selected_confirmation.html``) i to tam obcinanie boli
    najbardziej — zaznaczenie całej changelisty wciąga wszystkie kaskady
    naraz. Osobny szablon = osobny test."""
    projekt, nazwiska = projekt_z_autorami

    with mock.patch.object(
        ProjektAdmin, "delete_confirmation_max_display", LIMIT_TESTOWY
    ):
        html = administracja_client.post(
            reverse("admin:bpp_projekt_changelist"),
            {"action": "delete_selected", "_selected_action": [projekt.pk]},
        ).content.decode()

    assert len(_widoczne(nazwiska, html)) < LICZBA_AUTOROW
    assert _komunikat_o_ukrytych(html)


@pytest.mark.django_db
def test_lista_blokad_nie_jest_obcinana(administracja_client):
    """``protected`` renderujemy BEZ obcinania — świadomie: to lista rzeczy,
    które użytkownik musi najpierw odpiąć."""
    charakter = baker.make(Charakter_Formalny)
    tytuly = [f"Blokująca praca {i}" for i in range(3)]
    for tytul in tytuly:
        baker.make(
            Wydawnictwo_Ciagle, tytul_oryginalny=tytul, charakter_formalny=charakter
        )
    url = reverse("admin:bpp_charakter_formalny_delete", args=(charakter.pk,))

    # Limit 1 — gdyby dotyczył ``protected``, widać byłoby jeden tytuł.
    with mock.patch.object(
        Charakter_FormalnyAdmin, "delete_confirmation_max_display", 1
    ):
        html = administracja_client.get(url).content.decode()

    assert _widoczne(tytuly, html) == tytuly
    # Kasowanie zablokowane: strona nie ma formularza potwierdzenia.
    assert 'name="post"' not in html
