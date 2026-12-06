"""Callback ``setup`` dla ``DaphneProcess`` używany przez
``test_zglos_pdf_grobid.py`` — włącza odczyt PDF (GROBID) w subprocesie
Daphne i podstawia odpowiedzi GROBID-a, CrossRef i PBN (bez sieci).

Osobny, lekki moduł z tego samego powodu co ``_captcha_daphne_setup.py``:
dziecko odtwarza callback, importując jego moduł przed ``django.setup()``,
więc tu nie ma importów Django na poziomie modułu.
"""

#: DOI artykułu, który zna atrapa CrossRef (typ ``journal-article``,
#: licencja Creative Commons).
DOI_ZNANY_CROSSREF = "10.1234/zglos.pdf.z.doi"

#: Ile „myśli” atrapa GROBID-a nad plikiem z ``wolny`` w nazwie.
SEKUNDY_ANALIZY_WOLNEGO_PLIKU = 4


def setup_grobid_daphne():
    """Wykonywane W SUBPROCESIE Daphne, przed startem serwera."""
    from channels_live_server import set_database_connection

    set_database_connection()

    import tempfile
    import time
    from unittest import mock

    from django.conf import settings

    from import_common.grobid import OsobaPdf, parsuj_tei
    from import_common.tests.grobid_tei_przyklad import TEI_ARTYKUL

    # Lista mieszana: autor z bazy (Kowalski) i dwie osoby spoza bazy.
    metadane = parsuj_tei(TEI_ARTYKUL)
    metadane.authors.append(
        OsobaPdf(
            family="Wiśniewski",
            given="Piotr",
            orcid="0000-0002-1825-0097",
            afiliacje=["Instytut Zewnętrzny, Kraków"],
        )
    )

    from copy import deepcopy

    from import_common.grobid import MetadanePdf
    from importer_publikacji.providers import FetchedPublication

    def odczyt_pliku(dane, nazwa="plik.pdf"):
        """Odpowiedź GROBID-a zależna od nazwy pliku (jeden proces Daphne
        obsługuje wszystkie testy):

        * ``…bez-doi…`` — praca bez DOI, czasopisma, ISSN i ISBN,
        * ``…z-doi…`` — artykuł z DOI, który zna atrapa CrossRef,
        * inne — ``metadane`` (DOI, którego CrossRef nie zna).

        ``…wolny…`` w nazwie — GROBID „myśli” kilka sekund (stan
        „Plik wysłany — analizuję…” w przeglądarce).
        """
        if "wolny" in nazwa:
            time.sleep(SEKUNDY_ANALIZY_WOLNEGO_PLIKU)
        if "bez-doi" in nazwa:
            return MetadanePdf(
                title="Praca bez numeru DOI",
                year=2023,
                authors=deepcopy(metadane.authors),
            )
        wynik = deepcopy(metadane)
        if "z-doi" in nazwa:
            wynik.doi = DOI_ZNANY_CROSSREF
        return wynik

    def crossref(doi):
        if doi != DOI_ZNANY_CROSSREF:
            return None
        return FetchedPublication(
            raw_data={},
            title="Zastosowanie metod uczenia maszynowego w bibliometrii",
            doi=doi,
            year=2023,
            publication_type="journal-article",
            license_url="https://creativecommons.org/licenses/by/4.0/",
        )

    settings.GROBID_URL = "http://grobid.invalid:8070"
    settings.ZGLOS_CAPTCHA_ENABLED = False
    # Łatki żyją do końca subprocesu — kończy go ``terminate()`` fikstury.
    mock.patch(
        "zglos_publikacje.pdf_metadane.metadane_z_pdf",
        side_effect=odczyt_pliku,
    ).start()
    # Importer publikacji, dostawca „Plik PDF”.
    mock.patch(
        "importer_publikacji.providers.pdf.metadane_z_pdf",
        side_effect=odczyt_pliku,
    ).start()
    settings.MEDIA_ROOT = tempfile.mkdtemp(prefix="bpp-grobid-daphne-")
    mock.patch(
        "importer_publikacji.zrodla._pobierz_z_crossref", side_effect=crossref
    ).start()
    # Szukanie DOI po tytule (PDF bez DOI) — CrossRef nic nie znajduje.
    mock.patch(
        "zglos_publikacje.rozpoznanie._szukaj_w_crossref", return_value=[]
    ).start()
    mock.patch(
        "importer_publikacji.providers.pbn._get_pbn_client",
        side_effect=ValueError("Brak konfiguracji PBN"),
    ).start()
