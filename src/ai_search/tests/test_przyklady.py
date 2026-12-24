"""Przykładowe pytania nad formularzem „własnymi słowami”."""

from html.parser import HTMLParser

import pytest
from django.urls import reverse

from ai_search import translator
from ai_search.forms import PRZYKLADY, AISearchForm


@pytest.fixture(autouse=True)
def _wlaczone(settings, uczelnia):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "mistral"
    settings.BPP_AI_API_KEY = "k"


class _Linki(HTMLParser):
    def __init__(self):
        super().__init__()
        self.adresy = []

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href") or ""
        if tag == "a" and href.startswith("?model="):
            self.adresy.append(href)


@pytest.mark.django_db
def test_klikniety_przyklad_wypelnia_formularz_bez_wysylania(admin_client, mocker):
    model_ai = mocker.patch.object(translator, "_call_model")
    adres = reverse("ai_search:index")
    linki = _Linki()
    linki.feed(admin_client.get(adres).content.decode())
    oczekiwane = [(m, p) for _, m, pytania in PRZYKLADY for p in pytania]
    assert len(linki.adresy) == len(oczekiwane)
    for link, (model, pytanie) in zip(linki.adresy, oczekiwane, strict=True):
        form = admin_client.get(adres + link).context["form"]
        assert (form["model"].value(), form["pytanie"].value()) == (model, pytanie)
        assert AISearchForm({"model": model, "pytanie": pytanie}).is_valid()
    model_ai.assert_not_called()


@pytest.mark.django_db
def test_zly_parametr_nie_psuje_formularza(admin_client):
    r = admin_client.get(
        reverse("ai_search:index"), {"model": "x", "pytanie": "<script>x" + "a" * 900}
    )
    assert r.status_code == 200
    assert r.context["form"]["model"].value() == "rekord"
    assert len(r.context["form"]["pytanie"].value()) == 500
    assert "<script>x" not in r.content.decode()
