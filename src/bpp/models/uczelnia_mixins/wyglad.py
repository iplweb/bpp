"""Uczelnia: wygląd serwisu — motyw, logo, grafika w tle, favicon, tytuł."""

from django.core.files import File
from django.db import models
from django.utils import translation

from bpp.stary_slug import AutoSlugFieldZHistoria

# Kształt logo na pasku menu (klasy w scss/_logo-uczelni.scss).
KSZTALTY_LOGO = [
    ("", "bez zmian (prostokąt)"),
    ("male", "lekko zaokrąglone rogi"),
    ("duze", "mocno zaokrąglone rogi"),
    ("kolo", "koło (środek logo, kwadratowy wycinek)"),
]


class UczelniaWygladMixin(models.Model):
    """Motyw, logo na pasku menu, tło, favicon i tytuł strony głównej."""

    theme_name = models.CharField(
        "Motyw kolorystyczny",
        max_length=50,
        default="app-green",
        # Dozwolone wartości pochodzą z settings.BPP_THEMES, walidowane w
        # UczelniaAdminForm — celowo BEZ `choices=` na poziomie modelu, żeby
        # zmiana listy motywów nie generowała migracji.
    )

    slug = AutoSlugFieldZHistoria(
        populate_from="skrot", unique=True, manager_name="global_objects"
    )
    logo_www = models.ImageField(
        "Logo na stronę WWW",
        upload_to="logo",
        help_text="""Plik w formacie bitmapowym, np. JPEG lub PNG,
        w rozdzielczości maks. 100x100""",
        blank=True,
        null=True,
    )
    logo_svg = models.FileField(
        "Logo wektorowe (SVG)", upload_to="logo_svg", blank=True, null=True
    )
    # Logo na pasku menu (konfigurator wyglądu): logo_svg, a bez niego
    # logo_www — opcjonalnie przycięte (bpp/util/logo_pasek.py).
    logo_kadr = models.CharField(
        "Kadr logo na pasku menu",
        max_length=100,
        blank=True,
        default="",
        help_text="Fragment logo pokazywany na pasku menu, gdy w konfiguratorze "
        "wyglądu włączono „Logo uczelni na pasku menu”. Puste = całe logo.",
    )
    logo_usun_biale_tlo = models.BooleanField(
        "Usuń białe tło logo na pasku menu",
        default=False,
        help_text="Białe tło przy krawędziach logo staje się przezroczyste — "
        "przydatne na ciemnym pasku i w trybie ciemnym. Bitmapa (PNG, JPG): "
        "białe piksele połączone z krawędzią obrazka. SVG: biały prostokąt "
        "tła pod całym rysunkiem (inne białe elementy zostają).",
    )
    logo_ramka = models.CharField(
        "Kształt logo na pasku menu",
        max_length=10,
        blank=True,
        default="",
        choices=KSZTALTY_LOGO,
    )
    logo_ciemne = models.FileField(
        "Logo na ciemny pasek menu (opcjonalnie)",
        upload_to="logo_ciemne",
        blank=True,
        default="",
        help_text="Osobna wersja logo (np. jasna albo biała) pokazywana na "
        "ciemnym pasku menu i w trybie ciemnym. SVG, PNG, JPG, WebP albo GIF. "
        "Bez niej działa ustawienie „Logo na ciemnym pasku menu”.",
    )
    logo_ciemne_kadr = models.CharField(
        "Kadr logo na ciemny pasek",
        max_length=100,
        blank=True,
        default="",
        help_text="Fragment logo na ciemny pasek. Puste = całe logo.",
    )
    logo_ciemne_usun_biale_tlo = models.BooleanField(
        "Usuń białe tło logo na ciemny pasek",
        default=False,
        help_text="Jak „Usuń białe tło logo na pasku menu”, dla logo na ciemny pasek.",
    )
    logo_ciemne_ramka = models.CharField(
        "Kształt logo na ciemny pasek",
        max_length=10,
        blank=True,
        default="",
        choices=KSZTALTY_LOGO,
    )
    logo_na_ciemnym_pasku = models.CharField(
        "Logo na ciemnym pasku menu",
        max_length=10,
        blank=True,
        default="",
        choices=[
            ("", "bez zmian"),
            ("sylwetka", "biała sylwetka (logo jednokolorowe, białe)"),
            ("odwrocone", "odwrócone kolory (ciemne elementy jasne)"),
        ],
        help_text="Na ciemnym pasku i w trybie ciemnym, gdy nie wgrano osobnej "
        "wersji logo na ciemny pasek.",
    )
    logo_pasek = models.FileField(
        "Logo na pasku menu (przycięte)",
        upload_to="logo_pasek",
        blank=True,
        default="",
        editable=False,
    )
    logo_ciemne_pasek = models.FileField(
        "Logo na ciemny pasek (przycięte)",
        upload_to="logo_pasek",
        blank=True,
        default="",
        editable=False,
    )
    # FD#746: grafika w tle stron (konfigurator wyglądu ma tylko przełącznik
    # i położenie/wielkość/widoczność); CSS motywu bierze adres ze zmiennej
    # --bpp-grafika-w-tle, którą ustawia bare.html.
    tlo_obraz = models.FileField(
        "Grafika w tle stron",
        upload_to="tlo",
        blank=True,
        default="",
        help_text="Pokazywana, gdy w konfiguratorze wyglądu włączono „Grafika "
        "w tle”. SVG, PNG, JPG, WebP albo GIF, do 5 MB. Najlepiej wyglądają ornamenty i logo "
        "z przezroczystym tłem.",
    )
    favicon_ico = models.FileField(
        "Ikona ulubionych (favicon)", upload_to="favicon", blank=True, null=True
    )

    tytul_strony_glownej = models.TextField(
        "Tytuł strony głównej",
        default="Bibliografia Publikacji Pracowników",
        help_text="HTML z tytułem strony głównej. Możesz użyć tagów HTML do formatowania.",
    )

    # FD 669: wersja angielska nazwy w dopełniaczu, tytułu i komunikatu.
    nazwa_dopelniacz_en = models.CharField(
        "Nazwa angielska w dopełniaczu",
        max_length=512,
        blank=True,
        default="",
        help_text="Forma dzierżawcza nazwy angielskiej, np. „Medical "
        "Institute's”. Pokazywana w angielskiej wersji strony głównej przed "
        "tytułem strony. Puste = utworzona z nazwy angielskiej (dopisek "
        "„'s”), a bez nazwy angielskiej — nazwa polska.",
    )
    tytul_strony_glownej_en = models.TextField(
        "Tytuł strony głównej po angielsku",
        blank=True,
        default="",
        help_text="HTML z tytułem strony głównej w wersji angielskiej. Puste "
        "= tytuł polski (a gdy to tytuł domyślny — angielska nazwa systemu).",
    )

    class Meta:
        abstract = True

    @property
    def tytul_strony_glownej_wyswietlany(self):
        """Tytuł strony głównej; w wersji angielskiej domyślny (niezmieniony)
        tytuł zastępuje angielska nazwa systemu. Tytuł wpisany przez
        uczelnię pokazujemy bez zmian — to dane (FD 669)."""
        from django_bpp.jezyk import NAZWA_SYSTEMU, nazwa_systemu

        if translation.get_language() == "en" and self.tytul_strony_glownej_en:
            return self.tytul_strony_glownej_en
        if self.tytul_strony_glownej.strip() == NAZWA_SYSTEMU["pl"]:
            return nazwa_systemu()
        return self.tytul_strony_glownej

    def _poprzedni_favicon(self, update_fields):
        if update_fields is not None and "favicon_ico" not in update_fields:
            return None
        if not self.pk:
            return ""
        return (
            type(self)
            ._base_manager.filter(pk=self.pk)
            .values_list("favicon_ico", flat=True)
            .first()
        ) or ""

    def _synchronizuj_favicon(self):
        """Nowa ikona → także model ``Favicon`` biblioteki favicon (``<link>``-i
        w ``bare.html``, per Site). Cache faviconu unieważniają sygnały
        zapisu (bpp/favicon_wersja.py)."""
        from favicon.models import Favicon

        if not self.site_id:
            return
        fav = Favicon.objects.filter(site_id=self.site_id, isFavicon=True).first()
        if not self.favicon_ico:
            if fav is not None:
                fav.isFavicon = False
                fav.save()
            return
        if fav is None:
            fav = Favicon(site_id=self.site_id, title=self.skrot or "BPP")
        with self.favicon_ico.open("rb") as plik:
            nazwa = self.favicon_ico.name.rsplit("/", 1)[-1]
            fav.faviconImage.save(nazwa, File(plik), save=False)
        fav.isFavicon = True
        fav.save()

    def _odswiez_logo_paska(self, update_fields):
        from bpp.util.logo_pasek import WARIANTY, odswiez_logo_paska

        for nazwa, wariant in WARIANTY.items():
            if update_fields is None or set(update_fields) & set(wariant.pola):
                odswiez_logo_paska(self, nazwa)

    @property
    def logo_na_pasku_url(self):
        """Adres logo na pasek menu (konfigurator wyglądu) albo ``None``.

        Przycięte (``logo_pasek``), gdy jest kadr; inaczej ``logo_svg``,
        a bez niego ``logo_www``."""
        for plik in (
            self.logo_pasek if self.logo_kadr or self.logo_usun_biale_tlo else None,
            self.logo_svg,
            self.logo_www,
        ):
            if plik:
                return plik.url
        return None

    @property
    def logo_ciemne_url(self):
        """Adres logo na ciemny pasek (przycięte albo plik) albo ``None``."""
        if not self.logo_ciemne:
            return None
        przetworzone = self.logo_ciemne_kadr or self.logo_ciemne_usun_biale_tlo
        if przetworzone and self.logo_ciemne_pasek:
            return self.logo_ciemne_pasek.url
        return self.logo_ciemne.url

    @property
    def logo_ciemne_klasy_css(self):
        if self.logo_ciemne_ramka:
            return f" bpp-logo-uczelni--ramka-{self.logo_ciemne_ramka}"
        return ""

    @property
    def logo_klasy_css(self):
        """Klasy ``<img>`` logo na pasku (_logo-uczelni.scss) — z wiodącą
        spacją, do dopisania po ``bpp-logo-uczelni``."""
        klasy = []
        if self.logo_ramka:
            klasy.append(f"bpp-logo-uczelni--ramka-{self.logo_ramka}")
        if self.logo_ciemne:
            klasy.append("bpp-logo-uczelni--tylko-jasny")
        elif self.logo_na_ciemnym_pasku:
            klasy.append(f"bpp-logo-uczelni--{self.logo_na_ciemnym_pasku}")
        return "".join(" " + k for k in klasy)
