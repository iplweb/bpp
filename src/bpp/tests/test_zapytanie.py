import re

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from djangoql.exceptions import DjangoQLParserError
from djangoql.parser import DjangoQLParser
from model_bakery import baker

from bpp.const import GR_WPROWADZANIE_DANYCH
from bpp.views.zapytanie import (
    EXAMPLES,
    SESJA_ZAPYTANIE_AI,
    user_can_use_query_editor,
)

URL = "bpp:zapytanie"


def _all_examples():
    """Splaszcza EXAMPLES do listy (level, model, desc, query)."""
    for level in EXAMPLES:
        for group in level["groups"]:
            for desc, query in group["items"]:
                yield (level["level"], group["model"], desc, query)


@pytest.fixture
def wprowadzanie_user(test_user):
    group, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    test_user.groups.add(group)
    test_user.is_staff = True
    test_user.save()
    return test_user


@pytest.fixture
def wprowadzanie_client(client, wprowadzanie_user):
    client.force_login(wprowadzanie_user)
    return client


@pytest.mark.django_db
def test_zapytanie_view_anonymous_redirected(client):
    adres = reverse(URL) + "?query=rok"
    response = client.get(adres)
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("login_form") + "?next=")
    assert "zapytanie" in response["Location"]


@pytest.mark.django_db
def test_zapytanie_view_logged_in_non_staff_forbidden(client, test_user):
    client.force_login(test_user)
    response = client.get(reverse(URL))
    assert response.status_code == 403


@pytest.mark.django_db
def test_zapytanie_view_staff_without_group_forbidden(client, test_user):
    test_user.is_staff = True
    test_user.save()
    client.force_login(test_user)
    response = client.get(reverse(URL))
    assert response.status_code == 403


@pytest.mark.django_db
def test_zapytanie_view_group_without_staff_forbidden(client, test_user):
    """Staff jest wymagany oprocz przynaleznosci do grupy."""
    group, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    test_user.groups.add(group)
    client.force_login(test_user)
    response = client.get(reverse(URL))
    assert response.status_code == 403


@pytest.mark.django_db
def test_zapytanie_view_wprowadzanie_user_allowed(wprowadzanie_client):
    response = wprowadzanie_client.get(reverse(URL))
    assert response.status_code == 200
    assert "form" in response.context


@pytest.mark.django_db
def test_zapytanie_view_superuser_allowed(superuser_client):
    response = superuser_client.get(reverse(URL))
    assert response.status_code == 200


@pytest.mark.django_db
def test_zapytanie_view_renders_radio_buttons(superuser_client):
    response = superuser_client.get(reverse(URL))
    html = response.content.decode("utf-8")
    assert 'type="radio"' in html
    assert 'value="rekord"' in html
    assert 'value="autor"' in html


@pytest.mark.django_db
def test_zapytanie_view_ikony_modeli(superuser_client):
    """Rekord ma ikonę dokumentu, Autor — osoby (wcześniej oba „torso",
    bo szablon czytał nieistniejące ``radio.choice_value``)."""
    html = superuser_client.get(reverse(URL)).content.decode("utf-8")

    def etykieta(model):
        return html.split(f'value="{model}"')[1].split("</label>")[0]

    assert "fi-page-multiple" in etykieta("rekord")
    assert "fi-torso" not in etykieta("rekord")
    assert "fi-torso" in etykieta("autor")


@pytest.mark.django_db
def test_zapytanie_view_polskie_znaki(superuser_client):
    html = superuser_client.get(reverse(URL)).content.decode("utf-8")
    for tekst in ("Wyszukiwanie rekordów", "Wyjaśnij liczby", "Historia zapytań"):
        assert tekst in html
    for tekst in ("Podglad", "Wyjasnij", "Wyczysc"):
        assert tekst not in html


@pytest.mark.django_db
def test_zapytanie_query_autor_matches(superuser_client):
    baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan")
    baker.make("bpp.Autor", nazwisko="Nowak", imiona="Anna")

    response = superuser_client.get(
        reverse(URL),
        {"model": "autor", "query": 'nazwisko = "Kowalski"'},
    )
    assert response.status_code == 200
    assert response.context["count"] == 1
    assert response.context["error"] is None
    results = list(response.context["results"])
    assert len(results) == 1
    assert results[0].nazwisko == "Kowalski"


