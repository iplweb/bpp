"""FD#708, etap 2: WoS, Scopus, Google Scholar i profil w portalu uczelni
przechodzą do słownika „Typy identyfikatorów autorów”.

- Słownik dostaje wpisy systemowe (ORCID, PBN, system kadrowy, BPP ID) —
  wartości zostają w polach autora, wpis ustala etykietę i kolejność.
- Niepuste ``Autor.wos_researcherid``, ``scopus_author_id``,
  ``google_scholar_id`` i ``url_profilu_uczelni`` są przepisywane do
  ``Identyfikator_Autora``, a pola usuwane.
- ``Uczelnia.etykieta_profilu_uczelni`` staje się nazwą typu „profil
  w portalu uczelni” (gdy uczelnie mają różne etykiety albo żadnej —
  „Profil w portalu uczelni”), pole jest usuwane.
- Kolejność w słowniku odtwarza dotychczasowy układ strony autora: ORCID,
  PBN, WoS, Scopus, Google Scholar, portal uczelni, pozostałe typy
  słownika, system kadrowy, BPP ID.

Migracja jest odwracalna: cofnięcie przepisuje wartości z powrotem do pól
autora (w granicach ich długości) i usuwa wpisy dodane tutaj.
"""

import django.db.models.deletion
from django.db import migrations, models

import bpp.models.identyfikator_autora

DOMYSLNA_NAZWA_PROFILU_UCZELNI = "Profil w portalu uczelni"
#: Po tej podpowiedzi cofnięcie migracji rozpoznaje typ profilu uczelni
#: (nazwa mogła pochodzić z etykiety uczelni).
PODPOWIEDZ_PROFILU_UCZELNI = "Pełny adres profilu w portalu uczelni (np. PPM)."

#: (klucz systemowy, nazwa)
SYSTEMOWE_POCZATEK = [("orcid", "ORCID"), ("pbn", "PBN")]
SYSTEMOWE_KONIEC = [("system_kadrowy", "System kadrowy"), ("bpp_id", "BPP ID")]

#: (pole autora, nazwa, szablon, wzorzec, podpowiedź, max_length pola)
PRZENOSZONE = [
    (
        "wos_researcherid",
        "Web of Science ResearcherID",
        "https://www.webofscience.com/wos/author/record/{id}",
        r"[A-Z]{1,3}-\d{4}-\d{4}|\d{5,12}",
        "Np. A-1234-2008 (albo numer rekordu autora w WoS). Można wkleić cały "
        "adres profilu w Web of Science.",
        20,
    ),
    (
        "scopus_author_id",
        "Scopus Author ID",
        "https://www.scopus.com/authid/detail.uri?authorId={id}",
        r"\d{6,15}",
        "Sam ciąg cyfr, np. 7004212771. Można wkleić cały adres profilu "
        "w Scopus.",
        20,
    ),
    (
        "google_scholar_id",
        "Google Scholar",
        "https://scholar.google.com/citations?user={id}",
        r"[A-Za-z0-9_-]{12}",
        "12 znaków z parametru „user=” adresu profilu, np. qc6CJjYAAAAJ. "
        "Można wkleić cały adres profilu w Google Scholar.",
        12,
    ),
]

POLE_PROFILU_UCZELNI = "url_profilu_uczelni"


def _nazwa_profilu_uczelni(Uczelnia):
    etykiety = {
        e.strip()
        for e in Uczelnia.objects.values_list("etykieta_profilu_uczelni", flat=True)
        if e and e.strip()
    }
    if len(etykiety) == 1:
        return etykiety.pop()
    return DOMYSLNA_NAZWA_PROFILU_UCZELNI


def _typ(Typ, nazwa, **defaults):
    typ, _ = Typ.objects.get_or_create(nazwa=nazwa, defaults=defaults)
    return typ


