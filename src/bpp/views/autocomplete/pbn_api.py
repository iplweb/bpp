import logging
import sys
from abc import abstractmethod

from dal import autocomplete
from django import http
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models.query_utils import Q
from django.utils.translation import gettext_lazy as _

from bpp import const
from bpp.const import PBN_UID_LEN
from bpp.models import Uczelnia
from bpp.util.isbn import warianty_isbn, wyglada_jak_isbn
from bpp.util.wyjatki import zaloguj_polkniety_wyjatek
from bpp.zglaszanie_bledow import capture_exception
from pbn_api.client import PBNClient
from pbn_api.exceptions import (
    AccessDeniedException,
    HttpException,
    NeedsPBNAuthorisationException,
    PraceSerwisoweException,
    PublicationNotFound,
)
from pbn_api.models import Journal, Publication, Publisher, Scientist
from pbn_integrator.utils import zapisz_mongodb

from .mixins import SanitizedAutocompleteMixin

logger = logging.getLogger(__name__)

KOMUNIKAT_BRAK_AUTORYZACJI = (
    "Brak dostępu. Autoryzuj się w PBN API za pomocą opcji na głównej stronie. "
)


def _odpowiedz_bledem(text):
    """Odpowiedź dla widgetu select2 — brak utworzonego obiektu + komunikat."""
    return http.JsonResponse({"id": None, "text": text})


def _komunikat_pbn(exc: HttpException):
    """Wyciągnij czytelny komunikat z odpowiedzi PBN (pole ``message``)."""
    if isinstance(exc.json, dict) and exc.json.get("message"):
        return str(exc.json["message"])
    return ""


class BasePBNAutocomplete(
    SanitizedAutocompleteMixin, LoginRequiredMixin, autocomplete.Select2QuerySetView
):
    """
    Ta klasa robi wyszukiwanie zadeklarowanego modelu z PBN, jednocześnie pozwala
    też utworzyć w bazie danych taki model - na podstawie mongoID.
    """

    create_field = "mongoId"

    @property
    def pbn_api_model(self):
        raise NotImplementedError("Please override this in a subclass")

    @property
    def sort_order(self):
        raise NotImplementedError("Please override this in a subclass")

    @abstractmethod
    def filter_queryset(self, qs, word):
        raise NotImplementedError("Please override in a subclass")

    @abstractmethod
    def fetch_pbn_data(self, client, query):
        raise NotImplementedError("Please override in a subclass")

    def get_create_option(self, context, q):
        """Form the correct create_option to append to results."""
        create_option = []
        display_create_option = False
        if self.create_field and q:
            page_obj = context.get("page_obj", None)
            if (page_obj is None or page_obj.number == 1) and len(
                q.strip()
            ) == PBN_UID_LEN:
                display_create_option = True

            # Don't offer to create a new option if a
            # case-insensitive) identical one already exists
            existing_options = (
                self.get_result_label(result).lower()
                for result in context["object_list"]
            )
            if q.lower() in existing_options:
                display_create_option = False
            if Publication.objects.filter(pk=q.lower()).exists():
                display_create_option = False

        if display_create_option and self.has_add_permission(self.request):
            create_option = [
                {
                    "id": q,
                    "text": _('Pobierz rekord o UID "%(new_value)s" z serwera PBNu')
                    % {"new_value": q},
                    "create_id": True,
                }
            ]
        return create_option

    def create_object(self, text):
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        client = uczelnia.pbn_client(
            self.request.user.pbn_token_dla(uczelnia),
            deadline=const.PBN_LIMIT_CZASU_W_WIDOKU,
            max_retries=const.PBN_PROBY_W_WIDOKU,
        )
        return zapisz_mongodb(self.fetch_pbn_data(client, text), self.pbn_api_model)

    def post(self, request, *args, **kwargs):
        """Create an object given a text after checking permissions."""
        if not self.has_add_permission(request):
            return http.HttpResponseForbidden()

        text = request.POST.get("text", None)

        if text is None:
            return http.HttpResponseBadRequest()

        try:
            result = self.create_object(text)
        except PublicationNotFound:
            # Użytkownik wpisał UID, którego w PBN nie ma (PBN: 422 „was not
            # exists!"). To nie błąd aplikacji — bez Rollbara (#5366).
            logger.info("Brak w PBN rekordu o UID %r", text)
            return _odpowiedz_bledem(
                f'W PBN nie ma rekordu o UID "{text}". Sprawdź, czy UID jest poprawny.'
            )
        except (AccessDeniedException, NeedsPBNAuthorisationException):
            return _odpowiedz_bledem(KOMUNIKAT_BRAK_AUTORYZACJI)
        except PraceSerwisoweException as e:
            return _odpowiedz_bledem(str(e))
        except HttpException as e:
            komunikat = _komunikat_pbn(e)
            tekst = (
                f'Nie udało się pobrać z PBN rekordu o UID "{text}" '
                f"(PBN zwrócił błąd HTTP {e.status_code}"
                + (f": {komunikat}" if komunikat else "")
                + ")."
            )
            if e.status_code >= 500:
                # Awaria po stronie PBN — warto wiedzieć, raportujemy.
                zaloguj_polkniety_wyjatek(
                    f"Pobieranie rekordu {text!r} z PBN w autocomplete",
                    logger=logger,
                )
            else:
                # 4xx dla UID wpisanego ręcznie to zwykle „nie ma takiego
                # rekordu" (np. dla autorów/źródeł/wydawców pbn_client nie
                # ma dedykowanego wyjątku) — logujemy, bez Rollbara.
                logger.warning(
                    "PBN zwrócił HTTP %s dla UID %r: %s",
                    e.status_code,
                    text,
                    komunikat or e.content,
                )
            return _odpowiedz_bledem(tekst)

        except Exception as e:
            # Zaloguj wyjątek i zgłoś do monitoringu
            capture_exception(sys.exc_info())
            return http.HttpResponseBadRequest(str(e))

        return http.JsonResponse(
            {
                "id": result.pk,
                "text": self.get_selected_result_label(result),
            }
        )

    def get_base_queryset(self):
        return self.pbn_api_model.objects.all()

    def separate_words(self, q):
        return [word.strip() for word in q.strip().split(" ") if word.strip()]

    def get_queryset(self):
        qs = self.get_base_queryset()

        self.q = self.q.strip()

        if self.q:
            if len(self.q) == const.PBN_UID_LEN and self.q.find(" ") == -1:
                # podany parametr ma długość PBN_UID, więc szukamy po PBN UID:
                qs = qs.filter(pk=self.q)
            else:
                words = self.separate_words(self.q)
                for word in words:
                    qs = self.filter_queryset(qs, word)
        return qs.order_by(*self.sort_order)


