"""Author-related autocomplete views."""

import json
import logging
from collections import OrderedDict
from datetime import timedelta

from braces.views import GroupRequiredMixin
from dal import autocomplete
from dal_select2_queryset_sequence.views import Select2QuerySetSequenceView
from django import http
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext
from queryset_sequence import QuerySetSequence

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.jezyk_polski import warianty_zapisanego_nazwiska
from bpp.models import Autor_Dyscyplina
from bpp.models.autor import Autor, Autor_Jednostka, nazwisko_i_imiona_z_tekstu
from bpp.models.patent import Patent, Patent_Autor
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle, Wydawnictwo_Ciagle_Autor
from bpp.models.wydawnictwo_zwarte import Wydawnictwo_Zwarte, Wydawnictwo_Zwarte_Autor
from bpp.permissions import (
    moze_korzystac_z_podpowiedzi_zgloszen,
)
from bpp.util.orm import build_fulltext_search_query
from bpp.util.ukryte_statusy import widoczni_autorzy, wyklucz_ukryte_statusy
from pbn_api.models import OsobaZInstytucji

from .base import autocomplete_create_error, naruszony_unikat
from .mixins import SanitizedAutocompleteMixin

logger = logging.getLogger(__name__)

#: Unikat sluga autora — jedyny ``IntegrityError``, który „utwórz autora”
#: traktuje jako równoległe utworzenie tej samej osoby.
NAZWA_UNIKATU_SLUGA_AUTORA = "bpp_autor_slug_key"

#: Opis wpisu w dzienniku zmian; po nim rozpoznajemy autorów dodanych z listy.
OPIS_UTWORZENIA_Z_AUTOCOMPLETE = "Utworzono z formularza autocomplete"

#: Drugie „utwórz” tej samej osoby przez tego samego użytkownika w tym czasie
#: to podwójne kliknięcie. Krótko, bo dwie osoby o tym samym nazwisku są
#: dopuszczalne i celowe dodanie drugiej ma działać.
OKNO_PODWOJNEGO_KLIKNIECIA = timedelta(seconds=5)


def _to_kolizja_sluga_autora(exc):
    return naruszony_unikat(exc) == NAZWA_UNIKATU_SLUGA_AUTORA


