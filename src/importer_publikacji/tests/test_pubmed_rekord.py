"""PubMed ID i PMC ID z dostawcy PubMed trafiają do tworzonego rekordu."""

from types import SimpleNamespace

import pytest

from importer_publikacji.providers.pubmed import publikacja_z_xml
from importer_publikacji.tasks import _store_normalized_data
from importer_publikacji.views import _create_publication

from ._pubmed_provider_samples import ARTYKUL_XML, PMCID, PMID
from .test_views_create_publication import _make_session_for_publication


def test_store_normalized_data_zapisuje_identyfikatory_pubmed():
    session = SimpleNamespace(raw_data=None, normalized_data=None)

    _store_normalized_data(session, publikacja_z_xml(ARTYKUL_XML))

    assert session.normalized_data["pubmed_id"] == int(PMID)
    assert session.normalized_data["pmc_id"] == PMCID
    assert session.normalized_data["original_title"]


@pytest.mark.django_db
def test_create_publication_ustawia_pubmed_id_i_pmc_id(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
):
    session = _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )
    session.provider_name = "PubMed"
    session.normalized_data["pubmed_id"] = int(PMID)
    session.normalized_data["pmc_id"] = PMCID
    session.save()

    record = _create_publication(session)
    record.refresh_from_db()

    assert record.pubmed_id == int(PMID)
    assert record.pmc_id == PMCID


@pytest.mark.django_db
def test_create_publication_bez_pubmed_zostawia_puste_pola(
    importer_user,
    jezyki,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
):
    session = _make_session_for_publication(
        importer_user,
        jezyki,
        charaktery_formalne,
        typy_kbn,
        statusy_korekt,
        typy_odpowiedzialnosci,
    )

    record = _create_publication(session)

    assert record.pubmed_id is None
    assert record.pmc_id == ""
