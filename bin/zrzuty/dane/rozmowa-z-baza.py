"""Stan demo do zrzutów docs/redaktor/rozmowa-z-baza-ai.md.

    uv run python src/manage.py shell < bin/zrzuty/dane/rozmowa-z-baza.py

Zrzuty powstają bez sieci, więc rozmowa jest wpisana do bazy: pytania,
zapytania i zużycie tokenów pochodzą z prawdziwej rozmowy z Mistral 5 Flash na
danych demo, a osoby, liczby i prace liczymy tu z bazy. Klucz API jest zmyślony:
bez niego BPP zamiast czatu pokazuje instrukcję konfiguracji.

Uruchom po ``asystent-ai.py`` (konto superużytkownika ``zagloba``).
"""

from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory

from ai_search import czat
from ai_search.models import AISearchQuery, Rozmowa, UstawieniaAI
from bpp.models import Autor, BppUser, Rekord, Uczelnia

uczelnia = Uczelnia.objects.first()
UstawieniaAI.objects.update_or_create(
    uczelnia=uczelnia,
    defaults={"tryb": UstawieniaAI.Tryb.WLASNY, "klucz_api": "demo" + "-0000"},
)

redaktor, _ = BppUser.objects.get_or_create(
    username="skrzetuski",
    defaults=dict(
        email="skrzetuski@example.com", first_name="Jan", last_name="Skrzetuski"
    ),
)
redaktor.set_password(redaktor.username)  # tylko baza demo: hasło = login
redaktor.is_staff = True
redaktor.save()
redaktor.groups.add(Group.objects.get(name="wprowadzanie danych"))
if not PasswordHistory.objects.filter(user=redaktor).exists():
    PasswordHistory.objects.create(user=redaktor, password=redaktor.password)


def ile_prac(autor):
    return Rekord.objects.filter(autorzy__autor=autor).distinct().count()


kowalscy = sorted(
    Autor.objects.filter(nazwisko="Kowalski"), key=ile_prac, reverse=True
)[:6]
wybrany = kowalscy[0]


def wynik(pytanie, query, wyslane, odebrane, koszt):
    prace = Rekord.objects.filter(autorzy__autor=wybrany).distinct()
    if "rok" in query:
        prace = prace.filter(rok__gte=2022)
    prace = prace.order_by("-rok", "tytul_oryginalny_sort")
    return {
        "rodzaj": "wynik",
        "pytanie": pytanie,
        "tresc": pytanie,
        "model": "rekord",
        "query": query,
        "liczba": prace.count(),
        "pierwsze": [list(p.pk) for p in prace[: czat.ILE_PIERWSZYCH]],
        "zuzycie": {"wyslane": wyslane, "odebrane": odebrane, "koszt": koszt},
    }


Rozmowa.objects.filter(user=redaktor).delete()
Rozmowa.objects.create(
    user=redaktor,
    uczelnia=uczelnia,
    tury=[
        {
            "rodzaj": "osoby",
            "pytanie": "znajdź prace Kowalskiego",
            "tresc": "znajdź prace Kowalskiego",
            "nazwa": "Kowalski",
            "wiecej": False,
            "kandydaci": [a.pk for a in kowalscy],
            "zuzycie": {"wyslane": 25123, "odebrane": 41, "koszt": "0.0041"},
        }
    ],
)
rozmowa = Rozmowa.objects.create(
    user=redaktor,
    uczelnia=uczelnia,
    ustalone={"kowalski": {"nazwa": "Kowalski", "numery": [wybrany.pk]}},
    tury=[
        wynik(
            f"prace, których autorem jest {wybrany}",
            f"autorzy.autor.id = {wybrany.pk}",
            25204,
            47,
            "0.0042",
        ),
        wynik(
            "tylko od 2022",
            f"autorzy.autor.id = {wybrany.pk} and rok >= 2022",
            25311,
            58,
            "0.0043",
        ),
    ],
)
for tura in rozmowa.tury:  # koszt rozmowy w panelu pochodzi z dziennika
    AISearchQuery.objects.create(
        rozmowa=rozmowa,
        user=redaktor,
        uczelnia=uczelnia,
        pytanie=tura["pytanie"],
        wygenerowany_query=tura["query"],
        success=True,
        cost_pln=tura["zuzycie"]["koszt"],
    )
print("rozmowa-z-baza demo ready:", [str(a) for a in kowalscy])