class PublicationAutocomplete(BasePBNAutocomplete):
    pbn_api_model = Publication
    sort_order = ("title", "-year")

    def fetch_pbn_data(self, client, query):
        return client.get_publication_by_id(query)

    #: Rodzaje rekordów PBN pokazywane w podpowiedziach — rozdział i książka
    #: często mają ten sam ISBN, a powiązanie rozdziału z rekordem książki
    #: (albo odwrotnie) to błąd, który PBN zgłasza dopiero przy wysyłce.
    RODZAJE = {
        "BOOK": "książka",
        "EDITED_BOOK": "książka pod red.",
        "CHAPTER": "rozdział",
        "ARTICLE": "artykuł",
    }

    def get_result_label(self, result):
        etykieta = super().get_result_label(result)
        rodzaj = result.type()
        if rodzaj:
            etykieta = f"{etykieta} [{self.RODZAJE.get(rodzaj, rodzaj)}]"
        return etykieta

    def filter_queryset(self, qs, word):
        warunek = (
            Q(title__istartswith=self.q.strip())
            | Q(title__icontains=word)
            | Q(isbn__exact=word)
            | Q(doi__icontains=word)
        )
        if wyglada_jak_isbn(word):
            # ``Publication.isbn`` jest bez separatorów; wpisany ISBN mógł mieć
            # myślniki albo być w drugiej odmianie (ISBN-10/ISBN-13).
            for wariant in warianty_isbn(word):
                warunek |= Q(isbn__icontains=wariant)
        return qs.filter(warunek)


class ScientistAutocomplete(BasePBNAutocomplete):
    pbn_api_model = Scientist
    sort_order = ("from_institution_api",)  # "lastName", "name")

    def fetch_pbn_data(self, client, query):
        return client.get_person_by_id(query)

    def filter_queryset(self, qs, word):
        return qs.filter(
            Q(lastName__istartswith=self.q.strip())
            | Q(name__icontains=word)
            | Q(pbnId__exact=word)
            | Q(orcid__icontains=word)
        )


class JournalAutocomplete(BasePBNAutocomplete):
    pbn_api_model = Journal
    sort_order = ("title", "mniswId")

    def fetch_pbn_data(self, client: PBNClient, query):
        return client.get_journal_by_id(query)

    def filter_queryset(self, qs, word):
        return qs.filter(
            Q(title__istartswith=self.q.strip())
            | Q(title__icontains=word)
            | Q(issn__exact=word)
            | Q(eissn__exact=word)
            | Q(websiteLink__icontains=word)
        )


class PublisherPBNAutocomplete(BasePBNAutocomplete):
    """Autocomplete for PBN Publishers with fetch from PBN API.

    Only staff users can fetch new publishers from PBN.
    """

    pbn_api_model = Publisher
    sort_order = ("publisherName",)

    def has_add_permission(self, request):
        """Only staff users can create/fetch publishers from PBN."""
        return request.user.is_authenticated and request.user.is_staff

    def fetch_pbn_data(self, client: PBNClient, query):
        return client.get_publisher_by_id(query)

    def filter_queryset(self, qs, word):
        # publisherName -> gin trgm; mniswId EXACT (int) -> btree. Wczesniej
        # mniswId__icontains (podciag po incie) byl nieindeksowalny i zatruwal
        # OR, wymuszajac Seq Scan calej tabeli (~250k).
        q = Q(publisherName__icontains=word)
        if word.isdigit():
            q |= Q(mniswId=int(word))
        return qs.filter(q)
