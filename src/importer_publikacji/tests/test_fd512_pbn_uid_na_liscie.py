"""Lista autorów w kreatorze: PBN UID pod ORCID-em (dane dostawcy i autor BPP)."""

import pytest
from django.template.loader import render_to_string
from model_bakery import baker

from importer_publikacji.models import ImportedAuthor

ORCID = "0000-0002-1825-0097"


def _wiersz(**dane):
    autor = baker.make(ImportedAuthor, order=0, family_name="Nowak", **dane)
    return render_to_string(
        "importer_publikacji/partials/author_row.html",
        {"author": autor, "session": autor.session},
    )


@pytest.mark.django_db
def test_pbn_uid_pod_orcid():
    html = _wiersz(orcid=ORCID, pbn_uid="5e70918b878c28a04790f03a")
    assert html.index(ORCID) < html.index("PBN UID: 5e70918b878c28a04790f03a")


@pytest.mark.django_db
def test_sam_pbn_uid_bez_orcid():
    assert "PBN UID: 5e70918b878c28a04790f03a" in _wiersz(
        orcid="", pbn_uid="5e70918b878c28a04790f03a"
    )


@pytest.mark.django_db
def test_bez_pbn_uid_nic_nie_pokazuje():
    assert "PBN UID" not in _wiersz(orcid=ORCID, pbn_uid="")


@pytest.mark.django_db
def test_dopasowany_autor_bpp():
    osoba = baker.make("pbn_api.Scientist")
    autor = baker.make("bpp.Autor", orcid=ORCID, pbn_uid=osoba)
    html = _wiersz(orcid="", pbn_uid="", matched_autor=autor)
    assert html.index(f"ORCID: {ORCID}") < html.index(f"PBN UID: {osoba.pk}")
