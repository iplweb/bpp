"""Decyzje o jednostkach, tytułach, stopniach i stanowiskach z pliku."""

from django.db import models

from .import_pracownikow import ImportPracownikow


class ImportPracownikowJednostka(models.Model):
    """Decyzja o jednej UNIKALNEJ (znormalizowanej) nazwie jednostki z pliku,
    której nie da się dopasować dokładnie.

    Deduplikowana po nazwie (jednostki są współdzielone przez wielu pracowników,
    więc jedna decyzja obsługuje wszystkie wiersze o tej samej nazwie — wzorzec
    ``ImportPracownikowOdpiecie``). Analiza wypełnia pola liczone
    (``tryb``/``auto_jednostka``/``auto_similarity``/``skrot_sugerowany``),
    użytkownik ustawia wybór (``decyzja``/``wybrany_parent``/``wybrana_jednostka``)
    na ekranie weryfikacji, integracja materializuje wynik do ``utworzona``.
    """

    TRYB_ZGADYWANIE = "zgadywanie"
    TRYB_BRAK = "brak"
    TRYB_CHOICES = [
        (TRYB_ZGADYWANIE, "auto-dopasowanie (podobna nazwa)"),
        (TRYB_BRAK, "brak dopasowania (do utworzenia)"),
    ]

    DECYZJA_AKCEPTUJ = "akceptuj"
    DECYZJA_MAPUJ = "mapuj"
    DECYZJA_POMIN = "pomin"
    DECYZJA_CHOICES = [
        (DECYZJA_AKCEPTUJ, "akceptuj (utwórz nową / użyj auto-dopasowania)"),
        (DECYZJA_MAPUJ, "mapuj na istniejącą"),
        (DECYZJA_POMIN, "pomiń (nie importuj tych wierszy)"),
    ]

    parent = models.ForeignKey(
        ImportPracownikow,
        on_delete=models.CASCADE,
        related_name="jednostki_do_decyzji",
        verbose_name="import pracowników",
    )
    nazwa_zrodlowa = models.CharField("nazwa źródłowa", max_length=512)
    skrot_sugerowany = models.CharField("sugerowany skrót", max_length=128, blank=True)
    tryb = models.CharField(max_length=20, choices=TRYB_CHOICES)
    auto_jednostka = models.ForeignKey(
        "bpp.Jednostka",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="auto-dopasowana jednostka",
    )
    auto_similarity = models.FloatField("podobieństwo auto", null=True, blank=True)
    wybrany_parent = models.ForeignKey(
        "bpp.Jednostka",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="wybrany parent (wydział)",
        help_text="Miejsce w drzewie dla nowej jednostki. Puste = root (gdy "
        "uczelnia nie używa wydziałów) albo Wydział Domyślny (gdy używa).",
    )
    decyzja = models.CharField(
        max_length=20, choices=DECYZJA_CHOICES, default=DECYZJA_AKCEPTUJ
    )
    wybrana_jednostka = models.ForeignKey(
        "bpp.Jednostka",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="wybrana istniejąca jednostka (mapuj)",
    )
    utworzona = models.ForeignKey(
        "bpp.Jednostka",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="jednostka utworzona/rozstrzygnięta",
        help_text="Ustawiane przez integrację. Guard idempotencji (restart / "
        "podwójny commit nie duplikuje jednostek).",
    )

    class Meta:
        verbose_name = "decyzja o jednostce (import pracowników)"
        verbose_name_plural = "decyzje o jednostkach (import pracowników)"
        unique_together = (("parent", "nazwa_zrodlowa"),)
        ordering = ["nazwa_zrodlowa"]

    def __str__(self):
        return f"{self.nazwa_zrodlowa} ({self.tryb} → {self.decyzja})"