@pytest.mark.django_db
def test_zapytanie_query_autor_no_matches(superuser_client):
    baker.make("bpp.Autor", nazwisko="Kowalski")

    response = superuser_client.get(
        reverse(URL),
        {"model": "autor", "query": 'nazwisko = "Nieistnieje"'},
    )
    assert response.status_code == 200
    assert response.context["count"] == 0
    assert response.context["error"] is None


@pytest.mark.django_db
def test_zapytanie_query_invalid_syntax_shows_error(superuser_client):
    response = superuser_client.get(
        reverse(URL),
        {"model": "autor", "query": "this is not valid djangoql !!!"},
    )
    assert response.status_code == 200
    assert response.context["error"]
    assert response.context["count"] is None


@pytest.mark.django_db
def test_zapytanie_query_unknown_field_shows_error(superuser_client):
    response = superuser_client.get(
        reverse(URL),
        {"model": "autor", "query": 'nieistniejace_pole = "x"'},
    )
    assert response.status_code == 200
    assert response.context["error"]


@pytest.mark.django_db
def test_zapytanie_empty_query_renders_form_without_results(superuser_client):
    response = superuser_client.get(reverse(URL), {"model": "autor", "query": ""})
    assert response.status_code == 200
    assert response.context.get("results") is None


@pytest.mark.django_db
def test_zapytanie_query_rekord_uses_correct_model(superuser_client):
    """Radio 'rekord' przelacza queryset na model Rekord, nie Autor."""
    response = superuser_client.get(
        reverse(URL),
        {"model": "rekord", "query": "rok = 1900"},
    )
    assert response.status_code == 200
    assert response.context["error"] is None
    assert response.context["model_key"] == "rekord"
    assert response.context["count"] == 0


@pytest.mark.django_db
def test_zapytanie_default_model_is_rekord(superuser_client):
    response = superuser_client.get(reverse(URL))
    assert response.status_code == 200
    form = response.context["form"]
    assert form.fields["model"].initial == "rekord"


@pytest.mark.parametrize(
    "level,model,desc,query",
    list(_all_examples()),
    ids=lambda v: str(v)[:50] if isinstance(v, str) else str(v),
)
def test_zapytanie_examples_are_valid_djangoql(level, model, desc, query):
    """Kazdy przyklad w EXAMPLES MUSI byc poprawnym DjangoQL.

    DjangoQL grammar (parser.py) nie wspiera unary `not (expr)`; do negacji
    uzywaj `!=`, `!~`, `not in`, `not startswith`, `not endswith`.
    Ten test parsuje skladniowo (bez resolvowania pol — to dziedzina schemy).
    """
    parser = DjangoQLParser()
    try:
        parser.parse(query)
    except DjangoQLParserError as exc:
        pytest.fail(
            f"Bledna skladnia DjangoQL w przykladzie "
            f"(level={level}, model={model}, desc={desc!r}): "
            f"{query!r}\n -> {exc}"
        )


def test_zapytanie_examples_cover_both_models():
    """Sanity check: kazdy poziom ma przyklady dla obu modeli."""
    for level in EXAMPLES:
        models = {g["model"] for g in level["groups"]}
        assert models == {"rekord", "autor"}, (
            f"Level {level['level']} ma niekompletne pokrycie: {models}"
        )
        for group in level["groups"]:
            assert group["items"], (
                f"Level {level['level']} {group['model']}: brak przykladow"
            )


def test_zapytanie_examples_no_unary_not():
    """DjangoQL NIE WSPIERA unary `not (expr)` — wykryjmy regresje."""
    import re

    pattern = re.compile(r"\bnot\s*\(")
    for level, model, desc, query in _all_examples():
        assert not pattern.search(query), (
            f"Unary 'not (...)' znaleziono w przykladzie "
            f"(level={level}, model={model}, desc={desc!r}): {query!r}"
        )


