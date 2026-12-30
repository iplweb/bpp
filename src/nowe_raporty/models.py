from django.contrib.auth.models import Group
from django.db import models
from django.utils.translation import gettext


class DefinicjaRaportu(models.Model):
    """Konfigurowalna pozycja raportu (zastępuje 4 zahardkodowane warianty).

    Wskazuje na definicję ``flexible_reports.Report`` (template/schemat) i niesie
    uprawnienia: poziom dostępu + wymagane grupy + listę uczelni, na których
    raport ma się pokazywać.
    """

    POZIOM_UCZELNIA = "uczelnia"
    POZIOM_WYDZIAL = "wydzial"
    POZIOM_JEDNOSTKA = "jednostka"
    POZIOM_AUTOR = "autor"
    POZIOM_CHOICES = [
        (POZIOM_UCZELNIA, "Uczelnia"),
        (POZIOM_WYDZIAL, "Wydział"),
        (POZIOM_JEDNOSTKA, "Jednostka"),
        (POZIOM_AUTOR, "Autor"),
    ]

    DOSTEP_WSZYSCY_CAPTCHA = "wszyscy_captcha"
    DOSTEP_WSZYSCY = "wszyscy"
    DOSTEP_ZALOGOWANI = "zalogowani"
    DOSTEP_STAFF = "staff"
    DOSTEP_SUPERUSER = "superuser"
    DOSTEP_CHOICES = [
        (
            DOSTEP_WSZYSCY_CAPTCHA,
            "Wszyscy — niezalogowani po weryfikacji (captcha)",
        ),
        (DOSTEP_WSZYSCY, "Wszyscy — niezalogowani bez weryfikacji"),
        (DOSTEP_ZALOGOWANI, "Zalogowani"),
        (DOSTEP_STAFF, "Redagujący (is_staff)"),
        (DOSTEP_SUPERUSER, "Superużytkownicy"),
    ]

    nazwa = models.CharField("Nazwa", max_length=200)
    slug = models.SlugField("Slug", unique=True)
    poziom = models.CharField("Poziom", max_length=20, choices=POZIOM_CHOICES)
    report = models.ForeignKey(
        "flexible_reports.Report",
        verbose_name="Definicja flexible-reports",
        on_delete=models.PROTECT,
    )
    kolejnosc = models.PositiveIntegerField("Kolejność w menu", default=0)
    aktywny = models.BooleanField("Aktywny", default=True)

    poziom_dostepu = models.CharField(
        "Poziom dostępu",
        max_length=20,
        choices=DOSTEP_CHOICES,
        default=DOSTEP_ZALOGOWANI,
        help_text="„Po weryfikacji (captcha)”: osoba niezalogowana, zanim "
        "zobaczy raport albo pobierze jego eksport (Word, XLSX), przechodzi "
        "za każdym razem weryfikację chroniącą przed automatami — "
        "w przeglądarce, bez usług firm trzecich. Zalogowani jej nie "
        "przechodzą.",
    )
    wymagane_grupy = models.ManyToManyField(
        Group,
        verbose_name="Wymagane grupy",
        blank=True,
        help_text="Widoczny gdy użytkownik należy do którejkolwiek z grup "
        "(puste = bez wymogu grupy).",
    )
    uczelnie = models.ManyToManyField(
        "bpp.Uczelnia",
        verbose_name="Pokazuj na stronach uczelni",
        blank=True,
        help_text="Puste = pokazuj na wszystkich uczelniach.",
    )
    # Bez ``choices`` na modelu: 283 ikony fontu wylądowałyby w każdej migracji
    # ruszającej to pole. Listę (i walidację) trzyma formularz admina
    # — patrz ``nowe_raporty.ikony``.
    ikona = models.CharField(
        "Ikona w menu",
        max_length=50,
        blank=True,
        help_text="Puste = ikona zależna od poziomu raportu.",
    )

    IKONY = {
        POZIOM_UCZELNIA: "fi-foundation",
        POZIOM_WYDZIAL: "fi-results-demographics",
        POZIOM_JEDNOSTKA: "fi-map",
        POZIOM_AUTOR: "fi-torsos-all",
    }

    class Meta:
        verbose_name = "raport w menu strony"
        verbose_name_plural = "raporty w menu strony"
        ordering = ["kolejnosc", "nazwa"]

    def __str__(self):
        return self.nazwa

    @property
    def nazwa_wyswietlana(self):
        """Nazwa na stronie publicznej w języku interfejsu (FD 669).

        Nazwa to dana z bazy; domyślne nazwy z seedingu („Raport autorów”…)
        są w katalogu tłumaczeń, więc w wersji angielskiej dostają
        odpowiednik. Nazwa zmieniona przez redaktora zostaje bez zmian.
        """
        return gettext(self.nazwa) if self.nazwa else self.nazwa

    @property
    def ikona_menu(self):
        return self.ikona or self.IKONY.get(self.poziom, "fi-graph-trend")

    def _poziom_dostepu_ok(self, user):
        if self.poziom_dostepu in (
            self.DOSTEP_WSZYSCY,
            self.DOSTEP_WSZYSCY_CAPTCHA,
        ):
            return True
        if self.poziom_dostepu == self.DOSTEP_ZALOGOWANI:
            return user.is_authenticated
        if self.poziom_dostepu == self.DOSTEP_STAFF:
            return user.is_staff
        if self.poziom_dostepu == self.DOSTEP_SUPERUSER:
            return user.is_superuser
        return False

    def _grupy_ok(self, user):
        # .all() (nie .filter) - korzysta z prefetch_related w menu (bez N+1).
        grupy = list(self.wymagane_grupy.all())
        if not grupy:
            return True
        if not user.is_authenticated:
            return False
        user_grupa_ids = set(user.groups.values_list("pk", flat=True))
        return any(g.pk in user_grupa_ids for g in grupy)

    def _uczelnia_ok(self, request):
        uczelnie = list(self.uczelnie.all())
        if not uczelnie:
            return True
        from bpp.models import Uczelnia

        biezaca = Uczelnia.objects.get_for_request(request)
        return biezaca is not None and any(u.pk == biezaca.pk for u in uczelnie)

    def widoczny_dla(self, request):
        """Czy raport jest widoczny dla danego requestu (menu + dispatch).

        Kolejność: aktywny → filtr uczelni (dotyczy też superusera) →
        superuser przepuszczany → poziom dostępu AND wymagane grupy.
        """
        if not self.aktywny:
            return False
        if not self._uczelnia_ok(request):
            return False
        user = request.user
        if user.is_superuser:
            return True
        return self._poziom_dostepu_ok(user) and self._grupy_ok(user)


