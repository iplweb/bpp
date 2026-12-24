"""Auto-matching autorów + prefill dyscyplin ze zgłoszeń + tworzenie
brakujących Autor-ów.

Zawiera funkcje wywoływane z ``FetchView.post`` (auto-matching tuż po
pobraniu danych) oraz z ``CreateUnmatchedAuthorsView.post``
(materializacja niedopasowanych autorów jako rekordy ``Autor``).
"""

from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import Upper
from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from bpp import const
from bpp.models import Autor, Autor_Jednostka
from bpp.wersjonowanie import zapewnij_wersje_poczatkowa
from crossref_bpp.core import Komparator, StatusPorownania
from import_common.normalization import normalize_doi, normalize_orcid
from import_common.zgodnosc_osob import opis_niezgodnosci, zgodna_z_autorem

from ..historia import (
    komunikat_orcid,
    komunikat_pbn_uid,
    komunikat_utworzenia,
    komunikat_utworzenia_z_pbn,
    komunikat_zatrudnienia,
    zapisz_utworzenie,
    zapisz_zmiane,
)
from ..inny_pbn_uid import imiennicy, inny_pbn_uid, wiersze_bez_zgody
from ..models import ImportedAuthor, ImportedAuthor_Candidate
from ..porzadkowanie import oczysc_orcid


def _orcid_settable_qs(session):
    """Queryset autorów kwalifikujących się do ustawienia ORCID.

    Warunki:
    - ImportedAuthor ma ORCID od dostawcy (niepusty)
    - Jest dopasowany do Autora w BPP
    - Autor w BPP nie ma ORCID (NULL lub "")
    - Ten sam Autor BPP nie jest dopasowany w sesji do wierszy z RÓŻNYMI
      ORCID-ami (konflikt). Ta sama osoba jako redaktor i autor (FD#619)
      ma ten sam ORCID w obu wierszach — to nie konflikt.
    """
    all_authors = session.authors.all()

    # Znajdź matched_autor_id dopasowane do wierszy z różnymi ORCID-ami
    dupes = (
        all_authors.filter(matched_autor__isnull=False)
        .exclude(orcid="")
        .values("matched_autor")
        .annotate(cnt=Count("orcid", distinct=True))
        .filter(cnt__gt=1)
        .values_list("matched_autor", flat=True)
    )

    # BPP-3V: ten sam ORCID na kilku pozycjach listy (GROBID potrafi go
    # skopiować następnej osobie) albo ORCID, który w BPP ma już ktoś inny —
    # nie wiemy, czyj jest, więc nie wpisujemy go nikomu.
    powtorzone = (
        all_authors.exclude(orcid="")
        .values("orcid")
        # Ta sama osoba jako redaktor i autor (FD#619) to nie powtórzenie.
        .annotate(cnt=Count("family_name", distinct=True))
        .filter(cnt__gt=1)
        .values_list("orcid", flat=True)
    )
    orcidy_sesji = all_authors.exclude(orcid="").annotate(o=Upper("orcid")).values("o")
    zajete = [
        o.upper()
        for o in Autor.objects.annotate(o=Upper("orcid"))
        .filter(o__in=orcidy_sesji)
        .values_list("o", flat=True)
    ]

    return (
        all_authors.filter(
            ~Q(orcid=""),
            matched_autor__isnull=False,
        )
        .annotate(orcid_upper=Upper("orcid"))
        .exclude(orcid__in=powtorzone)
        .exclude(orcid_upper__in=zajete)
        # ORCID osoby X nie może trafić do autora z innym PBN UID.
        .exclude(pk__in=[w.pk for w in wiersze_bez_zgody(session)])
        .filter(
            Q(matched_autor__orcid__isnull=True) | Q(matched_autor__orcid=""),
        )
        .exclude(
            matched_autor__in=dupes,
        )
    )


def mozna_ustawic_orcid(imported) -> bool:
    """Czy ORCID z wiersza można wpisać dopasowanemu autorowi BPP — te same
    warunki co dla zbiorczego „Ustaw ORCID” (``_orcid_settable_qs``): m.in.
    ORCID nie należy w BPP do nikogo innego i nie jest w danych źródła
    przypisany kilku różnym osobom (BPP-3V)."""
    if not imported.orcid or not imported.matched_autor_id:
        return False
    return _orcid_settable_qs(imported.session).filter(pk=imported.pk).exists()


def _get_dyscyplina(autor, year):
    """Pobierz dyscyplinę autora dla danego roku."""
    from bpp.models import Autor_Dyscyplina

    try:
        ad = Autor_Dyscyplina.objects.get(autor=autor, rok=year)
        if ad.dyscyplina_naukowa and not ad.subdyscyplina_naukowa:
            return ad.dyscyplina_naukowa
    except Autor_Dyscyplina.DoesNotExist:
        pass
    except Autor_Dyscyplina.MultipleObjectsReturned:
        pass
    return None


