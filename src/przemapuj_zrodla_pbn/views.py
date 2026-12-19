import logging
import sys

from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.search import TrigramSimilarity
from django.db import models, transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext
from pbn_client.const import ACTIVE, DELETED

from bpp.models import Rekord, Rodzaj_Zrodla, Uczelnia, Wydawnictwo_Ciagle, Zrodlo
from bpp.permissions import wprowadzanie_danych_wymagane
from bpp.util import zaloguj_polkniety_wyjatek
from bpp.wersjonowanie import (
    zarejestruj_usuniecie,
    zarejestruj_utworzenie,
    zmiany_rekordow,
)
from bpp.zglaszanie_bledow import capture_exception
from pbn_api.models import Journal
from pbn_export_queue.models import PBN_Export_Queue
from przemapuj_zrodlo.historia import opis_zrodla
from przemapuj_zrodlo.pbn import (
    TrwaWysylkaDoPBN,
    wstrzymaj_wysylke,
    wysylka_do_pbn_wlaczona,
)

from .forms import PrzeMapowanieZrodlaForm
from .models import PrzeMapowanieZrodla

logger = logging.getLogger(__name__)


def find_by_issn(journal_skasowane, exclude_id=None):
    """
    Znajdź źródła w BPP po ISSN lub e-ISSN.
    Zwraca queryset źródeł z aktywnym PBN.
    """
    if not journal_skasowane.issn and not journal_skasowane.eissn:
        return Zrodlo.objects.none()

    q = Q()
    if journal_skasowane.issn:
        # Szukaj po ISSN w obu polach (issn i e_issn)
        q |= Q(issn=journal_skasowane.issn) | Q(e_issn=journal_skasowane.issn)
    if journal_skasowane.eissn:
        # Szukaj po e-ISSN w obu polach
        q |= Q(issn=journal_skasowane.eissn) | Q(e_issn=journal_skasowane.eissn)

    queryset = Zrodlo.objects.filter(q)
    if exclude_id:
        queryset = queryset.exclude(pk=exclude_id)

    # Filtruj tylko te z aktywnym PBN i posortuj: najpierw z mniswId
    return (
        queryset.filter(pbn_uid__status=ACTIVE)
        .select_related("pbn_uid")
        .order_by(
            models.Case(
                models.When(pbn_uid__mniswId__isnull=False, then=0),
                default=1,
            ),
            "nazwa",
        )
    )


def find_by_name_prefix(title, exclude_id=None):
    """
    Znajdź źródła których nazwa zaczyna się tak samo jak przekazany tytuł.
    Używa ILIKE z % na końcu, np. "Współczesne Zarządzanie%" znajdzie:
    - "Współczesne Zarządzanie"
    - "Współczesne Zarządzanie i Marketing"
    ale NIE znajdzie:
    - "Współczesne Pielęgniarstwo"
    """
    if not title:
        return Zrodlo.objects.none()

    # Użyj całego tytułu jako prefiksu (bez dzielenia na słowa)
    # To znajdzie źródła które zaczynają się dokładnie tak jak szukane
    queryset = Zrodlo.objects.filter(nazwa__istartswith=title)

    if exclude_id:
        queryset = queryset.exclude(pk=exclude_id)

    # Filtruj tylko te z aktywnym PBN
    return (
        queryset.filter(pbn_uid__status=ACTIVE)
        .select_related("pbn_uid")
        .order_by(
            models.Case(
                models.When(pbn_uid__mniswId__isnull=False, then=0),
                default=1,
            ),
            "nazwa",
        )
    )


def find_by_trigram(title, exclude_id=None, min_similarity=0.5):
    """
    Znajdź źródła po podobieństwie nazwy używając trigram similarity.
    Szuka bezpośrednio w tabeli Zrodlo.
    """
    if not title:
        return Zrodlo.objects.none()

    queryset = Zrodlo.objects.annotate(
        similarity=TrigramSimilarity("nazwa", title)
    ).filter(similarity__gte=min_similarity)

    if exclude_id:
        queryset = queryset.exclude(pk=exclude_id)

    # Filtruj tylko te z aktywnym PBN
    return (
        queryset.filter(pbn_uid__status=ACTIVE)
        .select_related("pbn_uid")
        .order_by(
            "-similarity",
            models.Case(
                models.When(pbn_uid__mniswId__isnull=False, then=0),
                default=1,
            ),
            "nazwa",
        )
    )


