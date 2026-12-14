"""Pełny rekord BPP w Dublin Core — jak „Pokaż pełny rekord” w DSpace."""

from dspace_api.adapters import adapter_for
from dspace_api.pola import mapowanie_pol_dla


def wiersze_dublin_core(rec, uczelnia=None):
    """Wiersze ``(pole, wartość)`` metadanych Dublin Core rekordu.

    Metadane powstają tym samym adapterem i mapowaniem pól uczelni, co przy
    wysyłce do DSpace, więc strona pokazuje dokładnie to, co trafiłoby do
    repozytorium. Pola posortowane alfabetycznie (jak w DSpace), wartości
    jednego pola w kolejności z adaptera."""
    if rec is None or getattr(rec, "pk", None) is None:
        return []
    domyslny_jezyk = getattr(uczelnia, "dspace_domyslny_jezyk_dc", "") or "pl"
    try:
        adapter = adapter_for(rec, domyslny_jezyk=domyslny_jezyk, uczelnia=uczelnia)
    except ValueError:
        return []  # model bez adaptera DSpace — nie ma czego pokazać
    metadane = adapter.to_dspace_dict(mapowanie_pol_dla(uczelnia))
    return [
        (pole, wpis["value"]) for pole in sorted(metadane) for wpis in metadane[pole]
    ]
