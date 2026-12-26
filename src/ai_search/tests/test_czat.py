"""Czat z bazą: dopytywanie, wskazywanie osoby, doprecyzowanie, dostęp."""

import uuid
from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.auth.models import Group, Permission
from django.urls import reverse
from model_bakery import baker

from ai_search import backends, czat, osoby, translator, zglaszanie
from ai_search.models import AISearchQuery, AkceptacjaCzatu, Rozmowa
from bpp.const import GR_WPROWADZANIE_DANYCH

SKRYPT = {"X-BPP-AI-Strona": str(uuid.uuid4()), "X-BPP-AI-Pytanie": "1"}


def _odpowiedz(**pola):
    parsed = czat.OdpowiedzCzatu(**pola)
    return backends.LLMResult(
        parsed=parsed, usage={"input_tokens": 1}, raw=parsed.model_dump_json()
    )


def _kto(nazwisko="Kowalski", **pola):
    return _odpowiedz(osoby=[{"nazwisko": nazwisko, **pola}])


def _prace(numer):
    return _odpowiedz(model="rekord", query=f"autorzy.autor.id = {numer}")


@pytest.fixture(autouse=True)
def _ai(settings, monkeypatch):
    settings.BPP_AI_SEARCH_ENABLED = True
    settings.BPP_AI_BACKEND = "openai"
    settings.BPP_AI_MODEL = "atrapa"
    settings.BPP_AI_BASE_URL = "http://localhost:11434/v1"
    monkeypatch.setattr(translator.schema_export, "schema_for_llm", lambda: "SCHEMAT")


@pytest.fixture
def redaktor(client, django_user_model, uczelnia):
    osoba = django_user_model.objects.create_user("redaktor", is_staff=True)
    osoba.groups.add(Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)[0])
    client.force_login(osoba)
    client.post(reverse("ai_search:czat"), {"akceptuje": "1"})
    return client


@pytest.fixture
def model(monkeypatch):
    """Podstawiony model: odpowiedzi po kolei; zwraca to, co dostał."""

    def ustaw(*odpowiedzi):
        wywolanie = mock.Mock(side_effect=odpowiedzi)
        monkeypatch.setattr(translator, "_call_model", wywolanie)
        return lambda: [w.args[1][0]["content"] for w in wywolanie.call_args_list]

    return ustaw


@pytest.fixture
def kowalscy(db):
    return [
        baker.make("bpp.Autor", nazwisko="Kowalski", imiona=imie)
        for imie in ("Jan", "Adam")
    ]


def _napisz(client, pytanie="znajdź prace Kowalskiego", adres=None, **dane):
    dane = dane or {"pytanie": pytanie}
    r = client.post(adres or reverse("ai_search:czat"), dane)
    assert r.status_code == 302, r.content.decode()
    return Rozmowa.objects.get(), r["Location"].split("#")[0]


def test_kilka_osob_pyta_o_ktora_chodzi(redaktor, model, kowalscy):
    tresci = model(_kto(), _prace(kowalscy[1].pk))
    rozmowa, adres = _napisz(redaktor)
    assert set(rozmowa.tury[0]["kandydaci"]) == {a.pk for a in kowalscy}
    html = redaktor.get(adres).content.decode()
    assert "Kowalski Jan" in html and "Kowalski Adam" in html
    assert AISearchQuery.objects.get().success

    rozmowa, _ = _napisz(redaktor, adres=adres, osoba=str(kowalscy[1].pk))
    assert rozmowa.tury[1]["query"] == f"autorzy.autor.id = {kowalscy[1].pk}"
    assert rozmowa.czeka is None
    # Model wraca do pierwotnego pytania i zna numer, ale nie dane osoby.
    assert "znajdź prace Kowalskiego" in tresci()[-1]
    assert f'osoba "Kowalski": id {kowalscy[1].pk}' in tresci()[-1]
    assert "Adam" not in "".join(tresci())
    assert "Jan" not in "".join(tresci())


def test_wszystkie_osoby(redaktor, model, kowalscy):
    tresci = model(_kto(), _odpowiedz(query="rok = 2024"))
    _, adres = _napisz(redaktor)
    _napisz(redaktor, adres=adres, osoba="wszyscy")
    linia = next(w for w in tresci()[-1].splitlines() if w.startswith("osoba"))
    assert all(str(a.pk) in linia for a in kowalscy)


