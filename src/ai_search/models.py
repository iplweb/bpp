import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

from bpp.fields import EncryptedTextField


class Rozmowa(models.Model):
    """Rozmowa w czacie z bazą (``ai_search.czat``). Widzi ją jej autor
    i administratorzy (admin)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )
    created = models.DateTimeField("rozpoczęta", auto_now_add=True)
    zmieniona = models.DateTimeField("ostatnia wiadomość", auto_now=True)
    tury = models.JSONField(
        default=list,
        blank=True,
        help_text="Wiadomości i odpowiedzi po kolei (ai_search.czat.tura_z_wyniku).",
    )
    ustalone = models.JSONField(
        "ustalone osoby",
        default=dict,
        blank=True,
        help_text="Kogo użytkownik miał na myśli, podając nazwisko.",
    )
    czeka = models.JSONField(
        "czeka na wybór osoby",
        null=True,
        blank=True,
        help_text="Pytanie wstrzymane do wskazania osoby i osoby do wyboru.",
    )
    oznaczona = models.BooleanField(
        "oznaczona przez AI",
        default=False,
        help_text="AI odmówiło odpowiedzi: wulgaryzmy albo temat spoza BPP.",
    )
    zgloszona = models.BooleanField(
        "zgłoszona przez użytkownika",
        default=False,
        help_text="Użytkownik wysłał zgłoszenie do pomocy BPP.",
    )

    class Meta:
        verbose_name = "rozmowa z AI"
        verbose_name_plural = "rozmowy z AI"
        ordering = ("-zmieniona",)

    def __str__(self):
        return f"{timezone.localtime(self.created):%Y-%m-%d %H:%M} ({len(self.tury)})"


class AkceptacjaCzatu(models.Model):
    """Użytkownik przeczytał, co czat wysyła do AI i co zapisuje."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    zakres = models.CharField(
        max_length=100,
        help_text="Wersja informacji i dostawca AI. Po zmianie pytamy ponownie.",
    )
    kiedy = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "akceptacja informacji o czacie z AI"
        verbose_name_plural = "akceptacje informacji o czacie z AI"

    def __str__(self):
        return f"{self.user} ({self.zakres})"


