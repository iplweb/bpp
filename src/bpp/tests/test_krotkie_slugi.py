"""Krótkie slugi stron rekordów publikacji.

Slug = początek tytułu (małe litery, cięty na granicy słowa) +
``-<id typu obiektu>-<id rekordu>``. Każdy dawny adres (długi slug ze
źródłem i autorami, wielkie litery, ``rekord/<typ>,<id>/``) daje 301 na
bieżący; wejścia na dawne slugi są liczone w ``StarySlug``."""

import re

import pytest
from denorm import denorms
from denorm.models import DirtyInstance
from django.contrib.contenttypes.models import ContentType
from django.urls import resolve, reverse
from model_bakery import baker

from bpp.models import (
    Autor,
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
    Rekord,
    StarySlug,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
    Zrodlo,
)
from bpp.przeliczenia import oznacz_slugi_rekordow
from bpp.util.text import DLUGOSC_TYTULU_W_SLUGU, slug_poczatku_tytulu

DLUGI_TYTUL = (
    "Differential expression of TGF-b1, TGF-b2 and TGF-b3 across WHO grades "
    "in meningioma: convergent evidence from mRNA, methylation, miRNA and "
    "protein analysis"
)


# --- format sluga (bez bazy) ---


def test_slug_tytulu_dlugi_tytul_ciety_na_granicy_slowa():
    slug = slug_poczatku_tytulu(DLUGI_TYTUL)
    assert len(slug) <= DLUGOSC_TYTULU_W_SLUGU
    assert slug == (
        "differential-expression-of-tgf-b1-tgf-b2-and-tgf-b3-across-who-grades"
    )
    # Nie urywa słowa w środku: kolejne słowo pełnego sluga zaczyna się
    # zaraz po przyciętym.
    pelny = slug_poczatku_tytulu(DLUGI_TYTUL, max_dlugosc=10_000)
    assert pelny.startswith(slug + "-")


def test_slug_tytulu_male_litery_i_polskie_znaki():
    assert slug_poczatku_tytulu("Zażółć Gęślą JAŹŃ — Łódź") == (
        "zazolc-gesla-jazn-lodz"
    )


def test_slug_tytulu_html_w_tytule():
    assert slug_poczatku_tytulu("<i>In vivo</i> study") == "in-vivo-study"


@pytest.mark.parametrize("tytul", [None, "", "   ", "!!!", "???", "---", "— …"])
def test_slug_tytulu_pusty_albo_same_znaki_specjalne(tytul):
    assert slug_poczatku_tytulu(tytul) == ""


def test_slug_tytulu_krotki():
    assert slug_poczatku_tytulu("Rak") == "rak"


def test_slug_tytulu_jedno_bardzo_dlugie_slowo_ciete_w_srodku():
    slug = slug_poczatku_tytulu("A" * 200)
    assert slug == "a" * DLUGOSC_TYTULU_W_SLUGU


def test_slug_tytulu_granica_slowa_dokladnie_na_limicie():
    slowo = "x" * DLUGOSC_TYTULU_W_SLUGU
    assert slug_poczatku_tytulu(f"{slowo} dalej") == slowo


# --- slug rekordu ---


def _ct(obiekt):
    return ContentType.objects.get_for_model(obiekt).pk


def _ciagle(tytul, **kw):
    praca = baker.make(Wydawnictwo_Ciagle, tytul_oryginalny=tytul, **kw)
    denorms.flush()
    praca.refresh_from_db()
    return praca


@pytest.mark.django_db
def test_slug_rekordu_bez_zrodla_i_autorow():
    zrodlo = baker.make(Zrodlo, nazwa="Journal of Neuro-Oncology")
    praca = _ciagle(DLUGI_TYTUL, zrodlo=zrodlo)
    autor = baker.make(Autor, nazwisko="Miller", imiona="Marek")
    praca.dodaj_autora(autor, baker.make("bpp.Jednostka"))
    denorms.flush()
    praca.refresh_from_db()

    assert praca.slug == (
        "differential-expression-of-tgf-b1-tgf-b2-and-tgf-b3-across-who-grades"
        f"-{_ct(praca)}-{praca.pk}"
    )
    assert "journal" not in praca.slug
    assert "miller" not in praca.slug
    assert praca.slug == praca.slug.lower()
    assert Rekord.objects.get_for_model(praca).slug == praca.slug