class AutorAutocompleteBase(
    SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    """Base autocomplete for authors with PBN indicators."""

    # Kolejność grup na liście. Jednostka obca (``skupia_pracownikow=False``)
    # nie czyni nikogo pracownikiem uczelni — trafiają do niej autorzy spoza
    # uczelni dodawani importem i ręcznie.
    GROUP_NASZA_UCZELNIA = 1
    GROUP_FEDERACJA = 2
    GROUP_HISTORYCZNIE = 3
    GROUP_ZEWNETRZNI = 4

    GROUP_LABELS = {
        GROUP_NASZA_UCZELNIA: "✅ Autorzy z naszej uczelni",
        GROUP_FEDERACJA: "🤝 Autorzy z innych uczelni federacji",
        GROUP_HISTORYCZNIE: "🏛️ Autorzy powiązani historycznie z naszą uczelnią",
        GROUP_ZEWNETRZNI: "🌐 Autorzy spoza uczelni",
    }

    def _szukaj(self):
        """Autorzy pasujący do ``q`` — bez rankingu.

        ``Autor.objects.fulltext_filter`` dokłada ranking (liczbę autorstw
        z ``GROUP BY`` po ``bpp_wydawnictwo_ciagle_autor``), który przy
        ustalonej uczelni i tak przykrywa ``order_by`` po grupie i nazwisku.
        Liczenie go było większością czasu zapytania, więc gdy sortujemy po
        grupie, filtrujemy tym samym ``SearchQuery``, ale bez rankingu.
        """
        if not self.q:
            return Autor.objects.all()
        search_query = build_fulltext_search_query(
            self.q, Autor.objects.fts_enable_websearch_on_minus_or_quote
        )
        if search_query is None:
            return Autor.objects.none()
        return Autor.objects.filter(**{Autor.objects.fts_field: search_query})

    def _ma_jednostke_w_uczelni(self, uczelnia, tylko_pracownicze=False):
        """Warunek „autor ma (lub miał) ``Autor_Jednostka`` w ``uczelnia``”.

        Przy wpisanym ``q`` to podzapytanie skalarne z ``LIMIT 1``, liczone
        tylko dla znalezionych autorów — po indeksie ``(autor_id, …)``.
        ``EXISTS`` PostgreSQL zamienia na „hashed SubPlan”, czyli przy każdym
        zapytaniu czyta CAŁĄ tabelę ``bpp_autor_jednostka`` i haszuje ją
        (ok. 10 ms na kopii UMLub, niezależnie od liczby trafień); podzapytania
        skalarnego haszować nie umie. Bez ``q`` (lista wszystkich autorów)
        odwrotnie: jeden przebieg po tabeli jest tańszy niż sprawdzanie
        każdego z kilkudziesięciu tysięcy autorów osobno, więc ``EXISTS``.
        """
        from django.db.models import Exists, OuterRef, Subquery
        from django.db.models.lookups import IsNull

        jednostki = Autor_Jednostka.objects.filter(
            autor=OuterRef("pk"), jednostka__uczelnia=uczelnia
        )
        if tylko_pracownicze:
            # Wpis w jednostce obcej uczelni to nie zatrudnienie.
            jednostki = jednostki.filter(jednostka__skupia_pracownikow=True)
        if not self.q:
            return Exists(jednostki)
        return IsNull(Subquery(jednostki.values("pk")[:1]), False)

    def _tylko_zwiazani_z_uczelnia(self, qs, uczelnia):
        """Zawężenie jak ``AutorQuerySet.kiedykolwiek_zwiazani``, bez JOIN-a.

        ``kiedykolwiek_zwiazani`` łączy autora z ``bpp_autor_jednostka`` przez
        ``OR`` i usuwa duplikaty ``DISTINCT``-em — na kopii UMLub to setki ms.
        Tu ten sam warunek idzie przez ``_ma_jednostke_w_uczelni``, więc
        duplikatów nie ma. ``uczelnia=None`` → pusto (fail-closed), jak tam.
        """
        from django.db.models import Q

        if uczelnia is None:
            return qs.none()
        return qs.filter(
            Q(aktualna_jednostka__uczelnia=uczelnia)
            | Q(self._ma_jednostke_w_uczelni(uczelnia))
        )

    def get_queryset(self):
        from django.db.models import (
            Case,
            Exists,
            IntegerField,
            OuterRef,
            Value,
            When,
        )

        uczelnia = getattr(getattr(self, "request", None), "_uczelnia", None)

        if uczelnia:
            qs = self._szukaj()
        elif self.q:
            qs = Autor.objects.fulltext_filter(self.q)
        else:
            qs = Autor.objects.all()

        # Multi-hosted (Track 7a): wskaźnik "✅ jest w PBN naszej instytucji"
        # ma odzwierciedlać instytucję PBN OGLĄDAJĄCEJ uczelni
        # (``uczelnia.pbn_uid``), nie dowolnej. ``OsobaZInstytucji`` to lustro
        # per-instytucja (institutionId == uczelnia.pbn_uid), więc zawężamy
        # subquery. Brak uczelni / brak pbn_uid → subquery globalne (dawne
        # zachowanie, single-install / uczelnia bez konfiguracji PBN).
        osoba_z_instytucji_qs = OsobaZInstytucji.objects.filter(
            personId_id=OuterRef("pbn_uid_id")
        )
        if uczelnia is not None and uczelnia.pbn_uid_id is not None:
            osoba_z_instytucji_qs = osoba_z_instytucji_qs.filter(
                institutionId_id=uczelnia.pbn_uid_id
            )

        qs = qs.select_related("tytul", "pbn_uid").annotate(
            ma_osobe_z_instytucji=Exists(osoba_z_instytucji_qs)
        )

        if uczelnia:
            qs = qs.annotate(
                grupa_uczelnia=Case(
                    When(
                        aktualna_jednostka__uczelnia=uczelnia,
                        aktualna_jednostka__skupia_pracownikow=True,
                        then=Value(self.GROUP_NASZA_UCZELNIA),
                    ),
                    # Serwer z kilkoma uczelniami: pracownik innej z nich.
                    When(
                        aktualna_jednostka__uczelnia__isnull=False,
                        aktualna_jednostka__skupia_pracownikow=True,
                        then=Value(self.GROUP_FEDERACJA),
                    ),
                    When(
                        self._ma_jednostke_w_uczelni(uczelnia, tylko_pracownicze=True),
                        then=Value(self.GROUP_HISTORYCZNIE),
                    ),
                    default=Value(self.GROUP_ZEWNETRZNI),
                    output_field=IntegerField(),
                ),
                # ``pk`` na końcu: autorzy o tym samym nazwisku i imionach
                # mają stałą kolejność, więc strony Select2 się nie nakładają.
            ).order_by("grupa_uczelnia", "nazwisko", "imiona", "pk")

        return qs

    def get_results(self, context):
        """Group authors into optgroups by their relation to the current uczelnia."""
        uczelnia = getattr(getattr(self, "request", None), "_uczelnia", None)
        if uczelnia is None:
            return super().get_results(context)

        groups = OrderedDict((grp_no, []) for grp_no in self.GROUP_LABELS)
        for result in context["object_list"]:
            grp_no = getattr(result, "grupa_uczelnia", self.GROUP_ZEWNETRZNI)
            groups.setdefault(grp_no, []).append(result)

        # Select2 dociąga kolejne strony przy przewijaniu i dokleja je pod
        # poprzednie. Grupa zaczęta na poprzedniej stronie nie może dostać
        # nagłówka drugi raz — jej pozycje idą bez nagłówka, zaraz pod nią.
        poprzednia = self._grupa_konca_poprzedniej_strony(context)

        output = []
        for grp_no, items in groups.items():
            if not items:
                continue
            dzieci = [
                {
                    "id": self.get_result_value(r),
                    "text": self.get_result_label(r),
                    "selected_text": self.get_selected_result_label(r),
                }
                for r in items
            ]
            if grp_no == poprzednia:
                output.extend(dzieci)
                continue
            output.append(
                {
                    "id": None,
                    "text": self.GROUP_LABELS.get(grp_no, ""),
                    "children": dzieci,
                }
            )
        return output

    def _grupa_konca_poprzedniej_strony(self, context):
        """Grupa ostatniego autora poprzedniej strony wyników (``None`` na
        pierwszej stronie)."""
        page_obj = context.get("page_obj")
        if page_obj is None or page_obj.number <= 1:
            return None
        poprzedni = page_obj.paginator.object_list[page_obj.start_index() - 2]
        return getattr(poprzedni, "grupa_uczelnia", self.GROUP_ZEWNETRZNI)

    def get_result_label(self, result):
        # Handle error objects or non-Autor instances
        if not isinstance(result, Autor):
            return str(result)

        parts = []

        # Add deletion status prefix if author is deleted in PBN
        if result.pbn_uid_id and hasattr(result, "pbn_uid") and result.pbn_uid:
            if result.pbn_uid.status == "DELETED":
                parts.append("[❌ USUNIĘTY]")

        # Add base author name
        parts.append(str(result))

        # Add PBN indicator if author has pbn_uid
        if result.pbn_uid_id:
            parts.append("📚 PBN")
            # Add MNISW indicator if person exists in OsobaZInstytucji
            if (
                hasattr(result, "ma_osobe_z_instytucji")
                and result.ma_osobe_z_instytucji
            ):
                parts.append("🏛️ MNISW")

        # Zwykły tekst: widżety tych podpowiedzi nie mają data-html, więc
        # select2 wstawia etykietę jako tekst (bez mark_safe).
        return " ".join(parts)


class AutorAutocomplete(GroupRequiredMixin, AutorAutocompleteBase):
    """Staff autocomplete for authors with create capability."""

    create_field = "nonzero"
    group_required = GR_WPROWADZANIE_DANYCH

    err = autocomplete_create_error(
        "Wpisz nazwisko, potem imiona. Wyrazy oddziel spacją. "
    )

    def create_object(self, text):
        try:
            nazwisko, imiona = nazwisko_i_imiona_z_tekstu(text)
        except ValueError:
            return self.err

        istniejacy = self._wlasnie_utworzony(nazwisko, imiona)
        if istniejacy is not None:
            return istniejacy

        try:
            # Autor i wpis w dzienniku zmian w jednej transakcji: równoległe
            # żądanie, które przegra na unikacie sluga (czeka na ten COMMIT),
            # widzi od razu oba i rozpozna po wpisie, kto dodał autora.
            with transaction.atomic():
                return self._utworz(text)
        except IntegrityError as e:
            if not _to_kolizja_sluga_autora(e):
                raise
            logger.info("Równoległe utworzenie autora %r: %s", text, e)

        # Slug zajęło równoległe żądanie (AutoSlugField wybrał go przed jego
        # COMMIT-em). To samo konto → podwójne kliknięcie, oddajemy tamtego
        # autora. Inne konto albo inna osoba o tym samym slugu → nie zgadujemy.
        istniejacy = self._wlasnie_utworzony(nazwisko, imiona)
        if istniejacy is not None:
            return istniejacy
        return http.JsonResponse(
            {
                "error": "Autor o takim nazwisku i imieniu został właśnie dodany "
                "przez kogoś innego. Wyszukaj ponownie i wybierz go z listy "
                "albo, jeśli to inna osoba, utwórz ją jeszcze raz."
            }
        )

    def _utworz(self, text):
        # Multi-hosted: nowy autor dziedziczy widoczność (``pokazuj``) z uczelni
        # Z REQUESTU (host), nie z pierwszej-z-brzegu.
        from bpp.models.uczelnia import Uczelnia

        uczelnia = Uczelnia.objects.get_for_request(getattr(self, "request", None))
        obj = Autor.objects.create_from_string(text, uczelnia=uczelnia)

        from django.contrib.admin.models import ADDITION, LogEntry
        from django.contrib.contenttypes.models import ContentType

        try:
            LogEntry.objects.create(
                user_id=self.request.user.pk,
                content_type_id=ContentType.objects.get_for_model(Autor).pk,
                object_id=str(obj.pk),
                object_repr=str(obj)[:200],
                action_flag=ADDITION,
                change_message=OPIS_UTWORZENIA_Z_AUTOCOMPLETE,
            )
        except (AttributeError, TypeError):
            pass  # wywołanie bez żądania/użytkownika — nie ma kogo zapisać

        return obj

    def _wlasnie_utworzony(self, nazwisko, imiona):
        """Autor o tym nazwisku i imionach, którego TEN użytkownik dodał z listy
        przed chwilą (``OKNO_PODWOJNEGO_KLIKNIECIA``) — albo ``None``."""
        from django.contrib.admin.models import ADDITION, LogEntry
        from django.contrib.contenttypes.models import ContentType

        user = getattr(getattr(self, "request", None), "user", None)
        if user is None:
            return None

        # ``list``: ``object_id`` jest tekstem, podzapytanie nie przejdzie typów.
        pks = list(
            LogEntry.objects.filter(
                user_id=user.pk,
                content_type_id=ContentType.objects.get_for_model(Autor).pk,
                action_flag=ADDITION,
                change_message=OPIS_UTWORZENIA_Z_AUTOCOMPLETE,
                action_time__gte=timezone.now() - OKNO_PODWOJNEGO_KLIKNIECIA,
            ).values_list("object_id", flat=True)
        )
        return (
            Autor.objects.filter(pk__in=pks, nazwisko=nazwisko, imiona=imiona)
            .order_by("-pk")
            .first()
        )


class PublicAutorAutocomplete(AutorAutocompleteBase):
    """Public autocomplete for authors (no create, no PBN/MNISW markers).

    Pokazuje WYŁĄCZNIE autorów związanych z uczelnią oglądającego — obecnie lub
    historycznie (zakres ``AutorQuerySet.kiedykolwiek_zwiazani``). Autorzy
    zewnętrzni (nigdy nie afiliowani) odpadają — także w single-install
    (świadome zawężenie: zakres semantyczny, nie izolacja). Brak ustalonej
    uczelni → pusto (fail-closed). W odróżnieniu od staffowego
    ``AutorAutocomplete`` lista jest PŁASKA (bez optgroup): grupowanie z
    ``AutorAutocompleteBase`` powielało nagłówek „✅ Autorzy z naszej uczelni"
    w każdej stronie odpowiedzi Select2 → przy przewijaniu nagłówek dublował
    się. Skoro picker pokazuje już tylko autorów z uczelni, grupy są zbędne.
    """

    def get_queryset(self):
        from bpp.models import Uczelnia

        request = getattr(self, "request", None)
        uczelnia = Uczelnia.objects.get_for_request(request) if request else None
        return self._tylko_zwiazani_z_uczelnia(super().get_queryset(), uczelnia)

    def get_results(self, context):
        """Płaska lista wyników — bez optgroupów (kontrakt: brak duplikacji)."""
        return autocomplete.Select2QuerySetView.get_results(self, context)

    def get_result_label(self, result):
        """Return clean author name without PBN/MNISW markers."""
        return str(result)


class WyszukiwarkaAutorAutocomplete(PublicAutorAutocomplete):
    """Picker autora w publicznej wyszukiwarce (pole „Nazwisko i imię”).

    Jak ``PublicAutorAutocomplete``, ale pomija autorów z
    ``pokazuj_w_wyszukiwaniu=False`` (FD#561); redakcja widzi wszystkich.
    Raporty i formularz zgłaszania publikacji celowo zostają przy
    ``PublicAutorAutocomplete`` — ukryty autor musi móc wybrać sam siebie.
    """

    def get_queryset(self):
        return widoczni_autorzy(
            super().get_queryset(),
            getattr(self, "request", None),
            lookup="pokazuj_w_wyszukiwaniu",
        )


class AutorAktualnieZatrudnionyNaUczelni(AutorAutocomplete):
    """Autocomplete autorów AKTUALNIE zatrudnionych w oglądającej uczelni.

    Zawęża WYŁĄCZNIE po ``aktualna_jednostka__uczelnia`` == uczelnia z requestu —
    i tylko tyle. Bez grup „naszej/historycznie/zewnętrzni", bez autorów spoza
    uczelni, bez historycznie związanych. Lista jest płaska (override
    ``get_results``), więc nagłówki optgroup nie powielają się przy przewijaniu
    Select2. Admin prac doktorskich/habilitacyjnych NIE używa go od FD#445 —
    autor/promotor bywa z obcej jednostki albo jest byłym pracownikiem, więc
    tam działa pełny ``autor-autocomplete`` (``AutorAutocomplete``).

    Dziedziczy po ``AutorAutocomplete`` dla kontroli dostępu (``group_required``)
    i możliwości tworzenia nowego autora — ale całkowicie nadpisuje wybór i
    prezentację wyników.
    """

    def get_queryset(self):
        if self.q:
            qs = Autor.objects.fulltext_filter(self.q)
        else:
            qs = Autor.objects.all()

        from bpp.models import Uczelnia

        request = getattr(self, "request", None)
        uczelnia = Uczelnia.objects.get_for_request(request) if request else None

        return (
            qs.aktualnie_zatrudnieni(uczelnia)
            .select_related("tytul", "pbn_uid")
            .order_by("nazwisko", "imiona")
        )

    def get_results(self, context):
        """Płaska lista wyników — bez optgroupów."""
        return autocomplete.Select2QuerySetView.get_results(self, context)


class ImportAutorAutocomplete(GroupRequiredMixin, AutorAutocompleteBase):
    """Autocomplete autorów dla ekranu dopasowania w imporcie pracowników.

    Zakres: autorzy KIEDYKOLWIEK związani z oglądającą uczelnią — obecnie LUB
    historycznie (``AutorQuerySet.kiedykolwiek_zwiazani``: dowolne
    ``Autor_Jednostka`` do jednostki tej uczelni, aktualne LUB zakończone).
    W odróżnieniu od ``autor-z-uczelni-autocomplete``
    (``AutorAktualnieZatrudnionyNaUczelni`` — tylko AKTUALNIE zatrudnieni)
    pokazuje też osoby BEZ bieżącego etatu, bo wiersze „brak dopasowania" w
    imporcie to typowo osoby obecne w BPP, ale bez aktualnego zatrudnienia
    (rekordy z PBN, jednostka obca, dopiero zatrudniani). Bez nich operator
    musiałby tworzyć duplikaty.

    ``create_field = None`` — picker NIE oferuje opcji „Utwórz «…»". Tworzenie
    ``bpp.Autor`` z autocomplete łamałoby inwariant dry-run importu (obiekt
    powstałby natychmiast, poza mechanizmem integracji). Brakujących autorów
    tworzy się osobnym, jawnym krokiem.

    Uczelnia rozstrzygana przez ``get_for_request`` (jak
    ``PublicAutorAutocomplete``) — host→Site→Uczelnia, z fallbackiem do jedynej
    uczelni w systemie. Brak ustalonej uczelni → pusto (fail-closed).
    """

    create_field = None
    group_required = GR_WPROWADZANIE_DANYCH

    def get_queryset(self):
        from bpp.models import Uczelnia

        request = getattr(self, "request", None)
        uczelnia = Uczelnia.objects.get_for_request(request) if request else None
        return self._tylko_zwiazani_z_uczelnia(super().get_queryset(), uczelnia)

    def get_results(self, context):
        """Płaska lista wyników — bez optgroupów (jak PublicAutorAutocomplete)."""
        return autocomplete.Select2QuerySetView.get_results(self, context)

    def get_result_label(self, result):
        """Czytelna etykieta: nazwisko, imię (tytuł) + jednostka, bez markerów
        PBN/MNISW."""
        if not isinstance(result, Autor):
            return str(result)
        label = str(result)
        jednostka = result.aktualna_jednostka
        if jednostka is not None:
            label = f"{label} — {jednostka.nazwa}"
        return label


class ZapisanyJakoAutocomplete(
    GroupRequiredMixin, SanitizedAutocompleteMixin, autocomplete.Select2ListView
):
    """Autocomplete for 'zapisany jako' field - author name variants.

    Używany wyłącznie w formularzach autorów rekordu w adminie, więc dostępny
    tylko dla grupy „wprowadzanie danych” (i superużytkownika) — warianty
    obejmują poprzednie nazwiska autora.
    """

    group_required = GR_WPROWADZANIE_DANYCH

    def get(self, request, *args, **kwargs):
        # Celem spatchowania tej funkcji jest zmiana tekstu 'Create "%s"'
        # na po prostu '%s'. Poza tym jest to kalka z autocomplete.Select2ListView
        results = self.get_list()
        create_option = []
        if self.q:
            results = [x for x in results if self.q.lower() in x.lower()]
            if hasattr(self, "create"):
                create_option = [{"id": self.q, "text": self.q, "create_id": True}]
        return http.HttpResponse(
            json.dumps(
                {"results": [dict(id=x, text=x) for x in results] + create_option}
            ),
            content_type="application/json",
        )

    def post(self, request):
        # Hotfix dla django-autocomplete-light w wersji 3.3.0-rc5, pull
        # request dla problemu zgłoszony tutaj:
        # https://github.com/yourlabs/django-autocomplete-light/issues/977
        if not hasattr(self, "create"):
            raise ImproperlyConfigured('Missing "create()"')

        text = request.POST.get("text", None)

        if text is None:
            return http.HttpResponseBadRequest()

        text = self.create(text)

        if text is None:
            return http.HttpResponseBadRequest()

        return http.JsonResponse(
            {
                "id": text,
                "text": text,
            }
        )

    def create(self, text):
        return text

    def get_list(self):
        autor = self.forwarded.get("autor", None)

        if autor is None:
            return ["(... może najpierw wybierz autora)"]

        try:
            autor_id = int(autor)
            a = Autor.objects.get(pk=autor_id)
        except (KeyError, ValueError):
            return [
                'Błąd. Wpisz poprawne dane w pole "Autor".',
            ]
        except Autor.DoesNotExist:
            return [
                'Błąd. Wpisz poprawne dane w pole "Autor".',
            ]
        return list(
            set(
                list(
                    warianty_zapisanego_nazwiska(
                        a.imiona, a.nazwisko, a.poprzednie_nazwiska
                    )
                )
            )
        )


class PodrzednaPublikacjaHabilitacyjnaAutocomplete(
    SanitizedAutocompleteMixin, Select2QuerySetSequenceView
):
    """Autocomplete for subordinate publications in habilitation proceedings."""

    def get_queryset(self):
        wydawnictwa_zwarte = Wydawnictwo_Zwarte.objects.all()
        wydawnictwa_ciagle = Wydawnictwo_Ciagle.objects.all()
        patenty = Patent.objects.all()

        qs = QuerySetSequence(wydawnictwa_ciagle, wydawnictwa_zwarte, patenty)

        autor_id = self.forwarded.get("autor", None)
        if autor_id is None:
            return qs.none()

        request = getattr(self, "request", None)
        try:
            autor = widoczni_autorzy(
                Autor.objects.all(), request, lookup="pokazuj_w_wyszukiwaniu"
            ).get(pk=int(autor_id))
        except (TypeError, ValueError, Autor.DoesNotExist):
            return qs.none()

        # Rekordy o statusach ukrytych w kanale "podglad" — tylko dla
        # redaktorów (spójnie ze stroną rekordu).
        wydawnictwa_zwarte = wyklucz_ukryte_statusy(
            Wydawnictwo_Zwarte.objects.filter(
                pk__in=Wydawnictwo_Zwarte_Autor.objects.filter(autor=autor).values(
                    "rekord"
                )
            ),
            request,
        )
        wydawnictwa_ciagle = wyklucz_ukryte_statusy(
            Wydawnictwo_Ciagle.objects.filter(
                pk__in=Wydawnictwo_Ciagle_Autor.objects.filter(autor=autor).values(
                    "rekord"
                )
            ),
            request,
        )

        patenty = wyklucz_ukryte_statusy(
            Patent.objects.filter(
                pk__in=Patent_Autor.objects.filter(autor=autor).values("rekord")
            ),
            request,
        )

        qs = QuerySetSequence(wydawnictwa_ciagle, wydawnictwa_zwarte, patenty)

        if self.q:
            qs = qs.filter(tytul_oryginalny__icontains=self.q)

        qs = self.mixup_querysets(qs)

        return qs


class Dyscyplina_Naukowa_PrzypisanieAutocomplete(
    SanitizedAutocompleteMixin, autocomplete.Select2ListView
):
    """Autocomplete for discipline assignment based on author and year.

    Używany w adminie i importerze (redaktorzy) oraz w publicznym formularzu
    zgłaszania publikacji. Poza redaktorami dostęp ma tylko ten, komu
    uczelnia udostępnia formularz zgłaszania (ta sama reguła, co
    ``Zgloszenie_PublikacjiWizard``), i tylko dla autorów z ``pokazuj_w_wyszukiwaniu=True``.
    """

    def _dostep_dozwolony(self, request):
        return moze_korzystac_z_podpowiedzi_zgloszen(request)

    def dispatch(self, request, *args, **kwargs):
        if not self._dostep_dozwolony(request):
            return http.HttpResponseForbidden()
        return super().dispatch(request, *args, **kwargs)

    def results(self, results):
        """Return data for the 'results' key of the response."""
        return [{"id": _id, "text": value} for _id, value in results]

    def autocomplete_results(self, results):
        return [(x, y) for x, y in results if self.q.lower() in y.lower()]

    def _validate_autor(self, autor):
        """Validate and convert autor parameter."""
        # FD#620: importer publikacji przekazuje ID autora jako liczbę JSON
        # (jQuery ``.data()`` zamienia atrybut ``data-autor-pk`` na Number),
        # widżety DAL — jako napis. Oba warianty są poprawne.
        if isinstance(autor, int) and not isinstance(autor, bool):
            return autor, None
        if autor is None or not isinstance(autor, str) or not autor.strip():
            return None, gettext("Podaj autora")

        try:
            return int(autor), None
        except (TypeError, ValueError):
            return None, gettext("Nieprawidłowe ID autora")

    def _validate_rok(self, rok):
        """Validate and convert rok parameter."""
        if rok is None:
            return None, gettext("Podaj rok")

        try:
            rok_int = int(rok)
        except (TypeError, ValueError):
            return None, gettext("Nieprawidłowy rok")

        if rok_int < 0 or rok_int > 9999:
            return None, gettext("Nieprawidłowy rok")

        return rok_int, None

    def _get_disciplines_for_autor(self, autor, rok):
        """Get disciplines for the given autor and rok."""
        przypisania = widoczni_autorzy(
            Autor_Dyscyplina.objects.all(),
            getattr(self, "request", None),
            lookup="autor__pokazuj_w_wyszukiwaniu",
        )
        try:
            ad = przypisania.get(rok=rok, autor=autor)
        except Autor_Dyscyplina.DoesNotExist:
            return None, gettext("Brak przypisania dla roku %(rok)s") % {"rok": rok}

        res = set()
        for elem in ["dyscyplina_naukowa", "subdyscyplina_naukowa"]:
            disc_id = getattr(ad, f"{elem}_id")
            if disc_id is not None:
                # FD 669: w wersji angielskiej nazwa angielska (jeśli jest).
                res.add((disc_id, getattr(ad, elem).nazwa_wyswietlana))

        res = list(res)
        res.sort(key=lambda obj: obj[1])
        return res, None

    def _propozycja_gdy_brak_przypisania(self):
        """FD#620: gdy klient poprosił (``forward`` ``typowe``) i autor nie ma
        ŻADNEGO przypisania dyscypliny na dany rok — zwróć ``(rok,
        propozycja)``: dyscypliny autora z najbliższego wcześniejszego roku,
        a gdy nie miał ich nigdy — typowe dla uczelni. W każdym innym
        przypadku ``None`` (zachowanie jak dotąd)."""
        if not self.forwarded.get("typowe"):
            return None
        autor, error = self._validate_autor(self.forwarded.get("autor", None))
        if error:
            return None
        rok, error = self._validate_rok(self.forwarded.get("rok", None))
        if error:
            return None
        # Autor ukryty przed oglądającym (np. niezalogowanym w formularzu
        # zgłoszeń) albo w koszu — zachowanie jak dotąd, bez zdradzania jego
        # dyscyplin z innych lat ani tego, czy ma przypisanie na ten rok.
        if not widoczni_autorzy(
            Autor.objects.filter(pk=autor),
            getattr(self, "request", None),
            lookup="pokazuj_w_wyszukiwaniu",
        ).exists():
            return None
        # ``all_objects``: przypisanie z kosza też blokuje (unique rok+autor).
        if Autor_Dyscyplina.all_objects.filter(autor_id=autor, rok=rok).exists():
            return None

        from bpp.models import Uczelnia
        from bpp.util.typowe_dyscypliny import (
            MIEJSCE_IMPORTER,
            MIEJSCE_ZGLOSZENIE,
            dopisywanie_dyscyplin_dozwolone,
            propozycja_dla_autora_bez_przypisania,
        )

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        # Uczelnia z wyłączonym dopisywaniem dyscyplin w danym miejscu: bez
        # podpowiedzi — lista jak dla każdego autora („Brak przypisania dla
        # roku …”). ``miejsce`` przysyła klient; bez niego (stare klienty)
        # obowiązuje ustawienie formularza zgłoszeń, dostępnego publicznie.
        miejsce = (
            MIEJSCE_IMPORTER
            if self.forwarded.get("miejsce") == MIEJSCE_IMPORTER
            else MIEJSCE_ZGLOSZENIE
        )
        if not dopisywanie_dyscyplin_dozwolone(miejsce, uczelnia):
            return None
        return rok, propozycja_dla_autora_bez_przypisania(autor, rok, uczelnia)

    def get(self, request, *args, **kwargs):
        wynik = self._propozycja_gdy_brak_przypisania()
        if wynik is None:
            return super().get(request, *args, **kwargs)

        rok, propozycja = wynik
        dzieci = [
            {"id": d.pk, "text": d.nazwa_wyswietlana} for d in propozycja.dyscypliny
        ]
        if self.q:
            dzieci = [d for d in dzieci if self.q.lower() in d["text"].lower()]
        etykieta = gettext("Autor nie ma dyscypliny na rok %(rok)s — %(opis)s") % {
            "rok": rok,
            "opis": propozycja.opis_zrodla(),
        }
        return http.JsonResponse(
            {
                "results": [{"text": etykieta, "children": dzieci}],
                "brak_przypisania": {
                    "rok": rok,
                    "zrodlo": propozycja.zrodlo,
                    "rok_zrodla": propozycja.rok_zrodla,
                    "rok_od": propozycja.rok_od,
                    "rok_do": propozycja.rok_do,
                    "opis_zrodla": propozycja.opis_zrodla(),
                },
            }
        )

    def get_list(self):
        # Validate autor
        autor, error = self._validate_autor(self.forwarded.get("autor", None))
        if error:
            return [(None, error)]

        # Validate rok
        rok, error = self._validate_rok(self.forwarded.get("rok", None))
        if error:
            return [(None, error)]

        # Get disciplines
        disciplines, error = self._get_disciplines_for_autor(autor, rok)
        if error:
            return [(None, error)]

        return disciplines
