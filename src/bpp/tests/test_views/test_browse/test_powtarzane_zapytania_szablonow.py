"""Testy liczby zapytań dla publicznych stron: rekordu, jednostki, autora.

Szablony tych stron wielokrotnie odwoływały się do tych samych METOD modelu
(``autorzy_dla_opisu``, ``pracownicy``, ``wspolpracowali``,
``liczba_cytowan``, ``jednostki_gdzie_ma_publikacje``), a każde odwołanie
budowało świeży, niezmaterializowany QuerySet — czyli osobny roundtrip do
bazy. Te testy pilnują, żeby każdy taki zestaw danych był pobierany raz.
"""

from decimal import Decimal

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from model_bakery import baker

from bpp.models import (
    Autor,
    Autor_Jednostka,
    Cache_Punktacja_Autora,
    Cache_Punktacja_Dyscypliny,
    Jednostka,
    RodzajJednostki,
)
from bpp.models.autor import Funkcja_Autora
from bpp.models.fields import OpcjaWyswietlaniaField
from bpp.tests.util import any_ciagle


def _queries(ctx, fragment):
    """Zapytania, których SQL zawiera podany fragment (nazwę tabeli)."""
    return [q["sql"] for q in ctx.captured_queries if fragment in q["sql"]]


def _dodaj_autorow(wydawnictwo_ciagle, jednostka, ile):
    for i in range(ile):
        autor = baker.make(Autor, nazwisko=f"Nazwisko{i:03d}", imiona="Imię")
        wydawnictwo_ciagle.dodaj_autora(
            autor,
            jednostka,
            zapisany_jako=f"Nazwisko{i:03d} Imię",
            kolejnosc=i,
        )


@pytest.mark.django_db
def test_strona_rekordu_autorzy_pobierani_raz(client, uczelnia, wydawnictwo_ciagle):
    """Strona rekordu ma pobrać listę autorów JEDNYM zapytaniem."""
    jednostka = baker.make(Jednostka, uczelnia=uczelnia, skupia_pracownikow=True)
    _dodaj_autorow(wydawnictwo_ciagle, jednostka, 6)

    url = reverse(
        "bpp:browse_praca",
        args=(
            ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
            wydawnictwo_ciagle.pk,
        ),
    )

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(url, follow=True)

    assert res.status_code == 200
    # Jedno zapytanie do tabeli autorstw na całą stronę: lista autorów.
    # ma_procenty i ma_odpiete_dyscypliny liczą się z tej samej listy,
    # bez osobnych EXISTS-ów.
    autorzy = _queries(ctx, 'FROM "bpp_wydawnictwo_ciagle_autor"')
    assert len(autorzy) == 1, f"{len(autorzy)} zapytań o autorów:\n" + "\n".join(
        autorzy
    )
    assert "bpp_typ_odpowiedzialnosci" in autorzy[0]


@pytest.mark.django_db
def test_strona_rekordu_streszczenia_pobierane_raz(
    client, uczelnia, wydawnictwo_ciagle
):
    """Streszczenia rekordu mają być pobrane jednym zapytaniem."""
    jednostka = baker.make(Jednostka, uczelnia=uczelnia, skupia_pracownikow=True)
    _dodaj_autorow(wydawnictwo_ciagle, jednostka, 2)

    url = reverse(
        "bpp:browse_praca",
        args=(
            ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
            wydawnictwo_ciagle.pk,
        ),
    )

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(url, follow=True)

    assert res.status_code == 200
    # PRZED: 6 zapytań (3x EXISTS + 2x SELECT + 1x COUNT). PO: 1 prefetch.
    streszczenia = _queries(ctx, "bpp_wydawnictwo_ciagle_streszczenie")
    assert len(streszczenia) == 1, (
        f"{len(streszczenia)} zapytań o streszczenia:\n" + "\n".join(streszczenia)
    )


