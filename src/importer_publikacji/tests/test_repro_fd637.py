"""FD 637 — krok „Punktacja" importera uwzględnia zwiększenie HST.

Redakcja monografii u wydawcy z poziomu I, wszyscy redaktorzy z dyscyplin
HST: importer sugerował 20 pkt, a kalkulator slotów przy zapisie wymagał
40 pkt. Teraz sugestia to 40 pkt; przy autorach HST i nie-HST zostaje
punktacja bazowa (20 pkt) z ostrzeżeniem.
"""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp import const

ROK = 2024


@pytest.fixture
def _sesja_redakcji(importer_user, charaktery_formalne):
    from bpp.models import Wydawca
    from importer_publikacji.models import ImportSession

    wydawca = baker.make(Wydawca)
    wydawca.poziom_wydawcy_set.create(rok=ROK, poziom=1)
    return ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1/fd637",
        raw_data={},
        normalized_data={"year": ROK, "title": "T", "authors": []},
        wydawca=wydawca,
        charakter_formalny=charaktery_formalne["KSP"],
        jest_wydawnictwem_zwartym=True,
        status=ImportSession.Status.AUTHORS_MATCHED,
    )


def _dodaj_redaktora(sesja, order, dyscyplina):
    from bpp.models import Autor
    from importer_publikacji.models import ImportedAuthor

    return ImportedAuthor.objects.create(
        session=sesja,
        order=order,
        family_name=f"Redaktor{order}",
        matched_autor=baker.make(Autor),
        matched_dyscyplina=dyscyplina,
        typ_ogolny=const.TO_REDAKTOR,
    )


def _pobierz_krok(client, sesja):
    url = reverse("importer_publikacji:punktacja", args=[sesja.pk])
    resp = client.get(url, HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    return resp


@pytest.mark.django_db
def test_repro_fd637_redakcja_hst_poziom_I_sugeruje_40(
    _sesja_redakcji, importer_client, dyscyplina1_hst
):
    _dodaj_redaktora(_sesja_redakcji, 0, dyscyplina1_hst)

    resp = _pobierz_krok(importer_client, _sesja_redakcji)

    assert resp.context["sugestia"].punkty == 40
    assert resp.context["form"].initial["punkty_kbn"] == 40
    assert "zwiększenie z 20 pkt do 40 pkt" in resp.content.decode()
    assert not resp.context["ostrzezenie_hst"]


@pytest.mark.django_db
def test_fd637_redakcja_bez_hst_sugeruje_20(
    _sesja_redakcji, importer_client, dyscyplina2
):
    _dodaj_redaktora(_sesja_redakcji, 0, dyscyplina2)

    resp = _pobierz_krok(importer_client, _sesja_redakcji)

    assert resp.context["sugestia"].punkty == 20
    assert not resp.context["punktacja_hst"]
    assert not resp.context["ostrzezenie_hst"]


@pytest.mark.django_db
def test_fd637_redakcja_hst_oraz_nie_hst_sugeruje_bazowe_z_ostrzezeniem(
    _sesja_redakcji, importer_client, dyscyplina1_hst, dyscyplina2
):
    _dodaj_redaktora(_sesja_redakcji, 0, dyscyplina1_hst)
    _dodaj_redaktora(_sesja_redakcji, 1, dyscyplina2)

    resp = _pobierz_krok(importer_client, _sesja_redakcji)

    assert resp.context["sugestia"].punkty == 20
    assert not resp.context["punktacja_hst"]
    assert resp.context["ostrzezenie_hst"]
    assert "punktację" in resp.content.decode()
