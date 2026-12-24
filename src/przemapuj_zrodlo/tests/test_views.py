import pytest
from django.urls import reverse
from model_bakery import baker

from pbn_export_queue.models import PBN_Export_Queue
from przemapuj_zrodlo.models import PrzemapowaZrodla


def _adresy_redaktorskie():
    zrodlo = baker.make("bpp.Zrodlo")
    # Bez publikacji: kontrola dostępu ma być przed sprawdzaniem źródła.
    return [
        reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug]),
        reverse("przemapuj_zrodlo:info", args=[zrodlo.pk]),
        reverse("przemapuj_zrodlo:cofnij", args=[1]),
        reverse("przemapuj_zrodlo:przemapuj", args=["nie-ma-takiego-zrodla"]),
    ]


@pytest.mark.django_db
def test_przemapuj_zrodlo_anonim_trafia_na_logowanie(client):
    """Anonim: logowanie z powrotem pod ten adres, bez komunikatu o grupach."""
    for adres in _adresy_redaktorskie():
        response = client.get(adres)

        assert response.status_code == 302
        assert response.url == f"{reverse('login_form')}?next={adres}"
        assert "messages" not in response.cookies
        assert "_messages" not in client.session


@pytest.mark.django_db
def test_przemapuj_zrodlo_view_access_denied_non_admin(client, normal_django_user):
    """Test dostępu - użytkownik bez grupy wprowadzanie danych."""
    from django.contrib.auth.models import Group

    from bpp.const import GR_WPROWADZANIE_DANYCH

    # Upewnij się że użytkownik NIE ma grupy wprowadzanie danych i nie jest superuserem
    wprowadzanie_group = Group.objects.filter(name=GR_WPROWADZANIE_DANYCH).first()
    if wprowadzanie_group:
        normal_django_user.groups.remove(wprowadzanie_group)
    normal_django_user.is_superuser = False
    normal_django_user.save()

    client.force_login(normal_django_user)

    zrodlo = baker.make("bpp.Zrodlo")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client.get(url)

    # Odmowa bez wymieniania nazw grup
    assert response.status_code == 403
    tresc = response.content.decode()
    assert GR_WPROWADZANIE_DANYCH not in tresc
    assert "superuser" not in tresc


@pytest.mark.django_db
def test_przemapuj_zrodlo_view_access_granted_superuser(superuser_client):
    """Test dostępu - superuser bez grupy wprowadzanie danych."""
    zrodlo = baker.make("bpp.Zrodlo")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = superuser_client.get(url)

    # Superuser powinien mieć dostęp
    assert response.status_code == 200
    assert "form" in response.context


@pytest.mark.django_db
def test_przemapuj_zrodlo_view_empty_source(client_with_group):
    """Test widoku dla źródła bez publikacji - przekierowanie."""
    zrodlo = baker.make("bpp.Zrodlo")
    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.get(url)

    # Powinien przekierować z komunikatem
    assert response.status_code == 302


@pytest.mark.django_db
def test_przemapuj_zrodlo_view_get(client_with_group):
    """Test wyświetlenia formularza przemapowania."""
    zrodlo = baker.make("bpp.Zrodlo")
    # Dodaj publikację do źródła
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.get(url)

    assert response.status_code == 200
    assert "form" in response.context
    assert "zrodlo_zrodlowe" in response.context
    assert "liczba_publikacji" in response.context


