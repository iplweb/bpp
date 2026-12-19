import json
import re

import pytest
from cacheops import invalidate_all
from django.contrib.contenttypes.models import ContentType

try:
    from django.core.urlresolvers import reverse
except ImportError:
    from django.urls import reverse

from model_bakery import baker
from multiseek.logic import EQUAL, EQUAL_FEMALE, EQUAL_NONE
from multiseek.views import MULTISEEK_SESSION_KEY
from siteblog.models import Article

from bpp.models import Rekord, Wydawnictwo_Zwarte
from bpp.multiseek_registry.dawne_etykiety import pole_po_etykiecie
from bpp.views.browse import BuildSearch, PracaViewBySlug


def _etykieta(etykieta_pl):
    """Etykieta pola wyszukiwarki w bieżącym języku (FD 669: tłumaczone)."""
    return str(pole_po_etykiecie(etykieta_pl).label)


def test_buildSearch(settings):
    dct = {
        "zrodlo": [
            1,
        ],
        "typ": [
            1,
        ],
        "rok": [
            2013,
        ],
        "jednostka": [
            1,
        ],
        "autor": [
            1,
        ],
    }

    class mydct(dict):
        def getlist(self, value):
            return self.get(value, [])  # jak QueryDict.getlist

    class request:
        POST = mydct(dct)
        META = {}
        session = {}
        # Faza B (#438): BuildSearch.post czyta ``uzywaj_wydzialow`` z uczelni
        # requestu (get_for_request). Ustawiony cache ``_uczelnia`` = None
        # zwraca uczelnię bez zapytania do bazy — test zostaje bez DB, a przy
        # braku uczelni gałąź domyślnie zakłada użycie wydziałów (True).
        _uczelnia = None

        def build_absolute_uri(self, *args, **kw):
            return "/absolute/uri"

    settings.LANGUAGE_CODE = "en"
    tbs = BuildSearch()
    tbs.request = request()
    tbs.post(request)

    expected = {
        "form_data": [
            None,
            {
                "field": _etykieta("\u0179r\xf3d\u0142o"),
                "operator": str(EQUAL_NONE),
                "prev_op": None,
                "value": 1,
            },
            {
                "field": _etykieta("Nazwisko i imi\u0119"),
                "operator": str(EQUAL_NONE),
                "prev_op": "and",
                "value": 1,
            },
            {
                "field": _etykieta("Typ rekordu"),
                "operator": str(EQUAL),
                "prev_op": "and",
                "value": 1,
            },
            {
                "field": _etykieta("Jednostka"),
                "operator": str(EQUAL_FEMALE),
                "prev_op": "and",
                "value": 1,
            },
            {
                "field": _etykieta("Rok"),
                "operator": str(EQUAL),
                "prev_op": "and",
                "value": "2013",
            },
        ]
    }

    assert json.loads(request.session[MULTISEEK_SESSION_KEY]) == expected


def test_buildSearch_jednostka_nadrzedna_honorowana(settings):
    """#438: POST ``jednostka_nadrzedna`` trafia do formularza multiseeka jako
    kryterium „Jednostka nadrzędna". BuildSearch buduje ten box BEZWARUNKOWO
    (pusty POST = no-op, ``zrob_box_z_requestu`` → []), więc przycisk „Pokaż
    wszystkie publikacje" na stronie jednostki-korzenia działa też dla uczelni
    bez wydziałów — bez tego BuildSearch po cichu wyrzucał wartość i dawał
    pusty raport."""
    dct = {"jednostka_nadrzedna": [123]}

    class mydct(dict):
        def getlist(self, value):
            return self.get(value, [])  # jak QueryDict.getlist

    class request:
        POST = mydct(dct)
        META = {}
        session = {}
        _uczelnia = None

        def build_absolute_uri(self, *args, **kw):
            return "/absolute/uri"

    settings.LANGUAGE_CODE = "en"
    tbs = BuildSearch()
    tbs.request = request()
    tbs.post(request)

    form = json.loads(request.session[MULTISEEK_SESSION_KEY])["form_data"]
    kryteria = [c for c in form if c]
    crit = [c for c in kryteria if c["field"] == _etykieta("Jednostka nadrzędna")]
    assert len(crit) == 1
    assert crit[0]["value"] == 123


