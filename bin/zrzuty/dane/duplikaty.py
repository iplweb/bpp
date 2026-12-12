"""Seed the Trylogia demo DB with author and source duplicates, for the
screenshots of docs/redaktor/duplikaty.md (scenario ``duplikaty``).

Run on the ready demo DB (docs/deweloper/zrzuty-ekranu.md), once:

    uv run python src/manage.py shell < bin/zrzuty/dane/duplikaty.py
    uv run python src/manage.py denorm_flush

What it does:

- creates the demo editor ``skrzetuski`` (password == login, ``is_staff``,
  group "wprowadzanie danych"),
- turns one demo author into "Michał Wołodyjowski" (ORCID, title, unit) and adds
  two duplicates of him, as an import would: "M. Wołodyjowski" (2 works, filed
  under a wrong unit) and "Michał Wołodyjowski" (3 works, no ORCID/title),
- puts one journal on the ministerial list (a local PBN journal record
  with an MNiSW ID; nothing is sent to PBN) and splits off 4 of its
  publications into a duplicate source with the same name in capitals
  ("ACTA …") and the same ISSN.

Autora i źródło wybieramy z bazy, a nie po pk/nazwie (nazwy losuje generator
danych demo, a pk zależą od tego, czy baza była już zapełniana): autor to
pierwsza alfabetycznie osoba z aktualną jednostką i co najmniej 3 pracami
w czasopismach, źródło — to z największą liczbą prac (poza czasopismami
z wykazu ministerialnego). Reguły w bpp.demo_data.zrzuty, wspólne ze
scenariuszem ``duplikaty``. Skrypt wypisuje wybór.

The scenario changes the data (merges, remaps), so take screenshots on a
fresh copy of the DB each time.
"""

from django.contrib.auth.models import Group
from django.db import transaction
from password_policies.models import PasswordHistory

from bpp.demo_data.zrzuty import (
    MONGO_ID_ZDUBLOWANEGO_ZRODLA,
    autor_do_zdublowania,
    bledna_jednostka_wolodyjowskiego,
    zrodlo_do_zdublowania,
)
from bpp.models import (
    Autor,
    BppUser,
    Tytul,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Zwarte_Autor,
    Zrodlo,
)
from pbn_api.models import Journal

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

    # demo author -> "Michał Wołodyjowski"
    g = autor_do_zdublowania()
    print(f"Michał Wołodyjowski: dawniej {g} (pk {g.pk})")
    g.nazwisko, g.imiona = "Wołodyjowski", "Michał"
    g.orcid = "0000-0002-1825-0097"  # ORCID's own fictional example record
    g.tytul = Tytul.objects.filter(skrot="dr").first()
    g.save()
    for klass in (Wydawnictwo_Ciagle_Autor, Wydawnictwo_Zwarte_Autor):
        klass.objects.filter(autor=g).update(zapisany_jako="Michał Wołodyjowski")
    jedn = g.aktualna_jednostka
    # a wrong unit: first other unit without subunits, alphabetically
    inna = bledna_jednostka_wolodyjowskiego(g)

    jego = Wydawnictwo_Ciagle.objects.filter(autorzy_set__autor=g)
    wolne = list(
        Wydawnictwo_Ciagle.objects.exclude(pk__in=jego.values("pk"))
        .filter(rok__gte=2023)
        .order_by("pk")[:5]
    )
    d1 = Autor.objects.create(nazwisko="Wołodyjowski", imiona="M.")
    d2 = Autor.objects.create(nazwisko="Wołodyjowski", imiona="Michał")
    for d, prace, jednostka in ((d1, wolne[:2], inna), (d2, wolne[2:], jedn)):
        jednostka.dodaj_autora(d)
        for p in prace:
            p.dodaj_autora(d, jednostka)

    main = zrodlo_do_zdublowania()
    print(f"źródło: {main.nazwa} (ISSN {main.issn}), duplikat: {main.nazwa.upper()}")
    main.pbn_uid = Journal.objects.create(
        mongoId=MONGO_ID_ZDUBLOWANEGO_ZRODLA,
        status="ACTIVE",
        versions=[
            {
                "current": True,
                "object": {"title": main.nazwa, "issn": main.issn, "mniswId": 31337},
            }
        ],
    )
    main.save()
    dup = Zrodlo.objects.create(
        nazwa=main.nazwa.upper(),
        skrot=f"{main.skrot} (dup.)",
        issn=main.issn,
        rodzaj=main.rodzaj,
    )
    for p in Wydawnictwo_Ciagle.objects.filter(zrodlo=main).order_by("-pk")[:4]:
        p.zrodlo = dup
        p.save()
