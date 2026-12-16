"""Po imporcie z PBN: zamień zaślepki jednostek w pracach na jednostki autorów.

Import z PBN wpisuje autorom tymczasowe jednostki: „Jednostka Domyślna X”
(autor afiliowany do uczelni X) albo obcą jednostkę uczelni X. Ta komenda
podmienia je na jednostkę, w której autor jest zatrudniony.

FD#721 (federacja: kilka uczelni w jednej bazie):

- prawdziwej jednostki (wpisanej przez redaktora albo przez wcześniejszy
  import) komenda NIE zmienia,
- „Jednostka Domyślna X” → jednostka autora na tej samej uczelni X; gdy
  autor nie jest zatrudniony na X, zostaje bez zmian (nie przenosimy pracy
  na inną uczelnię tylko dlatego, że tam jest jego podstawowe miejsce pracy),
- obca jednostka → jednostka autora tylko wtedy, gdy wszystkie jego
  zatrudnienia są na jednej uczelni; przy kilku uczelniach nie da się
  rozstrzygnąć, której dotyczy praca, więc zostawiamy.
"""

from django.db.models import Q
from tqdm import tqdm

from bpp.jednostki_autora import (
    PREFIKS_JEDNOSTKI_DOMYSLNEJ,
    aktualne_jednostki_pracownicze,
    jest_jednostka_domyslna,
    jest_jednostka_pracownicza,
)
from bpp.models import Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor
from pbn_api.management.commands.util import PBNBaseCommand


def _jednostki_autora(autor, cache):
    if autor.pk in cache:
        return cache[autor.pk]
    jednostki = aktualne_jednostki_pracownicze(autor)
    if not jednostki and jest_jednostka_pracownicza(autor.aktualna_jednostka):
        # Brak trwającego zatrudnienia (np. osoba już odeszła) — jak dawniej
        # bierzemy aktualną jednostkę autora.
        jednostki = [autor.aktualna_jednostka]
    cache[autor.pk] = jednostki
    return jednostki


def jednostka_docelowa(wa, cache=None):
    """Jednostka, którą należy wpisać w powiązaniu ``wa``, albo None."""
    obecna = wa.jednostka
    if jest_jednostka_pracownicza(obecna):
        return None

    jednostki = _jednostki_autora(wa.autor, {} if cache is None else cache)
    if not jednostki:
        return None

    if jest_jednostka_domyslna(obecna):
        for jednostka in jednostki:
            if jednostka.uczelnia_id == obecna.uczelnia_id:
                return jednostka
        return None

    # Obca jednostka (nie skupia pracowników).
    if len({j.uczelnia_id for j in jednostki}) != 1:
        return None
    return jednostki[0]


def przypisz(wa, cache=None):
    """Podmień zaślepkę w ``wa``. Zwraca True, gdy zapisano zmianę."""
    docelowa = jednostka_docelowa(wa, cache)
    if docelowa is None or docelowa == wa.jednostka:
        return False
    wa.jednostka = docelowa
    wa.save()
    return True


class Command(PBNBaseCommand):
    help = (
        "Zamienia jednostki domyślne i obce w pracach na jednostki, w których "
        "autor jest zatrudniony (na tej samej uczelni)."
    )

    def handle(self, *args, **kw):
        cache = {}
        zmieniono = 0
        zaslepki = Q(jednostka__skupia_pracownikow=False) | Q(
            jednostka__nazwa__istartswith=PREFIKS_JEDNOSTKI_DOMYSLNEJ
        )
        for klass in Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor:
            qs = (
                klass.objects.filter(zaslepki)
                .exclude(autor__aktualna_jednostka=None)
                .select_related("jednostka", "autor__aktualna_jednostka")
            )
            for wa in tqdm(qs.iterator()):
                if przypisz(wa, cache):
                    zmieniono += 1
        self.stdout.write(f"Zmieniono jednostkę w {zmieniono} powiązaniach.")
