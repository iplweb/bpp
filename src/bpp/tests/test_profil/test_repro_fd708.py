"""FD#708: identyfikatory autora w serwisach ze słownika (Ludzie Nauki, Most
Wiedzy, …) — typy definiuje administrator, nie programista."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from model_bakery import baker
from reversion.models import Version

from bpp.models import Autor, Identyfikator_Autora, Typ_Identyfikatora_Autora
from bpp.models.identyfikator_autora import waliduj_szablon_url

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def slownik_identyfikatorow(db):
    """Słownik typów w stanie po migracjach 0571/0572.

    Wpisy zakładają tylko migracje danych. Testy z ``transaction=True``
    (np. test migracji niżej) kończą się pełnym ``TRUNCATE``, a
    ``post_migrate`` słownika nie odtwarza — bez tego kolejne testy na tym
    samym workerze widziałyby pusty słownik."""
    import importlib

    if Typ_Identyfikatora_Autora.objects.filter(
        klucz_systemowy__isnull=False
    ).exists():
        return
    m71 = importlib.import_module("bpp.migrations.0571_identyfikatory_autora")
    m72 = importlib.import_module("bpp.migrations.0572_identyfikatory_ze_slownika")

    def typ(nazwa, **pola):
        return Typ_Identyfikatora_Autora.objects.update_or_create(
            nazwa=nazwa, defaults=pola
        )[0]

    kolejne = [typ(n, klucz_systemowy=k) for k, n in m72.SYSTEMOWE_POCZATEK]
    kolejne += [
        typ(nazwa, szablon_url=szablon, wzorzec=wzorzec, podpowiedz=podpowiedz)
        for _, nazwa, szablon, wzorzec, podpowiedz, _ in m72.PRZENOSZONE
    ]
    kolejne.append(
        typ(
            m72.DOMYSLNA_NAZWA_PROFILU_UCZELNI,
            podpowiedz=m72.PODPOWIEDZ_PROFILU_UCZELNI,
        )
    )
    kolejne += [
        typ(nazwa, szablon_url=szablon, podpowiedz=podpowiedz)
        for nazwa, szablon, podpowiedz, _ in m71.TYPY_STARTOWE
    ]
    kolejne += [typ(n, klucz_systemowy=k) for k, n in m72.SYSTEMOWE_KONIEC]
    for numer, wpis in enumerate(kolejne, start=1):
        Typ_Identyfikatora_Autora.objects.filter(pk=wpis.pk).update(
            kolejnosc=numer
        )


def _typ(nazwa):
    return Typ_Identyfikatora_Autora.objects.get(nazwa=nazwa)


def test_wpisy_startowe_slownika():
    nazwy = set(Typ_Identyfikatora_Autora.objects.values_list("nazwa", flat=True))
    assert {"Ludzie Nauki", "Most Wiedzy", "OpenAlex", "ResearchGate"} <= nazwy


@pytest.mark.parametrize(
    "nazwa,wklejone,oczekiwane",
    [
        (
            "Most Wiedzy",
            "https://mostwiedzy.pl/pl/jan-kowalski,123456-0",
            "jan-kowalski,123456-0",
        ),
        # Podstrona profilu i adres bez https — nadal ten sam identyfikator.
        (
            "Most Wiedzy",
            "http://mostwiedzy.pl/pl/jan-kowalski,123456-0/bio",
            "jan-kowalski,123456-0",
        ),
        # Angielska wersja nie pasuje do szablonu: zostaje cały adres.
        (
            "Most Wiedzy",
            "https://mostwiedzy.pl/en/jan-kowalski,123456-0",
            "https://mostwiedzy.pl/en/jan-kowalski,123456-0",
        ),
        (
            "ResearchGate",
            "https://researchgate.net/profile/Jan-Kowalski-2?ev=hdr",
            "Jan-Kowalski-2",
        ),
        ("OpenAlex", "  A5023888391  ", "A5023888391"),
        ("OpenAlex", "https://openalex.org/A5023888391", "A5023888391"),
    ],
)
def test_wklejony_adres_skracany_do_identyfikatora(nazwa, wklejone, oczekiwane):
    autor = baker.make(Autor)
    identyfikator = Identyfikator_Autora.objects.create(
        autor=autor, typ=_typ(nazwa), wartosc=wklejone
    )
    identyfikator.refresh_from_db()
    assert identyfikator.wartosc == oczekiwane


def test_adres_profilu():
    typ = _typ("Most Wiedzy")
    assert (
        typ.url_dla("jan-kowalski,1-0") == "https://mostwiedzy.pl/pl/jan-kowalski,1-0"
    )
    # Zapisany cały adres — link wprost do niego.
    adres = "https://mostwiedzy.pl/en/jan-kowalski,1-0"
    assert typ.url_dla(adres) == adres
    # Znaki spoza adresu nie wychodzą z szablonu.
    assert typ.url_dla('x"><script>') == "https://mostwiedzy.pl/pl/x%22%3E%3Cscript%3E"


def test_typ_bez_szablonu_linkuje_tylko_pelne_adresy():
    typ = Typ_Identyfikatora_Autora.objects.create(nazwa="Inny serwis")
    assert typ.url_dla("abc") == ""
    assert typ.url_dla("https://example.org/abc") == "https://example.org/abc"
    assert typ.url_dla("javascript:alert(1)") == ""


@pytest.mark.parametrize(
    "szablon",
    [
        "https://example.org/profil",  # bez znacznika
        "https://example.org/{id}/{id}",  # dwa znaczniki
        "javascript:alert('{id}')",  # nie http(s)
        "example.org/{id}",
    ],
)
def test_walidacja_szablonu(szablon):
    with pytest.raises(ValidationError):
        waliduj_szablon_url(szablon)


def test_jeden_identyfikator_na_serwis():
    autor = baker.make(Autor)
    Identyfikator_Autora.objects.create(autor=autor, typ=_typ("OpenAlex"), wartosc="A1")
    with pytest.raises(ValidationError, match="ma już identyfikator"):
        Identyfikator_Autora(
            autor=autor, typ=_typ("OpenAlex"), wartosc="A2"
        ).validate_constraints()


def test_strona_autora_pokazuje_identyfikatory(client):
    autor = baker.make(Autor)
    Identyfikator_Autora.objects.create(
        autor=autor,
        typ=_typ("Most Wiedzy"),
        wartosc="https://mostwiedzy.pl/pl/jan-kowalski,123456-0",
    )
    Identyfikator_Autora.objects.create(
        autor=autor,
        typ=_typ("Ludzie Nauki"),
        wartosc="https://ludzie.nauka.gov.pl/inny/adres/profilu",
    )
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Most Wiedzy" in tresc
    assert 'href="https://mostwiedzy.pl/pl/jan-kowalski,123456-0"' in tresc
    assert 'data-kopiuj="jan-kowalski,123456-0"' in tresc
    assert "Ludzie Nauki" in tresc
    assert 'href="https://ludzie.nauka.gov.pl/inny/adres/profilu"' in tresc
    # Kolejność wg słownika: Ludzie Nauki (10) przed Mostem Wiedzy (20).
    assert tresc.index("Ludzie Nauki") < tresc.index("Most Wiedzy")


def test_strona_autora_bez_identyfikatorow(client):
    autor = baker.make(Autor)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "Most Wiedzy" not in tresc


def test_typu_w_uzyciu_nie_da_sie_usunac():
    from django.db.models import ProtectedError

    typ = _typ("OpenAlex")
    Identyfikator_Autora.objects.create(autor=baker.make(Autor), typ=typ, wartosc="A1")
    with pytest.raises(ProtectedError):
        typ.delete()


def test_autor_z_identyfikatorem_trafia_do_kosza():
    autor = baker.make(Autor)
    Identyfikator_Autora.objects.create(autor=autor, typ=_typ("OpenAlex"), wartosc="A1")
    autor.delete()
    assert Autor.deleted_objects.filter(pk=autor.pk).exists()
    assert Identyfikator_Autora.objects.filter(autor_id=autor.pk).exists()


# --- moduł redagowania ---------------------------------------------------


def test_slownik_w_adminie(admin_client):
    res = admin_client.get(reverse("admin:bpp_typ_identyfikatora_autora_changelist"))
    assert res.status_code == 200
    assert "Most Wiedzy" in res.content.decode()


def test_dodanie_typu_przez_admina(admin_client):
    res = admin_client.post(
        reverse("admin:bpp_typ_identyfikatora_autora_add"),
        {
            "nazwa": "Mój serwis",
            "szablon_url": "https://example.org/profil/{id}",
            "podpowiedz": "",
        },
    )
    assert res.status_code == 302, res.content.decode()
    typ = _typ("Mój serwis")
    assert typ.url_dla("abc") == "https://example.org/profil/abc"
    # kolejność ustawia się przeciąganiem na liście; nowy typ trafia na koniec
    assert typ.kolejnosc == max(
        Typ_Identyfikatora_Autora.objects.values_list("kolejnosc", flat=True)
    )


def _dane_profilu(**kw):
    dane = {
        "biogram": "",
        "www": "",
        "wybrane_publikacje-TOTAL_FORMS": "0",
        "wybrane_publikacje-INITIAL_FORMS": "0",
        "identyfikatory-TOTAL_FORMS": "0",
        "identyfikatory-INITIAL_FORMS": "0",
    }
    return {**dane, **kw}


def test_inline_w_profilu_autora(admin_client):
    autor = baker.make(Autor, nazwisko="Kowalska", imiona="Ewa")
    url = reverse("admin:bpp_profilautora_change", args=[autor.pk])
    assert "identyfikatory-TOTAL_FORMS" in admin_client.get(url).content.decode()

    res = admin_client.post(
        url,
        _dane_profilu(
            **{
                "identyfikatory-TOTAL_FORMS": "1",
                "identyfikatory-0-typ": str(_typ("Most Wiedzy").pk),
                "identyfikatory-0-wartosc": "https://mostwiedzy.pl/pl/ewa-k,9-0/bio",
            }
        ),
    )
    assert res.status_code == 302, res.content.decode()
    assert list(autor.identyfikatory.values_list("wartosc", flat=True)) == ["ewa-k,9-0"]
    # Identyfikatory trafiają do historii wersji autora.
    wersja = Version.objects.get_for_object(autor).first()
    assert wersja.revision.version_set.filter(
        content_type__model="identyfikator_autora"
    ).exists()


def test_inline_w_adminie_autora(admin_client):
    autor = baker.make(Autor)
    tresc = admin_client.get(
        reverse("admin:bpp_autor_change", args=[autor.pk])
    ).content.decode()
    assert "identyfikatory-TOTAL_FORMS" in tresc


# --- samodzielna edycja profilu przez autora -----------------------------


def _user_z_autorem(django_user_model):
    autor = baker.make(Autor)
    user = django_user_model.objects.create_user(
        username="autor-fd708", password="x", email="fd708@example.com"
    )
    user.autor = autor
    user.autor_potwierdzony = True
    user.save(update_fields=["autor", "autor_potwierdzony"])
    return user, autor


def test_autor_sam_wpisuje_identyfikator(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    url = reverse("bpp:profil-edycja")
    pole = f"identyfikator_{_typ('Ludzie Nauki').pk}"

    tresc = client.get(url).content.decode()
    assert f'name="{pole}"' in tresc

    client.post(url, {"zapisz": "profile", pole: "abc123"})
    assert autor.identyfikatory.get().wartosc == "abc123"

    # Puste pole usuwa identyfikator.
    client.post(url, {"zapisz": "profile", pole: ""})
    assert not autor.identyfikatory.exists()


def test_pole_nieobecne_w_danych_nie_kasuje_identyfikatora(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    Identyfikator_Autora.objects.create(autor=autor, typ=_typ("OpenAlex"), wartosc="A1")
    client.force_login(user)
    client.post(reverse("bpp:profil-edycja"), {"biogram": "B"})
    assert autor.identyfikatory.get().wartosc == "A1"
    # Pominięte pole nie jest też zapisane w historii jako zmiana.
    komentarz = Version.objects.get_for_object(autor).first().revision.comment
    assert "Biogram" in komentarz
    assert "OpenAlex" not in komentarz


def test_podglad_pokazuje_niezapisany_identyfikator(
    client, django_user_model, uczelnia
):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    pole = f"identyfikator_{_typ('OpenAlex').pk}"
    tresc = client.post(
        reverse("bpp:profil-podglad"), {pole: "A5023888391"}
    ).content.decode()
    assert 'href="https://openalex.org/A5023888391"' in tresc
    assert not autor.identyfikatory.exists()


# --- etap 2: WoS / Scopus / Scholar / portal uczelni w słowniku, kolejność ---


def _systemowy(klucz):
    return Typ_Identyfikatora_Autora.objects.get(klucz_systemowy=klucz)


def _etykiety_na_stronie(client, autor):
    import re

    tresc = client.get(autor.get_absolute_url()).content.decode()
    return [
        " ".join(e.split())
        for e in re.findall(
            r'<div class="autor-page__id-label">\s*([^<]+?)\s*(?:<|\n)', tresc
        )
    ]


def test_slownik_ma_wpisy_systemowe_i_przeniesione_typy():
    """Migracja 0569: kolejność jak dotąd na stronie autora."""
    nazwy = list(Typ_Identyfikatora_Autora.objects.values_list("nazwa", flat=True))
    oczekiwane = [
        "ORCID",
        "PBN",
        "Web of Science ResearcherID",
        "Scopus Author ID",
        "Google Scholar",
        "Profil w portalu uczelni",
        "Ludzie Nauki",
        "Most Wiedzy",
        "OpenAlex",
        "ResearchGate",
        "System kadrowy",
        "BPP ID",
    ]
    assert [n for n in nazwy if n in oczekiwane] == oczekiwane
    assert set(
        Typ_Identyfikatora_Autora.objects.exclude(
            klucz_systemowy__isnull=True
        ).values_list("klucz_systemowy", flat=True)
    ) == {"orcid", "pbn", "system_kadrowy", "bpp_id"}


@pytest.fixture
def autor_z_identyfikatorami(uczelnia):
    autor = baker.make(Autor, orcid="0000-0002-1825-0097")
    Identyfikator_Autora.objects.create(
        autor=autor, typ=_typ("Most Wiedzy"), wartosc="jan-k,1-0"
    )
    Identyfikator_Autora.objects.create(
        autor=autor, typ=_typ("Scopus Author ID"), wartosc="7004212771"
    )
    return autor


def test_strona_autora_kolejnosc_ze_slownika(client, autor_z_identyfikatorami):
    assert _etykiety_na_stronie(client, autor_z_identyfikatorami) == [
        "ORCID",
        "Scopus Author ID",
        "Most Wiedzy",
        "BPP ID",
    ]


def test_przeciagniecie_w_slowniku_zmienia_kolejnosc(client, autor_z_identyfikatorami):
    Typ_Identyfikatora_Autora.objects.filter(klucz_systemowy="bpp_id").update(
        kolejnosc=0
    )
    assert _etykiety_na_stronie(client, autor_z_identyfikatorami)[0] == "BPP ID"


def test_kolejnosc_uczelni_wygrywa_ze_slownikiem(
    client, uczelnia, autor_z_identyfikatorami
):
    uczelnia.kolejnosc_identyfikatorow_autora = [
        _systemowy("bpp_id").pk,
        _typ("Most Wiedzy").pk,
        _systemowy("orcid").pk,
    ]
    uczelnia.save()
    # Typy spoza zapisanej listy (tu Scopus) — na końcu, wg słownika.
    assert _etykiety_na_stronie(client, autor_z_identyfikatorami) == [
        "BPP ID",
        "Most Wiedzy",
        "ORCID",
        "Scopus Author ID",
    ]


def test_nazwa_wpisu_systemowego_to_etykieta_na_stronie(
    client, autor_z_identyfikatorami
):
    Typ_Identyfikatora_Autora.objects.filter(klucz_systemowy="orcid").update(
        nazwa="Identyfikator ORCID"
    )
    assert "Identyfikator ORCID" in _etykiety_na_stronie(
        client, autor_z_identyfikatorami
    )


def test_brakujacy_wpis_systemowy_jest_odtwarzany(client, autor_z_identyfikatorami):
    Typ_Identyfikatora_Autora.objects.filter(klucz_systemowy="bpp_id").delete()
    assert "BPP ID" in _etykiety_na_stronie(client, autor_z_identyfikatorami)
    assert _systemowy("bpp_id")


def test_wpisu_systemowego_nie_da_sie_usunac_w_adminie(admin_client):
    typ = _systemowy("orcid")
    url = reverse("admin:bpp_typ_identyfikatora_autora_delete", args=[typ.pk])
    from django.core.exceptions import PermissionDenied

    try:
        assert admin_client.post(url, {"post": "yes"}).status_code == 403
    except PermissionDenied:
        pass  # klient testowy przepuszcza wyjątek zamiast odpowiedzi 403
    # Akcja „usuń zaznaczone” pomija wpisy systemowe.
    from django.contrib.admin.sites import site
    from django.contrib.messages.storage.fallback import FallbackStorage
    from django.test import RequestFactory

    request = RequestFactory().post("/")
    request.session = {}
    request._messages = FallbackStorage(request)
    site._registry[Typ_Identyfikatora_Autora].delete_queryset(
        request,
        Typ_Identyfikatora_Autora.objects.filter(
            pk__in=[typ.pk, _typ("OpenAlex").pk]
        ),
    )
    assert Typ_Identyfikatora_Autora.objects.filter(pk=typ.pk).exists()
    assert not Typ_Identyfikatora_Autora.objects.filter(nazwa="OpenAlex").exists()


def test_wpis_systemowy_w_adminie_tylko_nazwa(admin_client):
    url = reverse(
        "admin:bpp_typ_identyfikatora_autora_change", args=[_systemowy("pbn").pk]
    )
    tresc = admin_client.get(url).content.decode()
    assert 'name="nazwa"' in tresc
    assert 'name="szablon_url"' not in tresc


def test_wpisow_systemowych_nie_ma_w_inline_ani_w_moim_profilu(
    client, django_user_model
):
    from django.forms import modelform_factory

    formularz = modelform_factory(Identyfikator_Autora, fields=["typ"])()
    wybor = formularz.fields["typ"].queryset
    assert _systemowy("orcid") not in wybor
    assert _typ("Google Scholar") in wybor

    user, _autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    tresc = client.get(reverse("bpp:profil-edycja")).content.decode()
    assert f'name="identyfikator_{_systemowy("orcid").pk}"' not in tresc
    assert f'name="identyfikator_{_typ("Google Scholar").pk}"' in tresc


def test_moj_profil_scholar_z_parametrami(client, django_user_model):
    user, autor = _user_z_autorem(django_user_model)
    client.force_login(user)
    typ = _typ("Google Scholar")
    client.post(
        reverse("bpp:profil-edycja"),
        {
            "zapisz": "profile",
            f"identyfikator_{typ.pk}": (
                "https://scholar.google.com/citations?user=qc6CJjYAAAAJ&hl=pl"
            ),
        },
    )
    assert autor.identyfikatory.get(typ=typ).wartosc == "qc6CJjYAAAAJ"


# --- admin uczelni: kolejność identyfikatorów (zakładka „Profil”) ----------


def test_admin_uczelni_pokazuje_pelna_liste(admin_app, uczelnia):
    res = admin_app.get(reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,)))
    assert "kolejnosc-identyfikatorow-edytor" in res.text
    for typ in Typ_Identyfikatora_Autora.objects.all():
        assert f'data-pk="{typ.pk}"' in res.text
    assert "Kolejność jak w słowniku" in res.text


def test_admin_uczelni_zapisuje_kolejnosc(admin_app, uczelnia):
    import json

    url = reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,))
    form = admin_app.get(url).forms["uczelnia_form"]
    bpp_id = _systemowy("bpp_id").pk
    # Starszy format (sama lista pk) też jest przyjmowany.
    form["kolejnosc_identyfikatorow_autora"] = json.dumps([bpp_id, 999999, bpp_id])
    assert form.submit().status_code == 302

    uczelnia.refresh_from_db()
    slownik = list(Typ_Identyfikatora_Autora.objects.values_list("pk", flat=True))
    # Nieznane i powtórzone odpadają, reszta wg słownika na końcu, widoczna.
    assert uczelnia.kolejnosc_identyfikatorow_autora == [
        {"pk": pk, "widoczny": True}
        for pk in [bpp_id] + [pk for pk in slownik if pk != bpp_id]
    ]
    assert "Uczelnia ma własne ustawienie" in admin_app.get(url).text

    # Kolejność równa słownikowi, wszystko widoczne = brak własnego ustawienia.
    form = admin_app.get(url).forms["uczelnia_form"]
    form["kolejnosc_identyfikatorow_autora"] = json.dumps(
        [{"pk": pk, "widoczny": True} for pk in slownik]
    )
    assert form.submit().status_code == 302
    uczelnia.refresh_from_db()
    assert uczelnia.kolejnosc_identyfikatorow_autora is None


def test_admin_uczelni_zapisuje_pokazuj(admin_app, uczelnia):
    """Odznaczony „pokazuj” (JS zapisuje go do ukrytego pola) — sama zmiana
    widoczności, bez zmiany kolejności, to już własne ustawienie uczelni."""
    import json

    url = reverse("admin:bpp_uczelnia_change", args=(uczelnia.pk,))
    res = admin_app.get(url)
    assert res.text.count('class="kolejnosc-identyfikatorow-widoczny"') == (
        Typ_Identyfikatora_Autora.objects.count()
    )
    orcid = _systemowy("orcid").pk
    slownik = list(Typ_Identyfikatora_Autora.objects.values_list("pk", flat=True))
    form = res.forms["uczelnia_form"]
    form["kolejnosc_identyfikatorow_autora"] = json.dumps(
        [{"pk": pk, "widoczny": pk != orcid} for pk in slownik]
    )
    assert form.submit().status_code == 302

    uczelnia.refresh_from_db()
    assert {"pk": orcid, "widoczny": False} in (
        uczelnia.kolejnosc_identyfikatorow_autora
    )
    tresc = admin_app.get(url).text
    assert "Uczelnia ma własne ustawienie" in tresc
    # Kafelek ORCID odznaczony, pozostałe zaznaczone.
    edytor = tresc[tresc.index("kolejnosc-identyfikatorow-edytor") :]
    edytor = edytor[: edytor.index("</ul>")]
    assert edytor.count("checked") == len(slownik) - 1


def _schowaj(uczelnia, *pks):
    uczelnia.kolejnosc_identyfikatorow_autora = [
        {"pk": pk, "widoczny": False} for pk in pks
    ]
    uczelnia.save()


def test_schowany_systemowy_i_slownikowy_nie_pokazuja_sie(
    client, uczelnia, autor_z_identyfikatorami
):
    _schowaj(uczelnia, _systemowy("orcid").pk, _typ("Most Wiedzy").pk)
    assert _etykiety_na_stronie(client, autor_z_identyfikatorami) == [
        "Scopus Author ID",
        "BPP ID",
    ]
    tresc = client.get(autor_z_identyfikatorami.get_absolute_url()).content
    assert b"https://orcid.org/0000-0002-1825-0097" not in tresc
    assert b"jan-k,1-0" not in tresc


def test_stary_format_kolejnosci_wszystko_widoczne(
    client, uczelnia, autor_z_identyfikatorami
):
    uczelnia.kolejnosc_identyfikatorow_autora = [_typ("Most Wiedzy").pk]
    uczelnia.save()
    assert _etykiety_na_stronie(client, autor_z_identyfikatorami) == [
        "Most Wiedzy",
        "ORCID",
        "Scopus Author ID",
        "BPP ID",
    ]


def test_wszystko_schowane_sekcja_znika(client, uczelnia, autor_z_identyfikatorami):
    _schowaj(
        uczelnia, *Typ_Identyfikatora_Autora.objects.values_list("pk", flat=True)
    )
    tresc = client.get(autor_z_identyfikatorami.get_absolute_url()).content.decode()
    assert 'id="identyfikatory-autora"' not in tresc
    assert "autor-page__id-row" not in tresc
    assert "BPP ID" not in tresc


def test_schowane_bpp_id_bez_drobnego_tekstu(client, uczelnia):
    autor = baker.make(Autor)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "autor-page__bpp-id" in tresc
    _schowaj(uczelnia, _systemowy("bpp_id").pk)
    tresc = client.get(autor.get_absolute_url()).content.decode()
    assert "autor-page__bpp-id" not in tresc


def test_zostaje_samo_bpp_id_drobnym_tekstem(
    client, uczelnia, autor_z_identyfikatorami
):
    _schowaj(
        uczelnia,
        *Typ_Identyfikatora_Autora.objects.exclude(
            klucz_systemowy="bpp_id"
        ).values_list("pk", flat=True),
    )
    tresc = client.get(autor_z_identyfikatorami.get_absolute_url()).content.decode()
    assert 'id="identyfikatory-autora"' not in tresc
    assert "autor-page__bpp-id" in tresc


# --- migracja danych 0569 -------------------------------------------------


MIGRACJA_0572 = ("bpp", "0572_identyfikatory_ze_slownika")


def _sql(zapytanie, *parametry):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(zapytanie, parametry)
        if cursor.description:
            return cursor.fetchall()
        return None


@pytest.mark.django_db(transaction=True)
def test_migracja_przenosi_pola_autora_do_slownika(uczelnia):
    from pbn_api.tests.migracje_e2e_utils import (
        cofnij_tylko,
        przywroc_czubek_migracji,
        zastosuj_tylko,
    )

    autor = baker.make(Autor)
    pusty = baker.make(Autor)
    try:
        cofnij_tylko(MIGRACJA_0572)
        _sql(
            "UPDATE bpp_autor SET wos_researcherid=%s, scopus_author_id=%s, "
            "google_scholar_id=%s, url_profilu_uczelni=%s WHERE id=%s",
            "A-1234-2008",
            "7004212771",
            "qc6CJjYAAAAJ",
            "https://ppm.example.edu.pl/X1/",
            autor.pk,
        )
        _sql(
            "UPDATE bpp_uczelnia SET etykieta_profilu_uczelni=%s WHERE id=%s",
            "Portal Pracowników",
            uczelnia.pk,
        )
        zastosuj_tylko(MIGRACJA_0572)

        assert dict(
            Identyfikator_Autora.objects.filter(autor=autor).values_list(
                "typ__nazwa", "wartosc"
            )
        ) == {
            "Web of Science ResearcherID": "A-1234-2008",
            "Scopus Author ID": "7004212771",
            "Google Scholar": "qc6CJjYAAAAJ",
            # Etykieta z konfiguracji uczelni została nazwą typu.
            "Portal Pracowników": "https://ppm.example.edu.pl/X1/",
        }
        assert not Identyfikator_Autora.objects.filter(autor=pusty).exists()

        # Cofnięcie przywraca pola autora i etykietę uczelni.
        cofnij_tylko(MIGRACJA_0572)
        assert _sql(
            "SELECT wos_researcherid, scopus_author_id, google_scholar_id, "
            "url_profilu_uczelni FROM bpp_autor WHERE id=%s",
            autor.pk,
        ) == [
            (
                "A-1234-2008",
                "7004212771",
                "qc6CJjYAAAAJ",
                "https://ppm.example.edu.pl/X1/",
            )
        ]
        assert _sql(
            "SELECT etykieta_profilu_uczelni FROM bpp_uczelnia WHERE id=%s",
            uczelnia.pk,
        ) == [("Portal Pracowników",)]
    finally:
        przywroc_czubek_migracji()
