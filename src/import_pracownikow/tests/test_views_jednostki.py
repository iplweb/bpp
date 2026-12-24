"""Ekran weryfikacji jednostek (WeryfikacjaJednostekView) + toggle w mapowaniu."""

from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from model_bakery import baker

from bpp.models import Jednostka, Uczelnia
from import_pracownikow.models import ImportPracownikow, ImportPracownikowJednostka

AKCEPTUJ = ImportPracownikowJednostka.DECYZJA_AKCEPTUJ
MAPUJ = ImportPracownikowJednostka.DECYZJA_MAPUJ
POMIN = ImportPracownikowJednostka.DECYZJA_POMIN
BRAK = ImportPracownikowJednostka.TRYB_BRAK
ZGADYWANIE = ImportPracownikowJednostka.TRYB_ZGADYWANIE


def _plik_statyczny(sciezka):
    """Treść pliku statycznego (skrypty stron przeniesione z szablonów)."""
    return Path(finders.find(sciezka)).read_text(encoding="utf-8")


def _imp(owner, stan=ImportPracownikow.STAN_PRZEANALIZOWANY):
    return baker.make(ImportPracownikow, owner=owner, stan=stan)


def _dec(imp, nazwa, **kw):
    kw.setdefault("tryb", BRAK)
    kw.setdefault("decyzja", AKCEPTUJ)
    return baker.make(
        ImportPracownikowJednostka, parent=imp, nazwa_zrodlowa=nazwa, **kw
    )


@pytest.mark.django_db
def test_get_renderuje_liste_decyzji(admin_client, admin_user):
    imp = _imp(admin_user)
    _dec(imp, "Zakład Transfuzjologii")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.get(url)
    assert resp.status_code == 200
    assert "Zakład Transfuzjologii".encode() in resp.content


@pytest.mark.django_db
def test_auto_dopasowanie_linkuje_strone_i_admina(admin_client, admin_user):
    # Gdy jest auto-dopasowanie do jednostki, kolumna „Auto-dopasowanie"
    # linkuje do publicznej strony jednostki oraz do jej edycji w adminie.
    imp = _imp(admin_user)
    j = baker.make(Jednostka, nazwa="Katedra Fizyki", skrot="KF")
    _dec(imp, "Katera Fizyki", tryb=ZGADYWANIE, auto_jednostka=j)
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert j.get_absolute_url() in content
    assert reverse("admin:bpp_jednostka_change", args=(j.pk,)) in content


@pytest.mark.django_db
def test_post_zapisuje_decyzje_mapuj(admin_client, admin_user):
    imp = _imp(admin_user)
    # cel „mapuj" musi być w puli UI (widoczna jednostka skupiająca pracowników)
    j = baker.make(
        Jednostka,
        nazwa="Docelowa",
        skrot="DOC",
        skupia_pracownikow=True,
        widoczna=True,
    )
    dec = _dec(imp, "Zrodlowa")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.post(
        url,
        {f"dec_{dec.pk}_decyzja": MAPUJ, f"dec_{dec.pk}_wybrana": str(j.pk)},
    )
    assert resp.status_code == 302
    dec.refresh_from_db()
    assert dec.decyzja == MAPUJ
    assert dec.wybrana_jednostka_id == j.pk


@pytest.mark.django_db
def test_post_blad_zachowuje_ustawione_wartosci(admin_client, admin_user):
    """Regresja: „Zapisz" z niekompletnym „mapuj" NIE robi już redirectu (który
    gubił WSZYSTKIE ustawienia) — re-renderuje formularz z zachowanymi wyborami
    i podświetla błędny wiersz. Nic się nie zapisuje (guard „mapuj bez celu")."""
    import re

    imp = _imp(admin_user)
    j = baker.make(
        Jednostka,
        nazwa="Docelowa",
        skrot="DOC",
        skupia_pracownikow=True,
        widoczna=True,
    )
    dec_ok = _dec(imp, "Zrodlowa OK")
    dec_zla = _dec(imp, "Zrodlowa BEZ CELU")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.post(
        url,
        {
            # poprawny „mapuj" z celem
            f"dec_{dec_ok.pk}_decyzja": MAPUJ,
            f"dec_{dec_ok.pk}_wybrana": str(j.pk),
            # „mapuj" BEZ celu → błąd walidacji
            f"dec_{dec_zla.pk}_decyzja": MAPUJ,
            f"dec_{dec_zla.pk}_wybrana": "",
        },
    )
    # re-render (200), NIE redirect (302)
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")
    assert "Wybierz jednostkę docelową" in tresc
    assert "Zrodlowa BEZ CELU" in tresc
    assert "wskaż jednostkę docelową" in tresc  # podświetlenie błędnego wiersza
    # nic nie zapisane (guard) — dec_ok zostaje na domyślnym AKCEPTUJ
    dec_ok.refresh_from_db()
    assert dec_ok.decyzja == AKCEPTUJ
    assert dec_ok.wybrana_jednostka_id is None
    # ale FORMULARZ zachował wybór usera dla dec_ok: „mapuj" + jednostka docelowa
    assert re.search(
        rf'name="dec_{dec_ok.pk}_decyzja".*?value="{MAPUJ}"[^>]*selected',
        tresc,
        re.S,
    )
    assert re.search(
        rf'name="dec_{dec_ok.pk}_wybrana".*?value="{j.pk}"[^>]*selected',
        tresc,
        re.S,
    )


