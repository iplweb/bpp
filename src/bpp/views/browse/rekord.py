"""Strona rekordu (pracy), pełny rekord i eksport BibTeX."""

import logging
import re

from django.contrib.contenttypes.models import ContentType
from django.http import (
    Http404,
    HttpResponse,
    HttpResponseForbidden,
    HttpResponsePermanentRedirect,
    JsonResponse,
)
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.utils.html import escape
from django.utils.http import content_disposition_header
from django.utils.text import Truncator
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET
from django.views.generic import DetailView, RedirectView

from bpp.metadane_cytowan import czysty_tekst
from bpp.models import Rekord, Uczelnia
from bpp.models.util import prefetch_dane_strony_rekordu
from bpp.permissions import moze_wprowadzac_dane
from bpp.rekord_usuniety import (
    rzuc_jesli_obiekt_w_koszu,
    rzuc_jesli_publikacja_w_koszu_po_slugu,
)
from bpp.seo import StronaSeo, okruszki_jsonld
from bpp.stary_slug import zarejestruj_trafienie
from bpp.util.ukryte_statusy import ukryte_statusy_dla, wyklucz_ukryte_statusy
from bpp.views.browse.lata import MAKS_INTEGER_W_BAZIE
from bpp.views.cache_publiczny import cache_publiczny
from django_bpp.csp import NAGLOWEK_DODATKOW

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse


logger = logging.getLogger(__name__)


def okruszki_rekordu(rekord):
    """Okruszki strony rekordu (jak widoczne w ``praca.html``) jako pary
    ``(nazwa, ścieżka)``."""
    tytul = Truncator(czysty_tekst(rekord.tytul_oryginalny)).words(15)
    sciezka = (
        reverse("bpp:browse_praca_by_slug", args=(rekord.slug,))
        if rekord.slug
        else rekord.get_absolute_url()
    )
    # ``bpp.seo`` czyści nazwy z HTML-a; ``escape`` chroni znaki „<” i „&”,
    # które są treścią tytułu.
    return [(_("Wyszukiwanie"), reverse("multiseek:index")), (escape(tytul), sciezka)]


class PracaViewMixin:
    def get(self, request, *args, **kwargs):
        from raport_slotow.uczelnia_helper import uczelnia_dla_odczytu

        self.object = self.get_object()

        # Multi-hosted: tabela punktacji na stronie rekordu pokazuje sloty/
        # punkty tylko uczelni oglądającego (CPD po uczelni, CPA po
        # jednostka__uczelnia). No-op przy single-install.
        self.object._uczelnia_ogladajacego = uczelnia_dla_odczytu(request)

        if not moze_wprowadzac_dane(request.user):
            # Rekordy o statusie ukrytym na poziomie "podglad" są niedostępne
            # dla wszystkich POZA użytkownikami z uprawnieniami redaktorskimi
            # (anonim oraz zwykłe zalogowane konto → 403).
            uczelnia = Uczelnia.objects.get_for_request(request)

            if uczelnia is not None:
                statusy = uczelnia.ukryte_statusy("podglad")

                if self.object.status_korekty_id in statusy:
                    return HttpResponseForbidden("Brak uprawnień do rekordu")

        # Adres kanoniczny to ten ze slugiem. Każdy inny adres rekordu —
        # ``rekord/<typ>,<id>/``, dawny slug (dłuższy, ze źródłem i autorami,
        # wielkimi literami), slug w innej wielkości liter — dostaje 301,
        # żeby wyszukiwarki przeniosły pozycję na bieżący adres
        # (because cool URIs don't change!).
        biezacy_slug = getattr(self.object, "slug", None)
        if biezacy_slug and self.kwargs.get("slug") != biezacy_slug:
            url = reverse("bpp:browse_praca_by_slug", args=(biezacy_slug,))
            if query := request.META.get("QUERY_STRING"):
                url = f"{url}?{query}"
            return HttpResponsePermanentRedirect(url)

        # Szablon strony rekordu sięga po autorów opisu i po streszczenia
        # z kilku miejsc (metadane w <head>, opis bibliograficzny, tabela
        # informacji dodatkowych). Materializujemy je raz, przed renderem.
        prefetch_dane_strony_rekordu(self.object.original)

        uczelnia = Uczelnia.objects.get_for_request(request)
        altmetric = dane_znaczka_altmetric(uczelnia, self.object.original)
        znaczki_doi = dane_znaczkow_doi(uczelnia, self.object.original)
        context = self.get_context_data(
            object=self.object,
            altmetric=altmetric,
            znaczki_doi=znaczki_doi,
            rozdzialy_widoczne=rozdzialy_widoczne(self.object.original, request),
            nadrzedne_widoczne=nadrzedne_widoczne(self.object.original, request),
            okruszki_jsonld={
                "@context": "https://schema.org",
                **okruszki_jsonld(request, okruszki_rekordu(self.object)),
            },
        )
        odpowiedz = self.render_to_response(context)
        # Domeny serwisów metryk trafiają do CSP tylko na stronach z ich
        # znaczkami (nagłówek przyjmuje kilka nazw po przecinku).
        dodatki = ["altmetric"] if altmetric is not None else []
        if znaczki_doi is not None:
            dodatki.extend(znaczki_doi["serwisy"])
        if dodatki:
            odpowiedz[NAGLOWEK_DODATKOW] = ",".join(dodatki)
        return odpowiedz


