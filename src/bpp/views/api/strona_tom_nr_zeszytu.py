from braces.views import LoginRequiredMixin
from django.http.response import JsonResponse
from django.views.generic.base import View

from bpp.models.abstract import (
    jest_numerem_artykulu,
    parse_informacje,
    wez_zakres_stron,
)


class StronaTomNrZeszytuView(LoginRequiredMixin, View):
    def post(self, request, *args, **kw):
        szczegoly = request.POST.get("s", "").strip()
        informacje = request.POST.get("i", "").strip()

        tom = parse_informacje(informacje, "tom")
        nr_zeszytu = parse_informacje(informacje, "numer")

        # Sam numer artykułu („e01726178”) to nie strony — pole „Strony”
        # zostaje puste (FD#742).
        strony = None
        if not jest_numerem_artykulu(szczegoly):
            strony = wez_zakres_stron(szczegoly)

        return JsonResponse(
            {
                "strony": strony,
                "tom": tom,
                "nr_zeszytu": nr_zeszytu,
            }
        )
