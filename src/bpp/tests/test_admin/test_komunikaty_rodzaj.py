import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils.html import format_html
from django.utils.safestring import SafeString
from django.utils.translation import override
from model_bakery import baker

from bpp.admin.helpers.komunikaty_rodzaj import uzgodnij_rodzaj
from bpp.models import Wydawca

DODANY = "{} „X” został(a)(-ło) dodany(-na)(-ne) pomyślnie."


@pytest.mark.parametrize(
    "nazwa,oczekiwane",
    [
        ("wydawca", "wydawca „X” został dodany pomyślnie."),
        ("jednostka", "jednostka „X” została dodana pomyślnie."),
        ("źródło", "źródło „X” zostało dodane pomyślnie."),
        ("task result", "task result „X” został(a)(-ło) dodany(-na)(-ne) pomyślnie."),
    ],
)
def test_uzgodnij_rodzaj(nazwa, oczekiwane):
    assert uzgodnij_rodzaj(DODANY.format(nazwa), nazwa) == oczekiwane


@pytest.mark.parametrize(
    "nazwa,oczekiwane",
    [
        ("wydawca", "Można dodać kolejnego wydawcę poniżej."),
        ("typ MNiSW", "Można dodać kolejny typ MNiSW poniżej."),
        ("jednostka", "Można dodać kolejną jednostkę poniżej."),
        ("źródło", "Można dodać kolejne źródło poniżej."),
    ],
)
@pytest.mark.parametrize("zapis", ["kolejne(go)(-ną)(-ny)", "kolejny(-nego)(-ną)(-ne)"])
def test_uzgodnij_rodzaj_kolejny(zapis, nazwa, oczekiwane):
    assert uzgodnij_rodzaj(f"Można dodać {zapis} {nazwa} poniżej.", nazwa) == oczekiwane


def test_uzgodnij_rodzaj_zachowuje_html():
    html = format_html("{} został(a)(-ło) dodany(-na)(-ne)", "<b>")
    wynik = uzgodnij_rodzaj(html, "wydawca")
    assert isinstance(wynik, SafeString)
    assert wynik == "&lt;b&gt; został dodany"

    zwykly = uzgodnij_rodzaj("<b> został(a)(-ło)", "wydawca")
    assert not isinstance(zwykly, SafeString)


def test_uzgodnij_rodzaj_po_angielsku_bez_zmian():
    with override("en"):
        tekst = "został(a)(-ło)"
        assert uzgodnij_rodzaj(tekst, "wydawca") == tekst


def _komunikaty(res):
    return [str(m) for m in get_messages(res.wsgi_request)]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "przycisk,koniec",
    [
        ("_save", "został dodany pomyślnie."),
        (
            "_addanother",
            "został dodany pomyślnie. Można dodać kolejnego wydawcę poniżej.",
        ),
    ],
)
def test_dodanie_wydawcy(admin_client, przycisk, koniec):
    url = reverse("admin:bpp_wydawca_add")
    formularz = admin_client.get(url).context["adminform"].form
    dane = {k: v for k, v in formularz.initial.items() if v is not None}
    dane |= {"nazwa": "Testowy", przycisk: "1"}
    for inline in admin_client.get(url).context["inline_admin_formsets"]:
        prefix = inline.formset.prefix
        dane |= {f"{prefix}-TOTAL_FORMS": 0, f"{prefix}-INITIAL_FORMS": 0}

    res = admin_client.post(url, dane)

    assert res.status_code == 302, res.context["errors"]
    (komunikat,) = _komunikaty(res)
    assert komunikat.startswith("wydawca „")
    assert komunikat.endswith(koniec)


@pytest.mark.django_db
def test_usuniecie_wydawcy(admin_client):
    wydawca = baker.make(Wydawca, nazwa="Testowy")
    url = reverse("admin:bpp_wydawca_delete", args=(wydawca.pk,))

    res = admin_client.post(url, {"post": "yes"})

    assert any(k.endswith("usunięty pomyślnie.") for k in _komunikaty(res))