@pytest.mark.django_db
def test_slug_rekordu_pusty_tytul():
    praca = _ciagle("???")
    assert praca.slug == f"{_ct(praca)}-{praca.pk}"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "model",
    [Wydawnictwo_Zwarte, Patent, Praca_Doktorska, Praca_Habilitacyjna],
)
def test_slug_pozostalych_typow(model):
    praca = baker.make(model, tytul_oryginalny="Krótki Tytuł")
    denorms.flush()
    praca.refresh_from_db()
    assert praca.slug == f"krotki-tytul-{_ct(praca)}-{praca.pk}"


@pytest.mark.django_db
def test_zmiana_zrodla_i_autora_nie_zmienia_sluga():
    praca = _ciagle("Stały tytuł", zrodlo=baker.make(Zrodlo, nazwa="Pierwsze"))
    slug = praca.slug
    praca.zrodlo = baker.make(Zrodlo, nazwa="Drugie")
    praca.save()
    praca.dodaj_autora(
        baker.make(Autor, nazwisko="Nowak", imiona="Jan"),
        baker.make("bpp.Jednostka"),
    )
    denorms.flush()
    praca.refresh_from_db()
    assert praca.slug == slug


# --- przekierowania i licznik ---


def _stary_slug(praca):
    """Slug w dawnym formacie (tytuł + źródło + autorzy, wielkie litery)."""
    return f"Stary-Tytul-Journal-of-Testing-Kowalski-J-{_ct(praca)}-{praca.pk}"


def _url(slug):
    return reverse("bpp:browse_praca_by_slug", args=(slug,))


@pytest.mark.django_db
def test_strona_rekordu_ma_canonical_z_nowym_slugiem(client):
    praca = _ciagle("Kanoniczny adres rekordu")
    res = client.get(_url(praca.slug))
    assert res.status_code == 200
    canonical = re.search(r'rel="canonical"\s+href="([^"]+)"', res.content.decode())
    assert canonical.group(1) == f"http://testserver{_url(praca.slug)}"


@pytest.mark.django_db
def test_dawny_slug_z_historii_301_i_licznik(client):
    praca = _ciagle("Nowy tytuł")
    stary = _stary_slug(praca)
    wpis = baker.make(
        StarySlug,
        content_type_id=_ct(praca),
        object_id=praca.pk,
        slug=stary,
    )

    res = client.get(_url(stary))
    assert res.status_code == 301
    assert res["Location"] == _url(praca.slug)

    # Ta sama ścieżka małymi literami — też dawny adres, też liczony.
    res = client.get(_url(stary.lower()))
    assert res.status_code == 301
    assert res["Location"] == _url(praca.slug)

    wpis.refresh_from_db()
    assert wpis.licznik_trafien == 2
    assert wpis.ostatnie_trafienie is not None


@pytest.mark.django_db
def test_dawny_slug_spoza_historii_301_bez_licznika(client):
    praca = _ciagle("Nowy tytuł")
    res = client.get(_url(_stary_slug(praca)))
    assert res.status_code == 301
    assert res["Location"] == _url(praca.slug)
    assert not StarySlug.objects.exists()


@pytest.mark.django_db
def test_biezacy_slug_nie_jest_liczony(client):
    praca = _ciagle("Nowy tytuł")
    wpis = baker.make(
        StarySlug, content_type_id=_ct(praca), object_id=praca.pk, slug="inny"
    )
    assert client.get(_url(praca.slug)).status_code == 200
    wpis.refresh_from_db()
    assert wpis.licznik_trafien == 0


@pytest.mark.django_db
def test_slug_wielkimi_literami_301(client):
    praca = _ciagle("Nowy tytuł")
    res = client.get(_url(praca.slug.upper()))
    assert res.status_code == 301
    assert res["Location"] == _url(praca.slug)


@pytest.mark.django_db
def test_przekierowanie_zachowuje_query_string(client):
    praca = _ciagle("Nowy tytuł")
    res = client.get(_url(_stary_slug(praca)) + "?utm_source=x")
    assert res.status_code == 301
    assert res["Location"] == _url(praca.slug) + "?utm_source=x"


