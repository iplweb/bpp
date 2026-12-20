"""Journal article import for PBN importer."""

import copy

from django.db import transaction

from bpp.models import (
    Jednostka,
    Punktacja_Zrodla,
    Tryb_OpenAccess_Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Streszczenie,
    Wydawnictwo_Ciagle_Tytul,
)
from bpp.util import safe_tytul_html
from bpp.wersjonowanie import zarejestruj_utworzenie
from import_common.normalization import normalize_numer_zeszytu
from pbn_api.client import PBNClient
from pbn_api.models import Publication
from pbn_integrator.kosz import pomin_jesli_w_koszu

from .authors import utworz_autorow
from .cache import (
    get_charakter_formalny_artykul,
    get_status_korekty_przed,
    get_typ_kbn_inne,
)
from .helpers import (
    importuj_openaccess,
    importuj_streszczenia,
    pbn_keywords_to_slowa_kluczowe,
    pobierz_jezyk,
    pobierz_lub_utworz_zrodlo,
    przetworz_journal_issue,
    przetworz_metadane_konferencji,
    przetworz_slowa_kluczowe,
    przetworz_tytuly,
    skonsumuj_nieobsluzone_klucze,
    ustaw_jezyk_oryginalny,
    wersja_do_importu,
)


@transaction.atomic
def importuj_artykul(
    mongoId,
    default_jednostka: Jednostka,
    client: PBNClient,
    force=False,
    rodzaj_periodyk=None,
    dyscypliny_cache=None,
    inconsistency_callback=None,
    domyslny_jezyk=None,
):
    """Importuje artykuł z PBN do BPP jako Wydawnictwo_Ciagle.

    Args:
        mongoId: Identyfikator publikacji w MongoDB
        default_jednostka: Domyślna jednostka dla autorów
        client: Klient PBN API
        force: Jeśli True, tworzy nowy rekord nawet jeśli publikacja
               z tym pbn_uid_id już istnieje w BPP
        rodzaj_periodyk: Optional Rodzaj_Zrodla instance for "periodyk"
        dyscypliny_cache: Optional dict mapping discipline names to objects
        domyslny_jezyk: Język użyty, gdy PBN nie poda języka publikacji albo
               poda kod nieobecny w słowniku ``Jezyk`` (domyślnie: polski).
    """
    try:
        pbn_publication = Publication.objects.get(pk=mongoId)
    except Publication.DoesNotExist as err:
        raise NotImplementedError(f"Publikacja {mongoId=} nie istnieje") from err

    ret = pbn_publication.rekord_w_bpp
    if ret is not None and not force:
        return ret

    # Rekord w koszu BPP: NIE wskrzeszamy — pomijamy i raportujemy
    # (``pbn_integrator/kosz.py``). Także przy ``force``: unikalne
    # ``pbn_uid`` i tak nie pozwoliłoby utworzyć drugiego rekordu.
    if pomin_jesli_w_koszu(pbn_publication, "articles", inconsistency_callback):
        return None

    pbn_json = wersja_do_importu(pbn_publication)["object"]
    orig_pbn_json = copy.deepcopy(pbn_json)  # noqa

    pbn_zrodlo_id = pbn_json.pop("journal", {}).get("id", None)
    zrodlo = pobierz_lub_utworz_zrodlo(
        pbn_zrodlo_id, client, rodzaj_periodyk, dyscypliny_cache
    )

    # PBN nie zawsze podaje mainLanguage — brak pola nie może wywalić importu.
    mainLanguage = pbn_json.pop("mainLanguage", None)
    jezyk = pobierz_jezyk(mainLanguage, pbn_json.get("title"), domyslny_jezyk)

    ret = Wydawnictwo_Ciagle(
        tytul_oryginalny=safe_tytul_html(pbn_json.pop("title")),
        rok=pbn_json.pop("year"),
        public_www=pbn_json.pop("publicUri", None) or "",
        jezyk=jezyk,
        strony=pbn_json.pop("pagesFromTo", None) or "",
        tom=pbn_json.pop("volume", None) or "",
        # „0” to tryb ciągły, nie numer zeszytu (FD#742).
        nr_zeszytu=normalize_numer_zeszytu(pbn_json.pop("issue", None)) or "",
        doi=pbn_json.pop("doi", None),
        issn=zrodlo.issn,
        e_issn=zrodlo.e_issn,
        charakter_formalny=get_charakter_formalny_artykul(),
        status_korekty=get_status_korekty_przed(),
        zrodlo=zrodlo,
        pbn_uid=pbn_publication,
        typ_kbn=get_typ_kbn_inne(),
    )
    importuj_openaccess(
        ret, pbn_json, klasa_bazowa_tryb_dostepu=Tryb_OpenAccess_Wydawnictwo_Ciagle
    )
    ustaw_jezyk_oryginalny(ret, pbn_json)
    try:
        ret.punkty_kbn = zrodlo.punktacja_zrodla_set.get(rok=ret.rok).punkty_kbn
    except Punktacja_Zrodla.DoesNotExist:
        print(
            f"Dla rekordu {ret=}, zrodlo {zrodlo=} nie ma punktacji za rok {ret.rok=}"
        )

    ret.save()
    zarejestruj_utworzenie(None, ret, "Zaimportowano z PBN.")
    utworz_autorow(ret, pbn_json, client, default_jednostka, inconsistency_callback)
    pbn_json.pop("type")

    przetworz_journal_issue(pbn_json, ret, zrodlo)

    pbn_keywords = pbn_json.pop("keywords", {})
    pbn_keywords_pl = pbn_keywords_to_slowa_kluczowe(pbn_keywords, "pol")
    pbn_keywords_en = pbn_keywords_to_slowa_kluczowe(pbn_keywords, "eng")
    przetworz_slowa_kluczowe(pbn_keywords_pl, pbn_keywords_en, ret)

    importuj_streszczenia(pbn_json, ret, Wydawnictwo_Ciagle_Streszczenie)

    przetworz_metadane_konferencji(pbn_json, ret)

    przetworz_tytuly(pbn_json, ret, Wydawnictwo_Ciagle_Tytul)

    skonsumuj_nieobsluzone_klucze(pbn_json, ret, kontekst="artykuł")
    return ret
