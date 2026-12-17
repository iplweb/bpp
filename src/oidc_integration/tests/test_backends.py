"""Testy backendu OIDC (faza 2a — discovery: konto każdemu + zrzut claimów).

``BppOIDCBackend`` jest testowany na instancji utworzonej bez ``__init__``
(``object.__new__``), bo bazowy konstruktor ``mozilla-django-oidc`` wymaga
kompletu ``OIDC_OP_*``/``OIDC_RP_*`` w ustawieniach. Testowane metody
(``verify_claims``, ``create_user``) korzystają tylko ze statycznego
``get_settings``, loggera i ``self.UserModel`` — ustawiamy je ręcznie.
"""

import logging

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import SuspiciousOperation
from django.test import RequestFactory, override_settings
from model_bakery import baker

from oidc_integration.backends import BppOIDCBackend


def _backend():
    # Instancja bez __init__ (bazowy konstruktor wymaga kompletu OIDC_OP_*/
    # OIDC_RP_*). UserModel ustawiamy tu, bo metody create_user/link go używają.
    backend = object.__new__(BppOIDCBackend)
    backend.UserModel = get_user_model()
    return backend


def test_verify_claims_przepuszcza_gdy_jest_email():
    assert _backend().verify_claims({"email": "jan@uczelnia.example.org"}) is True


def test_verify_claims_odrzuca_bez_emaila():
    # Domyślny scope zawiera "email", więc brak claimu email = odmowa.
    assert _backend().verify_claims({"sub": "123"}) is False


def test_verify_claims_przepuszcza_znormalizowane_claimy_z_mail():
    # Keycloak realmu uczelni wystawia `mail`; po normalizacji (get_userinfo)
    # claimy mają `email` i weryfikacja przechodzi.
    backend = _backend()
    claims = backend._normalized({"mail": "jan@uczelnia.example.org", "sub": "123"})
    assert backend.verify_claims(claims) is True


def test_verify_claims_loguje_klucze_na_debug(caplog):
    with caplog.at_level(logging.DEBUG, logger="oidc_integration.backends"):
        _backend().verify_claims(
            {"email": "jan@uczelnia.example.org", "sub": "123", "person_id": "999"}
        )
    debug = [r for r in caplog.records if r.levelno == logging.DEBUG]
    joined = " ".join(r.getMessage() for r in debug)
    assert "email" in joined and "person_id" in joined and "sub" in joined


def test_verify_claims_redaguje_wartosci_claimow_domyslnie(caplog):
    """Domyślnie DEBUG loguje nazwy claimów, ale NIE surowe wartości (PII)."""
    with caplog.at_level(logging.DEBUG, logger="oidc_integration.backends"):
        _backend().verify_claims(
            {
                "email": "jan@uczelnia.example.org",
                "sub": "123",
                "realm_access": {"roles": ["pracownik", "student"]},
            }
        )
    joined = " ".join(
        r.getMessage() for r in caplog.records if r.levelno == logging.DEBUG
    )
    # Nazwy claimów widoczne...
    assert "email" in joined and "realm_access" in joined
    # ...ale NIE identyfikujące wartości:
    assert "jan@uczelnia.example.org" not in joined
    assert "pracownik" not in joined
    # Zamiast tego zredagowany kształt:
    assert "<str len=" in joined
    assert "keys=['roles']" in joined


def test_verify_claims_surowe_wartosci_tylko_na_optin(caplog, monkeypatch):
    """DJANGO_BPP_OIDC_DEBUG_CLAIM_VALUES=1 odblokowuje surowe wartości."""
    monkeypatch.setenv("DJANGO_BPP_OIDC_DEBUG_CLAIM_VALUES", "1")
    with caplog.at_level(logging.DEBUG, logger="oidc_integration.backends"):
        _backend().verify_claims({"email": "jan@uczelnia.example.org", "sub": "123"})
    joined = " ".join(
        r.getMessage() for r in caplog.records if r.levelno == logging.DEBUG
    )
    assert "jan@uczelnia.example.org" in joined


def test_verify_claims_nie_pisze_bannera_na_stderr(capsys):
    _backend().verify_claims({"email": "jan@uczelnia.example.org", "sub": "123"})
    assert "[OIDC]" not in capsys.readouterr().err


def test_normalized_uzupelnia_email_z_mail():
    out = _backend()._normalized({"mail": "jan@uczelnia.example.org", "sub": "1"})
    assert out["email"] == "jan@uczelnia.example.org"
    # oryginalny `mail` zachowany
    assert out["mail"] == "jan@uczelnia.example.org"


def test_normalized_mail_wygrywa_z_email():
    # Default mail-first: `mail` (instytucjonalny) ma pierwszeństwo nad `email`
    # (prywatny). Realm uczelni: email='...@prywatny.example.com',
    # mail='...@uczelnia.example.org'.
    out = _backend()._normalized(
        {
            "email": "prywatny@prywatny.example.com",
            "mail": "instytut@uczelnia.example.org",
        }
    )
    assert out["email"] == "instytut@uczelnia.example.org"
    # oryginalny prywatny `email` zachowany pod swoim kluczem
    assert out["mail"] == "instytut@uczelnia.example.org"


def test_normalized_email_jako_fallback_gdy_brak_mail():
    # `email` używany tylko, gdy brak `mail`.
    out = _backend()._normalized({"email": "prywatny@prywatny.example.com", "sub": "1"})
    assert out["email"] == "prywatny@prywatny.example.com"