@pytest.mark.django_db
def test_przemapuj_zrodlo_view_post_success(client_with_group, user_with_group):
    """Test wykonania przemapowania."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    zrodlo_docelowe = baker.make("bpp.Zrodlo", nazwa="Źródło B")

    # Dodaj publikacje do źródła źródłowego
    pub1 = baker.make(
        "bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo, tytul_oryginalny="Test 1", rok=2020
    )
    pub2 = baker.make(
        "bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo, tytul_oryginalny="Test 2", rok=2021
    )

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.post(
        url,
        {
            "zrodlo_docelowe": zrodlo_docelowe.pk,
            "potwierdzenie": True,
        },
    )

    # Sprawdź przekierowanie
    assert response.status_code == 302

    # Sprawdź czy publikacje zostały przemapowane
    pub1.refresh_from_db()
    pub2.refresh_from_db()
    assert pub1.zrodlo == zrodlo_docelowe
    assert pub2.zrodlo == zrodlo_docelowe

    # Sprawdź czy utworzono rekord przemapowania
    przemapowanie = PrzemapowaZrodla.objects.get()
    assert przemapowanie.zrodlo_z == zrodlo
    assert przemapowanie.zrodlo_do == zrodlo_docelowe
    assert przemapowanie.liczba_publikacji == 2
    assert przemapowanie.utworzono_przez == user_with_group


@pytest.mark.django_db
def test_cofnij_przemapowanie_view(client_with_group, user_with_group):
    """Test cofnięcia przemapowania."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    zrodlo_docelowe = baker.make("bpp.Zrodlo", nazwa="Źródło B")

    # Utwórz publikacje w źródle docelowym (jakby już były przemapowane)
    pub1 = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        zrodlo=zrodlo_docelowe,
        tytul_oryginalny="Test 1",
        rok=2020,
    )
    pub2 = baker.make(
        "bpp.Wydawnictwo_Ciagle",
        zrodlo=zrodlo_docelowe,
        tytul_oryginalny="Test 2",
        rok=2021,
    )

    # Utwórz przemapowanie
    przemapowanie = PrzemapowaZrodla.objects.create(
        zrodlo_z=zrodlo,
        zrodlo_do=zrodlo_docelowe,
        liczba_publikacji=2,
        publikacje_historia=[
            {"id": pub1.pk, "tytul": "Test 1", "rok": 2020},
            {"id": pub2.pk, "tytul": "Test 2", "rok": 2021},
        ],
        utworzono_przez=user_with_group,
    )

    # Cofnij przemapowanie
    url = reverse("przemapuj_zrodlo:cofnij", args=[przemapowanie.pk])
    response = client_with_group.post(url)

    # Sprawdź przekierowanie
    assert response.status_code == 302

    # Sprawdź czy publikacje zostały cofnięte
    pub1.refresh_from_db()
    pub2.refresh_from_db()
    assert pub1.zrodlo == zrodlo
    assert pub2.zrodlo == zrodlo

    # Sprawdź czy przemapowanie zostało oznaczone jako cofnięte
    przemapowanie.refresh_from_db()
    assert przemapowanie.jest_cofniete
    assert przemapowanie.cofnieto_przez == user_with_group


@pytest.mark.django_db
def test_cofnij_przemapowanie_already_reverted(client_with_group, user_with_group):
    """Test cofnięcia przemapowania które już zostało cofnięte."""
    from django.utils import timezone

    zrodlo = baker.make("bpp.Zrodlo")
    zrodlo_docelowe = baker.make("bpp.Zrodlo")

    # Utwórz przemapowanie już cofnięte
    przemapowanie = PrzemapowaZrodla.objects.create(
        zrodlo_z=zrodlo,
        zrodlo_do=zrodlo_docelowe,
        liczba_publikacji=2,
        publikacje_historia=[],
        utworzono_przez=user_with_group,
        cofnieto=timezone.now(),
        cofnieto_przez=user_with_group,
    )

    url = reverse("przemapuj_zrodlo:cofnij", args=[przemapowanie.pk])
    response = client_with_group.post(url)

    # Powinien przekierować z komunikatem że już cofnięte
    assert response.status_code == 302


@pytest.mark.django_db
def test_przemapuj_ministerial_na_inny_mnisw_odrzucone(client_with_group):
    """Źródło ministerialne NIE może być przemapowane na czasopismo o INNYM
    MNiSW ID (to byłoby przenoszenie publikacji między różnymi czasopismami).
    Strona się ładuje — blokada jest w walidacji formularza."""
    from pbn_api.models import Journal

    src_journal = baker.make(Journal, mniswId=12345, status="CURRENT", title="Src")
    dst_journal = baker.make(Journal, mniswId=99999, status="CURRENT", title="Dst")
    zrodlo = baker.make("bpp.Zrodlo", pbn_uid=src_journal)
    docelowe = baker.make("bpp.Zrodlo", pbn_uid=dst_journal)
    pub = baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    assert client_with_group.get(url).status_code == 200

    resp = client_with_group.post(
        url, {"zrodlo_docelowe": docelowe.pk, "potwierdzenie": "on"}
    )
    # Formularz odrzucony (re-render 200); publikacja NIE przeniesiona.
    assert resp.status_code == 200
    pub.refresh_from_db()
    assert pub.zrodlo_id == zrodlo.pk


