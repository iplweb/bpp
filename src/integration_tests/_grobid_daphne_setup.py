"""Callback ``setup`` dla ``DaphneProcess`` używany przez
``test_zglos_pdf_grobid.py`` — włącza odczyt PDF (GROBID) w subprocesie
Daphne i podstawia odpowiedzi GROBID-a, CrossRef i PBN (bez sieci).

Osobny, lekki moduł z tego samego powodu co ``_captcha_daphne_setup.py``:
dziecko odtwarza callback, importując jego moduł przed ``django.setup()``,
więc tu nie ma importów Django na poziomie modułu.
"""


def setup_grobid_daphne():
    """Wykonywane W SUBPROCESIE Daphne, przed startem serwera."""
    from channels_live_server import set_database_connection

    set_database_connection()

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

    settings.GROBID_URL = "http://grobid.invalid:8070"
    settings.ZGLOS_CAPTCHA_ENABLED = False
    # Łatki żyją do końca subprocesu — kończy go ``terminate()`` fikstury.
    mock.patch(
        "zglos_publikacje.pdf_metadane.metadane_z_pdf",
        return_value=metadane,
    ).start()
    mock.patch(
        "importer_publikacji.zrodla._pobierz_z_crossref", return_value=None
    ).start()
    mock.patch(
        "importer_publikacji.providers.pbn._get_pbn_client",
        side_effect=ValueError("Brak konfiguracji PBN"),
    ).start()
