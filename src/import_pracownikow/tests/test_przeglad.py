"""Hub „przegląd importu" (PodgladImportuView, T2.2/T2.5)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor, Autor_Jednostka, Jednostka
from import_pracownikow.models import (
    ImportPracownikow,
    ImportPracownikowJednostka,
    ImportPracownikowOdpiecie,
    ImportPracownikowRow,
    ImportPracownikowTytul,
)
from import_pracownikow.pewnosc import (
    STATUS_BRAK,
    STATUS_TWARDY,
    STATUS_WIELU,
    STATUS_ZGADYWANIE,
)


def _imp(owner, stan=ImportPracownikow.STAN_PRZEANALIZOWANY):
    return baker.make(ImportPracownikow, owner=owner, stan=stan)


def _url(imp):
    return reverse("import_pracownikow:przeglad", kwargs={"pk": imp.pk})


def _row(imp, confidence, **kw):
    return baker.make(
        ImportPracownikowRow,
        parent=imp,
        confidence=confidence,
        zmiany_potrzebne=False,
        **kw,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "stan",
    [
        ImportPracownikow.STAN_UTWORZONY,
        ImportPracownikow.STAN_ZMAPOWANY,
        ImportPracownikow.STAN_PRZEANALIZOWANY,
        ImportPracownikow.STAN_ZATWIERDZONY,
        ImportPracownikow.STAN_ZINTEGROWANY,
        ImportPracownikow.STAN_PORZUCONY,
    ],
)
def test_hub_renderuje_sie_w_kazdym_stanie(admin_client, admin_user, stan):
    imp = _imp(admin_user, stan=stan)
    resp = admin_client.get(_url(imp))
    # Hub nie może się wywalać (NoReverseMatch itp.) w żadnym stanie.
    assert resp.status_code == 200
    assert imp.get_stan_display().encode() in resp.content


@pytest.mark.django_db
def test_kafelek_jednostki_ukryty_gdy_zero_decyzji(admin_client, admin_user):
    imp = _imp(admin_user)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk}) not in tresc


@pytest.mark.django_db
def test_kafelek_jednostki_widoczny_z_licznikami(admin_client, admin_user):
    imp = _imp(admin_user)
    baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa="A",
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        utworzona=None,
    )
    baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa="B",
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        utworzona=None,
    )
    baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa="C",
        tryb=ImportPracownikowJednostka.TRYB_ZGADYWANIE,
        utworzona=None,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk}) in tresc
    assert "2 jednostki do utworzenia" in tresc
    assert "1 do sprawdzenia" in tresc


@pytest.mark.django_db
def test_licznik_jednostek_odmienia_liczebnik(admin_client, admin_user):
    """„1 jednostka", nie „1 jednostek" — odmiana przez polish_inflection."""
    imp = _imp(admin_user)
    baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa="A",
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        utworzona=None,
    )
    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert "1 jednostka do utworzenia" in tresc
    assert "1 jednostek" not in tresc


@pytest.mark.django_db
def test_przeglad_pokazuje_nazwe_pliku_bez_sciezki_storage(admin_client, admin_user):
    """Użytkownik widzi samą nazwę pliku, nie wewnętrzną ścieżkę w storage."""
    imp = _imp(admin_user)
    imp.plik_xls.name = "protected/import_pracownikow/kadry-2026.xlsx"
    imp.save(update_fields=["plik_xls"])

    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert "kadry-2026.xlsx" in tresc
    assert "protected/import_pracownikow" not in tresc


@pytest.mark.django_db
def test_kafelek_tytuly_ukryty_gdy_zero_decyzji(admin_client, admin_user):
    imp = _imp(admin_user)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert reverse("import_pracownikow:tytuly", kwargs={"pk": imp.pk}) not in tresc


@pytest.mark.django_db
def test_kafelek_tytuly_widoczny_z_licznikami(admin_client, admin_user):
    imp = _imp(admin_user)
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="a",
        tryb=ImportPracownikowTytul.TRYB_BRAK,
        utworzony=None,
    )
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="b",
        tryb=ImportPracownikowTytul.TRYB_ZGADYWANIE,
        utworzony=None,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert reverse("import_pracownikow:tytuly", kwargs={"pk": imp.pk}) in tresc


@pytest.mark.django_db
def test_liczniki_ludzi_zgodne_z_danymi(admin_client, admin_user):
    # Kafelek osób odsłania się w fazie osób (po zapisaniu struktury).
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    _row(imp, STATUS_TWARDY)
    _row(imp, STATUS_TWARDY)
    _row(imp, STATUS_ZGADYWANIE)
    _row(imp, STATUS_WIELU)
    _row(imp, STATUS_BRAK)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "2 pewnych" in tresc
    assert "1 luźnych" in tresc
    # do akceptacji = wielu (1) + brak (1) = 2
    assert "2 do akceptacji" in tresc


@pytest.mark.django_db
def test_ludzie_gotowe_gdy_zero_do_akceptacji(admin_client, admin_user):
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    _row(imp, STATUS_TWARDY)
    _row(imp, STATUS_ZGADYWANIE)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "0 do akceptacji" in tresc
    assert "gotowe" in tresc


@pytest.mark.django_db
def test_krok1_struktura_w_przeanalizowany(admin_client, admin_user):
    """W podglądzie (Krok 1) hub oferuje TYLKO zapis struktury — dwa przyciski
    strukturalne, BEZ importu osób (pelny). Import osób jest zablokowany.

    „Zapisz jednostki + słowniki" pokazuje się TYLKO gdy są słowniki do
    utworzenia (pokaz_struktura_slowniki) — tu jawnie dodajemy decyzję o
    tytule."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_PRZEANALIZOWANY)
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="prof.",
        tryb=ImportPracownikowTytul.TRYB_BRAK,
        utworzony=None,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert reverse("import_pracownikow:zatwierdz", kwargs={"pk": imp.pk}) in tresc
    assert 'value="jednostki"' in tresc
    assert 'value="struktura"' in tresc
    assert "Zapisz tylko jednostki" in tresc
    assert "Zapisz jednostki + słowniki" in tresc
    # import osób (pelny) NIE jest tu dostępny — dopiero po zapisie struktury
    assert 'value="pelny"' not in tresc
    assert "Zapisz osoby do bazy" not in tresc
    # Krok 2 zapowiedziany jako zablokowany
    assert "Krok 2 — osoby" in tresc


