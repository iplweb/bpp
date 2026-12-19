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


@app.task
def przelicz_kolekcje_wyslanych(przeliczenie_id):
    """Zadanie w tle: uzgodnij kolekcje zmapowane (reguły kolekcji) dla
    rekordów już wysłanych do DSpace — bez ponownej wysyłki metadanych."""
    import logging

    from django.utils import timezone

    from dspace_api.client import DSpaceClient
    from dspace_api.models import Przeliczenie_Kolekcji_DSpace, Regula_Kolekcji_DSpace
    from dspace_api.reguly import przelicz_wyslany, wyslane_do_przeliczenia

    logger = logging.getLogger(__name__)
    STATUS = Przeliczenie_Kolekcji_DSpace.STATUS

    p = Przeliczenie_Kolekcji_DSpace.objects.select_related("uczelnia").get(
        pk=przeliczenie_id
    )
    if p.status != STATUS.OCZEKUJE:
        return  # ponownie dostarczone zadanie
    p.status = STATUS.TRWA
    p.save(update_fields=["status"])
    try:
        reguly = None
        if p.reguly:
            reguly = list(
                Regula_Kolekcji_DSpace.objects.filter(
                    pk__in=p.reguly, uczelnia=p.uczelnia
                )
            )
        wyslane = wyslane_do_przeliczenia(p.uczelnia, reguly)
        p.do_przeliczenia = len(wyslane)
        p.save(update_fields=["do_przeliczenia"])

        client = DSpaceClient(p.uczelnia)
        client.authenticate()
        for sent in wyslane:
            try:
                dodano, usunieto = przelicz_wyslany(client, sent)
            except Exception as e:
                # Pętla po rekordach ma iść dalej: błąd jednego rekordu jest
                # logowany z tracebackiem, liczony i zapisany w przebiegu.
                logger.exception(
                    "DSpace: przeliczenie kolekcji rekordu %s (SentToDSpace %s) "
                    "nie powiodło się",
                    sent.object_id,
                    sent.pk,
                )
                p.bledy += 1
                p.blad = f"Ostatni błąd (SentToDSpace {sent.pk}): {e}"
            else:
                p.dodano += dodano
                p.usunieto += usunieto
            p.przeliczono += 1
            p.save(update_fields=["przeliczono", "dodano", "usunieto", "bledy", "blad"])
        p.status = STATUS.ZAKONCZONE
        p.zakonczono = timezone.now()
        p.save(update_fields=["status", "zakonczono"])
    except Exception as e:
        capture_exception()
        p.status = STATUS.BLAD
        p.blad = str(e)
        p.zakonczono = timezone.now()
        p.save(update_fields=["status", "blad", "zakonczono"])
        raise


#: Ponowienia przy niedostępnym DSpace: 1, 2, 4, 8, 16 min (łącznie ~0,5 h).
WYCOFANIE_MAX_PONOWIEN = 5
WYCOFANIE_PIERWSZE_OPOZNIENIE = 60


@app.task(bind=True, ignore_result=True, max_retries=WYCOFANIE_MAX_PONOWIEN)
def synchronizuj_wycofanie_w_dspace(self, sent_id):
    """Kosz BPP → wycofanie itemu w DSpace, przywrócenie → reinstate.

    Gdy DSpace nie odpowiada albo odrzuca żądanie, task ponawia się
    z rosnącym opóźnieniem; po ostatniej próbie błąd idzie do zgłaszania
    błędów, a jego treść zostaje w ``SentToDSpace.blad_wycofania``."""
    from dspace_api.client import BLEDY_DSPACE
    from dspace_api.wycofanie import synchronizuj_wycofanie

    try:
        synchronizuj_wycofanie(sent_id)
    except BLEDY_DSPACE as e:
        if self.request.retries >= self.max_retries:
            capture_exception()
            raise
        raise self.retry(
            exc=e, countdown=WYCOFANIE_PIERWSZE_OPOZNIENIE * 2**self.request.retries
        ) from e