def test_nie_mozna_wybrac_osoby_spoza_listy(redaktor, model, kowalscy):
    obcy = baker.make("bpp.Autor", nazwisko="Nowak", imiona="Ewa")
    tresci = model(_kto())
    _, adres = _napisz(redaktor)
    rozmowa, _ = _napisz(redaktor, adres=adres, osoba=str(obcy.pk))
    assert rozmowa.tury[-1]["rodzaj"] == "blad"
    assert len(tresci()) == 1
    assert "Nowak" not in str(rozmowa.tury)


def test_jedna_osoba_bez_pytania(redaktor, model, kowalscy):
    jan = kowalscy[0]
    tresci = model(_kto(imiona="Jan"), _prace(jan.pk))
    rozmowa, _ = _napisz(redaktor, "prace Jana Kowalskiego")
    assert rozmowa.tury[0]["rodzaj"] == "wynik"
    assert f'osoba "Kowalski Jan": id {jan.pk}' in tresci()[1]


def test_literowke_potwierdza_uzytkownik(redaktor, model):
    baker.make("bpp.Autor", nazwisko="Brzęczyszczykiewicz", imiona="Jan")
    model(_kto("Brzeczyszczykiewicz"))
    rozmowa, _ = _napisz(redaktor)
    assert rozmowa.tury[0]["rodzaj"] == "osoby"


def test_nieznana_osoba_wraca_do_modelu(redaktor, model):
    tresci = model(_kto("Qwertz"), _odpowiedz(dopytaj="Kogo szukasz?"))
    rozmowa, adres = _napisz(redaktor)
    assert "nikogo takiego nie ma w BPP" in tresci()[1]
    assert rozmowa.tury[0]["rodzaj"] == "dopytanie"
    assert "Kogo szukasz?" in redaktor.get(adres).content.decode()


def test_osoby_tylko_ze_swojej_uczelni(uczelnia):
    obca = baker.make("bpp.Uczelnia")
    swoj, _obcy = (
        baker.make(
            "bpp.Autor",
            nazwisko="Kowalski",
            aktualna_jednostka=baker.make("bpp.Jednostka", uczelnia=u),
        )
        for u in (uczelnia, obca)
    )
    assert osoby.znajdz(osoby.Osoba(nazwisko="Kowalski"), uczelnia) == ([swoj.pk], True)


def test_inna_osoba_pyta_ponownie(kowalscy):
    ustalone = {"kowalski": {"nazwa": "Kowalski", "numery": [kowalscy[0].pk]}}
    linie, wybor = osoby.sprawdz([osoby.Osoba(nazwisko="Kowalski")], ustalone)
    assert linie and wybor is None
    _, wybor = osoby.sprawdz([osoby.Osoba(nazwisko="Kowalski", inna=True)], ustalone)
    assert wybor.kandydaci == [kowalscy[1].pk]


def test_doprecyzowanie_dostaje_poprzednie_zapytanie(redaktor, model):
    tresci = model(
        _odpowiedz(query="rok >= 2020"), _odpowiedz(query="rok >= 2020 and rok = 2024")
    )
    _, adres = _napisz(redaktor, "prace od 2020")
    _napisz(redaktor, "tylko z 2024", adres=adres)
    assert "rok >= 2020 | znaleziono: 0" in tresci()[1]
    assert "NOWA WIADOMOŚĆ:\ntylko z 2024" in tresci()[1]


@pytest.mark.parametrize("ile", [1, 7])
def test_wynik_pokazuje_pierwsze_prace_i_linki(redaktor, model, denorms, ile):
    for nr in range(ile):
        baker.make(
            "bpp.Wydawnictwo_Ciagle", rok=2000 + nr, tytul_oryginalny=f"Praca nr {nr}"
        )
    denorms.flush()
    model(_odpowiedz(model="rekord", query="rok > 1999"))
    rozmowa, adres = _napisz(redaktor, "wszystkie prace")
    assert rozmowa.tury[0]["liczba"] == ile
    html = redaktor.get(adres).content.decode()
    assert f"Praca nr {ile - 1}" in html  # najnowsza
    assert html.count("Praca nr") == min(ile, czat.ILE_PIERWSZYCH)
    assert f"Pokaż wszystkie ({ile})" in html
    assert reverse("bpp:zapytanie") + "?model=rekord&amp;query=rok+%3E+1999" in html