@pytest.mark.django_db
def test_adresy_po_typie_i_id_dają_301(client):
    praca = _ciagle("Nowy tytuł")
    for url in (
        reverse("bpp:browse_praca", args=(_ct(praca), praca.pk)),
        reverse("bpp:browse_praca", args=("wydawnictwo_ciagle", praca.pk)),
        reverse("bpp:browse_rekord", args=(_ct(praca), praca.pk)),
    ):
        res = client.get(url)
        assert res.status_code == 301, url
        assert res["Location"] == _url(praca.slug), url

    # Najstarsza forma ``/bpp/<model>/<pk>/`` — przez łańcuch 301.
    res = client.get(
        reverse("bpp:browse_praca_old", args=("wydawnictwo_ciagle", praca.pk)),
        follow=True,
    )
    assert res.status_code == 200
    assert all(kod == 301 for _url_, kod in res.redirect_chain)
    assert res.redirect_chain[-1][0] == _url(praca.slug)


@pytest.mark.django_db
def test_stary_adres_z_nieznanym_modelem_404(client):
    # GlitchTip BPP-4O: ``/bpp/wydawcy/5709/`` dawało 500 (ContentType.DoesNotExist)
    url = reverse("bpp:browse_praca_old", args=("wydawcy", 5709))
    assert url.endswith("/wydawcy/5709/")
    assert client.get(url).status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "/bpp/wydawnictwo_ciagle/99999999999999999999/",
        "/bpp/rekord/wydawnictwo_ciagle,99999999999999999999/",
        "/bpp/rekord/99999999999999999999,1/",
        "/bpp/rekord/1,99999999999999999999/",
        "/bpp/rekord/99999999999999999999/",
        "/bpp/rekord/stary-link-99999999999999999999-1/",
        "/bpp/rekord/stary-link-1-99999999999999999999/",
    ],
)
def test_identyfikator_poza_zakresem_integera_404(client, url):
    # Liczba większa niż ``integer`` w bazie dawała 500 (OverflowError).
    assert client.get(url, follow=True).status_code == 404


@pytest.mark.django_db
def test_rekord_z_samych_cyfr_nie_trafia_do_starego_wzorca():
    # ``/bpp/rekord/<cyfry>/`` to adres sluga, nie stary ``/bpp/<model>/<pk>/``.
    assert resolve("/bpp/rekord/123/").url_name == "browse_praca_by_slug"
    assert resolve("/bpp/wydawnictwo_ciagle/123/").url_name == "browse_praca_old"


@pytest.mark.django_db
def test_nieistniejacy_rekord_404(client):
    praca = _ciagle("Nowy tytuł")
    assert client.get(_url(f"cokolwiek-{_ct(praca)}-999999999")).status_code == 404


# --- przeliczenie masowe ---


def _ustaw_stary_slug(praca):
    """Stan sprzed aktualizacji: rekord ma slug w dawnym formacie."""
    stary = _stary_slug(praca)
    type(praca).objects.filter(pk=praca.pk).update(slug=stary)
    DirtyInstance.objects.all().delete()
    return stary