@pytest.mark.django_db
def test_tytul_rel_picker_filters_by_pk():
    from djangoql.queryset import apply_search

    from bpp.models import Autor
    from bpp.models.autor import Tytul
    from bpp.views.zapytanie import BppZapytanieSchema

    # Baseline DB may already contain these titles (tytul.json fixture).
    prof, _ = Tytul.objects.get_or_create(nazwa="profesor", defaults={"skrot": "prof."})
    dr, _ = Tytul.objects.get_or_create(nazwa="doktor", defaults={"skrot": "dr"})
    a1 = baker.make("bpp.Autor", nazwisko="Kowalski", tytul=prof)
    baker.make("bpp.Autor", nazwisko="Nowak", tytul=dr)

    qs = apply_search(
        Autor.objects.all(),
        f'tytul__rel = "profesor [{prof.pk}]"',
        schema=BppZapytanieSchema,
    )
    assert list(qs) == [a1]


@pytest.mark.django_db
def test_tytul_dot_traversal_still_works():
    from djangoql.queryset import apply_search

    from bpp.models import Autor
    from bpp.models.autor import Tytul
    from bpp.views.zapytanie import BppZapytanieSchema

    # Baseline DB may already contain this title (tytul.json fixture).
    prof, _ = Tytul.objects.get_or_create(nazwa="profesor", defaults={"skrot": "prof."})
    a1 = baker.make("bpp.Autor", nazwisko="Kowalski", tytul=prof)

    qs = apply_search(
        Autor.objects.all(), 'tytul.skrot = "prof."', schema=BppZapytanieSchema
    )
    assert list(qs) == [a1]


@pytest.mark.django_db
def test_aktualna_jednostka_rel_picker_filters_by_pk():
    from djangoql.queryset import apply_search

    from bpp.models import Autor, Jednostka
    from bpp.views.zapytanie import BppZapytanieSchema

    j = baker.make(Jednostka, nazwa="Katedra X")
    a1 = baker.make("bpp.Autor", nazwisko="Kowalski", aktualna_jednostka=j)
    baker.make("bpp.Autor", nazwisko="Nowak")

    qs = apply_search(
        Autor.objects.all(),
        f'aktualna_jednostka__rel = "Katedra X [{j.pk}]"',
        schema=BppZapytanieSchema,
    )
    assert list(qs) == [a1]


@pytest.mark.django_db
def test_autor_schema_has_rel_fields_and_keeps_relations():
    from bpp.models import Autor
    from bpp.views.zapytanie import BppZapytanieSchema

    schema = BppZapytanieSchema(Autor)
    fields = schema.models["bpp.autor"]
    assert "tytul__rel" in fields
    assert "aktualna_jednostka__rel" in fields
    assert fields["tytul"].type == "relation"  # trawersacja zachowana


@pytest.mark.django_db
def test_rekord_schema_has_autorzy_rel_pickers():
    from bpp.models.cache import Autorzy, Rekord
    from bpp.views.zapytanie import BppZapytanieSchema

    schema = BppZapytanieSchema(Rekord)
    autorzy_fields = schema.models[schema.model_label(Autorzy)]
    assert "autor__rel" in autorzy_fields
    assert "jednostka__rel" in autorzy_fields
    assert autorzy_fields["autor"].type == "relation"


@pytest.mark.django_db
def test_user_can_use_query_editor_superuser():
    u = baker.make("bpp.BppUser", is_superuser=True, is_staff=False)
    assert user_can_use_query_editor(u) is True


@pytest.mark.django_db
def test_user_can_use_query_editor_staff_in_group():
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=True)
    grp, _ = Group.objects.get_or_create(name=GR_WPROWADZANIE_DANYCH)
    u.groups.add(grp)
    assert user_can_use_query_editor(u) is True


@pytest.mark.django_db
def test_user_can_use_query_editor_plain_logged_in():
    u = baker.make("bpp.BppUser", is_superuser=False, is_staff=False)
    assert user_can_use_query_editor(u) is False


def test_user_can_use_query_editor_anonymous():
    from django.contrib.auth.models import AnonymousUser

    assert user_can_use_query_editor(AnonymousUser()) is False


@pytest.mark.django_db
def test_rekord_autorzy_autor_rel_filters_real_fk():
    from djangoql.queryset import apply_search

    from bpp.models.cache import Rekord
    from bpp.views.zapytanie import BppZapytanieSchema

    qs = apply_search(
        Rekord.objects.all(),
        'autorzy.autor__rel = "X [1]"',
        schema=BppZapytanieSchema,
    )
    sql = str(qs.query).lower()
    assert "autor__rel" not in sql  # remap zadziałał (nie filtruje alt-nazwy)
    assert "autor_id" in sql


