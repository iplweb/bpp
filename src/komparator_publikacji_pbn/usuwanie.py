"""„Usuń w BPP” w komparatorze publikacji PBN (FD#744): pole jest puste
w PBN, a wypełnione w BPP — redaktor może je wyczyścić jednym kliknięciem,
z wpisem w historii rekordu, zamiast robić to ręcznie w formularzu."""

from django.conf import settings
from django.core.exceptions import FieldDoesNotExist
from django.db import models, transaction
from django.utils import translation
from django.utils.translation import gettext

from bpp.wersjonowanie import zmiana_rekordu
from importer_publikacji.wzbogacanie import zrodla
from importer_publikacji.wzbogacanie.blokada import zablokuj_rekord
from importer_publikacji.wzbogacanie.pola import BRAK_W_ZRODLE, porownaj


def pole_do_usuniecia(rekord, wiersz):
    """Pole rekordu, które „usuń w BPP” może wyczyścić dla wiersza
    porównania, albo ``None``. Tylko zwykłe pole tekstowe (np. ISSN, DOI,
    strony, adres WWW), puste w PBN, a wypełnione w BPP. Słowa kluczowe,
    streszczenia i pola słownikowe (np. język) czyści się w rekordzie."""
    if wiersz.status != BRAK_W_ZRODLE or wiersz.uwaga:
        # Z ``uwaga``: wartość jest w BPP albo w PBN w polu bliźniaczym.
        return None
    try:
        pole = rekord._meta.get_field(wiersz.klucz)
    except FieldDoesNotExist:
        return None
    if (
        not isinstance(pole, (models.CharField, models.TextField))
        or not pole.blank
        or pole.choices
        or not getattr(rekord, pole.name)
    ):
        return None
    return pole


def usun_w_bpp(request, model_admin, rekord_id, dane, wersja, pola, wybor):
    """Wyczyść w rekordzie pole wskazane przez ``wybor`` (``klucz:token``
    z listy). Pod blokadą rekordu sprawdza, że to ta sama publikacja i wersja
    w PBN i że wartości są nadal takie, jak na liście (token). Zwraca
    ``(etykieta, "")`` po usunięciu albo ``("", powód)``."""
    klucz, _, token = wybor.partition(":")
    zmieniony = gettext(
        "Nic nie zmieniono: rekord albo dane w PBN zmieniły się od "
        "wyświetlenia listy — przelicz porównanie."
    )
    with transaction.atomic():
        obj = model_admin._wzbogacany_rekord(request, rekord_id, zrodla.PBN)
        zablokuj_rekord(obj)
        obj = model_admin._wzbogacany_rekord(request, rekord_id, zrodla.PBN)
        if zrodla.identyfikator(obj, zrodla.PBN, wersja) != request.POST.get(
            "zrodlo_id"
        ):
            return "", zmieniony
        wiersz = next(
            (w for w in porownaj(obj, dane.publikacja, pola=pola) if w.klucz == klucz),
            None,
        )
        if wiersz is None or wiersz.token != token:
            return "", zmieniony
        pole = pole_do_usuniecia(obj, wiersz)
        if pole is None:
            return "", gettext(
                "Tego pola nie da się usunąć z listy — popraw je w rekordzie."
            )
        # Historia rekordu zawsze po polsku (FD#745).
        with translation.override(settings.LANGUAGE_CODE):
            komentarz = (
                "Usunięto w komparatorze PBN (w PBN to pole jest puste): "
                f"{wiersz.etykieta}"
            )
        with zmiana_rekordu(request.user, obj, komentarz):
            # Pusta wartość jak z formularza rekordu: None tylko w polu null.
            setattr(obj, pole.name, None if pole.null else "")
            kolumny = [pole.name]
            try:
                obj._meta.get_field("ostatnio_zmieniony")
                kolumny.append("ostatnio_zmieniony")
            except FieldDoesNotExist:
                pass  # model bez daty ostatniej zmiany
            obj.save(update_fields=kolumny)
    return wiersz.etykieta, ""