def find_journals_by_issn(journal_skasowane, exclude_existing=True):
    """
    Znajdź Journale w PBN po ISSN lub e-ISSN.
    Domyślnie wyklucza te które już mają odpowiedniki w BPP.
    """
    if not journal_skasowane.issn and not journal_skasowane.eissn:
        return Journal.objects.none()

    q = Q()
    if journal_skasowane.issn:
        q |= Q(issn=journal_skasowane.issn) | Q(eissn=journal_skasowane.issn)
    if journal_skasowane.eissn:
        q |= Q(issn=journal_skasowane.eissn) | Q(eissn=journal_skasowane.eissn)

    queryset = (
        Journal.objects.filter(q).filter(status=ACTIVE).exclude(pk=journal_skasowane.pk)
    )

    if exclude_existing:
        # Wyklucz Journale które już mają odpowiedniki w BPP
        existing_pbn_uids = Zrodlo.objects.filter(pbn_uid__isnull=False).values_list(
            "pbn_uid_id", flat=True
        )
        queryset = queryset.exclude(pk__in=existing_pbn_uids)

    # Posortuj: najpierw z mniswId, potem alfabetycznie
    # Lepiej byłoby sortować po podobieństwie do nazwy ale to wymagałoby dodatkowej adnotacji
    return queryset.order_by(
        models.Case(
            models.When(mniswId__isnull=False, then=0),
            default=1,
        ),
        "title",
    )


def find_journals_by_prefix(title, exclude_existing=True):
    """
    Znajdź Journale w PBN których tytuł zaczyna się tak samo jak przekazany tytuł.
    """
    if not title:
        return Journal.objects.none()

    # Użyj całego tytułu jako prefiksu
    queryset = Journal.objects.filter(title__istartswith=title, status=ACTIVE)

    if exclude_existing:
        existing_pbn_uids = Zrodlo.objects.filter(pbn_uid__isnull=False).values_list(
            "pbn_uid_id", flat=True
        )
        queryset = queryset.exclude(pk__in=existing_pbn_uids)

    return queryset.order_by(
        models.Case(
            models.When(mniswId__isnull=False, then=0),
            default=1,
        ),
        "title",
    )


def find_journals_by_trigram(title, exclude_existing=True, min_similarity=0.5):
    """
    Znajdź Journale w PBN po podobieństwie tytułu.
    """
    if not title:
        return Journal.objects.none()

    queryset = Journal.objects.annotate(
        similarity=TrigramSimilarity("title", title)
    ).filter(similarity__gte=min_similarity, status=ACTIVE)

    if exclude_existing:
        existing_pbn_uids = Zrodlo.objects.filter(pbn_uid__isnull=False).values_list(
            "pbn_uid_id", flat=True
        )
        queryset = queryset.exclude(pk__in=existing_pbn_uids)

    return queryset.order_by(
        "-similarity",
        models.Case(
            models.When(mniswId__isnull=False, then=0),
            default=1,
        ),
        "title",
    )


def _dodaj_issn_dopasowania(
    matches, nazwa_do_wyszukania, name_attr, has_mnisw, bucket, max_results, seen_ids
):
    """Krok ISSN/e-ISSN: rozdziel na (ISSN+NAZWA) i (sam ISSN) i wrzuć do koszyka.

    - ISSN+NAZWA (score 1.0): "najlepsze" gdy ma mniswId, inaczej "dobre".
    - sam ISSN (score 0.9): zawsze "dobre".
    """
    issn_nazwa = []
    issn_only = []
    for obj in matches:
        if obj.pk in seen_ids:
            continue
        nazwa_obj = getattr(obj, name_attr)
        if nazwa_do_wyszukania and nazwa_obj.lower().startswith(
            nazwa_do_wyszukania.lower()
        ):
            issn_nazwa.append(obj)
        else:
            issn_only.append(obj)

    for obj in issn_nazwa[:max_results]:
        seen_ids.add(obj.pk)
        item = (obj, "ISSN+NAZWA", 1.0)
        if has_mnisw(obj):
            bucket["najlepsze"].append(item)
        else:
            bucket["dobre"].append(item)

    for obj in issn_only[:max_results]:
        seen_ids.add(obj.pk)
        bucket["dobre"].append((obj, "ISSN", 0.9))


def _dodaj_prefix_dopasowania(matches, has_mnisw, issn_match, bucket, seen_ids):
    """Krok PREFIX (score 0.8): "najlepsze" tylko gdy ISSN się zgadza i jest
    mniswId, w przeciwnym razie "dobre"."""
    for obj in matches:
        if obj.pk in seen_ids:
            continue
        seen_ids.add(obj.pk)
        item = (obj, "PREFIX", 0.8)
        if issn_match(obj) and has_mnisw(obj):
            bucket["najlepsze"].append(item)
        else:
            bucket["dobre"].append(item)


def _dodaj_similarity_dopasowania(matches, has_mnisw, bucket, seen_ids):
    """Krok SIMILARITY: "dobre" gdy ma mniswId i podobieństwo > 0.7, inaczej
    "akceptowalne"."""
    for obj in matches:
        if obj.pk in seen_ids:
            continue
        seen_ids.add(obj.pk)
        podobienstwo = getattr(obj, "similarity", 0.5)
        item = (obj, "SIMILARITY", podobienstwo)
        if has_mnisw(obj) and podobienstwo > 0.7:
            bucket["dobre"].append(item)
        else:
            bucket["akceptowalne"].append(item)