@pytest.mark.django_db
def test_przemapuj_ministerial_na_ten_sam_mnisw_dozwolone(client_with_group):
    """Źródło ministerialne MOŻNA przemapować na czasopismo o TYM SAMYM
    MNiSW ID — to deduplikacja tego samego czasopisma."""
    from pbn_api.models import Journal

    src_journal = baker.make(Journal, mniswId=12345, status="CURRENT", title="Src")
    dst_journal = baker.make(Journal, mniswId=12345, status="CURRENT", title="Dst")
    zrodlo = baker.make("bpp.Zrodlo", pbn_uid=src_journal)
    docelowe = baker.make("bpp.Zrodlo", pbn_uid=dst_journal)
    pub = baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    resp = client_with_group.post(
        url, {"zrodlo_docelowe": docelowe.pk, "potwierdzenie": "on"}
    )
    assert resp.status_code == 302
    pub.refresh_from_db()
    assert pub.zrodlo_id == docelowe.pk


@pytest.mark.django_db
def test_przemapuj_zrodlo_allowed_for_deleted_mnisw_source(client_with_group):
    """Test że usunięte źródło z MNISW ID można przemapować."""
    from pbn_api.models import Journal

    # Utwórz źródło z Journal który ma MNISW ID ale status == DELETED
    journal = baker.make(
        Journal,
        mniswId=12345,
        status="DELETED",
        title="Test Journal Deleted",
    )
    zrodlo = baker.make("bpp.Zrodlo", pbn_uid=journal)
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.get(url)

    # Powinien wyświetlić formularz (200 OK)
    assert response.status_code == 200
    assert "form" in response.context


@pytest.mark.django_db
@pytest.mark.parametrize("integracja,na_biezaco", [(False, False), (True, False)])
def test_przemapuj_zrodlo_bez_integracji_z_pbn(
    client_with_group, uczelnia, integracja, na_biezaco
):
    """Uczelnia nie wysyła do PBN: pola nie ma, a wysłane w POST jest
    ignorowane."""
    uczelnia.pbn_integracja = integracja
    uczelnia.pbn_aktualizuj_na_biezaco = na_biezaco
    uczelnia.save()
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    docelowe = baker.make("bpp.Zrodlo", nazwa="Źródło B")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)
    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])

    assert "wyslac_do_pbn" not in client_with_group.get(url).content.decode()
    client_with_group.post(
        url,
        {
            "zrodlo_docelowe": docelowe.pk,
            "potwierdzenie": True,
            "wyslac_do_pbn": True,
        },
    )

    assert PrzemapowaZrodla.objects.count() == 1
    assert not PBN_Export_Queue.objects.exists()


@pytest.mark.django_db
def test_przemapuj_zrodlo_with_pbn_queue_enabled(
    client_with_group, user_with_group, uczelnia
):
    """Test wykonania przemapowania z wysyłką do kolejki PBN (checkbox zaznaczony)."""
    uczelnia.pbn_integracja = uczelnia.pbn_aktualizuj_na_biezaco = True
    uczelnia.save()
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    zrodlo_docelowe = baker.make("bpp.Zrodlo", nazwa="Źródło B")

    # Dodaj publikacje do źródła źródłowego
    pub1 = baker.make(
        "bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo, tytul_oryginalny="Test 1", rok=2020
    )
    pub2 = baker.make(
        "bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo, tytul_oryginalny="Test 2", rok=2021
    )

    # Sprawdź że kolejka PBN jest pusta
    assert PBN_Export_Queue.objects.count() == 0

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.post(
        url,
        {
            "zrodlo_docelowe": zrodlo_docelowe.pk,
            "potwierdzenie": True,
            "wyslac_do_pbn": True,  # Checkbox zaznaczony
        },
    )

    # Sprawdź przekierowanie
    assert response.status_code == 302

    # Sprawdź czy publikacje zostały przemapowane
    pub1.refresh_from_db()
    pub2.refresh_from_db()
    assert pub1.zrodlo == zrodlo_docelowe
    assert pub2.zrodlo == zrodlo_docelowe

    # Sprawdź czy publikacje zostały dodane do kolejki PBN
    assert PBN_Export_Queue.objects.count() == 2

    # Sprawdź czy obie publikacje są w kolejce
    queue_rekords = list(
        PBN_Export_Queue.objects.values_list("object_id", flat=True).order_by(
            "object_id"
        )
    )
    assert queue_rekords == sorted([pub1.pk, pub2.pk])

    # Sprawdź czy zamówił właściwy użytkownik
    for queue_entry in PBN_Export_Queue.objects.all():
        assert queue_entry.zamowil == user_with_group