@pytest.mark.django_db
def test_zapytanie_view_tytul_rel_picker(superuser_client):
    from bpp.models.autor import Tytul

    prof, _ = Tytul.objects.get_or_create(nazwa="profesor", defaults={"skrot": "prof."})
    baker.make("bpp.Autor", nazwisko="Kowalski", tytul=prof)

    response = superuser_client.get(
        reverse(URL),
        {"model": "autor", "query": f'tytul__rel = "profesor [{prof.pk}]"'},
    )
    assert response.status_code == 200
    assert response.context["error"] is None
    assert response.context["count"] == 1


@pytest.mark.django_db
def test_zapytanie_suggestions_tytul_rel_returns_options(superuser_client):
    from bpp.models.autor import Tytul

    prof, _ = Tytul.objects.get_or_create(nazwa="profesor", defaults={"skrot": "prof."})
    url = reverse("bpp:zapytanie_suggestions", kwargs={"model_key": "autor"})
    response = superuser_client.get(url, {"field": "tytul__rel", "search": "profesor"})
    assert response.status_code == 200
    items = response.json()["items"]
    # djangoql 0.25 renderuje sugestie jako "<etykieta> #<id>" (wcześniej "[id]")
    assert any(f"#{prof.pk}" in item for item in items)


@pytest.mark.django_db
def test_zapytanie_suggestions_autor_rel_dal_smoke(superuser_client):
    baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan")
    url = reverse("bpp:zapytanie_suggestions", kwargs={"model_key": "rekord"})
    response = superuser_client.get(
        url, {"field": "autorzy.autor__rel", "search": "Kowal"}
    )
    assert response.status_code == 200
    assert isinstance(response.json()["items"], list)


@pytest.mark.django_db
def test_zapytanie_zero_results_sets_auto_explain(superuser_client):
    """0 rekordów → strona prosi JS o auto-otwarcie panelu „Wyjaśnij liczby"
    (z podświetlaniem składni); dawny serwerowy panel „dlaczego 0" znika."""
    baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan")
    response = superuser_client.get(
        reverse(URL),
        {"model": "autor", "query": 'nazwisko = "Kowalski" and imiona = "asdfo"'},
    )
    assert response.status_code == 200
    assert response.context["count"] == 0
    html = response.content.decode("utf-8")
    assert '"autoExplain": true' in html
    # stary, nie-podświetlany panel nie jest już renderowany
    assert "Dlaczego 0 wyników" not in html
    assert "zapytanie-breakdown" not in html


@pytest.mark.django_db
def test_zapytanie_with_results_no_auto_explain(superuser_client):
    baker.make("bpp.Autor", nazwisko="Kowalski")
    response = superuser_client.get(
        reverse(URL), {"model": "autor", "query": 'nazwisko = "Kowalski"'}
    )
    assert response.context["count"] == 1
    assert '"autoExplain": false' in response.content.decode("utf-8")


@pytest.mark.django_db
def test_rekord_zrodlo_rel_filters_real_fk():
    from djangoql.queryset import apply_search

    from bpp.models.cache import Rekord
    from bpp.views.zapytanie import BppZapytanieSchema

    qs = apply_search(
        Rekord.objects.all(), 'zrodlo__rel = "X [1]"', schema=BppZapytanieSchema
    )
    sql = str(qs.query).lower()
    assert "zrodlo__rel" not in sql  # remap na realny FK
    assert "zrodlo_id" in sql