def test_wynik_z_osobami(redaktor, model, kowalscy):
    model(_odpowiedz(model="autor", query='nazwisko = "Kowalski"'))
    _, adres = _napisz(redaktor, "osoby o nazwisku Kowalski")
    html = redaktor.get(adres).content.decode()
    assert "Znaleziono osób: 2" in html
    assert kowalscy[0].get_absolute_url() in html


def test_dopytanie_ma_przyciski_tylko_pod_ostatnia_odpowiedzia(redaktor, model):
    model(
        _odpowiedz(dopytaj="Według czego?", opcje=["punktów", "cytowań"]),
        _odpowiedz(query="punkty_kbn > 100"),
    )
    _, adres = _napisz(redaktor, "najlepsze prace")
    html = redaktor.get(adres).content.decode()
    assert 'value="punktów"' in html
    assert "data-ai-wybor>" in html
    _napisz(redaktor, "punktów", adres=adres)
    assert "data-ai-wybor disabled>" in redaktor.get(adres).content.decode()


def test_funkcja_daje_link(redaktor, model):
    model(_odpowiedz(funkcja={"nazwa": "zestawienie", "wiersze": "rok"}))
    rozmowa, adres = _napisz(redaktor, "ile prac rocznie")
    assert "pivot_row=rok" in rozmowa.tury[0]["adres"]
    assert "Otwórz" in redaktor.get(adres).content.decode()


def test_skrypt_dostaje_ture_i_adres(redaktor, model):
    model(_odpowiedz(dopytaj="<b>Co?</b>", opcje=["to"]))
    r = redaktor.post(reverse("ai_search:czat"), {"pytanie": "hej"}, headers=SKRYPT)
    dane = r.json()
    assert dane["adres"].endswith(f"/{Rozmowa.objects.get().pk}/")
    assert "&lt;b&gt;Co?" in dane["html"]


def test_pusta_wiadomosc(redaktor, model):
    tresci = model()
    r = redaktor.post(reverse("ai_search:czat"), {"pytanie": " "}, headers=SKRYPT)
    assert r.status_code == 400 and r.json()["blad"]
    assert not tresci() and not Rozmowa.objects.exists()


def test_awaria_uslugi_zostaje_w_rozmowie(redaktor, model):
    model(ConnectionError("tajny" + "-klucz"))
    rozmowa, _ = _napisz(redaktor)
    assert "chwilowo niedostępna" in rozmowa.tury[0]["tekst"]
    wpis = AISearchQuery.objects.get()
    assert not wpis.success and wpis.rozmowa == rozmowa
    assert "tajny-klucz" not in wpis.error


def test_limit_dlugosci_rozmowy(redaktor, model, monkeypatch):
    monkeypatch.setattr(czat, "MAKS_TUR", 1)
    tresci = model(_odpowiedz(query="rok = 2024"))
    _, adres = _napisz(redaktor)
    rozmowa, _ = _napisz(redaktor, "dalej", adres=adres)
    assert rozmowa.tury[-1]["rodzaj"] == "blad"
    assert len(tresci()) == 1


def test_cudzej_rozmowy_nie_widac(redaktor, uczelnia):
    cudza = baker.make(Rozmowa, uczelnia=uczelnia)
    assert redaktor.get(reverse("ai_search:czat", args=[cudza.pk])).status_code == 404


def test_bez_uprawnien(client, django_user_model, uczelnia):
    adres = reverse("ai_search:czat")
    assert client.get(adres).status_code == 302
    client.force_login(django_user_model.objects.create_user("zwykly"))
    assert client.get(adres).status_code == 403


def test_pusta_strona_ma_przyklady_i_beta(redaktor):
    html = redaktor.get(reverse("ai_search:czat")).content.decode()
    assert "BETA" in html
    assert 'data-ai-przyklad="znajdź prace Kowalskiego"' in html


