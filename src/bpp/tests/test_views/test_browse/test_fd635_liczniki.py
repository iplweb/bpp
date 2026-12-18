"""FD#635 — pasek liczników na stronie głównej uczelni.

Administrator wybiera liczniki w Uczelni (``liczniki_strony_glownej``).
Domyślnie lista jest pusta i paska nie ma. Liczby dotyczą tylko bieżącej
uczelni i pomijają rekordy o statusach korekty ukrytych w podglądzie.
"""

import pytest
from denorm import denorms
from django.urls import reverse
from model_bakery import baker

from bpp import liczniki_strony_glownej as L
from bpp.models import Jednostka, Uczelnia, Wydawnictwo_Ciagle, Wydawnictwo_Zwarte
from bpp.views.browse import get_uczelnia_context_data

WSZYSTKIE = [klucz for klucz, _ in L.LICZNIKI_CHOICES]


def _liczniki(uczelnia):
    return {
        licznik["klucz"]: licznik["wartosc"]
        for licznik in get_uczelnia_context_data(uczelnia)["liczniki"]
    }


def _strona_glowna(client, uczelnia):
    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200
    return res.content.decode("utf-8")


def _widoczne_jednostki(uczelnia):
    return Jednostka.objects.filter(uczelnia=uczelnia, widoczna=True).count()


def _praca(model, autor, jednostka, **kw):
    pub = baker.make(model, **kw)
    pub.dodaj_autora(
        autor, jednostka, zapisany_jako="X", afiliuje=jednostka.skupia_pracownikow
    )
    return pub


def test_formatuj_liczbe():
    assert L.formatuj_liczbe(7) == "7"
    assert L.formatuj_liczbe(12345) == "12\u00a0345"
    assert L.formatuj_liczbe(1234567) == "1\u00a0234\u00a0567"


@pytest.mark.django_db
def test_domyslnie_brak_paska(client, uczelnia):
    assert Uczelnia.objects.get(pk=uczelnia.pk).liczniki_strony_glownej == []
    assert get_uczelnia_context_data(uczelnia)["liczniki"] == []
    assert "uczelnia__liczniki" not in _strona_glowna(client, uczelnia)


@pytest.mark.django_db
def test_pokazuje_tylko_wybrane(client, uczelnia, autor_jan_kowalski, jednostka):
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2020)
    denorms.flush()
    # Kolejność zapisu nie ma znaczenia — na stronie kolejność z CHOICES.
    uczelnia.liczniki_strony_glownej = [L.LATA, L.REKORDY]
    uczelnia.save()

    assert [x["klucz"] for x in get_uczelnia_context_data(uczelnia)["liczniki"]] == [
        L.REKORDY,
        L.LATA,
    ]

    content = _strona_glowna(client, uczelnia)
    assert "uczelnia__liczniki" in content
    assert "Rekordy w bazie" in content
    assert f'href="{reverse("bpp:browse_lata")}"' in content
    assert "Prace habilitacyjne" not in content
    assert "uczelnia__licznik-etykieta\">Autorzy<" not in content


@pytest.mark.django_db
def test_wartosci_licznikow(
    uczelnia, autor_jan_kowalski, jednostka, obca_jednostka, zrodlo
):
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2018, zrodlo=zrodlo)
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2021, zrodlo=zrodlo)
    _praca(Wydawnictwo_Zwarte, autor_jan_kowalski, jednostka, rok=2020)
    # Autor zapisany tylko na jednostkę obcą nie jest „autorem z uczelni”.
    obcy = baker.make("bpp.Autor", nazwisko="Obcy", imiona="Ktoś")
    _praca(Wydawnictwo_Zwarte, obcy, obca_jednostka, rok=2019)
    baker.make(
        "bpp.Praca_Doktorska",
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        rok=2015,
    )
    denorms.flush()
    uczelnia.liczniki_strony_glownej = WSZYSTKIE
    uczelnia.pokazuj_tylko_jednostki_nadrzedne = False
    uczelnia.save()

    wynik = _liczniki(uczelnia)

    assert wynik[L.REKORDY] == "5"
    assert wynik[L.ARTYKULY] == "2"
    assert wynik[L.KSIAZKI] == "2"
    assert wynik[L.DOKTORATY] == "1"
    assert wynik[L.HABILITACJE] == "0"
    assert wynik[L.AUTORZY] == "1"
    assert wynik[L.ZRODLA] == "1"
    assert wynik[L.LATA] == "2015–2021"
    assert wynik[L.JEDNOSTKI] == str(_widoczne_jednostki(uczelnia))


