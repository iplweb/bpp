"""Klucze sprzętowe (FIDO2 / WebAuthn) — opakowanie biblioteki ``fido2``.

Opcje dla przeglądarki trafiają do strony jako JSON, a jej odpowiedź wraca
zwykłym formularzem. Wyzwanie (challenge) leży w sesji i jest jednorazowe.
"""

import json
import logging
import struct
from urllib.parse import urlsplit

from django.db import IntegrityError, transaction
from django.http.request import split_domain_port
from django.utils import timezone
from django.utils.crypto import salted_hmac
from fido2.server import Fido2Server, reject_cross_origin
from fido2.utils import websafe_encode
from fido2.webauthn import (
    AttestedCredentialData,
    AuthenticationResponse,
    PublicKeyCredentialRpEntity,
    PublicKeyCredentialUserEntity,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from dwuskladnikowe.models import KluczSprzetowy

logger = logging.getLogger(__name__)

SESJA_REJESTRACJA = "2fa_klucz_rejestracja"
SESJA_LOGOWANIE = "2fa_klucz_logowanie"

#: Co biblioteka rzuca na niepoprawną albo spreparowaną odpowiedź.
BLEDY_ODPOWIEDZI = (ValueError, KeyError, TypeError, AttributeError, struct.error)


def rp_id(request):
    return split_domain_port(request.get_host())[0]


def _serwer(request):
    domena = rp_id(request)

    def zgodny_origin(origin):
        # Dokładnie ten host (domyślna reguła biblioteki przyjmuje też
        # subdomeny); poza localhostem tylko https. Portu nie porównujemy:
        # za nginksem nagłówek Host bywa bez niego.
        adres = urlsplit(origin)
        return adres.hostname == domena and (
            adres.scheme == "https"
            or (adres.scheme == "http" and domena == "localhost")
        )

    return Fido2Server(
        PublicKeyCredentialRpEntity(name="BPP", id=domena),
        verify_origin=zgodny_origin,
        verify_top_origin=reject_cross_origin,
    )


def klucze_tej_domeny(request, user):
    return list(KluczSprzetowy.objects.filter(user=user, rp_id=rp_id(request)))


def _dane(klucze):
    return [AttestedCredentialData(bytes(k.dane)) for k in klucze]


def _do_json(opcje):
    return json.loads(json.dumps(dict(opcje)))


def zacznij_rejestracje(request, user):
    opcje, stan = _serwer(request).register_begin(
        PublicKeyCredentialUserEntity(
            # Stały dla konta, ale nic o nim nie mówi.
            id=salted_hmac("dwuskladnikowe.klucze", str(user.pk)).digest(),
            name=user.get_username(),
            display_name=user.get_full_name() or user.get_username(),
        ),
        credentials=_dane(klucze_tej_domeny(request, user)),
        # Klucz jest DRUGIM składnikiem, po haśle: bez PIN-u i bez
        # zajmowania miejsca w pamięci klucza.
        resident_key_requirement=ResidentKeyRequirement.DISCOURAGED,
        user_verification=UserVerificationRequirement.DISCOURAGED,
    )
    request.session[SESJA_REJESTRACJA] = stan
    return _do_json(opcje)


def dokoncz_rejestracje(request, user, odpowiedz, nazwa):
    """Zapisuje nowy klucz; ``None``, gdy odpowiedź jest niepoprawna."""
    stan = request.session.pop(SESJA_REJESTRACJA, None)
    if stan is None:
        return None
    try:
        dane = _serwer(request).register_complete(stan, json.loads(odpowiedz))
        with transaction.atomic():
            return KluczSprzetowy.objects.create(
                user=user,
                nazwa=nazwa,
                rp_id=rp_id(request),
                identyfikator=websafe_encode(dane.credential_data.credential_id),
                dane=bytes(dane.credential_data),
                licznik=dane.counter,
            )
    except (*BLEDY_ODPOWIEDZI, IntegrityError) as e:
        logger.warning("Rejestracja klucza konta %s odrzucona: %s", user.pk, e)
        return None


def zacznij_logowanie(request, user):
    """Opcje dla przeglądarki albo ``None``, gdy konto nie ma klucza dodanego
    w tej domenie."""
    klucze = klucze_tej_domeny(request, user)
    if not klucze:
        return None
    opcje, stan = _serwer(request).authenticate_begin(
        _dane(klucze), user_verification=UserVerificationRequirement.DISCOURAGED
    )
    request.session[SESJA_LOGOWANIE] = stan
    return _do_json(opcje)


@transaction.atomic
def sprawdz_klucz(request, user, odpowiedz):
    stan = request.session.pop(SESJA_LOGOWANIE, None)
    if stan is None:
        return False
    klucze = klucze_tej_domeny(request, user)
    try:
        tresc = json.loads(odpowiedz)
        uzyty = _serwer(request).authenticate_complete(stan, _dane(klucze), tresc)
        licznik = AuthenticationResponse.from_dict(
            tresc
        ).response.authenticator_data.counter
    except BLEDY_ODPOWIEDZI as e:
        logger.warning("Klucz sprzętowy konta %s odrzucony: %s", user.pk, e)
        return False

    klucz = KluczSprzetowy.objects.select_for_update().get(
        user=user, identyfikator=websafe_encode(uzyty.credential_id)
    )
    # Licznik, który nie rośnie, oznacza sklonowany klucz. Zero po obu
    # stronach = klucz w ogóle go nie prowadzi (np. passkey w telefonie).
    if (licznik or klucz.licznik) and licznik <= klucz.licznik:
        logger.error(
            "Klucz %s konta %s: licznik %s nie większy niż zapisany %s",
            klucz.pk,
            user.pk,
            licznik,
            klucz.licznik,
        )
        return False
    klucz.licznik = licznik
    klucz.ostatnio_uzyty = timezone.now()
    klucz.save(update_fields=["licznik", "ostatnio_uzyty"])
    return True