def test_pierwsze_wejscie_wymaga_akceptacji(redaktor, model):
    AkceptacjaCzatu.objects.all().delete()
    adres = reverse("ai_search:czat")
    tresci = model()
    html = redaktor.get(adres).content.decode()
    assert "Akceptuję i przechodzę do czatu" in html
    assert "data-ai-czat-form" not in html
    # Pominięcie ekranu nic nie daje: bez akceptacji nic nie idzie do modelu.
    assert redaktor.post(adres, {"pytanie": "hej"}).status_code == 302
    r = redaktor.post(adres, {"pytanie": "hej"}, headers=SKRYPT)
    assert r.json() == {"przejdz": adres}
    assert not tresci() and not Rozmowa.objects.exists()

    redaktor.post(adres, {"akceptuje": "1"})
    assert "data-ai-czat-form" in redaktor.get(adres).content.decode()
    assert "Wróć do czatu" in redaktor.get(adres + "?informacja=1").content.decode()


def test_zmiana_dostawcy_wymaga_nowej_akceptacji(redaktor, settings):
    settings.BPP_AI_BACKEND = "deepseek"
    settings.BPP_AI_MODEL = ""  # domyślny dostawcy
    settings.BPP_AI_BASE_URL = ""
    settings.BPP_AI_API_KEY = "zmyslony" + "-klucz"
    html = redaktor.get(reverse("ai_search:czat")).content.decode()
    assert "Akceptuję i przechodzę do czatu" in html


def test_historia_tylko_wlasnych_rozmow(redaktor, model, uczelnia):
    baker.make(Rozmowa, uczelnia=uczelnia, tury=[{"pytanie": "cudze pytanie"}])
    model(*[_odpowiedz(dopytaj="Co?") for _ in range(3)])
    adresy = []
    for pytanie in ("pierwsza", "druga"):
        r = redaktor.post(reverse("ai_search:czat"), {"pytanie": pytanie})
        adresy.append(r["Location"].split("#")[0])
    r = redaktor.post(adresy[0], {"pytanie": "dalej"}, headers=SKRYPT)
    historia = r.json()["historia"]
    # Ostatnio używana na górze, pod tytułem z pierwszego pytania.
    assert historia.index(adresy[0]) < historia.index(adresy[1])
    assert "pierwsza" in historia and "dalej" not in historia
    assert "cudze" not in historia
    assert historia in redaktor.get(adresy[0]).content.decode()


def test_tokeny_i_koszt_pod_odpowiedzia(redaktor, model, monkeypatch):
    monkeypatch.setattr("ai_search.views.pricing.is_free", lambda: False)
    monkeypatch.setattr("ai_search.views.pricing.active_prices", lambda: {})
    monkeypatch.setattr(
        "ai_search.views.pricing.cost_usd_from_usage", lambda *a: Decimal("0.002")
    )
    monkeypatch.setattr("ai_search.views.fx.usd_to_pln_rate", lambda: Decimal("4"))
    odpowiedz = _odpowiedz(dopytaj="Co?")
    odpowiedz.usage = {
        "input_tokens": 1000,
        "cache_read_tokens": 24000,
        "output_tokens": 58,
    }
    model(odpowiedz)
    rozmowa, adres = _napisz(redaktor)
    assert rozmowa.tury[0]["zuzycie"] == {
        "wyslane": 25000,
        "odebrane": 58,
        "koszt": "0.0080",
    }
    html = redaktor.get(adres).content.decode().replace("\xa0", " ")
    assert "Tokeny: wysłane 25 000, odebrane 58" in html


def _ocen(client, rozmowa, **dane):
    adres = reverse("ai_search:czat_ocena", args=[rozmowa.pk])
    return client.post(adres, {"nr": "0", **dane}, headers=SKRYPT)


def _w_adminie(client, rozmowa):
    adres = reverse("admin:ai_search_rozmowa_change", args=[rozmowa.pk])
    return client.get(adres)


@pytest.mark.parametrize("powod", ["wulgaryzmy", "inny_temat"])
def test_naduzycie_odmowa_i_alert(redaktor, model, mocker, admin_client, powod):
    alerty = mocker.patch.object(zglaszanie, "capture_message")
    model(_odpowiedz(naduzycie=powod), _odpowiedz(query="rok = 2024"))
    rozmowa, adres = _napisz(redaktor, "ble ble")
    assert rozmowa.tury[0]["rodzaj"] == "naduzycie" and rozmowa.oznaczona
    [alert] = alerty.call_args_list  # nie dubluje go „pytanie bez odpowiedzi”
    assert str(rozmowa.pk) in alert.kwargs["extra"]["rozmowa"]
    wpis = AISearchQuery.objects.get()
    assert (wpis.naduzycie, wpis.success) == (powod, False)
    assert "ble ble" in _w_adminie(admin_client, rozmowa).content.decode()

    # Dalej można normalnie pytać, a oznaczenie zostaje.
    rozmowa, _ = _napisz(redaktor, "prace z 2024", adres=adres)
    assert rozmowa.tury[1]["rodzaj"] == "wynik" and rozmowa.oznaczona


