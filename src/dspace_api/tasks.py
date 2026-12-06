from django.apps import apps

from bpp.zglaszanie_bledow import capture_exception
from django_bpp.celery_tasks import app
from dspace_api.eksport import eksportuj_rekord


@app.task
def queue_dspace_export_batch(app_label, model_name, record_ids, user_id=None):
    model = apps.get_model(app_label, model_name)
    for rec in model.objects.filter(id__in=record_ids):
        try:
            eksportuj_rekord(rec)
        except Exception:
            capture_exception()
            raise


@app.task
def wyszukaj_odpowiedniki_w_dspace(dopasowanie_id):
    """Zadanie w tle: przeszukaj repozytorium DSpace uczelni i zapisz
    propozycje odpowiedników rekordów BPP (FD#658)."""
    from django.utils import timezone

    from dspace_api.models import Dopasowanie_DSpace
    from dspace_api.odpowiedniki import przeszukaj

    dopasowanie = Dopasowanie_DSpace.objects.select_related("uczelnia").get(
        pk=dopasowanie_id
    )
    if dopasowanie.status != Dopasowanie_DSpace.STATUS.OCZEKUJE:
        # Ponownie dostarczone zadanie albo przebieg odrzucony przy zapisie —
        # nie przeszukujemy drugi raz.
        return
    try:
        przeszukaj(dopasowanie)
    except Exception as e:
        capture_exception()
        dopasowanie.status = Dopasowanie_DSpace.STATUS.BLAD
        dopasowanie.blad = str(e)
        dopasowanie.zakonczono = timezone.now()
        dopasowanie.save()
        raise