def _apply_dyscyplina(imported, bpp_autor, year):
    if not (year and bpp_autor):
        return
    dyscyplina = _get_dyscyplina(bpp_autor, year)
    imported.matched_dyscyplina = dyscyplina
    if dyscyplina:
        imported.dyscyplina_source = ImportedAuthor.DyscyplinaSource.AUTO_JEDYNA


def _auto_match_single_author(session, author_data, order, year):
    """Dopasuj pojedynczego autora i zwróć utworzony ImportedAuthor.

    Wyciągnięte z _auto_match_authors żeby celery task mógł raportować
    postęp po każdej iteracji. Łączy:

    - status na podstawie wyniku Komparator-a (DOKLADNE / LUZNE /
      WYMAGA_INGERENCJI z sugerowanym kandydatem),
    - zapisany_jako domyślnie pre-fillowane z family+given dostawcy,
    - bulk_create kandydatów do ImportedAuthor_Candidate (UI modala).
    """
    # Defense-in-depth: przycinamy do limitow kolumn, zeby zaden wpis (np.
    # zle sparsowane pole author) nie wywalil calego importu przez
    # StringDataRightTruncation (Freshdesk #344). Root-cause naprawiony jest
    # w _parse_authors; tu jest siatka bezpieczenstwa.
    family = (author_data.get("family") or "")[:255]
    given = (author_data.get("given") or "")[:255]
    # ORCID w jednym zapisie (bez prefiksu https://orcid.org/, wielkie „X”),
    # żeby porównania z BPP nie zależały od wielkości liter. Wartość spoza
    # wzorca ``0000-0000-0000-000X`` (śmieć ze źródła) odrzucamy — trafiłaby
    # do ``Autor.orcid`` przy „Ustaw ORCID” / „Utwórz autora”.
    orcid = oczysc_orcid(author_data.get("orcid"))
    # Rola od dostawcy (FD#619): redaktorzy monografii przychodzą z
    # ``typ_ogolny`` = TO_REDAKTOR; brak klucza / nieznana wartość = autor.
    typ_ogolny = author_data.get("typ_ogolny", const.TO_AUTOR)
    if typ_ogolny not in (const.TO_AUTOR, const.TO_REDAKTOR):
        typ_ogolny = const.TO_AUTOR
    pbn_uid = (author_data.get("pbn_uid") or "")[:32]
    imported = ImportedAuthor.objects.create(
        session=session,
        order=order,
        family_name=family,
        given_name=given,
        orcid=orcid,
        pbn_uid=pbn_uid,
        typ_ogolny=typ_ogolny,
        zapisany_jako=f"{family} {given}".strip()[:512],
        # FD#512: z której pracy w PBN (albo z CrossRef) są identyfikatory.
        pochodzenie=dict(author_data.get("pochodzenie") or {}),
    )
    return _dopasuj_wiersz(imported, author_data, year)


def _dopasuj_ponownie(imported, year):
    """Dopasuj od nowa wiersz, którego identyfikatory się zmieniły (FD#512:
    redaktor zmienił albo usunął odpowiednik pracy w PBN).

    Tylko dla dopasowań automatycznych — ręczny wybór redaktora zostaje.
    Poprzednie dopasowanie, kandydaci i dyscyplina są zerowane: opierały
    się na identyfikatorach, których wiersz już nie ma.
    """
    imported.candidates.all().delete()
    imported.match_status = ImportedAuthor.MatchStatus.UNMATCHED
    imported.matched_autor = None
    imported.matched_jednostka = None
    imported.matched_dyscyplina = None
    imported.dyscyplina_source = ""
    imported.pbn_uwagi = ""
    return _dopasuj_wiersz(
        imported,
        {
            "family": imported.family_name,
            "given": imported.given_name,
            "orcid": imported.orcid,
            "pbn_uid": imported.pbn_uid,
        },
        year,
    )


def _jednostka_autora(imported, bpp_autor):
    """Aktualna jednostka autora — z poprawką na cudzą jednostkę obcą
    i na zatrudnienie na drugiej uczelni federacji (``jednostka_dla_uczelni``)."""
    from bpp.views.api import jednostka_dla_uczelni

    return jednostka_dla_uczelni(
        bpp_autor.aktualna_jednostka, imported.session.uczelnia, autor=bpp_autor
    )


