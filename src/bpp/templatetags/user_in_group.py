from django import template

from bpp.permissions import moze_wprowadzac_dane

register = template.Library()


@register.filter(name="has_group")
def has_group(user, group_name):
    """Czy ``user`` należy do grupy o nazwie ``group_name``.

    Anonim nie należy do żadnej grupy — bez zapytania. Dla zalogowanego
    porównujemy nazwy grup użytkownika, zamiast przy każdym użyciu filtra
    pobierać ``Group`` po nazwie (szablony strony publicznej wołają go
    kilka razy na stronę). Brak grupy o tej nazwie daje ``False`` — dawniej
    ``Group.DoesNotExist`` wywracał render.
    """
    if user is None or not user.is_authenticated:
        return False
    return any(group.name == group_name for group in user.cached_groups)


@register.filter(name="moze_wprowadzac_dane")
def moze_wprowadzac_dane_filter(user):
    """True, gdy ``user`` ma uprawnienia redaktorskie (superuser lub grupa
    „wprowadzanie danych") — ta sama bramka, co w
    ``WprowadzanieDanychRequiredMixin``. Do ukrywania linków do widoków,
    które innym użytkownikom zwróciłyby 403."""
    if user is None:
        return False
    return moze_wprowadzac_dane(user)