@override_settings(OIDC_EMAIL_CLAIMS=["email", "mail"])
def test_normalized_kolejnosc_emaila_konfigurowalna():
    # Override przez settings: gdy realm woli `email`, można przestawić.
    out = _backend()._normalized(
        {"email": "wlasny@uczelnia.example.org", "mail": "inny@uczelnia.example.org"}
    )
    assert out["email"] == "wlasny@uczelnia.example.org"


def test_normalized_uzupelnia_email_z_e_mail_z_myslnikiem():
    out = _backend()._normalized({"e-mail": "jan@uczelnia.example.org", "sub": "1"})
    assert out["email"] == "jan@uczelnia.example.org"


def test_normalized_uzupelnia_email_z_e_mail_z_podkresleniem():
    out = _backend()._normalized({"e_mail": "jan@uczelnia.example.org", "sub": "1"})
    assert out["email"] == "jan@uczelnia.example.org"


def test_normalized_priorytet_mail_przed_wszystkimi():
    # Default mail-first: `mail` wygrywa ze wszystkimi wariantami.
    out = _backend()._normalized(
        {
            "email": "a@uczelnia.example.org",
            "e-mail": "b@uczelnia.example.org",
            "e_mail": "c@uczelnia.example.org",
            "mail": "d@uczelnia.example.org",
        }
    )
    assert out["email"] == "d@uczelnia.example.org"


def test_normalized_priorytet_email_przed_e_mail_gdy_brak_mail():
    # brak `mail`; dalsza kolejność: email → e-mail → e_mail.
    out = _backend()._normalized(
        {"email": "a@uczelnia.example.org", "e-mail": "b@uczelnia.example.org"}
    )
    assert out["email"] == "a@uczelnia.example.org"


def test_normalized_fallback_na_preferred_username_z_domena():
    # brak claimów e-mail; preferred_username wygląda jak adres → użyj go
    out = _backend()._normalized(
        {"preferred_username": "99999@student.uczelnia.example.org", "sub": "1"}
    )
    assert out["email"] == "99999@student.uczelnia.example.org"


def test_normalized_odrzuca_gdy_username_bez_domeny():
    # brak claimów e-mail, a preferred_username bez domeny → odrzuć logowanie
    with pytest.raises(SuspiciousOperation):
        _backend()._normalized({"preferred_username": "jkowalski", "sub": "1"})


def test_normalized_odrzuca_gdy_brak_email_i_username():
    with pytest.raises(SuspiciousOperation):
        _backend()._normalized({"sub": "123"})


@pytest.mark.django_db
def test_create_user_zaklada_zwykle_konto_bez_is_staff():
    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user(
        {
            "preferred_username": "jkowalski",
            "email": "jan@uczelnia.example.org",
            "email_verified": True,
            "_bpp_email_trusted": True,
            "given_name": "Jan",
            "family_name": "Kowalski",
            "sub": "abc-123",
        }
    )

    assert user.username == "jkowalski"
    assert user.email == "jan@uczelnia.example.org"
    assert user.first_name == "Jan"
    assert user.last_name == "Kowalski"
    assert user.is_staff is False
    assert user.is_superuser is False
    assert user.is_active is True
    # logowanie wyłącznie przez OIDC — brak używalnego hasła lokalnego
    assert not user.has_usable_password()


@pytest.mark.django_db
def test_create_user_email_z_mail_po_normalizacji():
    # Pełna ścieżka: claimy z Keycloaka (`mail`, `preferred_username`) →
    # normalizacja → create_user. Konto dostaje username z preferred_username
    # i e-mail z mail.
    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user(
        backend._normalized(
            {
                "preferred_username": "99999@student.uczelnia.example.org",
                "mail": "99999@student.uczelnia.example.org",
                "email": "99999@student.uczelnia.example.org",
                "email_verified": True,
                "given_name": "Test",
                "family_name": "Testowy",
                "sub": "66662961",
            }
        )
    )

    assert user.username == "99999@student.uczelnia.example.org"
    assert user.email == "99999@student.uczelnia.example.org"
    assert user.first_name == "Test"
    assert user.last_name == "Testowy"
    assert user.is_staff is False


def test_get_userinfo_normalizuje_mail_na_email(mocker):
    backend = _backend()
    mocker.patch.object(
        BppOIDCBackend.__bases__[0],
        "get_userinfo",
        return_value={"mail": "jan@uczelnia.example.org", "sub": "1"},
    )
    out = backend.get_userinfo("acc", "id", {"payload": True})
    assert out["email"] == "jan@uczelnia.example.org"


@pytest.mark.django_db
def test_create_user_unika_kolizji_username():
    UserModel = get_user_model()
    UserModel.objects.create_user(username="jkowalski", email="ktos@inny.pl")

    backend = _backend()
    backend.UserModel = UserModel
    # ten sam preferred_username, inny e-mail → username nie może kolidować
    user = backend.create_user(
        {
            "preferred_username": "jkowalski",
            "email": "jan@uczelnia.example.org",
            "email_verified": True,
            "_bpp_email_trusted": True,
        }
    )

    assert user.username == "jkowalski-2"


@pytest.mark.django_db
@override_settings(OIDC_REQUIRE_EMAIL_VERIFIED=False)
def test_create_user_username_fallback_do_sub():
    backend = _backend()
    backend.UserModel = get_user_model()

    # brak preferred_username i email → username z sub (gate email off)
    user = backend.create_user({"sub": "tylko-sub-789"})

    assert user.username == "tylko-sub-789"
    assert user.email == ""
    assert user.is_staff is False


