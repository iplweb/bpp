import pytest

from bpp.const import GR_WPROWADZANIE_DANYCH


@pytest.fixture(autouse=True)
def _www_resolve_public(monkeypatch):
    """Guard SSRF w providerze WWW rozwiązuje host przez DNS. W testach
    domyślnie zwracamy adres publiczny (fetch-testy mockują HTTP, nie DNS),
    żeby suite był hermetyczny i nie zależał od sieci. Testy SSRF nadpisują
    ten sam seam adresami prywatnymi. Patchujemy wąsko ``bezpieczny_http.rozwiaz_ipv4`` —
    NIE globalny ``socket.getaddrinfo`` (ten psułby rozwiązywanie hosta
    bazy/redisa w testcontainers).
    """
    monkeypatch.setattr(
        "bpp.util.bezpieczny_http.rozwiaz_ipv4",
        lambda hostname: ["93.184.216.34"],
    )


@pytest.fixture(autouse=True)
def _crossref_jako_drugie_zrodlo_bez_sieci(monkeypatch):
    """FD#512: zadanie pobierania pyta CrossRef o każdą pracę z DOI, która
    nie przyszła z CrossRef. W testach domyślnie „CrossRef nie zna DOI” —
    testy łączenia źródeł podstawiają własną odpowiedź."""
    monkeypatch.setattr(
        "importer_publikacji.zrodla._pobierz_z_crossref", lambda doi: None
    )


@pytest.fixture(autouse=True)
def _rejestr_doi_bez_sieci(monkeypatch):
    """Po „CrossRef nie zna DOI” importer pyta rejestr doi.org, czy numer
    w ogóle istnieje. W testach domyślnie „nie udało się ustalić” — testy
    rejestru podstawiają własną odpowiedź."""
    monkeypatch.setattr(
        "importer_publikacji.providers.crossref.agencja_doi", lambda doi: None
    )


@pytest.fixture
def importer_bez_zgloszen_user(db):
    """Użytkownik z dostępem do importera (grupa „wprowadzanie danych”),
    ale bez uprawnień do zgłoszeń publikacji."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group

    User = get_user_model()
    user = User.objects.create_user(
        username="importer",
        password="testpass123",
    )
    group, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(group)
    return user


@pytest.fixture
def importer_user(importer_bez_zgloszen_user):
    """Użytkownik z uprawnieniami do importu i do obsługi zgłoszeń
    publikacji (podgląd, przyjmowanie) — wiązanie sesji ze zgłoszeniem
    wymaga obu."""
    from django.contrib.auth.models import Permission

    importer_bez_zgloszen_user.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="zglos_publikacje",
            codename__in=(
                "view_zgloszenie_publikacji",
                "change_zgloszenie_publikacji",
            ),
        )
    )
    return importer_bez_zgloszen_user


@pytest.fixture
def importer_client(importer_user, client):
    """Zalogowany klient z uprawnieniami do importu."""
    client.force_login(importer_user)
    return client


@pytest.fixture
def sample_crossref_data():
    """Przykładowe dane CrossRef API."""
    return {
        "DOI": "10.1234/test.2024.001",
        "title": ["Test Publication Title"],
        "type": "journal-article",
        "author": [
            {
                "family": "Kowalski",
                "given": "Jan",
                "ORCID": "https://orcid.org/0000-0001-2345-6789",
            },
            {
                "family": "Nowak",
                "given": "Anna",
            },
        ],
        "container-title": ["Test Journal"],
        "short-container-title": ["Test J."],
        "publisher": "Test Publisher",
        "language": "en",
        "volume": "42",
        "issue": "3",
        "page": "100-110",
        "published": {"date-parts": [[2024]]},
        "ISSN": ["1234-5678"],
        "issn-type": [
            {"type": "print", "value": "1234-5678"},
        ],
        "subject": ["Computer Science"],
        "resource": {"primary": {"URL": "https://example.com/article"}},
        "license": [
            {
                "URL": "https://creativecommons.org/licenses/by/4.0/",
                "delay-in-days": 0,
            }
        ],
    }