def przenies_do_slownika(apps, schema_editor):
    Typ = apps.get_model("bpp", "Typ_Identyfikatora_Autora")
    Identyfikator = apps.get_model("bpp", "Identyfikator_Autora")
    Autor = apps.get_model("bpp", "Autor")
    Uczelnia = apps.get_model("bpp", "Uczelnia")

    dotychczasowe = list(Typ.objects.all())

    poczatek = [
        _typ(Typ, nazwa, klucz_systemowy=klucz) for klucz, nazwa in SYSTEMOWE_POCZATEK
    ]
    przeniesione = [
        (
            pole,
            _typ(
                Typ,
                nazwa,
                szablon_url=szablon,
                wzorzec=wzorzec,
                podpowiedz=podpowiedz,
            ),
        )
        for pole, nazwa, szablon, wzorzec, podpowiedz, _ in PRZENOSZONE
    ]
    przeniesione.append(
        (
            POLE_PROFILU_UCZELNI,
            _typ(
                Typ,
                _nazwa_profilu_uczelni(Uczelnia),
                podpowiedz=PODPOWIEDZ_PROFILU_UCZELNI,
            ),
        )
    )
    koniec = [
        _typ(Typ, nazwa, klucz_systemowy=klucz) for klucz, nazwa in SYSTEMOWE_KONIEC
    ]

    kolejne = poczatek + [typ for _, typ in przeniesione]
    uzyte = {typ.pk for typ in kolejne + koniec}
    kolejne += [typ for typ in dotychczasowe if typ.pk not in uzyte]
    kolejne += koniec
    for numer, typ in enumerate(kolejne, start=1):
        Typ.objects.filter(pk=typ.pk).update(kolejnosc=numer)

    for pole, typ in przeniesione:
        juz_sa = set(
            Identyfikator.objects.filter(typ=typ).values_list("autor_id", flat=True)
        )
        # ``_base_manager`` — także autorzy w koszu (dane nie mogą przepaść).
        wartosci = Autor._base_manager.exclude(**{pole: ""}).values_list("pk", pole)
        Identyfikator.objects.bulk_create(
            Identyfikator(autor_id=autor_id, typ=typ, wartosc=wartosc.strip())
            for autor_id, wartosc in wartosci
            if wartosc and wartosc.strip() and autor_id not in juz_sa
        )
    # Odroczone sprawdzenia kluczy obcych teraz — inaczej ALTER TABLE niżej
    # w tej samej transakcji pada na „pending trigger events”.
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def przywroc_pola(apps, schema_editor):
    Typ = apps.get_model("bpp", "Typ_Identyfikatora_Autora")
    Identyfikator = apps.get_model("bpp", "Identyfikator_Autora")
    Autor = apps.get_model("bpp", "Autor")
    Uczelnia = apps.get_model("bpp", "Uczelnia")

    typy = [
        (pole, Typ.objects.filter(nazwa=nazwa).first(), max_length)
        for pole, nazwa, _, _, _, max_length in PRZENOSZONE
    ]
    typ_profilu = Typ.objects.filter(
        klucz_systemowy__isnull=True, podpowiedz=PODPOWIEDZ_PROFILU_UCZELNI
    ).first()
    typy.append((POLE_PROFILU_UCZELNI, typ_profilu, 1024))
    if typ_profilu is not None and typ_profilu.nazwa != DOMYSLNA_NAZWA_PROFILU_UCZELNI:
        Uczelnia.objects.update(etykieta_profilu_uczelni=typ_profilu.nazwa[:100])

    for pole, typ, max_length in typy:
        if typ is None:
            continue
        for identyfikator in Identyfikator.objects.filter(typ=typ):
            if len(identyfikator.wartosc) <= max_length:
                # Autor w koszu jest zamrożony (trigger) — tych nie ruszamy.
                Autor._base_manager.filter(
                    pk=identyfikator.autor_id, deleted_at__isnull=True
                ).update(**{pole: identyfikator.wartosc})
        Identyfikator.objects.filter(typ=typ).delete()
        typ.delete()

    Typ.objects.filter(klucz_systemowy__isnull=False).delete()
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0571_identyfikatory_autora"),
    ]

    operations = [
        migrations.AddField(
            model_name="typ_identyfikatora_autora",
            name="klucz_systemowy",
            field=models.CharField(
                blank=True,
                choices=[
                    ("orcid", "ORCID (pole autora)"),
                    ("pbn", "PBN / POL-on (pole autora)"),
                    (
                        "system_kadrowy",
                        "System kadrowy (pole autora, tylko dla zalogowanych)",
                    ),
                    ("bpp_id", "BPP ID (numer autora w BPP)"),
                ],
                editable=False,
                help_text="Identyfikator z pola autora — wpis służy tylko do "
                "ustalenia etykiety i kolejności na stronie autora. Nie da "
                "się go usunąć.",
                max_length=20,
                null=True,
                unique=True,
                verbose_name="Wpis systemowy",
            ),
        ),
        migrations.AddField(
            model_name="typ_identyfikatora_autora",
            name="wzorzec",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Opcjonalne wyrażenie regularne, do którego musi "
                "pasować identyfikator (np. \\d{6,15} dla Scopus). Pomaga też "
                "wyciągnąć identyfikator z innego adresu w tym samym serwisie. "
                "Puste = bez sprawdzania.",
                max_length=200,
                validators=[bpp.models.identyfikator_autora.waliduj_wzorzec],
                verbose_name="Wzorzec identyfikatora",
            ),
        ),
        migrations.AddField(
            model_name="uczelnia",
            name="kolejnosc_identyfikatorow_autora",
            field=models.JSONField(
                blank=True,
                default=None,
                help_text="Puste = kolejność ze słownika „Typy identyfikatorów "
                "autorów”, wszystkie widoczne. Gdy uczelnia ma własne "
                "ustawienie (kolejność, schowane identyfikatory), ono wygrywa; "
                "typy dodane później trafiają na koniec.",
                null=True,
                verbose_name="Kolejność identyfikatorów na stronie autora",
            ),
        ),
        migrations.AlterField(
            model_name="identyfikator_autora",
            name="typ",
            field=models.ForeignKey(
                limit_choices_to={"klucz_systemowy__isnull": True},
                on_delete=django.db.models.deletion.PROTECT,
                related_name="identyfikatory_autorow",
                to="bpp.typ_identyfikatora_autora",
                verbose_name="Serwis",
            ),
        ),
        migrations.AlterField(
            model_name="typ_identyfikatora_autora",
            name="kolejnosc",
            field=models.PositiveSmallIntegerField(
                default=0,
                help_text="Kolejność na stronie autora i w formularzach "
                "(rosnąco). Uczelnia może ustawić własną kolejność w swoich "
                "ustawieniach.",
                verbose_name="Kolejność",
            ),
        ),
        migrations.AlterField(
            model_name="typ_identyfikatora_autora",
            name="podpowiedz",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Tekst pomocy przy polu w formularzu autora, np. "
                "„Np. jan-kowalski,123456-0”. Pokazuje się też przy błędnym "
                "identyfikatorze.",
                max_length=200,
                verbose_name="Podpowiedź",
            ),
        ),
        migrations.AlterField(
            model_name="typ_identyfikatora_autora",
            name="szablon_url",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Adres profilu ze znacznikiem {id} w miejscu "
                "identyfikatora, np. https://mostwiedzy.pl/pl/{id} albo "
                "https://scholar.google.com/citations?user={id}. Puste pole: "
                "przy autorze wpisuje się cały adres profilu.",
                max_length=500,
                validators=[bpp.models.identyfikator_autora.waliduj_szablon_url],
                verbose_name="Szablon adresu profilu",
            ),
        ),
        migrations.RunPython(przenies_do_slownika, przywroc_pola),
        migrations.RemoveField(
            model_name="autor",
            name="google_scholar_id",
        ),
        migrations.RemoveField(
            model_name="autor",
            name="scopus_author_id",
        ),
        migrations.RemoveField(
            model_name="autor",
            name="url_profilu_uczelni",
        ),
        migrations.RemoveField(
            model_name="autor",
            name="wos_researcherid",
        ),
        migrations.RemoveField(
            model_name="uczelnia",
            name="etykieta_profilu_uczelni",
        ),
    ]
