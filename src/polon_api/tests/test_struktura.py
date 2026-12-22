"""Porównanie struktury uczelni z POL-on z jednostkami BPP (FD 695).

Prawdziwej odpowiedzi ``units`` jeszcze nie widzieliśmy (konto bez roli
w module „Instytucje”) — atrapy mają kształt ``UnitDetailsDto``
z publicznej specyfikacji OpenAPI ``institutions-api``.
"""

import uuid

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from reversion.models import Version

from bpp.models import Jednostka
from polon_api import struktura
from polon_api.models import PolonRekord, RodzajDanych
from polon_api.pobieranie import pobierz

from .atrapy import FakeResponse, TrasySession, jednostka_polon, odpowiedz_tokena
from .conftest import INSTYTUCJA


def _u(n):
    return str(uuid.UUID(int=n))


U_WYDZIAL, U_KATEDRA, U_ZAKLAD, U_NOWA, U_NOWA_DZIECKO, U_ZLIKW = map(_u, range(1, 7))


def _rekord(uczelnia, dane):
    teraz = timezone.now()
    return PolonRekord.objects.create(
        uczelnia=uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.JEDNOSTKA,
        identyfikator=dane["uuid"],
        dane={k: v for k, v in dane.items() if k != "childUnits"},
        pierwsze_pobranie=teraz,
        ostatnie_pobranie=teraz,
    )


def _jednostki_polon(uczelnia, *jednostki):
    for j in jednostki:
        _rekord(uczelnia, j)


def _jednostka(uczelnia, nazwa, parent=None, **pola):
    return baker.make(
        Jednostka,
        uczelnia=uczelnia,
        nazwa=nazwa,
        skrot=nazwa[:20],
        parent=parent,
        **pola,
    )


def _wiersz(porownanie, nazwa):
    for w in porownanie.wiersze:
        if (w.polon and w.polon.nazwa == nazwa) or (
            w.polon is None and w.jednostka and w.jednostka.nazwa == nazwa
        ):
            return w
    raise AssertionError(f"brak wiersza {nazwa}")


@pytest.fixture
def struktura_apoz(uczelnia, polon_instytucja):
    """POL-on: wydział → katedra → zakład, jednostka zlikwidowana, jednostka
    nowa z dzieckiem; BPP: wydział (powiązany po UUID), katedra (ta sama
    nazwa), zakład pod złym rodzicem, jednostka tylko w BPP."""
    _jednostki_polon(
        uczelnia,
        jednostka_polon(U_WYDZIAL, "Wydział Inżynierii Bezpieczeństwa"),
        jednostka_polon(U_KATEDRA, "Katedra Ratownictwa", parentUuid=U_WYDZIAL),
        jednostka_polon(U_ZAKLAD, "Zakład Gaśnictwa", parentUuid=U_KATEDRA),
        jednostka_polon(
            U_ZLIKW,
            "Dział Żywienia",
            liquidationDate="2024-12-31",
            status="LIQUIDATED",
        ),
        jednostka_polon(U_NOWA, "Centrum Badawcze", parentUuid=U_WYDZIAL),
        jednostka_polon(U_NOWA_DZIECKO, "Pracownia Badań", parentUuid=U_NOWA),
    )
    wydzial = _jednostka(uczelnia, "Wydział Inżynierii Bezp.", polon_uuid=U_WYDZIAL)
    katedra = _jednostka(uczelnia, "Katedra  ratownictwa", parent=wydzial)
    zaklad = _jednostka(uczelnia, "Zakład Gaśnictwa", parent=wydzial)
    zywienie = _jednostka(uczelnia, "Dział Żywienia")
    tylko_bpp = _jednostka(uczelnia, "Jednostka domyślna")
    return {
        "wydzial": wydzial,
        "katedra": katedra,
        "zaklad": zaklad,
        "zywienie": zywienie,
        "tylko_bpp": tylko_bpp,
    }


