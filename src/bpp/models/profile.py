"""
Profile użytkowników serwisu BPP
"""

import logging
from collections.abc import Iterable
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.dispatch import receiver
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy

from bpp.const import PUSTY_ADRES_EMAIL
from bpp.fields import EncryptedTextField
from bpp.models import ModelZAdnotacjami

logger = logging.getLogger(__name__)


class BppUserManager(UserManager):
    model = "bpp.BppUser"


class ZwijanieAutorow(models.IntegerChoices):
    """Preferencja użytkownika co do zwijania długich list autorów na stronie
    rekordu. ``DOMYSLNE`` dziedziczy ustawienie oglądanej uczelni."""

    DOMYSLNE = 0, gettext_lazy("Jak ustawienie uczelni")
    ZAWSZE = 1, gettext_lazy("Zawsze zwijaj")
    NIGDY = 2, gettext_lazy("Nigdy nie zwijaj")


class ZakladkiFormularzy(models.IntegerChoices):
    """Preferencja użytkownika co do wyglądu formularzy edycji publikacji
    w module redagowania. ``DOMYSLNE`` dziedziczy ustawienie uczelni."""

    DOMYSLNE = 0, gettext_lazy("Jak ustawienie uczelni")
    ZAKLADKI = 1, gettext_lazy("Formularz podzielony na zakładki")
    JEDNA_STRONA = 2, gettext_lazy("Wszystkie sekcje na jednej stronie")


#: Znacznik domyślnej daty tokenu PBN w :meth:`BppUser.zapisz_pbn_token`
#: („teraz”), odróżniony od jawnego ``None`` (data nieznana).
TERAZ = object()


