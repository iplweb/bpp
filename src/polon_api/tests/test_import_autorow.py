import uuid

import pytest
from django.urls import reverse
from django.utils import timezone
from liveops.testing import MockProgress
from model_bakery import baker

from bpp.models import (
    Autor,
    Autor_Jednostka,
    Funkcja_Autora,
    Grupa_Pracownicza,
    Tytul,
    Wymiar_Etatu,
)
from polon_api.models import (
    ImportAutorowPolon,
    PolonRekord,
    RodzajDanych,
    WierszImportuAutorowPolon,
)

from .atrapy import szczegoly_pracownika

INSTYTUCJA = uuid.UUID("00000000-0000-4000-0000-000000000002")
ORCID = "0000-0002-1825-0097"


@pytest.fixture
def polaczenie(polon_token):
    return polon_token


def _rekord(polaczenie, ident="e1", **kw):
    teraz = timezone.now()
    return PolonRekord.objects.create(
        uczelnia=polaczenie.uczelnia,
        instytucja_uuid=INSTYTUCJA,
        rodzaj=RodzajDanych.PRACOWNIK,
        identyfikator=ident,
        dane={"employeeId": ident, "name": "Jan", "surname": "Nowak"},
        szczegoly=szczegoly_pracownika(**kw),
        szczegoly_pobrano=teraz,
        pierwsze_pobranie=teraz,
        ostatnie_pobranie=teraz,
    )


def _uruchom(polaczenie, owner, zapisz=False, **kw):
    imp = ImportAutorowPolon.objects.create(
        owner=owner, uczelnia=polaczenie.uczelnia, zapisz_zmiany_do_bazy=zapisz, **kw
    )
    imp.run(MockProgress(imp))
    return imp


@pytest.fixture
def slowniki(db):
    grupa = Grupa_Pracownicza.objects.get_or_create(
        nazwa="pracownik badawczo-dydaktyczny"
    )[0]
    etat = Wymiar_Etatu.objects.get_or_create(nazwa="pełny etat")[0]
    funkcja = Funkcja_Autora.objects.get_or_create(nazwa="dziekan", skrot="dziek.")[0]
    tytul = Tytul.objects.get_or_create(
        skrot="dr hab.", defaults={"nazwa": "doktor habilitowany"}
    )[0]
    return grupa, etat, funkcja, tytul


@pytest.mark.django_db
def test_podglad_nic_nie_zmienia_a_zapis_uzupelnia_puste_pola(
    polaczenie, admin_user, jednostka, slowniki
):
    grupa, etat, funkcja, tytul = slowniki
    jednostka.skupia_pracownikow = True
    jednostka.uczelnia = polaczenie.uczelnia
    jednostka.save()
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", tytul=None)
    aj = Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    _rekord(polaczenie, funkcja="dziekan")

    podglad = _uruchom(polaczenie, admin_user)
    (w,) = podglad.wiersze.all()
    assert w.status == WierszImportuAutorowPolon.Status.ZMIANY
    assert w.autor == autor
    assert any("ORCID" in z for z in w.zmiany)
    assert any("grupa" in z for z in w.zmiany)
    autor.refresh_from_db()
    assert autor.polon_id is None and autor.orcid is None

    zapis = _uruchom(polaczenie, admin_user, zapisz=True)
    assert zapis.statystyki["zmiany"] == 1
    autor.refresh_from_db()
    aj.refresh_from_db()
    assert autor.polon_id == "e1"
    assert autor.orcid == ORCID
    assert autor.tytul == tytul
    assert aj.grupa_pracownicza == grupa
    assert aj.wymiar_etatu == etat
    assert aj.funkcja == funkcja

    # Idempotentnie: kolejny przebieg nie ma zmian.
    ponownie = _uruchom(polaczenie, admin_user, zapisz=True)
    assert ponownie.wiersze.get().status == WierszImportuAutorowPolon.Status.BEZ_ZMIAN