pattern = re.compile("Strona WWW")


@pytest.mark.django_db
def test_darmowy_platny_dostep_www_wyswietlanie(client, wydawnictwo_ciagle, denorms):
    wydawnictwo_ciagle.www = ""
    wydawnictwo_ciagle.public_www = ""
    wydawnictwo_ciagle.save()

    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
                wydawnictwo_ciagle.pk,
            ),
        ),
        follow=True,
    )
    assert b"SZATAN" not in res.content
    assert b"POEZJA" not in res.content

    wydawnictwo_ciagle.www = "SZATAN"
    wydawnictwo_ciagle.public_www = ""
    wydawnictwo_ciagle.save()

    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
                wydawnictwo_ciagle.pk,
            ),
        ),
        follow=True,
    )
    assert b"SZATAN" in res.content

    wydawnictwo_ciagle.www = ""
    wydawnictwo_ciagle.public_www = "POEZJA"
    wydawnictwo_ciagle.save()
    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
                wydawnictwo_ciagle.pk,
            ),
        ),
        follow=True,
    )
    assert b"POEZJA" in res.content

    wydawnictwo_ciagle.www = "jezeli sa oba ma byc darmowy"
    wydawnictwo_ciagle.public_www = "darmowy"
    wydawnictwo_ciagle.save()
    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
                wydawnictwo_ciagle.pk,
            ),
        ),
        follow=True,
    )
    assert b"darmowy" in res.content


@pytest.mark.django_db
def test_artykuly(uczelnia, client):
    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200

    TYTUL = "Tytul testowego artykulu"

    a = Article.objects.create(
        title=TYTUL, article_body="456", status=Article.STATUS.draft, slug="1"
    )
    a.sites.set([uczelnia.site])

    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert TYTUL.encode("utf-8") not in res.content

    a.status = Article.STATUS.published
    a.save()
    # Invalidate cacheops cache for get_uczelnia_context_data
    invalidate_all()

    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert TYTUL.encode("utf-8") in res.content


@pytest.mark.django_db
def test_artykul_ze_skrotem(uczelnia, client):
    a = Article.objects.create(
        title="123",
        article_body="456\n<!-- tutaj -->\nTego ma nie byc",
        status=Article.STATUS.published,
        slug="1",
    )
    a.sites.set([uczelnia.site])
    # Invalidate cacheops cache for get_uczelnia_context_data
    invalidate_all()

    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert b"Tego ma nie byc" not in res.content
    assert "więcej" in res.rendered_content

    res = client.get(reverse("bpp:browse_artykul", args=(uczelnia.slug, a.slug)))
    assert b"Tego ma nie byc" in res.content


@pytest.mark.django_db
def test_browse_snip_visible(client, uczelnia, wydawnictwo_ciagle):
    wydawnictwo_ciagle.punktacja_snip = 50
    wydawnictwo_ciagle.save()

    uczelnia.pokazuj_punktacja_snip = True
    uczelnia.save()

    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
                wydawnictwo_ciagle.pk,
            ),
        ),
        follow=True,
    )

    assert b"SNIP" in res.content


@pytest.mark.django_db
def test_browse_snip_invisible(client, uczelnia, wydawnictwo_ciagle):
    wydawnictwo_ciagle.punktacja_snip = 50
    wydawnictwo_ciagle.save()

    uczelnia.pokazuj_punktacja_snip = False
    uczelnia.save()

    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="wydawnictwo_ciagle").pk,
                wydawnictwo_ciagle.pk,
            ),
        ),
        follow=True,
    )

    assert b"SNIP" not in res.content