@pytest.mark.django_db
def test_strona_rekordu_tabele_slotow_jedno_zapytanie_na_tabele(
    client, uczelnia, wydawnictwo_ciagle, autor_jan_kowalski, jednostka, dyscyplina1
):
    """Tabele „Punkty i sloty”: po jednym zapytaniu na tabelę, bez złączenia
    z uczelnią (``select_related()`` bez argumentów dołączało ją przez
    jednostkę), a licznik i pętla korzystają z tej samej listy."""
    uczelnia.pokazuj_tabele_slotow_na_stronie_rekordu = "always"
    uczelnia.save()
    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)
    Cache_Punktacja_Autora.objects.create(
        rekord_id=[ct.pk, wydawnictwo_ciagle.pk],
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        dyscyplina=dyscyplina1,
        pkdaut=Decimal("50.1234"),
        slot=Decimal("0.75"),
    )
    Cache_Punktacja_Dyscypliny.objects.create(
        rekord_id=[ct.pk, wydawnictwo_ciagle.pk],
        dyscyplina=dyscyplina1,
        uczelnia=uczelnia,
        pkd=Decimal("100.5"),
        slot=Decimal("0.75"),
    )

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(
            reverse("bpp:browse_praca", args=(ct.pk, wydawnictwo_ciagle.pk)),
            follow=True,
        )

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Punkty i sloty autorów" in tresc
    assert str(autor_jan_kowalski) in tresc
    assert "praca-mono__slot-badge--pkdaut" in tresc
    assert "praca-mono__slot-badge--pkd" in tresc

    for tabela in ("bpp_cache_punktacja_autora", "bpp_cache_punktacja_dyscypliny"):
        # Pomijamy EXISTS z ma_punktacje_sloty (UNION ALL obu tabel).
        wiersze = [
            q
            for q in _queries(ctx, f'FROM "{tabela}"')
            if "UNION" not in q and 'AS "a"' not in q
        ]
        assert len(wiersze) == 1, f"{tabela}: {len(wiersze)} zapytań:\n" + (
            "\n".join(wiersze)
        )
        assert '"bpp_uczelnia"."' not in wiersze[0]


@pytest.mark.django_db
def test_strona_rekordu_zewnetrzne_bazy_jednym_zapytaniem(
    client, uczelnia, wydawnictwo_ciagle
):
    """Zewnętrzne bazy danych: jedno zapytanie z dołączoną bazą (wcześniej
    EXISTS, lista i osobne zapytanie o nazwę każdej bazy)."""
    for nazwa in ("Baza Pierwsza", "Baza Druga"):
        baker.make(
            "bpp.Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych",
            rekord=wydawnictwo_ciagle,
            baza=baker.make("bpp.Zewnetrzna_Baza_Danych", nazwa=nazwa),
        )
    ct = ContentType.objects.get_for_model(wydawnictwo_ciagle)

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(
            reverse("bpp:browse_praca", args=(ct.pk, wydawnictwo_ciagle.pk)),
            follow=True,
        )

    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Zewnętrzna baza danych" in tresc
    assert "Baza Pierwsza" in tresc and "Baza Druga" in tresc
    zapytania = _queries(ctx, "zewnetrzna_baza_danych")
    assert len(zapytania) == 1, "\n".join(zapytania)


@pytest.mark.django_db
def test_strona_jednostki_pracownicy_bez_powtorzen(client, uczelnia):
    """Lista pracowników i współpracowników — bez powtarzanych zapytań
    i bez N+1 na ``autor.aktualna_funkcja``."""
    jednostka = baker.make(
        Jednostka, uczelnia=uczelnia, skupia_pracownikow=True, widoczna=True
    )
    funkcja = baker.make(Funkcja_Autora, pokazuj_za_nazwiskiem=True)
    for i in range(12):
        autor = baker.make(
            Autor,
            nazwisko=f"Pracownik{i:03d}",
            imiona="Imię",
            aktualna_jednostka=jednostka,
            aktualna_funkcja=funkcja,
        )
        baker.make(
            Autor_Jednostka,
            autor=autor,
            jednostka=jednostka,
            podstawowe_miejsce_pracy=True,
        )

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("bpp:browse_jednostka", args=(jednostka.slug,)))

    assert res.status_code == 200

    # bpp_autor — PRZED: 9, PO: 4 (kierownik jednostki, PK aktualnych
    # autorów, lista pracowników, lista współpracowników).
    autorzy = _queries(ctx, 'FROM "bpp_autor"')
    assert len(autorzy) <= 4, f"{len(autorzy)} zapytań o autorów:\n" + "\n".join(
        autorzy
    )

    # aktualna_funkcja ma być dociągnięta przez select_related, nie N+1
    # (strażnik na wypadek, gdyby ktoś usunął select_related z pracownicy())
    funkcje = _queries(ctx, 'FROM "bpp_funkcja_autora"')
    assert len(funkcje) == 0, "N+1 na aktualna_funkcja:\n" + "\n".join(funkcje)

    # PRZED: 4 (aktualni_autorzy() liczone od nowa dla pracownicy()
    # i wspolpracowali(), każde po 3 wywołania z szablonu). PO: 1.
    aj = _queries(ctx, 'FROM "bpp_autor_jednostka"')
    assert len(aj) == 1, f"{len(aj)} zapytań o Autor_Jednostka:\n" + "\n".join(aj)


