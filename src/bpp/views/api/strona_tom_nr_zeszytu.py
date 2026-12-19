from braces.views import LoginRequiredMixin
from django.http.response import JsonResponse
from django.views.generic.base import View

from bpp.models.abstract import parse_informacje, strony_do_pola_strony
from import_common.normalization import normalize_numer_zeszytu


class StronaTomNrZeszytuView(LoginRequiredMixin, View):
    def post(self, request, *args, **kw):
        szczegoly = request.POST.get("s", "").strip()
        informacje = request.POST.get("i", "").strip()

        tom = parse_informacje(informacje, "tom")
        # „0” to tryb ciągły, nie numer zeszytu (FD#742).
        nr_zeszytu = normalize_numer_zeszytu(parse_informacje(informacje, "numer"))

        return JsonResponse(
            {
                # Sam numer artykułu („e01726178”) to nie strony — pole
                # „Strony” zostaje puste (FD#742).
                "strony": strony_do_pola_strony(szczegoly),
                "tom": tom,
                "nr_zeszytu": nr_zeszytu,
            }
        )
