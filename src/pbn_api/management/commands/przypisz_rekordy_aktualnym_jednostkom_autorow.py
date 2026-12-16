"""Po imporcie z PBN: zamień zaślepki jednostek w pracach na jednostki autorów.

Import z PBN wpisuje autorom tymczasowe jednostki: „Jednostka Domyślna X”
(autor afiliowany do uczelni X) albo obcą jednostkę uczelni X (autor
nieafiliowany do X). Ta komenda podmienia je na jednostkę, w której autor
pracuje.

FD#721 (federacja: kilka uczelni w jednej bazie):

- prawdziwej jednostki (wpisanej przez redaktora albo przez wcześniejszy
  import) komenda NIE zmienia; nie rusza też jednostek Studenci/Doktoranci
  itp. — tylko obcą jednostkę wskazaną w rekordzie uczelni,
- „Jednostka Domyślna X” → jednostka autora na tej samej uczelni X; gdy
  autor nie pracuje na X, zostaje bez zmian (afiliacji do X nie przenosimy
  na inną uczelnię tylko dlatego, że tam jest podstawowe miejsce pracy),
- obca jednostka → jednostka autora tylko wtedy, gdy wszystkie jego
  zatrudnienia są na jednej uczelni. Autor nieafiliowany do X, pracujący
  wyłącznie na Y, dostaje jednostkę Y (jak dotąd). Przy zatrudnieniu na
  kilku uczelniach nie da się rozstrzygnąć, której dotyczy praca — zostaje.
"""

import logging

from django.core.exceptions import ValidationError
from django.db.models import Q
from tqdm import tqdm

from bpp.jednostki_autora import (
    PREFIKS_JEDNOSTKI_DOMYSLNEJ,
    aktualne_jednostki_pracownicze,
    jest_jednostka_pracownicza,
    jest_zaslepka_importu,
)
from bpp.models import (
    Uczelnia,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Zwarte_Autor,
)
from pbn_api.management.commands.util import PBNBaseCommand

logger = logging.getLogger(__name__)


def obce_jednostki_ids():
    """Jednostki obce wskazane w rekordach uczelni."""
    return set(
        Uczelnia.objects.exclude(obca_jednostka=None).values_list(
            "obca_jednostka_id", flat=True
        )
    )


def _jednostki_autora(autor, cache):
    if autor.pk in cache:
        return cache[autor.pk]
    jednostki = aktualne_jednostki_pracownicze(autor)
    if not jednostki and jest_jednostka_pracownicza(autor.aktualna_jednostka):
        # Wyzwalacz nie przelicza aktualnej jednostki, gdy mija data
        # zakończenia pracy — wtedy, jak dawniej, bierzemy ją wprost.
        jednostki = [autor.aktualna_jednostka]
    cache[autor.pk] = jednostki
    return jednostki


def jednostka_docelowa(wa, obce_ids, cache=None):
    """Jednostka, którą należy wpisać w powiązaniu ``wa``, albo None."""
    obecna = wa.jednostka
    zaslepka = jest_zaslepka_importu(obecna)
    if not zaslepka and obecna.pk not in obce_ids:
        return None

    jednostki = _jednostki_autora(wa.autor, {} if cache is None else cache)
    if not jednostki:
        return None

    if zaslepka:
        for jednostka in jednostki:
            if jednostka.uczelnia_id == obecna.uczelnia_id:
                return jednostka
        return None

    # Liczymy uczelnie ze WSZYSTKICH zatrudnień — także w jednostkach, które
    # nie przyjmują afiliacji; inaczej autor dwóch uczelni wyglądałby na
    # pracownika jednej.
    uczelnie = {
        j.uczelnia_id
        for j in aktualne_jednostki_pracownicze(wa.autor, tylko_afiliujace=False)
    } or {j.uczelnia_id for j in jednostki}
    if len(uczelnie) != 1:
        return None
    return jednostki[0]


def przypisz(wa, obce_ids, cache=None):
    """Podmień zaślepkę w ``wa``. Zwraca True, gdy zapisano zmianę."""
    docelowa = jednostka_docelowa(wa, obce_ids, cache)
    if docelowa is None or docelowa == wa.jednostka:
        return False
    stara = wa.jednostka
    wa.jednostka = docelowa
    try:
        wa.save()
    except ValidationError as e:
        # Jeden rekord z niespójnymi danymi (np. brak dyscypliny autora na
        # rok) nie może zatrzymać całego kroku po imporcie.
        logger.warning(
            "Nie zmieniono jednostki %s -> %s w powiązaniu %s (%s): %s",
            stara,
            docelowa,
            wa.pk,
            wa._meta.label,
            e,
        )
        wa.jednostka = stara
        return False
    return True


class Command(PBNBaseCommand):
    help = (
        "Zamienia jednostki domyślne i obce w pracach na jednostki, w których "
        "autor pracuje (FD#721: z poszanowaniem uczelni pracy)."
    )

    def handle(self, *args, **kw):
        cache = {}
        obce_ids = obce_jednostki_ids()
        zmieniono = 0
        kandydaci = Q(jednostka_id__in=obce_ids) | Q(
            jednostka__nazwa__istartswith=PREFIKS_JEDNOSTKI_DOMYSLNEJ
        )
        for klass in Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor:
            qs = (
                klass.objects.filter(kandydaci)
                .exclude(autor__aktualna_jednostka=None)
                .select_related(
                    "jednostka__uczelnia",
                    "autor__aktualna_jednostka__rodzaj",
                )
            )
            for wa in tqdm(qs.iterator()):
                if przypisz(wa, obce_ids, cache):
                    zmieniono += 1
        self.stdout.write(f"Zmieniono jednostkę w {zmieniono} powiązaniach.")
