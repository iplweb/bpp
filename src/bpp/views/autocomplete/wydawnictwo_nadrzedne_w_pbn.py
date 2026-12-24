import functools
import itertools
import operator

from braces.views import GroupRequiredMixin
from dal import autocomplete
from django import http
from django.core.cache import cache
from django.db.models import Q

from bpp.const import (
    GR_WPROWADZANIE_DANYCH,
    PBN_LIMIT_CZASU_W_WIDOKU,
    PBN_PROBY_W_WIDOKU,
)
from bpp.models import Uczelnia
from bpp.util.isbn import warianty_isbn, wyglada_jak_isbn
from import_common.util import check_if_doi, strip_doi_urls
from pbn_api.client import PBNClient
from pbn_api.exceptions import WillNotExportError
from pbn_api.models import Publication
from pbn_api.validators import check_mongoId

from .mixins import SanitizedAutocompleteMixin


class Wydawnictwo_Nadrzedne_W_PBNAutocomplete(
    GroupRequiredMixin, SanitizedAutocompleteMixin, autocomplete.Select2QuerySetView
):
    # Dostęp tylko dla redakcji (grupa „wprowadzanie danych") i superuserów.
    # Niezalogowany → przekierowanie do logowania, zalogowany bez grupy → 403.
    group_required = GR_WPROWADZANIE_DANYCH
    raise_exception = True
    redirect_unauthenticated_users = True

    #: Uprawnienia, z których dowolne pozwala pobierać rekordy z PBN (POST).
    #: Widżet służy do ustawiania wydawnictwa nadrzędnego w rekordach
    #: ``Wydawnictwo_Zwarte`` (admin, importer publikacji).
    ADD_PERMISSIONS = (
        "bpp.add_wydawnictwo_zwarte",
        "bpp.change_wydawnictwo_zwarte",
        "pbn_api.add_publication",
    )

    #: Limit zapytań POST (pobrań z PBN) per użytkownik w oknie czasowym.
    POST_RATELIMIT_MAX = 30
    POST_RATELIMIT_WINDOW = 60  # sekundy

    # Ile rekordów maksymalnie ściągać z PBN?
    MAX_RECORDS_DOWNLOADED = 5

    MONGO_ID = "mongoId"
    ISBN = "ISBN"
    TITLE = "tytuł"
    DOI = "DOI"

    #: Rodzaje publikacji PBN, które mogą być wydawnictwem nadrzędnym. Pole
    #: ``type`` w API PBN jest skalarem, więc każdy rodzaj to osobne zapytanie —
    #: stąd kolejność od najczęstszego. Praca zbiorowa pod redakcją
    #: (``EDITED_BOOK``) jest typową „okładką" dla rozdziału; monografia
    #: autorska (``BOOK``) zdarza się rzadko.
    RODZAJE_NADRZEDNYCH = ("EDITED_BOOK", "BOOK")

    def qualify_query(self, txt):
        """Zwraca wartość klucza po którym wyszukiwać w PBN, ale i tym samym kwalifikuje
        wpisaną przez użytkownika wartość ze zmiennej txt jako ISBN, DOI lub tytuł"""

        if check_mongoId(txt):
            return self.MONGO_ID

        if check_if_doi(txt):
            return self.DOI

        if wyglada_jak_isbn(txt):
            return self.ISBN

        return self.TITLE

    def get_create_option(self, context, q):
        qual = self.qualify_query(q)

        create_option = [
            {
                "id": q,
                "text": f'Pobierz z PBN rekord(y) gdzie {qual} to "{q}"',
                "create_id": True,
            }
        ]
        return create_option

    def render_to_response(self, context):
        """Return a JSON response in Select2 format."""
        q = self.request.GET.get("q", None)

        create_option = []
        if not self.has_more(context):
            # Wyświetlaj opcję pobrania z PBN tylko pod koniec listy rekordów
            create_option = self.get_create_option(context, q)

        return http.JsonResponse(
            {
                "results": self.get_results(context) + create_option,
                "pagination": {"more": self.has_more(context)},
            }
        )

    def get(self, request, *args, **kwargs):
        """Return option list json response."""
        if self.q is None or not self.q or len(self.q) < 5:
            return http.JsonResponse(
                {"results": [{"id": "id", "text": "Wpisz przynajmniej 5 znaków..."}]},
                content_type="application/json",
            )

        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if not self.q or len(self.q) < 5:
            return [
                {
                    "id": self.q,
                    "text": "Wpisz przynajmniej 5 znaków...",
                    "create_id": False,
                }
            ]

        from pbn_api.models import Publication

        match self.qualify_query(self.q):
            case self.MONGO_ID:
                return Publication.objects.filter(pk=self.q)
            case self.ISBN:
                # ``Publication.pull_up_isbn`` zapisuje ISBN znormalizowany, więc
                # normalizujemy tylko stronę wpisaną przez użytkownika.
                # ``icontains``, a nie równość, bo w PBN trafiają się dopiski
                # („9788374307338 (druk)"); indeks GIN trigram na ``UPPER(isbn)``
                # z migracji 0028 to obsługuje.
                warunek = functools.reduce(
                    operator.or_,
                    (Q(isbn__icontains=wariant) for wariant in warianty_isbn(self.q)),
                    # Element neutralny dla OR — chroni przed pustą listą
                    # wariantów, gdyby ``qualify_query`` kiedyś się rozjechało
                    # z ``warianty_isbn``.
                    Q(pk__in=[]),
                )
                return Publication.objects.filter(warunek)
            case self.TITLE:
                return Publication.objects.filter(title__icontains=self.q)
            case self.DOI:
                doi = strip_doi_urls(self.q)
                return Publication.objects.filter(doi=doi)
            case _:
                raise NotImplementedError(self.q)

    def _get_pbn_search_results(self, client, query_type, text):
        """Wyszukaj w PBN. Zwraca leniwy iterator wyników (albo ``None``).

        Zapytania są łączone leniwie: kolejne odpala się dopiero wtedy, gdy
        poprzednie zostanie wyczerpane. Przy typowym trafieniu w pierwszy
        wariant nie wykonuje się ani jedno dodatkowe zapytanie sieciowe.
        """
        match query_type:
            case self.MONGO_ID:
                return client.search_publications(objectId=text)
            case self.ISBN:
                # Bez ``type``: filtr ``isbn`` w API PBN i tak trafia wyłącznie
                # w rekordy książkowe (``type="CHAPTER"`` + ISBN zwraca pustkę),
                # a każde zawężenie odcinałoby EDITED_BOOK.
                #
                # ISBN musi iść w formie kanonicznej — PBN indeksuje ISBN bez
                # separatorów, ale zapytania NIE normalizuje, więc wersja
                # z myślnikami nie znajduje niczego, nawet gdy PBN przechowuje
                # ISBN właśnie z myślnikami. Warianty ISBN-10/ISBN-13 podajemy
                # osobno, bo PBN ich nie przelicza.
                return itertools.chain.from_iterable(
                    client.search_publications(isbn=wariant)
                    for wariant in warianty_isbn(text)
                )
            case self.TITLE:
                return itertools.chain.from_iterable(
                    client.search_publications(title=text, type=rodzaj)
                    for rodzaj in self.RODZAJE_NADRZEDNYCH
                )
            case self.DOI:
                # Bez ``type`` — DOI i tak identyfikuje pojedynczą pracę.
                return client.search_publications(doi=strip_doi_urls(text))
            case _:
                return None

    def _process_search_results(self, client, lst):
        """Process search results and download new publications"""
        from pbn_integrator.utils import zapisz_mongodb

        no_records_found = 0
        pub = None

        for elem in lst:
            # Skip records that already exist in the database
            if Publication.objects.filter(pk=elem["mongoId"]).exists():
                continue

            # Found a record with PBN ID not in the database
            no_records_found += 1
            if no_records_found > self.MAX_RECORDS_DOWNLOADED:
                break

            pub = zapisz_mongodb(
                client.get_publication_by_id(elem["mongoId"]), Publication
            )

        return no_records_found, pub

    def _create_response_message(self, no_records_found, pub):
        """Create appropriate response message based on results"""
        if no_records_found == 0:
            return http.JsonResponse(
                {"id": "test", "text": "Nic (nowego) nie znaleziono w PBN."}
            )

        if no_records_found == 1:
            # Only one record found, return it as selected
            return http.JsonResponse({"id": pub.pk, "text": pub.title})

        byloby_wiecej = ""
        if no_records_found > self.MAX_RECORDS_DOWNLOADED:
            byloby_wiecej = "Potencjalnie jest ich więcej. "

        return http.JsonResponse(
            {
                "id": "test",
                "text": f"Pobrano {no_records_found} rekord/y/ów. {byloby_wiecej}Wpisz szukany tekst jeszcze raz",
            }
        )

    def has_add_permission(self, request):
        user = request.user
        if not user.is_authenticated:
            return False
        return any(user.has_perm(perm) for perm in self.ADD_PERMISSIONS)

    def _post_ratelimit_exceeded(self, request):
        """Atomowy licznik POST-ów per użytkownik (cache: ``add`` + ``incr``).

        Pod DummyCache (dev/test) ``incr`` rzuca ``ValueError`` — limit jest
        wtedy no-op, spójnie z resztą throttlingu w projekcie.
        """
        key = f"pbn-nadrzedne-rl:{request.user.pk}"
        cache.add(key, 0, self.POST_RATELIMIT_WINDOW)
        try:
            count = cache.incr(key)
        except ValueError:
            return False  # klucz wygasł między add a incr albo DummyCache
        return count > self.POST_RATELIMIT_MAX

    def post(self, request, *args, **kwargs):
        """Create an object given a text after checking permissions."""
        if not self.has_add_permission(request):
            return http.HttpResponseForbidden()

        if self._post_ratelimit_exceeded(request):
            return http.JsonResponse(
                {
                    "id": "error",
                    "text": "Zbyt wiele zapytań do PBN. Spróbuj ponownie za minutę.",
                }
            )

        uczelnia: Uczelnia = Uczelnia.objects.get_for_request(self.request)
        try:
            client: PBNClient = uczelnia.pbn_client(
                deadline=PBN_LIMIT_CZASU_W_WIDOKU,
                max_retries=PBN_PROBY_W_WIDOKU,
            )
        except WillNotExportError:
            return http.JsonResponse(
                {"id": "error", "text": "Wykonaj autoryzację w PBN!"}
            )

        text = request.POST.get("text", None)
        if text is None:
            return http.HttpResponseBadRequest()

        text = text.strip()
        query_type = self.qualify_query(text)

        # Get search results from PBN
        lst = self._get_pbn_search_results(client, query_type, text)
        if lst is None:
            return http.JsonResponse(
                {
                    "id": "error",
                    "text": f"Niezaimplementowany rodzaj wyszukiwania dla {text}",
                }
            )

        # Process search results
        no_records_found, pub = self._process_search_results(client, lst)

        # Create and return response message
        return self._create_response_message(no_records_found, pub)
