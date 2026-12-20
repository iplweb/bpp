# Scala dwie gałęzie migracji o numerze 0577, powstałe równolegle
# (constrainty odraczalne Autor_Jednostka oraz przeliczenie opisów
# artykułów dla FD#724). Same zależności, bez operacji.

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0577_autor_jednostka_constrainty_odraczalne"),
        ("bpp", "0577_przelicz_opisy_artykulow_fd724"),
    ]

    operations = []