@pytest.mark.django_db
def test_porownanie_stany_i_roznice(uczelnia, struktura_apoz):
    p = struktura.porownaj(uczelnia)
    S = struktura.Stan

    wydzial = _wiersz(p, "Wydział Inżynierii Bezpieczeństwa")
    assert wydzial.stan == S.POWIAZANA
    assert wydzial.jednostka == struktura_apoz["wydzial"]
    assert any("Nazwa" in r for r in wydzial.roznice)

    katedra = _wiersz(p, "Katedra Ratownictwa")
    assert katedra.stan == S.PROPOZYCJA  # wielkość liter i odstępy pominięte
    assert katedra.jednostka == struktura_apoz["katedra"]
    assert katedra.poziom == 1
    # Różnicę nazwy widać dokładnie, choć dopasowanie ją pomija.
    assert any("Nazwa" in r for r in katedra.roznice)

    zaklad = _wiersz(p, "Zakład Gaśnictwa")
    assert zaklad.stan == S.PROPOZYCJA
    assert zaklad.poziom == 2
    # W POL-on pod katedrą (proponowaną do powiązania), w BPP pod wydziałem.
    assert any(
        "Jednostka nadrzędna: POL-on „Katedra Ratownictwa”" in r for r in zaklad.roznice
    )

    zywienie = _wiersz(p, "Dział Żywienia")
    assert any(
        "Aktywność: POL-on zlikwidowana 2024-12-31, BPP aktualna" in r
        for r in zywienie.roznice
    )

    assert _wiersz(p, "Centrum Badawcze").stan == S.TYLKO_POLON
    assert _wiersz(p, "Jednostka domyślna").stan == S.TYLKO_BPP
    assert dict((s, n) for s, _, n in p.liczby()) == {
        S.POWIAZANA: 1,
        S.PROPOZYCJA: 3,
        S.TYLKO_POLON: 2,
        S.TYLKO_BPP: 1,
    }


@pytest.mark.django_db
def test_kolejnosc_drzewa_polon(uczelnia, struktura_apoz):
    nazwy = [w.polon.nazwa for w in struktura.porownaj(uczelnia).wiersze if w.polon]
    # Korzenie alfabetycznie, dzieci zaraz pod rodzicem.
    assert nazwy == [
        "Dział Żywienia",
        "Wydział Inżynierii Bezpieczeństwa",
        "Centrum Badawcze",
        "Pracownia Badań",
        "Katedra Ratownictwa",
        "Zakład Gaśnictwa",
    ]


@pytest.mark.django_db
def test_rodzic_spoza_jednostek_to_korzen(uczelnia, polon_instytucja):
    """Jednostki najwyższego poziomu mogą mieć w ``parentUuid`` UUID samej
    instytucji — to nie jest brakujący rodzic."""
    _jednostki_polon(
        uczelnia, jednostka_polon(U_WYDZIAL, "Rektorat", parentUuid=str(INSTYTUCJA))
    )
    rektorat = _jednostka(uczelnia, "Rektorat")
    w = _wiersz(struktura.porownaj(uczelnia), "Rektorat")
    assert w.stan == struktura.Stan.PROPOZYCJA
    assert w.jednostka == rektorat
    assert w.roznice == [] and w.uwagi == []


@pytest.mark.django_db
def test_nazwa_bez_polskich_znakow_proponowana(uczelnia, polon_instytucja):
    _jednostki_polon(uczelnia, jednostka_polon(U_WYDZIAL, "Dział Finansowo-Księgowy"))
    _jednostka(uczelnia, "Dział Finansowo-Ksiegowy")
    w = _wiersz(struktura.porownaj(uczelnia), "Dział Finansowo-Księgowy")
    assert w.stan == struktura.Stan.PROPOZYCJA
    assert w.roznice == [
        "Nazwa: POL-on „Dział Finansowo-Księgowy”, BPP „Dział Finansowo-Ksiegowy”"
    ]


