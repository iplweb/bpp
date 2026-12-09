"""Zgłoś publikację: autorzy spoza BPP.

Wiersz autora zgłoszenia może opisywać osobę, której nie ma w BPP (imiona,
nazwisko, ORCID, afiliacja tekstem). Do kroku „Autorzy” trafia cała lista
autorów z pliku PDF, w kolejności z pliku, a zgłaszający może sam dopisać
autora spoza BPP. Redaktor widzi takich autorów w module redagowania.
"""

from unittest.mock import Mock, patch

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.urls import reverse
from model_bakery import baker

from bpp.admin.zglos_publikacje_helpers import (
    KorzystaZNumeruZgloszeniaInlineMixin,
    UzupelniajWstepneDanePoNumerzeZgloszeniaMixin,
)
from bpp.const import NUMER_ZGLOSZENIA_PARAM
from bpp.models import Autor, Autor_Jednostka
from zglos_publikacje.forms import (
    Zgloszenie_Publikacji_AutorForm,
    normalizuj_orcid,
)
from zglos_publikacje.models import Zgloszenie_Publikacji, Zgloszenie_Publikacji_Autor
from zglos_publikacje.pdf_autorzy import (
    MAKS_AUTOROW,
    pozycje_autorow,
    wiersze_autorow,
)

URL_KREATORA = "zglos_publikacje:nowe_zgloszenie"
CURRENT_STEP = "zgloszenie__publikacji_wizard-current_step"
ROK = 2023


@pytest.fixture
def zgloszenie(db):
    return baker.make(
        Zgloszenie_Publikacji,
        tytul_oryginalny="Praca zbiorowa",
        email="zglaszajacy@example.com",
        rok=ROK,
        rodzaj_zglaszanej_publikacji=Zgloszenie_Publikacji.Rodzaje.ARTYKUL,
        strona_www="https://example.com/praca",
    )


def _autor_spoza_bpp(zgloszenie, typ, kolejnosc=0, **kw):
    dane = {"imiona": "Anna", "nazwisko": "Zewnętrzna", **kw}
    return Zgloszenie_Publikacji_Autor.objects.create(
        rekord=zgloszenie,
        typ_odpowiedzialnosci=typ,
        kolejnosc=kolejnosc,
        rok=ROK,
        **dane,
    )


# --- Model --------------------------------------------------------------------


@pytest.mark.django_db
def test_model_autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci, uczelnia):
    zpa = _autor_spoza_bpp(
        zgloszenie,
        typy_odpowiedzialnosci["aut."],
        orcid="0000-0002-1825-0097",
        afiliacja="Instytut Zewnętrzny",
    )

    assert zpa.spoza_bpp
    assert zpa.nazwa_autora() == "Anna Zewnętrzna"
    assert zpa.zapisany_jako == "Anna Zewnętrzna"
    assert zpa.opis_autora_spoza_bpp() == (
        "Anna Zewnętrzna (ORCID 0000-0002-1825-0097; Instytut Zewnętrzny)"
    )
    assert "Anna Zewnętrzna" in str(zpa)
    # Nie jest autorem uczelni — nie dostaje jednostki ani dyscypliny.
    assert not zpa.autor_jest_autorem_uczelni()
    assert zpa.jednostka_dla_redakcji() is None
    assert zpa.dyscyplina_dla_redakcji() is None


@pytest.mark.django_db
def test_model_autor_spoza_bpp_wymaga_nazwiska(zgloszenie, typy_odpowiedzialnosci):
    with pytest.raises(ValidationError) as e:
        _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."], nazwisko="")
    assert "autor" in e.value.message_dict


@pytest.mark.django_db
def test_model_autor_spoza_bpp_bez_dyscypliny(zgloszenie, typy_odpowiedzialnosci):
    with pytest.raises(ValidationError) as e:
        _autor_spoza_bpp(
            zgloszenie,
            typy_odpowiedzialnosci["aut."],
            dyscyplina_naukowa=baker.make("bpp.Dyscyplina_Naukowa"),
        )
    assert "dyscyplina_naukowa" in e.value.message_dict


@pytest.mark.django_db
def test_constraint_autor_albo_nazwisko(zgloszenie, typy_odpowiedzialnosci, jednostka):
    """Baza pilnuje tego samego, co ``clean``: autor z BPP z jednostką albo
    autor spoza BPP z nazwiskiem i bez jednostki."""
    typ = typy_odpowiedzialnosci["aut."]
    for dane in (
        {"nazwisko": ""},
        {"nazwisko": "Zewnętrzna", "jednostka": jednostka},
        {"autor": baker.make(Autor)},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            Zgloszenie_Publikacji_Autor.objects.bulk_create(
                [
                    Zgloszenie_Publikacji_Autor(
                        rekord=zgloszenie, typ_odpowiedzialnosci=typ, rok=ROK, **dane
                    )
                ]
            )


# --- Formularz wiersza ----------------------------------------------------------


def _dane_wiersza(**kw):
    return {"rok": ROK, "autor": "", "jednostka": "", **kw}


@pytest.mark.django_db
def test_formularz_przyjmuje_autora_spoza_bpp(uczelnia):
    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(
            imiona=" Anna ",
            nazwisko=" Zewnętrzna ",
            orcid="https://orcid.org/0000-0002-1825-009x",
            afiliacja="Instytut",
        ),
        uczelnia=uczelnia,
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["nazwisko"] == "Zewnętrzna"
    assert form.cleaned_data["imiona"] == "Anna"
    assert form.cleaned_data["orcid"] == "0000-0002-1825-009X"
    assert form.cleaned_data["jednostka"] is None
    assert form.instance.afiliuje is False


@pytest.mark.django_db
def test_formularz_autor_spoza_bpp_ignoruje_jednostke(uczelnia, jednostka):
    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(nazwisko="Zewnętrzna", jednostka=jednostka.pk),
        uczelnia=uczelnia,
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["jednostka"] is None


@pytest.mark.django_db
def test_formularz_bez_autora_i_nazwiska(uczelnia):
    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(imiona="Anna"), uczelnia=uczelnia
    )

    assert not form.is_valid()
    assert form.errors["autor"] == [
        "Wybierz autora z bazy albo wpisz nazwisko autora spoza BPP."
    ]