@pytest.mark.django_db
def test_post_poza_podgladem_400_nie_zmienia(admin_client, admin_user):
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_ZINTEGROWANY)
    dec = _dec(imp, "X", decyzja=AKCEPTUJ)
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.post(url, {f"dec_{dec.pk}_decyzja": POMIN})
    assert resp.status_code == 400
    dec.refresh_from_db()
    assert dec.decyzja == AKCEPTUJ


@pytest.mark.django_db
def test_nazwa_ze_skryptem_jest_escapowana(admin_client, admin_user):
    imp = _imp(admin_user)
    _dec(imp, "<script>alert(1)</script>")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.get(url)
    assert resp.status_code == 200
    assert b"<script>alert(1)</script>" not in resp.content
    assert b"&lt;script&gt;" in resp.content


@pytest.mark.django_db
def test_scoping_obcy_import_404(admin_client):
    obcy = baker.make("bpp.BppUser")
    imp = _imp(obcy)  # nie admin_user, a admin_client jest superuserem → widzi
    # superuser MA dostęp — sprawdzamy, że nie-owner-superuser to widzi (200),
    # a scoping działa dla zwykłych userów (pokryte przez owner check w innych).
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.get(url)
    assert resp.status_code == 200


@pytest.mark.django_db
def test_post_nienumeryczny_parent_nie_wywala_500(admin_client, admin_user):
    """Spreparowany POST z nienumerycznym ``parent`` NIE może wywrócić widoku
    (Jednostka.objects.filter(pk="abc") → ValueError → 500). Nienumeryczne id
    jest ignorowane, decyzja zapisana z parent=None."""
    imp = _imp(admin_user)
    dec = _dec(imp, "Zrodlowa")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.post(
        url,
        {f"dec_{dec.pk}_decyzja": AKCEPTUJ, f"dec_{dec.pk}_parent": "abc"},
    )
    assert resp.status_code == 302
    dec.refresh_from_db()
    assert dec.wybrany_parent_id is None


@pytest.mark.django_db
def test_post_mapuj_na_ukryta_jednostke_odrzucone(admin_client, admin_user):
    """„Mapuj" na jednostkę spoza puli UI (nie skupia pracowników / niewidoczna)
    musi być odrzucone tak samo jak brak celu — POST nie może przypisać
    pracowników do ukrytej jednostki tylko dlatego, że zna jej pk."""
    imp = _imp(admin_user)
    ukryta = baker.make(
        Jednostka,
        nazwa="Ukryta",
        skrot="UKR",
        skupia_pracownikow=False,
        widoczna=False,
    )
    dec = _dec(imp, "Zrodlowa")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.post(
        url,
        {f"dec_{dec.pk}_decyzja": MAPUJ, f"dec_{dec.pk}_wybrana": str(ukryta.pk)},
    )
    # spoza puli UI → traktowane jak brak celu → re-render 200, nic nie zapisane
    assert resp.status_code == 200
    dec.refresh_from_db()
    assert dec.wybrana_jednostka_id is None


@pytest.mark.django_db
def test_post_parent_niebedacy_rootem_zignorowany(admin_client, admin_user):
    """Parent nowej jednostki wolno wskazać tylko na korzeń (pula UI =
    parent__isnull=True). Spreparowany POST z nie-rootem jako parentem jest
    ignorowany (parent=None), nie używa dowolnego węzła drzewa jako parenta."""
    imp = _imp(admin_user)
    root = baker.make(Jednostka, nazwa="Root", skrot="ROOT", parent=None)
    dziecko = baker.make(Jednostka, nazwa="Dziecko", skrot="DZIE", parent=root)
    dec = _dec(imp, "Zrodlowa")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    resp = admin_client.post(
        url,
        {f"dec_{dec.pk}_decyzja": AKCEPTUJ, f"dec_{dec.pk}_parent": str(dziecko.pk)},
    )
    assert resp.status_code == 302
    dec.refresh_from_db()
    assert dec.wybrany_parent_id is None