def _dopasuj_wiersz(imported, author_data, year):
    """Znajdź autora BPP dla istniejącego wiersza i zapisz wynik."""
    pbn_uid = imported.pbn_uid

    # Identyfikator osoby w PBN to najmocniejszy klucz (FD#510): jeśli
    # dokładnie jeden autor BPP jest z nią powiązany, to jest to ta osoba —
    # niezależnie od zapisu nazwiska. Gdy powiązanych autorów jest kilku
    # (duplikaty), decyduje dotychczasowa logika.
    if pbn_uid:
        powiazani = list(Autor.objects.filter(pbn_uid_id=pbn_uid)[:2])
        # BPP-3V: identyfikator wskazujący osobę o innym nazwisku lub imieniu
        # to błąd danych źródła — wtedy decyduje dotychczasowa logika.
        if len(powiazani) == 1 and zgodna_z_autorem(
            imported.family_name, imported.given_name, powiazani[0]
        ):
            bpp_autor = powiazani[0]
            imported.match_status = ImportedAuthor.MatchStatus.AUTO_EXACT
            imported.matched_autor = bpp_autor
            imported.matched_jednostka = _jednostka_autora(imported, bpp_autor)
            _apply_dyscyplina(imported, bpp_autor, year)
            imported.save()
            return imported

    result = Komparator.porownaj_author(author_data)
    bpp_autor = result.sugerowany or result.rekord_po_stronie_bpp

    odrzucony = None
    if inny_pbn_uid(imported, bpp_autor):
        # Inny PBN UID = inna osoba. Zostaje na liście kandydatów, ale
        # wybrać może go tylko redaktor, z jawną zgodą.
        odrzucony, bpp_autor = bpp_autor, None

    if result.status == StatusPorownania.DOKLADNE and bpp_autor:
        imported.match_status = ImportedAuthor.MatchStatus.AUTO_EXACT
    elif (
        result.status in (StatusPorownania.LUZNE, StatusPorownania.WYMAGA_INGERENCJI)
        and bpp_autor
    ):
        imported.match_status = ImportedAuthor.MatchStatus.AUTO_LOOSE
    else:
        bpp_autor = None

    if bpp_autor:
        imported.matched_autor = bpp_autor
        imported.matched_jednostka = _jednostka_autora(imported, bpp_autor)
        _apply_dyscyplina(imported, bpp_autor, year)

    imported.save()

    kandydaci = [
        ImportedAuthor_Candidate(
            imported_author=imported,
            autor=k.autor,
            pewnosc=k.pewnosc,
            powod=k.powod,
            publikacji_count=k.publikacji,
        )
        for k in result.kandydaci or []
    ]
    if odrzucony is not None and odrzucony.pk not in {k.autor_id for k in kandydaci}:
        # Dopasowanie po ORCID nie zwraca listy kandydatów.
        kandydaci.append(_kandydat_po_orcid(imported, odrzucony))
    ImportedAuthor_Candidate.objects.bulk_create(kandydaci)
    return imported


def _kandydat_po_orcid(imported, autor):
    return ImportedAuthor_Candidate(
        imported_author=imported, autor=autor, pewnosc=1.0, powod="orcid"
    )


def _auto_match_authors(session, authors_data, year):
    """Auto-dopasuj autorów z danych dostawcy (thin wrapper, używany
    w testach i w synchronicznych ścieżkach bez progress reporting).
    """
    for i, author_data in enumerate(authors_data):
        _auto_match_single_author(session, author_data, i, year)


def _find_matching_zgloszenie(session):
    """Szukaj pasującego zgłoszenia publikacji po DOI lub tytule.

    Zwraca obiekt Zgloszenie_Publikacji lub None.
    """
    from zglos_publikacje.models import Zgloszenie_Publikacji

    excluded = (
        Zgloszenie_Publikacji.Statusy.ODRZUCONO,
        Zgloszenie_Publikacji.Statusy.SPAM,
    )

    doi = session.normalized_data.get("doi")
    if doi:
        normalized = normalize_doi(doi)
        if normalized:
            zgl = (
                Zgloszenie_Publikacji.objects.filter(
                    doi__iexact=normalized,
                )
                .exclude(status__in=excluded)
                .order_by("-ostatnio_zmieniony")
                .first()
            )
            if zgl:
                return zgl

    title = session.normalized_data.get("title", "")
    if title and len(title) >= 10:
        zgl = (
            Zgloszenie_Publikacji.objects.filter(
                tytul_oryginalny__iexact=title,
            )
            .exclude(status__in=excluded)
            .order_by("-ostatnio_zmieniony")
            .first()
        )
        if zgl:
            return zgl

    return None


def _zgloszenie_dla_prefilla(session):
    """Zgłoszenie, z którego prefill ma brać dyscypliny.

    Gdy sesja jest **związana** ze zgłoszeniem (FD#443: jawny wybór
    operatora albo auto-wiązanie po DOI), prefill używa go wprost —
    inaczej dyscypliny mogłyby przyjść z innego zgłoszenia niż to, które
    import domknie (heurystyka ``_find_matching_zgloszenie`` dopasowuje
    też po tytule).

    Heurystyka zostaje wyłącznie jako fallback dla sesji niezwiązanych —
    ich zachowanie jest bez zmian.

    Twórca sesji bez prawa do czytania zgłoszeń nie dostaje z nich danych.
    """
    from ..zgloszenia import moze_czytac_zgloszenia

    if not moze_czytac_zgloszenia(session.created_by):
        return None
    if session.zgloszenie_id:
        # FK access goes through ``_base_manager``, which keeps trashed rows.
        zgloszenie = session.zgloszenie
        return zgloszenie if zgloszenie.deleted_at is None else None
    return _find_matching_zgloszenie(session)


