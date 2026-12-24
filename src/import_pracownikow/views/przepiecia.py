"""Adnotowanie wierszy danymi kolumny „Przepnij prace”."""

from django.db.models import Count

from bpp.models import Jednostka, Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor
from import_pracownikow.models import wiersz_kwalifikuje_do_przepiecia


def oznacz_przepiecie_prac(rows, parent):
    """Dokłada do każdego wiersza atrybuty sterujące kolumną „Przepnij prace”.

    ``przepnij_dostepne`` (bool), ``przepnij_stara_jednostka`` (Jednostka|None),
    ``przepnij_liczba_prac`` (int). N liczone AGREGATEM (dwa GROUP BY na
    Wydawnictwo_*_Autor) dla wszystkich kwalifikujących się wierszy naraz —
    bez N+1. Kwalifikacja przez wspólny ``wiersz_kwalifikuje_do_przepiecia``
    (F1/F2 — IDENTYCZNY warunek co faza commit i akcja zbiorcza): autor
    ustawiony, stara i nowa jednostka ustawione i różne, a stara jednostka NIE
    jest „parą z pliku” (potwierdzonym etatem w innym wierszu — pułapka drugiego
    etatu). ``parent.pary_z_pliku()`` liczone RAZ na całym imporcie (dla
    pojedynczego wiersza w swapie HTMX też patrzymy na cały plik).

    FD 730: ``przepnij_inna_uczelnia`` (Jednostka|None) — aktualna jednostka
    autora należy do innej uczelni niż uczelnia importu, więc przepięcia NIE
    ma (afiliacje innej uczelni zostają); kolumna pokazuje wtedy wyjaśnienie
    zamiast „—”.
    """
    pary_z_pliku = parent.pary_z_pliku()
    stare = {}
    for row in rows:
        stare[row.pk] = row.autor.aktualna_jednostka_id if row.autor_id else None
    innej_uczelni = parent.jednostki_innej_uczelni(stare.values())
    pary = set()
    inna_uczelnia = {}
    for row in rows:
        stara_id = stare[row.pk]
        if wiersz_kwalifikuje_do_przepiecia(
            row.autor_id,
            stara_id,
            row.jednostka_id,
            pary_z_pliku,
            jednostki_innej_uczelni=innej_uczelni,
        ):
            pary.add((row.autor_id, stara_id))
        elif stara_id in innej_uczelni and wiersz_kwalifikuje_do_przepiecia(
            row.autor_id,
            stara_id,
            row.jednostka_id,
            pary_z_pliku,
            jednostki_innej_uczelni=frozenset(),
        ):
            # Kwalifikowałby się, gdyby nie inna uczelnia — pokaż dlaczego nie.
            inna_uczelnia[row.pk] = stara_id
    if inna_uczelnia:
        jednostki_innej = Jednostka.objects.select_related("uczelnia").in_bulk(
            set(inna_uczelnia.values())
        )
    else:
        jednostki_innej = {}
    liczby = {}
    jednostki_map = {}
    if pary:
        autor_ids = {a for a, _ in pary}
        jednostka_ids = {j for _, j in pary}
        for model in (Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor):
            agg = (
                model.objects.filter(
                    autor_id__in=autor_ids, jednostka_id__in=jednostka_ids
                )
                .values("autor_id", "jednostka_id")
                .annotate(n=Count("id"))
            )
            for w in agg:
                klucz = (w["autor_id"], w["jednostka_id"])
                liczby[klucz] = liczby.get(klucz, 0) + w["n"]
        jednostki_map = Jednostka.objects.in_bulk(jednostka_ids)
    for row in rows:
        stara_id = stare[row.pk]
        dostepne = (row.autor_id, stara_id) in pary
        row.przepnij_dostepne = dostepne
        row.przepnij_stara_jednostka = jednostki_map.get(stara_id) if dostepne else None
        row.przepnij_liczba_prac = liczby.get((row.autor_id, stara_id), 0)
        row.przepnij_inna_uczelnia = jednostki_innej.get(inna_uczelnia.get(row.pk))
    return rows