@pytest.mark.django_db
def test_rekord_and_autorzy_have_extended_pickers():
    from bpp.models.cache import Autorzy, Rekord
    from bpp.views.zapytanie import BppZapytanieSchema

    schema = BppZapytanieSchema(Rekord)
    rekord_fields = schema.models[schema.model_label(Rekord)]
    for name in (
        "zrodlo__rel",
        "wydawca__rel",
        "konferencja__rel",
        "wydawnictwo_nadrzedne__rel",
        "charakter_formalny__rel",
        "jezyk__rel",
        "typ_kbn__rel",
        "status_korekty__rel",
        "openaccess_licencja__rel",
    ):
        assert name in rekord_fields, name
    assert rekord_fields["zrodlo"].type == "relation"  # trawersacja zachowana

    autorzy_fields = schema.models[schema.model_label(Autorzy)]
    for name in (
        "dyscyplina_naukowa__rel",
        "kierunek_studiow__rel",
        "typ_odpowiedzialnosci__rel",
    ):
        assert name in autorzy_fields, name


@pytest.mark.django_db
def test_zapytanie_suggestions_zrodlo_rel(superuser_client):
    from bpp.models import Zrodlo

    z = baker.make(Zrodlo, nazwa="Nature Reviews Cardiology")
    url = reverse("bpp:zapytanie_suggestions", kwargs={"model_key": "rekord"})
    response = superuser_client.get(url, {"field": "zrodlo__rel", "search": "Nature"})
    assert response.status_code == 200
    items = response.json()["items"]
    assert any(f"#{z.pk}" in item for item in items)


@pytest.mark.django_db
def test_picker_excludes_hidden_records(superuser_client):
    from bpp.models import Jezyk

    widoczny = baker.make(Jezyk, nazwa="ZZTESTwidoczny", widoczny=True)
    ukryty = baker.make(Jezyk, nazwa="ZZTESTukryty", widoczny=False)
    url = reverse("bpp:zapytanie_suggestions", kwargs={"model_key": "rekord"})
    response = superuser_client.get(url, {"field": "jezyk__rel", "search": "ZZTEST"})
    assert response.status_code == 200
    items = response.json()["items"]
    assert any(f"#{widoczny.pk}" in item for item in items)
    assert not any(f"#{ukryty.pk}" in item for item in items)


@pytest.mark.django_db
def test_schema_publication_models_have_pickers():
    """Wspólny BppQLSchema auto-generuje pickery dla modeli publikacji
    (admin Patent/doktorat/habilitacja korzysta z tego samego schematu)."""
    from bpp.djangoql_schema import BppQLSchema
    from bpp.models import Patent, Praca_Doktorska, Praca_Habilitacyjna

    cases = {
        Patent: ["status_korekty__rel", "wydzial__rel"],
        Praca_Doktorska: [
            "autor__rel",
            "promotor__rel",
            "wydawca__rel",
            "jednostka__rel",
        ],
        Praca_Habilitacyjna: ["jednostka__rel", "wydawca__rel", "typ_kbn__rel"],
    }
    for model, expected in cases.items():
        schema = BppQLSchema(model)
        fields = schema.models[schema.model_label(model)]
        for name in expected:
            assert name in fields, f"{model.__name__}: brak {name}"


def test_publication_admins_use_bpp_ql_schema():
    """Adminy publikacji (w tym nowo włączone) mają djangoql_schema = BppQLSchema."""
    from bpp.admin.patent import Patent_Admin
    from bpp.admin.praca_doktorska import Praca_DoktorskaAdmin
    from bpp.admin.praca_habilitacyjna import Praca_HabilitacyjnaAdmin
    from bpp.admin.wydawnictwo_ciagle import Wydawnictwo_CiagleAdmin
    from bpp.admin.wydawnictwo_zwarte import Wydawnictwo_ZwarteAdmin
    from bpp.djangoql_schema import BppQLSchema

    for admin_cls in (
        Patent_Admin,
        Praca_DoktorskaAdmin,
        Praca_HabilitacyjnaAdmin,
        Wydawnictwo_CiagleAdmin,
        Wydawnictwo_ZwarteAdmin,
    ):
        assert admin_cls.djangoql_schema is BppQLSchema, admin_cls.__name__


# === djangoql 0.25 query-UX: format / explain / podświetlanie składni =========


@pytest.mark.django_db
def test_zapytanie_format_endpoint_pretty_prints(superuser_client):
    url = reverse("bpp:zapytanie_format", kwargs={"model_key": "autor"})
    resp = superuser_client.post(url, {"q": 'nazwisko = "Kowalski" and imiona = "Jan"'})
    assert resp.status_code == 200
    formatted = resp.json()["formatted"]
    assert "\n" in formatted  # wieloliniowo, z wcięciami
    assert "nazwisko" in formatted


