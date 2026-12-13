"""Demo state for the screenshots of docs/administrator/zglaszanie-publikacji.md.

Run on the Trylogia demo DB (docs/deweloper/zrzuty-ekranu.md):

    uv run python src/manage.py shell < bin/zrzuty/dane/admin-zglaszanie-publikacji.py

- creates the editor account ``skrzetuski`` (is_staff + "wprowadzanie danych"
  + "zgłoszenia publikacji") and the superuser ``zagloba`` (the university
  settings and the Administracja menu are superuser screens),
- assigns ``skrzetuski`` to one faculty (pierwszy alfabetycznie)
  in "Obsługa zgłoszeń prac - wydziały",
  so that list is not empty,
- sets the submission form options to the values the page describes
  (button shown to everyone, no login required, fee questions for articles
  and monographs only).
"""

from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory

from bpp.const import GR_WPROWADZANIE_DANYCH, GR_ZGLOSZENIA_PUBLIKACJI
from bpp.demo_data.zrzuty import wydzial_zgloszen
from bpp.models import BppUser, Uczelnia
from zglos_publikacje.models import Obslugujacy_Zgloszenia_Wydzialow


def konto(username, email, first_name, last_name, **flags):
    u, _ = BppUser.objects.get_or_create(
        username=username,
        defaults=dict(email=email, first_name=first_name, last_name=last_name),
    )
    u.set_password(u.username)  # demo DB only: password == login
    for k, v in flags.items():
        setattr(u, k, v)
    u.save()
    if not PasswordHistory.objects.filter(user=u).exists():
        PasswordHistory.objects.create(user=u, password=u.password)
    return u


skrzetuski = konto(
    "skrzetuski", "skrzetuski@example.com", "Jan", "Skrzetuski", is_staff=True
)
skrzetuski.groups.add(
    Group.objects.get(name=GR_WPROWADZANIE_DANYCH),
    Group.objects.get(name=GR_ZGLOSZENIA_PUBLIKACJI),
)

konto(
    "zagloba",
    "zagloba@example.com",
    "Emiel",
    "Onufry",
    is_staff=True,
    is_superuser=True,
)

# Wydział z bazy, a nie po nazwie (nazwy losuje generator danych demo):
# pierwszy alfabetycznie wydział (bez „Jednostki Domyślnej” i „Obcej
# jednostki”, które też nie mają nadrzędnej) — wspólne ze scenariuszem
# ``admin-zglaszanie-publikacji``.
wydzial = wydzial_zgloszen()
Obslugujacy_Zgloszenia_Wydzialow.objects.get_or_create(user=skrzetuski, wydzial=wydzial)

Uczelnia.objects.update(
    pokazuj_formularz_zglaszania_publikacji="always",
    wymagaj_logowania_zglos_publikacje=False,
    wymagaj_oplatach_artykul=True,
    wymagaj_oplatach_monografia=True,
    wymagaj_oplatach_rozdzial=False,
    wymagaj_oplatach_inne=False,
)
print("OK: skrzetuski, zagloba, obsługujący zgłoszenia dla:", wydzial)
