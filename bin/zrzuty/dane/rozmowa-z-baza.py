"""Stan demo do zrzutów docs/redaktor/rozmowa-z-baza-ai.md.

    uv run python src/manage.py shell < bin/zrzuty/dane/rozmowa-z-baza.py

Zrzuty powstają bez sieci, więc rozmowa jest wpisana do bazy: pytania,
zapytania i zużycie tokenów pochodzą z prawdziwej rozmowy z Mistral 5 Flash na
danych demo, a osoby, liczby i prace liczymy tu z bazy. Wyjątek: w rozmowach
z listy ``dialogi`` tokeny i koszt są przybliżone, a zapytania ułożone ręcznie na
wzór odpowiedzi modelu. Klucz API jest zmyślony:
bez niego BPP zamiast czatu pokazuje instrukcję konfiguracji.

Uruchom po ``asystent-ai.py`` (konto superużytkownika ``zagloba``).
"""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.db.models import F
from django.test import RequestFactory
from password_policies.models import PasswordHistory

from ai_search import czat, funkcje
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


def zuzycie(wyslane, odebrane, koszt):
    return {"wyslane": wyslane, "odebrane": odebrane, "koszt": koszt}


def policzone(pytanie, query, tokeny, model="rekord"):
    """Odpowiedź z listą: BPP wykonuje zapytanie tak jak w czacie."""
    tura = czat._wynik(model, query, uczelnia)
    assert tura["liczba"], f"puste: {query}"
    return tura | {"pytanie": pytanie, "tresc": pytanie, "zuzycie": zuzycie(*tokeny)}


zadanie = RequestFactory(headers={"host": "localhost"}).get("/")
zadanie.user = redaktor


def strona(pytanie, parametry, tokeny):
    """Odpowiedź z przyciskiem „Otwórz”: ranking albo tabela krzyżowa."""
    cel = funkcje.otworz(zadanie, parametry)
    assert not cel.blad, cel.blad
    return {
        "rodzaj": "strona",
        "pytanie": pytanie,
        "tresc": pytanie,
        "opis": str(cel.opis),
        "adres": cel.adres,
        "wybor": cel.wybor,
        "zuzycie": zuzycie(*tokeny),
    }


def wydzialy(pytanie, licz, tokeny):
    return strona(
        pytanie,
        funkcje.ParametryZestawienia(
            nazwa="zestawienie",
            wiersze="wydzial",
            kolumny="rok",
            licz=licz,
            warunek="rok >= 2021 and rok <= 2024",
        ),
        tokeny,
    )


# Od najstarszej. Wypełniają listę „Twoje rozmowy”, a dwie ostatnie są na
# zrzutach 05 i 06 (kilka wiadomości w jednym oknie).
dialogi = [
    [
        policzone(
            "autorzy bez ORCID, którzy opublikowali coś w 2024 roku",
            "orcid = None and autorzy.rekord.rok = 2024",
            (25140, 44, "0.0041"),
            model="autor",
        )
    ],
    [
        strona(
            "najczęściej cytowani autorzy od 2022 roku",
            funkcje.ParametryRankinguAutorow(
                nazwa="ranking_autorow", od_roku=2022, wedlug="cytowania"
            ),
            (25133, 52, "0.0042"),
        )
    ],
    [policzone("publikacje z 2024 roku", "rok = 2024", (25128, 29, "0.0041"))],
    [
        {
            "rodzaj": "dopytanie",
            "pytanie": "pokaż najlepsze prace",
            "tresc": "pokaż najlepsze prace",
            "tekst": "Według czego wybrać najlepsze prace?",
            "opcje": [
                "prace za co najmniej 100 punktów",
                "prace z Impact Factor powyżej 5",
                "prace cytowane ponad 50 razy",
            ],
            "zuzycie": zuzycie(25119, 71, "0.0042"),
        },
        policzone(
            "prace za co najmniej 100 punktów",
            "punkty_kbn >= 100",
            (25236, 31, "0.0041"),
        ),
    ],
    [
        wydzialy(
            "ile prac miał każdy wydział w latach 2021–2024",
            "liczba",
            (25142, 63, "0.0042"),
        ),
        wydzialy("a impactu ile mieli?", "impact_factor", (25260, 64, "0.0042")),
        wydzialy("a punkty MNiSW?", "punkty_kbn", (25371, 64, "0.0043")),
    ],
]
for ile_dni, tury in zip((9, 6, 5, 2, 1), dialogi, strict=True):
    dawna = Rozmowa.objects.create(user=redaktor, uczelnia=uczelnia, tury=tury)
    Rozmowa.objects.filter(pk=dawna.pk).update(
        zmieniona=F("zmieniona") - timedelta(days=ile_dni, minutes=37 * ile_dni)
    )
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
