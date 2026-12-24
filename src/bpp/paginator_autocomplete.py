"""Stronicowanie pól autouzupełniania (select2) BEZ ``COUNT(*)``.

django-autocomplete-light podaje wyniki po 10 i do przewijania potrzebuje
tylko odpowiedzi „czy jest kolejna strona” (``page_obj.has_next()``).
Zwykły ``Paginator`` Django ustala to z liczby stron, czyli ``COUNT(*)`` na
całym zapytaniu — przy każdym kliknięciu w pole i każdej wpisanej literze.
Na dużych tabelach (np. publikacje z PBN) to liczenie było prawie całym
czasem odpowiedzi: na milionie wierszy ``COUNT`` 284 ms, pobranie 10
wierszy 1 ms.

Tu zamiast liczyć pobieramy o jeden wiersz więcej, niż mieści strona: jeśli
przyszedł, kolejna strona istnieje.

Podpinane globalnie w ``bpp.apps.BppConfig.ready`` jako
``dal.views.BaseQuerySetView.paginator_class`` — dotyczy więc wszystkich
widoków autouzupełniania naraz, także z innych aplikacji.
"""

from django.core.paginator import EmptyPage, Page, PageNotAnInteger, Paginator


class StronaBezLiczenia(Page):
    """Strona, która wie, czy jest następna, bez znajomości liczby stron."""

    def __init__(self, object_list, number, paginator, ma_nastepna):
        super().__init__(object_list, number, paginator)
        self._ma_nastepna = ma_nastepna

    def has_next(self):
        return self._ma_nastepna

    def next_page_number(self):
        if not self._ma_nastepna:
            raise EmptyPage("To jest ostatnia strona")
        return self.number + 1

    def end_index(self):
        return (self.number - 1) * self.paginator.per_page + len(self.object_list)


class PaginatorBezLiczenia(Paginator):
    """``Paginator`` bez ``COUNT(*)`` — patrz docstring modułu.

    Nie znamy liczby stron, więc ``count``/``num_pages`` nie są tu
    używane przez nikogo (DAL pyta wyłącznie o ``has_next``). Gdyby ktoś
    ich jednak użył, dostanie wartości z klasy bazowej — czyli z ``COUNT``.
    """

    def validate_number(self, number):
        try:
            if isinstance(number, float) and not number.is_integer():
                raise ValueError
            number = int(number)
        except (TypeError, ValueError) as e:
            raise PageNotAnInteger("Numer strony nie jest liczbą całkowitą") from e
        if number < 1:
            raise EmptyPage("Numer strony mniejszy niż 1")
        return number

    def page(self, number):
        number = self.validate_number(number)
        poczatek = (number - 1) * self.per_page
        wiersze = list(self.object_list[poczatek : poczatek + self.per_page + 1])
        if not wiersze and number > 1:
            raise EmptyPage("Ta strona nie zawiera wyników")
        ma_nastepna = len(wiersze) > self.per_page
        return StronaBezLiczenia(wiersze[: self.per_page], number, self, ma_nastepna)