@pytest.mark.django_db
def test_krok2_import_osob_w_strukturze_zintegrowanej(admin_client, admin_user):
    """Po zapisaniu struktury (struktura_zintegrowana) odblokowany jest import
    osób (Krok 2) — przycisk „Zapisz osoby do bazy" z zakresem pelny."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert 'value="pelny"' in tresc
    assert "Zapisz osoby do bazy" in tresc
    # kafelki osób odsłonięte
    assert (
        reverse("import_pracownikow:importpracownikow-results", kwargs={"pk": imp.pk})
        in tresc
    )
    # struktura NIE jest tu do zapisania po raz drugi
    assert 'value="jednostki"' not in tresc


@pytest.mark.django_db
def test_krok2_przycisk_zapisu_za_wymaganym_potwierdzeniem(admin_client, admin_user):
    """Item 5: w Kroku 2 przycisk „Zapisz osoby do bazy" jest w callout warning
    z wymaganym checkboxem potwierdzenia (`required`), a kafle ludzi renderują
    się WEWNĄTRZ calloutu Kroku 2 (nie ma osobnego dolnego wiersza dublującego
    je w tej fazie)."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    # checkbox potwierdzenia jest wymagany (native gate bez JS)
    assert 'name="potwierdzenie_zapisu"' in tresc
    assert "required" in tresc
    # komunikat o zmianie bazy
    assert "zmodyfikuje bazę danych" in tresc
    # kafle ludzi (z XLS + spoza XLS) obecne raz — nie zdublowane
    assert tresc.count('fi-torso"></span> Ludzie z XLS') == 1
    assert tresc.count("Ludzie spoza XLS") == 1