def rozdzialy_widoczne(praca, request):
    """Rekordy powiązane (rozdziały) książki widoczne dla oglądającego.

    Ta sama reguła co na stronie samego rekordu (``PracaViewMixin``): rozdziały
    o statusie korekty ukrytym w kanale ``"podglad"`` widzą tylko użytkownicy
    z uprawnieniami redaktorskimi. ``None`` dla rekordów bez rozdziałów
    (inne typy niż wydawnictwo zwarte).
    """
    if not hasattr(praca, "wydawnictwa_powiazane_posortowane"):
        return None
    return list(
        wyklucz_ukryte_statusy(praca.wydawnictwa_powiazane_posortowane(), request)
    )


def nadrzedne_widoczne(praca, request):
    """Wydawnictwo nadrzędne rekordu, jeśli oglądający może je zobaczyć,
    inaczej ``None``.

    Odwrotny kierunek względem :func:`rozdzialy_widoczne`: jawny rozdział
    ukrytej książki (status korekty ukryty w kanale ``"podglad"``) nie może
    odsłonić jej opisu ani adresu na swojej stronie.
    """
    nadrzedne = getattr(praca, "wydawnictwo_nadrzedne", None)
    if nadrzedne is None:
        return None
    if nadrzedne.status_korekty_id in ukryte_statusy_dla(request):
        return None
    return nadrzedne


def dane_znaczka_altmetric(uczelnia, praca):
    """Parametry znaczka Altmetric dla strony rekordu albo ``None``.

    ``None``, gdy uczelnia nie włączyła znaczka albo rekord nie ma ani DOI,
    ani identyfikatora PubMed (Altmetric nie miałby po czym go znaleźć).
    """
    if uczelnia is None or not getattr(uczelnia, "pokazuj_altmetric", False):
        return None
    doi = _doi_dla_znaczka(praca)
    pmid = getattr(praca, "pubmed_id", None)
    if not doi and not pmid:
        return None
    return {
        "typ": uczelnia.altmetric_typ_znaczka,
        "doi": doi,
        "pmid": pmid,
    }


def _doi_dla_znaczka(praca):
    """DOI rekordu w postaci dla znaczków metryk (bez odstępów; "" gdy brak).

    Pole DOI nie przyjmuje adresów ``doi.org`` (walidator
    ``nie_zawiera_adresu_doi_org``), więc wystarczy obciąć odstępy.
    """
    return (getattr(praca, "doi", None) or "").strip()


#: Znaczki metryk szukające publikacji wyłącznie po DOI, w kolejności
#: wyświetlania: nazwa (klucz w ``django_bpp.csp.DODATKI``) → pole Uczelni.
ZNACZKI_DOI = {
    "dimensions": "pokazuj_dimensions",
    "plumx": "pokazuj_plumx",
    "scite": "pokazuj_scite",
}


def dane_znaczkow_doi(uczelnia, praca):
    """Znaczki Dimensions/PlumX/scite dla strony rekordu albo ``None``.

    Zwraca ``{"doi": ..., "serwisy": [nazwy włączonych znaczków]}``; ``None``,
    gdy uczelnia nie włączyła żadnego z nich albo rekord nie ma DOI (te
    serwisy nie szukają po innych identyfikatorach).
    """
    if uczelnia is None:
        return None
    serwisy = [
        nazwa for nazwa, pole in ZNACZKI_DOI.items() if getattr(uczelnia, pole, False)
    ]
    doi = _doi_dla_znaczka(praca)
    if not serwisy or not doi:
        return None
    return {
        "doi": doi,
        "serwisy": serwisy,
        "plumx_wyglad": getattr(uczelnia, "plumx_wyglad", "plumprint"),
    }


