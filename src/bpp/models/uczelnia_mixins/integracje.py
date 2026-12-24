"""Uczelnia: integracje — Scopus, WoS, ORCID, PBN, DSpace, REST API, MCP, CERIF.

``metoda_do_roku_formularze`` i ``pokazuj_ukryty_jezyk_po_uzyciu`` leżą tu
wyłącznie po to, żeby zachować kolejność pól (patrz ``__init__.py``).
"""

from typing import TYPE_CHECKING

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import models
from django.db.models import SET_NULL
from model_utils import Choices

from bpp import const
from bpp.fields import EncryptedTextField
from bpp.util.ror import waliduj as waliduj_ror
from bpp.util.ssrf import (
    waliduj_adres_ip_polaczenia_bezposredniego,
    waliduj_url_integracji_offline,
)
from pbn_api.exceptions import WillNotExportError

if TYPE_CHECKING:
    import pbn_api  # noqa


class GrupaApiV1(models.TextChoices):
    """Grupy endpointów ``/api/v1/`` — po jednej na przełącznik na ``Uczelnia``.

    Wartość enuma jest jednocześnie sufiksem nazwy pola: ``api_v1_<value>``.
    Kontrakt pilnuje ``test_kazda_grupa_ma_pole_na_uczelni`` — bez niego
    literówka wyszłaby dopiero na produkcji, przy pierwszym żądaniu do danej
    grupy.
    """

    DANE_BIBLIOGRAFICZNE = "dane_bibliograficzne", "dane bibliograficzne"
    WYSZUKIWANIE = "wyszukiwanie", "wyszukiwanie"
    KAFELKI = "kafelki", "kafelki do osadzania"
    NARZEDZIA_REDAKTORSKIE = "narzedzia_redaktorskie", "narzędzia redaktorskie"
    REDAKCJA = "redakcja", "redagowanie rekordów (zapis)"


