"""Skrypt inline strony deduplikatora musi być poprawnym JavaScriptem także
wtedy, gdy nie ma głównego autora (skan w toku, brak kandydatów).

GlitchTip BPP-FRONTEND-3P: ``var mainAuthorId = {{ glowny_autor.pk }};`` bez
autora renderowało się jako ``var mainAuthorId = ;`` — SyntaxError wyłączał
cały skrypt strony.
"""

import json
import re

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from deduplikator_autorow.models import DuplicateCandidate, DuplicateScanRun

URL = "deduplikator_autorow:duplicate_authors"
ID_ELEMENTU = "deduplikator-glowny-autor-id"

# Przypisanie z pustą prawą stroną (`= ;`, `=;`) — ślad pustej wstawki.
PUSTA_WSTAWKA = re.compile(r"=\s*[;,]")


@pytest.fixture
def auth_client(client, db):
    user = baker.make("bpp.BppUser", is_active=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    user.groups.add(grp)
    client.force_login(user)
    return client


def _skrypty_js(html):
    for atrybuty, js in re.findall(
        r"<script(\b[^>]*)>(.*?)</script\s*>", html, re.S | re.I
    ):
        if "src=" in atrybuty or "type=" in atrybuty:
            continue
        yield js


def _id_glownego_autora(html):
    m = re.search(rf'<script id="{ID_ELEMENTU}" type="application/json">(.*?)<', html)
    assert m, "brak elementu json_script z ID głównego autora"
    return json.loads(m.group(1))


@pytest.mark.django_db
def test_bez_glownego_autora_skrypt_bez_pustej_wstawki(auth_client):
    DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.RUNNING,
        total_authors_to_scan=10,
        authors_scanned=3,
    )
    response = auth_client.get(reverse(URL))
    assert response.status_code == 200
    assert response.context["glowny_autor"] is None
    html = response.content.decode()

    for js in _skrypty_js(html):
        assert not PUSTA_WSTAWKA.search(js)
    assert _id_glownego_autora(html) is None


@pytest.mark.django_db
def test_z_glownym_autorem_id_trafia_do_skryptu(auth_client):
    scan = DuplicateScanRun.objects.create(
        status=DuplicateScanRun.Status.COMPLETED, finished_at=timezone.now()
    )
    main = baker.make("bpp.Autor", nazwisko="Mainowski", imiona="Adam")
    dup = baker.make("bpp.Autor", nazwisko="Mainowski", imiona="Adam")
    DuplicateCandidate.objects.create(
        scan_run=scan,
        main_autor=main,
        duplicate_autor=dup,
        confidence_score=90,
        confidence_percent=0.9,
        main_autor_name="Adam Mainowski",
        duplicate_autor_name="Adam Mainowski",
        scan_mode="pbn",
    )
    response = auth_client.get(reverse(URL))
    assert response.context["glowny_autor"] == main
    assert _id_glownego_autora(response.content.decode()) == main.pk