def _przetworz_strone(
    *,
    bucket,
    nazwa_do_wyszukania,
    name_attr,
    has_mnisw,
    issn_match,
    issn_matches,
    finder_prefix,
    finder_trigram,
    max_results,
):
    """Wykonaj trzy kroki scoringu (ISSN, PREFIX, SIMILARITY) dla jednej tabeli."""
    seen_ids = set()
    _dodaj_issn_dopasowania(
        issn_matches,
        nazwa_do_wyszukania,
        name_attr,
        has_mnisw,
        bucket,
        max_results,
        seen_ids,
    )
    if nazwa_do_wyszukania:
        _dodaj_prefix_dopasowania(
            finder_prefix(nazwa_do_wyszukania)[:max_results],
            has_mnisw,
            issn_match,
            bucket,
            seen_ids,
        )
        _dodaj_similarity_dopasowania(
            finder_trigram(nazwa_do_wyszukania)[:max_results],
            has_mnisw,
            bucket,
            seen_ids,
        )


def znajdz_podobne_zrodla(journal_skasowane, max_results=10):
    """
    Znajduje podobne źródła dla skasowanego czasopisma w PBN.
    Szuka w DWÓCH tabelach: Zrodlo (źródła w BPP) i Journal (źródła PBN które NIE są w BPP).

    Zwraca słownik z dwoma głównymi kategoriami:
    - zrodla_bpp: źródła które już są w BPP (z tabeli Zrodlo)
    - journale_pbn: źródła z PBN które NIE są w BPP (z tabeli Journal)

    Każda kategoria zawiera podkategorie: najlepsze, dobre, akceptowalne
    """
    results = {
        "zrodla_bpp": {"najlepsze": [], "dobre": [], "akceptowalne": []},
        "journale_pbn": {"najlepsze": [], "dobre": [], "akceptowalne": []},
    }

    # Pobierz źródło skasowane jeśli istnieje w BPP
    zrodlo_skasowane = None
    zrodlo_skasowane_id = None
    nazwa_do_wyszukania = journal_skasowane.title  # domyślnie użyj tytułu z PBN

    try:
        zrodlo_skasowane = Zrodlo.objects.get(pbn_uid=journal_skasowane)
        zrodlo_skasowane_id = zrodlo_skasowane.pk
        # Jeśli mamy źródło w BPP, użyj jego nazwy zamiast tytułu z PBN
        nazwa_do_wyszukania = zrodlo_skasowane.nazwa
    except Zrodlo.DoesNotExist:
        pass

    # CZĘŚĆ 1: SZUKANIE W TABELI ZRODLO (źródła już w BPP)
    def zrodlo_has_mnisw(zrodlo):
        return bool(zrodlo.pbn_uid and zrodlo.pbn_uid.mniswId)

    def zrodlo_issn_match(zrodlo):
        # PREFIX może być "najlepsze" TYLKO gdy ISSN się zgadza i mamy
        # skasowane źródło w BPP do porównania.
        if not (zrodlo_skasowane and journal_skasowane):
            return False
        return bool(
            (journal_skasowane.issn and zrodlo.issn == journal_skasowane.issn)
            or (journal_skasowane.eissn and zrodlo.e_issn == journal_skasowane.eissn)
        )

    _przetworz_strone(
        bucket=results["zrodla_bpp"],
        nazwa_do_wyszukania=nazwa_do_wyszukania,
        name_attr="nazwa",
        has_mnisw=zrodlo_has_mnisw,
        issn_match=zrodlo_issn_match,
        issn_matches=find_by_issn(journal_skasowane, exclude_id=zrodlo_skasowane_id),
        finder_prefix=lambda nazwa: find_by_name_prefix(
            nazwa, exclude_id=zrodlo_skasowane_id
        ),
        finder_trigram=lambda nazwa: find_by_trigram(
            nazwa, exclude_id=zrodlo_skasowane_id, min_similarity=0.5
        ),
        max_results=max_results,
    )

    # CZĘŚĆ 2: SZUKANIE W TABELI JOURNAL (źródła PBN które NIE są w BPP)
    def journal_has_mnisw(journal):
        return bool(journal.mniswId)

    def journal_issn_match(journal):
        if not journal_skasowane:
            return False
        return bool(
            (journal_skasowane.issn and journal.issn == journal_skasowane.issn)
            or (journal_skasowane.eissn and journal.eissn == journal_skasowane.eissn)
        )

    _przetworz_strone(
        bucket=results["journale_pbn"],
        nazwa_do_wyszukania=nazwa_do_wyszukania,
        name_attr="title",
        has_mnisw=journal_has_mnisw,
        issn_match=journal_issn_match,
        issn_matches=find_journals_by_issn(journal_skasowane),
        finder_prefix=find_journals_by_prefix,
        finder_trigram=find_journals_by_trigram,
        max_results=max_results,
    )

    # Ogranicz każdą kategorię do max_results i posortuj po podobieństwie
    for main_category in results.values():
        for key in main_category:
            # Sortuj po podobieństwie (trzeci element krotki)
            main_category[key].sort(key=lambda x: x[2], reverse=True)
            main_category[key] = main_category[key][:max_results]

    return results


