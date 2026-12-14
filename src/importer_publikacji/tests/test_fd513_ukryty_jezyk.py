"""FD#513: importer a UKRYTY język.

Po masowym ukryciu języków źródło (CrossRef, autodetekcja) może wskazać
język, którego nie ma na liście wyboru kroku „Weryfikacja”. Dawniej pole
„Język” zostawało wtedy puste bez słowa wyjaśnienia."""

import pytest
from django.contrib.admin.models import LogEntry
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jezyk, Typ_KBN
from importer_publikacji.models import ImportSession
from importer_publikacji.views.publikacja import _create_publication, _resolve_jezyk


def _jezyk(skrot, **kw):
    return baker.make(Jezyk, nazwa=f"język {skrot}", skrot=skrot, **kw)


@pytest.fixture
def bez_kodu_xq(db):
    Jezyk.objects.filter(kod_bcp47__istartswith="xq").delete()
    Jezyk.objects.filter(skrot_crossref="xq").delete()


def test_ukryty_ze_skrotem_nie_przeslania_widocznego_z_kodem_bcp47(bez_kodu_xq):
    """Importer szuka najpierw wśród WIDOCZNYCH po obu polach."""
    _jezyk("t-uk", skrot_crossref="xq", kod_bcp47="", widoczny=False)
    widoczny = _jezyk("t-wi", skrot_crossref=None, kod_bcp47="xq", widoczny=True)
    assert _resolve_jezyk("xq") == widoczny


def test_krok_weryfikacji_wyjasnia_ukryty_jezyk(
    importer_client, importer_user, bez_kodu_xq
):
    ukryty = _jezyk("t-uk", kod_bcp47="xq", widoczny=False)
    assert _resolve_jezyk("xq") == ukryty  # jedyny pasujący
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/fd513",
        raw_data={},
        normalized_data={"title": "Test", "doi": None, "year": 2024},
        status=ImportSession.Status.FETCHED,
        jezyk=ukryty,
    )

    resp = importer_client.get(
        reverse("importer_publikacji:klasyfikacja", kwargs={"session_id": session.pk})
    )
    assert resp.status_code == 200
    tresc = resp.content.decode()
    assert f"Źródło podaje język „{ukryty.nazwa}”" in tresc
    assert "POKAZANY" in tresc
    # Ukryty język jest na liście wyboru i jest wybrany; inne ukryte — nie.
    form = resp.context["form"]
    assert ukryty in form.fields["jezyk"].queryset
    assert form["jezyk"].value() == ukryty.pk
    assert _jezyk("t-in", widoczny=False) not in form.fields["jezyk"].queryset.all()
    # Samo obejrzenie kroku niczego nie zmienia.
    ukryty.refresh_from_db()
    assert not ukryty.widoczny


def test_krok_weryfikacji_bez_komunikatu_dla_widocznego_jezyka(
    importer_client, importer_user, bez_kodu_xq
):
    widoczny = _jezyk("t-wi", kod_bcp47="xq", widoczny=True)
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/fd513b",
        raw_data={},
        normalized_data={"title": "Test", "doi": None, "year": 2024},
        status=ImportSession.Status.FETCHED,
        jezyk=widoczny,
    )
    resp = importer_client.get(
        reverse("importer_publikacji:klasyfikacja", kwargs={"session_id": session.pk})
    )
    assert resp.status_code == 200
    assert "Źródło podaje język" not in resp.content.decode()


@pytest.mark.parametrize(
    "ten_jezyk,ustawienie,pokazany",
    [(True, True, True), (True, False, False), (False, True, False)],
)
def test_utworzenie_rekordu_pokazuje_uzyty_ukryty_jezyk(
    importer_client,
    importer_user,
    bez_kodu_xq,
    charaktery_formalne,
    typy_kbn,
    statusy_korekt,
    typy_odpowiedzialnosci,
    uczelnia,
    ten_jezyk,
    ustawienie,
    pokazany,
):
    """Krok weryfikacji przyjmuje ukryty język ze źródła, a utworzenie
    rekordu go pokazuje; wybór innego zostawia go ukrytym."""
    uczelnia.pokazuj_ukryty_jezyk_po_uzyciu = ustawienie
    uczelnia.save()
    ukryty = _jezyk("t-uk", kod_bcp47="xq", widoczny=False)
    widoczny = _jezyk("t-wi", widoczny=True)
    session = ImportSession.objects.create(
        created_by=importer_user,
        provider_name="CrossRef",
        identifier="10.1234/fd513c",
        uczelnia=uczelnia,
        raw_data={},
        normalized_data={"title": "Test", "doi": None, "year": 2024},
        status=ImportSession.Status.FETCHED,
        jezyk=ukryty,
    )
    krok = importer_client.get(
        reverse("importer_publikacji:klasyfikacja", kwargs={"session_id": session.pk})
    ).content.decode()
    assert ("zostanie on z powrotem POKAZANY" in krok) is ustawienie
    assert ("pozostanie on UKRYTY" in krok) is not ustawienie
    resp = importer_client.post(
        reverse("importer_publikacji:verify", kwargs={"session_id": session.pk}),
        {
            "rodzaj_rekordu": ImportSession.RodzajRekordu.CIAGLE,
            "rok": "2024",
            "charakter_formalny": charaktery_formalne["AC"].pk,
            "typ_kbn": Typ_KBN.objects.get(skrot="PO").pk,
            "jezyk": (ukryty if ten_jezyk else widoczny).pk,
        },
    )
    assert resp.status_code == 200
    session.refresh_from_db()
    assert session.status == ImportSession.Status.VERIFIED
    ukryty.refresh_from_db()
    assert not ukryty.widoczny  # dopiero utworzenie rekordu pokazuje

    session.zrodlo = baker.make("bpp.Zrodlo")
    session.save()
    record = _create_publication(session)

    assert record.jezyk == (ukryty if ten_jezyk else widoczny)
    ukryty.refresh_from_db()
    assert ukryty.widoczny is pokazany
    assert (
        LogEntry.objects.filter(
            object_id=str(ukryty.pk), change_message__contains="Pokazano ukryty język"
        ).exists()
        is pokazany
    )