class BppUser(AbstractUser, ModelZAdnotacjami):
    active_charmap_tab = models.IntegerField(default=0)

    per_page = models.IntegerField(
        "Ilość wyświetlanych rekordów na stronie", default=20
    )

    zwijaj_dlugie_listy_autorow = models.IntegerField(
        gettext_lazy("Zwijanie długich list autorów"),
        choices=ZwijanieAutorow.choices,
        default=ZwijanieAutorow.DOMYSLNE,
        help_text=gettext_lazy(
            "Czy na stronie rekordu zwijać listy autorów dłuższe niż 25 "
            "nazwisk (widoczni pierwsi autorzy oraz autorzy z Twojej uczelni; "
            "resztę rozwijasz przyciskiem). „Jak ustawienie uczelni” stosuje "
            "domyślne ustawienie Twojej uczelni."
        ),
    )

    zakladki_w_formularzach = models.IntegerField(
        gettext_lazy("Wygląd formularzy edycji publikacji"),
        choices=ZakladkiFormularzy.choices,
        default=ZakladkiFormularzy.DOMYSLNE,
        help_text=gettext_lazy(
            "Czy formularze edycji publikacji w module redagowania (wydawnictwa "
            "ciągłe i zwarte, patenty, prace doktorskie i habilitacyjne) mają "
            "być podzielone na zakładki, czy pokazywać wszystkie sekcje jedna "
            "pod drugą, jak dawniej. „Jak ustawienie uczelni” stosuje "
            "domyślne ustawienie Twojej uczelni."
        ),
    )

    multiseek_format = models.CharField(  # noqa: DJ001
        "Ostatnio wybrany format wyświetlania w Multiseeku",
        max_length=200,
        default="",
        blank=True,
    )

    multiseek_order_1 = models.CharField(  # noqa: DJ001
        "Ostatnio wybrane pole sortowania w Multiseeku",
        max_length=200,
        default="",
        blank=True,
    )

    accessible_uczelnie = models.ManyToManyField(
        "bpp.Uczelnia",
        verbose_name="Dostępne uczelnie",
        blank=True,
        related_name="staff_users",
        help_text="Uczelnie, do których użytkownik ma dostęp w panelu "
        "administracyjnym. Puste = dostęp do wszystkich "
        "(kompatybilność wsteczna).",
    )

    przedstawiaj_w_pbn_jako = models.ForeignKey(
        "bpp.BppUser",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        help_text="Jeżeli wybrany użytkownik nie ma konta w PBNie, może nadal wysyłać prace jako inny użytkiownik "
        "systemu BPP; wybierz konto z którego ma być wysyłane w tym polu. ",
    )

    jednostki_metryk = models.ManyToManyField(
        "bpp.Jednostka",
        verbose_name="Metryki jednostek — jednostki do wglądu",
        blank=True,
        related_name="uzytkownicy_metryk",
        help_text="Jednostki, których zestawienie „Metryki jednostek” (PDF "
        "z imiennymi ocenami pracowników) ten użytkownik może pobierać — "
        "razem z ich podjednostkami. Do pozostałych metryk i do edycji danych "
        "pole nie daje dostępu. Kierownik jednostki (funkcja „kierownik” "
        "u powiązanego autora) widzi swoją jednostkę automatycznie, gdy "
        "powiązanie z autorem jest potwierdzone. "
        "Osoby z grupy „wprowadzanie danych” widzą wszystkie jednostki.",
    )

    autor = models.OneToOneField(
        "bpp.Autor",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="user",
        verbose_name="Powiązany autor",
        help_text="Autor powiązany z tym kontem użytkownika",
    )

    autor_potwierdzony = models.BooleanField(
        "Powiązanie z autorem potwierdzone",
        default=False,
        help_text="Powiązanie dobrane automatycznie (po e-mailu albo imieniu "
        "i nazwisku) nie jest potwierdzone. Tylko potwierdzone daje "
        "kierownikowi jednostki wgląd w „Metryki jednostek” jego jednostki. "
        "Gdy uczelnia wymaga potwierdzenia powiązania (ustawienie uczelni), "
        "dopiero potwierdzone pozwala też edytować stronę autora i oglądać "
        "jego metryki. Wybranie autora w tym formularzu potwierdza powiązanie.",
    )

    wymagaj_2fa = models.BooleanField(
        "Wymagaj logowania dwuskładnikowego",
        default=False,
        help_text="Przy najbliższym logowaniu użytkownik bez drugiego składnika "
        "musi dodać aplikację w telefonie albo klucz sprzętowy. Nie dotyczy "
        "logowania przez Microsoft i Keycloak. Wymóg dla wszystkich kont ustawia "
        "superużytkownik: Administracja ➡ Wymóg logowania dwuskładnikowego.",
    )

    def __str__(self):
        ret = ""
        if self.last_name:
            ret += self.last_name + " "
        if self.first_name:
            ret += self.first_name + " "

        ret = ret.strip()

        if ret:
            return ret + f" ({self.username})"

        return self.username

    def sprobuj_dopasowac_autora(self, match_email=True, match_names=True):
        """Próbuje automatycznie dopasować autora do użytkownika.

        Kolejność dopasowania:
        1. Po adresie email (case-insensitive, dokładnie 1 wynik)
        2. Po imieniu i nazwisku (case-insensitive, dokładnie 1 wynik)

        Flagi ``match_email`` / ``match_names`` (domyślnie oba ``True`` —
        zgodność wsteczna) pozwalają wyłączyć poszczególne gałęzie
        dopasowania. Backend OIDC obniża je do ``False`` dla niezaufanych
        claimów (np. e-mail bez ``email_verified``), żeby nie związać konta
        z autorem na podstawie danych, których nie da się ufać.

        Nic nie robi jeśli autor jest już ustawiony.

        Dwa ograniczenia istotne w instalacji wielouczelnianej (jedna baza,
        wiele ``Uczelnia``):

        * **Pomija autorów już powiązanych z innym kontem** (``user__isnull=
          True``) — ``BppUser.autor`` to ``OneToOne``, więc przejęcie zajętego
          autora i tak skończyłoby się ``IntegrityError``. Cicho pomijamy.
        * **Zawęża do uczelni, do których konto ma uprawnienia**
          (``accessible_uczelnie`` → ``aktualna_jednostka.uczelnia``). Puste
          ``accessible_uczelnie`` = brak ograniczenia (kompatybilność wsteczna,
          „puste = wszystkie").
        """
        if self.autor_id is not None:
            return

        from bpp.models import Autor

        # Tylko wolni autorzy (OneToOne) — zajętych nie wolno przejmować.
        kandydaci = Autor.objects.filter(user__isnull=True)

        # Scope po uczelni z uprawnień konta; puste = bez ograniczenia.
        uczelnie_ids = list(self.accessible_uczelnie.values_list("pk", flat=True))
        if uczelnie_ids:
            kandydaci = kandydaci.filter(aktualna_jednostka__uczelnia__in=uczelnie_ids)

        # Próba dopasowania po emailu
        if match_email and self.email and self.email != PUSTY_ADRES_EMAIL:
            wynik = (
                kandydaci.filter(email__iexact=self.email)
                .exclude(email="")
                .exclude(email=PUSTY_ADRES_EMAIL)
            )
            if wynik.count() == 1:
                self._powiaz_automatycznie(wynik.first())
                return

        # Próba dopasowania po imieniu i nazwisku
        if match_names and self.first_name and self.last_name:
            wynik = kandydaci.filter(
                imiona__iexact=self.first_name,
                nazwisko__iexact=self.last_name,
            )
            if wynik.count() == 1:
                self._powiaz_automatycznie(wynik.first())
                return

    def _powiaz_automatycznie(self, autor):
        # Powiązanie dobrane automatycznie nie jest potwierdzone: dane, po
        # których dopasowujemy (e-mail i nazwisko autora, funkcje w
        # jednostkach), edytuje więcej osób niż administrator kont.
        self.autor = autor
        self.autor_potwierdzony = False
        self.save(update_fields=["autor", "autor_potwierdzony"])

    def dopasuj_autora_przy_wejsciu(self):
        """Dopasowanie autora przy wejściu na profil lub do ewaluacji.

        Pomija konta logujące się przez OpenID Connect: te dopasowuje backend
        przy logowaniu, uwzględniając, czy claimom można ufać
        (``BppOIDCBackend``). Wywołanie tu z domyślnymi flagami obeszłoby tę
        regułę. Pozostałe konta (lokalne, LDAP, Microsoft) dopasowujemy jak
        dotąd.
        """
        if self.autor_id is not None:
            return
        if self.oidc_identities.exists():
            return
        self.sprobuj_dopasowac_autora()

    # --- Tokeny PBN (osobne dla każdej uczelni) ---------------------------
    #
    # PBN wydaje token użytkownika w ramach konkretnej aplikacji, a każda
    # uczelnia ma własną aplikację (``Uczelnia.pbn_app_name``). Token jest
    # więc przypisany do pary (konto, uczelnia). Odczyt dla ``uczelnia=None``
    # (np. domena nieprzypisana do uczelni) zwraca cicho „brak tokenu”;
    # głośno — wyjątkiem — kończy się tylko zapis.

    @cached_property
    def _tokeny_pbn(self) -> dict:
        """``{uczelnia_id: PBNTokenUzytkownika}`` — jedno zapytanie na
        instancję konta (context processor sprawdza token przy każdym
        żądaniu)."""
        if self.pk is None:
            return {}
        return {t.uczelnia_id: t for t in self.tokeny_pbn.all()}

    def refresh_from_db(self, *args, **kwargs):
        super().refresh_from_db(*args, **kwargs)
        self.odswiez_tokeny_pbn()

    def odswiez_tokeny_pbn(self):
        """Zapomina tokeny wczytane na tej instancji (po zapisie z innego
        miejsca, np. z innej instancji tego samego konta)."""
        self.__dict__.pop("_tokeny_pbn", None)

    def _wiersz_tokenu_pbn(self, uczelnia):
        if uczelnia is None:
            return None
        return self._tokeny_pbn.get(getattr(uczelnia, "pk", uczelnia))

    def pbn_token_dla(self, uczelnia) -> str:
        """Token PBN tego konta dla aplikacji PBN danej uczelni albo ``""``.

        Token, którego nie da się odszyfrować, wraca jako pusta
        ``NieodszyfrowanaWartosc`` — też fałszywy logicznie."""
        wiersz = self._wiersz_tokenu_pbn(uczelnia)
        return wiersz.token if wiersz is not None else ""

    def pbn_token_updated_dla(self, uczelnia):
        wiersz = self._wiersz_tokenu_pbn(uczelnia)
        return wiersz.updated if wiersz is not None else None

    def pbn_token_possibly_valid(self, uczelnia) -> bool:
        """Heurystyka „chyba zalogowany do PBN dla tej uczelni”: token jest
        i nie jest starszy niż ``PBN_TOKEN_HOURS_GRACE_TIME`` godzin."""
        token = self.pbn_token_dla(uczelnia)
        updated = self.pbn_token_updated_dla(uczelnia)
        if not token or updated is None:
            return False

        delta = timezone.now() - updated
        if delta > timedelta(hours=settings.PBN_TOKEN_HOURS_GRACE_TIME):
            return False

        return True

    def zapisz_pbn_token(self, uczelnia, token, updated=TERAZ):
        """Zapisuje (albo nadpisuje) token tego konta dla danej uczelni.

        Tokenów innych uczelni nie rusza. ``updated`` domyślnie „teraz”
        (logowanie do PBN); przeniesienie tokenu podaje datę oryginału,
        a jawne ``None`` znaczy „data nieznana” — tokenu nie odmładzamy."""
        if uczelnia is None or getattr(uczelnia, "pk", uczelnia) is None:
            raise ValueError(
                "Token PBN zapisuje się dla konkretnej uczelni — brak uczelni."
            )
        if self.pk is None:
            raise ValueError("Token PBN zapisuje się dla zapisanego konta.")
        wiersz, _ = PBNTokenUzytkownika.objects.update_or_create(
            user=self,
            uczelnia_id=getattr(uczelnia, "pk", uczelnia),
            defaults={
                "token": token,
                "updated": timezone.now() if updated is TERAZ else updated,
            },
        )
        self.odswiez_tokeny_pbn()
        return wiersz

    def usun_pbn_token(self, uczelnia):
        PBNTokenUzytkownika.objects.filter(
            user=self, uczelnia_id=getattr(uczelnia, "pk", uczelnia)
        ).delete()
        self.odswiez_tokeny_pbn()

    def ma_jakikolwiek_token_pbn(self) -> bool:
        """Czy konto ma jakikolwiek token PBN, dla dowolnej uczelni. Liczy
        się istnienie wiersza, nie to, czy token da się odszyfrować."""
        if self.pk is None:
            return False
        return self.tokeny_pbn.exists()

    class Meta:
        app_label = "bpp"
        verbose_name = "użytkownik"
        verbose_name_plural = "użytkownicy"

    objects = BppUserManager()

    @cached_property
    def cached_groups(self):
        return self.groups.all()

    def clean(self):
        if self.pk is not None:
            if self.przedstawiaj_w_pbn_jako_id == self.pk:
                from django.forms import ValidationError

                raise ValidationError(
                    {
                        "przedstawiaj_w_pbn_jako": "Nie ma potrzeby ustawiać tego pola jako linku do samego siebie. "
                    }
                )

    def delegacja_pbn_na_superuzytkownika(self):
        """Czy konto (nie-superużytkownik) ma ustawione „Przedstawiaj w PBN
        jako” na konto superużytkownika. Taka delegacja pozwalałaby wysyłać
        i pobierać z PBN tokenem superużytkownika — ``get_pbn_user`` ją
        pomija, a komenda ``delegacje_pbn_na_superuzytkownika`` raportuje
        i czyści.

        Wyjątek: nieaktywne konto techniczne operacji systemowych
        (``pbn_export_queue.operacje.NAZWA_KONTA_TECHNICZNEGO``) — nikt się
        na nie nie loguje, a podpięcie go pod konto z tokenem to
        udokumentowany sposób konfiguracji."""
        if not self.przedstawiaj_w_pbn_jako_id or self.is_superuser:
            return False
        if not self.przedstawiaj_w_pbn_jako.is_superuser:
            return False
        from pbn_export_queue.operacje import NAZWA_KONTA_TECHNICZNEGO

        return not (self.username == NAZWA_KONTA_TECHNICZNEGO and not self.is_active)

    def get_pbn_user(self):
        if self.przedstawiaj_w_pbn_jako_id:
            if self.delegacja_pbn_na_superuzytkownika():
                logger.warning(
                    "Pomijam „Przedstawiaj w PBN jako” konta %s (pk=%s): "
                    "wskazuje superużytkownika %s (pk=%s), a konto nie jest "
                    "superużytkownikiem — używam własnego tokenu konta.",
                    self.username,
                    self.pk,
                    self.przedstawiaj_w_pbn_jako.username,
                    self.przedstawiaj_w_pbn_jako_id,
                )
                return self
            return self.przedstawiaj_w_pbn_jako
        return self