def _prefill_dyscypliny_z_zgloszen(session):
    """Uzupełnij brakujące dyscypliny z danych zgłoszeń publikacji.

    Bierze zgłoszenie związane z sesją, a gdy takiego nie ma — szuka
    pasującego ``Zgloszenie_Publikacji`` heurystycznie (po DOI/tytule).
    Kopiuje dyscypliny dla autorów, którym brakuje. Nigdy nie nadpisuje
    istniejących wartości.
    """
    from zglos_publikacje.models import Zgloszenie_Publikacji_Autor

    zgloszenie = _zgloszenie_dla_prefilla(session)
    if not zgloszenie:
        return

    zpa_by_autor = {}
    # Autorzy spoza BPP (bez ``autor``) nie mają czego podpowiadać — ich
    # dopasowuje/zakłada importer z listy autorów źródła.
    for zpa in Zgloszenie_Publikacji_Autor.objects.filter(
        rekord=zgloszenie, autor__isnull=False
    ).select_related("dyscyplina_naukowa", "jednostka", "autor"):
        if session.uczelnia_id is not None:
            zpa._uczelnia = session.uczelnia
        zpa_by_autor[zpa.autor_id] = zpa

    from ..dyscypliny import dopisywanie_dozwolone_dla, ma_przypisanie_na_rok

    rok = (session.normalized_data or {}).get("year")
    to_update = session.authors.filter(
        matched_autor__isnull=False,
        matched_dyscyplina__isnull=True,
    ).select_related("matched_autor", "matched_jednostka__uczelnia")

    for imported in to_update:
        zpa = zpa_by_autor.get(imported.matched_autor_id)
        if not zpa:
            continue
        # FD#640: autorowi spoza uczelni nie przenosimy ze zgłoszenia ani
        # dyscypliny, ani jednostki uczelni (stare zgłoszenia mogły je mieć) —
        # zapis pracy założyłby mu ``Autor_Jednostka`` w jednostce uczelni.
        # Dyscyplina-propozycja autora uczelni bez przypisania na rok pracy
        # stanie się przypisaniem dopiero przy tworzeniu rekordu
        # (``przypisz_brakujace_dyscypliny``, w imieniu redaktora).
        dyscyplina = zpa.dyscyplina_dla_redakcji()
        if (
            dyscyplina is not None
            and not dopisywanie_dozwolone_dla(session, imported)
            and not ma_przypisanie_na_rok(imported.matched_autor, rok)
        ):
            # Uczelnia z wyłączonym dopisywaniem dyscyplin: propozycji
            # autorowi bez przypisania na rok pracy nie przenosimy —
            # zablokowałaby utworzenie pracy.
            dyscyplina = None
        if dyscyplina is not None:
            imported.matched_dyscyplina = dyscyplina
            imported.dyscyplina_source = ImportedAuthor.DyscyplinaSource.ZGLOSZENIE
        if not imported.matched_jednostka_id:
            jednostka = _jednostka_ze_zgloszenia(zpa)
            if jednostka is not None:
                imported.matched_jednostka = jednostka
        imported.save()


def _jednostka_ze_zgloszenia(zpa):
    """Jednostka autora zgłoszenia do podpowiedzi w importerze (FD#640).

    Autor spoza uczelni z inną jednostką niż obca (stare zgłoszenie,
    jednostka uczelni albo innej uczelni) dostaje w zamian obcą jednostkę
    uczelni — ``_add_authors_to_record`` zapisze ją bez afiliacji. Gdy
    uczelnia jej nie ma, jednostka zostaje pusta (wiersz autora pokazuje
    ostrzeżenie) i redaktor wybiera ją ręcznie."""
    jednostka = zpa.jednostka_dla_redakcji()
    if jednostka is None and zpa.jednostka_id is not None:
        uczelnia = zpa.uczelnia_zgloszenia()
        if uczelnia is not None:
            jednostka = uczelnia.obca_jednostka
    return jednostka


@transaction.atomic
def _ustaw_orcid_autora(imported, user):
    """Przepisz ORCID z danych dostawcy dopasowanemu autorowi BPP — z wpisem
    w historii autora (inaczej ORCID zmieniałby się bez śladu)."""
    autor = imported.matched_autor
    zapewnij_wersje_poczatkowa(autor)
    autor.orcid = imported.orcid
    autor.save(update_fields=["orcid"])
    zapisz_zmiane(user, autor, komunikat_orcid(imported.session, imported.orcid))


def dociagnij_osoby_pbn(session, wiersze):
    """Pobierz z PBN osoby z ``wiersze``, których nie ma w lokalnej kopii.

    Wołać PRZED transakcją (sieć): bez lokalnego wpisu osoby autor nie może
    dostać odpowiednika w PBN. Krótki timeout bez ponowień; błąd PBN nie
    przerywa pracy — brak widać w kroku „Autorzy”."""
    from ..providers.pbn import pobierz_brakujace_osoby
    from ..zrodla import jedna_szybka_proba

    identyfikatory = [w.pbn_uid for w in wiersze if w.pbn_uid]
    if identyfikatory:
        pobierz_brakujace_osoby(
            session.uczelnia, identyfikatory, przygotuj_klienta=jedna_szybka_proba
        )