@pytest.mark.django_db
def test_krok1_tytuly_wszystkie_w_bazie_bez_przyciskow(admin_client, admin_user):
    """Gdy wszystkie tytuły z pliku są już w bazie (twarde dopasowania, zero
    decyzji), Krok 1 pokazuje sam komunikat „nic nowego nie powstanie" — BEZ
    przycisku „Zobacz tytuły" i BEZ „Zapisz jednostki + słowniki" (nie ma czego
    tworzyć). Zostaje sam zapis jednostek.

    Uwaga: żeby w ogóle był Krok 1 (a nie auto-skip do Kroku 2), potrzebna jest
    jakaś decyzja o JEDNOSTCE — inaczej analiza przeskoczyłaby od razu do osób."""
    from bpp.models import Tytul

    imp = _imp(admin_user)  # PRZEANALIZOWANY (Krok 1)
    baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa="Katedra X",
        tryb=ImportPracownikowJednostka.TRYB_BRAK,
        utworzona=None,
    )
    tytul = baker.make(Tytul, nazwa="Tytuł testowy QA", skrot="qa-tst")
    _row(imp, STATUS_TWARDY, tytul=tytul)  # tytuł twardy → zero decyzji o tytule
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    # komunikat „wszystko dopasowane" (fraza w jednej linii szablonu)
    assert "Wszystkie tytuły z pliku są już w bazie" in tresc
    # ...ale BEZ przycisku „Zobacz tytuły" i BEZ „Zapisz jednostki + słowniki"
    assert "Zobacz tytuły" not in tresc
    assert reverse("import_pracownikow:tytuly", kwargs={"pk": imp.pk}) not in tresc
    assert "Zapisz jednostki + słowniki" not in tresc
    assert 'value="struktura"' not in tresc
    # zapis samych jednostek zostaje (BRAK jednostka → jest CO tworzyć)
    assert "Zapisz tylko jednostki" in tresc
    assert "Przejdź do kolejnego kroku" not in tresc


@pytest.mark.django_db
def test_krok1_przycisk_przejdz_gdy_nic_do_utworzenia(admin_client, admin_user):
    """Gdy struktura nic nie utworzy (decyzja tylko ZGADYWANIE — auto-match do
    istniejącej jednostki), przycisk zapisu mówi „Przejdź do kolejnego kroku"
    zamiast „Zapisz tylko jednostki" (nic nowego nie powstanie → zapis to no-op).
    Decyzja (choćby guess) jest potrzebna, żeby był Krok 1 (a nie auto-skip)."""
    imp = _imp(admin_user)  # PRZEANALIZOWANY (Krok 1)
    baker.make(
        ImportPracownikowJednostka,
        parent=imp,
        nazwa_zrodlowa="Katedra Y",
        tryb=ImportPracownikowJednostka.TRYB_ZGADYWANIE,
        utworzona=None,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "Przejdź do kolejnego kroku" in tresc
    assert "Zapisz tylko jednostki" not in tresc
    # nadal ta sama akcja (zakres=jednostki) — zmienia się tylko etykieta
    assert 'value="jednostki"' in tresc


@pytest.mark.django_db
def test_krok2_bramka_tytulow_blokuje_zapis_osob(admin_client, admin_user):
    """Item 3: w Kroku 2 z nierozstrzygniętymi słownikami (do utworzenia) zamiast
    zapisu osób jest blok „Najpierw słowniki" + „Utwórz brakujące słowniki";
    „Zapisz osoby do bazy" jest ukryte."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="prof. x",
        tryb=ImportPracownikowTytul.TRYB_BRAK,
        utworzony=None,
        decyzja=ImportPracownikowTytul.DECYZJA_AKCEPTUJ,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "Najpierw słowniki" in tresc
    assert "Utwórz brakujące słowniki" in tresc
    assert "Zapisz osoby do bazy" not in tresc


@pytest.mark.django_db
def test_krok2_zapis_osob_gdy_tytuly_rozstrzygniete(admin_client, admin_user):
    """Item 3: gdy tytuły rozstrzygnięte (``utworzony`` ustawiony) — Krok 2
    pokazuje zapis osób, bez bloku bramki tytułów."""
    from bpp.models import Tytul

    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    t = baker.make(Tytul, nazwa="Tytuł testowy QA", skrot="qa-tst")
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="dr",
        tryb=ImportPracownikowTytul.TRYB_BRAK,
        utworzony=t,
        decyzja=ImportPracownikowTytul.DECYZJA_AKCEPTUJ,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "Zapisz osoby do bazy" in tresc
    assert "Najpierw słowniki" not in tresc


@pytest.mark.django_db
def test_krok2_pomin_tytul_nie_blokuje(admin_client, admin_user):
    """Item 3: tytuł z decyzją POMIN (świadome pominięcie) NIE blokuje importu
    osób — to rozstrzygnięcie, choć ``utworzony`` zostaje None."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="x",
        tryb=ImportPracownikowTytul.TRYB_BRAK,
        utworzony=None,
        decyzja=ImportPracownikowTytul.DECYZJA_POMIN,
    )
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "Zapisz osoby do bazy" in tresc
    assert "Najpierw słowniki" not in tresc


