import pytest
from django.urls import reverse
from model_bakery import baker

from bpp.models import (
    Autor_Dyscyplina,
    Dyscyplina_Naukowa,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
)
from ewaluacja_optymalizacja.views import _get_discipline_pin_stats
from snapshot_odpiec.models import SnapshotOdpiec


@pytest.mark.django_db
def test_get_discipline_pin_stats_no_authors():
    """Test gdy nie ma autorów z Autor_Dyscyplina dla danej dyscypliny."""
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")

    stats = _get_discipline_pin_stats(dyscyplina)

    assert stats["pinned"] == 0
    assert stats["unpinned"] == 0
    assert stats["total"] == 0
    assert stats["pinned_pct"] == 0.0
    assert stats["unpinned_pct"] == 0.0


@pytest.mark.django_db
def test_get_discipline_pin_stats_with_pinned_and_unpinned():
    """Test obliczania statystyk z przypiętymi i odpiętymi rekordami."""
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")
    autor = baker.make("bpp.Autor")

    # Utwórz Autor_Dyscyplina w latach 2022-2025
    for rok in range(2022, 2026):
        baker.make(
            Autor_Dyscyplina,
            autor=autor,
            rok=rok,
            dyscyplina_naukowa=dyscyplina,
            subdyscyplina_naukowa=None,
        )

    # Utwórz publikacje
    for rok in range(2022, 2025):
        # Przypięte
        pub_pinned = baker.make(Wydawnictwo_Ciagle, rok=rok)
        baker.make(
            Wydawnictwo_Ciagle_Autor,
            rekord=pub_pinned,
            autor=autor,
            dyscyplina_naukowa=dyscyplina,
            przypieta=True,
        )

        # Odpięte
        pub_unpinned = baker.make(Wydawnictwo_Ciagle, rok=rok)
        baker.make(
            Wydawnictwo_Ciagle_Autor,
            rekord=pub_unpinned,
            autor=autor,
            dyscyplina_naukowa=dyscyplina,
            przypieta=False,
        )

    stats = _get_discipline_pin_stats(dyscyplina)

    assert stats["pinned"] == 3
    assert stats["unpinned"] == 3
    assert stats["total"] == 6
    assert stats["pinned_pct"] == 50.0
    assert stats["unpinned_pct"] == 50.0


@pytest.mark.django_db
def test_get_discipline_pin_stats_filters_by_year():
    """Test że funkcja filtruje tylko lata 2022-2025."""
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")
    autor = baker.make("bpp.Autor")

    # Utwórz Autor_Dyscyplina dla WSZYSTKICH lat (2021-2026)
    for rok in range(2021, 2027):
        baker.make(
            Autor_Dyscyplina,
            autor=autor,
            rok=rok,
            dyscyplina_naukowa=dyscyplina,
            subdyscyplina_naukowa=None,
        )

    # Utwórz publikacje poza zakresem (2021, 2026)
    for rok in [2021, 2026]:
        pub = baker.make(Wydawnictwo_Ciagle, rok=rok)
        baker.make(
            Wydawnictwo_Ciagle_Autor,
            rekord=pub,
            autor=autor,
            dyscyplina_naukowa=dyscyplina,
            przypieta=False,
        )

    # Utwórz publikacje w zakresie (2022-2025)
    for rok in range(2022, 2026):
        pub = baker.make(Wydawnictwo_Ciagle, rok=rok)
        baker.make(
            Wydawnictwo_Ciagle_Autor,
            rekord=pub,
            autor=autor,
            dyscyplina_naukowa=dyscyplina,
            przypieta=True,
        )

    stats = _get_discipline_pin_stats(dyscyplina)

    # Powinny być tylko publikacje z lat 2022-2025
    assert stats["total"] == 4
    assert stats["pinned"] == 4
    assert stats["unpinned"] == 0


