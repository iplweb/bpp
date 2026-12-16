"""Odbiorniki sygnałów deduplikatora autorów."""

from django.db.models import Q


def usun_pary_autora_z_kosza(sender, instance, **kwargs):
    """Autor w koszu → usuń jego oczekujące pary kandydatów.

    Autor jest usuwany miękko, więc ``CASCADE`` na ``DuplicateCandidate`` nie
    zadziała, jak działało przy twardym usuwaniu. Bez tego para z autorem
    z kosza zostaje na liście duplikatów, a jej scalenie kończy się
    komunikatem „Nie znaleziono autora” (GlitchTip BPP-52). Dotyczy scalania,
    przycisku „Usuń autora” i kosza w adminie. Para scalona ma już status
    „scalony” (``oznacz_pary_jako_scalone``), więc zostaje.
    """
    from deduplikator_autorow.models import DuplicateCandidate

    DuplicateCandidate.objects.filter(
        status=DuplicateCandidate.Status.PENDING,
    ).filter(Q(main_autor=instance) | Q(duplicate_autor=instance)).delete()
