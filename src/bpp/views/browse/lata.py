"""Przeglądanie prac według lat."""

from django.db.models import Count
from django.http import Http404
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.generic import ListView

from bpp.metadane_cytowan import czysty_tekst
from bpp.models import Rekord, Uczelnia
from bpp.seo import StronaSeo, adres_strony, bez_pustych
from bpp.templatetags.odmiana import odmiana_liczebnikowa_tag
from bpp.util.uczelnia_scope import scope_rekord_do_uczelni
from bpp.util.ukryte_statusy import wyklucz_ukryte_statusy
from bpp.views.cache_publiczny import cache_publiczny


def _seo_kolekcji(
    request, *, tytul, wstep, publikacji, sciezka, okruszki, liczba, pozycje
):
    """Metadane strony z listą: ``CollectionPage`` z ``ItemList``.

    ``wstep`` — początek opisu, dalej liczba ``publikacji`` i nazwa uczelni.
    ``liczba`` dotyczy całej listy, ``pozycje`` (trójki ``(numer, nazwa,
    ścieżka)``) — tego, co widać na tej stronie.
    """
    uczelnia = Uczelnia.objects.get_for_request(request)
    rzeczownik = odmiana_liczebnikowa_tag("publikacja", publikacji)
    opis = f"{wstep}: {publikacji} {rzeczownik}."
    if uczelnia is not None:
        opis += f" {uczelnia.nazwa_wyswietlana}"
    seo = StronaSeo(request, tytul=tytul, opis=opis, sciezka=sciezka, okruszki=okruszki)
    seo.wezly.append(
        {
            "@type": "CollectionPage",
            "@id": seo.url,
            "url": seo.url,
            "name": seo.tytul,
            "description": seo.opis,
            "mainEntity": bez_pustych(
                {
                    "@type": "ItemList",
                    "numberOfItems": liczba,
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": numer,
                            "name": nazwa,
                            "url": adres_strony(request, adres),
                        }
                        for numer, nazwa, adres in pozycje
                    ],
                }
            ),
        }
    )
    return seo