def _ustaw_pbn_uid_autora(imported, user) -> str:
    """Ustaw autorowi BPP odpowiednik w PBN z wiersza — z wpisem w historii.

    Zwraca komunikat błędu albo pusty tekst. Osoba musi już być w lokalnej
    kopii danych PBN (``dociagnij_osoby_pbn``)."""
    from pbn_client.const import DELETED

    from pbn_api.models import Scientist

    uid = imported.pbn_uid
    if not Scientist.objects.filter(pk=uid).exclude(status=DELETED).exists():
        return _("Nie udało się pobrać z PBN osoby o identyfikatorze %(uid)s.") % {
            "uid": uid
        }
    with transaction.atomic():
        # Blokada osoby: dwa równoczesne ustawienia nie dadzą jej dwóm autorom.
        Scientist.objects.select_for_update(no_key=True).get(pk=uid)
        autor = Autor.objects.select_for_update(of=("self",)).get(
            pk=imported.matched_autor_id
        )
        if autor.pbn_uid_id:
            return _("Autor %(autor)s ma już odpowiednik w PBN (%(uid)s).") % {
                "autor": autor,
                "uid": autor.pbn_uid_id,
            }
        inny = Autor.objects.filter(pbn_uid_id=uid).first()
        if inny is not None:
            return _("Osoba PBN %(uid)s jest już przypisana do autora %(autor)s.") % {
                "uid": uid,
                "autor": inny,
            }
        zapewnij_wersje_poczatkowa(autor)
        autor.pbn_uid_id = uid
        autor.save(update_fields=["pbn_uid"])
        zapisz_zmiane(user, autor, komunikat_pbn_uid(imported.session, uid))
        imported.matched_autor = autor
        imported.pbn_uwagi = ""
        imported.save(update_fields=["pbn_uwagi"])
    return ""


def _osoby_instytucji(session):
    """Osoby z PBN zatrudnione w uczelni sesji — do szukania odpowiednika
    nowego autora po imieniu i nazwisku."""
    from pbn_integrator.utils.dopasowanie_autorow import OsobyInstytucji

    return OsobyInstytucji(session.uczelnia)


def _szukaj_osoby_pbn(imported, osoby_instytucji):
    """Osoba PBN dla wiersza sesji: identyfikator od dostawcy → ORCID →
    imię i nazwisko wśród osób z instytucji."""
    from pbn_integrator.utils.dopasowanie_autorow import znajdz_osobe_pbn

    return znajdz_osobe_pbn(
        pbn_uid=imported.pbn_uid,
        orcid=imported.orcid,
        imiona=imported.given_name,
        nazwisko=imported.family_name,
        osoby_instytucji=osoby_instytucji,
    )


#: Powyżej tylu niedopasowanych autorów krok „Autorzy” nie sprawdza z góry,
#: ilu z nich nie ma odpowiednika w PBN (każdy to kilka zapytań do bazy,
#: a krok jest odświeżany po każdej akcji na wierszu).
LIMIT_SPRAWDZANIA_PBN = 200


def _niedopasowani_bez_odpowiednika_pbn(session):
    """Ilu niedopasowanych autorów sesji powstałoby BEZ odpowiednika w PBN.

    ``None``, gdy niedopasowanych jest zbyt wielu, by to sprawdzać przy
    każdym wyświetleniu kroku.
    """
    from pbn_integrator.utils.dopasowanie_autorow import JEDNOZNACZNE

    niedopasowani = list(
        session.authors.filter(match_status=ImportedAuthor.MatchStatus.UNMATCHED)[
            : LIMIT_SPRAWDZANIA_PBN + 1
        ]
    )
    if not niedopasowani:
        return 0
    if len(niedopasowani) > LIMIT_SPRAWDZANIA_PBN:
        return None
    osoby_instytucji = _osoby_instytucji(session)
    return sum(
        1
        for imported in niedopasowani
        if _szukaj_osoby_pbn(imported, osoby_instytucji).status != JEDNOZNACZNE
    )


def _dopasuj_istniejacego(imported, existing, obca, user):
    """Przypnij wiersz sesji do ISTNIEJĄCEGO autora (zamiast tworzyć
    duplikat) i dopisz mu zatrudnienie w obcej jednostce."""
    # Zatrudnienie dopisane istniejącemu autorowi też ma być widać
    # w jego historii: kto, kiedy, przy którym imporcie (FD#600).
    zatrudnienia = Autor_Jednostka.objects.filter(autor=existing)
    przed = zatrudnienia.count()
    zapewnij_wersje_poczatkowa(existing)
    existing.dodaj_jednostke(obca)
    if zatrudnienia.count() != przed:
        zapisz_zmiane(
            user or imported.session.created_by,
            existing,
            komunikat_zatrudnienia(imported.session, obca),
        )
    imported.matched_autor = existing
    imported.matched_jednostka = obca
    imported.match_status = ImportedAuthor.MatchStatus.MANUAL
    imported.save()
    return existing


