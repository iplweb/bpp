"""Demo state for the screenshots of docs/redaktor/dwudyscyplinowcy.md.

Run on the Trylogia demo DB (docs/deweloper/zrzuty-ekranu.md):

    uv run python src/manage.py shell < bin/zrzuty/dane/dwudyscyplinowcy.py

The dump has no author with two disciplines and no journal disciplines, so
"Dwudyscyplinowcy" would be empty. This script:

- gives five authors a second discipline (``subdyscyplina``) for some of
  the years 2022-2025 (Jurko Bohun gets "historia", which no journal
  has, so she is deliberately NOT on the list). Trzy osoby to autorzy
  obowiązkowi motywu „trylogia” (zawsze istnieją); dwie pozostałe są
  wybierane z bazy — pierwsi alfabetycznie autorzy, którzy nie mają jeszcze
  tej dyscypliny (skrypt ich wypisuje),
- gives every journal its disciplines for 2022-2025 (po kolei, wg
  alfabetu — nazwy czasopism losuje generator), so part of each author's
  articles match the second discipline and part do not,
- moves a few matching articles of Aleksandra Billewicz to her second
  discipline (so the "Sloty" column has values) and rebuilds the points
  cache of those records,
- computes the author metrics synchronously (``oblicz_metryki``), so the
  "Optymalizacja publikacji" page reached through the "Optymalizuj" button
  shows the author's slot usage instead of "Metryka autora nie istnieje",
- creates the editor account ``skrzetuski`` (is_staff + "wprowadzanie danych").

Updates go through querysets on purpose: database triggers would otherwise
remap the authors' works when their disciplines are edited.
"""

from decimal import Decimal

from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from password_policies.models import PasswordHistory

from bpp.demo_data.zrzuty import (
    LICZBA_N_BIOTECHNOLOGIA,
    LICZBA_N_FILOZOFIA,
    ROK_OKRESU_ZRZUTOW,
    liczba_n_autorzy,
)
from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    BppUser,
    Cache_Punktacja_Autora,
    Dyscyplina_Naukowa,
    Dyscyplina_Zrodla,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
    Zrodlo,
)
from bpp.models.sloty.core import IPunktacjaCacher

LATA = range(2022, 2026)
CT_WC = ContentType.objects.get_for_model(Wydawnictwo_Ciagle)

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


def dyscyplina(nazwa):
    return Dyscyplina_Naukowa.objects.get(nazwa=nazwa)


filozofia = dyscyplina("filozofia")
archeologia = dyscyplina("archeologia")
teologia = dyscyplina("nauki teologiczne")
biotechnologia = dyscyplina("biotechnologia")
historia = dyscyplina("historia")

# --- second disciplines ---------------------------------------------------
# (first name, surname, second discipline, years)
# Autorzy obowiązkowi motywu „trylogia” — zawsze są w danych demo.
OBOWIAZKOWI = [
    ("Aleksandra", "Billewicz", archeologia, LATA),
    ("Bogusław", "Radziwiłł", filozofia, LATA),
    ("Jurko", "Bohun", historia, LATA),
]
# Pozostali dwaj — z bazy, nie po nazwisku (te losuje generator danych demo).
# Bez osób z bin/zrzuty/dane/liczba-n-faq.py — druga dyscyplina zatarłaby np.
# „75% przy jednej dyscyplinie” na zrzutach scenariusza ``liczba-n-faq``.
Z_LICZBY_N = [
    a.pk
    for grupa in (LICZBA_N_FILOZOFIA, LICZBA_N_BIOTECHNOLOGIA)
    for a in liczba_n_autorzy(*grupa)
]
WYBIERANI = [(teologia, range(2023, 2026)), (archeologia, range(2024, 2026))]


def autor_obowiazkowy(imiona, nazwisko):
    autor = (
        Autor.objects.filter(imiona=imiona, nazwisko=nazwisko).order_by("pk").first()
    )
    if autor is None:
        raise SystemExit(
            f"Brak autora {imiona} {nazwisko} — wygeneruj dane demo wg "
            "docs/deweloper/zrzuty-ekranu.md (motyw „trylogia”)."
        )
    return autor