@method_decorator(cache_publiczny(), name="dispatch")
class LataView(ListView):
    template_name = "browse/lata.html"
    context_object_name = "years"
    paginate_by = None

    def get_queryset(self):
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        qs = scope_rekord_do_uczelni(
            wyklucz_ukryte_statusy(
                Rekord.objects.all(), self.request, uczelnia=uczelnia
            ),
            uczelnia,
        )
        # ``Count("id", distinct=True)``, NIE ``Count("*")``: zabezpieczenie
        # na wypadek złączenia mnożącego wiersze. Dawniej
        # ``scope_rekord_do_uczelni`` robił w multi-host JOIN po M2M
        # ``autorzy`` i rekord z dwoma autorstwami tej samej uczelni podbijał
        # licznik roku do 2; dziś filtruje podzapytaniem, ale test
        # ``test_multihost_lata_view_nie_zawyza_licznika`` pilnuje obu.
        return [
            {"year": row["rok"], "count": row["count"]}
            for row in qs.values("rok")
            .annotate(count=Count("id", distinct=True))
            .filter(count__gt=0)
            .order_by("-rok")
        ]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Suma z policzonych juz count-ow per rok (get_queryset liczy je juz
        # w zakresie uczelni) — bez drugiego skanu tabeli.
        context["total_publications"] = sum(
            year_data["count"] for year_data in context["years"]
        )

        # Add current year for reference
        context["current_year"] = timezone.now().year

        # Group years by decade for better navigation
        if context["years"]:
            decades = {}
            for year_data in context["years"]:
                decade = (year_data["year"] // 10) * 10
                if decade not in decades:
                    decades[decade] = []
                decades[decade].append(year_data)
            context["decades"] = dict(sorted(decades.items(), reverse=True))

        sciezka = reverse("bpp:browse_lata")
        context["seo"] = _seo_kolekcji(
            self.request,
            tytul=_("Przeglądaj publikacje według roku"),
            wstep=_("Przeglądaj publikacje naukowe według roku wydania"),
            publikacji=context["total_publications"],
            sciezka=sciezka,
            okruszki=[(_("Przeglądaj wg roku"), sciezka)],
            liczba=len(context["years"]),
            pozycje=[
                (numer, str(r["year"]), reverse("bpp:browse_rok", args=(r["year"],)))
                for numer, r in enumerate(context["years"], start=1)
            ],
        )

        return context


# Typowy zakres lat dla ``RokView`` — rok z tego przedziału renderuje się
# zawsze (także pusty); spoza niego tylko wtedy, gdy są z niego rekordy.
ROK_MIN = 1900
ROK_MAX = 2100
MAKS_INTEGER_W_BAZIE = 2**31 - 1


@method_decorator(cache_publiczny(), name="dispatch")
class RokView(ListView):
    template_name = "browse/rok.html"
    model = Rekord
    context_object_name = "publications"
    paginate_by = 50

    def get_queryset(self):
        try:
            year = int(self.kwargs.get("rok"))
        except (ValueError, TypeError) as e:
            raise Http404("Nieprawidłowy rok") from e

        # Kolumna ``rok`` to ``integer`` — większa liczba i tak niczego nie
        # znajdzie, a w zapytaniu skończyłaby się błędem bazy (500).
        if year > MAKS_INTEGER_W_BAZIE:
            raise Http404("Nieprawidłowy rok")

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        qs = scope_rekord_do_uczelni(
            wyklucz_ukryte_statusy(
                Rekord.objects.filter(rok=year), self.request, uczelnia=uczelnia
            ),
            uczelnia,
        )

        # Rok spoza typowego zakresu (np. literówka „212" w danych) wpuszczamy
        # tylko, gdy są z niego rekordy — ``lata.html`` linkuje każdy rok
        # z bazy. Pozostałe takie lata to 404, jak dotychczas (nie mnożymy
        # pustych stron ani wpisów w ``cache_publiczny``).
        if not (ROK_MIN <= year <= ROK_MAX) and not qs.exists():
            raise Http404("Nieprawidłowy rok")

        return qs.order_by("-ostatnio_zmieniony")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        year = int(self.kwargs.get("rok"))
        context["year"] = year

        # Navigation to previous/next year (jedno zapytanie zamiast dwoch EXISTS)
        context["prev_year"] = None
        context["next_year"] = None

        uczelnia = Uczelnia.objects.get_for_request(self.request)
        sasiednie_lata = set(
            scope_rekord_do_uczelni(
                wyklucz_ukryte_statusy(
                    Rekord.objects.filter(rok__in=(year - 1, year + 1)),
                    self.request,
                    uczelnia=uczelnia,
                ),
                uczelnia,
            )
            .values_list("rok", flat=True)
            .distinct()
        )
        if year - 1 in sasiednie_lata:
            context["prev_year"] = year - 1
        if year + 1 in sasiednie_lata:
            context["next_year"] = year + 1

        # Paginator ListView policzyl juz COUNT dla tego roku (queryset jest
        # juz zawezony do uczelni) — nie liczymy drugi raz.
        context["total_count"] = context["paginator"].count
        context["seo"] = self._seo(year, context)

        return context

    def _seo(self, year, context):
        strona = context["page_obj"]
        sciezka_roku = sciezka = reverse("bpp:browse_rok", args=(year,))
        numer_strony = ""
        if strona.number > 1:
            sciezka += f"?page={strona.number}"
            numer_strony = " " + _("(strona %(numer)s z %(stron)s)") % {
                "numer": strona.number,
                "stron": strona.paginator.num_pages,
            }
        return _seo_kolekcji(
            self.request,
            tytul=_("Publikacje z roku %(year)s") % {"year": year} + numer_strony,
            wstep=_("Lista publikacji naukowych z roku %(year)s") % {"year": year}
            + numer_strony,
            publikacji=context["total_count"],
            sciezka=sciezka,
            okruszki=[
                (_("Przeglądaj wg roku"), reverse("bpp:browse_lata")),
                (_("Rok %(year)s") % {"year": year}, sciezka_roku),
            ],
            liczba=context["total_count"],
            # Ten sam queryset co w szablonie — wiersze czytane raz.
            pozycje=[
                (
                    numer,
                    czysty_tekst(rekord.tytul_oryginalny),
                    self._sciezka_rekordu(rekord),
                )
                for numer, rekord in enumerate(
                    context["publications"], start=strona.start_index()
                )
            ],
        )

    @staticmethod
    def _sciezka_rekordu(rekord):
        """Adres kanoniczny rekordu (``get_absolute_url`` przekierowuje)."""
        if rekord.slug:
            return reverse("bpp:browse_praca_by_slug", args=(rekord.slug,))
        return rekord.get_absolute_url()
