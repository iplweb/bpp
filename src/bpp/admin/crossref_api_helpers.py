"""Klasy pomocnicze dla klas ModelAdmin które chcą korzystać z parametru
GET ``numer_zgloszenia`` czyli wypełniać dane wstępne wg zawartości zgłoszenia
o danym numerze ID."""

from django.contrib import messages

from bpp import const
from bpp.models import Jezyk, Uczelnia
from bpp.util.text import streszczenie_bez_jats
from crossref_bpp.admin.helpers import convert_crossref_to_changeform_initial_data
from crossref_bpp.core import Komparator
from crossref_bpp.duplikaty import ostrzez_o_zduplikowanych_zrodlach_crossref
from crossref_bpp.models import CrossrefAPICache

from ..views.api import ostatnia_dyscyplina, ostatnia_jednostka
from .helpers.ukryte_slowniki import dopusc_ukryte

KOMUNIKAT_POKAZANO_JEZYK = (
    "Pokazano ukryty język — użyto go w rekordzie dodanym na podstawie CrossRef"
)


def ukryty_jezyk_z_crossref(request):
    """Ukryty język, który CrossRef podaje dla DOI z adresu strony — albo
    ``None``. Działa też przy POST: formularz wysyła się na ten sam adres."""
    doi = request.GET.get(const.CROSSREF_API_PARAM, "")
    z = CrossrefAPICache.objects.get_by_doi(doi) if doi else None
    jezyk = Jezyk.dla_kodu(z.get("language")) if z else None
    return jezyk if jezyk is not None and not jezyk.widoczny else None


class KorzystaZCrossRefAPIMixin:
    """Mixin dla klas korzystajacych z parametru 'identyfikator_doi', który to identyfikator
    powoduje wypełnienie wstępnych parametrów wg danych z CrossRef API
    """

    def get_crossref_api_data(self, request) -> dict | None:
        if request.method == "GET":
            nz = request.GET.get(const.CROSSREF_API_PARAM, "")
            if nz:
                return CrossrefAPICache.objects.get_by_doi(nz)


class InlineMixin:
    def get_extra_json_list_length(self, json_data):
        return len(json_data.get(self.crossref_api_json_attrname, []))

    def get_extra(self, request, obj=None, **kwargs):
        z = self.get_crossref_api_data(request)
        if z is not None:
            return self.get_extra_json_list_length(z)

        return super().get_extra(request=request, obj=obj, **kwargs)


class KorzystaZCrossRefAPIAutorInlineMixin(InlineMixin, KorzystaZCrossRefAPIMixin):
    """Mixin dla klas Inline znajdujacych się w formualrzach ModelAdmin,
    korzystajacych ze wstepnie uzupełnianych danych przez CrossRef API.

    Funkcja ``get_extra`` zwraca ilosc formularzy, jaka powinna byc wyswietlona
    aby pokryc zapotrzebowanie na inicjalne wartosci dla autorów."""

    crossref_api_json_attrname = "author"


class KorzystaZCrossRefAPIStreszczenieInlineMixin(
    InlineMixin, KorzystaZCrossRefAPIMixin
):
    """Mixin dla klas Inline znajdujacych się w formualrzach ModelAdmin,
    korzystajacych ze wstepnie uzupełnianych danych przez CrossRef API.

    Funkcja ``get_extra`` zwraca ilosc formularzy, jaka powinna byc wyswietlona
    aby pokryc zapotrzebowanie na inicjalne wartosci dla autorów."""

    crossref_api_json_attrname = "abstract"

    def get_formset(self, request, obj=None, **kwargs):
        jezyk = ukryty_jezyk_z_crossref(request) if obj is None else None
        if jezyk is not None:
            kwargs["form"] = dopusc_ukryte(self.form, jezyk_streszczenia=jezyk.pk)
        return super().get_formset(request, obj, **kwargs)

    def get_extra_json_list_length(self, json_data):
        if json_data.get(self.crossref_api_json_attrname) is not None:
            return 1
        return self.extra


