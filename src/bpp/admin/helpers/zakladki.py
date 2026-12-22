"""Zakładki formularzy edycji publikacji (django-grappelli, ``grp_tabs``).

Formularze wydawnictw ciągłych i zwartych, patentów oraz prac doktorskich
i habilitacyjnych są długie — dzielimy je na zakładki. Użytkownik może
w swoim profilu wrócić do dawnego wyglądu (wszystkie sekcje na jednej
stronie); domyślne ustawienie ma uczelnia
(``Uczelnia.zakladki_w_formularzach_edycji``).

Pozycje zakładek to tytuły fieldsetów (z ``helpers/fieldsets.py``) albo
klasy inline'ów — patrz docstring ``grappelli.tabs``. Sekcja, której nie
wymienia żadna zakładka, wypadłaby nad pasek zakładek; pilnują tego testy
w ``bpp/tests/test_admin/test_zakladki_publikacji.py``.
"""

from bpp.admin.helpers.fieldsets import (
    ADNOTACJE_FIELDSET,
    ADRESY_WWW_FIELDSET,
    IDENTYFIKATORY_WYDAWNICTWO_FIELDSET,
    MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET,
    MODEL_PUNKTOWANY_FIELDSET,
    MODEL_TYPOWANY_FIELDSET,
    MODEL_Z_OPLATA_ZA_PUBLIKACJE_FIELDSET,
    MODEL_Z_POLAMI_EWALUACJI_PBN_FIELDSET,
    OPENACCESS_FIELDSET,
    POZOSTALE_MODELE_FIELDSET,
    PRACA_WYBITNA_FIELDSET,
    PRZED_PO_LISCIE_AUTOROW_FIELDSET,
    SERIA_WYDAWNICZA_FIELDSET,
)
from dspace_api.admin_mixins import SEKCJA as SEKCJA_DSPACE

# Tytuły fieldsetów wspólnych dla formularzy publikacji. Wszystkie warianty
# (np. ``ADNOTACJE_Z_DATAMI_ORAZ_PBN_FIELDSET``) mają ten sam tytuł, co
# wersja bazowa, więc wystarczy jedna nazwa.
TYP = MODEL_TYPOWANY_FIELDSET[0]
PUNKTACJA = MODEL_PUNKTOWANY_FIELDSET[0]
POZOSTALE = POZOSTALE_MODELE_FIELDSET[0]
IDENTYFIKATORY = IDENTYFIKATORY_WYDAWNICTWO_FIELDSET[0]
ADRESY_WWW = ADRESY_WWW_FIELDSET[0]
ADNOTACJE = ADNOTACJE_FIELDSET[0]
EKSPORT_DO_API = MODEL_OPCJONALNIE_NIE_EKSPORTOWANY_DO_API_FIELDSET[0]
POLA_PBN = MODEL_Z_POLAMI_EWALUACJI_PBN_FIELDSET[0]
OPENACCESS = OPENACCESS_FIELDSET[0]
PRACA_WYBITNA = PRACA_WYBITNA_FIELDSET[0]
PRZED_PO_AUTORACH = PRZED_PO_LISCIE_AUTOROW_FIELDSET[0]
OPLATA = MODEL_Z_OPLATA_ZA_PUBLIKACJE_FIELDSET[0]
SERIA = SERIA_WYDAWNICZA_FIELDSET[0]
# Sekcję z linkiem do pracy w repozytorium DSpace dokłada przy edycji
# ``DSpaceLinkAdminMixin`` (``get_fieldsets``) — nie ma jej w ``fieldsets``.
REPOZYTORIUM_DSPACE = SEKCJA_DSPACE

ZAKLADKA_OPIS = "Opis"
ZAKLADKA_AUTORZY = "Autorzy"
ZAKLADKA_PUNKTACJA = "Punktacja i ewaluacja"
ZAKLADKA_IDENTYFIKATORY = "Identyfikatory i linki"
ZAKLADKA_TYTULY = "Tytuły i streszczenia"
ZAKLADKA_GRANTY = "Granty i nagrody"
ZAKLADKA_GRANTY_BEZ_NAGROD = "Granty"
ZAKLADKA_REPOZYTORIUM = "Repozytorium"
ZAKLADKA_ADNOTACJE = "Adnotacje"


def zakladki_wlaczone(request):
    """Czy formularze edycji publikacji pokazać z zakładkami.

    Kolejność: świadoma preferencja zalogowanego użytkownika → ustawienie
    uczelni z żądania → domyślnie ``True``."""
    from bpp.models import Uczelnia
    from bpp.models.profile import ZakladkiFormularzy

    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        pref = getattr(user, "zakladki_w_formularzach", ZakladkiFormularzy.DOMYSLNE)
        if pref == ZakladkiFormularzy.ZAKLADKI:
            return True
        if pref == ZakladkiFormularzy.JEDNA_STRONA:
            return False
    uczelnia = Uczelnia.objects.get_for_request(request)
    return bool(getattr(uczelnia, "zakladki_w_formularzach_edycji", True))


class ZakladkiFormularzaMixin:
    """Zakładki formularza z ``grp_tabs`` — chyba że użytkownik (albo jego
    uczelnia) woli wszystkie sekcje na jednej stronie."""

    grp_tabs = None

    def get_grp_tabs(self, request, obj=None):
        if request is not None and not zakladki_wlaczone(request):
            return None
        return self.grp_tabs

    def get_fieldsets(self, request, obj=None):
        """W zakładkach sekcje są rozwinięte — zwijanie miało sens tylko na
        jednej długiej stronie (tam zostaje bez zmian)."""
        fieldsets = super().get_fieldsets(request, obj)
        if not self.grp_tabs or (
            request is not None and not zakladki_wlaczone(request)
        ):
            return fieldsets
        wynik = []
        for nazwa, opcje in fieldsets:
            klasy = " ".join(opcje.get("classes", ())).split()
            if "grp-closed" in klasy:
                klasy = [k for k in klasy if k != "grp-closed"] + ["grp-open"]
                opcje = {**opcje, "classes": (" ".join(klasy),)}
            wynik.append((nazwa, opcje))
        return wynik