@pytest.mark.django_db
def test_zapytanie_format_endpoint_empty_query(superuser_client):
    url = reverse("bpp:zapytanie_format", kwargs={"model_key": "autor"})
    resp = superuser_client.post(url, {"q": "   "})
    assert resp.status_code == 200
    assert resp.json() == {"formatted": ""}


@pytest.mark.django_db
def test_zapytanie_format_endpoint_syntax_error_has_location(superuser_client):
    url = reverse("bpp:zapytanie_format", kwargs={"model_key": "autor"})
    resp = superuser_client.post(url, {"q": 'nazwisko = = "x"'})
    assert resp.status_code == 400
    data = resp.json()
    assert data["error"]
    # współrzędne dla czerwonej falki nakładki: błąd składni -> podświetl ogon
    assert data["line"] == 1
    assert data["column"]
    assert data["mark"] == "to_end"


@pytest.mark.django_db
def test_zapytanie_format_endpoint_requires_auth(client):
    url = reverse("bpp:zapytanie_format", kwargs={"model_key": "autor"})
    resp = client.post(url, {"q": 'nazwisko = "x"'})
    assert resp.status_code in (302, 403)


@pytest.mark.django_db
def test_zapytanie_explain_endpoint_returns_tree_with_roles(superuser_client):
    baker.make("bpp.Autor", nazwisko="Kowalski", imiona="Jan")
    url = reverse("bpp:zapytanie_explain", kwargs={"model_key": "autor"})
    resp = superuser_client.post(
        url, {"q": 'nazwisko = "Kowalski" and imiona = "asdfo"'}
    )
    assert resp.status_code == 200
    tree = resp.json()["tree"]
    # AND schodzące do 0 -> rola killer_and (tu kończą się dane)
    assert tree["role"] == "killer_and"
    assert tree["count"] == 0
    # liść "asdfo" nic nie zwraca
    assert any("asdfo" in c["text"] and c["count"] == 0 for c in tree["children"])


@pytest.mark.django_db
def test_zapytanie_explain_endpoint_empty_query(superuser_client):
    url = reverse("bpp:zapytanie_explain", kwargs={"model_key": "autor"})
    resp = superuser_client.post(url, {"q": "  "})
    assert resp.status_code == 200
    assert resp.json() == {"tree": None}


@pytest.mark.django_db
def test_zapytanie_explain_endpoint_unknown_field_has_location(superuser_client):
    url = reverse("bpp:zapytanie_explain", kwargs={"model_key": "autor"})
    resp = superuser_client.post(url, {"q": 'nieistniejace_pole = "x"'})
    assert resp.status_code == 400
    data = resp.json()
    assert data["error"]
    assert data["mark"] == "token"  # nieznane pole -> oznacz ten jeden token


@pytest.mark.django_db
def test_zapytanie_explain_endpoint_unknown_model_404(superuser_client):
    url = reverse("bpp:zapytanie_explain", kwargs={"model_key": "nieznany"})
    resp = superuser_client.post(url, {"q": "rok = 2020"})
    assert resp.status_code == 404


@pytest.mark.django_db
def test_zapytanie_run_syntax_error_sets_error_location(superuser_client):
    response = superuser_client.get(
        reverse(URL), {"model": "autor", "query": 'nazwisko = = "x"'}
    )
    assert response.status_code == 200
    loc = response.context["error_location"]
    assert loc and loc["line"] == 1 and loc["column"] and loc["mark"] == "to_end"


@pytest.mark.django_db
def test_zapytanie_run_unknown_field_sets_error_location(superuser_client):
    response = superuser_client.get(
        reverse(URL), {"model": "autor", "query": 'nieistniejace_pole = "x"'}
    )
    assert response.status_code == 200
    loc = response.context["error_location"]
    assert loc and loc["mark"] == "token"