@pytest.mark.django_db
def test_formularz_zly_orcid(uczelnia):
    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(nazwisko="Zewnętrzna", orcid="1234"), uczelnia=uczelnia
    )

    assert not form.is_valid()
    assert "orcid" in form.errors


@pytest.mark.django_db
def test_formularz_autor_z_bpp_wygrywa(uczelnia, autor_jan_kowalski, jednostka):
    """Wybrany autor z BPP — opis tekstowy (np. wpisany wcześniej) znika."""
    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(
            autor=autor_jan_kowalski.pk,
            jednostka=jednostka.pk,
            nazwisko="Zewnętrzna",
            orcid="zły",
        ),
        uczelnia=uczelnia,
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["nazwisko"] == ""
    assert form.cleaned_data["orcid"] == ""


@pytest.mark.django_db
def test_formularz_autor_z_bpp_wymaga_jednostki(uczelnia, autor_jan_kowalski):
    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(autor=autor_jan_kowalski.pk), uczelnia=uczelnia
    )

    assert not form.is_valid()
    assert form.has_error("jednostka", code="required")


@pytest.mark.django_db
def test_formularz_obcy_autor_z_bpp_bez_jednostki_dostaje_wskazowke(
    uczelnia, obca_jednostka
):
    """FD#640: autor z BPP spoza uczelni bez jednostki — komunikat podaje,
    jaką jednostkę można mu wybrać (bez zmian po dodaniu autorów spoza BPP)."""
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    obcy = baker.make(Autor, imiona="Olga", nazwisko="Obca")

    form = Zgloszenie_Publikacji_AutorForm(
        data=_dane_wiersza(autor=obcy.pk), uczelnia=uczelnia
    )

    assert not form.is_valid()
    assert "Obca Jednostka" in form.errors["jednostka"][0]


def test_normalizuj_orcid():
    assert normalizuj_orcid(" 0000-0002-1825-0097 ") == "0000-0002-1825-0097"
    assert normalizuj_orcid("orcid.org/0000-0002-1825-009x") == "0000-0002-1825-009X"
    assert normalizuj_orcid("") == ""
    assert normalizuj_orcid("abc") == "abc"


# --- Lista autorów z pliku PDF ----------------------------------------------------


def _osoba(given, family, **kw):
    return {"given": given, "family": family, **kw}


@pytest.mark.django_db
def test_pozycje_autorow_cala_lista_w_kolejnosci(uczelnia, autor_jan_kowalski, tytuly):
    obcy_w_bpp = baker.make(Autor, imiona="Olga", nazwisko="Obca")
    osoby = [
        _osoba(
            "Anna",
            "Pierwsza",
            orcid="https://orcid.org/0000-0002-1825-0097",
            affiliation="Instytut A",
        ),
        _osoba("Jan", "Kowalski"),
        _osoba("Olga", "Obca"),
        _osoba("Jan", "Kowalski"),
        _osoba("Bez Podziału", ""),
        _osoba("", ""),
    ]

    pozycje = pozycje_autorow(osoby, uczelnia)

    assert pozycje == [
        {
            "imiona": "Anna",
            "nazwisko": "Pierwsza",
            "orcid": "0000-0002-1825-0097",
            "afiliacja": "Instytut A",
        },
        {"autor": autor_jan_kowalski.pk},
        # Autor z BPP spoza uczelni — reguły kreatora jak dotąd (FD#640):
        # do zgłoszenia trafia jako wiersz tekstowy.
        {"imiona": "Olga", "nazwisko": "Obca", "orcid": "", "afiliacja": ""},
        # Drugie dopasowanie do tego samego autora — wiersz tekstowy.
        {"imiona": "Jan", "nazwisko": "Kowalski", "orcid": "", "afiliacja": ""},
        # GROBID nie rozdzielił imion i nazwiska — całość jako nazwisko.
        {"imiona": "", "nazwisko": "Bez Podziału", "orcid": "", "afiliacja": ""},
    ]
    assert obcy_w_bpp.pk not in [p.get("autor") for p in pozycje]


@pytest.mark.django_db
def test_pozycje_autorow_bez_uczelni_same_wiersze_tekstowe(autor_jan_kowalski):
    assert pozycje_autorow([_osoba("Jan", "Kowalski")], None) == [
        {"imiona": "Jan", "nazwisko": "Kowalski", "orcid": "", "afiliacja": ""}
    ]


@pytest.mark.django_db
def test_pozycje_autorow_dalej_niz_limit_bez_szukania(uczelnia, autor_jan_kowalski):
    osoby = [_osoba(f"Osoba{n}", "Zewnętrzna") for n in range(MAKS_AUTOROW)]
    osoby.append(_osoba("Jan", "Kowalski"))

    pozycje = pozycje_autorow(osoby, uczelnia)

    assert len(pozycje) == MAKS_AUTOROW + 1
    assert pozycje[-1] == {
        "imiona": "Jan",
        "nazwisko": "Kowalski",
        "orcid": "",
        "afiliacja": "",
    }


