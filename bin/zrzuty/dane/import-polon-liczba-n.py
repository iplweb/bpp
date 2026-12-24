"""Stan demo do zrzutów docs/redaktor/import-polon-liczba-n.md (scenariusz
``import-polon-liczba-n``).

Uruchom na świeżej bazie demo (kroki 1–2 z docs/deweloper/zrzuty-ekranu.md),
BEZ pozostałych skryptów docs-demo-*, a potem wygeneruj plik POL-on:

    uv run python src/manage.py shell < bin/zrzuty/dane/import-polon-liczba-n.py
    uv run python src/manage.py generuj_plik_polon_demo --out <katalog>

Skrypt:

- zakłada redaktora ``skrzetuski`` (is_staff + „wprowadzanie danych”)
  i superużytkownika ``zagloba`` (bez żadnego superużytkownika kreator
  pierwszego uruchomienia przekierowuje każde logowanie na ``/setup/``),
- generator rozdziela autorów na ponad 20 dyscyplin, więc tabela „Dyscypliny
  nieraportowane” miałaby ponad 20 wierszy z jedną osobą. Autorów spoza czterech
  dyscyplin pliku POL-on przypisuje po kolei do filozofii, biotechnologii
  i archeologii (bez drugiej dyscypliny). „Nauki teologiczne” zostają małe
  (poniżej 12) — to dyscyplina nieraportowana na zrzucie,
- zapamiętuje kontom demo okres ewaluacji 2022–2025.

Ponowne uruchomienie daje ten sam stan.
"""

from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory

from bpp.demo_data.zrzuty import ustaw_okres_zrzutow
from bpp.models import Autor_Dyscyplina, BppUser, Dyscyplina_Naukowa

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

zagloba, _ = BppUser.objects.get_or_create(
    username="zagloba",
    defaults=dict(
        email="zagloba@example.com", first_name="Onufry", last_name="Zagłoba"
    ),
)
zagloba.set_password(zagloba.username)  # demo DB only: password == login
zagloba.is_staff = zagloba.is_superuser = True
zagloba.save()
if not PasswordHistory.objects.filter(user=zagloba).exists():
    PasswordHistory.objects.create(user=zagloba, password=zagloba.password)

DUZE = [
    Dyscyplina_Naukowa.objects.get(nazwa=n)
    for n in ("filozofia", "biotechnologia", "archeologia")
]
teologia = Dyscyplina_Naukowa.objects.get(nazwa="nauki teologiczne")

Autor_Dyscyplina.objects.update(
    subdyscyplina_naukowa=None, procent_dyscypliny=100, procent_subdyscypliny=None
)
do_zmiany = Autor_Dyscyplina.objects.exclude(dyscyplina_naukowa__in=[*DUZE, teologia])
autorzy = sorted(set(do_zmiany.values_list("autor_id", flat=True)))
for n, autor_id in enumerate(autorzy):
    Autor_Dyscyplina.objects.filter(autor_id=autor_id).exclude(
        dyscyplina_naukowa__in=[*DUZE, teologia]
    ).update(dyscyplina_naukowa=DUZE[n % len(DUZE)])

print(f"import-polon-liczba-n: {len(autorzy)} autorów w trzech dużych dyscyplinach")
print("okres ewaluacji kont demo:", ustaw_okres_zrzutow())