class AISearchQuery(models.Model):
    """Log pojedynczego zapytania NL->DSL wraz z kosztem."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL
    )
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    dostawca = models.CharField(max_length=20, blank=True, default="")
    model = models.CharField(max_length=100)
    wlasny_klucz = models.BooleanField(
        "własny klucz uczelni",
        default=False,
        help_text="Koszt poniosła uczelnia (jej klucz), a nie klucz serwera.",
    )
    rozmowa = models.ForeignKey(
        Rozmowa,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        help_text="Tylko pytania z czatu.",
    )
    pytanie = models.TextField()
    wygenerowany_query = models.TextField(blank=True, default="")
    odpowiedzi = models.JSONField(
        "odpowiedzi modelu",
        default=list,
        blank=True,
        help_text="Wszystkie odpowiedzi w kolejności prób, także odrzucone "
        "przez BPP (z powodem odrzucenia).",
    )
    funkcja = models.CharField(
        "wybrana funkcja",
        max_length=50,
        blank=True,
        default="",
        help_text="Strona BPP otwarta zamiast zapytania, np. ranking autorów.",
    )
    parametry_funkcji = models.JSONField("parametry funkcji", default=dict, blank=True)
    wybrany_model_danych = models.CharField(max_length=32)
    input_tokens = models.IntegerField(default=0)
    output_tokens = models.IntegerField(default=0)
    cache_read_tokens = models.IntegerField(default=0)
    cache_write_tokens = models.IntegerField(default=0)
    cost_usd = models.DecimalField(
        max_digits=12, decimal_places=6, default=Decimal("0")
    )
    fx_rate = models.DecimalField(max_digits=10, decimal_places=4, default=Decimal("0"))
    cost_pln = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0")
    )
    success = models.BooleanField(default=False)
    error = models.TextField(null=True, blank=True)  # noqa: DJ001
    retried = models.BooleanField(default=False)
    zla_ocena = models.BooleanField(
        "zła odpowiedź",
        default=False,
        help_text="Tak ocenił ją użytkownik czatu.",
    )
    naduzycie = models.CharField(
        "nadużycie",
        max_length=20,
        blank=True,
        default="",
        help_text="Powód odmowy, gdy AI oznaczyło wiadomość w czacie.",
    )

    class Meta:
        verbose_name = "zapytanie AI"
        verbose_name_plural = "zapytania AI"
        ordering = ("-created",)

    def __str__(self):
        return f"{self.created:%Y-%m-%d %H:%M} {self.pytanie[:60]}"


class UstawieniaAI(models.Model):
    """Wyszukiwanie AI w jednej uczelni: własny dostawca i klucz albo
    konfiguracja serwera (patrz ``ai_search.ustawienia``)."""

    class Tryb(models.TextChoices):
        SERWER = "serwer", "według konfiguracji serwera"
        WLASNY = "wlasny", "własny klucz uczelni"
        WYLACZONE = "wylaczone", "wyłączone"

    class Zestaw(models.TextChoices):
        """Gotowe zestawy; wartość to nazwa modelu (``ZESTAWY`` niżej)."""

        MISTRAL_FLASH = (
            "mistral-5-flash",
            "Mistral 5 Flash — zalecany, serwery w UE",
        )
        DEEPSEEK_FLASH = (
            "deepseek-flash",
            "DeepSeek Flash — najtańszy, serwery w Chinach",
        )
        MISTRAL_NANO = "mistral-5-nano", "Mistral 5 Nano — tańszy, serwery w UE"
        CLAUDE_HAIKU = "claude-haiku-5-5", "Claude Haiku 5.5 (Anthropic)"
        INNY = "inny", "inny — ustawienia poniżej"

    class RodzajApi(models.TextChoices):
        MISTRAL = "mistral", "Mistral"
        DEEPSEEK = "deepseek", "DeepSeek"
        ANTHROPIC = "anthropic", "Anthropic (Claude)"
        OPENAI = "openai", "zgodne z OpenAI (także własny serwer, np. Ollama)"

    #: Rodzaj API gotowych zestawów. Adres i ceny są w kodzie
    #: (``backends``, ``settings.BPP_AI_PRICING``).
    ZESTAWY = {
        Zestaw.MISTRAL_FLASH: RodzajApi.MISTRAL,
        Zestaw.DEEPSEEK_FLASH: RodzajApi.DEEPSEEK,
        Zestaw.MISTRAL_NANO: RodzajApi.MISTRAL,
        Zestaw.CLAUDE_HAIKU: RodzajApi.ANTHROPIC,
    }

    uczelnia = models.OneToOneField(
        "bpp.Uczelnia", on_delete=models.CASCADE, related_name="ustawienia_ai"
    )
    tryb = models.CharField(
        "Wyszukiwanie AI", max_length=10, choices=Tryb, default=Tryb.SERWER
    )
    wyszukiwanie = models.BooleanField(
        "Szukanie własnymi słowami",
        default=True,
        help_text="Odznaczone: pozycja „własnymi słowami (AI)” znika z menu "
        "„szukaj”, a jej strona nie działa.",
    )
    czat = models.BooleanField(
        "Czat z bazą (BETA)",
        default=True,
        help_text="Odznaczone: pozycja „czatem z bazą” znika z menu „szukaj”, "
        "a jej strona nie działa. Zapisane rozmowy zostają w bazie.",
    )
    zestaw = models.CharField(
        "Model AI",
        max_length=30,
        choices=Zestaw,
        default=Zestaw.MISTRAL_FLASH,
        help_text="Tylko dla własnego klucza. Pytania użytkowników (czasem "
        "z nazwiskami) są wysyłane do firmy, która udostępnia ten model.",
    )
    klucz_api = EncryptedTextField("Klucz API", blank=True, default="")
    limit_dzienny_pln = models.DecimalField(
        "Limit dzienny (zł)",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Po przekroczeniu wyszukiwanie AI nie działa do końca dnia. "
        "Puste = limit z konfiguracji serwera.",
    )
    limit_miesieczny_pln = models.DecimalField(
        "Limit miesięczny (zł)",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Puste = limit z konfiguracji serwera.",
    )
    limit_osoby_pln = models.DecimalField(
        "Limit dzienny na osobę (zł)",
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Żeby jedna osoba nie wyczerpała wspólnego limitu. "
        "Puste = limit z konfiguracji serwera.",
    )
    # Tylko dla zestawu „inny”.
    rodzaj_api = models.CharField(
        "Rodzaj API", max_length=20, choices=RodzajApi, default=RodzajApi.MISTRAL
    )
    model = models.CharField(
        "Nazwa modelu",
        max_length=100,
        blank=True,
        default="",
        help_text="Dokładnie tak, jak podaje dostawca, np. mistral-small-2603.",
    )
    # Nie URLField: odrzuca nazwy bez kropki, np. kontener ``ollama``.
    adres_api = models.CharField(
        "Adres API",
        max_length=200,
        blank=True,
        default="",
        validators=[
            RegexValidator(r"^https?://[^\s/]+", "Adres musi mieć postać http(s)://…")
        ],
        help_text="Wymagany dla API zgodnego z OpenAI, np. "
        "http://ollama:11434/v1. Dla pozostałych puste = adres domyślny.",
    )
    cena_wejscia_usd = models.DecimalField(
        "Cena wejścia (USD za 1 mln tokenów)",
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text="Potrzebna, gdy BPP nie zna ceny modelu — bez niej nie da się "
        "pilnować limitów. Serwer własny jest darmowy bez wpisywania cen.",
    )
    cena_wyjscia_usd = models.DecimalField(
        "Cena wyjścia (USD za 1 mln tokenów)",
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )

    class Meta:
        verbose_name = "ustawienia wyszukiwania AI"
        verbose_name_plural = "ustawienia wyszukiwania AI"

    def __str__(self):
        return f"Wyszukiwanie AI — {self.uczelnia}"

    def polaczenie(self) -> dict:
        """Backend, model, adres i ceny — z gotowego zestawu albo z pól."""
        if self.zestaw != self.Zestaw.INNY:
            return {
                "backend": str(self.ZESTAWY[self.zestaw]),
                "model": str(self.zestaw),
                "base_url": "",
            }
        ceny = {
            "price_input": self.cena_wejscia_usd,
            "price_output": self.cena_wyjscia_usd,
        }
        return {
            "backend": self.rodzaj_api,
            "model": self.model.strip(),
            # Anthropic nie obsługuje własnego adresu (natywny SDK).
            "base_url": "" if self.rodzaj_api == "anthropic" else self.adres_api,
            **{k: "" if v is None else str(v) for k, v in ceny.items()},
        }


class FxRate(models.Model):
    """Trwały fallback ostatniego znanego kursu USD->PLN (gdy Redis+NBP padną)."""

    rate = models.DecimalField(max_digits=10, decimal_places=4)
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-fetched_at", "-id")

    @classmethod
    def latest(cls):
        return cls.objects.first()

    @classmethod
    def store(cls, rate):
        return cls.objects.create(rate=Decimal(str(rate)))
