"""Token zatwierdzenia: dowód, że zapis jest tym, co pokazał podgląd.

Podgląd oddaje token podpisany kluczem serwisu. Wiąże on użytkownika,
operację, treść żądania (skrót SHA-256 kanonicznego JSON-a) i stan rekordu
(``ostatnio_zmieniony``). Zapis z inną treścią, przez innego użytkownika albo
po równoległej zmianie rekordu dostaje odmowę — asystent musi zrobić podgląd
jeszcze raz i pokazać go użytkownikowi.
"""

import hashlib
import json

from django.core import signing

SOL = "api_v1.redakcja.token"
WAZNOSC_SEKUND = 60 * 60

#: Klucze żądania, które nie są „treścią” operacji.
KLUCZE_STERUJACE = ("zatwierdz", "token")


def skrot_tresci(tresc, dodatkowo=b""):
    """SHA-256 kanonicznego JSON-a ``tresc`` (bez kluczy sterujących)
    i — opcjonalnie — surowych bajtów (np. przesyłanego pliku)."""
    czysta = {k: v for k, v in tresc.items() if k not in KLUCZE_STERUJACE}
    kanoniczny = json.dumps(
        czysta, sort_keys=True, ensure_ascii=False, default=str
    ).encode()
    h = hashlib.sha256(kanoniczny)
    if dodatkowo:
        h.update(b"\0")
        h.update(dodatkowo)
    return h.hexdigest()


def stan_rekordu(obj):
    """Znacznik stanu rekordu — zmienia się przy każdym zapisie."""
    if obj is None:
        return ""
    return str(getattr(obj, "ostatnio_zmieniony", "") or "")


def wystaw(*, user, operacja, skrot, stan):
    return signing.dumps({"u": user.pk, "o": operacja, "h": skrot, "s": stan}, salt=SOL)


def sprawdz(token, *, user, operacja, skrot, stan):
    """``None``, gdy token pasuje; inaczej zdanie z powodem odmowy."""
    if not token:
        return (
            "Brak tokenu zatwierdzenia. Najpierw wywołaj tę operację bez "
            "„zatwierdz”, pokaż podgląd użytkownikowi, a po jego zgodzie wyślij "
            "to samo żądanie z „zatwierdz”: true i otrzymanym tokenem."
        )
    try:
        dane = signing.loads(token, salt=SOL, max_age=WAZNOSC_SEKUND)
    except signing.SignatureExpired:
        return "Token zatwierdzenia wygasł (ważny 1 godzinę) — zrób podgląd ponownie."
    except signing.BadSignature:
        return "Nieprawidłowy token zatwierdzenia — zrób podgląd ponownie."
    if dane.get("u") != user.pk or dane.get("o") != operacja:
        return "Token zatwierdzenia dotyczy innej operacji — zrób podgląd ponownie."
    if dane.get("h") != skrot:
        return (
            "Treść żądania różni się od tej z podglądu — zrób podgląd ponownie "
            "i pokaż go użytkownikowi."
        )
    if dane.get("s") != stan:
        return (
            "Rekord został w międzyczasie zmieniony — zrób podgląd ponownie, "
            "żeby zobaczyć aktualny stan."
        )
    return None