@pytest.mark.django_db
def test_browse_praca_wydawnictwa_powiazane(wydawnictwo_zwarte, client, denorms):
    # Testuj, czy rozdziały pokazują się w wydawnictwach powiązanych
    baker.make(
        Wydawnictwo_Zwarte,
        wydawnictwo_nadrzedne=wydawnictwo_zwarte,
        tytul_oryginalny="Roz 1",
        strony="asdoifj 55-34 oaijsdfo",
    )
    baker.make(
        Wydawnictwo_Zwarte,
        wydawnictwo_nadrzedne=wydawnictwo_zwarte,
        tytul_oryginalny="Roz 2",
        strony="IXIXI 22-50",
    )

    denorms.flush()

    wydawnictwo_zwarte.refresh_from_db()

    url = reverse("bpp:browse_praca_by_slug", args=(wydawnictwo_zwarte.slug,))
    res = client.get(url)

    assert b"Rekordy powi" in res.content
    x1 = res.content.find(b"Roz 1")
    x2 = res.content.find(b"Roz 2")

    # Sortujemy po polu "strony", jeden ma byc pozniej, drugi wczesniej:
    assert x2 < x1


@pytest.mark.django_db
def test_praca_tabela_no_pmc_id(wydawnictwo_zwarte, client):
    wydawnictwo_zwarte.pmc_id = ""
    wydawnictwo_zwarte.save()

    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get_for_model(wydawnictwo_zwarte).pk,
                wydawnictwo_zwarte.pk,
            ),
        )
    )

    assert b"https://www.ncbi.nlm.nih.gov/pmc/" not in res.content


@pytest.mark.django_db
def test_praca_tabela_pmc_id(wydawnictwo_zwarte, client):
    wydawnictwo_zwarte.pmc_id = "123"
    wydawnictwo_zwarte.save()

    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get_for_model(wydawnictwo_zwarte).pk,
                wydawnictwo_zwarte.pk,
            ),
        ),
        follow=True,
    )

    assert b"https://www.ncbi.nlm.nih.gov/pmc/" in res.content


def test_PracaView_ukrywanie_statusy_anonim(
    client, uczelnia, przed_korekta, wydawnictwo_zwarte_przed_korekta
):
    url = reverse(
        "bpp:browse_praca",
        args=(
            ContentType.objects.get_for_model(wydawnictwo_zwarte_przed_korekta).pk,
            wydawnictwo_zwarte_przed_korekta.pk,
        ),
    )

    res = client.get(url, follow=True)
    assert res.status_code == 200

    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)

    res = client.get(url, follow=True)
    assert res.status_code == 403


def test_PracaView_ukrywanie_statusy_admin(
    admin_client, uczelnia, przed_korekta, wydawnictwo_zwarte_przed_korekta
):
    url = reverse(
        "bpp:browse_praca",
        args=(
            ContentType.objects.get_for_model(wydawnictwo_zwarte_przed_korekta).pk,
            wydawnictwo_zwarte_przed_korekta.pk,
        ),
    )

    res = admin_client.get(url, follow=True)
    assert res.status_code == 200

    uczelnia.ukryj_status_korekty_set.create(status_korekty=przed_korekta)

    res = admin_client.get(url, follow=True)
    assert res.status_code == 200


@pytest.mark.django_db
def test_PracaViewBySlug_get_object(wydawnictwo_zwarte, denorms):
    denorms.rebuildall("Wydawnictwo_Zwarte")
    wydawnictwo_zwarte.refresh_from_db()
    r = Rekord.objects.get_for_model(wydawnictwo_zwarte)
    o = PracaViewBySlug(kwargs=dict(slug=wydawnictwo_zwarte.slug)).get_object()
    assert o == r

    o = PracaViewBySlug(
        kwargs=dict(
            slug=f"stary-slug-"
            f"{ContentType.objects.get_for_model(wydawnictwo_zwarte).pk}-{wydawnictwo_zwarte.pk}"
        )
    ).get_object()
    assert o == r


@pytest.mark.django_db
def test_PracaViewMixin_redirect(wydawnictwo_zwarte, rf, admin_user, denorms):
    denorms.rebuildall("Wydawnictwo_Zwarte")
    req = rf.get("/")
    req.user = admin_user
    res = PracaViewBySlug(
        kwargs=dict(
            slug=f"zlys-lug-{ContentType.objects.get_for_model(wydawnictwo_zwarte).pk}-{wydawnictwo_zwarte.pk}"
        )
    ).get(req)
    assert res.status_code == 301
    wydawnictwo_zwarte.refresh_from_db()
    assert res.url == f"/bpp/rekord/{wydawnictwo_zwarte.slug}/"
    assert res.url == res.url.lower()