@pytest.mark.django_db
def test_get_discipline_pin_stats_filters_by_autor_dyscyplina():
    """Test że funkcja uwzględnia tylko autorów z Autor_Dyscyplina."""
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")
    autor_with_ad = baker.make("bpp.Autor")
    autor_without_ad = baker.make("bpp.Autor")

    # Tylko autor_with_ad ma Autor_Dyscyplina dla lat 2022-2025
    for rok in range(2022, 2026):
        baker.make(
            Autor_Dyscyplina,
            autor=autor_with_ad,
            rok=rok,
            dyscyplina_naukowa=dyscyplina,
            subdyscyplina_naukowa=None,
        )

    # autor_without_ad ma Autor_Dyscyplina ale dla innego roku (2020)
    baker.make(
        Autor_Dyscyplina,
        autor=autor_without_ad,
        rok=2020,
        dyscyplina_naukowa=dyscyplina,
        subdyscyplina_naukowa=None,
    )

    # Obu autorzy mają publikacje w 2023
    # (ale autor_without_ad nie ma Autor_Dyscyplina dla 2023)
    pub1 = baker.make(Wydawnictwo_Ciagle, rok=2023)
    baker.make(
        Wydawnictwo_Ciagle_Autor,
        rekord=pub1,
        autor=autor_with_ad,
        dyscyplina_naukowa=dyscyplina,
        przypieta=True,
    )

    # Ta publikacja nie może być utworzona z dyscypliną dla autor_without_ad
    # bo nie ma Autor_Dyscyplina dla 2023 - więc utworzę bez dyscypliny
    pub2 = baker.make(Wydawnictwo_Ciagle, rok=2023)
    baker.make(
        Wydawnictwo_Ciagle_Autor,
        rekord=pub2,
        autor=autor_without_ad,
        dyscyplina_naukowa=None,  # Bez dyscypliny
        przypieta=True,
    )

    stats = _get_discipline_pin_stats(dyscyplina)

    # Tylko publikacja autora_with_ad powinna być liczona
    assert stats["total"] == 1
    assert stats["pinned"] == 1


@pytest.mark.django_db
def test_reset_discipline_pins_dispatches_task_and_redirects(
    client, admin_user, uczelnia, okres_2022
):
    """Widok NIE wykonuje resetu synchronicznie — zleca zadanie i przekierowuje
    na stronę statusu (wcześniej request blokował się do 10 minut)."""
    from unittest.mock import MagicMock, patch

    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")
    autor = baker.make("bpp.Autor")
    for rok in range(2022, 2026):
        baker.make(
            Autor_Dyscyplina,
            autor=autor,
            rok=rok,
            dyscyplina_naukowa=dyscyplina,
            subdyscyplina_naukowa=None,
        )
    # Odpięta publikacja, żeby stats["unpinned"] > 0 (inaczej wczesny warning).
    pub = baker.make(Wydawnictwo_Ciagle, rok=2023)
    baker.make(
        Wydawnictwo_Ciagle_Autor,
        rekord=pub,
        autor=autor,
        dyscyplina_naukowa=dyscyplina,
        przypieta=False,
    )

    client.force_login(admin_user)
    url = reverse(
        "ewaluacja_optymalizacja:reset-discipline-pins",
        kwargs={"pk": dyscyplina.pk},
    )

    with (
        patch("ewaluacja_optymalizacja.tasks.reset_discipline_pins_task") as mock_task,
        patch(
            "ewaluacja_optymalizacja.views.pins.Uczelnia.objects.get_for_request",
            return_value=uczelnia,
        ),
    ):
        mock_task.delay.return_value = MagicMock(id="test-task-id")
        response = client.post(url)

    mock_task.delay.assert_called_once_with(
        uczelnia.pk, dyscyplina.pk, admin_user.pk, okres_pk=okres_2022.pk
    )
    assert response.status_code == 302
    assert response.url == reverse(
        "ewaluacja_optymalizacja:reset-all-pins-status",
        kwargs={"task_id": "test-task-id"},
    )