@wprowadzanie_danych_wymagane
def lista_skasowanych_zrodel(request):
    """Widok listy wszystkich źródeł skasowanych w PBN."""

    # Znajdź wszystkie źródła w BPP, które mają pbn_uid ze statusem DELETED
    zrodla_skasowane = (
        Zrodlo.objects.filter(pbn_uid__status=DELETED)
        .select_related("pbn_uid")
        .annotate(liczba_rekordow=Count("wydawnictwo_ciagle"))
    )

    # Dodaj statystyki
    total_zrodla = zrodla_skasowane.count()
    total_rekordy = sum(z.liczba_rekordow for z in zrodla_skasowane)

    context = {
        "zrodla_skasowane": zrodla_skasowane,
        "total_zrodla": total_zrodla,
        "total_rekordy": total_rekordy,
    }
    return render(
        request, "przemapuj_zrodla_pbn/lista_skasowanych_zrodel.html", context
    )


def _zbuduj_sugerowane_queryset(sugerowane, zrodlo):
    """Zbuduj queryset źródeł BPP do formularza na podstawie sugestii.

    Bez sugestii nie ma czego wybrać — strona odsyła do zwykłego
    przemapowania."""
    wszystkie_zrodla = []
    for kategoria in ["najlepsze", "dobre", "akceptowalne"]:
        wszystkie_zrodla.extend(sugerowane["zrodla_bpp"][kategoria])

    if wszystkie_zrodla:
        # Struktura krotki: (zrodlo, typ_dopasowania, podobienstwo)
        sugerowane_ids = [item[0].pk for item in wszystkie_zrodla]
        return Zrodlo.objects.filter(pk__in=sugerowane_ids)

    return Zrodlo.objects.none()


def _zbierz_wszystkie_journale(sugerowane):
    """Spłaszcz wszystkie sugerowane journale PBN do jednej listy."""
    wszystkie_journale = []
    for kategoria in ["najlepsze", "dobre", "akceptowalne"]:
        wszystkie_journale.extend(sugerowane["journale_pbn"][kategoria])
    return wszystkie_journale


def _rodzaj_czasopisma():
    """Rodzaj źródła dla czasopisma albo ``None``. Słownik BPP ma „periodyk”;
    „czasopismo” — tylko instalacje, które je sobie dopisały."""
    rodzaje = {
        r.nazwa: r
        for r in Rodzaj_Zrodla.objects.filter(nazwa__in=["periodyk", "czasopismo"])
    }
    return rodzaje.get("periodyk") or rodzaje.get("czasopismo")


#: (klucz, tytuł, opis, ikona, klasa plakietki, zwijana)
_GRUPY_DOPASOWAN = [
    (
        "najlepsze",
        gettext_lazy("Najlepsze dopasowania"),
        gettext_lazy(
            "Zgadza się ISSN i nazwa, a czasopismo jest na liście ministerstwa "
            "(ma MNISW ID)."
        ),
        "fi-star",
        "match-type-best",
        False,
    ),
    (
        "dobre",
        gettext_lazy("Dobre dopasowania"),
        gettext_lazy(
            "Zgadza się ISSN albo początek nazwy, albo nazwa jest bardzo podobna "
            "i czasopismo ma MNISW ID."
        ),
        "fi-check",
        "match-type-good",
        False,
    ),
    (
        "akceptowalne",
        gettext_lazy("Akceptowalne dopasowania"),
        gettext_lazy(
            "Tylko podobna nazwa (co najmniej w połowie), bez zgodnego ISSN — to "
            "może być zupełnie inne czasopismo, sprawdź je przed wyborem."
        ),
        "fi-info",
        "match-type-acceptable",
        True,
    ),
]

_OPISY_DOPASOWANIA = {
    "ISSN+NAZWA": gettext_lazy("ISSN i nazwa"),
    "ISSN": "ISSN",
    "PREFIX": gettext_lazy("początek nazwy"),
}