@pytest.mark.django_db
def test_lata_bez_rekordow_pomijane(uczelnia):
    uczelnia.liczniki_strony_glownej = [L.LATA, L.REKORDY]
    uczelnia.save()
    assert _liczniki(uczelnia) == {L.REKORDY: "0"}


@pytest.mark.django_db
def test_ukryte_statusy_wykluczone(
    uczelnia, autor_jan_kowalski, jednostka, przed_korekta, zrodlo
):
    _praca(Wydawnictwo_Ciagle, autor_jan_kowalski, jednostka, rok=2020)
    _praca(
        Wydawnictwo_Ciagle,
        autor_jan_kowalski,
        jednostka,
        rok=2031,
        zrodlo=zrodlo,
        status_korekty=przed_korekta,
    )
    denorms.flush()
    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)
    uczelnia.liczniki_strony_glownej = [L.REKORDY, L.ARTYKULY, L.ZRODLA, L.LATA]
    uczelnia.save()

    assert _liczniki(uczelnia) == {
        L.REKORDY: "1",
        L.ARTYKULY: "1",
        L.ZRODLA: "0",
        L.LATA: "2020",
    }


@pytest.mark.django_db
def test_autorzy_tylko_z_widocznych_prac(
    uczelnia, autor_jan_kowalski, jednostka, przed_korekta
):
    _praca(
        Wydawnictwo_Ciagle,
        autor_jan_kowalski,
        jednostka,
        status_korekty=przed_korekta,
    )
    denorms.flush()
    uczelnia.liczniki_strony_glownej = [L.AUTORZY]
    uczelnia.save()
    assert _liczniki(uczelnia) == {L.AUTORZY: "1"}

    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)
    assert _liczniki(uczelnia) == {L.AUTORZY: "0"}


@pytest.mark.django_db
def test_izolacja_uczelni(
    uczelnia1,
    uczelnia2,
    autor_uczelnia1,
    autor_uczelnia2,
    jednostka_uczelnia1,
    jednostka_uczelnia2,
):
    zrodlo1 = baker.make("bpp.Zrodlo")
    zrodlo2 = baker.make("bpp.Zrodlo")
    _praca(
        Wydawnictwo_Ciagle,
        autor_uczelnia1,
        jednostka_uczelnia1,
        rok=2010,
        zrodlo=zrodlo1,
    )
    for rok in (1990, 2025):
        _praca(
            Wydawnictwo_Ciagle,
            autor_uczelnia2,
            jednostka_uczelnia2,
            rok=rok,
            zrodlo=zrodlo2,
        )
    _praca(Wydawnictwo_Zwarte, autor_uczelnia2, jednostka_uczelnia2, rok=2000)
    baker.make("bpp.Jednostka", uczelnia=uczelnia2, nazwa="Dodatkowa U2")
    denorms.flush()
    for u in (uczelnia1, uczelnia2):
        u.liczniki_strony_glownej = WSZYSTKIE
        u.pokazuj_tylko_jednostki_nadrzedne = False
        u.save()

    wynik1 = _liczniki(uczelnia1)
    assert wynik1[L.REKORDY] == "1"
    assert wynik1[L.ARTYKULY] == "1"
    assert wynik1[L.KSIAZKI] == "0"
    assert wynik1[L.AUTORZY] == "1"
    assert wynik1[L.ZRODLA] == "1"
    assert wynik1[L.LATA] == "2010"
    assert wynik1[L.JEDNOSTKI] == str(_widoczne_jednostki(uczelnia1))

    wynik2 = _liczniki(uczelnia2)
    assert wynik2[L.REKORDY] == "3"
    assert wynik2[L.LATA] == "1990–2025"
    assert int(wynik2[L.JEDNOSTKI]) > int(wynik1[L.JEDNOSTKI])


@pytest.mark.django_db
def test_admin_pole_liczniki(admin_client, admin_user, rf, uczelnia):
    from django.contrib import admin

    request = rf.get("/")
    request.user = admin_user
    form_class = admin.site._registry[Uczelnia].get_form(request, uczelnia)
    pole = form_class(instance=uczelnia).fields["liczniki_strony_glownej"]
    assert [k for k, _ in pole.choices] == WSZYSTKIE
    assert pole.clean([L.AUTORZY, L.REKORDY]) == [L.AUTORZY, L.REKORDY]
    assert pole.clean([]) == []

    res = admin_client.get(reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,)))
    assert res.status_code == 200
    assert 'name="liczniki_strony_glownej"' in res.content.decode("utf-8")