@pytest.mark.django_db
@override_settings(OIDC_USERNAME_CLAIMS=["email", "sub"])
def test_create_user_username_z_settingu():
    # Override źródła username: gdy konfiguracja woli email zamiast
    # preferred_username, konto bierze username z email.
    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user(
        {
            "preferred_username": "jkowalski",
            "email": "jan@uczelnia.example.org",
            "email_verified": True,
            "_bpp_email_trusted": True,
            "sub": "abc-123",
        }
    )

    assert user.username == "jan@uczelnia.example.org"


@pytest.mark.django_db
@override_settings(OIDC_LOGIN_SKROT="UCZELNIA")
def test_create_user_przypisuje_uczelnie_wg_skrotu():
    uczelnia = baker.make("bpp.Uczelnia", skrot="UCZELNIA")
    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user(
        {
            "preferred_username": "jkowalski",
            "email": "jan@uczelnia.example.org",
            "email_verified": True,
            "_bpp_email_trusted": True,
        }
    )

    assert list(user.accessible_uczelnie.all()) == [uczelnia]


@pytest.mark.django_db
@override_settings(OIDC_LOGIN_SKROT="UCZELNIA", OIDC_REQUIRE_EMAIL_VERIFIED=False)
def test_create_user_bez_pasujacej_uczelni_nie_przypisuje():
    # Uczelnia o innym skrócie — brak dopasowania, konto bez przypisania.
    baker.make("bpp.Uczelnia", skrot="INNA")
    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user({"preferred_username": "jkowalski"})

    assert user.accessible_uczelnie.count() == 0


@pytest.mark.django_db
@override_settings(OIDC_LOGIN_SKROT="UCZELNIA")
def test_create_user_dopasowuje_autora_w_uczelni():
    # Po przypisaniu uczelni (skrot UCZELNIA) konto dopasowuje autora z tej
    # uczelni po e-mailu (= znormalizowany `mail`).
    uczelnia = baker.make("bpp.Uczelnia", skrot="UCZELNIA")
    jednostka = baker.make("bpp.Jednostka", uczelnia=uczelnia)
    autor = baker.make(
        "bpp.Autor", aktualna_jednostka=jednostka, email="jan@uczelnia.example.org"
    )

    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user(
        backend._normalized(
            {
                "preferred_username": "jkowalski",
                "mail": "jan@uczelnia.example.org",
                "email": "jan@uczelnia.example.org",
                "email_verified": True,
            }
        )
    )

    user.refresh_from_db()
    assert user.autor_id == autor.pk


@pytest.mark.django_db
@override_settings(OIDC_LOGIN_SKROT="UCZELNIA")
def test_create_user_nie_dopasowuje_autora_z_obcej_uczelni():
    # Autor istnieje w innej uczelni niż realm OIDC → konto bez powiązania.
    baker.make("bpp.Uczelnia", skrot="UCZELNIA")
    obca = baker.make("bpp.Uczelnia", skrot="INNA")
    jednostka = baker.make("bpp.Jednostka", uczelnia=obca)
    baker.make(
        "bpp.Autor", aktualna_jednostka=jednostka, email="jan@uczelnia.example.org"
    )

    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user(
        backend._normalized(
            {
                "preferred_username": "jkowalski",
                "mail": "jan@uczelnia.example.org",
                "email": "jan@uczelnia.example.org",
                "email_verified": True,
            }
        )
    )

    user.refresh_from_db()
    assert user.autor_id is None


@pytest.mark.django_db
@override_settings(OIDC_LOGIN_SKROT="UCZELNIA")
def test_update_user_dopasowuje_autora():
    # Konto założone wcześniej (bez autora) dostaje powiązanie przy kolejnym
    # logowaniu przez update_user.
    uczelnia = baker.make("bpp.Uczelnia", skrot="UCZELNIA")
    jednostka = baker.make("bpp.Jednostka", uczelnia=uczelnia)
    autor = baker.make(
        "bpp.Autor", aktualna_jednostka=jednostka, email="jan@uczelnia.example.org"
    )

    UserModel = get_user_model()
    user = UserModel.objects.create_user(
        username="jkowalski", email="jan@uczelnia.example.org"
    )

    backend = _backend()
    backend.UserModel = UserModel
    backend.update_user(
        user, {"email": "jan@uczelnia.example.org", "_bpp_email_trusted": True}
    )

    user.refresh_from_db()
    assert user.autor_id == autor.pk


@pytest.mark.django_db
@override_settings(OIDC_LOGIN_SKROT="", OIDC_REQUIRE_EMAIL_VERIFIED=False)
def test_create_user_bez_skrotu_nie_przypisuje():
    baker.make("bpp.Uczelnia", skrot="UCZELNIA")
    backend = _backend()
    backend.UserModel = get_user_model()

    user = backend.create_user({"preferred_username": "jkowalski"})

    assert user.accessible_uczelnie.count() == 0


# --- Task 4: anotacja claims (iss, email_verified, _bpp_email_trusted) ---


def test_email_trusted_requires_verified_and_matching_email():
    b = _backend()
    claims = b._normalized(
        {
            "mail": "jan@x.pl",
            "sub": "1",
            "iss": "https://kc/",
            "email": "jan@x.pl",
            "email_verified": True,
        }
    )
    assert claims["_bpp_email_trusted"] is True
    assert claims["iss"] == "https://kc"  # rstrip('/')