@pytest.mark.django_db
def test_zapytanie_template_loads_query_ux_assets(superuser_client):
    html = superuser_client.get(reverse(URL)).content.decode("utf-8")
    # prymitywy djangoql 0.25 + spinacz BPP
    assert "highlight" in html  # highlight.js + highlight.css (nakładka)
    assert "multiline" in html  # multiline.js (Shift+Enter)
    assert "zapytanie.js" in html or "zapytanie." in html
    # wyspa konfiguracyjna + przyciski Format/Explain + panel rozbicia
    assert 'id="zapytanie-config"' in html
    assert 'id="zapytanie-format"' in html
    assert 'id="zapytanie-explain"' in html
    assert 'id="zapytanie-explain-panel"' in html


@pytest.mark.django_db
def test_wykonaj_zapytanie_zwraca_queryset(wydawnictwo_ciagle, denorms):
    from bpp.views.zapytanie import wykonaj_zapytanie

    denorms.flush()
    wynik = wykonaj_zapytanie("rekord", f"rok = {wydawnictwo_ciagle.rok}")

    assert wynik.error is None
    assert wynik.queryset.count() == 1


@pytest.mark.django_db
def test_wykonaj_zapytanie_zwraca_blad_z_lokalizacja():
    from bpp.views.zapytanie import wykonaj_zapytanie

    wynik = wykonaj_zapytanie("rekord", "rok ===")

    assert wynik.queryset is None
    assert wynik.error
    assert wynik.error_location["line"] >= 1


@pytest.mark.django_db
def test_wykonaj_zapytanie_dedupuje_po_relacji_do_wielu(
    wydawnictwo_ciagle, autor_jan_nowak, jednostka, jednostka_podrzedna, denorms
):
    """Filtr po autorach mnoży wiersze rekordu — distinct() musi je zwinąć.

    Ten sam autor przypisany DWA razy (raz na jednostkę) daje dwa wiersze
    ``Wydawnictwo_Ciagle_Autor`` dopasowane do filtra — bez tego JOIN po
    ``autorzy`` zwróciłby jeden wiersz nawet bez ``.distinct()`` i test nie
    chroniłby przed niczym.
    """
    from bpp.views.zapytanie import wykonaj_zapytanie

    # Drugie wpisanie tego samego autora na ten sam rekord wymaga innego
    # typ_odpowiedzialnosci_skrot — (rekord, autor, typ_odpowiedzialnosci)
    # jest unique_together (Wydawnictwo_Ciagle.Meta), inaczej IntegrityError.
    wydawnictwo_ciagle.dodaj_autora(autor_jan_nowak, jednostka)
    wydawnictwo_ciagle.dodaj_autora(
        autor_jan_nowak, jednostka_podrzedna, typ_odpowiedzialnosci_skrot="red."
    )
    denorms.flush()
    wynik = wykonaj_zapytanie("rekord", 'autorzy.autor.nazwisko = "Nowak"')

    assert wynik.queryset.count() == 1


def _laduje_skrypt(js, nazwa_pliku):
    """Czy lista mediów admina ładuje plik JS o tej nazwie?

    Django 6.1 renderuje ``str(Script(...))`` przez staticfiles storage, więc
    przy ``ManifestStaticFilesStorage`` w URL-u ląduje content-hash
    (``highlight.js`` → ``highlight.f65f9cbe99ea.js``). Do 6.0 ``str()``
    zwracał ścieżkę bez hasha, dlatego gołe ``"highlight.js" in str(p)``
    działało. Dopasowujemy nazwę tolerując wstawiony hash — sprawdzamy to,
    co realnie trafia do strony, ale bez przywiązania do cache-bustingu.
    """
    trzon, _, rozszerzenie = nazwa_pliku.rpartition(".")
    wzorzec = re.compile(
        rf"{re.escape(trzon)}(\.[0-9a-f]{{8,}})?\.{re.escape(rozszerzenie)}"
    )
    return any(wzorzec.search(str(p)) for p in js)


def test_admin_djangoql_highlight_loaded():
    """Adminy z BppDjangoQLSearchMixin ładują nakładkę podświetlania + skrypt
    falki błędu (przez własne ``media``, nie wbudowane ``djangoql_highlight``)."""
    from django.contrib import admin as dj_admin

    from bpp.admin.autor import AutorAdmin
    from bpp.admin.wydawnictwo_ciagle import Wydawnictwo_CiagleAdmin
    from bpp.admin.zrodlo import ZrodloAdmin
    from bpp.models import Autor, Wydawnictwo_Ciagle, Zrodlo

    for admin_cls, model in (
        (ZrodloAdmin, Zrodlo),
        (AutorAdmin, Autor),
        (Wydawnictwo_CiagleAdmin, Wydawnictwo_Ciagle),
    ):
        js = list(admin_cls(model, dj_admin.site).media._js)
        assert _laduje_skrypt(js, "highlight.js"), (admin_cls.__name__, js)
        assert _laduje_skrypt(js, "djangoql-admin.js"), (
            admin_cls.__name__,
            js,
        )


