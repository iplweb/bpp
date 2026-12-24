"""Kto widzi które osiągnięcia artystyczne.

* Strona autora (publiczna): zaakceptowane i oznaczone „widoczne publicznie”.
* Raport pracownika: zaakceptowane; ukryte tylko dla zespołu redakcji
  i samego autora (konto powiązane z autorem i potwierdzone) — raport bywa
  dostępny także dla innych osób.
"""

from .models import Osiagniecie_Artystyczne


def moze_widziec_ukryte(request, autor):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return False
    if user.is_staff:
        return True
    return (
        getattr(user, "autor_id", None) == autor.pk
        and getattr(user, "autor_potwierdzony", False) is True
    )


def _z_relacjami(qs):
    return qs.select_related(
        "dyscyplina",
        "rodzaj",
        "typ",
        "zasieg",
        "kraj_realizacji",
        "kraj_upublicznienia",
    ).prefetch_related("autorzy_set__autor", "nagrody", "kolekcje", "linki")


def osiagniecia_do_profilu(autor):
    return _z_relacjami(
        Osiagniecie_Artystyczne.objects.publiczne().autora(autor).po_roku()
    )


def osiagniecia_do_raportu(request, autor, od_roku, do_roku):
    qs = Osiagniecie_Artystyczne.objects.zaakceptowane().autora(autor)
    if not moze_widziec_ukryte(request, autor):
        qs = qs.filter(widoczne_publicznie=True)
    return _z_relacjami(qs.w_latach(od_roku, do_roku).po_roku())