@pytest.mark.django_db
def test_przeliczenie_masowe_slugow(client):
    prace = [_ciagle(f"Praca numer {i}") for i in range(3)]
    zwarte = baker.make(Wydawnictwo_Zwarte, tytul_oryginalny="Książka")
    denorms.flush()
    zwarte.refresh_from_db()

    stare = {(type(p), p.pk): _ustaw_stary_slug(p) for p in [*prace, zwarte]}
    zmiany_przed = {
        (type(p), p.pk): type(p).objects.get(pk=p.pk).ostatnio_zmieniony
        for p in [*prace, zwarte]
    }
    assert Rekord.objects.get_for_model(prace[0]).slug == stare[
        (Wydawnictwo_Ciagle, prace[0].pk)
    ]

    assert oznacz_slugi_rekordow() == 4
    # Znaczniki tylko dla pola ``slug``.
    assert set(DirtyInstance.objects.values_list("func_name", flat=True)) == {
        "slug"
    }
    denorms.flush()

    for (model, pk), stary in stare.items():
        obj = model.objects.get(pk=pk)
        assert obj.slug == obj.get_slug()
        assert obj.slug != stary
        # Strona przebudowana w ``bpp_rekord_mat`` (trigger cache).
        assert Rekord.objects.get_for_model(obj).slug == obj.slug
        # Dawny slug w historii...
        assert StarySlug.objects.filter(
            content_type_id=_ct(obj), object_id=pk, slug=stary
        ).exists()
        # ...data zmiany rekordu bez zmian.
        assert obj.ostatnio_zmieniony == zmiany_przed[(model, pk)]

    # Przeliczenie sluga nie zleca przeliczania opisu ani punktacji.
    assert not DirtyInstance.objects.exists()

    praca = Wydawnictwo_Ciagle.objects.get(pk=prace[0].pk)
    res = client.get(_url(stare[(Wydawnictwo_Ciagle, praca.pk)]))
    assert res.status_code == 301
    assert res["Location"] == _url(praca.slug)
    wpis = StarySlug.objects.get(slug=stare[(Wydawnictwo_Ciagle, praca.pk)])
    assert wpis.licznik_trafien == 1


@pytest.mark.django_db
def test_zmiana_tytulu_po_przeliczeniu(client):
    praca = _ciagle("Pierwszy tytuł")
    najstarszy = _ustaw_stary_slug(praca)
    oznacz_slugi_rekordow()
    denorms.flush()
    praca.refresh_from_db()
    po_przeliczeniu = praca.slug

    praca.tytul_oryginalny = "Drugi tytuł"
    praca.save()
    denorms.flush()
    praca.refresh_from_db()
    assert praca.slug == f"drugi-tytul-{_ct(praca)}-{praca.pk}"

    for stary in (najstarszy, po_przeliczeniu):
        res = client.get(_url(stary))
        assert res.status_code == 301, stary
        assert res["Location"] == _url(praca.slug)

    historia = dict(
        StarySlug.objects.filter(object_id=praca.pk).values_list(
            "slug", "licznik_trafien"
        )
    )
    assert historia == {najstarszy: 1, po_przeliczeniu: 1}


# --- adresy na zewnątrz ---


@pytest.mark.django_db
def test_mapa_strony_uzywa_adresu_kanonicznego():
    from django_bpp.sitemaps import Wydawnictwo_CiagleSitemap

    praca = _ciagle("Do mapy strony")
    assert Wydawnictwo_CiagleSitemap().location(praca) == _url(praca.slug)


@pytest.mark.django_db
def test_adres_rekordu_dla_dspace_uzywa_nowego_sluga(uczelnia):
    from django.contrib.sites.models import Site

    from dspace_api.links import adres_rekordu_w_bpp

    uczelnia.site = Site.objects.create(domain="bpp.example.edu", name="x")
    uczelnia.save()
    praca = _ciagle("Do repozytorium")
    assert adres_rekordu_w_bpp(praca, uczelnia) == (
        f"https://bpp.example.edu{_url(praca.slug)}"
    )


# --- admin ---


@pytest.mark.django_db
def test_admin_lista_dawnych_slugow(admin_client):
    praca = _ciagle("Nowy tytuł")
    baker.make(
        StarySlug,
        content_type_id=_ct(praca),
        object_id=praca.pk,
        slug="dawny-uzywany",
        licznik_trafien=7,
    )
    baker.make(
        StarySlug,
        content_type_id=_ct(praca),
        object_id=praca.pk,
        slug="dawny-nieuzywany",
    )
    url = reverse("admin:bpp_staryslug_changelist")

    res = admin_client.get(url)
    assert res.status_code == 200
    tresc = res.content.decode()
    assert tresc.index("dawny-uzywany") < tresc.index("dawny-nieuzywany")
    assert _url(praca.slug) in tresc

    res = admin_client.get(url, {"uzywany": "nie"})
    assert "dawny-uzywany" not in res.content.decode()
    assert "dawny-nieuzywany" in res.content.decode()

    res = admin_client.get(url, {"o": "-5"})  # sortowanie po liczniku
    assert res.status_code == 200