@pytest.mark.django_db
def test_wiersze_autorow_dawny_format_w_sesji(autor_jan_kowalski):
    """Sesja sprzed zmiany trzyma same pk autorów — nadal działa."""
    wiersze = wiersze_autorow([autor_jan_kowalski.pk], ROK)
    assert [w["autor"] for w in wiersze] == [autor_jan_kowalski.pk]


# --- Kreator --------------------------------------------------------------------


def _wyslij(client, krok, dane):
    return client.post(reverse(URL_KREATORA), {CURRENT_STEP: krok, **dane})


def _do_kroku_autorow(client):
    client.get(reverse(URL_KREATORA))
    _wyslij(client, "0", {"0-rodzaj": "ARTYKUL"})
    _wyslij(client, "1", {"1-forma_dostepu": "OTWARTY"})
    return _wyslij(
        client,
        "2",
        {
            "2-tytul_oryginalny": "Tytuł",
            "2-rok": str(ROK),
            "2-email": "test@test.pl",
            "2-strona_www": "https://example.com/",
        },
    )


@pytest.mark.django_db
def test_kreator_reczny_autor_spoza_bpp_przeplatany(
    client, uczelnia, autor_jan_kowalski, jednostka, typy_odpowiedzialnosci, settings
):
    """Zgłaszający bez PDF dopisuje autora spoza BPP między autorów z BPP;
    kolejność listy zostaje zachowana."""
    settings.ZGLOS_CAPTCHA_ENABLED = False
    res = _do_kroku_autorow(client)
    assert res.context["wizard"]["steps"].current == "3"
    html = res.content.decode()
    assert "Dodaj autora spoza bazy BPP" in html
    assert "(osoba, której jeszcze nie ma w BPP)" in html
    assert "Dodaj autora z bazy BPP" in html
    assert 'name="3-0-nazwisko"' in html
    assert 'name="3-0-rodzaj"' in html

    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "3",
            "3-INITIAL_FORMS": "0",
            "3-0-imiona": "Anna",
            "3-0-nazwisko": "Zewnętrzna",
            "3-0-orcid": "0000-0002-1825-0097",
            "3-0-afiliacja": "Instytut Zewnętrzny",
            "3-0-rok": str(ROK),
            "3-1-autor": str(autor_jan_kowalski.pk),
            "3-1-jednostka": str(jednostka.pk),
            "3-1-rok": str(ROK),
            # Pusty wiersz — pomijany jak dotąd.
            "3-2-rok": str(ROK),
        },
    )
    if res.context and res.context["wizard"]["steps"].current == "4":
        _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    autorzy = list(zgloszenie.zgloszenie_publikacji_autor_set.all())
    assert [(a.autor, a.nazwa_autora()) for a in autorzy] == [
        (None, "Anna Zewnętrzna"),
        (autor_jan_kowalski, str(autor_jan_kowalski)),
    ]
    assert autorzy[0].orcid == "0000-0002-1825-0097"
    assert autorzy[0].afiliacja == "Instytut Zewnętrzny"
    assert autorzy[0].jednostka is None
    # Autor spoza BPP nie zmienia niczego w bazie autorów.
    assert not Autor.objects.filter(nazwisko="Zewnętrzna").exists()


@pytest.mark.django_db
def test_kreator_rodzaj_wiersza_decyduje_o_polach(
    client, uczelnia, autor_jan_kowalski, jednostka, typy_odpowiedzialnosci, settings
):
    """Rodzaj wiersza wybiera zgłaszający; pola drugiego rodzaju są pomijane
    (np. autor wybrany w wyszukiwarce, a potem przełączony na „spoza bazy”)."""
    settings.ZGLOS_CAPTCHA_ENABLED = False
    _do_kroku_autorow(client)
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "2",
            "3-INITIAL_FORMS": "0",
            "3-0-rodzaj": "bpp",
            "3-0-autor": str(autor_jan_kowalski.pk),
            "3-0-jednostka": str(jednostka.pk),
            "3-0-nazwisko": "Pominięte",
            "3-0-rok": str(ROK),
            "3-1-rodzaj": "spoza",
            "3-1-autor": str(autor_jan_kowalski.pk),
            "3-1-jednostka": str(jednostka.pk),
            "3-1-imiona": "Anna",
            "3-1-nazwisko": "Zewnętrzna",
            "3-1-rok": str(ROK),
        },
    )
    if res.context and res.context["wizard"]["steps"].current == "4":
        _wyslij(client, "4", {"4-opl_pub_cost_free": "true"})

    zgloszenie = Zgloszenie_Publikacji.objects.get()
    autorzy = list(zgloszenie.zgloszenie_publikacji_autor_set.all())
    assert [(a.autor, a.nazwisko) for a in autorzy] == [
        (autor_jan_kowalski, ""),
        (None, "Zewnętrzna"),
    ]
    assert autorzy[1].jednostka is None


@pytest.mark.django_db
def test_kreator_wiersz_z_bazy_bez_autora_pokazuje_blad(
    client, uczelnia, autor_jan_kowalski, jednostka, typy_odpowiedzialnosci, settings
):
    settings.ZGLOS_CAPTCHA_ENABLED = False
    _do_kroku_autorow(client)
    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "2",
            "3-INITIAL_FORMS": "0",
            "3-0-rodzaj": "bpp",
            "3-0-autor": str(autor_jan_kowalski.pk),
            "3-0-jednostka": str(jednostka.pk),
            "3-0-rok": str(ROK),
            "3-1-rodzaj": "bpp",
            "3-1-nazwisko": "Wpisane",
            "3-1-rok": str(ROK),
        },
    )
    assert res.context["wizard"]["steps"].current == "3"
    form = res.context["wizard"]["form"].forms[1]
    assert form.errors == {"autor": ["Wybierz autora z bazy."]}