def _pozycja(typ, obiekt, dopasowanie, podobienstwo):
    journal = typ == PrzeMapowanieZrodlaForm.TYP_JOURNAL
    pbn = obiekt if journal else obiekt.pbn_uid
    return {
        "typ": typ,
        "pk": obiekt.pk,
        "obiekt": obiekt,
        "nazwa": obiekt.title if journal else obiekt.nazwa,
        "issn": obiekt.issn,
        "e_issn": obiekt.eissn if journal else obiekt.e_issn,
        "mnisw_id": pbn.mniswId if pbn else None,
        "dopasowanie": _OPISY_DOPASOWANIA.get(dopasowanie)
        or _("podobna nazwa (%(procent)s)") % {"procent": f"{podobienstwo:.0%}"},
    }


def _grupy_dopasowan(sugerowane):
    """Podpowiedzi od najlepszych; w grupie najpierw źródła z BPP, potem
    czasopisma z PBN."""
    grupy = []
    for klucz, tytul, opis, ikona, klasa, zwijana in _GRUPY_DOPASOWAN:
        pozycje = [
            _pozycja(typ, *krotka)
            for typ, tabela in (
                (PrzeMapowanieZrodlaForm.TYP_ZRODLO, "zrodla_bpp"),
                (PrzeMapowanieZrodlaForm.TYP_JOURNAL, "journale_pbn"),
            )
            for krotka in sugerowane[tabela][klucz]
        ]
        if not pozycje:
            continue
        grupy.append(
            {
                "tytul": tytul,
                "opis": opis,
                "ikona": ikona,
                "klasa": klasa,
                "pozycje": pozycje,
                "zwijana": zwijana,
                # Nic lepszego nie ma — nie chowaj jedynych podpowiedzi.
                "otwarta": not grupy,
            }
        )
    return grupy


def _utworz_zrodlo_z_journala(request, journal_docelowy, rodzaj):
    """Utwórz nowe Zrodlo na podstawie wybranego Journal z PBN."""
    zrodlo_nowe = Zrodlo.objects.create(
        nazwa=journal_docelowy.title or "",
        issn=journal_docelowy.issn or "",
        e_issn=journal_docelowy.eissn or "",
        pbn_uid=journal_docelowy,
        rodzaj=rodzaj,
    )
    zarejestruj_utworzenie(
        request.user,
        zrodlo_nowe,
        f"Utworzono z czasopisma PBN {journal_docelowy.pk} (przemapowanie źródeł PBN).",
    )
    return zrodlo_nowe


class BladPrzemapowania(Exception):
    """Przemapowania nie można wykonać — treść jest dla użytkownika."""


def _zrodlo_docelowe(request, form):
    """Źródło docelowe (utworzone z czasopisma PBN, jeśli takie wybrano).

    W transakcji przemapowania: błąd nie zostawia pustego źródła."""
    if form.cleaned_data.get("typ_wyboru") != PrzeMapowanieZrodlaForm.TYP_JOURNAL:
        zrodlo_nowe = form.cleaned_data["zrodlo_docelowe"]
        if zrodlo_nowe.pbn_uid and zrodlo_nowe.pbn_uid.status == DELETED:
            raise BladPrzemapowania(
                _(
                    "Nie można przemapować na źródło, które również jest skasowane w PBN!"
                )
            )
        return zrodlo_nowe

    # Blokada czasopisma: dwa równoczesne „Potwierdź” nie utworzą dwóch źródeł.
    journal = Journal.objects.select_for_update(no_key=True).get(
        pk=form.cleaned_data["journal_docelowy"]
    )
    if journal.status == DELETED:
        raise BladPrzemapowania(
            _("Nie można przemapować na źródło, które również jest skasowane w PBN!")
        )
    if Zrodlo.objects.filter(pbn_uid=journal).exists():
        raise BladPrzemapowania(
            _(
                "Źródło z tego czasopisma PBN właśnie zostało dodane do BPP — "
                "wybierz je z listy."
            )
        )
    rodzaj = _rodzaj_czasopisma()
    if rodzaj is None:
        raise BladPrzemapowania(
            _(
                "Nie można utworzyć źródła z czasopisma PBN: w słowniku rodzajów "
                "źródeł nie ma pozycji „periodyk”."
            )
        )
    return _utworz_zrodlo_z_journala(request, journal, rodzaj)


def _zbierz_rekordy_do_przemapowania(zrodlo):
    """Zablokuj publikacje źródła i zwróć (log, publikacje).

    Blokada (``SELECT … FOR UPDATE``) jest po to, żeby aktualizacja, log
    operacji i historia objęły TEN SAM zestaw rekordów — bez niej drugi
    redaktor mógłby w międzyczasie przenieść publikację gdzie indziej,
    a ona i tak trafiłaby do logu i historii. Źródło mają tylko wydawnictwa
    ciągłe; klucz w logu zostaje w formacie widoku ``Rekord``
    (``[content_type_id, object_id]``).
    """
    ct_id = ContentType.objects.get_for_model(Wydawnictwo_Ciagle).pk
    prace = list(
        Wydawnictwo_Ciagle.objects.select_for_update(of=("self",))
        .filter(zrodlo=zrodlo)
        .order_by("pk")
    )
    rekordy_historia = [
        {
            "id": [ct_id, praca.pk],
            "tytul": praca.tytul_oryginalny,
            "rok": praca.rok,
            "opis_bibliograficzny": praca.opis_bibliograficzny_cache or "",
        }
        for praca in prace
    ]
    return rekordy_historia, prace


