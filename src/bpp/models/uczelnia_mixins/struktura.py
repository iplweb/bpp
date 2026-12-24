"""Uczelnia: instytucja i jej jednostki."""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import SET_NULL


class UczelniaStrukturaMixin(models.Model):
    """Odpowiednik instytucji w PBN, jednostka obca, jednostki i autorzy."""

    pbn_uid = models.ForeignKey(
        "pbn_api.Institution",
        verbose_name="Odpowiednik w PBN",
        on_delete=SET_NULL,
        null=True,
        blank=True,
    )

    obca_jednostka = models.ForeignKey(
        "bpp.Jednostka",
        SET_NULL,
        null=True,
        blank=True,
        help_text="""
    Jednostka skupiająca autorów nieindeksowanych, nie będących pracownikami uczelni. Procedury importujące
    dane z zewnętrznych systemów informatycznych będą przypisywać do tej jednostki osoby, które zakończyły
    pracę na uczelni. """,
        related_name="obca_jednostka",
    )

    ilosc_jednostek_na_strone = models.PositiveIntegerField(
        default=150,
        validators=[MinValueValidator(1), MaxValueValidator(10000)],
        help_text="""Ilość jednostek wyświetlanych na podstronie prezentacji
        danych dla użytkownika końcowego (strona główna -> przeglądaj -> jednostki)""",
    )

    pokazuj_tylko_jednostki_nadrzedne = models.BooleanField(
        default=False,
        help_text="""Pokazuj tylko jednostki nadrzędne na stronie prezentacji
        danych dla użytkownika końcowego""",
    )

    class Meta:
        abstract = True

    def wydzialy(self):
        """Widoczne jednostki najwyższego poziomu -- do pokazania na WWW w
        sekcji "Wybierz wydział".

        Faza B (#438): model ``Wydzial`` nie jest już renderowany na WWW
        jako osobna strona -- struktura organizacyjna to teraz drzewo
        ``Jednostka``. Zwracamy widoczne korzenie (``parent=None``); to ta
        sama definicja co ``jednostki()`` poniżej -- różnica jest wyłącznie
        w etykiecie/konfiguracji sekcji na stronie głównej (per-uczelnia).
        """
        from ..jednostka import Jednostka

        return Jednostka.objects.filter(uczelnia=self, widoczna=True, parent=None)

    def jednostki(self):
        from ..jednostka import Jednostka

        return Jednostka.objects.filter(uczelnia=self, widoczna=True, parent=None)

    def ma_jednostki_glowne_z_podjednostkami(self):
        """Czy w tej uczelni istnieje jednostka-korzeń mająca podjednostki?

        #438: włącza w multiseeku pole „Jednostka nadrzędna" (filtr po
        poddrzewie korzenia) dla uczelni, która NIE używa wydziałów, ale ma
        strukturę drzewa jednostek. Denorm ``Jednostka.wydzial`` wskazuje
        KORZEŃ poddrzewa i jest NULL dla samych korzeni, więc dowolny wiersz z
        ``wydzial != NULL`` to potomek — czyli jakiś korzeń MA podjednostki.
        Jeden indeksowany ``.exists()`` (FK ``wydzial`` jest zaindeksowany).
        """
        from ..jednostka import Jednostka

        return Jednostka.objects.filter(uczelnia=self, wydzial__isnull=False).exists()

    def autorzy_z_uczelni(self):
        # Zwróc listę wszystkich autorów, którzy są przypisani do
        # nie-obcych jednostek
        from bpp.models.autor import Autor

        return Autor.objects.filter(
            autor_jednostka__jednostka__skupia_pracownikow=True,
            autor_jednostka__jednostka__uczelnia=self,
            autor_jednostka__jednostka__pk__gte=0,
        ).distinct()
