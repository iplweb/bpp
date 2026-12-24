"""Podstrona „Ludzie spoza XLS" (OdpieciaView, T2.3) + regresje nawigacji."""

import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import Autor_Jednostka
from import_pracownikow.models import ImportPracownikow, ImportPracownikowOdpiecie


def _imp(owner, stan=ImportPracownikow.STAN_PRZEANALIZOWANY):
    return baker.make(
        ImportPracownikow, owner=owner, stan=stan, finished_successfully=True
    )


def _odpiecie(imp):
    aj = baker.make(Autor_Jednostka, autor__nazwisko="Odpietowski")
    return ImportPracownikowOdpiecie.objects.create(parent=imp, autor_jednostka=aj)


def _url(imp):
    return reverse("import_pracownikow:odpiecia", kwargs={"pk": imp.pk})


@pytest.mark.django_db
def test_odpiecia_renderuje_tabele(admin_client, admin_user):
    imp = _imp(admin_user)
    odp = _odpiecie(imp)
    resp = admin_client.get(_url(imp))
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")
    assert "Odpietowski" in tresc
    # toggle checkboxa (przelacz-odpiecie) obecny (import w podglądzie)
    assert (
        reverse(
            "import_pracownikow:przelacz-odpiecie",
            kwargs={"pk": imp.pk, "odp_pk": odp.pk},
        )
        in tresc
    )


@pytest.mark.django_db
def test_odpiecia_datatables_init(admin_client, admin_user):
    """Tabela odpięć ma id + inicjalizację DataTables (client-side filtr/sort)."""
    imp = _imp(admin_user)
    _odpiecie(imp)
    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert 'id="tabela-odpiec"' in tresc
    assert "data-kolumna-akcji" in tresc
    # Inicjalizacja DataTables w pliku (CSP bez 'unsafe-inline').
    assert "import_pracownikow/js/odpiecia" in tresc


@pytest.mark.django_db
def test_odpiecia_po_integracji_bez_kolumny_odepnij(admin_client, admin_user):
    """Regresja: po zapisie/integracji kolumna „Odepnij?" znika CAŁKOWICIE
    (nie tylko checkbox) — decyzje są wykonane, nie ma czego togglować."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_ZINTEGROWANY)
    odp = _odpiecie(imp)
    resp = admin_client.get(_url(imp))
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")
    # wiersz (autor+jednostka) nadal widoczny jako lista „ludzi spoza XLS"
    assert "Odpietowski" in tresc
    # ale kolumny akcji i togglera już nie ma
    assert "Odepnij?" not in tresc
    assert (
        reverse(
            "import_pracownikow:przelacz-odpiecie",
            kwargs={"pk": imp.pk, "odp_pk": odp.pk},
        )
        not in tresc
    )


@pytest.mark.django_db
def test_odpiecia_w_podgladzie_ma_kolumne_odepnij(admin_client, admin_user):
    """Kontrola: w podglądzie (przeanalizowany) kolumna „Odepnij?" JEST."""
    imp = _imp(admin_user)  # domyślnie przeanalizowany
    _odpiecie(imp)
    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert "Odepnij?" in tresc


@pytest.mark.django_db
def test_odpiecia_kolumna_i_toggle_w_fazie_osob(admin_client, admin_user):
    """Faza osób (struktura_zintegrowana): kolumna „Odepnij?" jest, a toggle
    checkboxa działa — odpięcia rozstrzygamy w Kroku 2, przy imporcie osób."""
    imp = _imp(admin_user, stan=ImportPracownikow.STAN_STRUKTURA_ZINTEGROWANA)
    odp = _odpiecie(imp)
    tresc = admin_client.get(_url(imp)).content.decode("utf-8")
    assert "Odepnij?" in tresc
    url = reverse(
        "import_pracownikow:przelacz-odpiecie",
        kwargs={"pk": imp.pk, "odp_pk": odp.pk},
    )
    resp = admin_client.post(url, {"zaznaczone": "on"})
    assert resp.status_code == 200
    odp.refresh_from_db()
    assert odp.zaznaczone is True


@pytest.mark.django_db
def test_odpiecia_puste_callout(admin_client, admin_user):
    imp = _imp(admin_user)
    resp = admin_client.get(_url(imp))
    assert resp.status_code == 200
    assert "Brak powiązań" in resp.content.decode("utf-8")