def test_email_trusted_false_on_mail_first_mismatch():
    b = _backend()
    # mail (rozwiązany) != email (poświadczony przez email_verified)
    claims = b._normalized(
        {
            "mail": "inst@x.pl",
            "email": "prywatny@x.pl",
            "email_verified": True,
            "sub": "1",
            "iss": "iss",
        }
    )
    assert claims["_bpp_email_trusted"] is False


def test_email_trusted_false_when_not_verified():
    b = _backend()
    claims = b._normalized(
        {"email": "jan@x.pl", "email_verified": False, "sub": "1", "iss": "iss"}
    )
    assert claims["_bpp_email_trusted"] is False
    assert claims["email_verified"] is False


def test_email_trusted_false_on_username_fallback():
    # e-mail wzięty z preferred_username (fallback) nie jest zaufany, nawet
    # gdy email_verified byłby ustawiony gdzie indziej.
    b = _backend()
    claims = b._normalized(
        {"preferred_username": "user@x.pl", "email_verified": True, "sub": "1"}
    )
    assert claims["email"] == "user@x.pl"
    assert claims["_bpp_email_trusted"] is False


# --- Task 5: filter_users_by_claims po (issuer, sub) ---


def test_filter_matches_only_by_linked_sub(db):
    from oidc_integration.models import OIDCIdentity

    u = baker.make("bpp.BppUser", email="jan@x.pl")
    OIDCIdentity.objects.create(user=u, issuer="https://kc", sub="S1")
    b = _backend()
    claims = {"sub": "S1", "iss": "https://kc", "email": "jan@x.pl"}
    assert list(b.filter_users_by_claims(claims)) == [u]


def test_filter_ignores_email_when_no_sub_link(db):
    # Konto z tym samym e-mailem, ale BEZ powiązanego (issuer, sub) — nie
    # wolno go dopasować (to jest właśnie zamknięte przejęcie po e-mailu).
    baker.make("bpp.BppUser", email="jan@x.pl")
    b = _backend()
    claims = {"sub": "S1", "iss": "https://kc", "email": "jan@x.pl"}
    assert list(b.filter_users_by_claims(claims)) == []


def test_filter_empty_when_no_sub_or_iss(db):
    b = _backend()
    assert list(b.filter_users_by_claims({"iss": "https://kc"})) == []
    assert list(b.filter_users_by_claims({"sub": "S1"})) == []


def test_filter_cross_realm_same_sub_not_matched(db):
    # Ten sam sub w innym realmie (issuer) NIE może dopasować konta.
    from oidc_integration.models import OIDCIdentity

    u = baker.make("bpp.BppUser", email="jan@x.pl")
    OIDCIdentity.objects.create(user=u, issuer="https://other", sub="S1")
    b = _backend()
    claims = {"sub": "S1", "iss": "https://kc", "email": "jan@x.pl"}
    assert list(b.filter_users_by_claims(claims)) == []


# --- Task 6: create_user atomowo + fail-closed na kolizję e-maila + bind sub ---


def test_create_user_refuses_on_email_collision(db, settings):
    # REPRO TAKEOVERU: istnieje admin z tym adresem; napastnik loguje się z
    # nowego (issuer, sub) i tym samym e-mailem → NIE wolno założyć konta.
    settings.OIDC_GRACE_BIND_ENABLED = False
    baker.make("bpp.BppUser", email="admin@x.pl", is_superuser=True)
    b = _backend()
    claims = {
        "sub": "S9",
        "iss": "https://kc",
        "email": "admin@x.pl",
        "email_verified": True,
        "_bpp_email_trusted": True,
        "preferred_username": "attacker",
    }
    with pytest.raises(SuspiciousOperation):
        b.create_user(claims)


def test_create_user_new_person_binds_sub(db, settings):
    settings.OIDC_REQUIRE_EMAIL_VERIFIED = True
    b = _backend()
    claims = {
        "sub": "S10",
        "iss": "https://kc",
        "email": "nowy@x.pl",
        "email_verified": True,
        "_bpp_email_trusted": True,
        "preferred_username": "nowy",
        "given_name": "N",
        "family_name": "X",
    }
    user = b.create_user(claims)
    assert user.oidc_identities.filter(issuer="https://kc", sub="S10").exists()
    assert user.is_staff is False


def test_create_user_rejects_untrusted_email_when_required(db, settings):
    settings.OIDC_REQUIRE_EMAIL_VERIFIED = True
    b = _backend()
    claims = {
        "sub": "S11",
        "iss": "https://kc",
        "email": "x@x.pl",
        "email_verified": False,
        "_bpp_email_trusted": False,
        "preferred_username": "x",
    }
    with pytest.raises(SuspiciousOperation):
        b.create_user(claims)


def test_create_user_allows_untrusted_when_gate_off(db, settings):
    # Gdy gate email_verified wyłączony, niezaufany e-mail zakłada konto,
    # ale dopasowanie autora po e-mailu/nazwiskach jest pominięte (nie ufamy).
    settings.OIDC_REQUIRE_EMAIL_VERIFIED = False
    b = _backend()
    claims = {
        "sub": "S12",
        "iss": "https://kc",
        "email": "x@x.pl",
        "email_verified": False,
        "_bpp_email_trusted": False,
        "preferred_username": "x",
    }
    user = b.create_user(claims)
    assert user.oidc_identities.filter(sub="S12").exists()


# --- Task 7: Grace Bind (opt-in, zawężony) ---


def _grace_claims():
    return {
        "sub": "G1",
        "iss": "https://kc",
        "email": "old@x.pl",
        "email_verified": True,
        "_bpp_email_trusted": True,
        "preferred_username": "old",
    }