@pytest.mark.django_db
def test_strona_jednostki_podjednostki_bez_powtorzen(client, uczelnia):
    """Podjednostki (aktualne / koła / historyczne) — po jednym zapytaniu."""
    # rodzaj z 'pokazuj_strukture_podjednostek' => strona w stylu wydziałowym,
    # czyli ta z sekcjami podjednostek
    rodzaj = baker.make(RodzajJednostki, pokazuj_strukture_podjednostek=True)
    jednostka = baker.make(
        Jednostka,
        uczelnia=uczelnia,
        rodzaj=rodzaj,
        skupia_pracownikow=True,
        widoczna=True,
    )
    for _ in range(4):
        baker.make(
            Jednostka,
            uczelnia=uczelnia,
            parent=jednostka,
            wydzial=jednostka,
            widoczna=True,
            aktualna=True,
            zarzadzaj_automatycznie=False,
        )

    assert jednostka.aktualne_podjednostki().count() == 4

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("bpp:browse_jednostka", args=(jednostka.slug,)))

    assert res.status_code == 200

    # {% with %} nie może "zgubić" danych — sekcja z podjednostkami i jej
    # licznik mają się nadal renderować.
    tresc = res.content.decode()
    assert "Jednostki aktualne" in tresc
    assert ">4<" in tresc

    # Trzy kategorie podjednostek (aktualne / koła / historyczne) — po jednym
    # zapytaniu na kategorię. PRZED: 16 (widok liczył je raz, a szablon jeszcze
    # trzy razy każdą: nawigacja, licznik w nagłówku, pętla — plus 3 EXISTS-y
    # z wymaga_nawigacji()). PO: 5. Szóste to lista kluczy jednostki
    # i potomków do liczb prac w menu przycisku „Pokaż wszystkie publikacje”.
    podjednostki = _queries(ctx, 'FROM "bpp_jednostka"')
    assert len(podjednostki) <= 6, (
        f"{len(podjednostki)} zapytań o podjednostki:\n" + "\n".join(podjednostki)
    )


@pytest.mark.django_db
def test_strona_autora_agregaty_liczone_raz(
    client,
    admin_user,
    uczelnia,
    autor_jan_kowalski,
    jednostka,
    typy_odpowiedzialnosci,
):
    """``liczba_cytowan`` i ``jednostki_gdzie_ma_publikacje`` — po jednym
    zapytaniu, a ``metryki.count`` nie może być liczone w pętli."""
    # Blok metryk widzą tylko uprawnieni — anonim nie odpytałby metryk wcale.
    client.force_login(admin_user)
    from ewaluacja_metryki.models import MetrykaAutora

    uczelnia.pokazuj_liczbe_cytowan_na_stronie_autora = (
        OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
    )
    uczelnia.save()

    # realistyczne dane: kilka prac z cytowaniami + kilka metryk
    for rok in (2020, 2021, 2022):
        praca = any_ciagle(rok=rok, liczba_cytowan=10)
        praca.dodaj_autora(autor_jan_kowalski, jednostka)

    # MetrykaAutora.save() wylicza pola pochodne z ilorazów: procent =
    # slot_nazbierany / slot_maksymalny * 100 (kolumna numeric(5,2), więc
    # < 1000), a srednia_za_slot_* = punkty / slot (numeric(10,4)). Losowe
    # wartości z model_bakery dają ilorazy przepełniające te kolumny —
    # dlatego podajemy jawnie wszystkie cztery składniki tych działań.
    # (Samo procent_wykorzystania_slotow ustawiać nie ma sensu — save() je
    # nadpisze.)
    for _ in range(3):
        baker.make(
            MetrykaAutora,
            autor=autor_jan_kowalski,
            slot_maksymalny=Decimal("4.0000"),
            slot_nazbierany=Decimal("2.0000"),
            punkty_nazbierane=Decimal("100.0000"),
            slot_wszystkie=Decimal("3.0000"),
            punkty_wszystkie=Decimal("150.0000"),
        )

    with CaptureQueriesContext(connection) as ctx:
        res = client.get(reverse("bpp:browse_autor", args=(autor_jan_kowalski.slug,)))

    assert res.status_code == 200

    # ciężki agregat SUM(liczba_cytowan) po bpp_rekord_mat — maks. 2 razy
    # (liczba_cytowan + liczba_cytowan_afiliowane), nie 3.
    cytowania = [q for q in _queries(ctx, "bpp_rekord_mat") if "SUM(" in q.upper()]
    assert len(cytowania) <= 2, f"{len(cytowania)} agregatów cytowań:\n" + "\n".join(
        cytowania
    )

    # metryki: 1 EXISTS + 1 SELECT; COUNT w pętli po metrykach = regresja
    # PRZED: 5 (EXISTS + SELECT + COUNT dla każdej z 3 metryk). PO: 1.
    metryki = _queries(ctx, "ewaluacja_metryki_metrykaautora")
    assert len(metryki) == 1, f"{len(metryki)} zapytań o metryki:\n" + "\n".join(
        metryki
    )

    # jednostki_gdzie_ma_publikacje — raz, nie dwa razy
    jgmp = [q for q in _queries(ctx, "bpp_autorzy_mat") if 'FROM "bpp_jednostka"' in q]
    assert len(jgmp) == 1, f"{len(jgmp)} zapytań o jednostki autora:\n" + "\n".join(
        jgmp
    )