@pytest.mark.django_db
def test_reset_discipline_pins_task_creates_snapshot_and_resets(uczelnia, admin_user):
    """Zadanie tła tworzy snapshot i resetuje przypięcia dyscypliny (2022-2025).

    Bez LiczbaNDlaUczelni optymalizacja jest pomijana — testujemy sam reset.
    """
    from unittest.mock import patch

    from ewaluacja_optymalizacja.tasks import reset_discipline_pins_task

    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")
    autor = baker.make("bpp.Autor")
    for rok in range(2022, 2026):
        baker.make(
            Autor_Dyscyplina,
            autor=autor,
            rok=rok,
            dyscyplina_naukowa=dyscyplina,
            subdyscyplina_naukowa=None,
        )

    odpięte_rekordy = []
    for rok in range(2022, 2025):
        pub = baker.make(Wydawnictwo_Ciagle, rok=rok)
        rekord = baker.make(
            Wydawnictwo_Ciagle_Autor,
            rekord=pub,
            autor=autor,
            dyscyplina_naukowa=dyscyplina,
            przypieta=False,
        )
        odpięte_rekordy.append(rekord)

    snapshot_count_before = SnapshotOdpiec.objects.count()

    with (
        patch("ewaluacja_optymalizacja.tasks.reset_pins._wait_for_denorm"),
        patch("denorm.tasks.flush_via_queue") as mock_flush,
    ):
        result = reset_discipline_pins_task.apply(
            args=(uczelnia.pk, dyscyplina.pk, admin_user.pk)
        ).result

    # Denormalizacja jest wyzwalana jawnie (jak w starym widoku).
    mock_flush.delay.assert_called_once()

    assert SnapshotOdpiec.objects.count() == snapshot_count_before + 1
    snapshot = SnapshotOdpiec.objects.latest("created_on")
    assert f"przed resetem przypięć - {dyscyplina.nazwa}" in snapshot.comment

    for rekord in odpięte_rekordy:
        rekord.refresh_from_db()
        assert rekord.przypieta is True

    assert result["total_reset"] >= len(odpięte_rekordy)
    assert result["optymalizacja_uruchomiona"] is False


@pytest.mark.django_db
def test_reset_discipline_pins_no_unpinned_shows_warning(client, admin_user):
    """Test że reset bez odpiętych rekordów pokazuje warning."""
    dyscyplina = baker.make(Dyscyplina_Naukowa, nazwa="Testowa", kod="1.1")
    autor = baker.make("bpp.Autor")

    # Utwórz Autor_Dyscyplina
    for rok in range(2022, 2026):
        baker.make(
            Autor_Dyscyplina,
            autor=autor,
            rok=rok,
            dyscyplina_naukowa=dyscyplina,
            subdyscyplina_naukowa=None,
        )

    # Utwórz tylko przypięte publikacje
    pub = baker.make(Wydawnictwo_Ciagle, rok=2023)
    baker.make(
        Wydawnictwo_Ciagle_Autor,
        rekord=pub,
        autor=autor,
        dyscyplina_naukowa=dyscyplina,
        przypieta=True,
    )

    snapshot_count_before = SnapshotOdpiec.objects.count()

    # Wykonaj reset - ten test nie potrzebuje mocków Celery,
    # bo gdy nie ma odpiętych rekordów, view zwraca wcześniej
    client.force_login(admin_user)
    url = reverse(
        "ewaluacja_optymalizacja:reset-discipline-pins",
        kwargs={"pk": dyscyplina.pk},
    )
    response = client.post(url, follow=True)

    # Sprawdź czy NIE utworzono snapshotu
    assert SnapshotOdpiec.objects.count() == snapshot_count_before

    # Sprawdź komunikat
    messages = list(response.context["messages"])
    assert len(messages) == 1
    assert "nie ma odpiętych rekordów" in str(messages[0])