@pytest.mark.django_db
def test_hub_ukrywa_osoby_w_przeanalizowany(admin_client, admin_user):
    """Regresja: w podglądzie (Krok 1) szczegóły osób są UKRYTE — brak linków do
    listy wierszy i odpięć, dopóki struktura nie zostanie zapisana."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_PRZEANALIZOWANY)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert (
        reverse("import_pracownikow:importpracownikow-results", kwargs={"pk": imp.pk})
        not in tresc
    )
    assert reverse("import_pracownikow:odpiecia", kwargs={"pk": imp.pk}) not in tresc


@pytest.mark.django_db
def test_cta_zapisz_brak_poza_faza_akcji(admin_client, admin_user):
    """Po pełnej integracji (zintegrowany) nie ma już żadnych przycisków akcji."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_ZINTEGROWANY)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "Zapisz osoby do bazy" not in tresc
    assert 'value="jednostki"' not in tresc
    assert 'value="pelny"' not in tresc


@pytest.mark.django_db
def test_ostrzezenie_gdy_pary_z_pliku_puste_a_odpiecia_sa(admin_client, admin_user):
    # kafelek „Ludzie spoza XLS" (z ostrzeżeniem) jest w fazie osób.
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    # brak wierszy z autorem+jednostką → pary_z_pliku puste
    aj = baker.make(Autor_Jednostka, autor__nazwisko="Spozaplikowy")
    ImportPracownikowOdpiecie.objects.create(parent=imp, autor_jednostka=aj)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "może być zawyżona" in tresc


@pytest.mark.django_db
def test_brak_ostrzezenia_gdy_sa_pary_z_pliku(admin_client, admin_user):
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    jednostka = baker.make(Jednostka, nazwa="Kat.", skrot="K.")
    autor = baker.make(Autor, nazwisko="Kowalski", imiona="Jan")
    _row(imp, STATUS_TWARDY, autor=autor, jednostka=jednostka)  # para z pliku
    aj = baker.make(Autor_Jednostka, autor__nazwisko="Spozaplikowy")
    ImportPracownikowOdpiecie.objects.create(parent=imp, autor_jednostka=aj)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert "może być zawyżona" not in tresc


@pytest.mark.django_db
def test_scoping_obcy_import_404(client, django_user_model, admin_user):
    imp = _imp(admin_user)
    obcy = django_user_model.objects.create_user(
        username="obcy_hub", password="x", is_superuser=False
    )
    from django.contrib.auth.models import Group

    grupa, _ = Group.objects.get_or_create(name="wprowadzanie danych")
    obcy.groups.add(grupa)
    client.force_login(obcy)
    resp = client.get(_url(imp))
    assert resp.status_code == 404


