import unicodedata
from typing import Any

from django.db import models
from django.utils.datastructures import CaseInsensitiveMapping
from django.utils.functional import cached_property
from queryset_sequence import QuerySetSequence

from bpp.models import (
    Autor,
    Crossref_Mapper,
    Jezyk,
    Licencja_OpenAccess,
    Rekord,
    Wydawca,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
    Zrodlo,
)
from crossref_bpp.utils import json_format_with_wrap, perform_trigram_search
from import_common.core import (
    _try_match_zrodlo_by_issn,
    matchuj_wydawce,
    normalize_zrodlo_nazwa_for_db_lookup,
    normalize_zrodlo_skrot_for_db_lookup,
    normalized_db_title,
    normalized_db_zrodlo_nazwa,
    normalized_db_zrodlo_skrot,
    znajdz_kandydatow_autora,
    zrodla_po_tytule_bez_diakrytykow,
)
from import_common.normalization import (
    normalize_doi,
    normalize_first_name,
    normalize_isbn,
    normalize_issn,
    normalize_last_name,
    normalize_orcid,
    normalize_publisher,
)
from import_common.zgodnosc_osob import zgodna_z_autorem


class StatusPorownania(models.TextChoices):
    DOKLADNE = "ok", "dokładne (identyczne dane po obu stronach)"
    LUZNE = "luzne", "luźne (może być nieprawidłowe)"
    WYMAGA_INGERENCJI = (
        "user",
        "wymaga ręcznego wybrania (dwa lub więcej dokładne wyniki)",
    )
    BRAK = "brak", "brak porównania"
    BLAD = "blad", "błąd porównania - pusty lub niepoprawny parametr wejściowy"


class WynikPorownania:
    def __init__(
        self,
        status: StatusPorownania,
        opis: str = "",
        rekordy: [list[models.Model,] | None] = None,
        *,
        sugerowany=None,
        kandydaci=None,
        zduplikowane_zrodla=None,
    ):
        self.status = status
        self.opis = opis
        self.rekordy = rekordy
        # `sugerowany`: best-of-N rekord wskazany jako preselekcja w UI
        # (ustawiany przez Komparator przy WYMAGA_INGERENCJI). `kandydaci`:
        # opcjonalna lista obiektów z metadanymi (np. KandydatAutora) do
        # zapisu w tabeli kandydatów importowanego autora.
        self.sugerowany = sugerowany
        self.kandydaci = kandydaci
        # `zduplikowane_zrodla`: rekordy źródeł, które zablokowały jednoznaczne
        # dopasowanie, bo są zduplikowane w bazie (ta sama nazwa/skrót, różne
        # ISSN-y). Warstwa widoku odsyła wtedy użytkownika do deduplikatora
        # źródeł (FD#422).
        self.zduplikowane_zrodla = zduplikowane_zrodla or []

    @cached_property
    def rekord_po_stronie_bpp(self):
        """Zwróć pierwszy rekord z self.rekordy jeżeli wynik porównania jest dokładny lub luźny"""
        ile_rekordow = 0
        if hasattr(
            self.rekordy,
            "exists",
        ):
            ile_rekordow = self.rekordy.count()
            pierwszy_rekord = self.rekordy.first()
        elif hasattr(self.rekordy, "__len__"):
            ile_rekordow = len(self.rekordy)
            pierwszy_rekord = self.rekordy[0]

        if (
            self.status in (StatusPorownania.DOKLADNE, StatusPorownania.LUZNE)
            and ile_rekordow == 1
        ):
            return pierwszy_rekord


NIEPRAWIDLOWY_FORMAT_DANYCH = WynikPorownania(
    StatusPorownania.BLAD, "nieprawidłowy format danych"
)
BRAK_DOPASOWANIA = WynikPorownania(StatusPorownania.BLAD, "brak dopasowania")