END_NUMBER_REGEX = re.compile(r"(?P<content_type_id>\d+)-(?P<object_id>\d+)$")


def _w_zakresie_integera(*wartosci):
    """Czy liczby z adresu mieszczą się w kolumnie ``integer`` klucza
    rekordu. Większa i tak niczego nie znajdzie, a w zapytaniu kończyła się
    ``OverflowError`` (500)."""
    return all(int(w) <= MAKS_INTEGER_W_BAZIE for w in wartosci)


def rekord_po_slugu(slug):
    """Rekord o adresie ``slug`` — także dawnym (sprzed zmiany tytułu):
    wtedy po identyfikatorach z końcówki sluga. Wywołujący sprawdza, czy
    ``rekord.slug != slug``, i przekierowuje na bieżący adres. Rekord
    w koszu → 410, brak → 404."""
    try:
        return Rekord.objects.get(slug=slug)
    except (Rekord.DoesNotExist, Rekord.MultipleObjectsReturned):
        # Sprawdź cyferki na końcu
        res = re.search(END_NUMBER_REGEX, slug)
        if res is not None:
            content_type_id, object_id = None, None
            try:
                content_type_id, object_id = res.groups()
            except ValueError:
                pass

            if (
                content_type_id is not None
                and object_id is not None
                and _w_zakresie_integera(content_type_id, object_id)
            ):
                try:
                    obj = Rekord.objects.get(pk=[content_type_id, object_id])
                except Rekord.DoesNotExist as e:
                    rzuc_jesli_publikacja_w_koszu_po_slugu(slug)
                    rzuc_jesli_obiekt_w_koszu(content_type_id, object_id)
                    raise Http404 from e
                except Rekord.MultipleObjectsReturned as e:
                    raise NotImplementedError("This should never happen") from e

                if obj.slug != slug:
                    # Dawny adres rekordu — wywołujący przekieruje (301)
                    # na bieżący; tu tylko licznik.
                    zarejestruj_trafienie(content_type_id, object_id, slug)
                return obj

        # Rekordu nie ma w ``bpp_rekord_mat`` — może jest w koszu (410).
        rzuc_jesli_publikacja_w_koszu_po_slugu(slug)

    raise Http404


@method_decorator(cache_publiczny(), name="dispatch")
class PracaViewBySlug(PracaViewMixin, DetailView):
    template_name = "browse/praca.html"
    model = Rekord

    def get_object(self):
        return rekord_po_slugu(self.kwargs["slug"])


@method_decorator(cache_publiczny(), name="dispatch")
class PracaView(PracaViewMixin, DetailView):
    template_name = "browse/praca.html"
    model = Rekord

    def get_object(self, queryset=None):
        model = self.kwargs["model"]

        try:
            int(model)
        except ValueError:
            try:
                model = ContentType.objects.get_by_natural_key("bpp", model).pk
            except ContentType.DoesNotExist as e:
                raise Http404 from e

        if not _w_zakresie_integera(model, self.kwargs["pk"]):
            raise Http404

        try:
            obj = Rekord.objects.get(pk=[model, self.kwargs["pk"]])
        except Rekord.DoesNotExist as e:
            rzuc_jesli_obiekt_w_koszu(model, self.kwargs["pk"])
            raise Http404 from e

        return obj


class OldPracaView(RedirectView):
    permanent = True

    def get_redirect_url(self, *args, **kwargs):
        # Wzorzec ``/bpp/<model>/<pk>/`` łapie każde słowo, także zgadywane
        # przez roboty (np. ``/bpp/wydawcy/5709/``) — nieznany model to 404,
        # nie 500 (GlitchTip BPP-4O).
        try:
            ct = ContentType.objects.get(app_label="bpp", model=self.kwargs["model"])
        except ContentType.DoesNotExist as e:
            raise Http404 from e
        return reverse("bpp:browse_praca", args=(ct.pk, self.kwargs["pk"]))


class RekordToPracaView(RedirectView):
    model = Rekord
    permanent = True

    def get_redirect_url(self, *args, **kw):
        return reverse(
            "bpp:browse_praca",
            args=(self.kwargs["content_type_id"], self.kwargs["object_id"]),
        )