@pytest.mark.django_db
def test_kreator_wiersz_bez_nazwiska_pokazuje_blad(
    client, uczelnia, typy_odpowiedzialnosci, settings
):
    settings.ZGLOS_CAPTCHA_ENABLED = False
    _do_kroku_autorow(client)

    res = _wyslij(
        client,
        "3",
        {
            "3-TOTAL_FORMS": "1",
            "3-INITIAL_FORMS": "0",
            "3-0-imiona": "Anna",
            "3-0-rok": str(ROK),
        },
    )

    assert res.context["wizard"]["steps"].current == "3"
    assert "wpisz nazwisko autora spoza BPP" in res.content.decode()
    assert not Zgloszenie_Publikacji.objects.exists()


@pytest.mark.django_db
def test_poprawka_zgloszenia_pokazuje_autora_spoza_bpp(
    client, zgloszenie, typy_odpowiedzialnosci, uczelnia, settings
):
    """Zwrócone zgłoszenie: krok „Autorzy” pokazuje zapisanego autora spoza
    BPP z jego danymi (do poprawy albo usunięcia)."""
    import uuid

    settings.ZGLOS_CAPTCHA_ENABLED = False
    zgloszenie.kod_do_edycji = uuid.uuid4()
    zgloszenie.status = Zgloszenie_Publikacji.Statusy.WYMAGA_ZMIAN
    zgloszenie.save()
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    url = reverse(
        "zglos_publikacje:edycja_zgloszenia",
        kwargs={"kod_do_edycji": zgloszenie.kod_do_edycji},
    )
    client.get(url)
    client.post(url, {CURRENT_STEP: "0", "0-rodzaj": "ARTYKUL"})
    client.post(url, {CURRENT_STEP: "1", "1-forma_dostepu": "OTWARTY"})
    res = client.post(
        url,
        {
            CURRENT_STEP: "2",
            "2-tytul_oryginalny": "Praca zbiorowa",
            "2-rok": str(ROK),
            "2-email": "zglaszajacy@example.com",
            "2-strona_www": "https://example.com/praca",
        },
    )

    assert res.context["wizard"]["steps"].current == "3"
    assert 'value="Zewnętrzna"' in res.content.decode()


# --- Moduł redagowania -----------------------------------------------------------


@pytest.mark.django_db
def test_admin_pokazuje_autora_spoza_bpp(
    admin_client, zgloszenie, typy_odpowiedzialnosci
):
    _autor_spoza_bpp(
        zgloszenie, typy_odpowiedzialnosci["aut."], orcid="0000-0002-1825-0097"
    )

    res = admin_client.get(
        reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_change",
            args=[zgloszenie.pk],
        )
    )

    assert res.status_code == 200
    html = res.content.decode()
    assert "👤" in html
    assert "Anna Zewnętrzna (ORCID 0000-0002-1825-0097)" in html


@pytest.mark.django_db
def test_admin_lista_zgloszen_z_autorem_spoza_bpp(
    admin_client, zgloszenie, typy_odpowiedzialnosci
):
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = admin_client.get(
        reverse("admin:zglos_publikacje_zgloszenie_publikacji_changelist")
    )

    assert res.status_code == 200
    assert "Praca zbiorowa" in res.content.decode()


@pytest.mark.django_db
def test_dodaj_rekord_ze_zgloszenia_pomija_autora_spoza_bpp(
    zgloszenie,
    typy_odpowiedzialnosci,
    autor_jan_kowalski,
    jednostka,
    uczelnia,
    admin_user,
):
    """„Dodaj wyd. ciągłe/zwarte” ze zgłoszenia: autor spoza BPP nie trafia
    do wiersza rekordu (nie ma go w bazie) — redaktor dostaje komunikat."""
    typ = typy_odpowiedzialnosci["aut."]
    _autor_spoza_bpp(zgloszenie, typ, kolejnosc=0)
    zgloszenie.zgloszenie_publikacji_autor_set.create(
        autor=autor_jan_kowalski,
        jednostka=jednostka,
        typ_odpowiedzialnosci=typ,
        kolejnosc=1,
        rok=ROK,
    )

    class baseModel_AutorInline:
        pass

    class Baza:
        def get_formset_kwargs(self, request, obj, inline, prefix):
            return {"prefix": prefix}

    class Admin(UzupelniajWstepneDanePoNumerzeZgloszeniaMixin, Baza):
        pass

    req = RequestFactory().get("/", {NUMER_ZGLOSZENIA_PARAM: zgloszenie.pk})
    req.user = admin_user
    with patch("bpp.admin.zglos_publikacje_helpers.messages") as messages:
        ret = Admin().get_formset_kwargs(
            request=req,
            obj=Mock(pk=None),
            inline=baseModel_AutorInline(),
            prefix="autorzy_set",
        )

    assert [w["autor"] for w in ret["initial"]] == [autor_jan_kowalski.pk]
    assert KorzystaZNumeruZgloszeniaInlineMixin().get_extra(req) == 1
    komunikat = messages.warning.call_args.args[1]
    assert "1. Anna Zewnętrzna" in komunikat


@pytest.mark.django_db
def test_importer_prefill_z_autorem_spoza_bpp(
    zgloszenie, typy_odpowiedzialnosci, admin_user
):
    """Importer publikacji: zgłoszenie z autorem spoza BPP nie wywraca
    podpowiadania dyscyplin ze zgłoszenia."""
    from importer_publikacji.models import ImportedAuthor, ImportSession
    from importer_publikacji.views import _prefill_dyscypliny_z_zgloszen

    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    sesja = ImportSession.objects.create(
        created_by=admin_user,
        provider_name="CrossRef",
        identifier="10.1234/x",
        raw_data={},
        normalized_data={"title": "Praca zbiorowa", "year": ROK, "authors": []},
        zgloszenie=zgloszenie,
    )
    imported = ImportedAuthor.objects.create(
        session=sesja,
        order=0,
        family_name="Zewnętrzna",
        given_name="Anna",
        matched_autor=baker.make(Autor),
        match_status=ImportedAuthor.MatchStatus.AUTO_EXACT,
    )

    _prefill_dyscypliny_z_zgloszen(sesja)

    imported.refresh_from_db()
    assert imported.matched_dyscyplina is None