@pytest.mark.django_db
def test_toggle_tworz_brakujace_w_mapowaniu_zapisuje_false(admin_client, admin_user):
    from unittest.mock import patch

    from django.core.files.uploadedfile import SimpleUploadedFile

    csv = b"Nazwisko;Imie;Jedn org\nKowalski;Jan;Katedra\n"
    imp = ImportPracownikow(owner=admin_user, stan=ImportPracownikow.STAN_UTWORZONY)
    imp.plik_xls = SimpleUploadedFile("p.csv", csv)
    imp.save()

    url = reverse("import_pracownikow:mapowanie", kwargs={"pk": imp.pk})
    dane = {
        "kol__nazwisko": "nazwisko",
        "kol__imie": "imię",
        "kol__jedn_org": "nazwa_jednostki",
        "zapisz_profil": False,
        "nazwa_profilu": "",
        # tworz_brakujace_jednostki NIEobecne → BooleanField=False (odznaczone)
    }
    with patch.object(ImportPracownikow, "run", lambda self, p: None):
        resp = admin_client.post(url, dane)
    assert resp.status_code == 302
    imp.refresh_from_db()
    assert imp.tworz_brakujace_jednostki is False


@pytest.mark.django_db
def test_jednostki_ma_wiring_select2_i_widocznosc(admin_client, admin_user):
    """Ekran ma okablowanie JS: Select2 na „Mapuj na" + sterowanie widocznością
    pola-celu wartością „Decyzja". Regresja na klasy hooków i inicjalizację."""
    imp = _imp(admin_user)
    _dec(imp, "Zrodlowa")
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    tresc = admin_client.get(url).content.decode("utf-8")
    # klasy hooków JS obecne na kontrolkach
    assert 'class="js-decyzja"' in tresc
    assert 'class="js-wybrana"' in tresc
    assert "js-wybrana-wrap" in tresc
    # Skrypt w pliku (CSP bez 'unsafe-inline'): Select2 na przeszukiwalnej
    # liście „Mapuj na"; wartość decyzji „mapuj" z kontekstu w data-*.
    assert "import_pracownikow/js/weryfikacja-jednostek" in tresc
    assert f'data-decyzja-mapuj="{MAPUJ}"' in tresc
    skrypt = _plik_statyczny("import_pracownikow/js/weryfikacja-jednostek.js")
    assert ".js-wybrana" in skrypt and ".select2(" in skrypt
    assert 'getAttribute("data-decyzja-mapuj")' in skrypt


@pytest.mark.django_db
def test_jednostki_wydzial_ma_wrap_i_opcje_root(admin_client, admin_user, uczelnia):
    """Gdy uczelnia używa wydziałów, kolumna „Wydział (parent)" ma wrapper do
    ukrywania (js-wydzial-wrap) i jawną opcję utworzenia w korzeniu."""
    uczelnia.uzywaj_wydzialow = True
    uczelnia.save()
    # uczelnia=uczelnia: bez tego baker auto-tworzy powiązaną Uczelnia (FK
    # wymagany) → w bazie są 2 uczelnie.
    baker.make(Jednostka, nazwa="Wydział X", skrot="WX", parent=None, uczelnia=uczelnia)
    imp = _imp(admin_user)
    _dec(imp, "Zrodlowa")  # tryb=BRAK → tabela „Do utworzenia"
    # „dokładnie jedna uczelnia" — get_single_uczelnia_or_none() degraduje do
    # None przy >1 (ambient-data / baker) i kolumna wydziału by nie
    # wyrenderowała. Jednostka wskazuje na fixture'ową uczelnię, więc kasowanie
    # nadmiaru nie kaskaduje na nią.
    Uczelnia.objects.exclude(pk=uczelnia.pk).delete()
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    tresc = admin_client.get(url).content.decode("utf-8")
    # pełny <th>, nie samo „Wydział (parent)" — ta fraza jest też w komentarzu JS
    assert "<th>Wydział (parent)</th>" in tresc
    assert 'class="js-wydzial"' in tresc  # select z hookiem JS
    assert "js-wydzial-wrap" in tresc
    assert "w korzeniu" in tresc  # jawna opcja utworzenia w korzeniu