def test_grace_binds_pure_oidc_account(db, settings):
    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make(
        "bpp.BppUser",
        email="old@x.pl",
        is_staff=False,
        is_superuser=False,
        is_active=True,
        stary_pbn_token="",
    )
    u.set_unusable_password()
    u.save()
    b = _backend()
    out = b._try_grace_bind(_grace_claims())
    assert out == u
    assert u.oidc_identities.filter(sub="G1").exists()


def test_grace_binds_via_create_user_path(db, settings):
    # Pełna ścieżka: create_user deleguje do grace przed fail-closed, więc
    # kolizja e-maila NIE blokuje związania starego konta.
    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=False, stary_pbn_token="")
    u.set_unusable_password()
    u.save()
    b = _backend()
    out = b.create_user(_grace_claims())
    assert out == u
    assert u.oidc_identities.filter(sub="G1").exists()


def test_grace_skips_account_with_group(db, settings):
    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=False, stary_pbn_token="")
    u.set_unusable_password()
    u.save()
    u.groups.add(baker.make("auth.Group"))
    b = _backend()
    assert b._try_grace_bind(_grace_claims()) is None


def test_grace_skips_staff_account(db, settings):
    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=True, stary_pbn_token="")
    u.set_unusable_password()
    u.save()
    b = _backend()
    assert b._try_grace_bind(_grace_claims()) is None


def test_grace_skips_account_with_usable_password(db, settings):
    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=False, stary_pbn_token="")
    u.set_password("secret")
    u.save()
    b = _backend()
    assert b._try_grace_bind(_grace_claims()) is None


@pytest.mark.parametrize("rodzaj", ["stary", "uczelni", "nieodszyfrowany"])
def test_grace_skips_account_used_for_pbn(db, settings, uczelnia, rodzaj):
    """Konto z tokenem PBN (starym, dowolnej uczelni albo zaszyfrowanym
    innym kluczem) nie jest „czystym” kontem — bez grace-bind. Migracja do
    tokenów osobnych dla uczelni nie może tego warunku poluzować."""
    from django.db import connection

    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=False)
    u.set_unusable_password()
    u.save()
    if rodzaj == "stary":
        u.stary_pbn_token = "dummy"
        u.save()
    elif rodzaj == "uczelni":
        u.zapisz_pbn_token(uczelnia, "dummy")
    else:
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE bpp_bppuser SET pbn_token = %s WHERE id = %s",
                ["gAAAAAinny-klucz", u.pk],
            )
    b = _backend()
    assert b._try_grace_bind(_grace_claims()) is None


def test_grace_skips_when_disabled(db, settings):
    settings.OIDC_GRACE_BIND_ENABLED = False
    baker.make("bpp.BppUser", email="old@x.pl")
    b = _backend()
    assert b._try_grace_bind(_grace_claims()) is None


def test_grace_skips_untrusted_email(db, settings):
    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=False, stary_pbn_token="")
    u.set_unusable_password()
    u.save()
    b = _backend()
    claims = dict(_grace_claims(), _bpp_email_trusted=False)
    assert b._try_grace_bind(claims) is None


def test_grace_skips_cross_realm_linked(db, settings):
    from oidc_integration.models import OIDCIdentity

    settings.OIDC_GRACE_BIND_ENABLED = True
    u = baker.make("bpp.BppUser", email="old@x.pl", is_staff=False, stary_pbn_token="")
    u.set_unusable_password()
    u.save()
    OIDCIdentity.objects.create(user=u, issuer="https://other", sub="Z")
    b = _backend()
    assert b._try_grace_bind(_grace_claims()) is None


# --- Task 8: tryb link w get_or_create_user ---


def _link_backend(user, target_pk=None):
    from django.contrib.sessions.backends.db import SessionStore

    b = _backend()
    req = RequestFactory().get("/oidc/callback/")
    req.session = SessionStore()
    req.user = user
    req.session["oidc_link_mode"] = True
    req.session["oidc_link_target"] = target_pk if target_pk is not None else user.pk
    b.request = req
    return b, req


def test_link_mode_binds_without_email_failclosed(db):
    u = baker.make("bpp.BppUser", email="me@x.pl")
    b, req = _link_backend(u)
    # własne konto koliduje z samym sobą po e-mailu — w trybie link to NIE
    # może być SuspiciousOperation (omijamy fail-closed create_user).
    b.get_userinfo = lambda *a, **k: {
        "sub": "L1",
        "iss": "https://kc",
        "email": "me@x.pl",
        "_bpp_email_trusted": True,
    }
    out = b.get_or_create_user("at", "it", {"iss": "https://kc"})
    assert out == u
    assert u.oidc_identities.filter(sub="L1").exists()
    assert "oidc_link_mode" not in req.session


def test_link_mode_rejects_target_mismatch(db):
    u = baker.make("bpp.BppUser", email="me@x.pl")
    other = baker.make("bpp.BppUser", email="other@x.pl")
    b, req = _link_backend(u, target_pk=other.pk)
    b.get_userinfo = lambda *a, **k: {"sub": "L2", "iss": "https://kc"}
    with pytest.raises(SuspiciousOperation):
        b.get_or_create_user("at", "it", {"iss": "https://kc"})
    assert not u.oidc_identities.exists()
    assert "oidc_link_mode" not in req.session


