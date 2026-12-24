"""Teksty dla skryptu strony deduplikatora (komunikaty, potwierdzenia).

Skrypt siedzi w szablonie ``duplicate_authors.html``, więc nie przechodzi
przez katalog JS (``djangojs``). Teksty tłumaczymy tu, w bieżącym języku
żądania, i podajemy do strony przez ``json_script``. Placeholdery
``%(nazwa)s`` podstawia skrypt (funkcja ``t()``), on też zamienia ``%%``
na ``%``.
"""

from django.utils.translation import gettext as _


def teksty_js() -> dict[str, str]:
    return {
        "postep": _("%(procent)s%% (%(zeskanowano)s/%(wszystkich)s autorów)"),
        "znaleziono_duplikatow": _("Znaleziono duplikatów: %(liczba)s"),
        "eta_obliczanie": _("ETA: obliczanie..."),
        "pozostalo": _("Pozostało: ~%(czas)s (zakończenie ok. %(godzina)s)"),
        "mozliwe_duplikaty": _("Możliwe duplikaty"),
        "scaleni": _("Autorzy zostali pomyślnie scaleni"),
        "publikacji_przeniesionych": _("%(liczba)s publikacji przeniesionych"),
        "dyscyplin_przeniesionych": _("%(liczba)s dyscyplin przeniesionych"),
        "ostrzezen": _("%(liczba)s ostrzeżeń"),
        "blad_scalania_autorow": _("Błąd podczas scalania autorów:"),
        "brak_odpowiedzi": _("Brak odpowiedzi z serwera."),
        "operacja_success_false": _(
            "Operacja nie powiodła się (success: false). Sprawdź logi serwera."
        ),
        "nieoczekiwana_odpowiedz": _("Nieoczekiwana odpowiedź serwera: %(odpowiedz)s"),
        "blad_scalania": _("Błąd scalania"),
        "potwierdz_standard": _(
            "Czy jesteś pewny/a? W ten sposób przypiszesz wszystkie publikacje "
            "potencjalnego duplikatu autorowi głównemu, domyślnie z główną "
            "dyscypliną. Zostanie zlecona też wysyłka tych prac do PBN w tle. "
            "Tej operacji nie można cofnąć."
        ),
        "potwierdz_z_dyscyplina": _(
            "Czy jesteś pewny/a? Scalisz autorów i przypisz główną dyscyplinę "
            "autora głównego do prac bez dyscypliny. Zostanie zlecona wysyłka "
            "do PBN."
        ),
        "potwierdz_z_subdyscyplina": _(
            "Czy jesteś pewny/a? Scalisz autorów i przypisz subdyscyplinę autora "
            "głównego jako dyscyplinę dla prac bez dyscypliny. Zostanie zlecona "
            "wysyłka do PBN."
        ),
        "potwierdz_bez_pbn": _(
            "Czy jesteś pewny/a? W ten sposób przypiszesz wszystkie publikacje "
            "potencjalnego duplikatu autorowi głównemu, domyślnie z główną "
            "dyscypliną. Publikacje NIE zostaną wysłane do PBN. Tej operacji nie "
            "można cofnąć."
        ),
        "autor": _("autor"),
        "operacja_nie_powiodla": _("Operacja nie powiodła się."),
        "blad_oznaczania": _("Błąd serwera podczas oznaczania jako nie-duplikat."),
        "potwierdz_usuniecie": _(
            "Czy na pewno chcesz usunąć tego autora? Ta operacja jest "
            "nieodwracalna. Ta operacja NIE USUWA DANYCH AUTORA Z PBN."
        ),
        "autorzy_ponizej_progu": _("Autorzy poniżej progu 50%%:"),
        "scalanie_zbiorcze_wylaczone": _(
            "Scalanie zbiorcze jest wyłączone dla tego głównego autora, "
            "ponieważ co najmniej jeden potencjalny duplikat ma pewność "
            "poniżej 50%%.%(lista)s\n\n"
            "Co możesz zrobić, żeby przyciski wróciły:\n"
            '  • Dodaj niepewnych autorów do "ignorowanych" (przycisk '
            '"Ignoruj autora" w nagłówku),\n'
            "  • lub scal/odrzuć ich ręcznie (przyciski w sekcji "
            '"Decyzja" / "Scalanie" przy każdej karcie).\n\n'
            "Scalanie zbiorcze jest dostępne tylko, gdy WSZYSCY kandydaci "
            "mają pewność ≥ 50%%."
        ),
        "brak_duplikatow_do_scalenia": _("Brak duplikatów do scalenia."),
        "potwierdz_scal_wszystkie": _(
            "Czy na pewno chcesz scalić wszystkie %(liczba)s duplikatów?"
        ),
        "publikacje_nie_do_pbn": _("Publikacje NIE zostaną wysłane do PBN."),
        "publikacje_do_pbn": _("Publikacje zostaną wysłane do PBN."),
        "zatrzymanie_na_bledzie": _(
            "Operacja zostanie zatrzymana na pierwszym błędzie."
        ),
        "nie_mozna_cofnac": _("Tej operacji nie można cofnąć."),
        "blad_scalania_duplikatu": _("Błąd podczas scalania duplikatu (ID: %(id)s):"),
        "nieznany_blad": _("Nieznany błąd. Sprawdź logi serwera."),
        "pomyslnie_scalono": _(
            "Pomyślnie scalono: %(scalono)s z %(wszystkich)s duplikatów."
        ),
        "scalanie_zatrzymane": _(
            "Scalanie automatyczne zatrzymane na błędzie. Scalono %(scalono)s z "
            "%(wszystkich)s duplikatów."
        ),
    }
