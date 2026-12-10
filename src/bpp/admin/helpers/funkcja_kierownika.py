"""Funkcja „kierownik” we własnych zatrudnieniach (``Autor_Jednostka``).

Kierownik jednostki widzi „Metryki jednostek” swojej jednostki
(``ewaluacja_metryki.dostep_jednostek.jednostki_kierowane``) — imienne oceny
pracowników. Zatrudnienia edytuje jednak także rola „indeks autorów”, która
do metryk dostępu nie ma. Bez tej blokady taki użytkownik mógłby wpisać
autorowi powiązanemu z WŁASNYM kontem funkcję „kierownik” i sam nadać sobie
wgląd w metryki jednostki.

Blokujemy tylko ten jeden przypadek: zapis (dodanie albo zmianę) wiersza,
który po zapisie dotyczy autora powiązanego z kontem użytkownika i ma
funkcję „kierownik”. Redakcja dalej ustawia kierowników innym autorom,
a usunięcie wiersza albo zmiana funkcji z „kierownik” na inną (odebranie
dostępu) przechodzi. Pełne uprawnienia ewaluacji (superuser, „wprowadzanie
danych”) i tak widzą metryki wszystkich jednostek, więc ich blokada nie
dotyczy.
"""

from bpp.permissions import moze_wprowadzac_dane

KOMUNIKAT_WLASNY_KIEROWNIK = (
    "Nie możesz ustawić funkcji „kierownik” autorowi powiązanemu z Twoim "
    "kontem — daje ona dostęp do metryk jednostki. Poproś o to administratora "
    "albo osobę z uprawnieniami „wprowadzanie danych”."
)


def _wartosc_po_zapisie(form, pole):
    cd = form.cleaned_data
    if pole in cd:
        return cd[pole]
    return getattr(form.instance, pole, None)


class BlokadaWlasnegoKierownikaFormSetMixin:
    """Dla inline formsetów ``Autor_Jednostka``. Inline ustawia atrybut klasy
    ``uzytkownik`` (``request.user``) w ``get_formset``; bez niego (formset
    użyty poza adminem) mixin nic nie robi."""

    uzytkownik = None

    def clean(self):
        super().clean()
        uzytkownik = self.uzytkownik
        if uzytkownik is None or moze_wprowadzac_dane(uzytkownik):
            return
        autor_id = getattr(uzytkownik, "autor_id", None)
        if autor_id is None:
            return

        from ewaluacja_metryki.dostep_jednostek import FUNKCJA_KIEROWNIKA

        for form in self.forms:
            cd = getattr(form, "cleaned_data", None)
            if not cd or cd.get("DELETE") or not form.has_changed():
                continue
            autor = _wartosc_po_zapisie(form, "autor")
            funkcja = _wartosc_po_zapisie(form, "funkcja")
            if (
                autor is not None
                and autor.pk == autor_id
                and funkcja is not None
                and funkcja.nazwa == FUNKCJA_KIEROWNIKA
            ):
                if "funkcja" in form.fields:
                    form.add_error("funkcja", KOMUNIKAT_WLASNY_KIEROWNIK)
                else:
                    form.add_error(None, KOMUNIKAT_WLASNY_KIEROWNIK)


def ustaw_uzytkownika(formset, request):
    """Podklasa formsetu z ``uzytkownik = request.user`` (klasę formsetu
    admin tworzy na nowo przy każdym ``get_formset``, ale podklasa nie
    zostawia śladu nawet przy ponownym użyciu klasy bazowej)."""
    return type(formset.__name__, (formset,), {"uzytkownik": request.user})
