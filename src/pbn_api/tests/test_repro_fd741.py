"""FD#741 (UAFM): słowa kluczowe i data udostępnienia OA.

1. Słowa kluczowe nie trafiały do PBN przy wysyłce bez oświadczeń (ścieżka
   repozytorium, uczelnia z ``pbn_wysylaj_bez_oswiadczen``): konwersja JSON-a
   w ``pbn-client`` (do 0.2.5) zdejmowała ``languageData`` i przenosiła do
   root tylko streszczenia.
2. Data udostępnienia OA z PBN o dzień wcześniej. PBN zapisuje datę dzienną
   jako północ czasu polskiego w UTC: 20 grudnia 2025 przychodzi jako
   ``"2025-12-19T23:00:00Z"``. „Wzbogać z PBN” i import z PBN ucinały napis
   do daty i pokazywały/zapisywały 19.12.2025, choć strona PBN pokazuje
   20 gru 2025.
"""

import datetime

import pytest
from model_bakery import baker

from bpp.models import Tryb_OpenAccess_Wydawnictwo_Ciagle
from importer_publikacji.openaccess_pbn import data_udostepnienia
from pbn_api.daty import data_z_pbn
from pbn_integrator.importer.helpers import importuj_openaccess

#: Blok ``openAccess`` z bieżącej wersji rekordu z FD#741 (UAFM, rekord 9232).
OA_FD741 = {
    "mode": "OPEN_JOURNAL",
    "license": "CC_BY",
    "releaseDate": "2025-12-19T23:00:00Z",
    "textVersion": "FINAL_PUBLISHED",
    "releaseDateMode": "AT_PUBLICATION",
}


@pytest.mark.parametrize(
    "wartosc,oczekiwana",
    [
        # Zima (CET, UTC+1) — przypadek ze zgłoszenia.
        ("2025-12-19T23:00:00Z", datetime.date(2025, 12, 20)),
        # Lato (CEST, UTC+2).
        ("2025-06-19T22:00:00Z", datetime.date(2025, 6, 20)),
        ("2025-12-19T23:00:00.000Z", datetime.date(2025, 12, 20)),
        ("2025-12-19T23:00:00+00:00", datetime.date(2025, 12, 20)),
        # Strażnicy: starsze zapisy PBN nadal dają ten sam dzień.
        ("2025-12-20T00:00:00Z", datetime.date(2025, 12, 20)),
        ("2025-12-20", datetime.date(2025, 12, 20)),
        ("2021-05-10T00:00:00", datetime.date(2021, 5, 10)),
        ("1970-01-01T00:33:45Z", datetime.date(1970, 1, 1)),
    ],
)
def test_data_z_pbn(wartosc, oczekiwana):
    assert data_z_pbn(wartosc) == oczekiwana


def test_data_z_pbn_nieprawidlowa():
    with pytest.raises(ValueError):
        data_z_pbn("2025-13-45T00:00:00Z")


def test_wzbogacanie_pokazuje_date_jak_w_pbn():
    """Reprodukcja: „Wzbogać z PBN” pokazywało 19.12.2025."""
    assert data_udostepnienia(OA_FD741) == (datetime.date(2025, 12, 20), None, None)


@pytest.mark.django_db
def test_import_z_pbn_zapisuje_date_jak_w_pbn():
    rekord = baker.make("bpp.Wydawnictwo_Ciagle", adnotacje="", tytul="")
    pbn_json = {"openAccess": {"releaseDate": "2025-12-19T23:00:00Z"}}

    importuj_openaccess(
        rekord,
        pbn_json,
        klasa_bazowa_tryb_dostepu=Tryb_OpenAccess_Wydawnictwo_Ciagle,
    )

    assert rekord.openaccess_data_opublikowania == datetime.date(2025, 12, 20)


# --- 1. słowa kluczowe przy wysyłce bez oświadczeń --------------------------


@pytest.mark.django_db
def test_wysylka_bez_oswiadczen_zawiera_slowa_kluczowe(
    pbn_client, pbn_wydawnictwo_zwarte_z_autorem_z_dyscyplina, uczelnia
):
    """Reprodukcja: rekord z samymi „Słowami kluczowymi -- język angielski”
    wysłany do PBN bez oświadczeń — w payloadzie nie było słów kluczowych."""
    pub = pbn_wydawnictwo_zwarte_z_autorem_z_dyscyplina
    uczelnia.pbn_wysylaj_bez_oswiadczen = True
    uczelnia.save()
    pub.autorzy_set.all().update(dyscyplina_naukowa=None)
    pub.slowa_kluczowe_eng = ["older adults", "healthcare costs", "public health"]
    pub.save()

    js, bez_oswiadczen = pbn_client._prepare_publication_json(
        pub, export_pk_zero=None, always_affiliate_to_uid=None
    )

    assert bez_oswiadczen is True
    assert "languageData" not in js
    assert js["keywords"] == [
        {
            "keywords": ["older adults", "healthcare costs", "public health"],
            "lang": "eng",
        }
    ]


# --- podgląd rekordów z datą o dzień wcześniejszą (polecenie) ---------------


def _rekord_z_pbn(data_bpp, release_date, mongo_id):
    pub = baker.make(
        "pbn_api.Publication",
        mongoId=mongo_id,
        versions=[
            {
                "current": True,
                "object": {"openAccess": {**OA_FD741, "releaseDate": release_date}},
            }
        ],
    )
    return baker.make(
        "bpp.Wydawnictwo_Ciagle",
        adnotacje="",
        tytul_oryginalny=f"Praca {mongo_id}",
        rok=2025,
        pbn_uid=pub,
        openaccess_data_opublikowania=data_bpp,
    )


@pytest.mark.django_db
def test_polecenie_pokazuje_tylko_date_przesunieta_o_dzien():
    from io import StringIO

    from django.core.management import call_command

    from pbn_api.management.commands.pbn_data_oa_o_dzien_wczesniej import (
        rekordy_z_przesunieta_data,
    )

    zla = _rekord_z_pbn(datetime.date(2025, 12, 19), "2025-12-19T23:00:00Z", "a1")
    # Strażnicy: data zgodna z PBN, starszy zapis PBN bez przesunięcia,
    # inna (nie o dzień) różnica — tych polecenie nie pokazuje.
    _rekord_z_pbn(datetime.date(2025, 12, 20), "2025-12-19T23:00:00Z", "a2")
    _rekord_z_pbn(datetime.date(2025, 12, 20), "2025-12-20T00:00:00Z", "a3")
    _rekord_z_pbn(datetime.date(2025, 11, 1), "2025-12-19T23:00:00Z", "a4")

    wynik = list(rekordy_z_przesunieta_data())

    assert wynik == [
        (zla, datetime.date(2025, 12, 19), datetime.date(2025, 12, 20))
    ]

    out = StringIO()
    call_command("pbn_data_oa_o_dzien_wczesniej", stdout=out, stderr=StringIO())
    assert f";{zla.pk};2025;a1;19.12.2025;20.12.2025;Praca a1" in out.getvalue()
