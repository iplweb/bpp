"""Testy utwardzeń bezpieczeństwa L2-L4 (audyt SAST 2026-07)."""

import pytest
from model_bakery import baker

# --- L3: tytuł multiseek z POST bez sanityzacji ---------------------------


def test_sanitize_multiseek_title_usuwa_xss():
    """suggested-title z formularza wyszukiwania trafia do sesji i jest
    renderowany |safe — musi być sanityzowany (jak AJAX update_multiseek_title)."""
    from bpp.util import sanitize_multiseek_title

    out = sanitize_multiseek_title("<script>alert(1)</script>Raport słotów")
    assert "<script>" not in out
    assert "Raport" in out

    out2 = sanitize_multiseek_title('<img src=x onerror="alert(1)">')
    assert "onerror" not in out2


# --- L2: message.message wstrzykiwany do <script> -------------------------


def test_base_html_toast_bez_message_w_skrypcie():
    """base.html nie wstrzykuje message.message do skryptu — komunikaty idą
    przez filtr komunikaty_json_script (blok JSON z escapowanym ``<>&``),
    więc ``</script>`` w komunikacie nie wyłamie się z bloku.

    Czytamy plik wprost z dysku (nie przez loader) — dbtemplates może podać
    „base.html" z bazy, jeśli inny test go tam wgra (niedeterministyczne pod
    xdist)."""
    from pathlib import Path

    import django_bpp

    src = (
        Path(django_bpp.__file__).parent / "templates" / "base.html"
    ).read_text(encoding="utf-8")
    assert "message.message" not in src
    assert "messages|komunikaty_json_script" in src


@pytest.mark.django_db
def test_komunikat_z_zamknieciem_skryptu_nie_wylamuje_sie_z_bloku(rf):
    """Ta sama własność co dawny escapejs: treść komunikatu nie zamyka
    bloku <script> i nie otwiera komentarza HTML."""
    import json

    from django.contrib.messages import constants
    from django.contrib.messages.storage.base import Message

    from bpp.templatetags.komunikaty import komunikaty_json_script

    zly = "</script><script>alert(1)</script><!--"
    html = str(
        komunikaty_json_script([Message(constants.ERROR, zly)], "bpp-komunikaty")
    )
    srodek = html.split(">", 1)[1].rsplit("</script>", 1)[0]
    assert "<" not in srodek and ">" not in srodek
    dane = json.loads(srodek)
    assert dane[0]["text"] == zly
    assert dane[0]["html"] == (
        "&lt;/script&gt;&lt;script&gt;alert(1)&lt;/script&gt;&lt;!--"
    )
    assert dane[0]["cssClass"] == "error"


# --- L4: admin mark_safe f-string z nieescapowaną nazwą -------------------


@pytest.mark.django_db
def test_link_do_obiektu_escapuje_nazwe():
    """link_do_obiektu budował etykietę przez mark_safe(obj) — nazwa obiektu
    (np. nazwisko autora) trafiała do HTML bez escapowania (admin)."""
    from bpp.admin.helpers import link_do_obiektu
    from bpp.models import Autor

    autor = baker.make(
        Autor, nazwisko="<script>alert(1)</script>", imiona="J", tytul=None
    )
    link = str(link_do_obiektu(autor))

    assert "<script>" not in link
    assert "&lt;script&gt;" in link