@pytest.mark.django_db
def test_przemapuj_zrodlo_with_pbn_queue_disabled(client_with_group, user_with_group):
    """Test wykonania przemapowania BEZ wysyłki do kolejki PBN (checkbox odznaczony)."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    zrodlo_docelowe = baker.make("bpp.Zrodlo", nazwa="Źródło B")

    # Dodaj publikacje do źródła źródłowego
    pub1 = baker.make(
        "bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo, tytul_oryginalny="Test 1", rok=2020
    )
    pub2 = baker.make(
        "bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo, tytul_oryginalny="Test 2", rok=2021
    )

    # Sprawdź że kolejka PBN jest pusta
    assert PBN_Export_Queue.objects.count() == 0

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.post(
        url,
        {
            "zrodlo_docelowe": zrodlo_docelowe.pk,
            "potwierdzenie": True,
            "wyslac_do_pbn": False,  # Checkbox ODZNACZONY
        },
    )

    # Sprawdź przekierowanie
    assert response.status_code == 302

    # Sprawdź czy publikacje zostały przemapowane
    pub1.refresh_from_db()
    pub2.refresh_from_db()
    assert pub1.zrodlo == zrodlo_docelowe
    assert pub2.zrodlo == zrodlo_docelowe

    # Sprawdź czy publikacje NIE zostały dodane do kolejki PBN
    assert PBN_Export_Queue.objects.count() == 0


@pytest.mark.django_db
def test_przemapuj_zrodlo_with_get_parameter_valid_id(client_with_group):
    """Test ustawienia wartości początkowej źródła docelowego z parametru GET (poprawne ID)."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    zrodlo_docelowe = baker.make("bpp.Zrodlo", nazwa="Źródło B")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.get(url, {"zrodlo_docelowe": zrodlo_docelowe.pk})

    assert response.status_code == 200
    assert "form" in response.context

    # Sprawdź czy pole zrodlo_docelowe ma wartość początkową
    form = response.context["form"]
    assert form.initial.get("zrodlo_docelowe") == zrodlo_docelowe


@pytest.mark.django_db
def test_przemapuj_zrodlo_with_get_parameter_invalid_id(client_with_group):
    """Test ignorowania nieprawidłowego ID źródła docelowego z parametru GET."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    # Użyj ID które nie istnieje (np. 999999)
    response = client_with_group.get(url, {"zrodlo_docelowe": 999999})

    assert response.status_code == 200
    assert "form" in response.context

    # Sprawdź czy pole zrodlo_docelowe NIE ma wartości początkowej (parametr zignorowany)
    form = response.context["form"]
    assert form.initial.get("zrodlo_docelowe") is None


@pytest.mark.django_db
def test_przemapuj_zrodlo_with_get_parameter_non_numeric(client_with_group):
    """Test ignorowania nie-numerycznego parametru GET dla źródła docelowego."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    # Użyj wartości nie-numerycznej
    response = client_with_group.get(url, {"zrodlo_docelowe": "invalid_value"})

    assert response.status_code == 200
    assert "form" in response.context

    # Sprawdź czy pole zrodlo_docelowe NIE ma wartości początkowej (parametr zignorowany)
    form = response.context["form"]
    assert form.initial.get("zrodlo_docelowe") is None


@pytest.mark.django_db
def test_przemapuj_zrodlo_without_get_parameter(client_with_group):
    """Test normalnego działania bez parametru GET (istniejące zachowanie)."""
    zrodlo = baker.make("bpp.Zrodlo", nazwa="Źródło A")
    baker.make("bpp.Wydawnictwo_Ciagle", zrodlo=zrodlo)

    url = reverse("przemapuj_zrodlo:przemapuj", args=[zrodlo.slug])
    response = client_with_group.get(url)

    assert response.status_code == 200
    assert "form" in response.context

    # Sprawdź czy pole zrodlo_docelowe NIE ma wartości początkowej
    form = response.context["form"]
    assert form.initial.get("zrodlo_docelowe") is None