def _dodaj_rekordy_do_kolejki_pbn(request, rekordy_do_wyslania):
    """Dodaj rekordy do kolejki eksportu PBN, zwracając (sukces, lista_bledow)."""
    sukces_pbn = 0
    bledy_pbn = []
    # Rozwiąż uczelnię raz, poza pętlą (na multi-hosted decyduje, do którego
    # PBN-a wpis zostanie wysłany). Przywrócone po scaleniu dev — refaktor C901
    # na dev zgubił ten argument.
    uczelnia = Uczelnia.objects.get_for_request(request)
    if not wysylka_do_pbn_wlaczona(uczelnia):
        return sukces_pbn, bledy_pbn
    for original_rekord in rekordy_do_wyslania:
        try:
            PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
                request.user, original_rekord, uczelnia=uczelnia
            )
            sukces_pbn += 1
        except Exception as e:
            zaloguj_polkniety_wyjatek(
                f"Dodawanie rekordu do kolejki eksportu PBN "
                f"przy przemapowaniu źródła PBN "
                f"(rekord pk={original_rekord.pk})",
                logger=logger,
            )
            bledy_pbn.append(
                _("Rekord %(pk)s: %(blad)s") % {"pk": original_rekord.pk, "blad": e}
            )
    return sukces_pbn, bledy_pbn


def _obsluz_confirm(request, zrodlo, form):
    """Obsłuż potwierdzone przemapowanie. Zwróć HttpResponse (redirect) lub
    None gdy należy wyrenderować stronę (np. po błędzie)."""
    try:
        with transaction.atomic():
            rekordy_historia, rekordy_do_wyslania = _zbierz_rekordy_do_przemapowania(
                zrodlo
            )
            if not rekordy_do_wyslania:
                raise BladPrzemapowania(
                    _("To źródło nie ma już żadnych prac — nie ma czego przemapowywać.")
                )
            wstrzymaj_wysylke(rekordy_do_wyslania)
            zrodlo_nowe = _zrodlo_docelowe(request, form)

            prace_pks = [praca.pk for praca in rekordy_do_wyslania]
            # Wpis w historii każdej pracy: kto, kiedy, z jakiego źródła na
            # jakie — z identyfikatorami obu źródeł, UID-em skasowanego
            # czasopisma PBN i numerem operacji, po którym da się trafić do
            # logu przemapowań (FD#508).
            komentarz = (
                f"Przemapowano źródło skasowane w PBN "
                f"{opis_zrodla(zrodlo, pbn_uid=True)} → {opis_zrodla(zrodlo_nowe)}"
            )
            with zmiany_rekordow(
                request.user,
                Wydawnictwo_Ciagle,
                prace_pks,
                komentarz + " (przemapowanie źródeł PBN).",
            ) as zmiana:
                liczba_rekordow_updated = Wydawnictwo_Ciagle.objects.filter(
                    pk__in=prace_pks
                ).update(zrodlo=zrodlo_nowe)

                # Zapisz log operacji
                operacja = PrzeMapowanieZrodla.objects.create(
                    zrodlo_skasowane_pbn_uid=zrodlo.pbn_uid,
                    zrodlo_stare=zrodlo,
                    zrodlo_nowe=zrodlo_nowe,
                    liczba_rekordow=liczba_rekordow_updated,
                    utworzono_przez=request.user,
                    rekordy_historia=rekordy_historia,
                )
                zmiana.komentarz = (
                    f"{komentarz} (przemapowanie źródeł PBN nr {operacja.pk})."
                )

            sukces_pbn, bledy_pbn = _dodaj_rekordy_do_kolejki_pbn(
                request, rekordy_do_wyslania
            )

            if form.cleaned_data["typ_wyboru"] == PrzeMapowanieZrodlaForm.TYP_JOURNAL:
                messages.info(
                    request,
                    _('Utworzono nowe źródło "%(nazwa)s" na podstawie danych z PBN.')
                    % {"nazwa": zrodlo_nowe.nazwa},
                )
            komunikat = ngettext(
                'Pomyślnie przemapowano %(liczba)s rekord ze źródła "%(stare)s" '
                'do źródła "%(nowe)s".',
                'Pomyślnie przemapowano %(liczba)s rekordów ze źródła "%(stare)s" '
                'do źródła "%(nowe)s".',
                liczba_rekordow_updated,
            ) % {
                "liczba": liczba_rekordow_updated,
                "stare": zrodlo,
                "nowe": zrodlo_nowe,
            }
            if sukces_pbn:
                komunikat += " " + ngettext(
                    "Dodano %(liczba)s rekord do kolejki eksportu PBN.",
                    "Dodano %(liczba)s rekordów do kolejki eksportu PBN.",
                    sukces_pbn,
                ) % {"liczba": sukces_pbn}
            messages.success(request, komunikat)

            if bledy_pbn:
                messages.warning(
                    request,
                    ngettext(
                        "Wystąpiły błędy przy dodawaniu %(liczba)s rekordu do "
                        "kolejki PBN. Szczegóły: %(szczegoly)s",
                        "Wystąpiły błędy przy dodawaniu %(liczba)s rekordów do "
                        "kolejki PBN. Szczegóły: %(szczegoly)s",
                        len(bledy_pbn),
                    )
                    % {"liczba": len(bledy_pbn), "szczegoly": "; ".join(bledy_pbn[:5])},
                )

            return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

    except (BladPrzemapowania, TrwaWysylkaDoPBN) as e:
        komunikat = str(e)
        messages.error(
            request, _("Nie przemapowano źródła: %(blad)s") % {"blad": komunikat}
        )
        return redirect("przemapuj_zrodla_pbn:przemapuj_zrodlo", zrodlo_id=zrodlo.pk)
    except Exception as e:
        capture_exception(sys.exc_info())
        messages.error(
            request, _("Wystąpił błąd podczas przemapowania: %(blad)s") % {"blad": e}
        )

    return None


