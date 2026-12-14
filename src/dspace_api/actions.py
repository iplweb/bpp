from collections import Counter

from django.contrib import messages
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.text import Truncator
from django.utils.translation import ngettext

from dspace_api.eksport import eksportuj_rekord
from dspace_api.kolekcje import liczba_prac, nazwy_kolekcji
from dspace_api.links import _frontend_base, url_z_handle
from dspace_api.tasks import queue_dspace_export_batch

STATUSY = {
    "wyslano": "wysłano",
    "zaktualizowano": "zaktualizowano",
    "bez_zmian": "bez zmian",
    "pominieto": "pominięto",
    "blad": "błąd",
    "konflikt": "konflikt ze zmianami w DSpace",
    "wstrzymano": "wstrzymano",
}


#: Do tylu zmienionych prac komunikat linkuje każdą z nich; powyżej —
#: wystarczą linki do kolekcji.
MAX_LINKOW_DO_PRAC = 3


def _url_kolekcji(uczelnia, uuid):
    base = _frontend_base(getattr(uczelnia, "dspace_api_endpoint", ""))
    return f"{base}/collections/{uuid}" if base else None


def podsumowanie_kolekcji(wyniki):
    """„Kolekcja A — 2 prace; Kolekcja B — 1 praca” (HTML, nazwy kolekcji
    jako linki do DSpace) dla rekordów wysłanych lub zaktualizowanych.
    ``wyniki`` to wyniki ``eksportuj_rekord`` (per uczelnia). Nazwy: zapisane
    w mapowaniach/regułach, brakujące — jedno zapytanie do DSpace na
    uczelnię."""
    liczniki = {}  # uczelnia → Counter(uuid kolekcji)
    for w in wyniki:
        if w["status"] in ("wyslano", "zaktualizowano"):
            liczniki.setdefault(w["uczelnia"], Counter()).update(w.get("kolekcje", []))
    czesci = []
    for uczelnia, licznik in liczniki.items():
        nazwy = nazwy_kolekcji(uczelnia, licznik)
        przedrostek = f"{uczelnia}: " if len(liczniki) > 1 else ""
        for uuid, ile in licznik.items():
            url = _url_kolekcji(uczelnia, uuid)
            if url:
                nazwa = format_html(
                    '<a href="{}" target="_blank" rel="noopener">{}</a>',
                    url,
                    nazwy[uuid],
                )
            else:
                nazwa = nazwy[uuid]
            czesci.append(
                format_html("{}{} — {}", przedrostek, nazwa, liczba_prac(ile))
            )
    return format_html_join("; ", "{}", ((c,) for c in czesci))


def linki_do_prac(zmienione):
    """„Zobacz zmienione pozycje: …” — linki do prac w DSpace, gdy zmieniono
    najwyżej ``MAX_LINKOW_DO_PRAC``; przy większej liczbie wystarczają linki
    do kolekcji w podsumowaniu. ``zmienione`` — pary (rekord, wynik)."""
    if not zmienione or len(zmienione) > MAX_LINKOW_DO_PRAC:
        return ""
    linki = [
        (url_z_handle(w["uczelnia"], w["handle"]), Truncator(str(rec)).chars(80))
        for rec, w in zmienione
    ]
    linki = [(url, tytul) for url, tytul in linki if url]
    if not linki:
        return ""
    return format_html(
        " Zobacz zmienione pozycje: {}",
        format_html_join(
            "; ", '<a href="{}" target="_blank" rel="noopener">{}</a>', linki
        ),
    )


def wyslij_do_dspace(modeladmin, request, queryset):
    count = queryset.count()
    if count > 10:
        modeladmin.message_user(
            request,
            f"Możesz wysłać maksymalnie 10 rekordów naraz. Wybrano {count}.",
            messages.ERROR,
        )
        return

    licznik = Counter()
    powody = []
    wyniki = []
    zmienione = []
    konflikty = []
    for rec in queryset:
        for w in eksportuj_rekord(rec):
            wyniki.append(w)
            if w["status"] in ("wyslano", "zaktualizowano"):
                zmienione.append((rec, w))
            licznik[w["status"]] += 1
            if w["status"] in ("pominieto", "blad", "wstrzymano"):
                powody.append(f"{rec} → {w['uczelnia']}: {w['powod']}")
            elif w["status"] == "konflikt":
                konflikty.append((rec, w))

    podsumowanie = ", ".join(f"{STATUSY.get(k, k)}: {v}" for k, v in licznik.items())
    kolekcje = podsumowanie_kolekcji(wyniki)
    komunikat = format_html("DSpace — {}", podsumowanie)
    if kolekcje:
        komunikat = format_html("{}. Kolekcje: {}.", komunikat, kolekcje)
    komunikat = format_html("{}{}", komunikat, linki_do_prac(zmienione))
    modeladmin.message_user(request, komunikat, messages.SUCCESS)
    if powody:
        modeladmin.message_user(
            request,
            "Pominięcia/błędy:\n" + "\n".join(powody),
            messages.WARNING,
        )
    if konflikty:
        modeladmin.message_user(
            request, komunikat_konfliktow(konflikty), messages.ERROR
        )


def komunikat_konfliktow(konflikty):
    """Komunikat o rekordach niewysłanych z powodu zmian w DSpace, z linkami
    do podglądu różnic i potwierdzenia nadpisania. ``konflikty`` — pary
    (rekord, wynik)."""
    return format_html(
        "Nie wysłano — w DSpace ktoś zmienił pola, którymi zarządza BPP "
        "(konflikt): {}. Przejrzyj różnice i zdecyduj, czy nadpisać.",
        format_html_join(
            "; ",
            '{} → {}: <a href="{}">⚠️ przejrzyj różnice</a>',
            (
                (
                    Truncator(str(rec)).chars(80),
                    w["uczelnia"],
                    reverse(
                        "admin:dspace_api_senttodspace_konflikt", args=[w["sent_id"]]
                    ),
                )
                for rec, w in konflikty
            ),
        ),
    )


wyslij_do_dspace.short_description = "Wyślij do DSpace"
wyslij_do_dspace.allowed_permissions = ("eksport_dspace",)


def wyslij_do_dspace_w_tle(modeladmin, request, queryset):
    count = queryset.count()
    if count > 2000:
        modeladmin.message_user(
            request,
            f"Możesz zakolejkować maksymalnie 2000 rekordów. Wybrano {count}.",
            messages.ERROR,
        )
        return

    model = queryset.model
    queue_dspace_export_batch.delay(
        app_label=model._meta.app_label,
        model_name=model._meta.model_name,
        record_ids=list(queryset.values_list("id", flat=True)),
        user_id=request.user.id,
    )
    modeladmin.message_user(
        request,
        f"Zakolejkowano {count} {ngettext('rekord', 'rekordów', count)} "
        f"do wysyłki do DSpace (w tle).",
        messages.SUCCESS,
    )


wyslij_do_dspace_w_tle.short_description = "Wyślij do DSpace w tle"
wyslij_do_dspace_w_tle.allowed_permissions = ("eksport_dspace",)