class PBNTokenUzytkownika(models.Model):
    """Token PBN konta w ramach aplikacji PBN jednej uczelni.

    W instalacji wielouczelnianej każda uczelnia ma własną aplikację PBN,
    a PBN unieważnia (dla danej aplikacji) tylko token wydany przez nią —
    dlatego token trzymamy osobno dla każdej uczelni. Wartości nie
    wersjonujemy (django-reversion) i nie pokazujemy w adminie."""

    user = models.ForeignKey(
        "bpp.BppUser",
        on_delete=models.CASCADE,
        related_name="tokeny_pbn",
        verbose_name="użytkownik",
    )
    uczelnia = models.ForeignKey(
        "bpp.Uczelnia",
        on_delete=models.CASCADE,
        related_name="tokeny_pbn_uzytkownikow",
    )
    token = EncryptedTextField(max_length=128, default="", blank=True)
    updated = models.DateTimeField(
        "ustawiony", null=True, blank=True, help_text="Kiedy zapisano token."
    )

    class Meta:
        app_label = "bpp"
        verbose_name = "token PBN użytkownika"
        verbose_name_plural = "tokeny PBN użytkowników"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "uczelnia"], name="bpp_pbntoken_user_uczelnia_uniq"
            )
        ]

    def __str__(self):
        return f"Token PBN {self.user} dla {self.uczelnia}"