@pytest.mark.django_db
def test_browse_doktorat(client, doktorat):
    res = client.get(
        reverse(
            "bpp:browse_praca",
            args=(
                ContentType.objects.get(app_label="bpp", model="praca_doktorska").pk,
                doktorat.pk,
            ),
        ),
        follow=True,
    )
    assert res.status_code == 200


@pytest.mark.django_db
def test_zglos_publikacje_button_pokazuj_zawsze(client, uczelnia):
    """Test: przycisk widoczny dla anonima gdy pokazuj_formularz_zglaszania_publikacji = POKAZUJ_ZAWSZE"""
    from bpp.models import OpcjaWyswietlaniaField

    uczelnia.pokazuj_formularz_zglaszania_publikacji = (
        OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE
    )
    uczelnia.save()

    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200
    assert "Masz nową publikację? Zgłoś ją do bazy!".encode() in res.content


@pytest.mark.django_db
def test_zglos_publikacje_button_pokazuj_nigdy(client, uczelnia):
    """Test: przycisk ukryty dla wszystkich gdy pokazuj_formularz_zglaszania_publikacji = POKAZUJ_NIGDY"""
    from bpp.models import OpcjaWyswietlaniaField

    uczelnia.pokazuj_formularz_zglaszania_publikacji = (
        OpcjaWyswietlaniaField.POKAZUJ_NIGDY
    )
    uczelnia.save()

    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200
    assert "Masz nową publikację? Zgłoś ją do bazy!".encode() not in res.content


@pytest.mark.django_db
def test_zglos_publikacje_button_pokazuj_zalogowanym_anon(client, uczelnia):
    """Test: przycisk ukryty dla anonima gdy pokazuj_formularz_zglaszania_publikacji = POKAZUJ_ZALOGOWANYM"""
    from bpp.models import OpcjaWyswietlaniaField

    uczelnia.pokazuj_formularz_zglaszania_publikacji = (
        OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM
    )
    uczelnia.save()

    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200
    assert "Masz nową publikację? Zgłoś ją do bazy!".encode() not in res.content


@pytest.mark.django_db
def test_zglos_publikacje_button_pokazuj_zalogowanym_logged(admin_client, uczelnia):
    """Test: przycisk widoczny dla zalogowanego gdy pokazuj_formularz_zglaszania_publikacji = POKAZUJ_ZALOGOWANYM"""
    from bpp.models import OpcjaWyswietlaniaField

    uczelnia.pokazuj_formularz_zglaszania_publikacji = (
        OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM
    )
    uczelnia.save()

    res = admin_client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert res.status_code == 200
    assert "Masz nową publikację? Zgłoś ją do bazy!".encode() in res.content


@pytest.mark.django_db
def test_autorzy_view_blocks_sql_injection(client, autor):
    """Test: AutorzyView should block SQL injection in page parameter"""
    response = client.get(
        "/bpp/autorzy/?page=++++++++++++++++++++++++++++++94%22+AND+1=1--"
    )
    assert response.status_code == 444


@pytest.mark.django_db
def test_autorzy_view_normal_pagination(client, autor):
    """Test: AutorzyView should allow normal pagination"""
    response = client.get("/bpp/autorzy/?page=1")
    assert response.status_code == 200


@pytest.mark.django_db
def test_autorzy_view_last_page(client, autor):
    """Test: AutorzyView should allow 'last' keyword"""
    response = client.get("/bpp/autorzy/?page=last")
    assert response.status_code == 200


@pytest.mark.django_db
def test_autorzy_view_original_malicious_string(client, autor):
    """Test: AutorzyView should block the original malicious string from traceback"""
    # This is the actual malicious string from the user's production logs
    malicious_page = (
        '                                94" AND ANd/**/1373=(seLEcT/**/uPPeR(XMlTYpE(chr(60)||CHr(58)||'
        "%27~%27||(SELECt/**/(cASe/**/when/**/(1373=1373)/**/TheN/**/1/**/eLse/**/0/**/End)/**/fROM/**/"
        "DuaL)||%27~%27||Chr(62)))/**/FROM/**/DUal)-- -"
    )
    response = client.get(f"/bpp/autorzy/?page={malicious_page}")
    assert response.status_code == 444