class ImportPracownikowTytul(models.Model):
    """Decyzja o jednym UNIKALNYM (znormalizowanym) stringu tytułu z pliku,
    którego nie da się dopasować dokładnie.

    Mirror ``ImportPracownikowJednostka``, uproszczony — tytuł nie ma drzewa
    ani wydziału. Deduplikowany po nazwie źródłowej (tytuły są współdzielone
    przez wielu pracowników, więc jedna decyzja obsługuje wszystkie wiersze o
    tej samej nazwie). Analiza wypełnia pola liczone
    (``tryb``/``auto_tytul``/``auto_similarity``), użytkownik ustawia wybór
    (``decyzja``/``wybrany_tytul``/``nazwa_do_utworzenia``/``skrot_do_utworzenia``)
    na ekranie weryfikacji, integracja materializuje wynik do ``utworzony``.
    """

    TRYB_ZGADYWANIE = "zgadywanie"
    TRYB_BRAK = "brak"
    TRYB_CHOICES = [
        (TRYB_ZGADYWANIE, "auto-dopasowanie (podobna nazwa)"),
        (TRYB_BRAK, "brak dopasowania (do utworzenia)"),
    ]

    DECYZJA_AKCEPTUJ = "akceptuj"
    DECYZJA_MAPUJ = "mapuj"
    DECYZJA_POMIN = "pomin"
    DECYZJA_CHOICES = [
        (DECYZJA_AKCEPTUJ, "akceptuj (utwórz nowy / użyj auto-dopasowania)"),
        (DECYZJA_MAPUJ, "mapuj na istniejący"),
        (DECYZJA_POMIN, "pomiń (nie ustawiaj tytułu tym wierszom)"),
    ]

    parent = models.ForeignKey(
        ImportPracownikow,
        on_delete=models.CASCADE,
        related_name="tytuly_do_decyzji",
        verbose_name="import pracowników",
    )
    nazwa_zrodlowa = models.CharField("nazwa źródłowa", max_length=512)
    tryb = models.CharField(max_length=20, choices=TRYB_CHOICES)
    auto_tytul = models.ForeignKey(
        "bpp.Tytul",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="auto-dopasowany tytuł",
    )
    auto_similarity = models.FloatField("podobieństwo auto", null=True, blank=True)
    nazwa_do_utworzenia = models.CharField(
        "nazwa do utworzenia", max_length=512, blank=True, default=""
    )
    skrot_do_utworzenia = models.CharField(
        "skrót do utworzenia", max_length=128, blank=True, default=""
    )
    decyzja = models.CharField(
        max_length=20, choices=DECYZJA_CHOICES, default=DECYZJA_AKCEPTUJ
    )
    wybrany_tytul = models.ForeignKey(
        "bpp.Tytul",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="wybrany istniejący tytuł (mapuj)",
    )
    utworzony = models.ForeignKey(
        "bpp.Tytul",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="tytuł utworzony/rozstrzygnięty",
        help_text="Ustawiane przez integrację. Guard idempotencji (restart / "
        "podwójny commit nie duplikuje tytułów).",
    )

    class Meta:
        verbose_name = "decyzja o tytule (import pracowników)"
        verbose_name_plural = "decyzje o tytułach (import pracowników)"
        unique_together = (("parent", "nazwa_zrodlowa"),)
        ordering = ["nazwa_zrodlowa"]

    def __str__(self):
        return f"{self.nazwa_zrodlowa} ({self.tryb} → {self.decyzja})"


class ImportPracownikowStopien(models.Model):
    """Decyzja o jednym UNIKALNYM (znormalizowanym) stringu stopnia służbowego
    z pliku, którego nie da się dopasować dokładnie.

    Mirror ``ImportPracownikowTytul`` (Tytul→StopienSluzbowy, tytul→stopien).
    Deduplikowany po nazwie źródłowej; analiza wypełnia pola liczone
    (``tryb``/``auto_stopien``/``auto_similarity``), użytkownik ustawia wybór
    (``decyzja``/``wybrany_stopien``/``nazwa_do_utworzenia``/
    ``skrot_do_utworzenia``), integracja materializuje wynik do ``utworzony``.
    """

    TRYB_ZGADYWANIE = "zgadywanie"
    TRYB_BRAK = "brak"
    TRYB_CHOICES = [
        (TRYB_ZGADYWANIE, "auto-dopasowanie (podobna nazwa)"),
        (TRYB_BRAK, "brak dopasowania (do utworzenia)"),
    ]

    DECYZJA_AKCEPTUJ = "akceptuj"
    DECYZJA_MAPUJ = "mapuj"
    DECYZJA_POMIN = "pomin"
    DECYZJA_CHOICES = [
        (DECYZJA_AKCEPTUJ, "akceptuj (utwórz nowy / użyj auto-dopasowania)"),
        (DECYZJA_MAPUJ, "mapuj na istniejący"),
        (DECYZJA_POMIN, "pomiń (nie ustawiaj stopnia tym wierszom)"),
    ]

    parent = models.ForeignKey(
        ImportPracownikow,
        on_delete=models.CASCADE,
        related_name="stopnie_do_decyzji",
        verbose_name="import pracowników",
    )
    nazwa_zrodlowa = models.CharField("nazwa źródłowa", max_length=512)
    tryb = models.CharField(max_length=20, choices=TRYB_CHOICES)
    auto_stopien = models.ForeignKey(
        "bpp.StopienSluzbowy",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="auto-dopasowany stopień",
    )
    auto_similarity = models.FloatField("podobieństwo auto", null=True, blank=True)
    nazwa_do_utworzenia = models.CharField(
        "nazwa do utworzenia", max_length=512, blank=True, default=""
    )
    skrot_do_utworzenia = models.CharField(
        "skrót do utworzenia", max_length=128, blank=True, default=""
    )
    decyzja = models.CharField(
        max_length=20, choices=DECYZJA_CHOICES, default=DECYZJA_AKCEPTUJ
    )
    wybrany_stopien = models.ForeignKey(
        "bpp.StopienSluzbowy",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="wybrany istniejący stopień (mapuj)",
    )
    utworzony = models.ForeignKey(
        "bpp.StopienSluzbowy",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="stopień utworzony/rozstrzygnięty",
        help_text="Ustawiane przez integrację. Guard idempotencji (restart / "
        "podwójny commit nie duplikuje stopni).",
    )

    class Meta:
        verbose_name = "decyzja o stopniu służbowym (import pracowników)"
        verbose_name_plural = "decyzje o stopniach służbowych (import pracowników)"
        unique_together = (("parent", "nazwa_zrodlowa"),)
        ordering = ["nazwa_zrodlowa"]

    def __str__(self):
        return f"{self.nazwa_zrodlowa} ({self.tryb} → {self.decyzja})"


