import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory
from django.urls import reverse
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from deduplikator_autorow.utils import export_duplicates_to_xlsx
from deduplikator_autorow.views import download_duplicates_xlsx

User = get_user_model()


@pytest.mark.django_db
def test_export_duplicates_to_xlsx_basic():
    """Test that export_duplicates_to_xlsx function doesn't crash"""
    try:
        result = export_duplicates_to_xlsx()
        assert isinstance(result, bytes)
        # XLSX files should start with PK signature
        assert result[:2] == b"PK"
        # Should be a valid XLSX file with some reasonable size
        assert len(result) > 1000  # At least 1KB for headers and structure
    except Exception as e:
        # Function should not crash even with no data
        raise AssertionError(f"export_duplicates_to_xlsx crashed: {e}") from e


@pytest.mark.django_db
def test_download_duplicates_xlsx_view():
    """Test that the download view works for authenticated users"""
    factory = RequestFactory()
    request = factory.get("/download-duplicates-xlsx/")

    # Create authenticated user with the required group
    user = User.objects.create_user("testuser", password="testpass")
    group, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(group)
    request.user = user
    request.session = {}

    try:
        response = download_duplicates_xlsx(request)
        # Should return HTTP response, not crash
        assert hasattr(response, "status_code")
        # Should be successful or redirect
        assert response.status_code in [200, 302]
    except Exception as e:
        # Should not crash on valid request
        raise AssertionError(f"download_duplicates_xlsx view crashed: {e}") from e


@pytest.mark.django_db
def test_download_duplicates_xlsx_permission():
    """Test that download view requires proper permissions"""
    request = RequestFactory().get("/download-duplicates-xlsx/")
    # Użytkownik BEZ wymaganej grupy
    request.user = baker.make("bpp.BppUser", is_active=True)
    request.session = {}

    with pytest.raises(PermissionDenied):
        download_duplicates_xlsx(request)


@pytest.mark.django_db
def test_xlsx_url_pattern():
    """Test that the URL pattern is properly configured"""
    url = reverse("deduplikator_autorow:download_duplicates_xlsx")
    assert url == "/deduplikator_autorow/download-duplicates-xlsx/"


@pytest.mark.django_db
def test_xlsx_content_type(auth_client):
    """Test that XLSX download returns proper content type"""
    response = auth_client.get(reverse("deduplikator_autorow:download_duplicates_xlsx"))

    # 302 oznaczałoby błąd generowania pliku (widok wraca wtedy na listę).
    assert response.status_code == 200
    assert response["Content-Type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response["Content-Disposition"].startswith(
        'attachment; filename="duplikaty_autorow_'
    )
    assert response.content[:2] == b"PK"


@pytest.mark.django_db
def test_xlsx_structure_and_format(dwoch_glownych_autorow):
    """Test that XLSX has correct structure with new columns and formatting"""
    from io import BytesIO

    from openpyxl import load_workbook

    ws = load_workbook(BytesIO(export_duplicates_to_xlsx())).active

    assert [cell.value for cell in ws[1]] == [
        "Główny autor",
        "ORCID głównego autora",
        "BPP ID głównego autora",
        "BPP URL głównego autora",
        "PBN UID głównego autora",
        "PBN URL głównego autora",
        "Duplikat",
        "ORCID duplikatu",
        "BPP ID duplikatu",
        "BPP URL duplikatu",
        "PBN UID duplikatu",
        "PBN URL duplikatu",
        "Pewność podobieństwa",
        "Ilość duplikatów",
        "Tryb",
    ]
    assert ws.max_row == 3  # nagłówek + po jednym kandydacie na autora

    glowny = dwoch_glownych_autorow[0]
    wiersz = {
        naglowek.value: komorka for naglowek, komorka in zip(ws[1], ws[2], strict=True)
    }
    assert wiersz["Główny autor"].value == "Kowalski Adam"
    assert wiersz["BPP ID głównego autora"].value == glowny.pk

    bpp_url = wiersz["BPP URL głównego autora"]
    assert bpp_url.value.startswith("https://")
    assert bpp_url.value.endswith(f"/bpp/autor/{glowny.pk}/")
    assert bpp_url.hyperlink.target == bpp_url.value

    # Ułamek 0..1, nie procent
    assert wiersz["Pewność podobieństwa"].value == 0.8
    assert wiersz["Ilość duplikatów"].value == 1
    # Otherwise, pass - might be due to missing test data


@pytest.mark.django_db
def test_xlsx_export_includes_tryb_column():
    from io import BytesIO

    from openpyxl import load_workbook

    from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun
    from deduplikator_autorow.utils.export import export_duplicates_to_xlsx

    scan = DuplicateScanRun.objects.create(status=DuplicateScanRun.Status.COMPLETED)
    a1 = baker.make("bpp.Autor", nazwisko="X", imiona="A")
    a2 = baker.make("bpp.Autor", nazwisko="X", imiona="A")
    b1 = baker.make("bpp.Autor", nazwisko="Y", imiona="B")
    b2 = baker.make("bpp.Autor", nazwisko="Y", imiona="B")
    DuplicateCandidate.objects.create(
        scan_run=scan,
        main_autor=a1,
        duplicate_autor=a2,
        confidence_score=80,
        confidence_percent=0.6,
        main_autor_name="X A",
        duplicate_autor_name="X A",
        scan_mode="pbn",
    )
    DuplicateCandidate.objects.create(
        scan_run=scan,
        main_autor=b1,
        duplicate_autor=b2,
        confidence_score=80,
        confidence_percent=0.6,
        main_autor_name="Y B",
        duplicate_autor_name="Y B",
        scan_mode="general",
    )
    content = export_duplicates_to_xlsx()
    wb = load_workbook(BytesIO(content))
    ws = wb.active
    headers = [c.value for c in ws[1]]
    assert "Tryb" in headers, f"Headers do not include 'Tryb': {headers}"

    tryb_col_idx = headers.index("Tryb") + 1
    tryby = {
        ws.cell(row=r, column=tryb_col_idx).value for r in range(2, ws.max_row + 1)
    }
    assert "PBN" in tryby
    assert "Ogólny" in tryby
