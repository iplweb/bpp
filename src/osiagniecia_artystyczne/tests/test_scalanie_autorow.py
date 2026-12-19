"""FD 697: scalanie duplikatów autorów przenosi osiągnięcia artystyczne."""

import pytest
from model_bakery import baker

from deduplikator_autorow.utils.merge import _transfer_osiagniec_artystycznych


@pytest.mark.django_db
def test_transfer_osiagniec_artystycznych(autor, zrob_osiagniecie):
    duplikat = baker.make("bpp.Autor", nazwisko="Wajda")
    tylko_duplikat = zrob_osiagniecie(duplikat, tytul="A")
    obaj = zrob_osiagniecie(autor, tytul="B")
    obaj.autorzy_set.create(autor=duplikat, kolejnosc=1)
    wyniki = {"updated_records": [], "total_updated": 0}

    _transfer_osiagniec_artystycznych(autor, duplikat, wyniki)

    assert [a.autor for a in tylko_duplikat.autorzy_set.all()] == [autor]
    assert [a.autor for a in obaj.autorzy_set.all()] == [autor]
    assert wyniki["total_updated"] == 1
    assert not duplikat.osiagniecia_artystyczne_set.exists()