def test_link_mode_rejects_sub_taken_by_other(db):
    from oidc_integration.models import OIDCIdentity

    victim = baker.make("bpp.BppUser", email="victim@x.pl")
    OIDCIdentity.objects.create(user=victim, issuer="https://kc", sub="L3")
    u = baker.make("bpp.BppUser", email="me@x.pl")
    b, req = _link_backend(u)
    b.get_userinfo = lambda *a, **k: {"sub": "L3", "iss": "https://kc"}
    with pytest.raises(SuspiciousOperation):
        b.get_or_create_user("at", "it", {"iss": "https://kc"})
    # tożsamość nadal należy do ofiary, nie do nas
    assert OIDCIdentity.objects.get(issuer="https://kc", sub="L3").user == victim
    assert not u.oidc_identities.exists()
    assert "oidc_link_mode" not in req.session


def test_link_mode_idempotent_same_identity(db):
    from oidc_integration.models import OIDCIdentity

    u = baker.make("bpp.BppUser", email="me@x.pl")
    OIDCIdentity.objects.create(user=u, issuer="https://kc", sub="L4")
    b, req = _link_backend(u)
    b.get_userinfo = lambda *a, **k: {"sub": "L4", "iss": "https://kc"}
    out = b.get_or_create_user("at", "it", {"iss": "https://kc"})
    assert out == u
    assert u.oidc_identities.filter(sub="L4").count() == 1
    assert "oidc_link_mode" not in req.session


# --- Task 10: UX odmowy (komunikat fail-closed jako Django messages) ---


def test_failclosed_sets_error_message(db):
    from django.contrib import messages
    from django.contrib.messages import get_messages
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.contrib.sessions.backends.db import SessionStore

    baker.make("bpp.BppUser", email="a@x.pl")
    b = _backend()
    req = RequestFactory().get("/oidc/callback/")
    req.session = SessionStore()
    req._messages = FallbackStorage(req)
    b.request = req
    claims = {
        "sub": "S",
        "iss": "https://kc",
        "email": "a@x.pl",
        "_bpp_email_trusted": True,
        "preferred_username": "p",
    }
    with pytest.raises(SuspiciousOperation):
        b.create_user(claims)
    assert [m.level for m in get_messages(req)] == [messages.ERROR]


def test_failclosed_untrusted_sets_error_message(db, settings):
    from django.contrib import messages
    from django.contrib.messages import get_messages
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.contrib.sessions.backends.db import SessionStore

    settings.OIDC_REQUIRE_EMAIL_VERIFIED = True
    b = _backend()
    req = RequestFactory().get("/oidc/callback/")
    req.session = SessionStore()
    req._messages = FallbackStorage(req)
    b.request = req
    claims = {
        "sub": "S",
        "iss": "https://kc",
        "email": "new@x.pl",
        "_bpp_email_trusted": False,
        "preferred_username": "p",
    }
    with pytest.raises(SuspiciousOperation):
        b.create_user(claims)
    assert [m.level for m in get_messages(req)] == [messages.ERROR]


def test_failclosed_without_request_still_raises(db):
    # Bez request/sesji (np. test jednostkowy) _fail nadal podnosi wyjątek.
    baker.make("bpp.BppUser", email="a@x.pl")
    b = _backend()
    claims = {
        "sub": "S",
        "iss": "https://kc",
        "email": "a@x.pl",
        "_bpp_email_trusted": True,
        "preferred_username": "p",
    }
    with pytest.raises(SuspiciousOperation):
        b.create_user(claims)


# --- P2 FIX 1: kotwica na PODPISANYM id_token (nie na userinfo) ---


def test_get_userinfo_rejects_sub_mismatch(mocker):
    # OIDC Core §5.3.2: userinfo sub MUSI zgadzać się z id_token sub. Rozjazd
    # (userinfo sub="EVIL", payload sub="GOOD") → SuspiciousOperation.
    b = _backend()
    mocker.patch.object(
        BppOIDCBackend.__bases__[0],
        "get_userinfo",
        return_value={"sub": "EVIL", "email": "jan@x.pl"},
    )
    with pytest.raises(SuspiciousOperation):
        b.get_userinfo("acc", "id", {"sub": "GOOD", "iss": "https://kc"})


def test_get_userinfo_anchors_sub_on_payload(mocker):
    # sub z payloadu (podpisany id_token) jest autorytatywny; gdy userinfo go
    # nie niesie, i tak wygrywa payload.
    b = _backend()
    mocker.patch.object(
        BppOIDCBackend.__bases__[0],
        "get_userinfo",
        return_value={"email": "jan@x.pl"},
    )
    out = b.get_userinfo("acc", "id", {"sub": "GOOD", "iss": "https://kc"})
    assert out["sub"] == "GOOD"


def test_get_userinfo_email_verified_from_payload_wins(mocker):
    # email_verified z payloadu (podpisany) wygrywa nad userinfo. userinfo mówi
    # verified, payload mówi NIE → wynik: niezweryfikowany (i nie zaufany).
    b = _backend()
    mocker.patch.object(
        BppOIDCBackend.__bases__[0],
        "get_userinfo",
        return_value={
            "sub": "GOOD",
            "email": "jan@x.pl",
            "email_verified": True,
        },
    )
    out = b.get_userinfo(
        "acc",
        "id",
        {"sub": "GOOD", "iss": "https://kc", "email_verified": False},
    )
    assert out["sub"] == "GOOD"
    assert out["email_verified"] is False
    assert out["_bpp_email_trusted"] is False


def test_get_userinfo_iss_from_payload_authoritative(mocker):
    # iss brany z payloadu (podpisany), nie z userinfo.
    b = _backend()
    mocker.patch.object(
        BppOIDCBackend.__bases__[0],
        "get_userinfo",
        return_value={
            "sub": "GOOD",
            "email": "jan@x.pl",
            "iss": "https://evil/",
        },
    )
    out = b.get_userinfo(
        "acc", "id", {"sub": "GOOD", "iss": "https://kc/", "email_verified": True}
    )
    assert out["iss"] == "https://kc"