@pytest.mark.django_db
def test_bez_propozycji_przy_powtorzonej_nazwie(uczelnia, polon_instytucja):
    _jednostki_polon(
        uczelnia,
        jednostka_polon(U_WYDZIAL, "Wydział A"),
        jednostka_polon(U_KATEDRA, "Wydział B"),
        jednostka_polon(U_ZAKLAD, "Sekretariat", parentUuid=U_WYDZIAL),
        jednostka_polon(U_NOWA, "Sekretariat", parentUuid=U_KATEDRA),
    )
    _jednostka(uczelnia, "Sekretariat")
    p = struktura.porownaj(uczelnia)
    sekretariaty = [w for w in p.wiersze if w.polon and w.polon.nazwa == "Sekretariat"]
    assert [w.stan for w in sekretariaty] == [struktura.Stan.TYLKO_POLON] * 2
    assert "kilka jednostek o tej nazwie" in sekretariaty[0].uwagi[0]
    assert [w.stan for w in p.wiersze if w.polon is None] == [struktura.Stan.TYLKO_BPP]


@pytest.mark.django_db
def test_uuid_spoza_pobranych_danych(uczelnia, polon_instytucja):
    _jednostka(uczelnia, "Stara jednostka", polon_uuid=_u(99))
    w = _wiersz(struktura.porownaj(uczelnia), "Stara jednostka")
    assert w.stan == struktura.Stan.TYLKO_BPP
    assert "którego nie ma w pobranych danych POL-on" in w.uwagi[0]


@pytest.mark.django_db
def test_plan_dopisania_z_rodzicem_dopisywanym_w_tym_samym_planie(
    uczelnia, struktura_apoz
):
    p = struktura.porownaj(uczelnia)
    akcje = {
        U_NOWA_DZIECKO: struktura.AKCJA_DOPISZ,
        U_NOWA: struktura.AKCJA_DOPISZ,
        U_KATEDRA: f"{struktura.AKCJA_POWIAZ}{struktura_apoz['katedra'].pk}",
    }
    operacje, bledy = struktura.zaplanuj(p, akcje)
    assert bledy == []
    # Kolejność drzewa POL-on: rodzic przed dzieckiem.
    assert [op.polon.uuid for op in operacje] == [U_NOWA, U_NOWA_DZIECKO, U_KATEDRA]
    nowa, dziecko, _ = operacje
    assert nowa.rodzic == struktura_apoz["wydzial"]
    assert dziecko.rodzic is None and dziecko.rodzic_uuid == U_NOWA
    assert "(dopisywaną wyżej)" in dziecko.opis(p.polon)


@pytest.mark.django_db
def test_plan_bledy(uczelnia, struktura_apoz):
    katedra = struktura_apoz["katedra"]
    p = struktura.porownaj(uczelnia)
    _, bledy = struktura.zaplanuj(
        p,
        {
            # Już powiązana po UUID.
            U_WYDZIAL: struktura.AKCJA_DOPISZ,
            # Ta sama jednostka BPP dla dwóch jednostek POL-on.
            U_KATEDRA: f"{struktura.AKCJA_POWIAZ}{katedra.pk}",
            U_ZAKLAD: f"{struktura.AKCJA_POWIAZ}{katedra.pk}",
            # Rodzic („Centrum Badawcze”) ani dopisywany, ani powiązany.
            U_NOWA_DZIECKO: struktura.AKCJA_DOPISZ,
            # Nazwa zajęta w BPP — trzeba powiązać, nie dopisać.
            U_ZLIKW: struktura.AKCJA_DOPISZ,
            _u(77): struktura.AKCJA_DOPISZ,
        },
    )
    tekst = "\n".join(bledy)
    assert "jest już powiązana z jednostką BPP" in tekst
    assert "wybrano dla dwóch jednostek POL-on" in tekst
    assert "jednostka nadrzędna „Centrum Badawcze” nie ma odpowiednika" in tekst
    assert "„Dział Żywienia”: jednostka o tej nazwie jest już w BPP" in tekst
    assert "nie ma w pobranych danych" in tekst


