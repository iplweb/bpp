from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def akcje_zwracajace_plik(context):
    """Nazwy akcji listy oznaczonych ``zwraca_plik = True`` (rozdzielone spacją)."""
    akcje = context["cl"].model_admin.get_actions(context["request"])
    return " ".join(
        nazwa
        for nazwa, (funkcja, *_) in akcje.items()
        if getattr(funkcja, "zwraca_plik", False)
    )
