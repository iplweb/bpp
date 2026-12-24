import datetime

from django.contrib.contenttypes.models import ContentType

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse

from django.db.models.aggregates import Min
from django.http import Http404
from django.http.response import HttpResponse, HttpResponseServerError
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.timezone import make_naive
from django.views.decorators.csrf import csrf_exempt
from django.views.generic.base import View
from moai.oai import OAIServerFactory
from moai.server import FeedConfig
from oaipmh.error import (
    BadArgumentError,
    BadResumptionTokenError,
    BadVerbError,
    DatestampError,
    ErrorBase,
)
from oaipmh.server import decodeResumptionToken

from bpp.models import Rekord, Uczelnia
from bpp.poczta import adres_administratora_oai
from bpp.util.text import (
    ZNAKI_NIEDOZWOLONE_W_XML,
    tekst_bez_html,
    usun_znaki_niedozwolone_w_xml,
)
from bpp.util.uczelnia_scope import scope_rekord_do_uczelni

# Zakres kolumny ``integer`` w PostgreSQL.
MAX_INT = 2**31 - 1

# Co biblioteka ``oaipmh`` sama wkłada do ``resumptionToken`` (poza kursorem).
KLUCZE_TOKENU = {
    "ListRecords": {"metadataPrefix", "set", "from_", "until", "batch_size"},
    "ListIdentifiers": {"metadataPrefix", "set", "from_", "until", "batch_size"},
    "ListSets": {"batch_size"},
}


class CacheMetadata:
    def __init__(self, orig):
        self.orig = orig

    def _get_title(self, default):
        # BPP trzyma tytuły, informacje i szczegóły jako HTML, a Dublin Core to
        # zwykły tekst — bez tego odbiorca widzi dosłowne „&amp;” i „<i>”.
        tytuly = [self.orig.tytul_oryginalny]
        if self.orig.tytul:
            tytuly.append(self.orig.tytul)
        return [tekst_bez_html(tytul) for tytul in tytuly]

    def _get_language(self, default):
        if hasattr(self.orig, "jezyk") and self.orig.jezyk:
            return [self.orig.jezyk.nazwa]
        return default

    def _get_creator(self, default):
        return self.orig.opis_bibliograficzny_autorzy_cache or []

    def _get_date(self, default):
        return [str(self.orig.rok)]

    def _get_publisher(self, default):
        if hasattr(self.orig, "wydawnictwo") and self.orig.wydawnictwo:
            return [self.orig.wydawnictwo]
        return default

    def _get_subject(self, default):
        # ``Rekord.slowa_kluczowe`` daje wiersze ``SlowaKluczoweView``, a nie
        # tagi — stąd ``.tag.name``. Wynik to lista, nie napis: moai robi osobny
        # ``dc:subject`` z każdego elementu.
        slowa = [wiersz.tag.name for wiersz in self.orig.slowa_kluczowe.all()]
        slowa += self.orig.slowa_kluczowe_eng or []
        return list(dict.fromkeys(slowa))

    def _get_source(self, default):
        src = []
        informacje = tekst_bez_html(self.orig.informacje)
        szczegoly = tekst_bez_html(self.orig.szczegoly)
        if getattr(self.orig, "zrodlo_id", None) is not None:
            src.append(f"{self.orig.zrodlo.nazwa} {informacje} {szczegoly}")
        elif informacje or szczegoly:
            src.append(f"{informacje} {szczegoly}")

        if self.orig.www:
            src.append(self.orig.www)

        return src

    def _get_type(self, default):
        return [self.orig.charakter_formalny.nazwa_w_primo]

    def get(self, item, default):
        handlers = {
            "title": self._get_title,
            "language": self._get_language,
            "creator": self._get_creator,
            "date": self._get_date,
            "publisher": self._get_publisher,
            "subject": self._get_subject,
            "source": self._get_source,
            "type": self._get_type,
        }
        handler = handlers.get(item)
        if handler:
            # Znak sterujący wklejony np. z PDF-a do tytułu jednej pracy
            # wywracałby całą stronę wyników.
            return [
                usun_znaki_niedozwolone_w_xml(wartosc) for wartosc in handler(default)
            ]
        return default


def get_dc_ident(repository_identifier, model, obj_pk):
    """Identyfikator OAI-PMH rekordu: ``oai:<repozytorium>:<model>/<pk>``."""
    return f"oai:{repository_identifier}:{model}/{obj_pk}"


