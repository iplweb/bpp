"""Constrainty z kluczem do rodzica w inline'ach (Django 6.1): poprawna zmiana
w jednym zapisie przechodzi, prawdziwy duplikat to błąd formularza, nie 500."""

import pytest
from django.contrib import admin
from django.contrib.contenttypes.models import ContentType
from model_bakery import baker
from siteblog.models import Article, ArticleTranslation
from taggit.models import Tag, TaggedItem

from bpp.models import Autor, BppUser, PBNTokenUzytkownika, Projekt, Projekt_Autor
from bpp.models.identyfikator_autora import (
    Identyfikator_Autora,
    Typ_Identyfikatora_Autora,
)

KIEROWNIK = Projekt_Autor.ROLA_KIEROWNIK
WYKONAWCA = next(
    r for r, _ in Projekt_Autor._meta.get_field("rola").choices if r != KIEROWNIK
)


def _wyslij(rf, admin_user, rodzic, model, wiersze):
    """Formset inline'a ``model`` z adminu ``rodzic``. ``wiersze``: krotki
    (obiekt albo ``None``, dane pól albo ``None`` = usuń)."""
    request = rf.get("/")
    request.user = admin_user
    model_admin = admin.site._registry[type(rodzic)]
    inline = next(
        i for i in model_admin.get_inline_instances(request, rodzic) if i.model is model
    )
    klasa = inline.get_formset(request, rodzic)
    prefiks = klasa.get_default_prefix()
    dane = {
        f"{prefiks}-TOTAL_FORMS": len(wiersze),
        f"{prefiks}-INITIAL_FORMS": sum(1 for o, _ in wiersze if o is not None),
    }
    for nr, (obiekt, pola) in enumerate(wiersze):
        dane[f"{prefiks}-{nr}-{klasa.fk.name}"] = rodzic.pk
        if obiekt is not None:
            dane[f"{prefiks}-{nr}-{model._meta.pk.name}"] = obiekt.pk
        if pola is None:
            dane[f"{prefiks}-{nr}-DELETE"] = "on"
            pola = {}
            for f in klasa.form.base_fields:
                if hasattr(obiekt, f):
                    pola[f] = model._meta.get_field(f).value_from_object(obiekt)
        for nazwa, wartosc in pola.items():
            dane[f"{prefiks}-{nr}-{nazwa}"] = wartosc
    # Kolejność jak w ``wiersze`` nie zależy od ``Meta.ordering``:
    # ``BaseModelFormSet`` bierze obiekt po kluczu z danych.
    return klasa(dane, instance=rodzic, queryset=inline.get_queryset(request))


def _zapisz(formset):
    assert formset.is_valid(), (formset.errors, formset.non_form_errors())
    formset.save()


def _bledy(formset):
    assert not formset.is_valid()
    return " ".join(
        [*formset.non_form_errors()]
        + [str(b) for e in formset.errors for lista in e.values() for b in lista]
    )


# --- identyfikatory autora ---------------------------------------------------


@pytest.fixture
def typy(db):
    return [
        baker.make(Typ_Identyfikatora_Autora, nazwa=f"Serwis {i}", klucz_systemowy=None)
        for i in "ABC"
    ]


@pytest.fixture
def autor_a(db):
    return baker.make(Autor)


def _identyfikator(autor, typ, wartosc):
    return Identyfikator_Autora.objects.create(autor=autor, typ=typ, wartosc=wartosc)


def _stan(autor):
    return set(
        Identyfikator_Autora.objects.filter(autor=autor).values_list(
            "typ__nazwa", "wartosc"
        )
    )


def test_identyfikator_usun_i_dodaj_ten_sam_typ(rf, admin_user, autor_a, typy):
    stary = _identyfikator(autor_a, typy[0], "stary1")
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            autor_a,
            Identyfikator_Autora,
            [(stary, None), (None, {"typ": typy[0].pk, "wartosc": "nowy1"})],
        )
    )
    assert _stan(autor_a) == {("Serwis A", "nowy1")}


def test_identyfikator_zmiana_typu_na_usuwany_nizej(rf, admin_user, autor_a, typy):
    """Wiersz zmieniony stoi przed usuwanym — usuwanie musi pójść pierwsze."""
    pierwszy = _identyfikator(autor_a, typy[0], "aaa1")
    drugi = _identyfikator(autor_a, typy[1], "bbb1")
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            autor_a,
            Identyfikator_Autora,
            [(pierwszy, {"typ": typy[1].pk, "wartosc": "aaa1"}), (drugi, None)],
        )
    )
    assert _stan(autor_a) == {("Serwis B", "aaa1")}


def test_identyfikator_przesuniecie_lancuchem(rf, admin_user, autor_a, typy):
    """A→B, B→C: pierwszy wiersz musi poczekać na drugi."""
    pierwszy = _identyfikator(autor_a, typy[0], "aaa1")
    drugi = _identyfikator(autor_a, typy[1], "bbb1")
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            autor_a,
            Identyfikator_Autora,
            [
                (pierwszy, {"typ": typy[1].pk, "wartosc": "aaa1"}),
                (drugi, {"typ": typy[2].pk, "wartosc": "bbb1"}),
            ],
        )
    )
    assert _stan(autor_a) == {("Serwis B", "aaa1"), ("Serwis C", "bbb1")}


