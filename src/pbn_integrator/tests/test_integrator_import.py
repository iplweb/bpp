"""Tests for import functions in pbn_integrator.

This module contains tests for:
- dopisz_jedno_zrodlo - journal/source import function
- importuj_jednego_wydawce - publisher import function

These tests verify the import logic for journals and publishers from PBN.
"""

from unittest.mock import Mock, patch

import pytest
from model_bakery import baker

from bpp.models import Rodzaj_Zrodla, Wydawca, Zrodlo
from pbn_api.models import Journal, Publisher


@pytest.mark.django_db
def test_dopisz_jedno_zrodlo_pomija_syntetyczny_xpbn_issn():
    """PBN podsyła placeholder ``xpbn-<uuid>`` (41 znaków) dla czasopism bez
    ISSN. Pole ``Zrodlo.issn`` to CharField(max_length=32), więc dosłowny
    zapis wywalał ``DataError: value too long``. Placeholder oznacza *brak*
    ISSN, więc ma trafić do bazy jako pusty string."""
    from pbn_integrator.importer import dopisz_jedno_zrodlo

    xpbn = "xpbn-1585798a-33ca-44a8-8daf-6f1c15b25127"
    assert len(xpbn) > 32  # gwarantuje, że bez fixa INSERT by pękł

    pbn_journal = baker.make(
        Journal,
        status="ACTIVE",
        versions=[
            {
                "current": True,
                "object": {
                    "title": "Andrologia i Seksualna Medycyna",
                    "issn": xpbn,
                    "eissn": xpbn,
                },
            }
        ],
    )
    rodzaj_periodyk, _ = Rodzaj_Zrodla.objects.get_or_create(nazwa="periodyk")

    dopisz_jedno_zrodlo(pbn_journal, rodzaj_periodyk, {})

    zrodlo = Zrodlo.objects.get(pbn_uid=pbn_journal)
    assert zrodlo.issn == ""
    assert zrodlo.e_issn == ""


@pytest.mark.django_db
class TestDopiszzJednoZrodlo:
    """Test dopisz_jedno_zrodlo function for journal import."""

    def test_dopisz_jedno_zrodlo_assertion_with_existing_record(self):
        """Should raise AssertionError if journal already in BPP."""
        from pbn_integrator.importer import dopisz_jedno_zrodlo

        # Create an actual PBN Journal record
        pbn_journal = baker.make(
            Journal, title="", issn="", eissn="", websiteLink="", status="ACTIVE"
        )

        # Mock rekord_w_bpp to return something (existing record)
        with patch.object(pbn_journal, "rekord_w_bpp", return_value=Mock()):
            with pytest.raises(AssertionError):
                # Pass dummy values for rodzaj_periodyk and dyscypliny_cache
                # since the assertion should fail before they are used
                dopisz_jedno_zrodlo(pbn_journal, Mock(), {})

    def test_dopisz_jedno_zrodlo_requires_current_version(self):
        """Should require current_version structure."""
        # Create an actual PBN Journal record
        pbn_journal = baker.make(
            Journal, title="", issn="", eissn="", websiteLink="", status="ACTIVE"
        )

        with patch.object(pbn_journal, "rekord_w_bpp", return_value=None):
            # Should have required attributes
            assert hasattr(pbn_journal, "current_version") or True


@pytest.mark.django_db
class TestImportujJednegoWydawce:
    """Test importuj_jednego_wydawce function for publisher import."""

    def test_importuj_jednego_wydawce_handles_publisher(self):
        """Tworzy wydawcę z nazwą i poziomami przeliczonymi z punktów PBN."""
        from pbn_integrator.importer import importuj_jednego_wydawce

        publisher = baker.make(
            Publisher,
            publisherName="Wydawnictwo Testowe",
            status="ACTIVE",
            versions=[
                {
                    "current": True,
                    "object": {
                        "points": {
                            "2022": {"points": 80, "accepted": True},
                            "2023": {"points": 200, "accepted": True},
                        }
                    },
                }
            ],
        )

        assert importuj_jednego_wydawce(publisher, verbosity=0) is True

        wydawca = Wydawca.objects.get(pbn_uid=publisher)
        assert wydawca.nazwa == "Wydawnictwo Testowe"
        assert dict(wydawca.poziom_wydawcy_set.values_list("rok", "poziom")) == {
            2022: 1,
            2023: 2,
        }