def _plik_bibtex(bibtex_content, praca):
    """Odpowiedź z plikiem .bib; nazwa jak w menedżerach bibliografii
    (nazwisko-rok-tytul.bib, patrz ``bpp.util.nazwa_pliku_bibtex``)."""
    from bpp.util import nazwa_pliku_bibtex

    response = HttpResponse(bibtex_content, content_type="text/x-bibtex; charset=utf-8")
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True, filename=nazwa_pliku_bibtex(praca)
    )
    return response


@require_GET
def pelny_rekord_view(request, slug):
    """Strona „Pełny rekord” publikacji — wszystkie metadane w Dublin Core
    w tabeli, jak „Pokaż pełny rekord” w DSpace (link z karty „Szczegóły
    publikacji”). Te same reguły dostępu, co strona rekordu: rekord
    o statusie ukrytym w kanale „podglad” → 403 poza redaktorami."""
    from dspace_api.dublin_core import wiersze_dublin_core

    rekord = rekord_po_slugu(slug)
    # Najpierw dostęp, potem przekierowanie: 301 na aktualny slug przed tym
    # testem zdradzałby anonimowi tytuł ukrytego rekordu (nagłówek Location).
    if rekord.status_korekty_id in ukryte_statusy_dla(request):
        return HttpResponseForbidden("Brak uprawnień do rekordu")
    if rekord.slug != slug:
        # Dawny adres (sprzed zmiany tytułu) — jak zwykła strona rekordu.
        return HttpResponsePermanentRedirect(
            reverse("bpp:browse_praca_pelny_rekord", args=(rekord.slug,))
        )

    # Kanoniczna jest strona rekordu: ta powtarza jej treść.
    tytul = czysty_tekst(rekord.tytul_oryginalny)
    okruszki = okruszki_rekordu(rekord)
    seo = StronaSeo(
        request,
        tytul=escape(f"{_('Pełny rekord')} — {tytul}"),
        opis=escape(f"{_('Pełny rekord w formacie Dublin Core')}: {tytul}"),
        sciezka=okruszki[-1][1],
        okruszki=[*okruszki, (_("Pełny rekord"), request.path)],
        typ_og="article",
    )

    uczelnia = Uczelnia.objects.get_for_request(request)
    return render(
        request,
        "browse/pelny_rekord.html",
        {
            "rekord": rekord,
            "seo": seo,
            "wiersze": wiersze_dublin_core(rekord.original, uczelnia),
        },
    )


def bibtex_view(request, model, pk):
    """
    AJAX endpoint to get BibTeX representation of a publication.

    Args:
        request: HTTP request
        model: Model name (content type name or ID)
        pk: Primary key of the publication

    Returns:
        JsonResponse with BibTeX content or error message.
        Z ``?pobierz=1`` — plik ``.bib`` do pobrania (Content-Disposition:
        attachment), np. dla „Pobierz plik BibTeX (.bib)” w menu
        „Udostępnij” na stronie pracy.
    """
    try:
        # Handle model parameter (can be name or ContentType ID)
        try:
            content_type_id = int(model)
        except ValueError:
            try:
                content_type = ContentType.objects.get_by_natural_key("bpp", model)
                content_type_id = content_type.pk
            except ContentType.DoesNotExist:
                return JsonResponse({"error": "Invalid model type"}, status=400)

        # Get the publication record
        try:
            rekord = Rekord.objects.get(pk=[content_type_id, pk])
        except Rekord.DoesNotExist:
            return JsonResponse({"error": "Publication not found"}, status=404)

        # Rekord o statusie ukrytym w kanale "podglad" — ta sama reguła,
        # co na stronie rekordu (PracaViewMixin): 403 poza redaktorami.
        if rekord.status_korekty_id in ukryte_statusy_dla(request):
            return JsonResponse({"error": "Brak uprawnień do rekordu"}, status=403)

        # Get the actual publication object
        praca = rekord.original

        # Generate BibTeX using the model's to_bibtex method
        if hasattr(praca, "to_bibtex"):
            bibtex_content = praca.to_bibtex()
            if request.GET.get("pobierz"):
                return _plik_bibtex(bibtex_content, praca)
            return JsonResponse(
                {
                    "bibtex": bibtex_content,
                    "title": getattr(praca, "tytul_oryginalny", "Publication"),
                }
            )
        else:
            return JsonResponse(
                {"error": "BibTeX export not available for this publication type"},
                status=400,
            )

    except Exception:
        logger.exception("BibTeX export failed for model=%s pk=%s", model, pk)
        return JsonResponse({"error": "Internal error generating BibTeX"}, status=500)