class ImportPracownikowStanowisko(models.Model):
    """Decyzja o jednym UNIKALNYM (znormalizowanym) stringu stanowiska
    dydaktycznego z pliku. Mirror ``ImportPracownikowStopien``
    (StopienSluzbowy→StanowiskoDydaktyczne)."""

    TRYB_ZGADYWANIE = "zgadywanie"
    TRYB_BRAK = "brak"
    TRYB_CHOICES = [
        (TRYB_ZGADYWANIE, "auto-dopasowanie (podobna nazwa)"),
        (TRYB_BRAK, "brak dopasowania (do utworzenia)"),
    ]

    DECYZJA_AKCEPTUJ = "akceptuj"
    DECYZJA_MAPUJ = "mapuj"
    DECYZJA_POMIN = "pomin"
    DECYZJA_CHOICES = [
        (DECYZJA_AKCEPTUJ, "akceptuj (utwórz nowe / użyj auto-dopasowania)"),
        (DECYZJA_MAPUJ, "mapuj na istniejące"),
        (DECYZJA_POMIN, "pomiń (nie ustawiaj stanowiska tym wierszom)"),
    ]

    parent = models.ForeignKey(
        ImportPracownikow,
        on_delete=models.CASCADE,
        related_name="stanowiska_do_decyzji",
        verbose_name="import pracowników",
    )
    nazwa_zrodlowa = models.CharField("nazwa źródłowa", max_length=512)
    tryb = models.CharField(max_length=20, choices=TRYB_CHOICES)
    auto_stanowisko = models.ForeignKey(
        "bpp.StanowiskoDydaktyczne",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="auto-dopasowane stanowisko",
    )
    auto_similarity = models.FloatField("podobieństwo auto", null=True, blank=True)
    nazwa_do_utworzenia = models.CharField(
        "nazwa do utworzenia", max_length=512, blank=True, default=""
    )
    skrot_do_utworzenia = models.CharField(
        "skrót do utworzenia", max_length=128, blank=True, default=""
    )
    decyzja = models.CharField(
        max_length=20, choices=DECYZJA_CHOICES, default=DECYZJA_AKCEPTUJ
    )
    wybrane_stanowisko = models.ForeignKey(
        "bpp.StanowiskoDydaktyczne",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="wybrane istniejące stanowisko (mapuj)",
    )
    utworzone = models.ForeignKey(
        "bpp.StanowiskoDydaktyczne",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="stanowisko utworzone/rozstrzygnięte",
        help_text="Ustawiane przez integrację. Guard idempotencji (restart / "
        "podwójny commit nie duplikuje stanowisk).",
    )

    class Meta:
        verbose_name = "decyzja o stanowisku dydaktycznym (import pracowników)"
        verbose_name_plural = (
            "decyzje o stanowiskach dydaktycznych (import pracowników)"
        )
        unique_together = (("parent", "nazwa_zrodlowa"),)
        ordering = ["nazwa_zrodlowa"]

    def __str__(self):
        return f"{self.nazwa_zrodlowa} ({self.tryb} → {self.decyzja})"
