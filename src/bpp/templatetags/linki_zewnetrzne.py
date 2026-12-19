"""Tagi karty „Linki zewnętrzne” na stronie pracy (FD#707)."""

from django import template
from django.utils.translation import gettext

from bpp.linki_zewnetrzne import (
    DOMYSLNA_ETYKIETA_REPOZYTORIUM,
    KLUCZ_DANE_BADAWCZE,
    KLUCZ_DOI,
    KLUCZ_PBN,
    KLUCZ_PMC,
    KLUCZ_PROFIL_INSTYTUCJI,
    KLUCZ_PUBMED,
    KLUCZ_REPOZYTORIUM,
    KLUCZ_WWW,
    kolejnosc_widocznych,
)
from bpp.templatetags.prace import _uczelnia_albo_none, link_do_pi

register = template.Library()


def _uczelnia_ogladajacego(context):
    """Uczelnia z kontekstu; gdy jej brak — jedyna uczelnia w systemie."""
    uczelnia = _uczelnia_albo_none(context.get("uczelnia"))
    if uczelnia is not None:
        return uczelnia
    from bpp.models import Uczelnia

    return Uczelnia.objects.get_single_uczelnia_or_none()


@register.simple_tag(takes_context=True)
def linki_zewnetrzne_do_pokazania(context, praca, repo_links):
    """Klucze linków, które praca ma i które uczelnia pokazuje — w kolejności.

    Użycie: ``{% linki_zewnetrzne_do_pokazania praca repo_links as linki %}``.
    Pusta lista = karta „Linki zewnętrzne” się nie pokazuje (także gdy
    administrator ukrył wszystkie linki, które ta praca ma)."""
    uczelnia = _uczelnia_ogladajacego(context)
    konfiguracja = getattr(uczelnia, "kolejnosc_linkow_zewnetrznych", None)

    request = context.get("request")
    user = getattr(request, "user", None)
    zalogowany = user is not None and not user.is_anonymous

    def jest(klucz):
        if klucz == KLUCZ_PBN:
            return bool(getattr(praca, "pbn_uid_id", None))
        if klucz == KLUCZ_PROFIL_INSTYTUCJI:
            return zalogowany and bool(link_do_pi(praca, context.get("uczelnia")))
        if klucz == KLUCZ_DOI:
            return bool(getattr(praca, "doi", None))
        if klucz == KLUCZ_PUBMED:
            return bool(getattr(praca, "pubmed_id", None))
        if klucz == KLUCZ_PMC:
            return bool(getattr(praca, "pmc_id", None))
        if klucz == KLUCZ_WWW:
            return bool(
                getattr(praca, "public_www", None) or getattr(praca, "www", None)
            )
        if klucz == KLUCZ_DANE_BADAWCZE:
            return bool(getattr(praca, "dane_badawcze", None))
        if klucz == KLUCZ_REPOZYTORIUM:
            return bool(repo_links)
        return False

    return [k for k in kolejnosc_widocznych(konfiguracja) if jest(k)]


@register.filter
def etykieta_linku_repozytorium(uczelnia):
    """Etykieta linku do repozytorium danej uczelni (FD#707)."""
    return (
        getattr(uczelnia, "etykieta_linku_repozytorium", "")
        # Domyślna etykieta w języku strony; własną uczelni pokazujemy
        # tak, jak ją wpisano (FD 669).
        or gettext(DOMYSLNA_ETYKIETA_REPOZYTORIUM)
    )


@register.filter
def podpis_linku_repozytorium(uczelnia):
    """Tekst pod etykietą linku do repozytorium; domyślnie nazwa uczelni."""
    return getattr(uczelnia, "podpis_linku_repozytorium", "") or str(uczelnia)


@register.filter
def doklej(poczatek, koniec):
    """Sklej dwa napisy (``add`` nie skleja napisu z liczbą, np. PubMed ID)."""
    return f"{poczatek}{koniec}"
