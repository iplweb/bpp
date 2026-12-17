import logging
import os
import re

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import SuspiciousOperation
from django.db import IntegrityError, transaction
from mozilla_django_oidc.auth import OIDCAuthenticationBackend

from oidc_integration.conf import DEFAULT_EMAIL_CLAIMS, DEFAULT_USERNAME_CLAIMS
from oidc_integration.models import OIDCIdentity

logger = logging.getLogger(__name__)

# „Zawiera domenę" = wygląda jak adres ``lokalna@domena.tld`` (z kropką w
# części domenowej). Świadomie minimalistyczne: to nie walidacja RFC, tylko
# odsianie loginów bez domeny (np. ``jkowalski``) od UPN-ów (``j@uczelnia.pl``).
_EMAIL_SHAPE_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Komunikaty odmowy pokazywane UŻYTKOWNIKOWI (Django ``messages`` przez
# ``BppOIDCBackend._fail``). Prostym językiem: co się stało i co zrobić —
# bez żargonu. Techniczny powód idzie osobno do logu.
_SSO_POMOC = "albo poproś administratora BPP o pomoc."
MSG_KONTO_ISTNIEJE = (
    "Konto z tym adresem e-mail już istnieje w BPP. Zaloguj się hasłem "
    "i połącz je z logowaniem instytucjonalnym w „Mój profil” → "
    f"„Połącz konto z SSO”, {_SSO_POMOC}"
)
MSG_EMAIL_NIEPOTWIERDZONY = (
    "Nie możemy założyć konta w BPP, bo adres e-mail przekazany przez "
    "logowanie instytucjonalne nie jest potwierdzony ani nie należy do "
    "zaufanej domeny uczelni. Poproś administratora BPP o pomoc."
)
MSG_BRAK_EMAILA = (
    "Logowanie instytucjonalne nie przekazało adresu e-mail, więc nie możemy "
    "zalogować Cię do BPP. Poproś administratora BPP o pomoc."
)
MSG_KONTO_NIEAKTYWNE = (
    "Twoje konto w BPP jest nieaktywne. Skontaktuj się z administratorem BPP."
)
MSG_LINK_NIEUDANY = (
    "Nie udało się połączyć konta z logowaniem instytucjonalnym. Spróbuj "
    "ponownie w „Mój profil” → „Połącz konto z SSO”, " + _SSO_POMOC
)
MSG_KONTO_MA_JUZ_SSO = (
    "To konto w BPP jest już połączone z innym kontem logowania "
    "instytucjonalnego. Jeśli to pomyłka, poproś administratora BPP o pomoc."
)
MSG_SSO_ZAJETE = (
    "To konto logowania instytucjonalnego jest już połączone z innym kontem "
    "w BPP. Poproś administratora BPP o pomoc."
)
MSG_BLAD_TECHNICZNY = (
    "Logowanie instytucjonalne nie powiodło się z przyczyn technicznych. "
    "Spróbuj ponownie za chwilę, a jeśli problem się powtarza, poproś "
    "administratora BPP o pomoc."
)


class OIDCBrakEmaila(SuspiciousOperation):
    """W claimach nie ma adresu e-mail (ani UPN-a z domeną) — odmowa."""


def _email_claim_keys():
    """Klucze claimów e-mail wg preferencji (settings → default mail-first).

    Default ``DEFAULT_EMAIL_CLAIMS`` (mail-first) ustala ``conf.py``; settings
    ``OIDC_EMAIL_CLAIMS`` (wpisywany z env w base.py) może to nadpisać.
    """
    return tuple(getattr(settings, "OIDC_EMAIL_CLAIMS", None) or DEFAULT_EMAIL_CLAIMS)


def _username_claim_keys():
    """Klucze claimów dla username wg preferencji (settings → default)."""
    return tuple(
        getattr(settings, "OIDC_USERNAME_CLAIMS", None) or DEFAULT_USERNAME_CLAIMS
    )


def _trusted_email_domains():
    """Domeny uznane za instytucjonalne (settings → pusta krotka).

    Pusta krotka = bramka wyłączona: żaden adres nie dostaje zaufania tą
    drogą i obowiązuje wyłącznie reguła historyczna (``email_verified``).
    """
    raw = getattr(settings, "OIDC_TRUSTED_EMAIL_DOMAINS", None) or ()
    return tuple(str(d).strip().lstrip("@").lower() for d in raw if str(d).strip())


def _first_claim(claims, keys):
    """Pierwsza niepusta wartość claimu z ``keys`` (albo ``None``)."""
    for key in keys:
        value = claims.get(key)
        if value:
            return value
    return None


def _redact_claim_value(value):
    """Zredagowana reprezentacja wartości claimu — BEZ danych osobowych.

    Diagnostyka realmu potrzebuje *kształtu* claimu (typ, długość, klucze
    zagnieżdżonych obiektów), a nie treści: wartości niosą PII (adresy
    e-mail, nazwy grup/ról, identyfikatory osoby). Dla ``dict`` pokazujemy
    same klucze (strukturalne, nie PII); dla ``list``/``str`` — typ i długość.
    """
    if isinstance(value, dict):
        return f"<dict keys={sorted(value.keys())}>"
    if isinstance(value, (list, tuple)):
        return f"<{type(value).__name__} len={len(value)}>"
    if isinstance(value, str):
        return f"<str len={len(value)}>"
    return f"<{type(value).__name__}>"


def _log_claims_debug(claims):
    """Zaloguj claimy z Keycloaka na poziomie DEBUG — domyślnie ZREDAGOWANE.

    Po fazie discovery nie zaśmiecamy stderr bannerem — podgląd claimów jest
    dostępny przez ``logging`` na DEBUG (diagnostyka realmu), ale domyślnie
    milczy. Guard ``isEnabledFor`` unika składania stringów, gdy DEBUG jest
    wyłączony.

    RODO/PII: domyślnie logujemy WYŁĄCZNIE nazwy claimów i zredagowany
    kształt wartości (``_redact_claim_value``) — bez adresów, grup ani
    identyfikatorów. Surowe wartości (``%r``) odblokowuje osobny, wyraźny
    opt-in ``DJANGO_BPP_OIDC_DEBUG_CLAIM_VALUES=1`` — tylko do krótkotrwałej
    diagnostyki, nigdy na stałe na produkcji.
    """
    if not logger.isEnabledFor(logging.DEBUG):
        return
    keys = sorted(claims.keys())
    logger.debug("OIDC: otrzymane claimy (%d): %s", len(keys), ", ".join(keys))

    dump_values = os.getenv("DJANGO_BPP_OIDC_DEBUG_CLAIM_VALUES") == "1"
    for key in keys:
        if dump_values:
            logger.debug("OIDC:   %s = %r", key, claims[key])
        else:
            logger.debug("OIDC:   %s = %s", key, _redact_claim_value(claims[key]))


class BppOIDCBackend(OIDCAuthenticationBackend):
    """Backend logowania OpenID Connect (Keycloak) dla BPP.

    Zachowanie: zakładaj konto KAŻDEMU zalogowanemu z realmu — zwykłe konto,
    **bez** ``is_staff``/``is_superuser``. Dopasowanie istniejących kont i
    tworzenie nowych odbywa się po e-mailu; ``username`` bierzemy z
    ``preferred_username``.

    ⚠️ „Konto każdemu" oznacza, że dowolna osoba z realmu uczelni (potencjalnie też
    studenci — patrz scope ``kierunek-oidc``) dostanie konto BPP. Bezpieczne o
    tyle, że bez ``is_staff`` nie ma dostępu do panelu/edycji.

    Normalizacja claimów: ``mozilla-django-oidc``
    (``verify_claims``/``filter_users_by_claims``/``create_user``) oczekuje
    ``email``, a realm wystawia adres pod różnymi kluczami. Ustalamy ``email``
    w jednym miejscu — ``get_userinfo`` — przez które przechodzą wszystkie te
    metody (``get_or_create_user`` woła je na wyniku ``get_userinfo``).
    Kolejność preferencji konfigurowalna (``OIDC_EMAIL_CLAIMS``, default
    mail-first: ``mail`` → ``email`` → ``e-mail`` → ``e_mail``), a w
    ostateczności ``preferred_username`` jeśli zawiera domenę. Brak adresu →
    ``SuspiciousOperation`` (login failure). Default mail-first, bo w realmach
    LDAP-owych ``email`` bywa adresem prywatnym, a instytucjonalny
    siedzi pod ``mail`` — instalacje z odwrotną konwencją przestawiają
    kolejność env-em ``DJANGO_BPP_OIDC_<SKROT>_EMAIL_CLAIMS``.

    Przypisanie uczelni: konto dostaje ``accessible_uczelnie`` (M2M z PR #189)
    z uczelnią o ``skrot`` == skrótowi z konfiguracji OIDC. Ten sam skrót
    (np. ``UCZELNIA``), który wybrał ``client_id``/``client_secret``, mapuje
    1:1 na ``Uczelnia.skrot`` — dzięki czemu docelowe „3 backendy = 3 uczelnie" same
    przypisują właściwą uczelnię, bez dodatkowej konfiguracji.

    ⚠️ GATE PRZED PRODUKCJĄ (TODO): obecnie konto powstaje KAŻDEMU ważnemu
    userowi realmu — to świadoma decyzja fazy discovery, NIE wolno z tym wejść
    na produkcję. Zanim deployment produkcyjny: dodać jawny gate (rola/grupa,
    claim pracownik/student, domena e-mail albo inna polityka instytucji) w
    ``verify_claims``. Którego claimu użyć dowiemy się dopiero z realnych
    kluczy — dlatego gate'u nie da się sensownie dodać wcześniej.

    Możliwe rozszerzenia (poza zakresem MVP):
      * gating po rolach/grupach (``realm_access.roles``) w ``verify_claims``
        (to jest TEN gate produkcyjny — „kogo nie wpuszczamy");
      * „komu nie tworzymy konta" → warunek w ``create_user``;
      * mapowanie ról Keycloaka na grupy/uprawnienia → ``update_user``;
      * powiązanie z istniejącym ``Autor`` przez claim ``person_id`` →
        ``filter_users_by_claims``.
    """

    def get_user(self, user_id):
        # mozilla-django-oidc nie sprawdza ``is_active``; jak ModelBackend
        # konto zablokowane w trakcie sesji przestaje być zalogowane.
        user = super().get_user(user_id)
        if user is not None and not user.is_active:
            return None
        return user

    @staticmethod
    def _resolve_email_with_source(claims):
        """Ustal adres e-mail z claimów oraz czy padł na fallback username.

        Kolejność z ``_email_claim_keys()`` (default mail-first:
        ``mail`` → ``email`` → ``e-mail`` → ``e_mail``; pierwszy niepusty
        wygrywa). Gdy żaden nie niesie wartości, spada na
        ``preferred_username`` — ale tylko jeśli ten wygląda jak adres
        (zawiera domenę, np. UPN ``99999@student.uczelnia.example.org``).

        Zwraca krotkę ``(email, from_fallback)``, gdzie ``from_fallback`` jest
        ``True``, gdy adres pochodzi z ``preferred_username`` (a nie z
        właściwego claimu e-mail) — taki adres NIGDY nie jest „zaufany"
        (``email_verified`` nie dotyczy loginu), więc anotacja trust go odsiewa.

        Gdy nie da się ustalić adresu (brak claimów e-mail, a
        ``preferred_username`` bez domeny), podnosi ``SuspiciousOperation``.
        To celowo — ``mozilla_django_oidc`` łapie ten wyjątek w
        ``authenticate`` (auth.py) i degraduje do *login failure* (zamiast
        500), a ``django.security`` loguje go na WARNING. Bez instytucjonalnego
        adresu nie chcemy zakładać/dopasowywać konta.
        """
        keys = _email_claim_keys()
        value = _first_claim(claims, keys)
        if value:
            return value, False

        username = claims.get("preferred_username") or ""
        if _EMAIL_SHAPE_RE.match(username):
            return username, True

        raise OIDCBrakEmaila(
            "OIDC: nie znaleziono adresu e-mail w claimach "
            f"({'/'.join(keys)}), a preferred_username={username!r} "
            "nie zawiera domeny — odrzucam logowanie."
        )

    @classmethod
    def _resolve_email(cls, claims):
        """Cienki wrapper (wsteczna zgodność) — sam adres, bez źródła."""
        return cls._resolve_email_with_source(claims)[0]

    @staticmethod
    def _domain_trusted(email):
        """Czy domena adresu jest na liście ``OIDC_TRUSTED_EMAIL_DOMAINS``.

        Dopasowanie DOKŁADNE (case-insensitive), bez wieloznaczników i bez
        obejmowania subdomen: ``student.uczelnia.example.org`` trzeba wypisać
        osobno, obok ``uczelnia.example.org``. Świadomie — lista domen jest jedyną bramką
        chroniącą wiązanie kont uprzywilejowanych, więc nie chcemy w niej
        reguł, które łatwo napisać szerzej, niż się zamierzało.
        """
        domains = _trusted_email_domains()
        if not domains:
            return False
        _, _, domain = (email or "").rpartition("@")
        return bool(domain) and domain.lower() in domains

    @classmethod
    def _normalized(cls, claims):
        """Zwróć claimy z kanonicznym ``email`` + anotacją zaufania i ``iss``.

        ``mozilla-django-oidc`` (``verify_claims``/``filter_users_by_claims``/
        ``create_user``) czyta wyłącznie ``email``; realm bywa wystawia adres
        pod ``mail``/``e-mail``/``e_mail`` albo wcale (wtedy fallback na
        ``preferred_username`` z domeną). Zwraca **kopię** claimów z:

        * ``email`` — kanoniczny adres (patrz ``_resolve_email_with_source``),
        * ``email_verified`` — znormalizowany bool z payloadu/userinfo,
        * ``_bpp_email_domain_trusted`` — adres pochodzi z właściwego claimu
          (nie z fallbacku ``preferred_username``), a jego domena jest na liście
          ``OIDC_TRUSTED_EMAIL_DOMAINS``. Zaufanie płynie wtedy z katalogu
          instytucji, nie z ``email_verified``,
        * ``_bpp_email_trusted`` — czy adresowi wolno ufać przy fail-closed.
          Prawda, gdy zachodzi zaufanie po domenie ALBO (reguła historyczna)
          ``email_verified is True`` ORAZ adres pochodzi z właściwego claimu
          ORAZ równa się poświadczonemu claimowi ``email``.

          Reguła historyczna sama w sobie jest niespełnialna w realmie, dla
          którego ustawiono mail-first (``a2124bf34``): wymaga równości adresu
          instytucjonalnego (``mail``) z prywatnym (``email``). Dlatego
          takie instalacje muszą wskazać domeny jawnie,
        * ``iss`` — issuer bez końcowego ``/`` (do dopasowania po ``(iss, sub)``).
        """
        email, from_fallback = cls._resolve_email_with_source(claims)
        verified = bool(claims.get("email_verified") is True)
        payload_email = (claims.get("email") or "").lower()
        domain_trusted = not from_fallback and cls._domain_trusted(email)
        trusted = domain_trusted or (
            verified and not from_fallback and email.lower() == payload_email
        )
        iss = (claims.get("iss") or "").rstrip("/")
        out = dict(claims)
        out["email"] = email
        out["email_verified"] = verified
        out["_bpp_email_domain_trusted"] = domain_trusted
        out["_bpp_email_trusted"] = trusted
        out["iss"] = iss
        return out

    def verify_token(self, token, **kwargs):
        """Waliduj podpis (bazowo) i dodatkowo issuer (``iss``) tokenu.

        Bazowy ``verify_token`` sprawdza podpis/nonce. Dokładamy twardą
        kontrolę ``iss`` względem ``OIDC_OP_ISSUER`` — token z innego realmu
        (nawet poprawnie podpisany przez ten sam serwer wielorealmowy) nie może
        zalogować do tej instancji. Bez skonfigurowanego issuera (instalacja
        bez OIDC) kontrola jest no-op.
        """
        payload = super().verify_token(token, **kwargs)
        expected = (getattr(settings, "OIDC_OP_ISSUER", "") or "").rstrip("/")
        got = (payload.get("iss") or "").rstrip("/")
        if expected and got != expected:
            raise SuspiciousOperation(f"OIDC: iss={got!r} != oczekiwany {expected!r}")

        # Walidacja audience: token wystawiony dla innego klienta (nawet z tego
        # samego IdP) nie może zalogować do naszej instancji. ``aud`` bywa
        # stringiem albo listą — akceptujemy oba; dopuszczamy też przypadek,
        # gdy ``aud`` wskazuje inny resource, ale ``azp`` (authorized party) to
        # nasz client_id. Bez skonfigurowanego client_id (instalacja bez OIDC)
        # kontrola jest no-op — analogicznie do ``iss``.
        client_id = getattr(settings, "OIDC_RP_CLIENT_ID", "") or ""
        if client_id:
            aud = payload.get("aud")
            auds = [aud] if isinstance(aud, str) else list(aud or [])
            azp = payload.get("azp")
            if client_id not in auds and azp != client_id:
                raise SuspiciousOperation(
                    f"OIDC: aud={aud!r}/azp={azp!r} nie zawiera client_id {client_id!r}"
                )
        return payload

    def get_userinfo(self, access_token, id_token, payload):
        # Jedyny chokepoint: znormalizuj claimy z userinfo, zanim trafią do
        # verify_claims / filter_users_by_claims / create_user.
        #
        # Kotwica na PODPISANYM id_token: userinfo endpoint zwraca odpowiedź,
        # która NIE jest podpisana (zwykły JSON po Bearerze), więc dla claimów
        # niosących tożsamość i decyzję o zaufaniu (``sub``, ``iss``,
        # ``email_verified``) autorytatywny jest ``payload`` (zdekodowany,
        # zweryfikowany id_token). userinfo służy tu tylko jako fallback, gdy
        # payload danego klucza nie niesie. ``email`` (i inne dane opisowe)
        # bierzemy z userinfo, z payloadem jako fallback.
        userinfo = super().get_userinfo(access_token, id_token, payload)
        merged = dict(userinfo)

        # OIDC Core §5.3.2: sub z userinfo MUSI zgadzać się z sub z id_token —
        # rozjazd to sygnał podstawionej odpowiedzi userinfo (token substitution).
        payload_sub = payload.get("sub")
        userinfo_sub = userinfo.get("sub")
        if payload_sub and userinfo_sub and userinfo_sub != payload_sub:
            self._fail(
                MSG_BLAD_TECHNICZNY,
                f"OIDC: userinfo sub={userinfo_sub!r} != id_token "
                f"sub={payload_sub!r} (OIDC Core §5.3.2)",
            )

        # Autorytatywne z podpisanego payloadu (userinfo tylko fallback).
        for key in ("sub", "iss", "email_verified"):
            if payload.get(key) is not None:
                merged[key] = payload.get(key)

        # E-mail: userinfo preferowane, payload jako fallback.
        if merged.get("email") is None and payload.get("email") is not None:
            merged["email"] = payload.get("email")

        try:
            return self._normalized(merged)
        except OIDCBrakEmaila as exc:
            self._fail(MSG_BRAK_EMAILA, str(exc))

    @staticmethod
    def _clear_link_session(session):
        session.pop("oidc_link_mode", None)
        session.pop("oidc_link_target", None)
        session.save()

    def get_or_create_user(self, access_token, id_token, payload):
        """W trybie link (sesja) zwiąż ``sub`` z zalogowanym kontem i zwróć je.

        Standardowy callback ``/oidc/callback/`` jest reużyty do linkowania:
        widok ``SSOLinkInitView`` po re-auth hasłem ustawia w sesji
        ``oidc_link_mode``/``oidc_link_target`` i kieruje na init OIDC. Po
        powrocie z IdP jesteśmy tutaj z aktywną sesją zalogowanego usera —
        wiążemy jego konto z ``(issuer, sub)`` z tokenu i **pomijamy** zwykły
        tor filter/create (a więc i fail-closed po e-mailu: własny adres
        kolidowałby z samym sobą). Poza trybem link — bez zmian (``super``).
        """
        session = getattr(getattr(self, "request", None), "session", None)
        if session is not None and session.get("oidc_link_mode"):
            # ``try/finally`` gwarantuje wyczyszczenie flag trybu link we
            # WSZYSTKICH gałęziach wyjścia — sukces, ``SuspiciousOperation``
            # (przez ``_fail``) czy nieoczekiwany wyjątek — żeby przerwany link
            # nie „przeciekł" na następne, zwykłe logowanie OIDC. ``_fail`` sam
            # dodaje komunikat (``messages``) przed rzuceniem, a ``finally``
            # jedynie usuwa flagi link (nie rusza komunikatu).
            try:
                user_info = self.get_userinfo(access_token, id_token, payload)
                target_pk = session.get("oidc_link_target")
                request_user = getattr(self.request, "user", None)
                if (
                    not target_pk
                    or request_user is None
                    or request_user.pk != target_pk
                ):
                    self._fail(MSG_LINK_NIEUDANY, "OIDC: cel linkowania niezgodny")
                issuer = user_info.get("iss") or ""
                sub = user_info.get("sub") or ""
                if not issuer or not sub:
                    self._fail(
                        MSG_LINK_NIEUDANY, "OIDC: brak (issuer, sub) do związania"
                    )
                try:
                    with transaction.atomic():
                        identity, created = OIDCIdentity.objects.get_or_create(
                            issuer=issuer,
                            sub=sub,
                            defaults={"user": request_user},
                        )
                except IntegrityError:
                    # (user, issuer) już zajęte innym sub — konto ma już
                    # tożsamość z tego realmu (jeden realm = jedno konto).
                    self._fail(
                        MSG_KONTO_MA_JUZ_SSO,
                        "OIDC: to konto ma już powiązaną tożsamość z tego realmu",
                    )
                if not created and identity.user_id != request_user.pk:
                    # Ta (issuer, sub) należy do innego konta — NIE przejmujemy.
                    self._fail(
                        MSG_SSO_ZAJETE,
                        "OIDC: ta tożsamość SSO jest już powiązana z innym kontem",
                    )
                return request_user
            finally:
                self._clear_link_session(session)
        return super().get_or_create_user(access_token, id_token, payload)

    def verify_claims(self, claims):
        _log_claims_debug(claims)
        return super().verify_claims(claims)

    def filter_users_by_claims(self, claims):
        """Dopasuj konto WYŁĄCZNIE po powiązanym ``(issuer, sub)``.

        Bazowa implementacja dopasowuje po e-mailu — co pozwala przejąć konto
        przez wpisanie cudzego adresu w realmie. Tu wiążemy tożsamość po
        niezmiennym ``sub`` w obrębie danego ``issuer``: brak wpisu
        ``OIDCIdentity`` → brak dopasowania (konto powstanie lub trzeba je
        świadomie połączyć). Brak ``sub``/``iss`` → pusty queryset.
        """
        sub = claims.get("sub")
        issuer = claims.get("iss")
        if not sub or not issuer:
            return self.UserModel.objects.none()
        # Defensywne ``is_active=True``: konto zdezaktywowane z powiązaną
        # tożsamością nie może się zalogować, niezależnie od gate'u callbacku
        # biblioteki (mozilla-django-oidc filtruje aktywnych osobno, ale nie
        # polegamy na tym — dopasowanie od razu je pomija).
        return self.UserModel.objects.filter(
            is_active=True,
            oidc_identities__issuer=issuer,
            oidc_identities__sub=sub,
        )

    def _assign_uczelnia(self, user):
        """Przypisz uczelnię docelową (``accessible_uczelnie``) wg skrótu OIDC.

        Idempotentne (``.add`` na M2M). Brak skrótu albo brak pasującej
        ``Uczelnia`` → konto bez przypisania (z logiem), nie błąd.
        """
        skrot = getattr(settings, "OIDC_LOGIN_SKROT", "") or ""
        if not skrot:
            logger.info("OIDC: brak skrótu uczelni w konfiguracji — bez przypisania")
            return

        # Import lokalny: backends.py bywa ładowany bardzo wcześnie (settings).
        from bpp.models import Uczelnia

        uczelnia = Uczelnia.objects.filter(skrot__iexact=skrot).first()
        if uczelnia is None:
            logger.warning(
                "OIDC: nie znaleziono Uczelni o skrocie=%s — konto bez przypisania",
                skrot,
            )
            return

        user.accessible_uczelnie.add(uczelnia)
        logger.info(
            "OIDC: przypisano uczelnię skrot=%s do konta %s", skrot, user.username
        )

    def update_user(self, user, claims):
        # Dopilnuj przypisania uczelni także istniejącym kontom przy kolejnym
        # logowaniu (idempotentnie) — np. założonym przed wprowadzeniem tej logiki.
        self._assign_uczelnia(user)
        # Spróbuj powiązać autora (no-op jeśli już powiązany) — self-healing
        # dla kont założonych zanim doszło dopasowanie. Dopasowanie po e-mailu
        # TYLKO gdy claim jest zaufany (``email_verified`` + zgodny adres),
        # inaczej ktoś mógłby przez niezweryfikowany claim „podpiąć się" pod
        # cudzego Autora. Nigdy po imieniu i nazwisku: zaufanie dotyczy
        # wyłącznie e-maila, a te claimy użytkownik może sam ustawić w IdP.
        trusted = bool(claims.get("_bpp_email_trusted"))
        user.sprobuj_dopasowac_autora(match_email=trusted, match_names=False)
        return user

    def _fail(self, user_message, detail):
        """Zgłoś użytkownikowi powód odmowy (Django ``messages``) i podnieś wyjątek.

        ``mozilla_django_oidc.authenticate`` łapie ``SuspiciousOperation`` i
        degraduje do *login failure* — użytkownik ląduje na
        ``LOGIN_REDIRECT_URL_FAILURE`` bez żadnej wskazówki, DLACZEGO się nie
        udało. Dokładamy ``user_message`` (prosty język, co zrobić) jako
        ``messages.error`` na tym samym requeście callbacku;
        ``MessageMiddleware`` utrwala go w odpowiedzi (redirect), a
        ``base.html`` pokazuje go raz na stronie docelowej, jak każdy inny
        komunikat. Techniczny powód (``detail``) trafia do logu i do wyjątku.

        ``fail_silently=True`` obsługuje wyłącznie request bez
        ``MessageMiddleware`` (np. ``RequestFactory`` w testach jednostkowych) —
        wtedy wyjątek i tak leci, tylko bez komunikatu.
        """
        logger.warning("OIDC: odmowa logowania: %s", detail)
        request = getattr(self, "request", None)
        if request is not None:
            messages.error(request, user_message, fail_silently=True)
        raise SuspiciousOperation(detail)

    def _unique_username(self, base):
        """Zwróć ``base`` albo ``base-2``/``base-3``… jeśli zajęty.

        ``create_user`` woła się tylko, gdy nie ma konta dopasowanego po
        e-mailu — ale sam username mógłby kolidować z innym kontem (ten sam
        ``preferred_username`` przy innym e-mailu). Bez tego byłby IntegrityError.
        """
        manager = self.UserModel.objects
        if not manager.filter(username=base).exists():
            return base
        i = 2
        while manager.filter(username=f"{base}-{i}").exists():
            i += 1
        return f"{base}-{i}"

    def _try_grace_bind(self, claims):
        """Opt-in związanie starego konta czysto-OIDC po zaufanym e-mailu.

        Migracja istniejących kont sprzed wiązania po ``(issuer, sub)``: jeśli
        instalacja włączy ``OIDC_GRACE_BIND_ENABLED``, konto dopasowane po
        adresie może zostać JEDNORAZOWO związane z ``sub`` — ale tylko gdy jest
        „czysto-OIDC" i niskiego ryzyka:

        * ``_bpp_email_trusted`` (email_verified + zgodny adres ALBO zaufana
          domena instytucjonalna),
        * dokładnie jedno konto z tym adresem,
        * bez ``is_staff``/``is_superuser``, aktywne,
        * bez używalnego hasła lokalnego (logowanie tylko przez OIDC),
        * bez grup, uprawnień indywidualnych, tokenu PBN,
        * bez żadnej istniejącej tożsamości OIDC (także z innego realmu).

        Każdy z tych warunków chroni przed przejęciem konta o realnych
        uprawnieniach. Zwraca związane konto albo ``None`` (→ normalny tor
        create_user / fail-closed). Domyślnie wyłączone.

        **Tryb uprzywilejowany** (``OIDC_GRACE_BIND_PRIVILEGED``): powyższe
        warunki „niskiego ryzyka" ustępują, gdy adres jest zaufany PO DOMENIE
        (``_bpp_email_domain_trusted``) — wtedy wolno związać także konto
        ``is_staff``/superusera, z grupami, uprawnieniami, tokenem PBN i
        hasłem lokalnym. Rolę zabezpieczenia przejmuje wtedy w całości lista
        ``OIDC_TRUSTED_EMAIL_DOMAINS`` plus założenie, że użytkownik nie może
        samodzielnie zmienić sobie adresu w katalogu instytucji. Bez listy
        domen flag jest no-opem. Zostaje wymóg pojedynczego konta z danym
        adresem, aktywności oraz braku tożsamości W TYM SAMYM realmie — konto
        związane już z innym ``sub`` tego issuera nie da się „przejąć",
        natomiast powiązanie z innego realmu nie przeszkadza (świadomie: pod
        wiele realmów można dołożyć kolejne powiązanie, tak jak w profilu).
        """
        if not getattr(settings, "OIDC_GRACE_BIND_ENABLED", False):
            return None
        if not claims.get("_bpp_email_trusted"):
            return None
        email = claims.get("email") or ""
        issuer = claims.get("iss") or ""
        sub = claims.get("sub") or ""
        if not email:
            return None
        qs = self.UserModel.objects.filter(email__iexact=email)
        if qs.count() != 1:
            return None
        user = qs.first()
        privileged = getattr(
            settings, "OIDC_GRACE_BIND_PRIVILEGED", False
        ) and claims.get("_bpp_email_domain_trusted")
        if privileged:
            eligible = (
                user.is_active
                and not user.oidc_identities.filter(issuer=issuer).exists()
            )
        else:
            eligible = (
                not user.is_staff
                and not user.is_superuser
                and user.is_active
                and not user.has_usable_password()
                and not user.groups.exists()
                and not user.user_permissions.exists()
                # Konto używane do PBN (stary token albo token dowolnej
                # uczelni — liczy się istnienie, nie odszyfrowana wartość).
                and not user.ma_jakikolwiek_token_pbn()
                and not user.oidc_identities.exists()
            )
        if not eligible:
            return None
        try:
            with transaction.atomic():
                OIDCIdentity.objects.create(user=user, issuer=issuer, sub=sub)
        except IntegrityError:
            # Równoległe logowanie zdążyło związać ten (issuer, sub).
            existing = OIDCIdentity.objects.filter(issuer=issuer, sub=sub).first()
            return existing.user if existing else None
        logger.info("OIDC: grace-bind sub dla konta %s", user.username)
        return user

    def create_user(self, claims):
        """Załóż zwykłe konto (bez is_staff) i zwiąż je z ``(issuer, sub)``.

        Fail-closed: gdy istnieje już konto z tym adresem e-mail, NIE zakładamy
        drugiego (i nie „przejmujemy" istniejącego) — trzeba je świadomie
        połączyć z SSO przez profil (re-auth hasłem). Gdy
        ``OIDC_REQUIRE_EMAIL_VERIFIED``, wymagamy zaufanego adresu
        (``_bpp_email_trusted``). Tworzenie konta i wpisu ``OIDCIdentity`` jest
        atomowe; kolizja ``(issuer, sub)`` (wyścig równoległych logowań) zwraca
        wcześniej związane konto zamiast błędu.
        """
        email = claims.get("email") or ""
        issuer = claims.get("iss") or ""
        sub = claims.get("sub") or ""

        # Tożsamość już związana, ale konto zdezaktywowane:
        # ``filter_users_by_claims`` je pomija, więc trafiamy tutaj — powiedz
        # wprost, że konto jest nieaktywne (a nie „konto już istnieje").
        if (
            issuer
            and sub
            and OIDCIdentity.objects.filter(
                issuer=issuer, sub=sub, user__is_active=False
            ).exists()
        ):
            self._fail(
                MSG_KONTO_NIEAKTYWNE,
                "OIDC: konto związane z (issuer, sub) jest nieaktywne",
            )

        graced = self._try_grace_bind(claims)
        if graced is not None:
            return graced

        if email:
            same_email = self.UserModel.objects.filter(email__iexact=email)
            if same_email.exists():
                if not same_email.filter(is_active=True).exists():
                    self._fail(
                        MSG_KONTO_NIEAKTYWNE,
                        "OIDC: jedyne konto z tym adresem jest nieaktywne",
                    )
                self._fail(
                    MSG_KONTO_ISTNIEJE,
                    "OIDC: konto z tym adresem już istnieje i nie jest "
                    "związane z (issuer, sub) — nie tworzę drugiego",
                )

        require = getattr(settings, "OIDC_REQUIRE_EMAIL_VERIFIED", True)
        if require and not claims.get("_bpp_email_trusted"):
            self._fail(
                MSG_EMAIL_NIEPOTWIERDZONY,
                "OIDC: e-mail niezweryfikowany (email_verified) i spoza "
                "zaufanych domen — odrzucam założenie konta",
            )

        base_username = _first_claim(claims, _username_claim_keys())
        trusted = bool(claims.get("_bpp_email_trusted"))

        for _ in range(5):  # retry na wyścig o username
            username = self._unique_username(base_username)
            try:
                with transaction.atomic():
                    user = self.UserModel.objects.create_user(
                        username=username, email=email
                    )
                    user.first_name = claims.get("given_name") or ""
                    user.last_name = claims.get("family_name") or ""
                    user.is_staff = False
                    user.is_superuser = False
                    user.is_active = True
                    user.set_unusable_password()
                    user.save()
                    with transaction.atomic():  # savepoint na wpis tożsamości
                        OIDCIdentity.objects.create(user=user, issuer=issuer, sub=sub)
                break
            except IntegrityError:
                # albo username zajęty (retry), albo (issuer, sub) zajęte przez
                # równoległe logowanie tego samego usera → zwróć jego konto.
                existing = OIDCIdentity.objects.filter(issuer=issuer, sub=sub).first()
                if existing is not None:
                    return existing.user
                continue
        else:
            self._fail(MSG_BLAD_TECHNICZNY, "OIDC: nie udało się utworzyć konta")

        self._assign_uczelnia(user)
        # Powiąż autora po przypisaniu uczelni — dopasowanie jest scope'owane
        # do accessible_uczelnie. Po e-mailu tylko dla zaufanego claimu
        # (inaczej niezweryfikowany adres mógłby podpiąć cudzego Autora), po
        # imieniu i nazwisku nigdy — tych claimów nic nie weryfikuje.
        user.sprobuj_dopasowac_autora(match_email=trusted, match_names=False)

        logger.info(
            "OIDC: utworzono konto username=%s (bez is_staff), sub związany",
            username,
        )
        return user