def test_transkrypt_w_adminie(redaktor, model, admin_client, kowalscy):
    model(
        _kto(),
        _odpowiedz(model="autor", query=f"id = {kowalscy[1].pk}"),
        _odpowiedz(dopytaj="Według czego?", opcje=["punkty", "cytowania"]),
    )
    rozmowa, adres = _napisz(redaktor)
    _napisz(redaktor, adres=adres, osoba=str(kowalscy[1].pk))
    _napisz(redaktor, "a najlepsze?", adres=adres)
    _ocen(redaktor, rozmowa, nr="1", ocena="1")
    _ocen(redaktor, rozmowa, nr="1", zgloszenie="To nie ten Kowalski")
    html = _w_adminie(admin_client, rozmowa).content.decode()
    for tekst in (
        "znajdź prace Kowalskiego",
        "Kowalski Jan",
        f"id = {kowalscy[1].pk}",
        "zła odpowiedź",
        "To nie ten Kowalski",
        "a najlepsze?",
        "Według czego?",
        "cytowania",
    ):
        assert tekst in html, tekst
    wpis = AISearchQuery.objects.first()
    adres = reverse("admin:ai_search_aisearchquery_change", args=[wpis.pk])
    assert "Zobacz całą rozmowę" in admin_client.get(adres).content.decode()


@pytest.fixture
def dwie_rozmowy(uczelnia, admin_user):
    dobra, zla = (
        baker.make(
            Rozmowa,
            user=admin_user,
            uczelnia=uczelnia,
            tury=[
                {
                    "pytanie": pytanie,
                    "tresc": pytanie,
                    "rodzaj": "blad",
                    "tekst": "ok",
                    "zuzycie": {"wyslane": 1, "odebrane": 2, "koszt": "0.0123"},
                }
            ],
        )
        for pytanie in ("prace o żółwiach", "prace o kotach")
    )
    baker.make(AISearchQuery, rozmowa=dobra, success=True, cost_pln=Decimal("0.0123"))
    baker.make(AISearchQuery, rozmowa=zla, success=False, zla_ocena=True)
    return dobra, zla


def test_admin_widzi_i_filtruje_wszystkie_rozmowy(dwie_rozmowy, admin_client):
    lista = reverse("admin:ai_search_rozmowa_changelist")

    def widac(**filtr):
        html = admin_client.get(lista, filtr).content.decode()
        return "żółwiach" in html, "kotach" in html

    assert widac() == (True, True)
    assert widac(q="ŻÓŁWIACH") == (True, False)  # szuka w treści
    assert widac(zle="ocena") == (False, True)
    assert widac(zle="bez-odpowiedzi") == (False, True)
    assert _w_adminie(admin_client, dwie_rozmowy[0]).status_code == 200

    dane = {"action": "pobierz_json", "_selected_action": [str(dwie_rozmowy[0].pk)]}
    [rozmowa] = admin_client.post(lista, dane).json()
    assert rozmowa["tury"][0]["pytanie"] == "prace o żółwiach"
    assert rozmowa["tury"][0]["zuzycie"]["koszt"] == "0.0123"