def _odmow_orcid_innej_osoby(imported, existing):
    """Ten sam ORCID, inny PBN UID: nie łączymy (to decyzja redaktora),
    a nowego autora nie utworzymy, bo ORCID w BPP jest unikalny."""
    if not imported.candidates.filter(autor=existing).exists():
        _kandydat_po_orcid(imported, existing).save()
    imported.pbn_uwagi = (
        f"Autor {existing} w BPP ma ten sam ORCID, ale inny PBN UID "
        f"({existing.pbn_uid_id})."
    )[:512]
    imported.save()


def _osoba_o_innym_uid(imported, wynik) -> bool:
    """Osoby z danych pracy nie ma lokalnie, a ORCID albo nazwisko wskazały
    kogoś o innym PBN UID — to inna osoba."""
    return bool(
        imported.pbn_uid
        and wynik.scientist_id
        and wynik.scientist_id != imported.pbn_uid
    )


def _orcid_do_utworzenia(imported):
    """``(orcid, istniejący autor z tym ORCID-em, uwaga)`` dla nowego autora.

    BPP-3V: ORCID z danych źródła należący w BPP do kogoś o wyraźnie innym
    nazwisku lub imieniu to błąd źródła. Nie podpinamy wtedy wiersza pod
    tamtego autora, a nowy powstaje bez tego ORCID-u (w BPP jest unikalny
    i i tak nie jest jego).
    """
    orcid = normalize_orcid(imported.orcid) or None
    existing = Autor.objects.filter(orcid__iexact=orcid).first() if orcid else None
    if existing and not zgodna_z_autorem(
        imported.family_name, imported.given_name, existing
    ):
        uwaga = opis_niezgodnosci(
            imported.family_name,
            imported.given_name,
            existing,
            f"ORCID {orcid}",
            skad_orcid(imported),
        )
        return None, None, uwaga
    return orcid, existing, ""


@transaction.atomic
def _create_single_author(imported, obca, user=None, osoby_instytucji=None):
    """Utwórz (lub dopasuj po ORCID / osobie PBN) rekord ``Autor`` dla
    pojedynczego ``ImportedAuthor`` i przypisz go do obcej jednostki.

    Wspólny rdzeń dla masowego ``_create_unmatched_authors`` oraz
    per-wierszowego ``AuthorCreateNewView`` ("Utwórz nowego" z modala
    edycji). Trzymane w jednym miejscu, żeby logika dedupowania po ORCID
    nie rozjechała się między ścieżkami.

    Jeśli dostawca podał ORCID i istnieje już ``Autor`` z tym ORCID-em,
    dopasowuje istniejącego zamiast tworzyć duplikat.

    Zanim powstanie nowy autor, szukamy jego odpowiednika wśród osób z PBN
    (FD#510): identyfikator osoby od dostawcy → ORCID → imię i nazwisko
    wśród osób z instytucji. Jednoznaczne wskazanie ustawia nowemu autorowi
    ``pbn_uid``; niejednoznaczne — nie, a powód trafia do
    ``imported.pbn_uwagi`` (widoczny w kroku „Autorzy”). Bez tego każdy
    autor utworzony w importerze był dla PBN nieznany i jego oświadczenia
    nie były wysyłane.

    Nowo utworzony ``Autor`` dostaje wpis w historii zmian (FD#441) w imieniu
    ``user`` (domyślnie twórcy sesji importu).
    """
    from pbn_integrator.utils.dopasowanie_autorow import (
        JEDNOZNACZNE,
        NIEJEDNOZNACZNE,
        ZRODLO_NAZWISKO,
    )

    orcid, existing, uwaga_orcid = _orcid_do_utworzenia(imported)
    if existing:
        if inny_pbn_uid(imported, existing):
            return _odmow_orcid_innej_osoby(imported, existing)
        return _dopasuj_istniejacego(imported, existing, obca, user)

    if osoby_instytucji is None:
        osoby_instytucji = _osoby_instytucji(imported.session)
    wynik = _szukaj_osoby_pbn(imported, osoby_instytucji)

    pbn_uid = None
    imported.pbn_uwagi = ""
    if _osoba_o_innym_uid(imported, wynik):
        imported.pbn_uwagi = (
            f"Nie udało się pobrać z PBN osoby o identyfikatorze {imported.pbn_uid}."
        )
    elif wynik.status == JEDNOZNACZNE:
        powiazani = list(Autor.objects.filter(pbn_uid_id=wynik.scientist_id)[:2])
        if not powiazani:
            pbn_uid = wynik.scientist_id
        elif (
            len(powiazani) == 1
            and wynik.zrodlo != ZRODLO_NAZWISKO
            and zgodna_z_autorem(
                imported.family_name, imported.given_name, powiazani[0]
            )
        ):
            # Osoba wskazana identyfikatorem albo ORCID-em ma już autora
            # w BPP — to ta sama osoba, nie tworzymy duplikatu.
            return _dopasuj_istniejacego(imported, powiazani[0], obca, user)
        else:
            # Samo imię i nazwisko nie wystarcza, żeby podważyć decyzję
            # „utwórz nowego” — ale drugi autor z tą samą osobą PBN byłby
            # błędem, więc nowy powstaje bez odpowiednika.
            imported.pbn_uwagi = (
                f"Osoba PBN {wynik.scientist_id} ({wynik.zrodlo}) jest już "
                f"przypisana do autora {powiazani[0]} — możliwy duplikat."
            )[:512]
    elif wynik.status == NIEJEDNOZNACZNE:
        imported.pbn_uwagi = wynik.opis[:512]
    elif imported.pbn_uid:
        imported.pbn_uwagi = (
            f"Nie udało się pobrać z PBN osoby o identyfikatorze {imported.pbn_uid}."
        )
    else:
        imported.pbn_uwagi = "Nie znaleziono tej osoby w danych pobranych z PBN."

    imported.pbn_uwagi = " ".join(filter(None, [uwaga_orcid, imported.pbn_uwagi]))[:512]
    autor = Autor.objects.create(
        imiona=imported.given_name,
        nazwisko=imported.family_name,
        orcid=orcid,
        pbn_uid_id=pbn_uid,
    )
    autor.dodaj_jednostke(obca)
    zapisz_utworzenie(
        user or imported.session.created_by,
        autor,
        komunikat_utworzenia_z_pbn(imported.session, wynik)
        if pbn_uid
        else komunikat_utworzenia(imported.session),
    )

    imported.matched_autor = autor
    imported.matched_jednostka = obca
    imported.match_status = ImportedAuthor.MatchStatus.MANUAL
    imported.save()
    return autor


