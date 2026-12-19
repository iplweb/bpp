"""Wyszukiwarka: formularz z sesji z polem niedostępnym dla użytkownika.

Formularz w sesji może zawierać pole, którego ten użytkownik nie widzi
(niepubliczne dla anonimowego — np. wczytany publiczny formularz zapisany
przez redaktora — albo wyłączone później w ustawieniach). JavaScript strony
nie zna takiego pola i odtworzenie formularza się wysypywało
(GlitchTip BPP-FRONTEND-3D/3E na bpp.umlub.pl).
"""

import json

import pytest
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import translation
from multiseek.views import MULTISEEK_SESSION_KEY

from bpp.multiseek_registry import registry
from bpp.views.mymultiseek import usun_niedostepne_pola

pytestmark = pytest.mark.django_db

NIEPUBLICZNE = "Adnotacje"
PUBLICZNE = "Tytuł pracy"


def _warunek(etykieta, wartosc, prev_op=None):
    # Operator po polsku — jak zapisuje go strona w domyślnym języku (testy
    # mają aktywny angielski; operator z innego języka jest tłumaczony, FD 669).
    with translation.override("pl"):
        operator = str(registry.get_field_by_name(etykieta).ops[0])
    return {
        "field": etykieta,
        "operator": operator,
        "value": wartosc,
        "prev_op": prev_op,
    }


def _formularz(*warunki):
    return json.dumps(
        {"form_data": [None, *warunki], "ordering": {}, "report_type": "0"}
    )


def _ustaw_sesje(client, dane):
    sesja = client.session
    sesja[MULTISEEK_SESSION_KEY] = dane
    sesja.save()


def test_pole_niepubliczne_niedostepne_dla_anonimowego(rf):

    request = rf.get("/")
    request.user = AnonymousUser()
    dostepne = {str(p.label) for p in registry.get_fields(request)}
    assert NIEPUBLICZNE not in dostepne
    assert PUBLICZNE in dostepne


def test_anonim_formularz_bez_niedostepnego_pola(client):
    publiczny = _warunek(PUBLICZNE, "x", "or")
    _ustaw_sesje(client, _formularz(_warunek(NIEPUBLICZNE, "tajne"), publiczny))

    res = client.get(reverse("multiseek:index"))

    assert res.status_code == 200
    tresc = res.content.decode()
    # Od django-multiseek 0.11 formularz z sesji to dane (json_script).
    kroki = res.context["multiseek_form_config"]["init"]
    assert [k["field"] for k in kroki if k["op"] == "addField"] == [PUBLICZNE]
    assert f'"{NIEPUBLICZNE}"' not in tresc
    zapisane = json.loads(client.session[MULTISEEK_SESSION_KEY])
    # Pozostały warunek jest teraz pierwszy w grupie — bez operatora łączącego.
    assert zapisane["form_data"] == [None, {**publiczny, "prev_op": None}]
    komunikaty = [str(m) for m in get_messages(res.wsgi_request)]
    assert len(komunikaty) == 1
    assert f"„{NIEPUBLICZNE}”" in komunikaty[0]


def test_anonim_wyniki_nie_szukaja_po_niedostepnym_polu(client):
    res = client.post(
        reverse("multiseek:results"),
        {"json": _formularz(_warunek(NIEPUBLICZNE, "tajne"))},
    )
    assert res.status_code == 200
    zapisane = json.loads(client.session[MULTISEEK_SESSION_KEY])
    assert zapisane["form_data"] == [None]


def test_zalogowany_zachowuje_pole(admin_client):
    dane = _formularz(_warunek(NIEPUBLICZNE, "tajne"))
    _ustaw_sesje(admin_client, dane)

    res = admin_client.get(reverse("multiseek:index"))

    assert res.status_code == 200
    assert json.loads(admin_client.session[MULTISEEK_SESSION_KEY]) == json.loads(dane)
    assert not list(get_messages(res.wsgi_request))


def test_usun_niedostepne_pola_w_zagniezdzonej_grupie(rf):

    request = rf.get("/")
    request.user = AnonymousUser()
    dane = _formularz(
        _warunek(PUBLICZNE, "a"),
        ["and", _warunek(NIEPUBLICZNE, "b"), _warunek(PUBLICZNE, "c", "and")],
    )

    nowy, usuniete = usun_niedostepne_pola(dane, request)

    assert usuniete == {NIEPUBLICZNE}
    assert json.loads(nowy)["form_data"] == [
        None,
        _warunek(PUBLICZNE, "a"),
        ["and", _warunek(PUBLICZNE, "c")],
    ]


@pytest.mark.parametrize("dane", [None, "", "nie json", "[]", '{"x": 1}'])
def test_usun_niedostepne_pola_ignoruje_nie_formularze(rf, dane):

    request = rf.get("/")
    request.user = AnonymousUser()
    assert usun_niedostepne_pola(dane, request) is None