@pytest.mark.django_db
def test_zapytanie_przyklady_audytu_dla_kazdego_okresu_ewaluacji():
    """Audyt ewaluacyjny jest w pomocy dla KAŻDEGO okresu ewaluacji z bazy
    (stary i nowy okres), a zapytania są poprawnym DjangoQL."""
    from bpp.views.zapytanie import examples_z_okresami
    from ewaluacja_common.models import OkresEwaluacji

    poziom = next(level for level in examples_z_okresami() if level["level"] == 3)
    rekord = next(g for g in poziom["groups"] if g["model"] == "rekord")
    audyty = [(d, q) for d, q in rekord["items"] if d.startswith("Audyt ewaluacyjny")]

    okresy = list(OkresEwaluacji.objects.all())
    assert {(o.rok_od, o.rok_do) for o in okresy} >= {(2022, 2025), (2026, 2030)}
    assert len(audyty) == len(okresy)
    for okres, (desc, query) in zip(okresy, audyty, strict=True):
        assert f"w okresie {okres}" in desc
        lata = ", ".join(str(rok) for rok in okres.lata)
        assert f"rok in ({lata})" in query
        DjangoQLParser().parse(query)

    # Statyczne EXAMPLES nie mają lat okresu na sztywno.
    assert not any(d.startswith("Audyt ewaluacyjny") for *_x, d, _q in _all_examples())


@pytest.mark.django_db
def test_zapytanie_strona_pokazuje_przyklady_obu_okresow(superuser_client):
    response = superuser_client.get(reverse(URL))
    tresc = response.content.decode()
    assert "w okresie 2022–2025, min. 70 pkt" in tresc
    assert "w okresie 2026–2030, min. 70 pkt" in tresc
    assert "rok in (2026, 2027, 2028, 2029, 2030)" in tresc


@pytest.mark.django_db
def test_zapytanie_bez_oznaczenia_beta(superuser_client):
    """Strona nie jest już „beta” / „podglądem technologicznym”, a kolorem
    wypełniony jest tylko przycisk „Szukaj” — reszta jest obrysowana."""
    tresc = superuser_client.get(reverse(URL)).content.decode("utf-8")
    assert "beta-badge" not in tresc
    assert "Podgląd technologiczny" not in tresc

    strona = tresc[tresc.index('zapytanie-strona">') :]
    formularz = strona[: strona.index("</form>")]
    przyciski = re.findall(r'class="(button [^"]*)"', formularz)
    assert len(przyciski) == 6  # Rekord, Autor, Szukaj + trzy pomocnicze
    assert [p for p in przyciski if "hollow" not in p] == ["button primary"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "z_ai, query, jest",
    [
        ({"model": "rekord", "query": "rok > 0"}, "rok > 0", True),
        ({"model": "rekord", "query": "rok > 0"}, "rok > 1", False),
        ({"model": "autor", "query": "rok > 0"}, "rok > 0", False),
        ({"model": "rekord", "query": "rok = 1500"}, "rok = 1500", False),
        (None, "rok > 0", False),
    ],
    ids=["od AI", "zmienione", "inny model", "bez wyników", "wpisane ręcznie"],
)
def test_ramka_do_skopiowania_tylko_przy_zapytaniu_od_ai(
    admin_client, wydawnictwo_ciagle, denorms, z_ai, query, jest
):
    denorms.flush()
    if z_ai:
        sesja = admin_client.session
        sesja[SESJA_ZAPYTANIE_AI] = z_ai
        sesja.save()
    strona = admin_client.get(
        reverse("bpp:zapytanie"), {"model": "rekord", "query": query}
    ).content.decode()
    assert ("data-zapytanie-z-ai" in strona) is jest
