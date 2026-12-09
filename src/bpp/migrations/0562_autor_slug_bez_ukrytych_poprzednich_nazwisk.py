import autoslug.fields
from django.db import migrations

MAX_LENGTH = 1024


def _tokeny_sluga(tekst):
    from bpp.util.text import slugify_function

    return {t for t in slugify_function(tekst or "").lower().split("-") if t}


def _zawiera_ukryte_poprzednie_nazwisko(autor):
    # Kopia ``bpp.models.autor.slug_zawiera_ukryte_poprzednie_nazwisko``
    # (migracja nie zależy od bieżącego kodu modelu).
    if not autor.slug:
        return False
    w_slugu = set(autor.slug.lower().split("-"))
    w_nazwie = _tokeny_sluga(f"{autor.imiona} {autor.nazwisko}")
    for poprzednie in autor.poprzednie_nazwiska.split(","):
        tokeny = _tokeny_sluga(poprzednie) - w_nazwie
        if tokeny and tokeny <= w_slugu:
            return True
    return False


def usun_ukryte_poprzednie_nazwiska_ze_slugow(apps, schema_editor):
    """Nowy slug (z imion i nazwiska) dla autorów, których dotychczasowy
    slug zawiera poprzednie nazwisko ukryte przed publicznością.

    Kolizje rozwiązane jak w autoslug: ``-2``, ``-3``, … (unikalność razem
    z koszem — ``_base_manager`` widzi wszystkie wiersze)."""
    from bpp.util.text import slugify_function

    Autor = apps.get_model("bpp", "Autor")
    wszyscy = Autor._base_manager
    kandydaci = (
        wszyscy.filter(pokazuj_poprzednie_nazwiska=False)
        .exclude(poprzednie_nazwiska="")
        .order_by("pk")
        .only("pk", "slug", "imiona", "nazwisko", "poprzednie_nazwiska")
    )
    for autor in kandydaci:
        if not _zawiera_ukryte_poprzednie_nazwisko(autor):
            continue
        baza = slugify_function(f"{autor.imiona} {autor.nazwisko}")[:MAX_LENGTH]
        baza = baza or "autor"
        slug = baza
        index = 1
        while wszyscy.filter(slug=slug).exclude(pk=autor.pk).exists():
            index += 1
            ogon = f"-{index}"
            slug = baza[: MAX_LENGTH - len(ogon)] + ogon
        wszyscy.filter(pk=autor.pk).update(slug=slug)


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0561_bppuser_autor_potwierdzony_opis"),
    ]

    operations = [
        migrations.AlterField(
            model_name="autor",
            name="slug",
            field=autoslug.fields.AutoSlugField(
                editable=False,
                manager_name="global_objects",
                max_length=1024,
                populate_from="get_nazwa_do_sluga",
                unique=True,
            ),
        ),
        migrations.RunPython(
            usun_ukryte_poprzednie_nazwiska_ze_slugow, migrations.RunPython.noop
        ),
    ]