@pytest.mark.django_db
def test_nie_nadpisuje_wypelnionych_pol(polaczenie, admin_user, slowniki):
    *_, tytul = slowniki
    inny_tytul = Tytul.objects.get_or_create(skrot="dr", defaults={"nazwa": "doktor"})[
        0
    ]
    autor = baker.make(
        Autor,
        imiona="Jan",
        nazwisko="Nowak",
        orcid="0000-0001-5109-3700",
        tytul=inny_tytul,
        polon_id="e1",
    )
    _rekord(polaczenie)

    w = _uruchom(polaczenie, admin_user, zapisz=True).wiersze.get()
    autor.refresh_from_db()
    assert autor.orcid == "0000-0001-5109-3700"
    assert autor.tytul == inny_tytul
    assert any("ORCID: w BPP" in u for u in w.uwagi)
    assert any("Aktualizuj tytuły" in u for u in w.uwagi)
    assert any("brak bieżącego zatrudnienia" in u for u in w.uwagi)

    # Z jawną decyzją tytuł zostaje zaktualizowany.
    _uruchom(polaczenie, admin_user, zapisz=True, aktualizuj_tytuly=True)
    autor.refresh_from_db()
    assert autor.tytul == tytul


@pytest.mark.django_db
def test_niedopasowany_pracownik_nie_tworzy_autora(polaczenie, admin_user):
    _rekord(polaczenie, orcid=None)
    imp = _uruchom(polaczenie, admin_user, zapisz=True)
    assert imp.wiersze.get().status == WierszImportuAutorowPolon.Status.NIEDOPASOWANY
    assert not Autor.objects.exists()


@pytest.mark.django_db
def test_inny_identyfikator_polon_pomija_autora(polaczenie, admin_user):
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", orcid=ORCID, polon_id="x")
    _rekord(polaczenie)
    w = _uruchom(polaczenie, admin_user, zapisz=True).wiersze.get()
    assert w.status == WierszImportuAutorowPolon.Status.POMINIETY
    autor.refresh_from_db()
    assert autor.polon_id == "x"


@pytest.mark.django_db
def test_panel_podglad_i_zastosuj(
    admin_client, admin_user, polaczenie, mocker, django_capture_on_commit_callbacks
):
    enqueue = mocker.patch.object(ImportAutorowPolon, "enqueue")
    res = admin_client.post(
        reverse("polon_api:import_autorow"),
        {},
    )
    imp = ImportAutorowPolon.objects.get()
    assert res.status_code == 302
    assert not imp.zapisz_zmiany_do_bazy

    imp.run(MockProgress(imp))
    imp.finished_successfully = True
    imp.save()
    imp.finished_on = timezone.now()
    imp.save()
    strona = admin_client.get(imp.get_absolute_url())
    assert strona.status_code == 200
    assert "Zapisz zmiany do bazy" in strona.content.decode()
    url = reverse("polon_api:import_autorow_zastosuj", args=[imp.pk])
    assert admin_client.get(url).status_code == 200
    with django_capture_on_commit_callbacks(execute=True):
        assert admin_client.post(url).status_code == 302
    imp.refresh_from_db()
    assert imp.zapisz_zmiany_do_bazy
    enqueue.assert_called_once()

    lista = reverse("admin:polon_api_importautorowpolon_changelist")
    assert admin_client.get(lista).status_code == 200
    zmiana = reverse("admin:polon_api_importautorowpolon_change", args=[imp.pk])
    assert admin_client.get(zmiana).status_code == 200
    wyniki = reverse("polon_api:import_autorow_wyniki", args=[imp.pk])
    assert admin_client.get(wyniki + "?status=zmiany").status_code == 200


