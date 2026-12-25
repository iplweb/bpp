"""Plik weryfikacyjny Google Search Console (kod uczelni i kod serwera)."""

import pytest
from django.core.exceptions import ValidationError

KOD_1 = "aaaa1111bbbb2222"
KOD_2 = "cccc3333dddd4444"
KOD_SERWERA = "eeee5555ffff6666"


def _get(client, kod, host="uczelnia1.localhost"):
    return client.get(f"/google{kod}.html", HTTP_HOST=host)


@pytest.fixture
def bez_kodu_serwera(settings):
    settings.ALLOWED_HOSTS = ["*"]
    settings.WEBMASTER_VERIFICATION = {"google": ""}


@pytest.mark.django_db
@pytest.mark.parametrize("wpis", [KOD_1, f"google{KOD_1}.html", f"google{KOD_1}"])
def test_kod_z_ustawien_uczelni(client, bez_kodu_serwera, uczelnia1, wpis):
    uczelnia1.google_verification_code = wpis
    uczelnia1.full_clean(exclude=["obca_jednostka"])
    uczelnia1.save()

    res = _get(client, KOD_1)
    assert res.status_code == 200
    assert res.content.decode().strip() == (
        f"google-site-verification: google{KOD_1}.html"
    )
    assert _get(client, KOD_2).status_code == 404


@pytest.mark.django_db
def test_kazda_uczelnia_ma_wlasny_kod(client, bez_kodu_serwera, uczelnia1, uczelnia2):
    for uczelnia, kod in [(uczelnia1, KOD_1), (uczelnia2, KOD_2)]:
        uczelnia.google_verification_code = kod
        uczelnia.save()

    assert _get(client, KOD_1).status_code == 200
    assert _get(client, KOD_2).status_code == 404
    assert _get(client, KOD_2, "uczelnia2.localhost").status_code == 200
    assert _get(client, KOD_1, "uczelnia2.localhost").status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("kod_uczelni", ["", KOD_1])
def test_kod_serwera_dziala_zawsze(
    client, settings, bez_kodu_serwera, uczelnia1, kod_uczelni
):
    settings.WEBMASTER_VERIFICATION = {"google": KOD_SERWERA}
    uczelnia1.google_verification_code = kod_uczelni
    uczelnia1.save()

    assert _get(client, KOD_SERWERA).status_code == 200
    assert _get(client, KOD_1).status_code == (200 if kod_uczelni else 404)


@pytest.mark.django_db
def test_bez_uczelni_dziala_kod_serwera(client, settings, bez_kodu_serwera):
    settings.WEBMASTER_VERIFICATION = {"google": KOD_SERWERA}
    assert _get(client, KOD_SERWERA).status_code == 200


@pytest.mark.django_db
def test_bledny_kod_odrzucony(uczelnia1):
    uczelnia1.google_verification_code = "<meta name=google>"
    with pytest.raises(ValidationError) as blad:
        uczelnia1.clean_fields(exclude=["obca_jednostka"])
    assert "google_verification_code" in blad.value.message_dict