@pytest.mark.django_db
def test_krok1_wyjasnia_ze_tylko_jednostki_odracza_tytuly(admin_client, admin_user):
    """Uwaga reviewera #2 (decyzja: odroczenie) i FD#597: hub Kroku 1 wprost
    tłumaczy, co robi każdy z dwóch przycisków, żeby wybór nie zaskakiwał
    operatora. Objaśnienie pokazuje się tylko, gdy są
    słowniki do utworzenia (są oba przyciski) — dlatego dodajemy decyzję o
    tytule."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_PRZEANALIZOWANY)
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="prof.",
        tryb=ImportPracownikowTytul.TRYB_BRAK,
        utworzony=None,
    )
    resp = admin_client.get(_url(imp))
    assert resp.status_code == 200
    tresc = " ".join(resp.content.decode("utf-8").split())
    assert (
        "<strong>Zapisz jednostki + słowniki</strong>: oprócz jednostek od razu "
        "zapisze tytuły, stopnie i stanowiska z pliku." in tresc
    )
    assert (
        "<strong>Zapisz tylko jednostki</strong>: tytuły, stopnie i stanowiska "
        "zapiszesz później, w Kroku 2, przed zapisaniem osób." in tresc
    )
    assert "odkłada słowniki" not in tresc


@pytest.mark.django_db
def test_krok1_objasnienie_nazywa_przycisk_tak_jak_widac(admin_client, admin_user):
    """FD#597: gdy nic nowego nie powstanie, pierwszy przycisk nazywa się „Przejdź
    do kolejnego kroku" — objaśnienie nie może mówić o „Zapisz tylko jednostki"."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_PRZEANALIZOWANY)
    baker.make(
        ImportPracownikowTytul,
        parent=imp,
        nazwa_zrodlowa="prof.",
        tryb=ImportPracownikowTytul.TRYB_ZGADYWANIE,
        utworzony=None,
    )
    resp = admin_client.get(_url(imp))
    tresc = " ".join(resp.content.decode("utf-8").split())
    assert "<strong>Przejdź do kolejnego kroku</strong>: tytuły, stopnie" in tresc
    assert "Zapisz tylko jednostki" not in tresc


@pytest.mark.django_db
def test_liczba_wierszy_do_pominiecia_liczy_tylko_brak_decyzji(admin_user):
    imp = _imp(admin_user)
    # pominięty: brak autora, bez utworz_nowego
    _row(imp, STATUS_BRAK, autor=None, utworz_nowego=False)
    # NIE liczony: utworz_nowego=True (decyzja podjęta)
    _row(imp, STATUS_BRAK, autor=None, utworz_nowego=True)
    # NIE liczony: ma dopasowanego autora
    _row(imp, STATUS_TWARDY, autor=baker.make(Autor), utworz_nowego=False)
    assert imp.liczba_wierszy_do_pominiecia() == 1


@pytest.mark.django_db
def test_hub_ostrzega_o_wierszach_do_pominiecia(admin_client, admin_user):
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    _row(imp, STATUS_BRAK, autor=None, utworz_nowego=False)
    _row(imp, STATUS_BRAK, autor=None, utworz_nowego=False)
    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert "Zapisz osoby do bazy" in tresc  # jesteśmy w fazie osób
    assert "Wiersze bez dopasowania zostaną pominięte przy zapisie: 2." in tresc
    # Pytanie przed zapisem: data-confirm na przycisku (bez onsubmit — CSP).
    assert 'data-confirm="Wiersze bez dopasowania zostaną pominięte: 2.' in tresc
    assert "onsubmit=" not in tresc


@pytest.mark.django_db
def test_hub_bez_ostrzezenia_gdy_wszystko_rozwiazane(admin_client, admin_user):
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    _row(imp, STATUS_TWARDY, autor=baker.make(Autor), utworz_nowego=False)
    _row(imp, STATUS_BRAK, autor=None, utworz_nowego=True)
    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert "Zapisz osoby do bazy" in tresc
    assert "zostaną pominięte przy zapisie" not in tresc
    assert "Kontynuować zapis?" not in tresc
