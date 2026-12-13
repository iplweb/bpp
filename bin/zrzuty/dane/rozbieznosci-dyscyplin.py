"""Demo state for the screenshots of docs/redaktor/rozbieznosci-dyscyplin.md.

Run on the Trylogia demo DB (docs/deweloper/zrzuty-ekranu.md):

    uv run python src/manage.py shell < bin/zrzuty/dane/rozbieznosci-dyscyplin.py

The generator copies the authors' disciplines onto the works, so the list would
be almost empty. This adds the three kinds of rows, all in 2024, the way
they come from imported or old data (a database trigger remaps the works
when an author's discipline is edited in BPP, so the state has to be forced
afterwards):

- Andrzej Kmicic: 2024 discipline "filozofia" + second discipline
  "archeologia", while his 2024 articles carry "nauki teologiczne",
- Roch Kowalski: no 2024 discipline assignment, while his 2024 articles
  carry "archeologia",
- the authors of the 2024 book chapters lose the discipline on the work (the
  author still has one),
- two journals get a 2024 discipline, so "rozbieżności dyscyplin źródeł"
  has rows (pierwsze alfabetycznie czasopisma z pracami z 2024 r. — nazwy
  czasopism losuje generator danych demo, więc nie szukamy ich po nazwie),
- creates the editor account ``skrzetuski`` (is_staff + "wprowadzanie danych").

Updates go through querysets on purpose: model validation would (correctly)
refuse to create such an inconsistent state by hand.
"""

from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory

from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    BppUser,
    Dyscyplina_Naukowa,
    Dyscyplina_Zrodla,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Zwarte,
    Wydawnictwo_Zwarte_Autor,
    Zrodlo,
)
from bpp.models.sloty.core import IPunktacjaCacher
from ewaluacja_common.models import Rodzaj_Autora

ROK = 2024

# --- editor account -------------------------------------------------------
user, _ = BppUser.objects.get_or_create(
    username="skrzetuski",
    defaults=dict(
        email="skrzetuski@example.com", first_name="Jan", last_name="Skrzetuski"
    ),
)
user.set_password(user.username)  # demo DB only: password == login
user.is_staff = True
user.save()
user.groups.add(Group.objects.get(name="wprowadzanie danych"))
if not PasswordHistory.objects.filter(user=user).exists():
    PasswordHistory.objects.create(user=user, password=user.password)

filozofia = Dyscyplina_Naukowa.objects.get(nazwa="filozofia")
archeologia = Dyscyplina_Naukowa.objects.get(nazwa="archeologia")

teologia = Dyscyplina_Naukowa.objects.get(nazwa="nauki teologiczne")

# --- work discipline differs from both author disciplines -----------------
kmicic = Autor.objects.get(imiona="Andrzej", nazwisko="Kmicic")
# Generator danych demo nie każdemu autorowi przypisuje dyscyplinę (zależy to
# od puli nazw i --seed) — w razie potrzeby tworzymy przypisanie na ROK.
Autor_Dyscyplina.objects.get_or_create(
    autor=kmicic,
    rok=ROK,
    defaults=dict(
        dyscyplina_naukowa=filozofia,
        rodzaj_autora=Rodzaj_Autora.objects.get(skrot="N"),
    ),
)
Autor_Dyscyplina.objects.filter(autor=kmicic, rok=ROK).update(
    dyscyplina_naukowa=filozofia, subdyscyplina_naukowa=archeologia
)
Wydawnictwo_Ciagle_Autor.objects.filter(autor=kmicic, rekord__rok=ROK).update(
    dyscyplina_naukowa=teologia
)

# --- work has a discipline, the author has no assignment for the year -----
roch = Autor.objects.get(imiona="Roch", nazwisko="Kowalski")
Autor_Dyscyplina.objects.filter(autor=roch, rok=ROK).delete()
Wydawnictwo_Ciagle_Autor.objects.filter(autor=roch, rekord__rok=ROK).update(
    dyscyplina_naukowa=archeologia
)

# --- author has a discipline, the work has none --------------------------
# Rozdziały z ROK: lista musi mieć więcej niż jedną stronę (25 wierszy), żeby
# pokazać przycisk „Wybierz wszystkie(-kich) …”.
bez_dyscypliny = Wydawnictwo_Zwarte_Autor.objects.filter(
    rekord__rok=ROK,
    rekord__charakter_formalny__skrot="ROZ",
    dyscyplina_naukowa__isnull=False,
)
rozdzialy = list(Wydawnictwo_Zwarte.objects.filter(autorzy_set__in=bez_dyscypliny))
print(
    "rozdziały bez dyscyplin autorów:", bez_dyscypliny.update(dyscyplina_naukowa=None)
)
for rozdzial in {r.pk: r for r in rozdzialy}.values():
    cacher = IPunktacjaCacher(rozdzial)
    cacher.removeEntries()
    cacher.rebuildEntries()

# --- journal disciplines -----------------------------------------------------
zrodla = list(
    Zrodlo.objects.filter(wydawnictwo_ciagle__rok=ROK)
    .distinct()
    .order_by("nazwa", "pk")[:2]
)
if len(zrodla) < 2:
    raise SystemExit(
        f"Za mało czasopism z pracami z {ROK} r. w bazie demo — wygeneruj dane "
        "wg docs/deweloper/zrzuty-ekranu.md."
    )
for zrodlo, dyscyplina in zip(zrodla, [filozofia, archeologia], strict=True):
    Dyscyplina_Zrodla.objects.get_or_create(
        zrodlo=zrodlo, rok=ROK, dyscyplina=dyscyplina
    )
    print(f"{zrodlo.nazwa}: {dyscyplina.nazwa} w {ROK} r.")

print("OK: rozbieżności dyscyplin seeded")