@pytest.mark.django_db
def test_panel_import_dyscyplin_tworzy_import_z_api(admin_client, polaczenie, mocker):
    from import_polon.models import ImportPlikuPolon

    mocker.patch.object(ImportPlikuPolon, "enqueue")
    _rekord(polaczenie, oswiadczenie_od="2019-10-01")
    url = reverse("polon_api:import_dyscyplin")
    assert admin_client.get(url).status_code == 200
    # POL-on nie ma danych za 2018 (oświadczenia od 2019) — rok odrzucony.
    res = admin_client.post(url, {"rok": 2018, "ukryj_niezmatchowanych_autorow": "on"})
    assert res.status_code == 200
    assert "POL-on nie ma danych za 2018" in res.content.decode()
    assert not ImportPlikuPolon.objects.exists()
    res = admin_client.post(url, {"rok": 2025, "ukryj_niezmatchowanych_autorow": "on"})
    assert res.status_code == 302
    imp = ImportPlikuPolon.objects.get()
    assert imp.zrodlo == ImportPlikuPolon.Zrodlo.API
    assert imp.uczelnia == polaczenie.uczelnia
    assert not imp.zapisz_zmiany_do_bazy


def _import_z_wierszami(admin_user, ile):
    imp = baker.make(ImportAutorowPolon, owner=admin_user)
    for nr in range(ile):
        baker.make(
            WierszImportuAutorowPolon,
            parent=imp,
            polon_id=f"p{nr}",
            osoba=f"Osoba {nr:03d}",
            status=(
                WierszImportuAutorowPolon.Status.ZMIANY
                if nr % 2
                else WierszImportuAutorowPolon.Status.BEZ_ZMIAN
            ),
            zmiany=[f"zmiana {nr}"],
            uwagi=[],
        )
    return imp


@pytest.mark.django_db
def test_wyniki_importu_autorow_stronicowanie(admin_client, admin_user):
    imp = _import_z_wierszami(admin_user, 60)
    url = reverse("polon_api:import_autorow_wyniki", args=[imp.pk])

    tresc = admin_client.get(url).content.decode()
    assert "Wierszy: 60" in tresc
    assert "Osoba 024" in tresc and "Osoba 025" not in tresc  # 25 na stronie
    assert "bpp-tabela-szeroka" in tresc

    tresc = admin_client.get(url + "?na_stronie=50&page=2").content.decode()
    assert "Osoba 050" in tresc and "Osoba 049" not in tresc

    # Nieznana liczba na stronie → domyślna.
    res = admin_client.get(url + "?na_stronie=100000")
    assert res.context["na_stronie"] == 25


@pytest.mark.django_db
def test_wyniki_importu_autorow_xlsx_z_filtrem(admin_client, admin_user):
    from io import BytesIO

    from openpyxl import load_workbook

    imp = _import_z_wierszami(admin_user, 6)
    url = reverse("polon_api:import_autorow_wyniki_xlsx", args=[imp.pk])
    res = admin_client.get(url + "?status=zmiany")
    assert res.status_code == 200
    assert "attachment" in res["Content-Disposition"]
    ws = load_workbook(BytesIO(res.content)).active
    assert ws["A1"].value == "Pracownik w POL-on"
    osoby = [ws.cell(row=r, column=1).value for r in range(2, ws.max_row + 1)]
    assert osoby == ["Osoba 001", "Osoba 003", "Osoba 005"]
    assert ws["F2"].value == "zmiana 1"


def _autor_z_zatrudnieniem(polaczenie, jednostka):
    jednostka.skupia_pracownikow = True
    jednostka.uczelnia = polaczenie.uczelnia
    jednostka.save()
    autor = baker.make(Autor, imiona="Jan", nazwisko="Nowak", tytul=None)
    aj = Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    return autor, aj


@pytest.mark.django_db
def test_grupa_ze_slownika_kodow_bd(polaczenie, admin_user, jednostka):
    """W bazie z importu z pliku grupy bywają kodami („b”, „bd”, „d”) —
    „Pracownik badawczo-dydaktyczny” z POL-on to „bd”, nie brak w słowniku."""
    bd = Grupa_Pracownicza.objects.create(nazwa="bd")
    Grupa_Pracownicza.objects.create(nazwa="d")
    _autor, aj = _autor_z_zatrudnieniem(polaczenie, jednostka)
    _rekord(polaczenie, grupa="Pracownik badawczo-dydaktyczny")

    _uruchom(polaczenie, admin_user, zapisz=True)
    aj.refresh_from_db()
    assert aj.grupa_pracownicza == bd
    assert Grupa_Pracownicza.objects.count() == 2