@pytest.mark.django_db
def test_odpiecia_przelacz_dziala(admin_client, admin_user):
    imp = _imp(admin_user)
    odp = _odpiecie(imp)
    url = reverse(
        "import_pracownikow:przelacz-odpiecie",
        kwargs={"pk": imp.pk, "odp_pk": odp.pk},
    )
    resp = admin_client.post(url, {"zaznaczone": "on"})
    assert resp.status_code == 200
    odp.refresh_from_db()
    assert odp.zaznaczone is True


@pytest.mark.django_db
def test_odpiecie_przelacz_odpowiedz_zachowuje_wiersz_innerhtml(
    admin_client, admin_user
):
    """Uwaga reviewera #6 (mirror odpięć): toggle zwraca SAME komórki (bez
    ``<tr>``), a swap ``innerHTML`` zachowuje węzeł ``<tr>`` — DataTables
    odczytuje wiersz po swapie."""
    imp = _imp(admin_user)
    odp = _odpiecie(imp)
    url = reverse(
        "import_pracownikow:przelacz-odpiecie",
        kwargs={"pk": imp.pk, "odp_pk": odp.pk},
    )
    resp = admin_client.post(url, {"zaznaczone": "on"})
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")
    assert "<tr" not in tresc
    assert 'hx-swap="innerHTML"' in tresc
    assert 'hx-swap="outerHTML"' not in tresc


@pytest.mark.django_db
def test_odpiecia_ma_link_wroc_do_przegladu(admin_client, admin_user):
    imp = _imp(admin_user)
    resp = admin_client.get(_url(imp))
    tresc = resp.content.decode("utf-8")
    assert reverse("import_pracownikow:przeglad", kwargs={"pk": imp.pk}) in tresc


@pytest.mark.django_db
def test_odpiecia_scoping_obcy_import_404(client, django_user_model, admin_user):
    imp = _imp(admin_user)
    obcy = django_user_model.objects.create_user(
        username="obcy_odp_view", password="x", is_superuser=False
    )
    from django.contrib.auth.models import Group

    grupa, _ = Group.objects.get_or_create(name="wprowadzanie danych")
    obcy.groups.add(grupa)
    client.force_login(obcy)
    resp = client.get(_url(imp))
    assert resp.status_code == 404


# --- Regresja: results NIE renderuje już sekcji odpięć --------------------


@pytest.mark.django_db
def test_results_nie_renderuje_sekcji_odpiec(admin_client, admin_user):
    imp = _imp(admin_user)
    _odpiecie(imp)
    url = reverse("import_pracownikow:importpracownikow-results", kwargs={"pk": imp.pk})
    resp = admin_client.get(url)
    assert resp.status_code == 200
    tresc = resp.content.decode("utf-8")
    # nagłówek sekcji odpięć przeniesiony do OdpieciaView — tu nieobecny
    assert "spoza tego pliku (odpięcia)" not in tresc
    assert "Odpietowski" not in tresc


# --- Regresja: podstrony mają link „wróć do przeglądu" --------------------


@pytest.mark.django_db
def test_results_ma_link_wroc_do_przegladu(admin_client, admin_user):
    imp = _imp(admin_user)
    url = reverse("import_pracownikow:importpracownikow-results", kwargs={"pk": imp.pk})
    tresc = admin_client.get(url).content.decode("utf-8")
    assert reverse("import_pracownikow:przeglad", kwargs={"pk": imp.pk}) in tresc


@pytest.mark.django_db
def test_jednostki_ma_link_wroc_do_przegladu(admin_client, admin_user):
    imp = _imp(admin_user)
    url = reverse("import_pracownikow:jednostki", kwargs={"pk": imp.pk})
    tresc = admin_client.get(url).content.decode("utf-8")
    assert reverse("import_pracownikow:przeglad", kwargs={"pk": imp.pk}) in tresc


@pytest.mark.django_db
def test_tytuly_ma_link_wroc_do_przegladu(admin_client, admin_user):
    imp = _imp(admin_user)
    url = reverse("import_pracownikow:tytuly", kwargs={"pk": imp.pk})
    tresc = admin_client.get(url).content.decode("utf-8")
    assert reverse("import_pracownikow:przeglad", kwargs={"pk": imp.pk}) in tresc