@pytest.mark.django_db
def test_raport_fd640_pomija_autorow_spoza_bpp(zgloszenie, typy_odpowiedzialnosci):
    from zglos_publikacje.fd640 import znajdz_jednostki_bez_dyscyplin

    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    assert znajdz_jednostki_bez_dyscyplin() == []


@pytest.mark.django_db
def test_autor_spoza_bpp_nie_wplywa_na_powiazania_autorow(
    zgloszenie, typy_odpowiedzialnosci
):
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    assert not Autor_Jednostka.objects.exists()


# --- Wymagany autor uczelni w kreatorze ------------------------------------------


def _wyslij_autorow(client, wiersze):
    dane = {"3-TOTAL_FORMS": str(len(wiersze)), "3-INITIAL_FORMS": "0"}
    for nr, wiersz in enumerate(wiersze):
        dane[f"3-{nr}-rok"] = str(ROK)
        for pole, wartosc in wiersz.items():
            dane[f"3-{nr}-{pole}"] = str(wartosc)
    return _wyslij(client, "3", dane)


@pytest.mark.django_db
@pytest.mark.parametrize("wariant", ["sami_spoza_bpp", "obcy_z_bpp", "usuniety"])
def test_kreator_wymaga_autora_uczelni(
    client,
    uczelnia,
    obca_jednostka,
    autor_jan_kowalski,
    jednostka,
    typy_odpowiedzialnosci,
    settings,
    wariant,
):
    """Bez żadnego autora uczelni wybranego z bazy zgłoszenia nie da się
    wysłać — także gdy jedynego autora uczelni oznaczono do usunięcia."""
    settings.ZGLOS_CAPTCHA_ENABLED = False
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    obcy = baker.make(Autor, imiona="Olga", nazwisko="Obca")
    spoza = {"imiona": "Anna", "nazwisko": "Zewnętrzna"}
    wiersze = {
        "sami_spoza_bpp": [spoza],
        "obcy_z_bpp": [spoza, {"autor": obcy.pk, "jednostka": obca_jednostka.pk}],
        "usuniety": [
            spoza,
            {
                "autor": autor_jan_kowalski.pk,
                "jednostka": jednostka.pk,
                "DELETE": "on",
            },
        ],
    }[wariant]
    _do_kroku_autorow(client)

    res = _wyslij_autorow(client, wiersze)

    assert res.context["wizard"]["steps"].current == "3"
    html = res.content.decode()
    assert 'id="bledy-autorow"' in html
    assert "co najmniej jednego autora z uczelni" in html
    assert not Zgloszenie_Publikacji.objects.exists()


@pytest.mark.django_db
def test_poprawka_zgloszenia_wymaga_autora_uczelni(
    client, zgloszenie, typy_odpowiedzialnosci, uczelnia, settings
):
    """Poprawka zwróconego zgłoszenia (link z e-maila) to ten sam kreator —
    reguła obowiązuje i tam."""
    import uuid

    settings.ZGLOS_CAPTCHA_ENABLED = False
    zgloszenie.kod_do_edycji = uuid.uuid4()
    zgloszenie.status = Zgloszenie_Publikacji.Statusy.WYMAGA_ZMIAN
    zgloszenie.save()
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    url = reverse(
        "zglos_publikacje:edycja_zgloszenia",
        kwargs={"kod_do_edycji": zgloszenie.kod_do_edycji},
    )
    client.get(url)
    client.post(url, {CURRENT_STEP: "0", "0-rodzaj": "ARTYKUL"})
    client.post(url, {CURRENT_STEP: "1", "1-forma_dostepu": "OTWARTY"})
    client.post(
        url,
        {
            CURRENT_STEP: "2",
            "2-tytul_oryginalny": "Praca zbiorowa",
            "2-rok": str(ROK),
            "2-email": "zglaszajacy@example.com",
            "2-strona_www": "https://example.com/praca",
        },
    )

    res = client.post(
        url,
        {
            CURRENT_STEP: "3",
            "3-TOTAL_FORMS": "1",
            "3-INITIAL_FORMS": "1",
            "3-0-id": str(zpa.pk),
            "3-0-rekord": str(zgloszenie.pk),
            "3-0-imiona": "Anna",
            "3-0-nazwisko": "Zewnętrzna",
            "3-0-rok": str(ROK),
        },
    )

    assert res.context["wizard"]["steps"].current == "3"
    assert "co najmniej jednego autora z uczelni" in res.content.decode()
    zgloszenie.refresh_from_db()
    assert zgloszenie.status == Zgloszenie_Publikacji.Statusy.WYMAGA_ZMIAN


# --- Dopasowanie autorów spoza BPP przez redakcję --------------------------------


def _url_dopasowania(zgloszenie):
    return reverse(
        "admin:zglos_publikacje_zgloszenie_publikacji_dopasuj_autorow",
        args=[zgloszenie.pk],
    )


@pytest.mark.django_db
def test_strona_zgloszenia_ma_przycisk_dopasowania(
    admin_client, zgloszenie, typy_odpowiedzialnosci
):
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    res = admin_client.get(
        reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_change",
            args=[zgloszenie.pk],
        )
    )
    assert "Dopasuj autorów spoza BPP (1)" in res.content.decode()