def parse_dc_ident(repository_identifier, identifier):
    """Rozłóż identyfikator OAI-PMH na ``(content_type_id, pk)``.

    Zwraca ``None``, gdy identyfikator nie należy do tego repozytorium albo
    nie da się go rozłożyć. Wołający zwraca wtedy pusty wynik, a moai emituje
    przewidziany protokołem ``idDoesNotExist`` (patrz ``moai.oai.getRecord``)
    — dane z zewnątrz nie mają prawa wysadzić widoku.
    """
    schemat, _, reszta = identifier.partition(":")
    repozytorium, _, lokalny = reszta.partition(":")
    if schemat != "oai" or repozytorium != repository_identifier:
        return None

    model, ukosnik, obj_pk = lokalny.partition("/")
    # ``isdigit()`` przepuszcza np. „²”, na którym ``int()`` rzuca wyjątek.
    if not ukosnik or not (obj_pk.isascii() and obj_pk.isdigit()):
        return None
    if int(obj_pk) > MAX_INT:
        return None

    try:
        content_type_id = ContentType.objects.get(
            app_label="bpp", model=model.lower()
        ).pk
    except ContentType.DoesNotExist:
        return None

    return content_type_id, int(obj_pk)


def _jako_utc(data):
    """Biblioteka ``oaipmh`` podaje daty bez strefy, a protokół liczy w UTC."""
    return data.replace(tzinfo=datetime.UTC) if data.tzinfo is None else data


def sprawdz_token(verb, token):
    """Rzuć ``BadResumptionTokenError``, jeżeli to nie jest nasz token.

    ``oaipmh`` rozkodowuje token bez sprawdzania zawartości, więc uszkodzony
    kończył się błędem 500 zamiast odpowiedzią przewidzianą protokołem.
    """
    try:
        zawartosc, kursor = decodeResumptionToken(token)
    except DatestampError as e:
        raise BadResumptionTokenError("Bad date in resumption token.") from e

    dozwolone = KLUCZE_TOKENU[verb]
    if (
        not 0 <= kursor <= MAX_INT
        or not zawartosc.keys() <= dozwolone
        or ("metadataPrefix" in dozwolone and "metadataPrefix" not in zawartosc)
    ):
        raise BadResumptionTokenError("Bad resumption token.")


def sprawdz_zadanie(argumenty):
    """Wychwyć żądania, na których ``oaipmh`` rzuca wyjątek zamiast błędu OAI."""
    verb = argumenty.get("verb")
    # Nieoficjalny czasownik biblioteki, nie z protokołu — i w niej niedziałający.
    if verb == "GetMetadata" or ZNAKI_NIEDOZWOLONE_W_XML.search(verb or ""):
        raise BadVerbError("Illegal verb.")
    if any(ZNAKI_NIEDOZWOLONE_W_XML.search(k + v) for k, v in argumenty.items()):
        raise BadArgumentError("Illegal characters in arguments.")
    # Token razem z innymi argumentami to ``badArgument`` — zgłosi go biblioteka.
    if verb in KLUCZE_TOKENU and argumenty.keys() == {"verb", "resumptionToken"}:
        sprawdz_token(verb, argumenty["resumptionToken"])


