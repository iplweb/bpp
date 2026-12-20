"""Seed the Trylogia demo DB for the screenshots of the "Wyszukiwanie
precyzyjne" series (docs/uzytkownik/wyszukiwanie-precyzyjne*.md, scenarios
``wyszukiwanie-precyzyjne*``).

Run on the ready demo DB (docs/deweloper/zrzuty-ekranu.md), once:

    uv run python src/manage.py shell < bin/zrzuty/dane/wyszukiwanie-precyzyjne.py

What it does, so that every example query on the pages returns something:

- creates the demo editor ``skrzetuski`` (password == login, ``is_staff``,
  group "wprowadzanie danych") — only staff accounts may save search forms,
- creates the demo superuser ``zagloba`` (password == login), for the admin
  list of saved forms,
- gives Impact Factor to the journal articles of 2024 (the demo generator
  leaves IF at zero everywhere),
- removes the DOI from every tenth journal article (the generator gives
  every record a DOI),
- creates two saved search forms owned by ``skrzetuski``: a public one (prace
  obecnej jednostki autorki konta „olenka” — wybranej z bazy, bo nazwy
  jednostek losuje generator danych demo) and a private one.

Re-running this script is safe.
"""

from decimal import Decimal

from django.contrib.auth.models import Group
from django.db import transaction
from multiseek.logic import EQUAL_FEMALE, EQUAL_NONE, GREATER_OR_EQUAL, IN_RANGE
from multiseek.models import SearchForm
from multiseek.util import make_field
from password_policies.models import PasswordHistory

from bpp.demo_data import zrzuty
from bpp.models import BppUser, Wydawnictwo_Ciagle
from bpp.multiseek_registry.fields import (
    JednostkaQueryObject,
    NazwiskoIImieQueryObject,
    PunktyKBNQueryObject,
    ZakresLatQueryObject,
)
from bpp.views.browse import zrob_formularz

with transaction.atomic():
    u, _ = BppUser.objects.get_or_create(
        username="skrzetuski",
        defaults=dict(
            email="skrzetuski@example.com",
            first_name="Jan",
            last_name="Skrzetuski",
        ),
    )
    u.set_password(u.username)
    u.is_staff = True
    u.save()
    u.groups.add(Group.objects.get(name="wprowadzanie danych"))
    PasswordHistory.objects.create(user=u, password=u.password)

    admin, _ = BppUser.objects.get_or_create(
        username="zagloba",
        defaults=dict(
            email="zagloba@example.com",
            first_name="Onufry",
            last_name="Zagłoba",
        ),
    )
    admin.set_password(admin.username)
    admin.is_staff = admin.is_superuser = True
    admin.save()
    PasswordHistory.objects.create(user=admin, password=admin.password)

    # --- Impact Factor on the 2024 journal articles ---------------------------
    for n, wc in enumerate(Wydawnictwo_Ciagle.objects.filter(rok=2024).order_by("pk")):
        if n % 3 == 2:
            continue  # leave some at zero, so "IF > 0" really narrows the list
        wc.impact_factor = Decimal("0.5") + Decimal(n % 9) * Decimal("0.75")
        wc.save()

    # --- journal articles without DOI -----------------------------------------
    for n, wc in enumerate(Wydawnictwo_Ciagle.objects.order_by("pk")):
        if n % 10 == 0 and wc.doi:
            wc.doi = None
            wc.save()

    # --- saved search forms ---------------------------------------------------
    # Autorka konta „olenka” i jej obecna jednostka — z bazy, nie po pk ani
    # nazwie (nazwy jednostek losuje generator danych demo).
    # Wspólne ze scenariuszami wyszukiwania (bpp.demo_data.zrzuty).
    olenka = zrzuty.olenka()
    klinika = zrzuty.aktualna_jednostka(olenka)
    print("jednostka w formularzu:", klinika.nazwa)
    formularze = {
        f"{klinika.nazwa} — prace od 100 pkt": (
            True,
            zrob_formularz(
                [make_field(JednostkaQueryObject, EQUAL_FEMALE, klinika.pk)],
                [make_field(PunktyKBNQueryObject, GREATER_OR_EQUAL, "100")],
            ),
        ),
        "Aleksandra Billewicz — prace 2020–2024": (
            False,
            zrob_formularz(
                [make_field(NazwiskoIImieQueryObject, EQUAL_NONE, olenka.pk)],
                [make_field(ZakresLatQueryObject, IN_RANGE, "[2020,2024]")],
            ),
        ),
    }
    for nazwa, (publiczny, dane) in formularze.items():
        SearchForm.objects.update_or_create(
            name=nazwa, defaults=dict(owner=u, public=publiczny, data=dane)
        )