class UczelniaIntegracjeMixin(models.Model):
    """Konfiguracja usług zewnętrznych i API oraz tworzenie ich klientów."""

    import_scopus_wlaczony = models.BooleanField(
        "Uczelnia ma licencję pozwalającą na import z pliku Scopus",
        default=False,
        help_text="Włącza import CiteScore z pliku Scopus (operacje → import "
        "punktacji źródeł). Zaznacz dopiero po sprawdzeniu, że umowa uczelni "
        "z Elsevier pozwala te wartości pobierać, przechowywać w BPP "
        "i publikować. Ręczne wpisywanie CiteScore przy źródle działa "
        "niezależnie od tego ustawienia.",
    )

    clarivate_username = models.CharField(
        verbose_name="Nazwa użytkownika", blank=True, default="", max_length=50
    )

    clarivate_password = EncryptedTextField(
        verbose_name="Hasło", blank=True, default="", max_length=50
    )

    orcid_client_id = models.CharField(
        "ORCID Client ID", max_length=128, blank=True, default=""
    )
    orcid_client_secret = EncryptedTextField(
        "ORCID Client Secret", max_length=128, blank=True, default=""
    )
    orcid_sandbox = models.BooleanField(
        "Używaj ORCID Sandbox",
        default=True,
        help_text="Sandbox do testów (sandbox.orcid.org)."
        " Odznacz dla produkcji (orcid.org).",
    )
    wymagaj_potwierdzenia_powiazania_z_autorem = models.BooleanField(
        "Wymagaj potwierdzenia powiązania konta z autorem",
        default=False,
        help_text="Gdy zaznaczone, konto dopasowane do autora automatycznie "
        "(po adresie e-mail albo imieniu i nazwisku) może edytować stronę "
        "autora, pobierać oryginał jego zdjęcia i oglądać jego metryki "
        "dopiero wtedy, gdy administrator kont potwierdzi powiązanie (pole "
        "„Powiązanie z autorem potwierdzone” w formularzu konta). Gdy "
        "odznaczone, wystarcza powiązanie dobrane automatycznie. Wgląd "
        "kierownika jednostki w „Metryki jednostek” zawsze wymaga "
        "potwierdzonego powiązania.",
    )
    orcid_tylko_dla_pracownikow = models.BooleanField(
        "ORCID tylko dla pracowników",
        default=False,
        help_text="Gdy zaznaczone, logowanie przez ORCID będzie dostępne"
        " wyłącznie dla użytkowników z uprawnieniem 'w zespole'"
        " (is_staff) lub superużytkowników.",
    )

    DO_ROKU = Choices(
        (
            const.DO_STYCZNIA_POPRZEDNI_POTEM_OBECNY,
            "do stycznia poprzedni, potem obecny",
        ),
        (const.NAJWIEKSZY_REKORD, "najwiekszy rok rekordu w bazie"),
    )

    metoda_do_roku_formularze = models.CharField(
        "Data w polu 'do roku' w formularzach",
        choices=DO_ROKU,
        default=const.DO_STYCZNIA_POPRZEDNI_POTEM_OBECNY,
        max_length=30,
        help_text="Decyduje o sposobie wyświetlania maksymalnej daty 'Do roku' w formularzach. ",
    )

    pbn_integracja = models.BooleanField(
        default=False,
        verbose_name="Czy używać integracji z PBN?",
        help_text="Wymaga prawidłowo wypełnionych pól 'Adres API w PBN', 'Nazwa aplikacji w PBN', "
        "'Token aplikacji w PBN' oraz łączności między serwerem BPP a serwerem PBN. ",
    )

    pokazuj_ukryty_jezyk_po_uzyciu = models.BooleanField(
        default=True,
        verbose_name="Ustawiaj status „widoczny” językom ukrytym, gdy tworzony "
        "jest rekord z nimi",
        help_text="Dotyczy rekordów dodawanych importerem publikacji i formularzem "
        "wypełnianym danymi z CrossRef, gdy źródło podaje język ukryty na listach "
        "wyboru. Włączone: zapisanie rekordu w tym języku z powrotem pokazuje "
        "go na listach. Wyłączone: rekord dostaje ten język, ale język "
        "pozostaje ukryty.",
    )

    pbn_aktualizuj_na_biezaco = models.BooleanField(
        default=False,
        verbose_name="Włącz opcjonalną aktualizację przy edycji",
        help_text="""Aktualizuj rekordy w PBN przy zapisie rekordu, gdy redaktor kliknie odpowiedni przycisk.
        Wybranie tej opcji spowoduje, ze na podstronach modułu redagowania dla wydawnictw pojawią się
        przyciski 'Zapisz i wyślij do PBN'. """,
    )

    pbn_wysylaj_bez_oswiadczen = models.BooleanField(
        default=False,
        verbose_name="Wysyłaj prace bez oświadczeń",
        help_text="Umożliwiaj wysyłanie prac bez oświadczeń do PBN. Domyślnie wyłączone.",
    )

    pbn_wysylaj_bez_identyfikatora_autora = models.BooleanField(
        default=False,
        verbose_name="Wysyłaj prace, gdy autor nie ma identyfikatora w PBN",
        help_text="Domyślnie wyłączone: praca, w której autor z przypiętą "
        "dyscypliną nie ma ani odpowiednika w PBN, ani ORCID, nie jest "
        "wysyłana do PBN, dopóki ktoś nie uzupełni danych autora. Po "
        "włączeniu taka praca jest wysyłana, ale BEZ oświadczenia tego "
        "autora — przy wysyłce pojawia się ostrzeżenie z liczbą oświadczeń, "
        "które trafią do PBN, i listą pominiętych autorów.",
    )

    pbn_api_root = models.URLField(
        "Adres API w PBN", default="https://pbn-micro-alpha.opi.org.pl"
    )
    pbn_app_name = models.CharField(
        "Nazwa aplikacji w PBN", blank=True, default="", max_length=128
    )
    pbn_app_token = EncryptedTextField(
        "Token aplikacji w PBN", blank=True, default="", max_length=128
    )
    kreator_czeka_na_pbn = models.BooleanField(
        "Kreator pierwszego uruchomienia czeka na odpowiedź o PBN",
        default=False,
        editable=False,
        help_text="Ustawiane przez kreator po utworzeniu uczelni, kasowane po "
        "odpowiedzi na pytanie o integrację z PBN (zapis albo pominięcie). "
        "Uczelnie spoza kreatora mają tu zawsze False.",
    )
    dspace_aktywny = models.BooleanField(
        "Włącz eksport do DSpace",
        default=False,
        help_text="Gdy włączone, rekordy afiliowane do tej uczelni można "
        "wysyłać do jej instalacji DSpace.",
    )
    dspace_api_endpoint = models.URLField(
        "Adres API DSpace",
        blank=True,
        default="",
        help_text="np. https://repozytorium.uczelnia.pl/server/api",
    )
    dspace_api_username = models.CharField(
        "Użytkownik API DSpace", max_length=255, blank=True, default=""
    )
    dspace_api_password = EncryptedTextField("Hasło API DSpace", blank=True, default="")
    dspace_domyslny_jezyk_dc = models.CharField(
        "Domyślny język dc.language.iso",
        max_length=8,
        blank=True,
        default="pl",
    )
    dspace_authority_autorow = models.BooleanField(
        "Wysyłaj identyfikatory autorów (authority)",
        default=False,
        help_text="Gdy zaznaczone, każdy autor w eksporcie do DSpace dostaje "
        "w polu authority swój identyfikator z BPP, a jeśli ma ORCID — także "
        "ORCID (bpp:123|orcid:0000-0000-0000-000X). Dzięki temu repozytorium "
        "może linkować do strony autora w BPP. Zaznacz dopiero wtedy, gdy "
        "pole autora (dc.contributor.author) jest w DSpace kontrolowane "
        "słownikiem (authority-controlled) — inaczej DSpace odrzuci zapis.",
    )
    dspace_uzywa_handle = models.BooleanField(
        "Repozytorium używa handle",
        default=True,
        help_text="Odznacz, gdy repozytorium DSpace nie korzysta z handle "
        "(np. ma zaślepkowy prefiks 123456789 i nie jest zarejestrowane "
        "w Handle.net). BPP nie zapisuje wtedy handle rekordów i nie pokazuje "
        "go; link do pracy w repozytorium prowadzi przez UUID rekordu "
        "(adres repozytorium/items/(uuid)). Wpisany wcześniej handle jest "
        "pomijany.",
    )
    dspace_adres_ip = models.GenericIPAddressField(
        "Adres IP serwera repozytorium (połączenie bezpośrednie)",
        blank=True,
        null=True,
        default=None,
        help_text="Zwykle zostaw puste. Wypełnij tylko wtedy, gdy serwer BPP "
        "nie może połączyć się z repozytorium pod jego nazwą — np. nazwa "
        "repozytorium wskazuje na adres publiczny, a oba serwery stoją w tej "
        "samej sieci wewnętrznej bez możliwości wyjścia na ten adres. BPP "
        "łączy się wtedy z serwerem repozytorium bezpośrednio pod tym adresem "
        "IP (np. 172.16.1.10), nadal przedstawiając się nazwą hosta z adresu "
        "API DSpace i sprawdzając certyfikat TLS wystawiony na tę nazwę. "
        "Dotyczy wyłącznie połączeń z hostem z adresu API DSpace; linki "
        "do repozytorium pokazywane na stronach prac pozostają bez zmian. "
        "Adresy prywatne są dozwolone; lokalne (127.0.0.1, ::1) "
        "i link-local (169.254.x.x) — nie.",
    )
    dspace_link_przez_hdl = models.BooleanField(
        "Linki do repozytorium przez hdl.handle.net",
        default=False,
        help_text="Gdy zaznaczone, link „Repozytorium DSpace” na stronie pracy "
        "prowadzi przez globalny resolver https://hdl.handle.net/(handle). "
        "Zaznacz tylko wtedy, gdy prefiks handle repozytorium jest "
        "zarejestrowany i serwer handle repozytorium jest osiągalny z "
        "internetu. Gdy odznaczone, link prowadzi przez adres repozytorium "
        "(adres repozytorium/handle/(handle)) — to działa zawsze. Bez "
        "znaczenia, gdy repozytorium nie używa handle.",
    )

    ror_id = models.CharField(
        "Identyfikator ROR",
        max_length=64,
        blank=True,
        default="",
        validators=[waliduj_ror],
        help_text="Identyfikator w Research Organization Registry (ROR), np. https://ror.org/016f61126 — ma wbudowaną sumę kontrolną, więc literówka zostanie odrzucona. Używany w eksporcie "
        "CERIF/OpenAIRE jako identyfikator zewnętrzny instytucji; gdy pusty, "
        "nie zostanie wyeksportowany.",
    )

    api_v1_wlaczone = models.BooleanField(
        "Włącz REST API (/api/v1/)",
        default=True,
        help_text="Gdy odznaczone, publiczne REST API tej uczelni "
        "(/api/v1/) przestaje odpowiadać. NIE dotyczy kafelków do "
        "osadzania — te mają własny przełącznik niżej i działają "
        "niezależnie, żeby wyłączenie API nie psuło widgetów wklejonych "
        "na stronach WWW jednostek.",
    )

    api_v1_tylko_zalogowani = models.BooleanField(
        "REST API tylko dla zalogowanych",
        default=False,
        help_text="Gdy zaznaczone, niezalogowany klient dostaje 401 zamiast "
        "danych. Nie dotyczy kafelków do osadzania — te z założenia wiszą "
        "na publicznych stronach.",
    )

    api_v1_dane_bibliograficzne = models.BooleanField(
        "Udostępniaj dane bibliograficzne",
        default=True,
        help_text="Słowniki, struktura uczelni, autorzy, rekordy publikacji, "
        "źródła i wydawcy.",
    )

    api_v1_wyszukiwanie = models.BooleanField(
        "Udostępniaj wyszukiwanie",
        default=True,
        help_text="Endpoint /api/v1/szukaj/ — pełnotekstowe wyszukiwanie po "
        "wszystkich publikacjach. Kosztowny, objęty osobnym limitem zapytań.",
    )

    api_v1_kafelki = models.BooleanField(
        "Udostępniaj kafelki do osadzania",
        default=True,
        help_text="Endpointy /api/v1/recent_author_publications/ i "
        "/api/v1/recent_unit_publications/, z których korzysta widget "
        "bpp-publikacje.js. UWAGA: odznaczenie zgasi listy publikacji "
        "wklejone na stronach WWW jednostek i wydziałów.",
    )

    api_v1_narzedzia_redaktorskie = models.BooleanField(
        "Udostępniaj narzędzia redaktorskie",
        default=True,
        help_text="Zapytania DjangoQL (/api/v1/zapytanie/) i raport slotów "
        "uczelni. Wymagają konta redaktora także wtedy, gdy to pole jest "
        "zaznaczone — decyduje ono wyłącznie o tym, czy endpointy w ogóle "
        "istnieją.",
    )

    api_v1_redakcja = models.BooleanField(
        "Pozwól redagować rekordy przez API i asystentów AI (zapis)",
        default=False,
        help_text="Endpointy /api/v1/redakcja/: tworzenie i poprawianie "
        "wydawnictw ciągłych i zwartych, dołączanie plików, historia i "
        "przywracanie wersji — także przez asystenta AI (MCP). Zapisywać "
        "mogą tylko osoby z grupy „wprowadzanie danych” (i superużytkownicy), "
        "a aplikacja OAuth musi dostać od nich zgodę na zapis. Każda zmiana "
        "trafia do historii rekordu i da się ją cofnąć.",
    )

    mcp_wlaczone = models.BooleanField(
        "Włącz serwer MCP dla asystentów AI (/mcp)",
        default=True,
        help_text="Gdy odznaczone, asystenci AI nie połączą się z bibliografią "
        "tej uczelni: adresy /mcp i /mcp/auth odpowiadają 404, a strona /mcp/ "
        "informuje o wyłączeniu. NIE wyłącza REST API ani logowania OAuth "
        "(/o/) — korzystają z nich także inne integracje. Serwer MCP pobiera "
        "dane przez REST API, więc przy wyłączonym API jego narzędzia i tak "
        "nie zwrócą danych.",
    )

    eksport_cerif_wlaczony = models.BooleanField(
        "Włącz eksport CERIF/OpenAIRE",
        default=True,
        help_text="Gdy odznaczone, endpoint OAI-PMH z danymi w formacie "
        "CERIF-XML (OpenAIRE CRIS Guidelines) przestaje odpowiadać dla tej "
        "uczelni.",
    )
    eksport_cerif_osoby = models.BooleanField(
        "Eksportuj dane osób do CERIF/OpenAIRE",
        default=True,
        help_text="Gdy odznaczone, zestaw „openaire_cris_persons” pozostaje "
        "pusty, a autorzy pojawiają się wyłącznie jako encje osadzone "
        "w opisie publikacji: samo imię i nazwisko, bez własnych rekordów, "
        "bez ORCID-ów, bez afiliacji i bez historii zatrudnienia. Zestaw "
        "musi istnieć nawet pusty — wymagają tego wytyczne OpenAIRE.",
    )
    eksport_cerif_kwoty = models.BooleanField(
        verbose_name="Eksport CERIF: kwoty finansowania",
        default=False,
        help_text="Czy w eksporcie CERIF-XML wystawiać kwoty finansowania "
        "projektów. Domyślnie wyłączone — kwoty zostają w bazie "
        "do użytku wewnętrznego.",
    )
    pbn_kasuj_dyscypliny_selektywnie = models.BooleanField(
        "Kasuj oświadczenia selektywnie (per osoba)",
        default=True,
        help_text=(
            "Gdy zaznaczone: przy wysyłce pracy do PBN usuwane są tylko te "
            "oświadczenia, które w BPP zmieniły się albo zniknęły, a "
            "wysyłane tylko brakujące. Oświadczenia bez zmian zostają w PBN "
            "nietknięte (zachowują m.in. datę dodania). Gdy odznaczone: przy "
            "każdej wysyłce wszystkie oświadczenia pracy są w PBN usuwane i "
            "wysyłane od nowa."
        ),
    )
    pbn_api_nie_wysylaj_prac_bez_pk = models.BooleanField(
        "Nie wysyłaj do PBN prac z PK=0", default=False
    )

    pbn_api_afiliacja_zawsze_na_uczelnie = models.BooleanField(
        "Wysyłaj zawsze PBN UID uczelni jako afiliację",
        default=True,
        help_text="Jeżeli praca jest w jednostce z wypełnionym PBN UID bądź w jednostce "
        "innej-niż-obca, zatrudniającej-pracowników, to zaznaczenie tej opcji spowoduje, ze  zamiast PBN "
        "UID tej jednostki zostanie użyty PBN UID uczelni, co efektywnie "
        "spowoduje, że afiliacje w PBN będą na uczelnię, nie zaś na konkretną jednostkę. ",
    )

    pbn_api_user = models.ForeignKey(
        "bpp.BppUser",
        on_delete=SET_NULL,
        verbose_name="Użytkownik BPP dla PBN API",
        help_text="Użytkownik po stronie BPP który bedzie odpowiedzialny za operacje "
        "przeprowadzane w tle przez procesy działające na serwerze i pobierające dane z PBN np w nocy. Jeżeli ten "
        "użytkownik dokona autoryzacji w PBN za pomocą przeglądarki, to możliwe będzie również aktualizowanie "
        "(wgrywanie) rekordów przez niego na serwer PBN. ",
        blank=True,
        null=True,
    )

    class Meta:
        abstract = True

    #: Pola-adresy usług zewnętrznych, walidowane przy zmianie wartości.
    POLA_ADRESOW_INTEGRACJI = ("pbn_api_root", "dspace_api_endpoint")

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        # Wartości adresów z bazy — do wykrycia zmiany w clean() bez
        # dodatkowego zapytania.
        instance._zapisane_adresy_integracji = {
            pole: instance.__dict__[pole]
            for pole in cls.POLA_ADRESOW_INTEGRACJI
            if pole in instance.__dict__
        }
        return instance

    def _waliduj_dspace_adres_ip(self):
        if not self.dspace_adres_ip:
            return
        if not (self.dspace_api_endpoint or "").strip():
            raise ValidationError(
                {
                    "dspace_adres_ip": "Adres IP serwera repozytorium ma "
                    "sens tylko razem z adresem API DSpace — wpisz adres API "
                    "albo wyczyść to pole."
                }
            )
        try:
            waliduj_adres_ip_polaczenia_bezposredniego(self.dspace_adres_ip)
        except ValidationError as e:
            raise ValidationError({"dspace_adres_ip": e.messages}) from None

    def _waliduj_adresy_integracji(self):
        """Walidacja (bez DNS) adresów integracji — tylko pól zmienionych
        względem bazy, żeby istniejąca konfiguracja nie blokowała zapisu
        innych pól. Rozwiązanie nazwy hosta robi formularz admina."""
        zapisane = getattr(self, "_zapisane_adresy_integracji", {})
        bledy = {}
        for pole in self.POLA_ADRESOW_INTEGRACJI:
            wartosc = getattr(self, pole)
            if not wartosc or zapisane.get(pole) == wartosc:
                continue
            try:
                waliduj_url_integracji_offline(wartosc)
            except ValidationError as e:
                bledy[pole] = e.messages
        if bledy:
            raise ValidationError(bledy)

    #: Pola wskazujące aplikację PBN uczelni. Token użytkownika PBN wydaje
    #: w ramach konkretnej aplikacji — po zmianie aplikacji stare tokeny
    #: użytkowników tej uczelni do niczego się nie nadają.
    POLA_APLIKACJI_PBN = ("pbn_app_name", "pbn_api_root")

    @staticmethod
    def _aplikacja_pbn_do_porownania(nazwa, adres):
        # Końcowy „/” w adresie API nie zmienia aplikacji PBN.
        return (nazwa or "", (adres or "").rstrip("/"))

    def _zmieniono_aplikacje_pbn(self, update_fields=None) -> bool:
        if self.pk is None:
            return False
        if update_fields is not None and not set(update_fields) & set(
            self.POLA_APLIKACJI_PBN
        ):
            # Zapis częściowy, który aplikacji PBN nie dotyka — nawet jeśli
            # instancja w pamięci ma nieaktualną konfigurację, baza jej nie
            # zmieni, więc tokenów nie ruszamy.
            return False
        poprzednie = (
            type(self)
            ._base_manager.filter(pk=self.pk)
            .values_list(*self.POLA_APLIKACJI_PBN)
            .first()
        )
        if poprzednie is None:
            return False
        biezace = tuple(getattr(self, pole) for pole in self.POLA_APLIKACJI_PBN)
        return self._aplikacja_pbn_do_porownania(
            *poprzednie
        ) != self._aplikacja_pbn_do_porownania(*biezace)

    def wosclient(self):
        """
        :rtype: bpp.util.wos_amr.BezpiecznyWoSClient
        """
        if not self.clarivate_username:
            raise ImproperlyConfigured("Brak użytkownika API w konfiguracji serwera")

        if not self.clarivate_password:
            raise ImproperlyConfigured("Brak hasła do API w konfiguracji serwera")

        from bpp.util.wos_amr import BezpiecznyWoSClient

        return BezpiecznyWoSClient(self.clarivate_username, self.clarivate_password)

    def pbn_client(
        self, pbn_user_token=None, *, deadline=None, max_retries=None
    ) -> "pbn_api.client.BppPBNClient":
        """
        Zwraca klienta PBNu związanego z TĄ uczelnią (``BppPBNClient``).

        Klient zna ``self`` jako swoją ``uczelnia`` — orchestracja czyta z niej
        flagi zamiast zgadywać ``get_default()`` (kluczowe dla multi-hosted).

        ``deadline`` (sekundy, łącznie z ponowieniami) i ``max_retries`` (próby
        GET) — dla widoków WWW krótsze niż domyślne w pbn-client, zob.
        ``bpp.const.PBN_LIMIT_CZASU_W_WIDOKU``.
        """
        from django.conf import settings
        from pbn_client.conf import settings as pbn_defaults

        from pbn_api import client
        from pbn_api.reporting import bpp_reporter

        class UczelniaTransport(client.RequestsTransport):
            def authorize(self, base_url, app_id, token):
                if not pbn_user_token:
                    raise WillNotExportError(
                        "Najpierw wykonaj autoryzację w PBN API za pomocą menu dostępnego "
                        "na głównej stronie (PBN → autoryzuj PBN API)"
                    )
                self.access_token = pbn_user_token
                return True

        if not self.pbn_app_name:
            raise ImproperlyConfigured("Brak nazwy aplikacji dla API PBN")

        if not self.pbn_app_token:
            raise ImproperlyConfigured("Brak tokena aplikacji dla API PBN")

        transport = UczelniaTransport(
            self.pbn_app_name,
            self.pbn_app_token,
            self.pbn_api_root,
            pbn_user_token,
            timeout=getattr(
                settings,
                "PBN_CLIENT_HTTP_TIMEOUT",
                pbn_defaults.PBN_CLIENT_HTTP_TIMEOUT,
            ),
            reporter=bpp_reporter,
            deadline=deadline,
            max_retries=max_retries,
        )
        return client.BppPBNClient(transport, uczelnia=self)

    @property
    def orcid_base_url(self):
        if self.orcid_sandbox:
            return "https://sandbox.orcid.org"
        return "https://orcid.org"

    @property
    def orcid_api_url(self):
        if self.orcid_sandbox:
            return "https://pub.sandbox.orcid.org/v3.0"
        return "https://pub.orcid.org/v3.0"

    @property
    def orcid_enabled(self):
        return bool(self.orcid_client_id and self.orcid_client_secret)

    def api_v1_grupa_wlaczona(self, grupa: GrupaApiV1) -> bool:
        """Czy dana grupa endpointów ``/api/v1/`` jest włączona.

        Nazwa pola wyprowadzana z wartości enuma — jedno miejsce zamiast
        czterech gałęzi ``if``.
        """
        return getattr(self, f"api_v1_{grupa.value}")