# Uzupełnianie pól użytkownika na bazie LDAP:


def uzupelnij_konto_z_ldap(user, ldap_user):
    """Uzupełnij konto BPP danymi z katalogu LDAP (przy każdym logowaniu).

    ``is_active`` ustawiamy wyłącznie dla konta zakładanego właśnie teraz.
    Konto istniejące zachowuje stan nadany w BPP — konto wyłączone przez
    administratora pozostaje wyłączone, a formularz logowania odrzuca je
    (``AuthenticationForm.confirm_login_allowed``)."""

    AUTH_LDAP_USER_ATTR_MAP = {
        "first_name": ("givenName", "BrakImieniaWActiveDirectory"),
        "last_name": ("sn", "BrakNazwiskaWActiveDirectory"),
        "email": ("mail", PUSTY_ADRES_EMAIL),
    }

    for attr, value in AUTH_LDAP_USER_ATTR_MAP.items():
        ldap_attr, default = value
        ldap_value = ldap_user.attrs.get(ldap_attr, value)

        if isinstance(ldap_value, Iterable):
            ldap_value = " ".join([str(x) for x in ldap_value])
        setattr(user, attr, ldap_value)

    if user.pk is None:
        user.is_active = True

    # Zresetuj uprawnienia superużytkownika i 'w zespole' dla użytkowników
    # autoryzujących się po LDAP:
    user.is_superuser = False
    user.is_staff = False


if getattr(settings, "AUTH_LDAP_SERVER_URI", None):
    from django_auth_ldap.backend import populate_user

    @receiver(populate_user)
    def populate_bppuser(user, ldap_user, **kwargs):
        # Populate the Django user from the LDAP directory.
        uzupelnij_konto_z_ldap(user, ldap_user)
