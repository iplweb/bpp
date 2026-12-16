from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import JSONField
from django.utils import timezone


class SentToDSpaceManager(models.Manager):
    def get_for_rec(self, rec, uczelnia):
        return self.get(
            object_id=rec.pk,
            content_type=ContentType.objects.get_for_model(rec),
            uczelnia=uczelnia,
        )

    def check_if_upload_needed(self, rec, uczelnia, data: dict, bitstream_ids=None):
        try:
            sd = self.get_for_rec(rec, uczelnia)
            # Wpis bez UUID (np. {id: None} po odrzuconym kiedyś uploadzie)
            # to plik niewysłany — nie może uchodzić za zgodny.
            wyslane = {k for k, v in (sd.bitstreams or {}).items() if v}
            pliki_zgodne = bitstream_ids is None or wyslane == {
                str(i) for i in bitstream_ids
            }
            if sd.data_sent == data and sd.submitted_successfully and pliki_zgodne:
                return False
        except SentToDSpace.DoesNotExist:
            pass
        return True

    def create_or_update_before_upload(self, rec, uczelnia, data: dict):
        try:
            sd = self.get_for_rec(rec, uczelnia)
            sd.submitted_successfully = False
            sd.submitted_at = timezone.now()
            sd.api_response_status = ""
            sd.exception = ""
            sd.data_sent = data
            sd.save()
            return sd
        except SentToDSpace.DoesNotExist:
            return self.create(
                object=rec,
                uczelnia=uczelnia,
                data_sent=data,
                submitted_successfully=False,
                submitted_at=timezone.now(),
            )

    def mark_as_successful(
        self,
        rec,
        uczelnia,
        dspace_uuid=None,
        api_response_status="",
        bitstreams=None,
        dspace_handle=None,
        mapped_collections=None,
    ):
        sd = self.get_for_rec(rec, uczelnia)
        sd.submitted_successfully = True
        # To, co BPP wysłało tym eksportem, jest teraz w DSpace — baza
        # porównania przy następnej aktualizacji (wykrywanie zmian w DSpace).
        sd.data_sent_successfully = sd.data_sent
        sd.konflikt = None
        sd.dspace_uuid = dspace_uuid
        sd.api_response_status = api_response_status
        sd.exception = ""
        if bitstreams is not None:
            sd.bitstreams = bitstreams
        if dspace_handle is not None:
            sd.dspace_handle = dspace_handle
        if mapped_collections is not None:
            sd.mapped_collections = mapped_collections
        sd.save()

    def mark_as_failed(
        self,
        rec,
        uczelnia,
        exception="",
        api_response_status="",
        bitstreams=None,
        mapped_collections=None,
        metadane_zapisane=False,
        dspace_uuid=None,
        dspace_handle=None,
    ):
        """``dspace_uuid``/``dspace_handle`` — item zdążył powstać w DSpace
        (``create_item`` się udał, błąd przyszedł później): zapisujemy jego
        identyfikatory, żeby następny eksport zaktualizował ten sam item
        zamiast tworzyć drugi. ``None`` — nie ruszamy zapisanych wartości.

        ``metadane_zapisane`` — metadane itemu zdążyły się zapisać
        w DSpace (błąd przyszedł później, np. przy plikach): wysłane dane są
        już w DSpace, więc stają się bazą porównania jak po udanym eksporcie
        — inaczej następna aktualizacja wzięłaby je za zmianę w DSpace."""
        sd = self.get_for_rec(rec, uczelnia)
        sd.submitted_successfully = False
        if metadane_zapisane:
            sd.data_sent_successfully = sd.data_sent
            sd.konflikt = None
        sd.exception = str(exception) if exception else ""
        sd.api_response_status = api_response_status
        if dspace_uuid is not None:
            sd.dspace_uuid = dspace_uuid
        if dspace_handle is not None:
            sd.dspace_handle = dspace_handle
        if bitstreams is not None:
            sd.bitstreams = bitstreams
        if mapped_collections is not None:
            sd.mapped_collections = mapped_collections
        sd.save()

    def zapisz_konflikt(self, rec, uczelnia, pola):
        """Zapamiętaj konflikt: w DSpace zmieniono pola, którymi zarządza
        BPP, więc aktualizacja itemu została wstrzymana. ``pola`` — wynik
        ``dspace_api.konflikty.roznice``. Nie zmienia ``data_sent`` ani stanu
        wysyłki — konflikt to nie próba wysyłki."""
        sd = self.get_for_rec(rec, uczelnia)
        sd.konflikt = {"wykryto": timezone.now().isoformat(), "pola": pola}
        sd.save(update_fields=["konflikt", "last_updated_on"])
        return sd