def _wolny_slug(bazowy):
    """``bazowy``, a gdy zajęty: ``bazowy-2``, ``-3``… (zawsze w max_length)."""
    max_length = DefinicjaRaportu._meta.get_field("slug").max_length
    kandydat = bazowy[:max_length]
    numer = 1
    while DefinicjaRaportu.objects.filter(slug=kandydat).exists():
        numer += 1
        przyrostek = f"-{numer}"
        kandydat = bazowy[: max_length - len(przyrostek)] + przyrostek
    return kandydat


def utworz_definicje_dla(report):
    """Zakłada NIEAKTYWNĄ definicję świeżo dodanego raportu flexible-reports.

    Nieaktywna, bo ``Report`` nie mówi, jakiego poziomu (uczelnia/autor/…)
    dotyczy ani komu ma być widoczny — redaktor ustawia to w definicji i dopiero
    wtedy włącza raport do menu na stronie.
    """
    max_nazwa = DefinicjaRaportu._meta.get_field("nazwa").max_length
    return DefinicjaRaportu.objects.create(
        nazwa=report.title[:max_nazwa],
        slug=_wolny_slug(report.slug),
        poziom=DefinicjaRaportu.POZIOM_UCZELNIA,
        report=report,
        aktywny=False,
        poziom_dostepu=DefinicjaRaportu.DOSTEP_ZALOGOWANI,
    )