@pytest.mark.django_db
def test_buildSearch_najnowsze_lista_sortowana_wg_utworzono_malejaco(client):
    """„Przeglądaj najnowsze prace" (``najnowsze=1``) otwiera multiseek
    w formacie „lista", posortowany po polu „utworzono" malejąco."""
    from multiseek.logic import get_ordering_key_name

    from bpp.multiseek_registry import registry

    client.post(reverse("bpp:browse_build_search"), {"najnowsze": "1"})

    data = json.loads(client.session[MULTISEEK_SESSION_KEY])

    report_types = [x.id for x in registry.report_types]
    assert report_types[int(data["report_type"])] == "list"

    key, key_dir = get_ordering_key_name(0)
    orderings = [x.field for x in registry.ordering]
    assert orderings[int(data["ordering"][key])] == "utworzono"
    assert data["ordering"][key_dir] == "1"


@pytest.mark.django_db
def test_buildSearch_cel_wyniki_przekierowuje_na_liste_wynikow(client):
    """„Pokaż wszystkie prace/publikacje” (``cel=wyniki``) → pełnostronicowa
    lista wyników, nie formularz wyszukiwarki."""
    autor = baker.make("bpp.Autor")
    res = client.post(
        reverse("bpp:browse_build_search"),
        {"autor": autor.pk, "cel": "wyniki", "suggested-title": "X"},
    )
    assert res.status_code == 302
    assert res["Location"].endswith(reverse("multiseek:results"))
    assert MULTISEEK_SESSION_KEY in client.session

    res = client.get(res["Location"])
    assert res.status_code == 200
    # Lista wyników bez formularza multiseek.
    assert b"multiseek-report-container" in res.content
    assert b'id="multiseek-szukaj"' not in res.content


@pytest.mark.django_db
def test_buildSearch_bez_celu_przekierowuje_na_formularz(client):
    """Formularze z filtrami (bez ``cel``) dalej lądują w wyszukiwarce."""
    res = client.post(reverse("bpp:browse_build_search"), {"rok": "2013"})
    assert res.status_code == 302
    assert res["Location"].endswith(reverse("multiseek:index"))


@pytest.mark.django_db
def test_buildSearch_cel_wyniki_https(client):
    res = client.post(
        reverse("bpp:browse_build_search"),
        {"cel": "wyniki"},
        HTTP_X_SCHEME="https",
    )
    assert res["Location"].startswith("https://")
    assert res["Location"].endswith(reverse("multiseek:results"))


@pytest.mark.django_db
def test_buildSearch_bez_najnowsze_bez_sortowania(client):
    """Pozostałe przyciski (autor, jednostka, źródło) nie narzucają sortowania
    ani rodzaju raportu — zostaje domyślne sortowanie rejestru."""
    client.post(reverse("bpp:browse_build_search"), {"rok": "2013"})

    data = json.loads(client.session[MULTISEEK_SESSION_KEY])
    assert "ordering" not in data
    assert "report_type" not in data


@pytest.mark.django_db
def test_uczelnia_przycisk_najnowsze_prace_wysyla_najnowsze(client, uczelnia):
    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert b'name="najnowsze" value="1"' in res.content


@pytest.mark.django_db
@pytest.mark.parametrize("nazwa_fixtury", ["jednostka", "zrodlo"])
def test_pokaz_wszystkie_publikacje_prowadzi_do_listy_wynikow(
    client, request, nazwa_fixtury
):
    """Przycisk „Pokaż wszystkie publikacje” na stronie jednostki i źródła
    wysyła ``cel=wyniki`` — lista wyników zamiast formularza wyszukiwarki."""
    obiekt = request.getfixturevalue(nazwa_fixtury)
    tresc = client.get(obiekt.get_absolute_url()).content.decode()
    formularze = re.findall(r"<form[^>]*>.*?</form>", tresc, re.S)
    pokaz_wszystkie = [f for f in formularze if "Pokaż wszystkie publikacje" in f]
    assert pokaz_wszystkie
    for formularz in pokaz_wszystkie:
        assert 'name="cel" value="wyniki"' in formularz