@pytest.mark.django_db
def test_zastosuj_powiazanie_i_dopisanie_z_historia(
    uczelnia, struktura_apoz, admin_user
):
    katedra = struktura_apoz["katedra"]
    _jednostki_polon(
        uczelnia,
        jednostka_polon(
            _u(8),
            "Pracownia Zlikwidowana",
            parentUuid=U_KATEDRA,
            liquidationDate="2020-01-01",
        ),
    )
    p = struktura.porownaj(uczelnia)
    operacje, bledy = struktura.zaplanuj(
        p,
        {
            U_KATEDRA: f"{struktura.AKCJA_POWIAZ}{katedra.pk}",
            U_NOWA: struktura.AKCJA_DOPISZ,
            U_NOWA_DZIECKO: struktura.AKCJA_DOPISZ,
            _u(8): struktura.AKCJA_DOPISZ,
        },
    )
    assert bledy == []
    assert struktura.zastosuj(uczelnia, operacje, admin_user) == (1, 3)

    katedra.refresh_from_db()
    assert str(katedra.polon_uuid) == U_KATEDRA
    centrum = Jednostka.objects.get(polon_uuid=U_NOWA)
    assert centrum.parent == struktura_apoz["wydzial"]
    assert centrum.uczelnia == uczelnia and centrum.aktualna
    pracownia = Jednostka.objects.get(polon_uuid=U_NOWA_DZIECKO)
    assert pracownia.parent == centrum
    assert pracownia.wydzial == struktura_apoz["wydzial"]
    zlikwidowana = Jednostka.objects.get(polon_uuid=_u(8))
    assert zlikwidowana.parent == katedra
    assert not zlikwidowana.aktualna

    for j in (katedra, centrum, pracownia):
        wersja = Version.objects.get_for_object(j).first()
        assert "Porównanie struktury uczelni z POL-on" in (wersja.revision.comment)

    po = struktura.porownaj(uczelnia)
    assert _wiersz(po, "Pracownia Badań").stan == struktura.Stan.POWIAZANA
    assert _wiersz(po, "Katedra Ratownictwa").stan == struktura.Stan.POWIAZANA


@pytest.mark.django_db
def test_ekran_porownania(admin_client, uczelnia, struktura_apoz):
    res = admin_client.get(reverse("polon_api:struktura"))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "Katedra Ratownictwa" in tresc
    assert "Jednostka domyślna" in tresc
    # Propozycja po nazwie jest wybrana w formularzu, ale nic nie zapisano.
    katedra = struktura_apoz["katedra"]
    assert f'value="powiaz:{katedra.pk}" selected' in tresc
    katedra.refresh_from_db()
    assert katedra.polon_uuid is None

    res = admin_client.get(reverse("polon_api:struktura"), {"stan": "tylko_bpp"})
    tresc = res.content.decode()
    assert "Jednostka domyślna" in tresc
    assert "Centrum Badawcze" not in tresc


@pytest.mark.django_db
def test_ekran_bez_pobranych_jednostek(admin_client, uczelnia, polon_instytucja):
    _jednostka(uczelnia, "Rektorat")
    tresc = admin_client.get(reverse("polon_api:struktura")).content.decode()
    assert "Brak pobranych jednostek z POL-on" in tresc
    assert "Rektorat" in tresc


@pytest.mark.django_db
def test_podglad_nie_zapisuje_a_zapis_zapisuje(admin_client, uczelnia, struktura_apoz):
    katedra = struktura_apoz["katedra"]
    dane = {
        f"akcja-{U_KATEDRA}": f"powiaz:{katedra.pk}",
        f"akcja-{U_NOWA}": "dopisz",
        f"akcja-{U_ZAKLAD}": "",
    }
    res = admin_client.post(reverse("polon_api:struktura_podglad"), dane)
    tresc = res.content.decode()
    assert res.status_code == 200
    assert "Powiązanie: jednostka BPP „Katedra  ratownictwa”" in tresc
    assert "Dopisanie: „Centrum Badawcze”" in tresc
    assert f'name="akcja-{U_NOWA}" value="dopisz"' in tresc
    assert (
        not Jednostka.objects.filter(polon_uuid__isnull=False)
        .exclude(pk=struktura_apoz["wydzial"].pk)
        .exists()
    )

    res = admin_client.post(reverse("polon_api:struktura_zapisz"), dane)
    assert res.status_code == 302
    katedra.refresh_from_db()
    assert str(katedra.polon_uuid) == U_KATEDRA
    assert Jednostka.objects.filter(polon_uuid=U_NOWA).exists()


