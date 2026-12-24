"""GHSA-mg27-f6hp-rvm8: konta z pustą kolumną ``password`` → hasło nieużywalne.

Konta zakładane przez logowanie Microsoft miały ``password = ""``. Django
uznaje taki ciąg za hasło „używalne”, przez co konta te dostawały linki
resetu hasła. Ustawiamy im nieużywalne hasło (``!`` + losowy ciąg), tak jak
robi to ``set_unusable_password()``. Logowanie przez Microsoft działa dalej.
"""

from django.contrib.auth.hashers import make_password
from django.db import migrations


def ustaw_nieuzywalne(apps, schema_editor):
    BppUser = apps.get_model("bpp", "BppUser")
    for user in BppUser._base_manager.filter(password="").only("pk"):
        # ``make_password(None)`` daje osobny losowy ciąg dla każdego konta.
        BppUser._base_manager.filter(pk=user.pk, password="").update(
            password=make_password(None)
        )


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0557_uczelnia_indeks_autorow"),
    ]

    operations = [
        migrations.RunPython(ustaw_nieuzywalne, migrations.RunPython.noop),
    ]
