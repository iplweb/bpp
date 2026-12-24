"""Podpowiedzi angielskich słów kluczowych dla formularzy redagowania."""

from braces.views import StaffuserRequiredMixin
from django.db import connection
from django.http import JsonResponse
from django.views import View

MIN_ZNAKOW = 2
LIMIT = 15

# Najpierw słowa zaczynające się od szukanego tekstu, potem najczęstsze.
# Pozycje ze średnikiem to dawne listy sklejone w jedno słowo — nie
# podpowiadamy ich.
_SQL = """
SELECT slowo
FROM (
    SELECT unnest(slowa_kluczowe_eng) AS slowo
    FROM bpp_rekord_mat WHERE slowa_kluczowe_eng IS NOT NULL
    UNION ALL
    SELECT unnest(slowa_kluczowe_eng)
    FROM bpp_projekt WHERE slowa_kluczowe_eng IS NOT NULL
) AS slowa
WHERE UPPER(slowo) LIKE UPPER(%(zawiera)s) AND POSITION(';' IN slowo) = 0
GROUP BY slowo
ORDER BY UPPER(slowo) LIKE UPPER(%(zaczyna)s) DESC, COUNT(*) DESC, slowo
LIMIT %(limit)s
"""


def podpowiedz_slowa_eng(szukane):
    """Słowa użyte już w publikacjach i projektach, zawierające ``szukane``."""
    szukane = szukane.replace("\x00", "").strip()
    if len(szukane) < MIN_ZNAKOW:
        return []
    wzorzec = connection.ops.prep_for_like_query(szukane)
    with connection.cursor() as cursor:
        cursor.execute(
            _SQL,
            {"zawiera": f"%{wzorzec}%", "zaczyna": f"{wzorzec}%", "limit": LIMIT},
        )
        return [slowo for (slowo,) in cursor.fetchall()]


class SlowaKluczoweEngPodpowiedzi(StaffuserRequiredMixin, View):
    raise_exception = True

    def get(self, request):
        return JsonResponse({"slowa": podpowiedz_slowa_eng(request.GET.get("q", ""))})