@transaction.atomic
def _create_unmatched_authors(session, obca, user=None):
    """Utwórz rekordy Autor dla niedopasowanych
    autorów i przypisz do obcej jednostki."""
    unmatched = session.authors.filter(
        match_status=(ImportedAuthor.MatchStatus.UNMATCHED)
    )
    osoby_instytucji = _osoby_instytucji(session)
    # Ta sama osoba może być w sesji dwa razy — jako redaktor i autor
    # (FD#619). Bez ORCID-u ``_create_single_author`` nie ma po czym jej
    # rozpoznać i utworzyłby dwa identyczne rekordy ``Autor``; drugi wiersz
    # dostaje więc rekord utworzony dla pierwszego.
    #
    # Ten sam ORCID (albo PBN UID) przy osobach o różnych nazwiskach to błąd
    # źródła, nie ta sama osoba — klucz wystarcza do ponownego użycia autora
    # tylko przy zgodnym imieniu i nazwisku, tak jak w ścieżce pojedynczej
    # (``_orcid_do_utworzenia``). Inaczej dwie różne osoby z tym samym
    # błędnym ORCID-em dostałyby jednego autora.
    utworzeni = {}
    wiersze = list(unmatched.values_list("pk", flat=True))
    for imported in unmatched.order_by("order").prefetch_related("candidates__autor"):
        if imiennicy(imported):
            # W BPP jest imiennik z innym PBN UID — zbiorczo powstałby
            # duplikat. Redaktor rozstrzyga przyciskiem „Edytuj”.
            continue
        klucz = (
            imported.orcid.strip()
            or imported.pbn_uid
            or f"{imported.family_name.strip()} {imported.given_name.strip()}".lower()
        )
        autor = next(
            (
                kandydat
                for kandydat in utworzeni.get(klucz, [])
                if zgodna_z_autorem(imported.family_name, imported.given_name, kandydat)
            ),
            None,
        )
        if autor is None:
            nowy = _create_single_author(imported, obca, user, osoby_instytucji)
            if nowy is not None:
                utworzeni.setdefault(klucz, []).append(nowy)
            continue
        if inny_pbn_uid(imported, autor):
            continue
        imported.matched_autor = autor
        imported.matched_jednostka = obca
        imported.match_status = ImportedAuthor.MatchStatus.MANUAL
        imported.save()

    # FD#512: nowo utworzeni autorzy z odpowiednikiem w PBN mogą mieć
    # oświadczenie w profilu instytucji — podpowiedz im dyscyplinę.
    from ..zrodla import zastosuj_dyscypliny_z_profilu

    zastosuj_dyscypliny_z_profilu(session, tylko=wiersze)


ZRODLA_ORCID = {
    "CrossRef": "w danych z Crossrefu",
    "Plik PDF": "w danych odczytanych z pliku PDF (GROBID)",
}


def skad_orcid(wiersz):
    """Skąd pochodzi ORCID wiersza — do komunikatów dla redaktora.

    ``pochodzenie["orcid"]`` ustawia scalanie źródeł, gdy ORCID dołożyło
    inne źródło niż główne (Crossref albo praca w PBN o tym id)."""
    dolozony = (wiersz.pochodzenie or {}).get("orcid")
    if dolozony in ZRODLA_ORCID:
        return ZRODLA_ORCID[dolozony]
    if dolozony:
        return f"w danych pracy w PBN ({dolozony})"
    dostawca = wiersz.session.provider_name
    return ZRODLA_ORCID.get(dostawca, f"w danych ze źródła „{dostawca}”")