@pytest.mark.django_db
def test_dopasowanie_podpowiada_kandydatow(
    admin_client, zgloszenie, typy_odpowiedzialnosci, tytuly
):
    kandydat = baker.make(Autor, imiona="Anna", nazwisko="Zewnętrzna")
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = admin_client.get(_url_dopasowania(zgloszenie))

    assert res.status_code == 200
    html = res.content.decode()
    assert "1. 👤 Anna Zewnętrzna" in html
    assert f'value="{kandydat.pk}"' in html
    # Podpowiedź niczego sama nie wiąże.
    assert Zgloszenie_Publikacji_Autor.objects.get().autor is None


@pytest.mark.django_db
def test_dopasowanie_zapisuje_autora_z_historia(
    admin_client,
    admin_user,
    zgloszenie,
    typy_odpowiedzialnosci,
    autor_jan_kowalski,
    jednostka,
    tytuly,
):
    from reversion.models import Version

    kandydat = baker.make(Autor, imiona="Anna", nazwisko="Zewnętrzna")
    zpa = _autor_spoza_bpp(
        zgloszenie, typy_odpowiedzialnosci["aut."], orcid="0000-0002-1825-0097"
    )
    drugi = _autor_spoza_bpp(
        zgloszenie, typy_odpowiedzialnosci["aut."], kolejnosc=1, nazwisko="Inna"
    )

    res = admin_client.post(
        _url_dopasowania(zgloszenie),
        {
            "dopasuj-TOTAL_FORMS": "2",
            "dopasuj-INITIAL_FORMS": "2",
            "dopasuj-0-wiersz": str(zpa.pk),
            "dopasuj-0-kandydat": str(kandydat.pk),
            "dopasuj-0-jednostka": str(jednostka.pk),
            # Drugi wiersz bez wyboru — zostaje autorem spoza BPP.
            "dopasuj-1-wiersz": str(drugi.pk),
        },
    )

    assert res.status_code == 302
    zpa.refresh_from_db()
    drugi.refresh_from_db()
    assert zpa.autor == kandydat
    assert zpa.jednostka == jednostka
    assert zpa.afiliuje is True
    # Ślad, jak osobę zgłoszono.
    assert zpa.nazwisko == "Zewnętrzna"
    assert zpa.orcid == "0000-0002-1825-0097"
    assert drugi.autor is None
    komentarze = list(
        Version.objects.get_for_object(zgloszenie).values_list(
            "revision__comment", flat=True
        )
    )
    assert any("Redakcja dopasowała autorów spoza BPP" in k for k in komentarze)

    # Strona zgłoszenia pokazuje ślad dopasowania.
    html = admin_client.get(
        reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_change",
            args=[zgloszenie.pk],
        )
    ).content.decode()
    assert "dopasowany przez redakcję" in html
    assert "Dopasuj autorów spoza BPP (1)" in html


@pytest.mark.django_db
def test_dopasowany_autor_trafia_do_dodaj_rekord(
    admin_client, admin_user, zgloszenie, typy_odpowiedzialnosci, jednostka, uczelnia
):
    autor = baker.make(Autor, imiona="Anna", nazwisko="Zewnętrzna")
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    admin_client.post(
        _url_dopasowania(zgloszenie),
        {
            "dopasuj-TOTAL_FORMS": "1",
            "dopasuj-INITIAL_FORMS": "1",
            "dopasuj-0-wiersz": str(zpa.pk),
            "dopasuj-0-autor": str(autor.pk),
            "dopasuj-0-jednostka": str(jednostka.pk),
        },
    )

    req = RequestFactory().get("/", {NUMER_ZGLOSZENIA_PARAM: zgloszenie.pk})
    req.user = admin_user
    assert KorzystaZNumeruZgloszeniaInlineMixin().get_extra(req) == 1


@pytest.mark.django_db
def test_dopasowanie_bez_jednostki_bierze_obca(
    admin_client, zgloszenie, typy_odpowiedzialnosci, uczelnia, obca_jednostka
):
    """Autor bez aktualnej jednostki — obca jednostka uczelni, bez afiliacji."""
    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    autor = baker.make(Autor, imiona="Anna", nazwisko="Zewnętrzna")
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    admin_client.post(
        _url_dopasowania(zgloszenie),
        {
            "dopasuj-TOTAL_FORMS": "1",
            "dopasuj-INITIAL_FORMS": "1",
            "dopasuj-0-wiersz": str(zpa.pk),
            "dopasuj-0-autor": str(autor.pk),
        },
    )

    zpa.refresh_from_db()
    assert zpa.autor == autor
    assert zpa.jednostka == obca_jednostka
    assert zpa.afiliuje is False


@pytest.mark.django_db
def test_dopasowanie_nie_dotyka_wierszy_innych_zgloszen(
    admin_client, zgloszenie, typy_odpowiedzialnosci, jednostka
):
    inne = baker.make(
        Zgloszenie_Publikacji,
        tytul_oryginalny="Inne",
        email="x@example.com",
        rok=ROK,
        rodzaj_zglaszanej_publikacji=Zgloszenie_Publikacji.Rodzaje.ARTYKUL,
    )
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    obcy_wiersz = _autor_spoza_bpp(inne, typy_odpowiedzialnosci["aut."])

    admin_client.post(
        _url_dopasowania(zgloszenie),
        {
            "dopasuj-TOTAL_FORMS": "1",
            "dopasuj-INITIAL_FORMS": "1",
            "dopasuj-0-wiersz": str(obcy_wiersz.pk),
            "dopasuj-0-autor": str(baker.make(Autor).pk),
            "dopasuj-0-jednostka": str(jednostka.pk),
        },
    )

    obcy_wiersz.refresh_from_db()
    assert obcy_wiersz.autor is None