class UzupelniajWstepneDanePoCrossRefAPIMixin(
    KorzystaZCrossRefAPIMixin,
):
    """Mixin dla klas ModelAdmin które chcą miec wypełniane parametry wg zgłoszenia
    z parametru requestu GET ``identyfikator_doi``.

    Obecnie dla Wydawnictwo_Ciagle.

    """

    def get_changeform_initial_data(self, request):
        z = self.get_crossref_api_data(request)
        if z is not None:
            ostrzez_o_zduplikowanych_zrodlach_crossref(request, z)
            self._ostrzez_o_nierozpoznanym_jezyku(request, z)
            return convert_crossref_to_changeform_initial_data(z)

        return super().get_changeform_initial_data(request)

    def _ostrzez_o_nierozpoznanym_jezyku(self, request, z):
        """Gdy CrossRef podaje język, którego nie da się wstawić w pole
        „Język” (brak kodu w słowniku) — powiedz dlaczego,
        zamiast zostawiać puste pole bez wyjaśnienia. Gdy język jest ukryty —
        uprzedź, co zrobi z nim zapis rekordu."""
        kod = z.get("language")
        if not kod:
            return
        wynik = Komparator.porownaj_language(kod)
        if wynik.rekord_po_stronie_bpp is None:
            messages.warning(
                request, f"Pole „Język” nie zostało wypełnione: {wynik.opis}"
            )
        elif not wynik.rekord_po_stronie_bpp.widoczny:
            uczelnia = Uczelnia.objects.get_for_request(request)
            messages.warning(
                request, wynik.rekord_po_stronie_bpp.komunikat_ukryty(uczelnia)
            )

    def get_form(self, request, obj=None, change=False, **kwargs):
        form = super().get_form(request, obj, change=change, **kwargs)
        jezyk = ukryty_jezyk_z_crossref(request) if obj is None else None
        return form if jezyk is None else dopusc_ukryte(form, jezyk=jezyk.pk)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # Ukryty język w NOWYM rekordzie mógł przejść walidację tylko przez
        # ``dopuszczone_ukryte`` — rekord go używa, więc wraca na listy
        # (chyba że uczelnia to wyłączyła).
        uczelnia = Uczelnia.objects.get_for_request(request)
        if not change and obj.jezyk_id and obj.jezyk.pokaz_bo_uzyty(uczelnia):
            self.log_change(request, obj.jezyk, KOMUNIKAT_POKAZANO_JEZYK)
            messages.info(
                request,
                f"Język „{obj.jezyk.nazwa}” był ukryty — jest znów widoczny "
                f"na listach wyboru.",
            )

    def get_formset_kwargs(self, request, obj, inline, prefix):
        initial = []

        z = self.get_crossref_api_data(request)

        if z is None:
            return super().get_formset_kwargs(request, obj, inline, prefix)

        if (
            prefix == "autorzy_set"
            and obj.pk is None
            and str(type(inline)).find("<locals>.baseModel_AutorInline") > -1
        ):
            for zpa in z.get("author", []):
                rekord = Komparator.porownaj_author(zpa).rekord_po_stronie_bpp
                if rekord:
                    jednostka = ostatnia_jednostka(request, rekord)
                    dyscyplina = ostatnia_dyscyplina(
                        request,
                        rekord,
                        z.get("published", {}).get("date-parts", [[None]])[0][0],
                    )

                    initial.append(
                        {
                            "autor": rekord,
                            "jednostka": jednostka,
                            "dyscyplina_naukowa": dyscyplina,
                            "zapisany_jako": f"{rekord.imiona} {rekord.nazwisko}",
                        }
                    )
                else:
                    initial.append({})

        elif prefix == "streszczenia" and obj.pk is None:
            if z.get("abstract") is not None:
                jezyk_pk = None
                jezyk = Komparator.porownaj_language(
                    z.get("language")
                ).rekord_po_stronie_bpp
                if jezyk is not None:
                    jezyk_pk = jezyk.pk

                initial.append(
                    {
                        "jezyk_streszczenia": jezyk_pk,
                        # FD#739: bez znaczników JATS (``<jats:p>``).
                        "streszczenie": streszczenie_bez_jats(
                            z.get("abstract", "").replace("&#x0D;", "\n")
                        ),
                    }
                )

        # Reszta argumentów z Django jest konieczna: bez ``prefix`` dwa inline'y
        # o tej samej nazwie domyślnej (elementy repozytorium i ich kosz) mają
        # w formularzu ten sam prefiks, a POST oczekuje drugiego z sufiksem
        # ``-2`` — rekordu nie da się wtedy zapisać.
        return {
            **super().get_formset_kwargs(request, obj, inline, prefix),
            "initial": initial,
        }
