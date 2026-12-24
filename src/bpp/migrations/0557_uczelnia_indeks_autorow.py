"""FD#706: zakres indeksu autorów wprost — listy uczelni zamiast jednego pola.

Przeniesienie ustawień bez zmiany zachowania:

- „Pokazuj autorów obcych” odznaczone → uczelnia pokazuje swoich
  pracowników, bez jednostek obcych, z osobami bez jednostki,
- zaznaczone → pokazuje wszystkich (wszystkie uczelnie, wszystkie jednostki
  obce, osoby bez jednostki).
"""

from django.db import migrations, models


def przenies_ustawienia(apps, schema_editor):
    Uczelnia = apps.get_model("bpp", "Uczelnia")
    wszystkie = list(Uczelnia._base_manager.all())
    for u in wszystkie:
        if u.pokazuj_autorow_obcych_w_przegladaniu_danych:
            u.indeks_autorow_uczelnie.set(wszystkie)
            u.indeks_autorow_obce_uczelnie.set(wszystkie)
        else:
            u.indeks_autorow_uczelnie.set([u])


def cofnij_ustawienia(apps, schema_editor):
    Uczelnia = apps.get_model("bpp", "Uczelnia")
    for u in Uczelnia._base_manager.all():
        u.pokazuj_autorow_obcych_w_przegladaniu_danych = (
            u.indeks_autorow_obce_uczelnie.exists()
        )
        u.save(update_fields=["pokazuj_autorow_obcych_w_przegladaniu_danych"])


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0556_uczelnia_altmetric"),
    ]

    operations = [
        migrations.AddField(
            model_name="uczelnia",
            name="indeks_autorow_uczelnie",
            field=models.ManyToManyField(
                blank=True,
                help_text="Autor jest pokazywany, gdy jest lub był przypisany do\n        jednostki zaznaczonej uczelni (nie liczy się jej jednostka obca) albo\n        ma ją jako jednostkę aktualną. Nowa uczelnia ma tu zaznaczoną siebie.",
                related_name="+",
                to="bpp.uczelnia",
                verbose_name="W indeksie autorów pokazuj pracowników jednostek uczelni",
            ),
        ),
        migrations.AddField(
            model_name="uczelnia",
            name="indeks_autorow_obce_uczelnie",
            field=models.ManyToManyField(
                blank=True,
                help_text="Autorzy przypisani do jednostki obcej zaznaczonej\n        uczelni (pole „Obca jednostka”) — zwykle współautorzy spoza\n        uczelni, którym BPP dopina jednostkę obcą przy zapisie pracy.",
                related_name="+",
                to="bpp.uczelnia",
                verbose_name="W indeksie autorów pokazuj autorów z jednostek obcych uczelni",
            ),
        ),
        migrations.AddField(
            model_name="uczelnia",
            name="pokazuj_autorow_bez_jednostki_w_przegladaniu_danych",
            field=models.BooleanField(
                default=True,
                verbose_name="Pokazuj w indeksie autorów osoby bez przypisania do żadnej jednostki",
            ),
        ),
        migrations.AddField(
            model_name="uczelnia",
            name="pokazuj_skrot_uczelni_przy_autorach",
            field=models.BooleanField(
                default=False,
                help_text="W indeksie autorów i w podpowiedziach wyszukiwarki\n        w górnym pasku: skrót uczelni aktualnej jednostki autora, np.\n        „Jan Kowalski (UAFM)”. Przydatne na serwerze z kilkoma uczelniami.",
                verbose_name="Pokazuj skrót uczelni przy autorach",
            ),
        ),
        migrations.RunPython(przenies_ustawienia, cofnij_ustawienia),
        migrations.RemoveField(
            model_name="uczelnia",
            name="pokazuj_autorow_obcych_w_przegladaniu_danych",
        ),
    ]