# --- P2 FIX 2: walidacja aud w verify_token ---


def test_verify_token_rejects_wrong_aud(mocker, settings):
    settings.OIDC_RP_CLIENT_ID = "bpp-client"
    b = _backend()
    mocker.patch.object(
        BppOIDCBackend.__bases__[0],
        "verify_token",
        return_value={"aud": "other-client", "iss": "https://kc"},
    )
    with pytest.raises(SuspiciousOperation):
        b.verify_token("tok")


def test_verify_token_accepts_aud_string(mocker, settings):
    settings.OIDC_RP_CLIENT_ID = "bpp-client"
    b = _backend()
    payload = {"aud": "bpp-client", "iss": "https://kc"}
    mocker.patch.object(
        BppOIDCBackend.__bases__[0], "verify_token", return_value=payload
    )
    assert b.verify_token("tok") == payload


def test_verify_token_accepts_aud_list(mocker, settings):
    settings.OIDC_RP_CLIENT_ID = "bpp-client"
    b = _backend()
    payload = {"aud": ["someone", "bpp-client"], "iss": "https://kc"}
    mocker.patch.object(
        BppOIDCBackend.__bases__[0], "verify_token", return_value=payload
    )
    assert b.verify_token("tok") == payload


def test_verify_token_accepts_azp_fallback(mocker, settings):
    settings.OIDC_RP_CLIENT_ID = "bpp-client"
    b = _backend()
    # aud wskazuje inny resource, ale azp == nasz client_id → OK.
    payload = {"aud": "resource-server", "azp": "bpp-client", "iss": "https://kc"}
    mocker.patch.object(
        BppOIDCBackend.__bases__[0], "verify_token", return_value=payload
    )
    assert b.verify_token("tok") == payload


def test_verify_token_skips_aud_when_client_id_unset(mocker):
    # Instalacja bez OIDC (brak OIDC_RP_CLIENT_ID) → kontrola aud no-op.
    b = _backend()
    payload = {"aud": "cokolwiek", "iss": "https://kc"}
    mocker.patch.object(
        BppOIDCBackend.__bases__[0], "verify_token", return_value=payload
    )
    assert b.verify_token("tok") == payload


# --- P2 FIX 4: is_active w filter_users_by_claims ---


def test_filter_excludes_inactive_account(db):
    from oidc_integration.models import OIDCIdentity

    u = baker.make("bpp.BppUser", email="jan@x.pl", is_active=False)
    OIDCIdentity.objects.create(user=u, issuer="https://kc", sub="S1")
    b = _backend()
    claims = {"sub": "S1", "iss": "https://kc", "email": "jan@x.pl"}
    assert list(b.filter_users_by_claims(claims)) == []


# --- Zaufanie po domenie instytucjonalnej (realm uczelni) ---
#
# Realm uczelni trzyma adres instytucjonalny w `mail`, a PRYWATNY w `email`
# (patrz a2124bf34). Stara reguła zaufania wymagała `email == payload_email`,
# czyli równości instytucjonalnego z prywatnym — w tym realmie niespełnialnej.

UCZELNIA_ISS = "https://auth.uczelnia.example.org/auth/realms/uczelnia"


def _uczelnia_claims(**extra):
    claims = {
        "sub": "P1",
        "iss": UCZELNIA_ISS,
        "mail": "profesor@uczelnia.example.org",
        "email": "prywatny@gmail.com",
        "email_verified": True,
        "preferred_username": "profesor",
    }
    claims.update(extra)
    return claims


@override_settings(OIDC_TRUSTED_EMAIL_DOMAINS=["uczelnia.example.org"])
def test_domena_czyni_email_zaufanym_mimo_prywatnego_email_claimu():
    out = _backend()._normalized(_uczelnia_claims())
    assert out["email"] == "profesor@uczelnia.example.org"
    assert out["_bpp_email_domain_trusted"] is True
    assert out["_bpp_email_trusted"] is True


def test_bez_listy_domen_realm_uczelni_nie_jest_zaufany():
    # Regresja: udokumentowanie stanu sprzed poprawki.
    out = _backend()._normalized(_uczelnia_claims())
    assert out["_bpp_email_trusted"] is False


@override_settings(OIDC_TRUSTED_EMAIL_DOMAINS=["uczelnia.example.org"])
def test_domena_spoza_listy_nie_daje_zaufania():
    out = _backend()._normalized(_uczelnia_claims(mail="ktos@obca.pl"))
    assert out["_bpp_email_domain_trusted"] is False
    assert out["_bpp_email_trusted"] is False


@override_settings(OIDC_TRUSTED_EMAIL_DOMAINS=["uczelnia.example.org"])
def test_domena_porownywana_bez_wzgledu_na_wielkosc_liter():
    out = _backend()._normalized(_uczelnia_claims(mail="Profesor@Uczelnia.Example.ORG"))
    assert out["_bpp_email_domain_trusted"] is True


@override_settings(OIDC_TRUSTED_EMAIL_DOMAINS=["student.uczelnia.example.org"])
def test_domena_nie_ufa_adresowi_z_preferred_username():
    # Adres z fallbacku (UPN) pozostaje niezaufany — niezmiennik sprzed zmiany.
    claims = {
        "sub": "S1",
        "iss": UCZELNIA_ISS,
        "preferred_username": "99999@student.uczelnia.example.org",
    }
    out = _backend()._normalized(claims)
    assert out["email"] == "99999@student.uczelnia.example.org"
    assert out["_bpp_email_domain_trusted"] is False
    assert out["_bpp_email_trusted"] is False


