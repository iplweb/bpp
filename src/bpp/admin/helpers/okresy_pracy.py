"""Okresy pracy autora w jednostce w formsetach admina (FD#640, BPP-1A,
BPP-57).

Okresy pracy tego samego autora w tej samej jednostce nie mogą się nakładać
(constraint ``bpp_autor_jednostka_okresy_bez_nakladan``), a powiązanie bez
daty rozpoczęcia może być najwyżej jedno na parę autor–jednostka
(``bpp_autor_jednostka_bez_daty_unikalne``). Bez tego mixina naruszenie kończyło
się błędem 500 i przepadała cała edycja autora (np. usunięcie dyscypliny).
"""

from django.core.exceptions import ValidationError
from django.db import connection, transaction

from bpp.models import Autor_Jednostka
from bpp.util.constrainty_inline import NajpierwUsunFormSetMixin

# Odraczalne constrainty ``Autor_Jednostka`` (migracja 0577).
CONSTRAINTY_ODRACZANE = (
    "bpp_autor_jednostka_okres_unikalny",
    "bpp_autor_jednostka_bez_daty_unikalne",
    "bpp_autor_jednostka_okresy_bez_nakladan",
)

POLA_OKRESU = ("autor", "jednostka", "rozpoczal_prace", "zakonczyl_prace")


def _opis_okresu(od, do):
    koniec = f"do {do:%Y-%m-%d}" if do is not None else "bez daty zakończenia"
    return f"od {od:%Y-%m-%d} {koniec}"


class OkresyPracyFormSetMixin(NajpierwUsunFormSetMixin):
    """Dla inline formsetów ``Autor_Jednostka`` (w adminie autora i jednostki).

    - ``clean`` — nakładające się okresy i drugi wiersz bez daty rozpoczęcia
      w tej samej jednostce to błąd formularza, nie 500.
      Walidacja modelu tego nie złapie: constrainty z kluczem do rodzica
      formularz wiersza pomija (``ConstraintyInlineFormMixin`` — porównuje on
      ze stanem sprzed zapisu, więc odrzucałby poprawne zmiany), a nakładanie
      między dwoma NOWYMI wierszami i tak byłoby niewidoczne dla zapytania
      do bazy.
    - ``save`` — odracza constrainty na czas zapisu formsetu. Django
      zapisuje wiersze po kolei, a constrainty są domyślnie natychmiastowe,
      więc poprawny stan końcowy potrafił wysadzić pojedynczy UPDATE:
      przesunięcie granicy dwóch sąsiednich okresów (pierwszy wydłużony, gdy
      drugi jeszcze zaczyna się wcześniej) albo przestawienie wierszy
      A→B, B→C. Stan końcowy sprawdza ``clean``, a baza — przy powrocie do
      IMMEDIATE, jeszcze w formsecie (np. równoległy zapis).
    - ``NajpierwUsunFormSetMixin`` — najpierw usuwa zaznaczone wiersze, potem
      zapisuje zmienione. Django robi to w jednej pętli w kolejności wierszy,
      więc np. scalenie okresów (usuń B, wydłuż A) najpierw wydłużało A, gdy
      B jeszcze było w bazie — i constraint wybuchał mimo poprawnego stanu
      końcowego.
    """

    def save(self, commit=True):
        if not commit:
            return super().save(commit=commit)
        nazwy = ", ".join(CONSTRAINTY_ODRACZANE)
        # Własny blok atomic: SET CONSTRAINTS działa tylko w transakcji,
        # a przy błędzie wycofanie (także do savepointu) cofa i odroczenie.
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(f"SET CONSTRAINTS {nazwy} DEFERRED")
            wynik = super().save(commit=commit)
            with connection.cursor() as cur:
                # Powrót do IMMEDIATE od razu sprawdza odroczone wiersze —
                # reszta transakcji (inne inline'y, sygnały) działa jak zwykle.
                cur.execute(f"SET CONSTRAINTS {nazwy} IMMEDIATE")
        return wynik

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        wiersze = self._wiersze_po_zapisie()
        self._sprawdz_wiersze_bez_daty(wiersze)
        self._sprawdz_nakladanie_okresow(wiersze)

    def _sprawdz_wiersze_bez_daty(self, wiersze):
        """Najwyżej jedno powiązanie bez daty rozpoczęcia na parę
        autor–jednostka (constraint ``bpp_autor_jednostka_bez_daty_unikalne``,
        GlitchTip BPP-57: zmiana jednostki wiersza na „Obca jednostka”, gdy
        autor miał już taki wiersz, kończyła się błędem 500)."""
        widziane = set()
        for autor, jednostka, od, _do in wiersze:
            if od is not None:
                continue
            klucz = (autor.pk, jednostka.pk)
            if klucz in widziane:
                raise ValidationError(
                    f"Autor {autor} ma już powiązanie z jednostką "
                    f"„{jednostka}” bez daty rozpoczęcia pracy. Zamiast "
                    "dodawać drugi taki wiersz, zmień istniejący (np. zaznacz "
                    "w nim „Podstawowe miejsce pracy”) albo uzupełnij w jednym "
                    "z nich pole „Rozpoczął pracę”."
                )
            widziane.add(klucz)

    def _sprawdz_nakladanie_okresow(self, wiersze):
        okresy = [w for w in wiersze if w[2] is not None]
        for i, (autor, jednostka, od, do) in enumerate(okresy):
            for autor2, jednostka2, od2, do2 in okresy[i + 1 :]:
                if autor.pk != autor2.pk or jednostka.pk != jednostka2.pk:
                    continue
                # Przedziały domknięte, jak ``daterange(..., '[]')`` w bazie.
                if (do2 is None or od <= do2) and (do is None or od2 <= do):
                    raise ValidationError(
                        f"Okresy pracy autora {autor} w jednostce "
                        f"„{jednostka}” nakładają się ({_opis_okresu(od, do)} "
                        f"oraz {_opis_okresu(od2, do2)}). Przed dodaniem "
                        "nowego okresu uzupełnij datę zakończenia poprzedniego "
                        "(pole „Zakończył pracę”) albo popraw daty."
                    )

    def _wiersze_po_zapisie(self):
        """Powiązania w stanie KOŃCOWYM: wiersze z formularza (bez
        zaznaczonych do usunięcia) plus wiersze z bazy, których formularz nie
        pokazuje (innej uczelni, ponad limit wierszy, zakończone zatrudnienia
        w adminie jednostki). Krotki (autor, jednostka, od, do); ``od`` bywa
        ``None``. Pola tylko do odczytu bierzemy z instancji."""
        wiersze = []
        pk_w_formularzu = set()
        for form in self.forms:
            if form.instance.pk is not None:
                pk_w_formularzu.add(form.instance.pk)
            cd = getattr(form, "cleaned_data", None) or {}
            if not cd or cd.get("DELETE"):
                continue
            wiersz = tuple(
                cd[pole] if pole in cd else getattr(form.instance, pole, None)
                for pole in POLA_OKRESU
            )
            if None not in wiersz[:2]:
                wiersze.append(wiersz)

        if self.instance.pk is not None:
            z_bazy = (
                Autor_Jednostka.objects.filter(**{self.fk.name: self.instance})
                .exclude(pk__in=pk_w_formularzu)
                .select_related("autor", "jednostka")
            )
            wiersze.extend(
                (aj.autor, aj.jednostka, aj.rozpoczal_prace, aj.zakonczyl_prace)
                for aj in z_bazy
            )
        return wiersze
