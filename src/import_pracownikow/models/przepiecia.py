"""Odpięcia autorów spoza pliku i warunek przepięcia prac."""

from django.db import models

from .import_pracownikow import ImportPracownikow


class ImportPracownikowOdpiecie(models.Model):
    """Materializowana decyzja o odpięciu jednego powiązania Autor+Jednostka
    spoza pliku (§9 D3).

    Powstaje w fazie analizy dla każdego powiązania z
    ``autorzy_spoza_pliku_set`` (domyślnie ODZNACZONE); user zaznacza w
    podglądzie; faza commit kończy zatrudnienie dla ``zaznaczone=True`` i
    ustawia ``wykonane=True``. ``autor_jednostka`` wskazuje ISTNIEJĄCE
    powiązanie (realne, z pk) — do zakończenia. Decyzja jest persystowana (nie
    liczona dynamicznie), żeby przeżyła drift bazy między podglądem a commitem.
    """

    parent = models.ForeignKey(
        ImportPracownikow,
        on_delete=models.CASCADE,
        related_name="odpiecia",
        verbose_name="import pracowników",
    )
    autor_jednostka = models.ForeignKey(
        "bpp.Autor_Jednostka",
        on_delete=models.CASCADE,
        verbose_name="powiązanie autor-jednostka",
    )
    POWOD_AUTOR_W_KOSZU = "autor_w_koszu"
    POWOD_POMINIECIA_CHOICES = [
        (POWOD_AUTOR_W_KOSZU, "Pominięto autora w koszu"),
    ]

    zaznaczone = models.BooleanField(default=False)
    wykonane = models.BooleanField(default=False)
    # Zaznaczone odpięcie, którego integracja świadomie NIE wykonała. Decyzja
    # jest ostateczna dla tego importu: ponowna integracja go nie wykona,
    # także gdy autora w międzyczasie przywrócono z kosza.
    powod_pominiecia = models.CharField(
        "powód pominięcia",
        max_length=32,
        choices=POWOD_POMINIECIA_CHOICES,
        blank=True,
        default="",
    )

    class Meta:
        verbose_name = "odpięcie autora spoza pliku (import pracowników)"
        verbose_name_plural = "odpięcia autorów spoza pliku (import pracowników)"
        ordering = ["autor_jednostka__autor__nazwisko"]

    def __str__(self):
        return f"odpięcie {self.autor_jednostka} (zaznaczone={self.zaznaczone})"


def wiersz_kwalifikuje_do_przepiecia(
    autor_id, stara_id, jednostka_id, pary_z_pliku, *, jednostki_innej_uczelni
):
    """Czy wiersz kwalifikuje się do przepięcia prac (§10 D6/D7, F1/F2/F3).

    Wspólny warunek dla podglądu (kolumna/toggle/bulk) i fazy commit — MUSI
    dać identyczny zbiór kwalifikujących wierszy wszędzie. ``stara_id`` =
    ``aktualna_jednostka`` autora sprzed importu (w podglądzie odczyt live, w
    commit ze snapshotu — trigger DB zdążył ją przestawić).

    True gdy: autor ustawiony, stara i nowa jednostka ustawione (F2) i różne
    (jest co przepiąć), a para ``(autor_id, stara_id)`` NIE jest parą Z PLIKU
    (stara jednostka nie jest potwierdzona jako aktywny etat w innym wierszu —
    inaczej „pułapka drugiego etatu”, F1), a stara jednostka NIE należy do
    innej uczelni niż uczelnia importu (``jednostki_innej_uczelni`` z
    ``ImportPracownikow.jednostki_innej_uczelni``, FD 730 — afiliacje innej
    uczelni federacji zostają nietknięte). Parametr jest obowiązkowy, żeby
    żadne wywołanie nie pominęło tego warunku.
    """
    if autor_id is None or stara_id is None or jednostka_id is None:
        return False
    if stara_id == jednostka_id:
        return False
    if (autor_id, stara_id) in pary_z_pliku:
        return False
    if stara_id in jednostki_innej_uczelni:
        return False
    return True
