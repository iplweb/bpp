"""``BPP_Baker`` nie losuje tekstu zawierającego „csrf”.

Taki tekst na stronie wyłącza zapis do cache'a publicznego (bezpiecznik
``_ZAWIERA_CSRF``), przez co testy oczekujące ``X-BPP-Cache: HIT`` padały
losowo (np. ``test_znaczek_doi_wlaczenie_uniewaznia_cache``).
"""

from django.db.models import CharField
from model_bakery import baker, generators
from model_bakery.random_gen import gen_string

from bpp.models import Tytul


def test_bpp_baker_losuje_od_nowa_tekst_z_csrf(monkeypatch):
    wywolania = []

    def generator(max_length):
        wywolania.append(max_length)
        return "xCsRfx" if len(wywolania) % 2 else "czysty"

    generator.required = gen_string.required
    monkeypatch.setitem(generators.user_mapping, CharField, generator)

    tytul = baker.prepare(Tytul)

    assert tytul.nazwa == "czysty"
    assert tytul.skrot == "czysty"
    assert len(wywolania) % 2 == 0