class BPPOAIDatabase:
    def __init__(self, original, uczelnia):
        # ``uczelnia`` jest wymagana i nigdy nie jest ``None``: to z niej
        # wynika identyfikator repozytorium wystawiany przy każdym rekordzie,
        # a bez niej ``OAIView`` w ogóle nie dopuszcza do tego miejsca.
        self.original = original
        self.uczelnia = uczelnia

    def get_set(self, oai_id):
        if oai_id == 1:
            return {
                "id": "1",
                "name": "wszystkie",
                "description": "wszystkie rekordy",
                "hidden": False,
            }

    def record_count(self):
        return self.original.count()

    def set_count(self):
        return 1

    def oai_sets(self, offset=0, batch_size=20):
        yield {"id": "1", "name": "wszystkie", "description": "wszystkie rekordy"}

    def oai_earliest_datestamp(self):
        r = self.original.aggregate(Min("ostatnio_zmieniony"))
        value = r["ostatnio_zmieniony__min"]
        if value is None:
            return datetime.datetime.fromtimestamp(0)
        return value.replace(tzinfo=None)

    def oai_query(
        self,
        offset=0,
        batch_size=20,
        needed_sets=None,
        disallowed_sets=None,
        allowed_sets=None,
        from_date=None,
        until_date=None,
        identifier=None,
    ):
        needed_sets = needed_sets or []
        disallowed_sets = disallowed_sets or []
        allowed_sets = allowed_sets or []
        if batch_size < 0:
            batch_size = 0

        # make sure until date is set, and not in future
        teraz = timezone.now()
        if until_date is None or _jako_utc(until_date) > teraz:
            until_date = teraz
        else:
            # Datestampy wydajemy obcięte do pełnych sekund, a ``until`` jest
            # włączne: rekord z 12:00:00.5 pokazujemy jako 12:00:00, więc
            # ``until=12:00:00`` musi go objąć.
            until_date = _jako_utc(until_date) + datetime.timedelta(
                seconds=1, microseconds=-1
            )

        # ``id`` rozstrzyga remisy: bez niego rekordy o tej samej dacie mogą
        # na kolejnych stronach wracać w innej kolejności, czyli powtarzać się
        # albo ginąć.
        query = self.original.order_by("-ostatnio_zmieniony", "id")

        # filter dates
        query = query.filter(ostatnio_zmieniony__lte=until_date)

        # Rozstrzygane raz na odpowiedź (nie per wiersz), żeby wszystkie
        # rekordy w niej miały spójny identyfikator repozytorium.
        repository_identifier = self.uczelnia.oai_repository_identifier()

        if identifier is not None:
            rozlozony = parse_dc_ident(repository_identifier, identifier)
            if rozlozony is None:
                return
            query = query.filter(id=list(rozlozony))

        if from_date is not None:
            query = query.filter(ostatnio_zmieniony__gte=_jako_utc(from_date))

        ukryte_statusy = self.uczelnia.ukryte_statusy("api")
        if ukryte_statusy:
            query = query.exclude(status_korekty_id__in=ukryte_statusy)

        for row in (
            query.only(
                "ostatnio_zmieniony",
                "tytul_oryginalny",
                "tytul",
                "jezyk__nazwa",
                "rok",
                "wydawnictwo",
                "zrodlo",
                "informacje",
                "szczegoly",
                "opis_bibliograficzny_autorzy_cache",
                "charakter_formalny__nazwa_w_primo",
                "www",
                "slowa_kluczowe_eng",
            )
            .select_related("charakter_formalny", "jezyk")
            .prefetch_related("zrodlo", "slowa_kluczowe__tag")[
                offset : offset + batch_size
            ]
        ):
            yield {
                "id": get_dc_ident(
                    repository_identifier, row.content_type.model, row.object_id
                ),
                "deleted": False,
                "modified": make_naive(
                    row.ostatnio_zmieniony, row.ostatnio_zmieniony.tzinfo
                ),
                "metadata": CacheMetadata(row),
                "sets": ["1"],
            }


# Protokół wymaga obsługi POST, a program pobierający nie ma tokenu CSRF.
# Endpoint jest publiczny i tylko do odczytu, więc CSRF nie ma tu czego chronić
# (tak samo ``cerif_export.views.OAICerifView``).
@method_decorator(csrf_exempt, name="dispatch")
class OAIView(View):
    def get(self, request, *args, **kwargs):
        return self._odpowiedz(request, request.GET.dict())

    def post(self, request, *args, **kwargs):
        return self._odpowiedz(request, request.POST.dict())

    def _odpowiedz(self, request, argumenty):
        base_url = request.build_absolute_uri(reverse("bpp:oai"))

        url = request.get_full_path()[len(base_url) :]

        if url.startswith("/"):
            url = url[1:]
        if url.endswith("/"):
            url = url[:-1]

        urlparts = url.split("/")

        if len(urlparts) == 0:
            return HttpResponseServerError(
                "500 Internal Server Error",
                "No server was selected, please append server name to url.",
            )

        url = "/".join(urlparts)

        uczelnia = Uczelnia.objects.get_for_request(request)
        # Bez uczelni nie wiadomo, czyje to repozytorium ani jaki identyfikator
        # nadawać rekordom — nie wystawiamy wtedy endpointu. Tak samo, gdy
        # uczelnia świadomie go wyłączyła.
        if uczelnia is None or not uczelnia.oai_pmh_aktywny:
            raise Http404("Ta instalacja nie udostępnia endpointu OAI-PMH.")

        base_qs = scope_rekord_do_uczelni(
            Rekord.objects.all().exclude(charakter_formalny__nazwa_w_primo=""),
            uczelnia,
        )
        db = BPPOAIDatabase(base_qs, uczelnia)
        konfiguracja = FeedConfig(
            "bpp", base_url, admin_emails=[adres_administratora_oai(uczelnia)]
        )
        oai_server = OAIServerFactory(db, konfiguracja)
        try:
            sprawdz_zadanie(argumenty)
        except ErrorBase as e:
            tresc = oai_server.handleException(argumenty, (type(e), e, None))
        else:
            tresc = oai_server.handleRequest(argumenty)
        return HttpResponse(content=tresc, content_type="application/xml")