class Komparator:
    class atrybuty:
        do_porownania_rekordu = [
            "DOI",
            "alternative-id",
            "title",
        ]

        do_zmatchowania = do_porownania_rekordu + [
            "ISSN",
            "issn-type",
            "ISBN",
            "isbn-type",
            "publisher-location",
            "link",
            "short-container-title",
            "container-title",
            "type",
            "language",
            "license",
            "publisher",
            "URL",
            "resource",
            "author",
        ]

        do_skopiowania = [
            "abstract",
            "article-number",
            "issue",
            "original-title",
            "page",
            "subject",
            "volume",
            "edition-number",
        ]

        ignorowane = [
            "content-domain",
            "created",
            "deposited",
            "indexed",
            "is-referenced-by-count",
            "issued",
            "journal-issue",
            "member",
            "published",
            "published-online",
            "reference",
            "reference-count",
            "references-count",
            "relation",
            "short-title",
            "source",
            "subtitle",
            "prefix",
            "score",
        ]

        wszystkie = do_skopiowania + do_zmatchowania + ignorowane

    @classmethod
    def porownaj(cls, atrybut: str, wartosc_z_crossref: Any):
        atrybut = atrybut.replace("-", "_")
        fn = getattr(cls, f"porownaj_{atrybut}", None)
        if fn is None:
            return WynikPorownania(
                StatusPorownania.BLAD,
                "brak funkcji w oprogramowaniu BPP do porównania tego atrybutu",
            )
        return fn(wartosc_z_crossref)

    @classmethod
    def znajdz(cls, *args, **kwargs):
        return Rekord.objects.filter(*args, **kwargs).order_by("-ostatnio_zmieniony")[
            :10
        ]

    @classmethod
    def znajdz_w_tabelach(cls, _wylacznie_zwarte=False, *args, **kwargs):
        qs1 = Wydawnictwo_Zwarte.objects.filter(*args, **kwargs).order_by(
            "-ostatnio_zmieniony"
        )
        if not _wylacznie_zwarte:
            qs2 = Wydawnictwo_Ciagle.objects.filter(*args, **kwargs).order_by(
                "-ostatnio_zmieniony"
            )
            ret = QuerySetSequence(qs1, qs2)
        else:
            ret = qs1

        return ret.order_by("-ostatnio_zmieniony")[:10]

    @classmethod
    def porownaj_DOI(cls, wartosc):
        doi = normalize_doi(wartosc)

        if not doi:
            return WynikPorownania(StatusPorownania.BLAD, "puste DOI")

        ile = cls.znajdz(doi__iexact=doi)

        if not ile.exists():
            return WynikPorownania(StatusPorownania.BRAK, "brak takiego DOI w bazie")

        if ile.count() == 1:
            return WynikPorownania(
                StatusPorownania.DOKLADNE,
                "w BPP jest dokładnie jeden taki rekord o takim DOI",
                rekordy=ile,
            )

        # wiecej, jak jeden rekord
        return WynikPorownania(
            StatusPorownania.WYMAGA_INGERENCJI,
            "więcej, nż jeden rekord w BPP o takim DOI",
            rekordy=ile,
        )

    porownaj_alternative_id = porownaj_DOI

    @classmethod
    def porownaj_ISSN(cls, wartosc):
        issn = normalize_issn(wartosc)
        if issn is None:
            return WynikPorownania(StatusPorownania.BLAD, "niepirawidłowy ISSN")

        for fld in "issn", "e_issn":
            kw = {f"{fld}__icontains": issn}

            ile = cls.znajdz_w_tabelach(**kw)

            if not ile.exists():
                continue

            if ile.count() == 1:
                return WynikPorownania(
                    StatusPorownania.DOKLADNE,
                    "w BPP jest dokładnie jeden taki rekord o takim ISSN lub E-ISSN",
                    rekordy=ile,
                )

            # wiecej, jak jeden rekord
            return WynikPorownania(
                StatusPorownania.WYMAGA_INGERENCJI,
                "więcej, nż jeden rekord w BPP o takim ISSN lub E-ISSN",
                rekordy=ile,
            )

        return WynikPorownania(
            StatusPorownania.BRAK, "brak rekordów o takim ISSN lub E-ISSN w BPP"
        )

    @classmethod
    def porownaj_ISBN(cls, wartosc):
        isbn = normalize_isbn(wartosc)
        if isbn is None:
            return WynikPorownania(StatusPorownania.BLAD, "niepirawidłowy ISBN")

        for fld in "isbn", "e_isbn":
            kw = {f"{fld}__icontains": isbn}

            ile = cls.znajdz_w_tabelach(_wylacznie_zwarte=True, **kw)

            if not ile.exists():
                continue

            if ile.count() == 1:
                return WynikPorownania(
                    StatusPorownania.DOKLADNE,
                    "w BPP jest dokładnie jeden taki rekord o takim ISBN lub E-ISBN",
                    rekordy=ile,
                )

            # wiecej, jak jeden rekord
            return WynikPorownania(
                StatusPorownania.WYMAGA_INGERENCJI,
                "więcej, nż jeden rekord w BPP o takim ISBN lub E-ISBN",
                rekordy=ile,
            )

        return WynikPorownania(
            StatusPorownania.BRAK, "brak rekordów o takim ISBN lub E-ISBN w BPP"
        )

    @classmethod
    def porownaj_issn_type(cls, wartosc):
        return cls.porownaj_ISSN(wartosc.get("value"))

    @classmethod
    def porownaj_isbn_type(cls, wartosc):
        return cls.porownaj_ISBN(wartosc.get("value"))

    @classmethod
    def porownaj_URL(cls, wartosc):
        if (
            wartosc is None
            or not isinstance(wartosc, str)
            or not wartosc
            or not wartosc.strip()
        ):
            return WynikPorownania(StatusPorownania.BLAD, "nieprawidłowy URL")

        if (
            wartosc.lower().find("dx.doi.org/") > -1
            or wartosc.lower().find("doi.org/") > -1
        ):
            return WynikPorownania(
                StatusPorownania.BLAD,
                "URL wyglada na zakodowany numer DOI, nie wykonuję porównania",
            )

        for fld in "www", "public_www":
            kw = {f"{fld}__icontains": wartosc}

            ile = cls.znajdz_w_tabelach(**kw)

            if not ile.exists():
                continue

            if ile.count() == 1:
                return WynikPorownania(
                    StatusPorownania.DOKLADNE,
                    "w BPP jest dokładnie jeden taki rekord o takim adresie WWW",
                    rekordy=ile,
                )

            # wiecej, jak jeden rekord
            return WynikPorownania(
                StatusPorownania.WYMAGA_INGERENCJI,
                "więcej, nż jeden rekord w BPP o takim adresie WWW",
                rekordy=ile,
            )

        return WynikPorownania(
            StatusPorownania.BRAK, "brak rekordów o takiej stronie WWW w BPP"
        )

    @classmethod
    def porownaj_link(cls, wartosc):
        return cls.porownaj_URL(wartosc.get("URL"))

    @classmethod
    def porownaj_resource(cls, wartosc):
        return cls.porownaj_link(wartosc.get("primary"))

    @classmethod
    def porownaj_author(cls, wartosc):
        if wartosc is None or not isinstance(wartosc, dict):
            return NIEPRAWIDLOWY_FORMAT_DANYCH

        wartosc = CaseInsensitiveMapping(wartosc)

        orcid = normalize_orcid(wartosc.get("orcid"))
        if orcid:
            ret = None
            try:
                ret = Autor.objects.get(orcid__iexact=orcid)
            except Autor.DoesNotExist:
                pass
            # BPP-3V: ORCID z danych źródła bywa błędny (zamienione numery
            # współautorów u wydawcy, ORCID przypięty przez GROBID kolejnej
            # osobie). Autor o wyraźnie innym nazwisku lub imieniu to nie
            # dopasowanie — szukamy dalej po imieniu i nazwisku.
            if ret and zgodna_z_autorem(
                wartosc.get("family"), wartosc.get("given"), ret
            ):
                return WynikPorownania(
                    StatusPorownania.DOKLADNE, "dopasowanie po ORCID", rekordy=[ret]
                )

        nazwisko = normalize_last_name(wartosc.get("family"))
        imiona = normalize_first_name(wartosc.get("given"))
        if not (nazwisko and imiona):
            return BRAK_DOPASOWANIA

        kandydaci = znajdz_kandydatow_autora(imiona, nazwisko, max_wyniki=10)
        if not kandydaci:
            return BRAK_DOPASOWANIA

        best = kandydaci[0]
        if len(kandydaci) == 1:
            # Pojedynczy kandydat. DOKLADNE tylko gdy wpadliśmy w iexact full,
            # inaczej LUZNE — sygnalizujemy że pewność jest niższa.
            status = (
                StatusPorownania.DOKLADNE
                if best.pewnosc >= 1.0
                else StatusPorownania.LUZNE
            )
            return WynikPorownania(
                status,
                f"jeden autor ({best.powod}, pewność {best.pewnosc:.2f})",
                rekordy=[best.autor],
                sugerowany=best.autor,
                kandydaci=kandydaci,
            )

        info_best = f"{best.powod}, {best.publikacji} publikacji"
        if best.autor.orcid:
            info_best += ", ORCID"
        return WynikPorownania(
            StatusPorownania.WYMAGA_INGERENCJI,
            f"{len(kandydaci)} kandydatów; sugerowany: {best.autor} ({info_best})",
            rekordy=[k.autor for k in kandydaci],
            sugerowany=best.autor,
            kandydaci=kandydaci,
        )

    @staticmethod
    def _issn_konflikt(rekordy):
        """Czy grupa rekordów deklaruje sprzeczne (niepuste) ISSN-y?

        Prawdziwe duplikaty tego samego czasopisma mają ten sam ISSN (albo
        część z nich pusty). Różne, niepuste ISSN-y to sygnał, że to dwa
        różne czasopisma o przypadkowo identycznej nazwie — wtedy NIE wolno
        ich scalać.
        """
        issny = {(r.issn or "").strip() for r in rekordy} - {""}
        e_issny = {(r.e_issn or "").strip() for r in rekordy} - {""}
        return len(issny) > 1 or len(e_issny) > 1

    @staticmethod
    def _reprezentant_duplikatow(rekordy):
        """Wybierz „aktywny" rekord z grupy duplikatów.

        Preferuj rekord z największą liczbą powiązanych publikacji (to ten
        realnie używany), a przy remisie najniższe pk (rekord pierwotny).
        Dzięki temu import nie podpina prac pod martwy, pusty duplikat.
        """
        liczby = (
            Wydawnictwo_Ciagle.objects.filter(zrodlo__in=[r.pk for r in rekordy])
            .values("zrodlo")
            .annotate(n=models.Count("pk"))
        )
        licznik = {row["zrodlo"]: row["n"] for row in liczby}
        return max(rekordy, key=lambda r: (licznik.get(r.pk, 0), -r.pk))

    @staticmethod
    def _scal_duplikaty_zrodel(rekordy, atrybut, normalizator):
        """Scal zdublowane źródła o identycznej (znormalizowanej) wartości.

        W bazach trafiają się zdublowane źródła o tej samej nazwie/skrócie
        (często powstałe właśnie przez nieudane dopasowanie przy imporcie).
        Wyszukiwanie trygramowe zwraca wtedy >1 rekord, a
        ``rekord_po_stronie_bpp`` rezygnuje (zwraca None dla liczby ≠ 1), więc
        źródło zostaje niedopasowane (FD#422). Tu redukujemy każdą grupę
        prawdziwych duplikatów do jednego „aktywnego" reprezentanta.

        Grupy o sprzecznych ISSN-ach (różne czasopisma, ta sama nazwa) NIE są
        scalane — zostają rozdzielone, więc dalej trafiają w ścieżkę ręcznego
        wyboru zamiast w cichy, potencjalnie błędny auto-match.

        Zwraca krotkę ``(rekordy, blokujace)``: ``rekordy`` to lista po
        deduplikacji, a ``blokujace`` to rekordy z grup, których NIE scalono
        z powodu konfliktu ISSN — to one blokują jednoznaczne dopasowanie i na
        ich podstawie warstwa widoku odsyła do deduplikatora źródeł.
        """
        grupy = {}
        for rekord in rekordy:
            klucz = normalizator(getattr(rekord, atrybut) or "")
            grupy.setdefault(klucz, []).append(rekord)

        wynik = []
        blokujace = []
        for grupa in grupy.values():
            if len(grupa) == 1:
                wynik.append(grupa[0])
            elif Komparator._issn_konflikt(grupa):
                wynik.extend(grupa)
                blokujace.extend(grupa)
            else:
                wynik.append(Komparator._reprezentant_duplikatow(grupa))
        return wynik, blokujace

    @classmethod
    def porownaj_short_container_title(cls, wartosc):
        poszukiwania = [wartosc]
        if wartosc.lower().startswith("the "):
            poszukiwania.append(wartosc[4:])

        for ciag in poszukiwania:
            tgrm = perform_trigram_search(
                Zrodlo.objects.exclude(skrot="").exclude(skrot=None),
                normalized_db_zrodlo_skrot,
                normalize_zrodlo_skrot_for_db_lookup(ciag),
            )
            if tgrm:
                rekordy, zduplikowane = cls._scal_duplikaty_zrodel(
                    tgrm, "skrot", normalize_zrodlo_skrot_for_db_lookup
                )
                return WynikPorownania(
                    StatusPorownania.LUZNE,
                    "luźne porównanie tytułu wg funkcji podobieństwa trygramów",
                    rekordy=rekordy,
                    zduplikowane_zrodla=zduplikowane,
                )

        return BRAK_DOPASOWANIA

    @staticmethod
    def _nazwa_bez_diakrytykow(s):
        """Klucz grupowania duplikatów źródeł ignorujący diakrytyki.

        „Védelem Tudomány" i „Vedelem Tudomany" to ten sam tytuł; drugi
        wariant mógł powstać przy wcześniejszym, nieudanym dopasowaniu
        (FD#460). Bez tego oba lądowały w osobnych grupach i źródło
        zostawało niedopasowane.
        """
        s = unicodedata.normalize("NFKD", normalize_zrodlo_nazwa_for_db_lookup(s))
        return "".join(c for c in s if not unicodedata.combining(c))

    @classmethod
    def porownaj_container_title(cls, wartosc):
        poszukiwania = [wartosc]
        if wartosc.lower().startswith("the "):
            poszukiwania.append(wartosc[4:])

        for ciag in poszukiwania:
            # Tytuł zgodny po pominięciu wielkości liter i diakrytyków
            # („Vedelem Tudomany" ↔ „Védelem Tudomány", FD#460). Sprawdzane
            # PRZED trygramami: różnica w akcentach potrafi zbić podobieństwo
            # trygramowe poniżej progu, a podobne-lecz-inne tytuły nad próg.
            zgodne = zrodla_po_tytule_bez_diakrytykow(ciag)
            if zgodne is not None:
                zgodne = list(zgodne[:6])
            if zgodne:
                rekordy, zduplikowane = cls._scal_duplikaty_zrodel(
                    zgodne, "nazwa", cls._nazwa_bez_diakrytykow
                )
                return WynikPorownania(
                    StatusPorownania.LUZNE,
                    "tytuł zgodny po pominięciu wielkości liter "
                    "i znaków diakrytycznych",
                    rekordy=rekordy,
                    zduplikowane_zrodla=zduplikowane,
                )

            tgrm = perform_trigram_search(
                Zrodlo.objects.exclude(nazwa="").exclude(nazwa=None),
                normalized_db_zrodlo_nazwa,
                normalize_zrodlo_nazwa_for_db_lookup(ciag),
            )
            if tgrm:
                rekordy, zduplikowane = cls._scal_duplikaty_zrodel(
                    tgrm, "nazwa", normalize_zrodlo_nazwa_for_db_lookup
                )
                return WynikPorownania(
                    StatusPorownania.LUZNE,
                    "luźne porównanie tytułu wg funkcji podobieństwa trygramów",
                    rekordy=rekordy,
                    zduplikowane_zrodla=zduplikowane,
                )

        return BRAK_DOPASOWANIA

    @classmethod
    def porownaj_zrodlo(cls, tytul, issn=None, e_issn=None):
        """Dopasuj źródło: najpierw po ISSN/e-ISSN, tytuł tylko jako fallback.

        ISSN jednoznacznie identyfikuje czasopismo, a tytuły bywają mylące
        (np. „Applied Sciences" vs „Applied Sciences-Basel", FD#451) —
        trygramowe dopasowanie tytułu wybierało wtedy złe źródło, a za nim
        złą punktację.
        """
        zrodlo = _try_match_zrodlo_by_issn(issn, e_issn)
        if zrodlo is not None:
            return WynikPorownania(
                StatusPorownania.DOKLADNE,
                "dokładne dopasowanie po ISSN lub e-ISSN",
                rekordy=[zrodlo],
            )
        if not tytul:
            return BRAK_DOPASOWANIA
        return cls.porownaj_container_title(tytul)

    @classmethod
    def porownaj_publisher(cls, wartosc):
        wartosc = normalize_publisher(wartosc)
        if wartosc is None:
            return NIEPRAWIDLOWY_FORMAT_DANYCH

        wartosci = [
            wartosc,
        ]
        if wartosc.find("/") > -1:
            a, b = wartosc.split("/", 1)
            wartosci.append(a)
            wartosci.append(b)

        mozliwe_wartosci = set()

        for wartosc in wartosci:
            ret = matchuj_wydawce(wartosc, similarity=0.65)

            if ret is None:
                t = Wydawca.objects.filter(nazwa__istartswith=wartosc)
                if t.count() == 1:
                    # Instancja, nie QuerySet: ``rekord_po_stronie_bpp`` musi
                    # zwrócić obiekt z ``.pk``, a set ma deduplikować tego
                    # samego wydawcę trafionego z kilku wariantów nazwy "A/B"
                    # (Rollbar #5355).
                    mozliwe_wartosci.add(t.get())
                continue

            return WynikPorownania(
                StatusPorownania.LUZNE,
                "luźne dopasowanie po nazwie",
                rekordy=[
                    ret,
                ],
            )

        if mozliwe_wartosci:
            if len(mozliwe_wartosci) == 1:
                return WynikPorownania(
                    StatusPorownania.LUZNE,
                    "luźne dopasowanie po początku nazwy",
                    rekordy=list(mozliwe_wartosci),
                )

            return WynikPorownania(
                StatusPorownania.WYMAGA_INGERENCJI,
                "ekstremalnie luźne dopasowanie po początku nazwy, pasuje do kilku wydawców",
                rekordy=list(mozliwe_wartosci),
            )

        if ret is None:
            return BRAK_DOPASOWANIA

    @classmethod
    def porownaj_title(cls, wartosc):
        ret = Rekord.objects.filter(tytul_oryginalny__istartswith=wartosc)
        if not ret.exists():
            last_chance = perform_trigram_search(
                Rekord.objects.all(), normalized_db_title, wartosc.lower().strip()
            )
            if last_chance:
                return WynikPorownania(
                    StatusPorownania.LUZNE,
                    "luźne porównanie tytułu wg funkcji podobieństwa trygramów",
                    rekordy=last_chance,
                )

            return BRAK_DOPASOWANIA

        count = ret.count()

        if count == 1:
            return WynikPorownania(
                StatusPorownania.LUZNE,
                "znaleziono 1 pracę z tytułem zaczynającym się podobnie",
                rekordy=list(ret),
            )

        w = "rekordów"
        if count <= 4:
            w = "rekordy"
        return WynikPorownania(
            StatusPorownania.WYMAGA_INGERENCJI,
            f"znaleziono {count} {w} z tytułem zaczynającym się podobnie",
            rekordy=list(ret),
        )

    @classmethod
    def porownaj_type(cls, wartosc):
        if wartosc not in Crossref_Mapper.CHARAKTER_CROSSREF.labels:
            return WynikPorownania(
                StatusPorownania.BLAD,
                f'w systemie BPP nie zdefiniowano wartosci dla typu charakteru crossref "{wartosc}",'
                f" prosimy o zgłoszenie tej sytuacji autorowi programu. ",
            )

        charakter_crossref = getattr(
            Crossref_Mapper.CHARAKTER_CROSSREF,
            wartosc.upper().replace("-", "_"),
        )
        c = Crossref_Mapper.objects.get_or_create(
            charakter_crossref=charakter_crossref,
            defaults={
                "jest_wydawnictwem_zwartym": (
                    Crossref_Mapper.default_jest_wydawnictwem_zwartym(
                        charakter_crossref
                    )
                ),
            },
        )[0]

        if c.charakter_formalny_bpp_id is not None:
            return WynikPorownania(
                StatusPorownania.DOKLADNE,
                "określony charakter formalny",
                rekordy=[c.charakter_formalny_bpp],
            )

        return WynikPorownania(
            StatusPorownania.BLAD,
            f'w systemie BPP nie zdefiniowano wartosci dla typu charakteru formalnego "{wartosc}",'
            f" wejdz w Dane Systemowe -> Crossref Mapper i wybierz typ charakteru formalnego "
            f"dla {wartosc} . ",
        )

    @classmethod
    def porownaj_license(cls, wartosc):
        if wartosc.get("URL"):
            url = wartosc.get("URL", "")
            try:
                skrot = "CC-" + (
                    url.split("creativecommons.org/licenses/")[1].split("/")[0].upper()
                )
            except (IndexError, TypeError, ValueError):
                return WynikPorownania(
                    StatusPorownania.BLAD,
                    f"system BPP nie umie dopasować rodzaju licencji dla {url}, proszę zgłosić"
                    f" ten fakt do autora oprogramowania. ",
                )
            try:
                licencja = Licencja_OpenAccess.objects.get(skrot=skrot)
            except Licencja_OpenAccess.DoesNotExist:
                return WynikPorownania(
                    StatusPorownania.BLAD,
                    f"w systemie BPP nie znaleziono licencji ze skrótem {skrot}, proszę o dopisanie",
                )

            return WynikPorownania(
                StatusPorownania.DOKLADNE,
                "okreslony rodzaj licencji",
                rekordy=[licencja],
            )

        # Wpis licencji bez pola ``URL`` (CrossRef czasem podaje samą datę
        # startu / delay-in-days) — wcześniej funkcja zwracała tu w sposób
        # ukryty ``None``, co na ścieżce prefill kończyło się ``AttributeError``
        # przy ``....rekord_po_stronie_bpp`` i HTTP 500 (FD#323). Zwracamy
        # poprawny obiekt WynikPorownania sygnalizujący brak dopasowania.
        return WynikPorownania(
            StatusPorownania.BLAD,
            "wpis licencji w danych CrossRef nie zawiera adresu URL — "
            "BPP nie jest w stanie rozpoznać rodzaju licencji",
        )

    @classmethod
    def porownaj_language(cls, wartosc):
        jezyk = Jezyk.dla_kodu(wartosc)
        if jezyk is not None:
            # Ukryty język też jest dopasowaniem: formularz nowego rekordu go
            # dopuszcza, a skutek zapisu zależy od ustawienia uczelni (FD#513).
            opis = "określony jezyk"
            if not jezyk.widoczny:
                opis = f"język „{jezyk.nazwa}” — ukryty na listach wyboru"
            return WynikPorownania(StatusPorownania.DOKLADNE, opis, rekordy=[jezyk])
        return WynikPorownania(
            StatusPorownania.BLAD,
            f'w systemie BPP żaden język nie ma kodu "{wartosc}" — wejdź '
            f"w Dane systemowe → Języki i wpisz ten kod w polu „Kod języka wg "
            f"BCP 47” (albo „Skrót nazwy języka wg API CrossRef”) właściwego "
            f"języka. ",
        )

    @classmethod
    def utworz_dane_porownania(cls, json_data):
        dane_porownania = []

        def porownaj_jeden_parametr(atrybut, wartosc_z_crossref, atrybut_label=None):
            rezultat = Komparator.porownaj(atrybut, wartosc_z_crossref)

            if "ORCID" in wartosc_z_crossref:
                wartosc_z_crossref["ORCID"] = normalize_orcid(
                    wartosc_z_crossref["ORCID"]
                )
            dane_porownania.append(
                {
                    "atrybut": atrybut_label or atrybut,
                    "orig_atrybut": atrybut,
                    "wartosc_z_crossref_print": json_format_with_wrap(
                        wartosc_z_crossref
                    ),
                    "wartosc_z_crossref": wartosc_z_crossref,
                    "rezultat": rezultat,
                }
            )

        for atrybut in cls.atrybuty.do_zmatchowania:
            wartosc_z_crossref = json_data.get(atrybut)

            if wartosc_z_crossref is None or not wartosc_z_crossref:
                continue

            if isinstance(wartosc_z_crossref, (list, tuple)):
                if len(wartosc_z_crossref) == 0:
                    continue

                if len(wartosc_z_crossref) > 1:
                    for no, elem in enumerate(wartosc_z_crossref):
                        porownaj_jeden_parametr(
                            atrybut, elem, atrybut_label=f"{atrybut}.{no}"
                        )
                else:
                    porownaj_jeden_parametr(
                        atrybut,
                        wartosc_z_crossref[0],
                    )
            else:
                porownaj_jeden_parametr(atrybut, wartosc_z_crossref)

        return dane_porownania

    @classmethod
    def _dane(cls, json_data, atrybuty, key_in_atrybuty=True):
        return [
            (key, {"original": item, "print": json_format_with_wrap(item)})
            for key, item in sorted(json_data.items())
            if (key in atrybuty) == key_in_atrybuty
        ]

    @classmethod
    def dane_do_skopiowania(cls, json_data):
        return cls._dane(json_data, Komparator.atrybuty.do_skopiowania)

    @classmethod
    def dane_ignorowane(cls, json_data):
        return cls._dane(json_data, Komparator.atrybuty.ignorowane)

    @classmethod
    def dane_obce(cls, json_data):
        return cls._dane(
            json_data, Komparator.atrybuty.wszystkie, key_in_atrybuty=False
        )

    @classmethod
    def czy_rekord_ma_odpowiednik_w_bpp(cls, dane_porownania_dict):
        if dane_porownania_dict is None or not dane_porownania_dict:
            return

        for atrybut in Komparator.atrybuty.do_porownania_rekordu:
            wynik_porownania = dane_porownania_dict.get(atrybut)

            if wynik_porownania is None:
                continue

            if (
                wynik_porownania.get("rezultat")
                and wynik_porownania.get("rezultat").rekord_po_stronie_bpp
            ):
                return wynik_porownania.get("rezultat").rekord_po_stronie_bpp
