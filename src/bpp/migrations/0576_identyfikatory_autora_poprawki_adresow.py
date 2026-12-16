"""FD#708, poprawki po wdrożeniu słownika typów identyfikatorów autora.

1. OpenAlex: profil autora jest pod ``https://openalex.org/authors/A…``.
   Stary szablon ``https://openalex.org/{id}`` z wklejonego adresu profilu
   wyciągał słowo „authors” zamiast identyfikatora. Nowy szablon + wzorzec
   ``A\\d+`` przyjmują oba kształty adresu. Szablon zmieniamy tylko, gdy
   administrator go nie ruszał.
2. Identyfikatory „authors” w OpenAlex są bezużyteczne (prawdziwy
   identyfikator przepadł przy zapisie) — kasujemy je, autor wpisze je
   jeszcze raz.
3. Identyfikatory zapisane w postaci zakodowanej w adresie (np. Ludzie Nauki:
   ``przemys%C5%82aw.kowalczewski…``) dekodujemy do ``przemysław…`` — link
   koduje je teraz raz, a nie dwa razy (``%25C5%2582``, na co portal Ludzie
   Nauki odpowiadał stroną wylogowania).
"""

from urllib.parse import unquote

from django.db import migrations

OPENALEX = "OpenAlex"
OPENALEX_STARY_SZABLON = "https://openalex.org/{id}"
OPENALEX_SZABLON = "https://openalex.org/authors/{id}"
OPENALEX_WZORZEC = r"A\d+"
OPENALEX_PODPOWIEDZ = (
    "Np. A5023888391. Można wkleić cały adres profilu, "
    "np. https://openalex.org/authors/A5023888391."
)


def popraw(Typ, Identyfikator):
    """Wspólne dla migracji i fikstury testowej (modele jako argumenty)."""
    Typ.objects.filter(
        nazwa=OPENALEX, szablon_url=OPENALEX_STARY_SZABLON, wzorzec=""
    ).update(
        szablon_url=OPENALEX_SZABLON,
        wzorzec=OPENALEX_WZORZEC,
        podpowiedz=OPENALEX_PODPOWIEDZ,
    )

    Identyfikator.objects.filter(
        typ__nazwa=OPENALEX, wartosc__iexact="authors"
    ).delete()

    for identyfikator in Identyfikator.objects.filter(wartosc__contains="%"):
        wartosc = identyfikator.wartosc
        if wartosc.lower().startswith(("http://", "https://")):
            continue
        odkodowana = unquote(wartosc)
        # Jak w modelu: tylko gdy nie zostaje żaden „%”.
        if odkodowana != wartosc and "%" not in odkodowana:
            identyfikator.wartosc = odkodowana
            identyfikator.save(update_fields=["wartosc"])


def migruj(apps, schema_editor):
    popraw(
        apps.get_model("bpp", "Typ_Identyfikatora_Autora"),
        apps.get_model("bpp", "Identyfikator_Autora"),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0575_uczelnia_dspace_adres_ip"),
    ]

    operations = [
        migrations.RunPython(migruj, migrations.RunPython.noop),
    ]