def _zrodlo_orcid_w_przycisku(wiersz):
    """Skąd ORCID wiersza — krótko, w języku interfejsu, do napisu przycisku
    „Ustaw ORCIDy na podstawie danych …”. Po polsku to samo, co
    ``skad_orcid`` bez początkowego „w danych”."""
    dolozony = (wiersz.pochodzenie or {}).get("orcid")
    klucz = dolozony or wiersz.session.provider_name
    if klucz == "CrossRef":
        return _("z Crossrefu")
    if klucz == "Plik PDF":
        return _("odczytanych z pliku PDF (GROBID)")
    if dolozony:
        return _("pracy w PBN (%(id)s)") % {"id": dolozony}
    return _("ze źródła „%(dostawca)s”") % {"dostawca": klucz}


def zrodla_orcid_w_przycisku(wiersze):
    """Źródła ORCID-ów do napisu przycisku zbiorczego ustawiania ORCID-ów
    (bez powtórzeń, w kolejności wierszy)."""
    return pgettext("łącznik listy źródeł", " i ").join(
        dict.fromkeys(_zrodlo_orcid_w_przycisku(w) for w in wiersze)
    )


def niezgodne_identyfikatory(session):
    """BPP-3V: pozycje, których ORCID albo identyfikator osoby w PBN wskazuje
    w BPP osobę o wyraźnie innym nazwisku lub imieniu, oraz ORCID-y powtórzone
    przy różnych osobach listy. Zwraca listę komunikatów do baneru nad
    tabelą autorów (pusta = brak problemu)."""
    wiersze = list(session.authors.select_related("session").order_by("order"))
    orcidy = {w.orcid.upper() for w in wiersze if w.orcid}
    uidy = {w.pbn_uid for w in wiersze if w.pbn_uid}
    po_orcid = {
        a.orcid.upper(): a
        for a in Autor.objects.annotate(orcid_upper=Upper("orcid")).filter(
            orcid_upper__in=orcidy
        )
    }
    po_uid = {}
    for autor in Autor.objects.filter(pbn_uid_id__in=uidy):
        po_uid.setdefault(autor.pbn_uid_id, []).append(autor)

    komunikaty = []
    for w in wiersze:
        pozycja = f"Pozycja {w.order + 1}: "
        autor = po_orcid.get(w.orcid.upper())
        if autor and not zgodna_z_autorem(w.family_name, w.given_name, autor):
            komunikaty.append(
                pozycja
                + opis_niezgodnosci(
                    w.family_name,
                    w.given_name,
                    autor,
                    f"ORCID {w.orcid}",
                    skad_orcid(w),
                )
            )
        powiazani = po_uid.get(w.pbn_uid, [])
        if len(powiazani) == 1 and not zgodna_z_autorem(
            w.family_name, w.given_name, powiazani[0]
        ):
            komunikaty.append(
                pozycja
                + opis_niezgodnosci(
                    w.family_name,
                    w.given_name,
                    powiazani[0],
                    f"Identyfikator osoby w PBN {w.pbn_uid}",
                    "w danych pracy w PBN",
                )
            )

    przy_orcid = {}
    for w in wiersze:
        if w.orcid:
            przy_orcid.setdefault(w.orcid.upper(), []).append(w)
    for orcid, grupa in przy_orcid.items():
        nazwiska = {(w.family_name, w.given_name) for w in grupa}
        if len(nazwiska) > 1:
            komunikaty.append(_opis_powtorzonego_orcid(orcid, grupa, po_orcid))
    return komunikaty


def _opis_powtorzonego_orcid(orcid, grupa, po_orcid):
    """Ten sam ORCID przy kilku osobach listy: skąd każda go ma i do kogo
    należy w BPP."""
    zrodla = {skad_orcid(w) for w in grupa}
    wspolne = zrodla.pop() if len(zrodla) == 1 else None
    przy = "; ".join(
        f"pozycja {w.order + 1} — {w.family_name} {w.given_name}".strip()
        + ("" if wspolne else f" ({skad_orcid(w)})")
        for w in grupa
    )
    wlasciciel = po_orcid.get(orcid)
    w_bpp = (
        f"W BPP ten ORCID ma autor {wlasciciel}."
        if wlasciciel
        else "W BPP nie ma go żaden autor."
    )
    return (
        f"ORCID {orcid} {wspolne + ' ' if wspolne else ''}przypisano kilku "
        f"różnym osobom: {przy}. "
        f"Jeden ORCID należy do jednej osoby, więc co najmniej jedno "
        f"przypisanie jest błędne. {w_bpp} Sprawdź ORCID na stronie pracy "
        "lub w rejestrze orcid.org."
    )