@override_settings(OIDC_TRUSTED_EMAIL_DOMAINS=["uczelnia.example.org"])
def test_domena_zaufana_nie_wymaga_email_verified():
    # `email_verified` dotyczy prywatnego claimu `email` — dla adresu z
    # katalogu instytucjonalnego jest nieadekwatne, więc nie blokuje.
    out = _backend()._normalized(_uczelnia_claims(email_verified=False))
    assert out["_bpp_email_trusted"] is True


# --- Wiązanie kont uprzywilejowanych (grace bind privileged) ---


def _privileged_settings(settings):
    settings.OIDC_GRACE_BIND_ENABLED = True
    settings.OIDC_GRACE_BIND_PRIVILEGED = True
    settings.OIDC_TRUSTED_EMAIL_DOMAINS = ["uczelnia.example.org"]


def test_grace_wiaze_konto_staff_gdy_domena_zaufana(db, settings):
    _privileged_settings(settings)
    u = baker.make("bpp.BppUser", email="profesor@uczelnia.example.org", is_staff=True)
    u.set_unusable_password()
    u.save()
    b = _backend()
    out = b._try_grace_bind(b._normalized(_uczelnia_claims()))
    assert out == u
    assert u.oidc_identities.filter(issuer=UCZELNIA_ISS, sub="P1").exists()


def test_grace_wiaze_superusera_z_grupami_uprawnieniami_i_pbn(db, settings):
    _privileged_settings(settings)
    u = baker.make(
        "bpp.BppUser",
        email="profesor@uczelnia.example.org",
        is_staff=True,
        is_superuser=True,
        # Wartości bez znaczenia — liczy się tylko to, że pola są NIEPUSTE
        # (w torze bez trybu uprzywilejowanego każde z nich dyskwalifikuje
        # konto). Celowo placeholdery, nie ciągi wyglądające na poświadczenia.
        stary_pbn_token="dummy",
    )
    u.set_password("secret")
    u.groups.add(baker.make("auth.Group"))
    u.save()
    b = _backend()
    assert b._try_grace_bind(b._normalized(_uczelnia_claims())) == u


def test_create_user_wiaze_staff_zamiast_odmawiac(db, settings):
    # Właściwy bug: create_user odmawiał ("konto z tym adresem już istnieje"),
    # bo grace bind odpadał na is_staff i na niezaufanej domenie.
    _privileged_settings(settings)
    u = baker.make("bpp.BppUser", email="profesor@uczelnia.example.org", is_staff=True)
    u.set_unusable_password()
    u.save()
    b = _backend()
    assert b.create_user(b._normalized(_uczelnia_claims())) == u


def test_grace_nie_wiaze_staff_gdy_privileged_wylaczony(db, settings):
    _privileged_settings(settings)
    settings.OIDC_GRACE_BIND_PRIVILEGED = False
    u = baker.make("bpp.BppUser", email="profesor@uczelnia.example.org", is_staff=True)
    u.set_unusable_password()
    u.save()
    b = _backend()
    assert b._try_grace_bind(b._normalized(_uczelnia_claims())) is None


def test_grace_nie_wiaze_staff_bez_listy_domen(db, settings):
    # Blokada wzajemna: sam PRIVILEGED, bez bramki domenowej, nic nie otwiera.
    settings.OIDC_GRACE_BIND_ENABLED = True
    settings.OIDC_GRACE_BIND_PRIVILEGED = True
    settings.OIDC_TRUSTED_EMAIL_DOMAINS = []
    u = baker.make("bpp.BppUser", email="profesor@uczelnia.example.org", is_staff=True)
    u.set_unusable_password()
    u.save()
    b = _backend()
    assert b._try_grace_bind(b._normalized(_uczelnia_claims())) is None


def test_grace_privileged_odmawia_gdy_konto_ma_tozsamosc_w_tym_realmie(db, settings):
    from oidc_integration.models import OIDCIdentity

    _privileged_settings(settings)
    u = baker.make("bpp.BppUser", email="profesor@uczelnia.example.org", is_staff=True)
    u.set_unusable_password()
    u.save()
    OIDCIdentity.objects.create(user=u, issuer=UCZELNIA_ISS, sub="INNY-SUB")
    b = _backend()
    assert b._try_grace_bind(b._normalized(_uczelnia_claims())) is None


def test_grace_privileged_pozwala_gdy_tozsamosc_w_innym_realmie(db, settings):
    from oidc_integration.models import OIDCIdentity

    _privileged_settings(settings)
    u = baker.make("bpp.BppUser", email="profesor@uczelnia.example.org", is_staff=True)
    u.set_unusable_password()
    u.save()
    OIDCIdentity.objects.create(user=u, issuer="https://inny-realm", sub="Z")
    b = _backend()
    assert b._try_grace_bind(b._normalized(_uczelnia_claims())) == u


def test_grace_privileged_odmawia_gdy_dwa_konta_z_tym_adresem(db, settings):
    _privileged_settings(settings)
    for i in range(2):
        u = baker.make(
            "bpp.BppUser",
            username=f"u{i}",
            email="profesor@uczelnia.example.org",
            is_staff=True,
        )
        u.set_unusable_password()
        u.save()
    b = _backend()
    assert b._try_grace_bind(b._normalized(_uczelnia_claims())) is None