class SentToDSpace(models.Model):
    content_type = models.ForeignKey(
        "contenttypes.ContentType", on_delete=models.CASCADE
    )
    object_id = models.PositiveIntegerField(db_index=True)
    object = GenericForeignKey()

    uczelnia = models.ForeignKey("bpp.Uczelnia", on_delete=models.CASCADE)

    dspace_uuid = models.UUIDField("UUID itemu w DSpace", null=True, blank=True)
    dspace_handle = models.CharField(
        "Handle itemu w DSpace",
        max_length=255,
        blank=True,
        default="",
        help_text="Trwały identyfikator (np. 11089/1234) — podstawa linku do "
        "rekordu w repozytorium.",
    )
    bitstreams = JSONField("Bitstreamy (element_id → uuid)", default=dict, blank=True)
    mapped_collections = JSONField(
        "Kolekcje zmapowane (reguły)",
        default=dict,
        blank=True,
        help_text="UUID kolekcji → „bpp” (zmapował BPP z reguły kolekcji; "
        "BPP odmapuje ją, gdy reguła przestanie pasować) albo „obca” "
        "(była już zmapowana w DSpace — BPP jej nie rusza).",
    )
    data_sent = JSONField("Wysłane dane")
    data_sent_successfully = JSONField(
        "Dane wysłane ostatnim udanym eksportem",
        null=True,
        blank=True,
        help_text="Metadane, które BPP zapisało w DSpace przy ostatnim udanym "
        "eksporcie. Przy aktualizacji BPP porównuje z nimi bieżący stan itemu "
        "w DSpace, żeby nie nadpisać zmian wprowadzonych w repozytorium.",
    )
    konflikt = JSONField(
        "Konflikt ze zmianami w DSpace",
        null=True,
        blank=True,
        help_text="Pola, które ktoś zmienił w DSpace po ostatniej wysyłce "
        "z BPP: co BPP wysłało, co jest w DSpace i co BPP chce wysłać. "
        "Dopóki konflikt trwa, BPP nie aktualizuje itemu; nadpisanie wymaga "
        "potwierdzenia w panelu administracyjnym.",
    )
    submitted_successfully = models.BooleanField(
        "Wysłano pomyślnie", default=False, db_index=True
    )
    submitted_at = models.DateTimeField("Data wysyłki", null=True, blank=True)
    exception = models.TextField("Kod błędu", blank=True, default="")
    api_response_status = models.TextField(
        "Status odpowiedzi API", blank=True, default=""
    )
    last_updated_on = models.DateTimeField("Data operacji", auto_now=True)

    # Kosz BPP → item wycofany (withdrawn) w DSpace; przywrócenie z kosza
    # → przywrócony (reinstate). Patrz ``dspace_api/wycofanie.py``.
    wycofany = models.BooleanField(
        "Wycofany z repozytorium",
        default=False,
        db_index=True,
        help_text="Praca trafiła do kosza w BPP, więc item w DSpace został "
        "wycofany (withdrawn).",
    )
    wycofany_at = models.DateTimeField("Data wycofania", null=True, blank=True)
    blad_wycofania = models.TextField(
        "Błąd wycofania / przywrócenia",
        blank=True,
        default="",
        help_text="Ostatni błąd rozmowy z DSpace przy wycofywaniu albo "
        "przywracaniu itemu. Pusty, gdy ostatnia próba się udała.",
    )

    objects = SentToDSpaceManager()

    class Meta:
        verbose_name = "Informacja o wysłaniu do DSpace"
        verbose_name_plural = "Informacje o wysłaniu do DSpace"
        unique_together = (("content_type", "object_id", "uczelnia"),)

    def __str__(self):
        status = "OK" if self.submitted_successfully else "ERR"
        return (
            f"DSpace[{self.uczelnia_id}] rekord "
            f"({self.content_type_id},{self.object_id}) — {status}"
        )

    @property
    def baza_porownania(self):
        """Metadane, które według BPP są w DSpace w polach zarządzanych.

        Rekordy wysłane przed wprowadzeniem ``data_sent_successfully`` nie
        mają go — wtedy bazą jest ``data_sent`` (dane ostatniej próby; gdy
        próba się nie udała, mogą nie odpowiadać DSpace — wówczas różnica
        wyjdzie jako konflikt do potwierdzenia, nigdy jako ciche
        nadpisanie)."""
        if self.data_sent_successfully is not None:
            return self.data_sent_successfully
        return self.data_sent or {}