def _obsluz_preview(request, zrodlo, form, liczba_rekordow, sugerowane):
    """Wyrenderuj podgląd zmian przed przemapowaniem."""
    typ_wyboru = form.cleaned_data.get("typ_wyboru")

    journal_docelowy = None
    if typ_wyboru == PrzeMapowanieZrodlaForm.TYP_JOURNAL:
        journal_docelowy = Journal.objects.get(pk=form.cleaned_data["journal_docelowy"])
        zrodlo_nowe_nazwa = _("%(tytul)s (NOWE ze źródła PBN)") % {
            "tytul": journal_docelowy.title
        }
        zrodlo_nowe = None  # Będzie utworzone dopiero po zatwierdzeniu
    else:
        zrodlo_nowe = form.cleaned_data["zrodlo_docelowe"]
        zrodlo_nowe_nazwa = str(zrodlo_nowe)

    rekordy_przyklad = Rekord.objects.filter(zrodlo=zrodlo)[:10]

    context = {
        "zrodlo": zrodlo,
        "zrodlo_nowe": zrodlo_nowe,
        "zrodlo_nowe_nazwa": zrodlo_nowe_nazwa,
        "journal_docelowy": journal_docelowy,
        "liczba_rekordow": liczba_rekordow,
        "rekordy_przyklad": rekordy_przyklad,
        "form": form,
        "preview": True,
        "sugerowane": sugerowane,
        "wysylka_do_pbn": wysylka_do_pbn_wlaczona(
            Uczelnia.objects.get_for_request(request)
        ),
    }
    return render(request, "przemapuj_zrodla_pbn/przemapuj_zrodlo.html", context)


@wprowadzanie_danych_wymagane
def przemapuj_zrodlo(request, zrodlo_id):
    """Główny widok do przemapowania źródła."""
    zrodlo = get_object_or_404(Zrodlo, pk=zrodlo_id)

    # Sprawdź czy źródło jest faktycznie skasowane w PBN
    if not zrodlo.pbn_uid or zrodlo.pbn_uid.status != DELETED:
        messages.error(
            request,
            _("To źródło nie jest skasowane w PBN. Nie można go przemapować."),
        )
        return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

    # Policz liczbę rekordów
    liczba_rekordow = Rekord.objects.filter(zrodlo=zrodlo).count()

    # Znajdź podobne źródła (w obu tabelach)
    sugerowane = znajdz_podobne_zrodla(zrodlo.pbn_uid)
    sugerowane_queryset = _zbuduj_sugerowane_queryset(sugerowane, zrodlo)
    wszystkie_journale = _zbierz_wszystkie_journale(sugerowane)

    if request.method == "POST":
        form = PrzeMapowanieZrodlaForm(
            request.POST,
            zrodlo_skasowane=zrodlo,
            sugerowane_zrodla=sugerowane_queryset,
            sugerowane_journale=wszystkie_journale,
        )

        if "confirm" in request.POST and form.is_valid():
            odpowiedz = _obsluz_confirm(request, zrodlo, form)
            if odpowiedz is not None:
                return odpowiedz
        elif "preview" in request.POST and form.is_valid():
            return _obsluz_preview(request, zrodlo, form, liczba_rekordow, sugerowane)
    else:
        form = PrzeMapowanieZrodlaForm(
            zrodlo_skasowane=zrodlo,
            sugerowane_zrodla=sugerowane_queryset,
            sugerowane_journale=wszystkie_journale,
        )

    # Pobierz historię przemapowań dla tego źródła
    historia = PrzeMapowanieZrodla.objects.filter(zrodlo_stare=zrodlo).select_related(
        "zrodlo_nowe", "utworzono_przez"
    )[:10]

    context = {
        "zrodlo": zrodlo,
        "liczba_rekordow": liczba_rekordow,
        "form": form,
        "preview": False,
        "sugerowane": sugerowane,
        "grupy": _grupy_dopasowan(sugerowane),
        "historia": historia,
    }
    return render(request, "przemapuj_zrodla_pbn/przemapuj_zrodlo.html", context)