@pytest.mark.django_db
def test_zapis_po_zmianie_stanu_nic_nie_zapisuje(
    admin_client, uczelnia, struktura_apoz
):
    """Między podglądem a zapisem ktoś powiązał jednostkę — cały plan
    odrzucony, nic nie zapisane."""
    katedra = struktura_apoz["katedra"]
    dane = {f"akcja-{U_KATEDRA}": f"powiaz:{katedra.pk}", f"akcja-{U_NOWA}": "dopisz"}
    Jednostka.objects.filter(pk=katedra.pk).update(polon_uuid=_u(50))
    res = admin_client.post(reverse("polon_api:struktura_zapisz"), dane, follow=True)
    assert "jest już powiązana z UUID" in res.content.decode()
    assert not Jednostka.objects.filter(polon_uuid=U_NOWA).exists()


@pytest.mark.django_db
def test_podglad_bez_uprawnien_do_jednostek(
    client, django_user_model, uczelnia, struktura_apoz
):
    user = django_user_model.objects.create_user(username="polonowiec")
    user.user_permissions.add(
        Permission.objects.get(
            codename="add_polontoken", content_type__app_label="polon_api"
        )
    )
    client.force_login(user)
    dane = {f"akcja-{U_NOWA}": "dopisz"}
    tresc = client.post(reverse("polon_api:struktura_podglad"), dane).content.decode()
    assert "wymaga uprawnienia do dodawania jednostek" in tresc
    client.post(reverse("polon_api:struktura_zapisz"), dane)
    assert not Jednostka.objects.filter(polon_uuid=U_NOWA).exists()


@pytest.mark.django_db
def test_ekran_bez_dostepu(client, django_user_model):
    client.force_login(django_user_model.objects.create_user(username="ktos"))
    assert client.get(reverse("polon_api:struktura")).status_code == 403
    assert client.post(reverse("polon_api:struktura_zapisz")).status_code == 403


@pytest.mark.django_db
def test_od_pobrania_z_api_do_porownania(polon_token, uczelnia):
    """Całość na atrapie odpowiedzi w kształcie z OpenAPI: drzewo
    ``childUnits`` → rekordy → porównanie."""
    drzewo = [
        jednostka_polon(
            U_WYDZIAL,
            "Wydział Inżynierii Bezpieczeństwa",
            parentUuid=str(INSTYTUCJA),
            dzieci=[jednostka_polon(U_KATEDRA, "Katedra Ratownictwa")],
        )
    ]
    sesja = TrasySession(
        {
            "/kind": FakeResponse(200, text="PUBLIC_UNIVERSITY"),
            f"/public-university/{INSTYTUCJA}/units": FakeResponse(200, drzewo),
        },
        odpowiedz_tokena(),
    )
    pobierz(
        polon_token, RodzajDanych.JEDNOSTKA, klient=polon_token.klient(session=sesja)
    )
    wydzial = _jednostka(uczelnia, "Wydział Inżynierii Bezpieczeństwa")
    p = struktura.porownaj(uczelnia)
    katedra = _wiersz(p, "Katedra Ratownictwa")
    assert katedra.polon.rodzic_uuid == U_WYDZIAL  # z childUnits
    assert katedra.stan == struktura.Stan.TYLKO_POLON
    operacje, bledy = struktura.zaplanuj(
        p, {U_WYDZIAL: f"powiaz:{wydzial.pk}", U_KATEDRA: "dopisz"}
    )
    assert bledy == [] and operacje[1].rodzic == wydzial


@pytest.mark.django_db
def test_zastosuj_wycofuje_calosc_gdy_jednostke_powiazano_w_miedzyczasie(
    uczelnia, struktura_apoz, admin_user
):
    katedra = struktura_apoz["katedra"]
    operacje, bledy = struktura.zaplanuj(
        struktura.porownaj(uczelnia),
        {U_NOWA: "dopisz", U_KATEDRA: f"powiaz:{katedra.pk}"},
    )
    assert bledy == []
    Jednostka.objects.filter(pk=katedra.pk).update(polon_uuid=_u(51))
    with pytest.raises(struktura.StrukturaZmieniona):
        struktura.zastosuj(uczelnia, operacje, admin_user)
    assert not Jednostka.objects.filter(polon_uuid=U_NOWA).exists()