DWUDYSCYPLINOWCY = [
    (autor_obowiazkowy(imiona, nazwisko), sub, lata)
    for imiona, nazwisko, sub, lata in OBOWIAZKOWI
]
for sub, lata in WYBIERANI:
    autor = (
        Autor.objects.filter(autor_dyscyplina__rok__in=list(lata))
        .exclude(autor_dyscyplina__dyscyplina_naukowa=sub)
        .exclude(pk__in=[a.pk for a, _, _ in DWUDYSCYPLINOWCY] + Z_LICZBY_N)
        .distinct()
        .order_by("nazwisko", "imiona", "pk")
        .first()
    )
    if autor is None:
        raise SystemExit(
            f"Brak autora bez dyscypliny „{sub.nazwa}” — wygeneruj dane demo wg "
            "docs/deweloper/zrzuty-ekranu.md."
        )
    DWUDYSCYPLINOWCY.append((autor, sub, lata))

for autor, sub, lata in DWUDYSCYPLINOWCY:
    print(f"{autor}: druga dyscyplina {sub.nazwa}, lata {lata.start}-{lata.stop - 1}")
    Autor_Dyscyplina.objects.filter(autor=autor, rok__in=list(lata)).update(
        subdyscyplina_naukowa=sub,
        procent_dyscypliny=Decimal("70.00"),
        procent_subdyscypliny=Decimal("30.00"),
    )

# --- journal disciplines --------------------------------------------------
# Po kolei wg alfabetu, a nie po pierwszym słowie nazwy: nazwy czasopism
# losuje generator danych demo z puli motywu, a ta się zmienia.
DYSCYPLINY_ZRODEL = [
    [filozofia, archeologia],
    [teologia],
    [archeologia, biotechnologia],
    [filozofia],
    [biotechnologia],
    [teologia, filozofia],
]
for i, zrodlo in enumerate(Zrodlo.objects.order_by("nazwa", "pk")):
    for d in DYSCYPLINY_ZRODEL[i % len(DYSCYPLINY_ZRODEL)]:
        for rok in LATA:
            Dyscyplina_Zrodla.objects.get_or_create(
                zrodlo=zrodlo, rok=rok, dyscyplina=d
            )

# --- a few articles already counted in the second discipline --------------
olenka = DWUDYSCYPLINOWCY[0][0]
przeniesione = (
    Wydawnictwo_Ciagle_Autor.objects.filter(
        autor=olenka,
        rekord__rok__in=[2023, 2024],
        rekord__zrodlo__dyscyplina_zrodla__dyscyplina=archeologia,
    )
    .distinct()
    .order_by("rekord__rok", "rekord__tytul_oryginalny")[:2]
)
rekordy = [wca.rekord for wca in przeniesione]
Wydawnictwo_Ciagle_Autor.objects.filter(pk__in=[w.pk for w in przeniesione]).update(
    dyscyplina_naukowa=archeologia
)
for rekord in rekordy:
    cacher = IPunktacjaCacher(rekord)
    cacher.removeEntries()
    cacher.rebuildEntries()

# Punkty i sloty prac są denormalizowane: bez przeliczenia zaległości po
# wcześniejszych skryptach metryki liczyłyby się z nieaktualnych danych.
call_command("denorm_flush")

# --- artykuł z 2022 r. pasujący do obu dyscyplin --------------------------
# Przykład 1 na stronie: w filozofii udział jest „niewybrany”, po zmianie na
# archeologię — „wybrany”. Bierzemy artykuł Aleksandry Billewicz z 2022 r.
# z najmniejszą liczbą punktów i dopisujemy archeologię jego czasopismu
# (dyscypliny czasopism losuje generator danych demo).
praca_2022 = (
    Cache_Punktacja_Autora.objects.filter(
        autor=olenka,
        dyscyplina=filozofia,
        rekord_id__in=[
            [CT_WC.pk, pk]
            for pk in Wydawnictwo_Ciagle_Autor.objects.filter(
                autor=olenka, rekord__rok=2022
            ).values_list("rekord_id", flat=True)
        ],
    )
    .order_by("pkdaut", "rekord_id")
    .first()
)
if praca_2022 is None:
    raise SystemExit("Brak artykułu Aleksandry Billewicz z 2022 r. ze slotem.")
praca_2022 = Wydawnictwo_Ciagle.objects.get(pk=praca_2022.rekord_id[1])
for d in (filozofia, archeologia):
    Dyscyplina_Zrodla.objects.get_or_create(
        zrodlo=praca_2022.zrodlo, rok=2022, dyscyplina=d
    )
print(f"praca z 2022 r. do zmiany dyscypliny: {praca_2022} ({praca_2022.zrodlo})")

# --- author metrics (synchronously) ---------------------------------------
# okres zrzutów (2022-2025), a nie domyślny — bieżący 2026-2030 jest pusty
call_command("oblicz_metryki", okres=ROK_OKRESU_ZRZUTOW, nadpisz=True)

print("OK: dwudyscyplinowcy seeded")