@pytest.mark.django_db
def test_brakujace_pozycje_slownikow_dopisane_dopiero_przy_zapisie(
    polaczenie, admin_user, jednostka
):
    from bpp.models import StanowiskoDydaktyczne

    _autor, aj = _autor_z_zatrudnieniem(polaczenie, jednostka)
    _rekord(polaczenie, licznik=1, mianownik=2, stanowisko="Adiunkt")

    podglad = _uruchom(polaczenie, admin_user)
    zmiany = podglad.wiersze.get().zmiany
    assert any("wymiar etatu: ustawiam „0,5” (nowa pozycja" in z for z in zmiany)
    assert any("stanowisko: ustawiam „Adiunkt” (nowa pozycja" in z for z in zmiany)
    assert not Wymiar_Etatu.objects.exists()
    assert not StanowiskoDydaktyczne.objects.exists()

    _uruchom(polaczenie, admin_user, zapisz=True)
    aj.refresh_from_db()
    assert aj.wymiar_etatu.nazwa == "0,5"
    assert aj.stanowisko.nazwa == "Adiunkt"
    assert aj.grupa_pracownicza.nazwa.lower() == "pracownik badawczo-dydaktyczny"


@pytest.mark.django_db
def test_stanowisko_inne_pomijane(polaczenie, admin_user, jednostka):
    from bpp.models import StanowiskoDydaktyczne

    _autor, aj = _autor_z_zatrudnieniem(polaczenie, jednostka)
    _rekord(polaczenie, stanowisko="Inne")
    imp = _uruchom(polaczenie, admin_user, zapisz=True)
    assert any("„Inne” w POL-on — pomijam" in u for u in imp.wiersze.get().uwagi)
    assert not StanowiskoDydaktyczne.objects.exists()


def test_formularze_domyslne_i_limit_roku():
    from django.utils import timezone

    from polon_api.forms import ImportAutorowForm, ImportDyscyplinForm

    assert ImportAutorowForm().fields["aktualizuj_tytuly"].initial is True
    biezacy = timezone.localdate().year
    assert ImportDyscyplinForm({"rok": biezacy}, pierwszy_rok=2019).is_valid()
    form = ImportDyscyplinForm({"rok": biezacy + 1}, pierwszy_rok=2019)
    assert not form.is_valid() and "rok" in form.errors
    # Bez żadnych oświadczeń w pobranych danych — żadnego roku.
    assert not ImportDyscyplinForm({"rok": biezacy}).is_valid()


@pytest.mark.django_db
def test_import_api_za_rok_bez_danych_przerwany(polaczenie, admin_user):
    from import_polon.models import ImportPlikuPolon
    from polon_api.import_dyscyplin import (
        analyze_api_import_polon,
        pierwszy_rok_danych,
    )

    _rekord(polaczenie, oswiadczenie_od="2019-10-01")
    assert pierwszy_rok_danych(polaczenie.uczelnia) == 2019
    imp = baker.make(
        ImportPlikuPolon,
        uczelnia=polaczenie.uczelnia,
        zrodlo=ImportPlikuPolon.Zrodlo.API,
        rok=2018,
    )
    with pytest.raises(ValueError, match="nie ma danych za rok 2018"):
        analyze_api_import_polon(None, imp, MockProgress(imp))


@pytest.mark.django_db
def test_import_bez_logowania_komunikat_z_linkiem(admin_client):
    from django.urls import reverse

    for nazwa in ("polon_api:import_dyscyplin", "polon_api:import_autorow"):
        odp = admin_client.get(reverse(nazwa), follow=True)
        tresc = odp.content.decode()
        assert reverse("polon_api:zaloguj") in tresc
        assert "zaloguj się do POL-on" in tresc
