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
    assert "Dodaj autora spoza BPP" in html
    assert 'name="3-0-nazwisko"' in html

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
    zgloszenie, typy_odpowiedzialnosci, autor_jan_kowalski, jednostka, uczelnia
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