def test_koszt_widzi_tylko_superuzytkownik(
    dwie_rozmowy, redaktor, admin_client, django_user_model
):
    osoba = django_user_model.objects.get(username="redaktor")
    osoba.user_permissions.add(
        *Permission.objects.filter(codename__in=("view_rozmowa", "view_aisearchquery"))
    )
    rozmowa = dwie_rozmowy[0]
    AISearchQuery.objects.update(uczelnia=rozmowa.uczelnia)
    wpis = rozmowa.aisearchquery_set.get()
    adresy = [
        reverse("admin:ai_search_rozmowa_changelist"),
        reverse("admin:ai_search_rozmowa_change", args=[rozmowa.pk]),
        reverse("admin:ai_search_aisearchquery_changelist"),
        reverse("admin:ai_search_aisearchquery_change", args=[wpis.pk]),
    ]
    for adres in adresy:
        for klient, widzi in ((admin_client, True), (redaktor, False)):
            r = klient.get(adres)
            assert r.status_code == 200, adres
            assert ("0,0123" in r.content.decode()) is widzi, adres
    dane = {"action": "pobierz_json", "_selected_action": [str(rozmowa.pk)]}
    r = redaktor.post(adresy[0], dane)
    assert "0.0123" not in r.content.decode()

    # W samym czacie.
    for klient, nazwa in ((admin_client, "admin"), (redaktor, "redaktor")):
        Rozmowa.objects.filter(pk=rozmowa.pk).update(
            user=django_user_model.objects.get(username=nazwa)
        )
        adres = reverse("ai_search:czat", args=[rozmowa.pk])
        klient.post(adres, {"akceptuje": "1"})
        html = klient.get(adres).content.decode()
        assert "Tokeny: wysłane 1, odebrane 2" in html
        assert ("0,0123" in html) is (nazwa == "admin")
        assert ("koszt: [koszt]" in html) is (nazwa == "admin")


def test_zla_ocena_i_cofniecie(redaktor, model):
    model(_odpowiedz(dopytaj="Co?"))
    rozmowa, _ = _napisz(redaktor)
    for ocena, zla in (("1", True), ("0", False)):
        r = _ocen(redaktor, rozmowa, ocena=ocena)
        assert ("Wyślij zgłoszenie" in r.json()["html"]) is zla
        rozmowa.refresh_from_db()
        assert rozmowa.tury[0]["zla"] is zla
        assert AISearchQuery.objects.get().zla_ocena is zla


def test_zgloszenie_przygotowane_przez_ai_wysyla_uzytkownik(
    redaktor, model, mailoutbox, django_user_model, admin_client
):
    django_user_model.objects.filter(username="redaktor").update(
        first_name="Anna", last_name="Lis", email="a.lis@example.org"
    )
    model(_odpowiedz(zgloszenie="Lista prac jest pusta."))
    rozmowa, adres = _napisz(redaktor, "zgłoś, że lista jest pusta")
    assert "Lista prac jest pusta." in redaktor.get(adres).content.decode()
    assert not mailoutbox

    for _ in range(2):  # podwójne kliknięcie to nadal jeden mail
        r = _ocen(redaktor, rozmowa, zgloszenie="Lista prac jest pusta!")
        assert "Zgłoszenie wysłane" in r.json()["html"]
    [mail] = mailoutbox
    assert mail.to == ["support@iplweb.pl"]
    assert mail.reply_to == ["a.lis@example.org"]
    assert "Anna Lis" in mail.from_email and "a.lis" not in mail.from_email
    assert "Lista prac jest pusta!" in mail.body and str(rozmowa.pk) in mail.body
    rozmowa.refresh_from_db()
    assert rozmowa.zgloszona
    assert _w_adminie(admin_client, rozmowa).status_code == 200


def test_nieudana_wysylka_zgloszenia(redaktor, model, mocker):
    model(_odpowiedz(zgloszenie="x"))
    rozmowa, _ = _napisz(redaktor)
    mocker.patch.object(zglaszanie.EmailMessage, "send", side_effect=OSError)
    r = _ocen(redaktor, rozmowa, zgloszenie="x")
    assert r.status_code == 400 and "Nie udało się" in r.json()["blad"]
    rozmowa.refresh_from_db()
    assert not rozmowa.zgloszona


def test_ocena_tylko_wlasnej_i_istniejacej_odpowiedzi(redaktor, model, uczelnia):
    model(_odpowiedz(dopytaj="Co?"))
    rozmowa, _ = _napisz(redaktor)
    assert _ocen(redaktor, rozmowa, nr="1", ocena="1").status_code == 404
    cudza = baker.make(Rozmowa, uczelnia=uczelnia, tury=rozmowa.tury)
    assert _ocen(redaktor, cudza, ocena="1").status_code == 404


def test_menu_prowadzi_do_czatu(redaktor):
    assert reverse("ai_search:czat") in redaktor.get("/").content.decode()
