"""Global search functions for autocomplete views."""

from django.db.models import Q
from django.db.models.aggregates import Count

from bpp import const
from bpp.models import Jednostka
from bpp.models.autor import Autor
from bpp.models.zrodlo import Zrodlo
from pbn_api.models import Journal, Publication, Scientist

AUTOR_ONLY = (
    "pk",
    "nazwisko",
    "imiona",
    "poprzednie_nazwiska",
    "pokazuj_poprzednie_nazwiska",
    "tytul__skrot",
    "aktualna_funkcja__nazwa",
    "aktualna_funkcja__pokazuj_za_nazwiskiem",
    "pseudonim",
)

AUTOR_SELECT_RELATED = "tytul", "aktualna_funkcja"


def jest_czyms(s, dlugosc):
    """Check if string has exact length and no spaces."""
    if s is not None:
        if len(s) == dlugosc and s.find(" ") == -1:
            return True
    return False


def jest_orcid(s):
    """Check if string looks like an ORCID."""
    return jest_czyms(s, const.ORCID_LEN)


def jest_pbn_uid(s):
    """Check if string looks like a PBN UID."""
    return jest_czyms(s, const.PBN_UID_LEN)


def globalne_wyszukiwanie_autora(
    querysets, q, uczelnia=None, tylko_wyszukiwalni=False, ze_skrotem_uczelni=False
):
    """Add author search querysets.

    Gdy podano ``uczelnia`` (multi-hosted, publiczny global-search), zawęża do
    autorów związanych z uczelnią obecnie LUB w przeszłości (zakres
    ``AutorQuerySet.kiedykolwiek_zwiazani``). ``uczelnia=None`` → globalnie
    (admin search): tu None znaczy „bez zawężenia", więc NIE delegujemy go do
    metody (która fail-closuje na None), tylko zwracamy qs bez zmian.

    ``tylko_wyszukiwalni=True`` (publiczne wyszukiwanie, odbiorca spoza
    redakcji) pomija autorów z ``pokazuj_w_wyszukiwaniu=False``.

    ``ze_skrotem_uczelni=True`` dociąga skrót uczelni aktualnej jednostki
    (etykieta „Jan Kowalski (UAFM)”, FD#706) jednym JOIN-em.
    """

    def _scope(qs):
        if ze_skrotem_uczelni:
            qs = qs.select_related("aktualna_jednostka__uczelnia").only(
                *AUTOR_ONLY, "aktualna_jednostka__uczelnia__skrot"
            )
        if tylko_wyszukiwalni:
            qs = qs.filter(pokazuj_w_wyszukiwaniu=True)
        if uczelnia is None:
            return qs
        return qs.kiedykolwiek_zwiazani(uczelnia)

    if jest_orcid(q):
        querysets.append(
            _scope(
                Autor.objects.filter(orcid__icontains=q)
                .only(*AUTOR_ONLY)
                .select_related(*AUTOR_SELECT_RELATED)
            )
        )

    if jest_pbn_uid(q):
        querysets.append(
            _scope(
                Autor.objects.filter(pbn_uid_id=q)
                .only(*AUTOR_ONLY)
                .select_related("tytul")
            )
        )

    # Sortowanie pomocnicze po „dorobku" autora. Liczymy autorstwa przez
    # through-model z ``filter=Q(…__deleted_at__isnull=True)`` — agregat po
    # relacji idzie JOIN-em po SUROWEJ tabeli ``bpp_wydawnictwo_ciagle_autor``
    # i managera soft-delete nie pyta, więc bez predykatu husk autora
    # (wszystkie autorstwa skasowane) trzymałby swoją pozycję w podpowiedziach.
    # Ta sama zasada co w ``AutorManager.fulltext_annotate``.
    querysets.append(
        _scope(
            Autor.objects.fulltext_filter(q)
            .annotate(
                liczba_autorstw=Count(
                    "wydawnictwo_ciagle_autor",
                    filter=Q(wydawnictwo_ciagle_autor__rekord__deleted_at__isnull=True),
                )
            )
            .only(*AUTOR_ONLY)
            .select_related(*AUTOR_SELECT_RELATED)
            .order_by("-search__rank", "-liczba_autorstw")
        )
    )


def globalne_wyszukiwanie_jednostki(querysets, s, uczelnia=None):
    """Add unit search querysets.

    Gdy podano ``uczelnia`` (multi-hosted, publiczny global-search), zawęża
    jednostki po FK ``uczelnia``. ``None`` → globalnie (admin search).
    """

    def _fun(qry):
        qry = qry.only("pk", "nazwa", "nazwa_en", "wydzial__skrot").select_related(
            "wydzial"
        )
        if uczelnia is not None:
            qry = qry.filter(uczelnia=uczelnia)
        return qry

    querysets.append(_fun(Jednostka.objects.fulltext_filter(s)))

    if jest_pbn_uid(s):
        querysets.append(_fun(Jednostka.objects.filter(pbn_uid_id=s)))


def globalne_wyszukiwanie_zrodla(querysets, s):
    """Add source search querysets."""

    def _fun(qry):
        return qry.only("pk", "nazwa", "poprzednia_nazwa")

    rezultaty = Zrodlo.objects.fulltext_filter(s, normalization=8).order_by(
        "-search__rank", "nazwa"
    )
    querysets.append(_fun(rezultaty))

    if jest_pbn_uid(s):
        querysets.append(_fun(Zrodlo.objects.filter(pbn_uid_id=s)))


def globalne_wyszukiwanie_scientist(querysets, s):
    """Search for Scientists (people in PBN API) by PBN UID only."""
    if jest_pbn_uid(s):
        querysets.append(
            Scientist.objects.filter(pk=s).only(
                "pk", "lastName", "name", "qualifications"
            )
        )


def globalne_wyszukiwanie_journal(querysets, s):
    """Search for Journals (sources in PBN API) by PBN UID only."""
    if jest_pbn_uid(s):
        querysets.append(
            Journal.objects.filter(pk=s).only("pk", "title", "issn", "eissn")
        )


def globalne_wyszukiwanie_publication(querysets, s):
    """Search for Publications (publications in PBN API) by PBN UID only."""
    if jest_pbn_uid(s):
        querysets.append(
            Publication.objects.filter(pk=s).only("pk", "title", "doi", "isbn", "year")
        )
