"""Fragment htmx postępu optymalizacji z odpinaniem bez skryptów inline.

Skrypt we fragmencie podmienianym przez htmx nie wykona się pod ostrą CSP;
fragment niesie więc znaczniki data-*, a obsługuje je
``ewaluacja_optymalizacja/js/postep-odpinania.js`` na stronie statusu.
"""

from django.template.loader import render_to_string
from django.urls import reverse

FRAGMENT = "ewaluacja_optymalizacja/_optimize_unpin_progress.html"


def test_fragment_sukces_ma_znaczniki_zamiast_skryptow():
    html = render_to_string(
        FRAGMENT, {"task_id": "x", "task_ready": True, "success": True}
    )
    assert "<script" not in html
    adres = reverse("ewaluacja_optymalizacja:index")
    assert f'data-przekieruj-na="{adres}"' in html
    assert 'data-przekieruj-po="2000"' in html
    assert 'data-zatrzymaj-polling="progress-container"' in html


def test_fragment_w_toku_bez_znacznikow():
    html = render_to_string(
        FRAGMENT, {"task_id": "x", "task_ready": False, "info": {"progress": 5}}
    )
    assert "<script" not in html
    assert "data-przekieruj-na" not in html
    assert "data-zatrzymaj-polling" not in html
