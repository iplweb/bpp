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

from bpp.const import PUSTY_ADRES_EMAIL
from bpp.fields import EncryptedTextField
from bpp.models import ModelZAdnotacjami

logger = logging.getLogger(__name__)


class BppUserManager(UserManager):
    model = "bpp.BppUser"


class ZwijanieAutorow(models.IntegerChoices):
    """Preferencja użytkownika co do zwijania długich list autorów na stronie
    rekordu. ``DOMYSLNE`` dziedziczy ustawienie oglądanej uczelni."""

    DOMYSLNE = 0, "Jak ustawienie uczelni"
    ZAWSZE = 1, "Zawsze zwijaj"
    NIGDY = 2, "Nigdy nie zwijaj"


class BppUser(AbstractUser, ModelZAdnotacjami):
    active_charmap_tab = models.IntegerField(default=0)

    per_page = models.IntegerField(
        "Ilość wyświetlanych rekordów na stronie", default=20
    )

    zwijaj_dlugie_listy_autorow = models.IntegerField(
        "Zwijanie długich list autorów",
        choices=ZwijanieAutorow.choices,
        default=ZwijanieAutorow.DOMYSLNE,
        help_text="Czy na stronie rekordu zwijać listy autorów dłuższe niż 25 "
        "nazwisk (widoczni pierwsi autorzy oraz autorzy z Twojej uczelni; "
        "resztę rozwijasz przyciskiem). „Jak ustawienie uczelni” stosuje "
        "domyślne ustawienie Twojej uczelni.",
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

    pbn_token = EncryptedTextField(max_length=128, default="", blank=True)
    pbn_token_updated = models.DateTimeField(null=True, blank=True)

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

    def pbn_token_possibly_valid(self):
        if (
            self.pbn_token is None
            or not self.pbn_token
            or self.pbn_token_updated is None
        ):
            return False

        delta = timezone.now() - self.pbn_token_updated
        if delta > timedelta(hours=settings.PBN_TOKEN_HOURS_GRACE_TIME):
            return False

        return True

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
