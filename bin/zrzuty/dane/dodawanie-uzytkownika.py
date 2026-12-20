"""Stan danych demo do zrzutów strony docs/administrator/dodawanie-uzytkownika.md.

Uruchom na bazie demo (motyw Trylogia, docs/deweloper/zrzuty-ekranu.md):

    uv run python src/manage.py shell < bin/zrzuty/dane/dodawanie-uzytkownika.py

- zakłada konto ``podbipieta``: dostęp do modułu redagowania + grupy
  „administracja” i „wprowadzanie danych”, bez statusu superużytkownika
  (tak wygląda konto osoby, która u klienta zakłada użytkowników),
- zakłada konto ``charlamp``, które scenariusz dezaktywuje,
- usuwa konto ``mwolodyjowski`` i wpisy dziennika z poprzedniego przebiegu.
"""

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.models import BppUser, Uczelnia


def konto(username, first_name, last_name, *grupy):
    u, _ = BppUser.objects.get_or_create(
        username=username,
        defaults=dict(
            email=f"{username}@example.com",
            first_name=first_name,
            last_name=last_name,
        ),
    )
    u.set_password(u.username)  # tylko baza demo: hasło == login
    u.is_staff = True
    u.is_active = True
    u.save()
    u.groups.set(Group.objects.get(name=n) for n in grupy)
    u.accessible_uczelnie.set(Uczelnia.objects.all())
    if not PasswordHistory.objects.filter(user=u).exists():
        PasswordHistory.objects.create(user=u, password=u.password)
    return u


print(
    konto(
        "podbipieta", "Longinus", "Podbipięta", "administracja", GR_WPROWADZANIE_DANYCH
    )
)
print(konto("charlamp", "Hieronim", "Charłamp", GR_WPROWADZANIE_DANYCH))
print(BppUser.objects.filter(username="mwolodyjowski").delete())
# „Ostatnio edytowane” na pulpicie: bez śladów poprzedniego przebiegu
LogEntry.objects.filter(user__username="podbipieta").delete()