@pytest.mark.django_db
def test_dopasowanie_wymaga_uprawnienia_change(
    client, zgloszenie, typy_odpowiedzialnosci, django_user_model
):
    from django.contrib.auth.models import Permission

    user = django_user_model.objects.create_user(
        "redaktor", password="has" + "lo-testowe", is_staff=True
    )
    user.user_permissions.add(
        Permission.objects.get(codename="view_zgloszenie_publikacji")
    )
    client.force_login(user)
    _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = client.get(_url_dopasowania(zgloszenie))

    assert res.status_code == 403


@pytest.mark.django_db
def test_klikniecie_autora_spoza_bpp_prowadzi_do_jego_wiersza(
    admin_client, zgloszenie, typy_odpowiedzialnosci
):
    """Autor spoza BPP na stronie zgłoszenia to link do dopasowania tego
    jednego wiersza: dodanie jako nowego autora albo wskazanie istniejącego."""
    zpa = _autor_spoza_bpp(
        zgloszenie, typy_odpowiedzialnosci["aut."], orcid="0000-0002-1825-0097"
    )
    _autor_spoza_bpp(
        zgloszenie, typy_odpowiedzialnosci["aut."], kolejnosc=1, nazwisko="Inna"
    )
    html = admin_client.get(
        reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_change",
            args=[zgloszenie.pk],
        )
    ).content.decode()
    url = f"{_url_dopasowania(zgloszenie)}?wiersz={zpa.pk}"
    assert f'href="{url}"' in html

    res = admin_client.get(url)
    html = res.content.decode()
    assert res.status_code == 200
    assert "Anna Zewnętrzna" in html
    assert "Anna Inna" not in html
    # Formularz nowego autora (popup) z danymi z wiersza zgłoszenia.
    assert "➕ Dodaj jako nowego autora" in html
    assert (
        reverse("admin:bpp_autor_add")
        + "?_popup=1&amp;imiona=Anna&amp;nazwisko=Zewn%C4%99trzna"
        + "&amp;orcid=0000-0002-1825-0097"
    ) in html
    assert 'data-pole="id_dopasuj-0-autor"' in html


@pytest.mark.django_db
def test_formularz_nowego_autora_wypelniony_z_wiersza(admin_client):
    res = admin_client.get(
        reverse("admin:bpp_autor_add"),
        {
            "_popup": "1",
            "imiona": "Anna",
            "nazwisko": "Zewnętrzna",
            "orcid": "0000-0002-1825-0097",
        },
    )
    assert res.status_code == 200
    form = res.context["adminform"].form
    assert form.initial["imiona"] == "Anna"
    assert form.initial["nazwisko"] == "Zewnętrzna"
    assert form.initial["orcid"] == "0000-0002-1825-0097"


@pytest.mark.django_db
def test_dopasowanie_jednego_wiersza_nowym_autorem(
    admin_client, zgloszenie, typy_odpowiedzialnosci, jednostka
):
    """Po zapisie nowego autora w popupie strona od razu wysyła dopasowanie
    jednego wiersza (``?wiersz=``) — pozostałe wiersze nie są ruszane."""
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])
    drugi = _autor_spoza_bpp(
        zgloszenie, typy_odpowiedzialnosci["aut."], kolejnosc=1, nazwisko="Inna"
    )
    nowy = baker.make(Autor, imiona="Anna", nazwisko="Zewnętrzna")

    res = admin_client.post(
        f"{_url_dopasowania(zgloszenie)}?wiersz={zpa.pk}",
        {
            "dopasuj-TOTAL_FORMS": "1",
            "dopasuj-INITIAL_FORMS": "1",
            "dopasuj-0-wiersz": str(zpa.pk),
            "dopasuj-0-autor": str(nowy.pk),
            "dopasuj-0-jednostka": str(jednostka.pk),
        },
    )

    assert res.status_code == 302
    zpa.refresh_from_db()
    drugi.refresh_from_db()
    assert zpa.autor == nowy
    assert zpa.jednostka == jednostka
    assert drugi.autor is None


@pytest.mark.django_db
def test_dopasowanie_nieprawidlowy_wiersz_404(admin_client, zgloszenie):
    res = admin_client.get(f"{_url_dopasowania(zgloszenie)}?wiersz=abc")
    assert res.status_code == 404


# --- Dopasowanie a dyscyplina autora na rok zgłoszenia ---------------------------


@pytest.fixture
def autor_uczelni_do_dopasowania(jednostka):
    autor = baker.make(Autor, imiona="Roch", nazwisko="Billewicz")
    Autor_Jednostka.objects.create(autor=autor, jednostka=jednostka)
    return autor


def _dopasuj_wiersz(admin_client, zgloszenie, zpa, autor, **kw):
    dane = {
        "dopasuj-TOTAL_FORMS": "1",
        "dopasuj-INITIAL_FORMS": "1",
        "dopasuj-0-wiersz": str(zpa.pk),
        "dopasuj-0-autor": str(autor.pk),
        "dopasuj-0-jednostka": "",
    }
    dane.update({f"dopasuj-0-{k}": v for k, v in kw.items()})
    return admin_client.post(f"{_url_dopasowania(zgloszenie)}?wiersz={zpa.pk}", dane)


