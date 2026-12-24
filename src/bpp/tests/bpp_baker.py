from model_bakery import baker

#: Ile razy najwyżej losujemy wartość pola od nowa (patrz ``generate_value``).
_PROB_LOSOWANIA = 20


class BPP_Baker(baker.Baker):
    def get_fields(self):
        # Model Bakery nie może podawać tych parametrów dla modeli MPTT
        # https://stackoverflow.com/questions/32267084/model-mommy-breaks-django-mptt

        return [
            field
            for field in super(BPP_Baker, self).get_fields()
            if field.name not in ["lft", "rght"]
        ]

    def generate_value(self, field, commit=True, _full_clean=False):
        # Losowy tekst z bakera (setki liter tytułu, nazwy, skrótu) potrafi
        # zawierać „csrf” — przy kilkuset losowych znakach na stronie zdarza
        # się to w ok. 0,75% renderów. Bezpiecznik cache'a publicznego
        # (``_ZAWIERA_CSRF``) celowo nie zapisuje wtedy strony, więc testy
        # oczekujące ``X-BPP-Cache: HIT`` padały losowo. Taką wartość
        # losujemy od nowa.
        from bpp.views.cache_publiczny import _ZAWIERA_CSRF

        zakazany = _ZAWIERA_CSRF.decode()
        wartosc = super().generate_value(field, commit, _full_clean)
        for _ in range(_PROB_LOSOWANIA):
            if not isinstance(wartosc, str) or zakazany not in wartosc.lower():
                break
            wartosc = super().generate_value(field, commit, _full_clean)
        return wartosc