def test_identyfikator_zamiana_na_krzyz(rf, admin_user, autor_a, typy):
    pierwszy = _identyfikator(autor_a, typy[0], "aaa1")
    drugi = _identyfikator(autor_a, typy[1], "bbb1")
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            autor_a,
            Identyfikator_Autora,
            [
                (pierwszy, {"typ": typy[1].pk, "wartosc": "aaa1"}),
                (drugi, {"typ": typy[0].pk, "wartosc": "bbb1"}),
            ],
        )
    )
    assert _stan(autor_a) == {("Serwis B", "aaa1"), ("Serwis A", "bbb1")}
    assert set(
        Identyfikator_Autora.objects.filter(autor=autor_a).values_list("pk", flat=True)
    ) == {pierwszy.pk, drugi.pk}


def test_identyfikator_duplikat_w_formularzu(rf, admin_user, autor_a, typy):
    formset = _wyslij(
        rf,
        admin_user,
        autor_a,
        Identyfikator_Autora,
        [
            (None, {"typ": typy[0].pk, "wartosc": "aaa1"}),
            (None, {"typ": typy[0].pk, "wartosc": "bbb1"}),
        ],
    )
    assert _bledy(formset)


def test_identyfikator_duplikat_dodany_w_miedzyczasie(rf, admin_user, autor_a, typy):
    """Formularz otwarto, zanim ktoś inny dodał identyfikator tego typu."""
    _identyfikator(autor_a, typy[0], "cudzy1")
    formset = _wyslij(
        rf,
        admin_user,
        autor_a,
        Identyfikator_Autora,
        [(None, {"typ": typy[0].pk, "wartosc": "nowy1"})],
    )
    assert "Ten autor ma już identyfikator w tym serwisie." in _bledy(formset)


# --- kierownik projektu --------------------------------------------------------


@pytest.fixture
def projekt_z_zespolem(jednostka, autor_jan_nowak, autor_jan_kowalski):
    projekt = baker.make(Projekt, jednostka=jednostka)
    wykonawca = Projekt_Autor.objects.create(
        projekt=projekt, autor=autor_jan_nowak, rola=WYKONAWCA
    )
    kierownik = Projekt_Autor.objects.create(
        projekt=projekt, autor=autor_jan_kowalski, rola=KIEROWNIK
    )
    return projekt, wykonawca, kierownik


@pytest.mark.django_db
def test_projekt_zamiana_rol(rf, admin_user, projekt_z_zespolem):
    """Awansowany wiersz stoi przed degradowanym kierownikiem."""
    projekt, wykonawca, kierownik = projekt_z_zespolem
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            projekt,
            Projekt_Autor,
            [
                (wykonawca, {"autor": wykonawca.autor_id, "rola": KIEROWNIK}),
                (kierownik, {"autor": kierownik.autor_id, "rola": WYKONAWCA}),
            ],
        )
    )
    assert Projekt_Autor.objects.get(projekt=projekt, rola=KIEROWNIK) == wykonawca


@pytest.mark.django_db
def test_projekt_kierownik_dodany_w_miedzyczasie(rf, admin_user, projekt_z_zespolem):
    projekt, wykonawca, _kierownik = projekt_z_zespolem
    formset = _wyslij(
        rf,
        admin_user,
        projekt,
        Projekt_Autor,
        [(None, {"autor": wykonawca.autor_id, "rola": KIEROWNIK})],
    )
    assert "projekt_jeden_kierownik" in _bledy(formset)


# --- kandydaci z paczek i token PBN ----------------------------------------------


@pytest.fixture
def artykul(db):
    artykul = Article.objects.create(
        title="Tytuł", article_body="x", slug="a", language="pl"
    )
    tlumaczenie = ArticleTranslation.objects.create(
        article=artykul, language="en", title="Old", slug="old", article_body="x"
    )
    return artykul, tlumaczenie


def _tlumaczenie(jezyk, slug):
    return {"language": jezyk, "title": "New", "slug": slug, "article_body": "y"}


def test_tlumaczenie_usun_i_dodaj_ten_sam_jezyk(rf, admin_user, artykul):
    artykul, stare = artykul
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            artykul,
            ArticleTranslation,
            [(stare, None), (None, _tlumaczenie("en", "new"))],
        )
    )
    assert artykul.translations.get().slug == "new"


def test_tlumaczenie_duplikat_jezyka(rf, admin_user, artykul):
    artykul, stare = artykul
    formset = _wyslij(
        rf,
        admin_user,
        artykul,
        ArticleTranslation,
        [
            (stare, _tlumaczenie("en", "old")),
            (None, _tlumaczenie("en", "new")),
        ],
    )
    assert _bledy(formset)


def test_tag_usun_i_dodaj_ten_sam_obiekt(rf, admin_user, autor_a):
    tag = Tag.objects.create(name="t", slug="t")
    ct = ContentType.objects.get_for_model(Autor)
    stary = TaggedItem.objects.create(tag=tag, content_type=ct, object_id=autor_a.pk)
    _zapisz(
        _wyslij(
            rf,
            admin_user,
            tag,
            TaggedItem,
            [
                (stary, None),
                (None, {"content_type": ct.pk, "object_id": autor_a.pk}),
            ],
        )
    )
    assert TaggedItem.objects.filter(tag=tag).count() == 1


def test_token_pbn_tylko_do_odczytu(rf, admin_user, uczelnia):
    """Inline jest podglądem: żadne wysłane dane nie zmieniają tokenów, więc
    walidacja constraintów nie ma czego odrzucić."""
    konto = baker.make(BppUser)
    token = PBNTokenUzytkownika.objects.create(user=konto, uczelnia=uczelnia)
    formset = _wyslij(rf, admin_user, konto, PBNTokenUzytkownika, [(token, {})])
    _zapisz(formset)
    assert konto.tokeny_pbn.get() == token