@pytest.mark.django_db
def test_dopasowanie_autora_z_jedna_dyscyplina_ustawia_ja(
    admin_client,
    zgloszenie,
    typy_odpowiedzialnosci,
    uczelnia,
    autor_uczelni_do_dopasowania,
    dyscyplina1,
):
    """Autor z jedną dyscypliną na rok zgłoszenia — dawniej 500
    (ValidationError z modelu), teraz dyscyplina ustawia się sama."""
    from bpp.models import Autor_Dyscyplina

    Autor_Dyscyplina.objects.create(
        autor=autor_uczelni_do_dopasowania, rok=ROK, dyscyplina_naukowa=dyscyplina1
    )
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = _dopasuj_wiersz(admin_client, zgloszenie, zpa, autor_uczelni_do_dopasowania)

    assert res.status_code == 302
    zpa.refresh_from_db()
    assert zpa.autor == autor_uczelni_do_dopasowania
    assert zpa.dyscyplina_naukowa == dyscyplina1


@pytest.mark.django_db
def test_dopasowanie_autora_z_dwiema_dyscyplinami_wymaga_wyboru(
    admin_client,
    zgloszenie,
    typy_odpowiedzialnosci,
    uczelnia,
    autor_uczelni_do_dopasowania,
    dyscyplina1,
    dyscyplina2,
    dyscyplina3,
):
    from bpp.models import Autor_Dyscyplina

    Autor_Dyscyplina.objects.create(
        autor=autor_uczelni_do_dopasowania,
        rok=ROK,
        dyscyplina_naukowa=dyscyplina1,
        subdyscyplina_naukowa=dyscyplina2,
    )
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = _dopasuj_wiersz(admin_client, zgloszenie, zpa, autor_uczelni_do_dopasowania)

    assert res.status_code == 200
    html = res.content.decode()
    assert "wybierz jedną" in html
    zpa.refresh_from_db()
    assert zpa.autor is None
    # Lista dyscyplin zawężona do dyscyplin autora w roku zgłoszenia.
    pole = res.context["formset"].forms[0].fields["dyscyplina_naukowa"]
    assert set(pole.queryset) == {dyscyplina1, dyscyplina2}

    # Dyscyplina spoza przypisania autora — błąd formularza, nie 500.
    res = _dopasuj_wiersz(
        admin_client,
        zgloszenie,
        zpa,
        autor_uczelni_do_dopasowania,
        dyscyplina_naukowa=str(dyscyplina3.pk),
    )
    assert res.status_code == 200
    zpa.refresh_from_db()
    assert zpa.autor is None

    res = _dopasuj_wiersz(
        admin_client,
        zgloszenie,
        zpa,
        autor_uczelni_do_dopasowania,
        dyscyplina_naukowa=str(dyscyplina2.pk),
    )
    assert res.status_code == 302
    zpa.refresh_from_db()
    assert zpa.autor == autor_uczelni_do_dopasowania
    assert zpa.dyscyplina_naukowa == dyscyplina2


@pytest.mark.django_db
def test_dopasowanie_autora_bez_dyscyplin_zapisuje_bez_dyscypliny(
    admin_client,
    zgloszenie,
    typy_odpowiedzialnosci,
    uczelnia,
    autor_uczelni_do_dopasowania,
):
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = _dopasuj_wiersz(admin_client, zgloszenie, zpa, autor_uczelni_do_dopasowania)

    assert res.status_code == 302
    zpa.refresh_from_db()
    assert zpa.autor == autor_uczelni_do_dopasowania
    assert zpa.dyscyplina_naukowa is None


@pytest.mark.django_db
def test_dopasowanie_obcego_autora_z_dyscyplina_bez_dyscypliny(
    admin_client,
    zgloszenie,
    typy_odpowiedzialnosci,
    uczelnia,
    obca_jednostka,
    dyscyplina1,
):
    """Autor spoza uczelni z przypisaniem na rok — bez dyscypliny (FD#640);
    wskazanie mu dyscypliny to błąd formularza, nie 500."""
    from bpp.models import Autor_Dyscyplina

    uczelnia.obca_jednostka = obca_jednostka
    uczelnia.save()
    autor = baker.make(Autor, imiona="Oktay", nazwisko="Yilmaz")
    Autor_Jednostka.objects.create(autor=autor, jednostka=obca_jednostka)
    Autor_Dyscyplina.objects.create(
        autor=autor, rok=ROK, dyscyplina_naukowa=dyscyplina1
    )
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    res = _dopasuj_wiersz(
        admin_client, zgloszenie, zpa, autor, dyscyplina_naukowa=str(dyscyplina1.pk)
    )
    assert res.status_code == 200
    assert "nie podaje się dyscypliny" in res.content.decode()

    res = _dopasuj_wiersz(admin_client, zgloszenie, zpa, autor)
    assert res.status_code == 302
    zpa.refresh_from_db()
    assert zpa.autor == autor
    assert zpa.dyscyplina_naukowa is None


@pytest.mark.django_db
def test_dopasowanie_blad_walidacji_przy_zapisie_to_komunikat(
    admin_client, zgloszenie, typy_odpowiedzialnosci, uczelnia, jednostka
):
    """Błąd walidacji modelu przy samym zapisie (np. dane zmienione
    w międzyczasie) — komunikat na stronie, bez zmian w bazie, nie 500."""
    from zglos_publikacje.admin.zgloszenie_publikacji import (
        Zgloszenie_PublikacjiAdmin,
    )

    autor = baker.make(Autor, imiona="Anna", nazwisko="Zewnętrzna")
    zpa = _autor_spoza_bpp(zgloszenie, typy_odpowiedzialnosci["aut."])

    with patch.object(
        Zgloszenie_PublikacjiAdmin,
        "_zapisz_dopasowanie",
        side_effect=ValidationError({"dyscyplina_naukowa": "Coś się zmieniło."}),
    ):
        res = _dopasuj_wiersz(
            admin_client, zgloszenie, zpa, autor, jednostka=str(jednostka.pk)
        )

    assert res.status_code == 200
    assert "Nie zapisano dopasowania: Coś się zmieniło." in res.content.decode()
    zpa.refresh_from_db()
    assert zpa.autor is None