@wprowadzanie_danych_wymagane
def usun_zrodlo(request, zrodlo_id):
    """Usuwa źródło skasowane w PBN, które nie ma żadnych rekordów."""
    zrodlo = get_object_or_404(Zrodlo, pk=zrodlo_id)

    # Sprawdź czy źródło jest faktycznie skasowane w PBN
    if not zrodlo.pbn_uid or zrodlo.pbn_uid.status != DELETED:
        messages.error(
            request, _("To źródło nie jest skasowane w PBN. Nie można go usunąć.")
        )
        return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

    # Policz liczbę rekordów — RAZEM z koszem. ``Rekord`` kosza nie widzi,
    # a źródło używane przez publikację z kosza nie może trafić do kosza
    # (guard ``Zrodlo``), więc bez tego operator dostałby ogólny błąd.
    liczba_rekordow = Rekord.objects.filter(zrodlo=zrodlo).count()
    liczba_w_koszu = Wydawnictwo_Ciagle.deleted_objects.filter(zrodlo=zrodlo).count()

    if liczba_rekordow > 0:
        messages.error(
            request,
            ngettext(
                "To źródło ma %(liczba)s rekord. Nie można usunąć źródła "
                "z rekordami. Użyj funkcji przemapowania.",
                "To źródło ma %(liczba)s rekordów. Nie można usunąć źródła "
                "z rekordami. Użyj funkcji przemapowania.",
                liczba_rekordow,
            )
            % {"liczba": liczba_rekordow},
        )
        return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

    if liczba_w_koszu > 0:
        messages.error(
            request,
            ngettext(
                "Źródła nie można usunąć — używa go %(liczba)s publikacja "
                "w koszu. Przemapuj ją na inne źródło (przywróć ją z kosza) albo "
                "usuń ją z kosza trwale, a potem usuń źródło.",
                "Źródła nie można usunąć — używa go %(liczba)s publikacji "
                "w koszu. Przemapuj je na inne źródło (przywróć je z kosza) albo "
                "usuń je z kosza trwale, a potem usuń źródło.",
                liczba_w_koszu,
            )
            % {"liczba": liczba_w_koszu},
        )
        return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

    if request.method == "POST":
        try:
            with transaction.atomic():
                # Zapisz log operacji przed usunięciem
                PrzeMapowanieZrodla.objects.create(
                    typ_operacji=PrzeMapowanieZrodla.TYP_USUNIECIE,
                    zrodlo_skasowane_pbn_uid=zrodlo.pbn_uid,
                    zrodlo_stare=zrodlo,
                    zrodlo_nowe=None,
                    liczba_rekordow=0,
                    utworzono_przez=request.user,
                    rekordy_historia=[],
                )

                # Zapisz informacje o źródle przed usunięciem
                nazwa_zrodla = str(zrodlo)

                # Usuń źródło (z wpisem w historii — inaczej zniknęłoby bez
                # śladu w adminie).
                zarejestruj_usuniecie(
                    request.user,
                    zrodlo,
                    "Usunięto źródło skasowane w PBN, bez rekordów "
                    "(przemapowanie źródeł PBN).",
                )
                zrodlo.delete()

                messages.success(
                    request,
                    _('Pomyślnie usunięto źródło "%(nazwa)s" z systemu BPP.')
                    % {"nazwa": nazwa_zrodla},
                )
                return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

        except ProtectedError as e:
            # Guard kosza: źródło nadal jest gdzieś używane — czytelny
            # komunikat zamiast ogólnego „wystąpił błąd".
            messages.error(request, e.args[0])
            return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")
        except Exception as e:
            capture_exception(sys.exc_info())
            messages.error(
                request, _("Wystąpił błąd podczas usuwania: %(blad)s") % {"blad": e}
            )
            return redirect("przemapuj_zrodla_pbn:lista_skasowanych_zrodel")

    # GET - pokaż stronę potwierdzenia
    context = {
        "zrodlo": zrodlo,
        "liczba_rekordow": liczba_rekordow,
    }
    return render(request, "przemapuj_zrodla_pbn/usun_zrodlo.html", context)
