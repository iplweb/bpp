"""Osoby z dyscypliną w BPP, których nie ma w POL-on: „zostaw bez zmian”
i „zakończ zatrudnienie” z listy wyników importu z API."""

from datetime import date

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from bpp.models import Autor, Autor_Jednostka
from bpp.wersjonowanie import zmiana_rekordu

from .cofanie import migawka, zarejestruj
from .models import DecyzjaSpozaPolon, ZapisWybranychOsob


def zostaw_bez_zmian(imp, user, autorzy, powod):
    """Zapamiętaj, że osoby sprawdzono. Zwraca ich liczbę."""
    ile = 0
    for autor in autorzy:
        _, nowa = DecyzjaSpozaPolon.objects.get_or_create(
            autor=autor,
            uczelnia=imp.uczelnia,
            rok=imp.rok,
            defaults={
                "decyzja": DecyzjaSpozaPolon.Decyzja.BEZ_ZMIAN,
                "powod": powod,
                "kto": user,
            },
        )
        ile += nowa
    return ile


def trwajace_zatrudnienia(uczelnia, autorzy):
    """``{pk autora: [Autor_Jednostka, …]}`` — zatrudnienia w prawdziwych
    jednostkach uczelni, które według BPP jeszcze trwają."""
    wynik = {}
    for aj in (
        Autor_Jednostka.objects.filter(
            Q(zakonczyl_prace=None) | Q(zakonczyl_prace__gt=timezone.localdate()),
            autor__in=autorzy,
            jednostka__uczelnia=uczelnia,
            jednostka__skupia_pracownikow=True,
        )
        .select_related("jednostka")
        .order_by("jednostka__nazwa", "pk")
    ):
        wynik.setdefault(aj.autor_id, []).append(aj)
    return wynik


def blad_daty(dzien: date | None, zatrudnienia) -> str:
    if dzien is None:
        return "Podaj datę zakończenia zatrudnienia."
    if dzien > timezone.localdate():
        return "Data nie może być z przyszłości."
    for aj in zatrudnienia:
        if aj.rozpoczal_prace and aj.rozpoczal_prace >= dzien:
            return (
                f"Zatrudnienie w „{aj.jednostka}” zaczyna się "
                f"{aj.rozpoczal_prace:%Y-%m-%d} — podaj późniejszą datę."
            )
    return ""


@transaction.atomic
def zakoncz_zatrudnienia(imp, user, daty, powod):
    """Zakończ zatrudnienia w uczelni importu. ``daty``: ``{pk autora: data}``.

    Zwraca ``(zapis, pominieci)``: partię do cofnięcia (``None``, gdy nikogo
    nie zmieniono) i nazwiska osób, których dane zmieniły się w międzyczasie."""
    zapis = ZapisWybranychOsob.objects.create(
        parent=imp, rodzaj=ZapisWybranychOsob.Rodzaj.ZATRUDNIENIA
    )
    autorzy = Autor.objects.select_for_update(of=("self",)).filter(pk__in=daty)
    pominieci = []
    for autor in autorzy.order_by("pk"):
        dzien = daty[autor.pk]
        zatrudnienia = trwajace_zatrudnienia(imp.uczelnia, [autor]).get(autor.pk, [])
        zalatwiona = DecyzjaSpozaPolon.objects.filter(
            autor=autor, uczelnia=imp.uczelnia, rok=imp.rok
        ).exists()
        if not zatrudnienia or zalatwiona or blad_daty(dzien, zatrudnienia):
            pominieci.append(str(autor))
            continue
        komentarz = (
            f"Zakończono zatrudnienie z dniem {dzien:%Y-%m-%d} — nie ma "
            f"w POL-on (import dyscyplin nr {imp.pk}, rok {imp.rok})"
        )
        with zmiana_rekordu(user, autor, komentarz):
            for aj in zatrudnienia:
                przed = migawka(aj, ["zakonczyl_prace"])
                aj.zakonczyl_prace = dzien
                aj.save(update_fields=["zakonczyl_prace"])
                zarejestruj(
                    zapis,
                    aj,
                    przed,
                    migawka(aj, ["zakonczyl_prace"]),
                    opis=f"zatrudnienie w „{aj.jednostka}”",
                    autor=autor,
                )
        decyzja = DecyzjaSpozaPolon.objects.create(
            autor=autor,
            uczelnia=imp.uczelnia,
            rok=imp.rok,
            decyzja=DecyzjaSpozaPolon.Decyzja.ZAKONCZONO,
            powod=powod,
            kto=user,
        )
        # Cofnięcie zapisu ma też przywrócić osobę na listę do załatwienia.
        zarejestruj(
            zapis,
            decyzja,
            None,
            migawka(decyzja, ["decyzja"]),
            opis="oznaczenie „załatwione” na liście osób spoza POL-on",
            autor=autor,
        )
        zapis.liczba_osob += 1
    if not zapis.liczba_osob:
        zapis.delete()
        return None, pominieci
    zapis.save(update_fields=["liczba_osob"])
    return zapis, pominieci
