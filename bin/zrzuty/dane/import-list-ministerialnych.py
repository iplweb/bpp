"""Demo state for the screenshots of docs/redaktor/import-list-ministerialnych.md.

Run on the Trylogia demo DB (docs/deweloper/zrzuty-ekranu.md):

    uv run python src/manage.py shell < bin/zrzuty/dane/import-list-ministerialnych.py

What this does:

- creates the editor account ``skrzetuski`` (is_staff + "wprowadzanie danych"),
- wipes the points and disciplines of the demo journals for the demo year
  (``WYKAZ_DEMO_ROK`` in bin/zrzuty/scenariusze/import_list_ministerialnych.py)
  and the editor's earlier ministerial-list imports,
- makes sure the BPP journals of the made-up list (WYKAZ_DEMO_WIERSZE in
  bin/zrzuty/scenariusze/import_list_ministerialnych.py) exist:
  generator danych demo losuje nazwy i ISSN-y czasopism, więc brakujące
  dostają nazwę i ISSN z wykazu — kolejne alfabetycznie czasopisma spoza wykazu,
- seeds a few values the made-up ministerial list then compares against:
  one journal with different points, one with identical points and
  disciplines, one with a discipline the list no longer has.

Idempotent: re-running restores the same state, so the scenario
``import-list-ministerialnych`` (which saves an import) can be re-run.
"""

from django.contrib.auth.models import Group
from password_policies.models import PasswordHistory

from bpp.demo_data.zrzuty import ZRODLA_Z_WYKAZU, brak, issn_zdublowane
from bpp.models import BppUser, Dyscyplina_Naukowa, Zrodlo
from import_list_ministerialnych.models import ImportListMinisterialnych

# keep in sync with WYKAZ_DEMO_ROK
# in bin/zrzuty/scenariusze/import_list_ministerialnych.py
ROK = 2025
# Czasopisma z wykazu, które mają być w BPP (nazwa, ISSN): ZRODLA_Z_WYKAZU
# w bpp.demo_data.zrzuty — zgodnie z WYKAZ_DEMO_WIERSZE
# w bin/zrzuty/scenariusze/import_list_ministerialnych.py.

u, _ = BppUser.objects.get_or_create(
    username="skrzetuski",
    defaults=dict(
        email="skrzetuski@example.com", first_name="Jan", last_name="Skrzetuski"
    ),
)
u.is_staff = True
u.set_password(u.username)
u.save()
u.groups.add(Group.objects.get(name="wprowadzanie danych"))
if not PasswordHistory.objects.filter(user=u).exists():
    PasswordHistory.objects.create(user=u, password=u.password)

for op in ImportListMinisterialnych.objects.filter(owner=u):
    op.plik.delete(save=False)  # keeps file names (and breadcrumbs) suffix-free
    op.delete()

# Generator danych demo losuje nazwy i ISSN-y czasopism (po rozszerzeniu puli
# nazw motywu w commicie 4be76d7aa ten sam --seed daje inne), więc czasopisma
# z wykazu, których brakuje, tworzymy z kolejnych alfabetycznie czasopism
# spoza wykazu — deterministycznie i z ich dotychczasowymi pracami. Bez
# czasopism, których ISSN ma też inne czasopismo (np. pary z
# bin/zrzuty/dane/duplikaty.py): zmiana nazwy rozbiłaby taką parę.
issny = [issn for _, issn in ZRODLA_Z_WYKAZU]
wolne = iter(
    Zrodlo.objects.exclude(issn__in=issny + issn_zdublowane()).order_by("nazwa", "pk")
)
for nazwa, issn in ZRODLA_Z_WYKAZU:
    if Zrodlo.objects.filter(issn=issn).exists():
        continue
    z = next(wolne, None)
    if z is None:
        brak(f"czasopismo, które można przemianować na „{nazwa}”")
    print(f"{z.nazwa} ({z.issn}) -> {nazwa} ({issn})")
    z.nazwa, z.issn = nazwa, issn
    z.save()

for z in Zrodlo.objects.all():
    z.punktacja_zrodla_set.filter(rok=ROK).delete()
    z.dyscyplina_zrodla_set.filter(rok=ROK).delete()


def ustaw(issn, punkty, dyscypliny):
    z = Zrodlo.objects.get(issn=issn)
    z.punktacja_zrodla_set.create(rok=ROK, punkty_kbn=punkty)
    for nazwa in dyscypliny:
        z.dyscyplina_zrodla_set.create(
            rok=ROK, dyscyplina=Dyscyplina_Naukowa.objects.get(nazwa=nazwa)
        )


# Acta Sarmackie: 70 in BPP, 100 in the list; one discipline more in the list.
ustaw("6746-8071", 70, ["filozofia"])
# Folia Kresowe: identical points and disciplines.
ustaw("7109-3248", 40, ["archeologia", "historia"])
# Roczniki Kresowe: a discipline the list no longer assigns.
ustaw("9938-6774", 100, ["historia", "nauki teologiczne"])

print(f"Demo import-list-ministerialnych ready (rok {ROK}).")
