"""FD 669: tłumaczenia tekstów interfejsu wpisywane w panelu (``Tlumaczenie``).

Wpis z bazy ma pierwszeństwo przed katalogiem ``locale/en``; działa dla
``gettext``, ``{% translate %}``, ``{% blocktranslate %}`` (ze zmiennymi
i liczbą mnogą) i dla tekstów JS. Słownik trzymany w procesie, odświeżany
po zmianie (wersja w cache), bez zapytań SQL przy kolejnych renderach.
"""

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.template import Context, Template
from django.urls import reverse
from django.utils import translation

from bpp import tlumaczenia_z_bazy
from bpp.models import Tlumaczenie
from django_bpp.jezyk import jezyk_do_klucza_cache

LOCMEM = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


@pytest.fixture(autouse=True)
def czysty_stan():
    tlumaczenia_z_bazy.wyczysc_stan_procesu()
    yield
    tlumaczenia_z_bazy.wyczysc_stan_procesu()


@pytest.fixture
def cache_locmem(settings):
    """Prawdziwy cache (w testach domyślnie jest ``DummyCache``)."""
    settings.CACHES = {**settings.CACHES, **LOCMEM}
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def _po_angielsku(szablon, **kontekst):
    tlumaczenia_z_bazy.odswiez(wymus=True)
    with translation.override("en"):
        return Template("{% load i18n %}" + szablon).render(Context(kontekst))


@pytest.mark.django_db
def test_baza_wygrywa_z_po():
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Latest articles"
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Newest papers"
    )
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Newest papers"
    tlumaczenia_z_bazy.odswiez(wymus=True)
    with translation.override("en"):
        assert translation.gettext("Najnowsze artykuły") == "Newest papers"
    # Po polsku bez zmian.
    with translation.override("pl"):
        assert translation.gettext("Najnowsze artykuły") == "Najnowsze artykuły"


@pytest.mark.django_db
def test_zmiana_widoczna_bez_restartu():
    wpis = Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Newest papers"
    )
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Newest papers"
    wpis.tlumaczenie_en = "Most recent papers"
    wpis.save()
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == (
        "Most recent papers"
    )
    wpis.delete()
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Latest articles"


@pytest.mark.django_db
def test_nieaktywne_nie_dziala():
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły",
        tlumaczenie_en="Newest papers",
        aktywne=False,
    )
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Latest articles"


@pytest.mark.django_db
def test_zmienna_zachowana_w_blocktranslate():
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Raport za rok %(rok)s", tlumaczenie_en="Annual report %(rok)s"
    )
    wynik = _po_angielsku(
        "{% blocktranslate %}Raport za rok {{ rok }}{% endblocktranslate %}",
        rok=2024,
    )
    assert wynik == "Annual report 2024"


@pytest.mark.django_db
def test_liczba_mnoga():
    Tlumaczenie.objects.create(
        tekst_zrodlowy="%(liczba)s książka",
        tlumaczenie_en="%(liczba)s volume",
        tlumaczenie_en_mnoga="%(liczba)s volumes",
    )
    szablon = (
        "{% blocktranslate count liczba=n %}{{ liczba }} książka"
        "{% plural %}{{ liczba }} książki{% endblocktranslate %}"
    )
    assert _po_angielsku(szablon, n=1) == "1 volume"
    assert _po_angielsku(szablon, n=5) == "5 volumes"


@pytest.mark.django_db
def test_tylko_forma_pojedyncza_zostawia_mnoga_z_po():
    Tlumaczenie.objects.create(
        tekst_zrodlowy="%(liczba)s książka", tlumaczenie_en="%(liczba)s volume"
    )
    tlumaczenia_z_bazy.odswiez(wymus=True)
    with translation.override("en"):
        assert (
            translation.ngettext("%(liczba)s książka", "%(liczba)s książki", 1)
            == "%(liczba)s volume"
        )
        assert (
            translation.ngettext("%(liczba)s książka", "%(liczba)s książki", 3)
            == "%(liczba)s books"
        )


@pytest.mark.django_db
def test_drugi_render_bez_zapytan_sql(django_assert_num_queries, cache_locmem):
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Newest papers"
    )
    szablon = Template('{% load i18n %}{% translate "Najnowsze artykuły" %}')
    with django_assert_num_queries(1):
        tlumaczenia_z_bazy.odswiez(wymus=True)
    with django_assert_num_queries(0), translation.override("en"):
        assert szablon.render(Context()) == "Newest papers"
        tlumaczenia_z_bazy.odswiez()
        assert szablon.render(Context()) == "Newest papers"
    # Inny proces (pusty słownik procesu): słownik z cache, bez bazy.
    tlumaczenia_z_bazy.wyczysc_stan_procesu()
    with django_assert_num_queries(0), translation.override("en"):
        tlumaczenia_z_bazy.odswiez(wymus=True)
        assert szablon.render(Context()) == "Newest papers"


@pytest.mark.django_db
def test_zmiana_w_innym_procesie_przez_wersje_w_cache(cache_locmem):
    wpis = Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Newest papers"
    )
    tlumaczenia_z_bazy.odswiez(wymus=True)
    wersja_przed = tlumaczenia_z_bazy.wersja()
    # Zapis „w innym procesie”: zmienia wersję w cache.
    Tlumaczenie.objects.filter(pk=wpis.pk).update(tlumaczenie_en="Fresh papers")
    tlumaczenia_z_bazy.uniewaznij()
    tlumaczenia_z_bazy.odswiez(wymus=True)
    assert tlumaczenia_z_bazy.wersja() != wersja_przed
    with translation.override("en"):
        assert translation.gettext("Najnowsze artykuły") == "Fresh papers"
        assert jezyk_do_klucza_cache() == f"en-{tlumaczenia_z_bazy.wersja()}"


@pytest.mark.django_db
def test_tlumaczenie_escapowane():
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Papers & <b>news</b>"
    )
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == (
        "Papers &amp; &lt;b&gt;news&lt;/b&gt;"
    )


def test_walidacja_zmiennych_i_znacznikow():
    with pytest.raises(ValidationError) as blad:
        Tlumaczenie(
            tekst_zrodlowy="Raport za rok %(rok)s", tlumaczenie_en="Report %(lata)s"
        ).clean()
    assert "tlumaczenie_en" in blad.value.message_dict
    with pytest.raises(ValidationError):
        Tlumaczenie(
            tekst_zrodlowy="Najnowsze artykuły",
            tlumaczenie_en='<img src=x onerror="alert(1)">',
        ).clean()
    # Znaczniki z tekstu źródłowego są dozwolone.
    Tlumaczenie(
        tekst_zrodlowy="Wersja <strong>%(w)s</strong>",
        tlumaczenie_en="Version <strong>%(w)s</strong>",
    ).clean()


@pytest.mark.django_db
def test_strona_po_angielsku_z_tlumaczeniem_z_panelu(client, uczelnia):
    Tlumaczenie.objects.create(tekst_zrodlowy="szukaj", tlumaczenie_en="find FD669")
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    tresc = client.get("/", follow=True).content.decode("utf-8")
    assert "find FD669" in tresc
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "pl"
    assert "find FD669" not in client.get("/", follow=True).content.decode("utf-8")


@pytest.mark.django_db
def test_teksty_js_trafiaja_na_strone(client, uczelnia):
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Skopiowano", tlumaczenie_en="Copied FD669"
    )
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    tresc = client.get("/", follow=True).content.decode("utf-8")
    assert 'id="bpp-tlumaczenia-z-panelu"' in tresc
    assert "Copied FD669" in tresc
    assert "tlumaczenia-z-panelu" in tresc.split('id="bpp-tlumaczenia-z-panelu"')[1]


@pytest.mark.django_db
def test_admin_lista_dodawanie_i_teksty_bez_tlumaczenia(admin_client):
    Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Newest papers"
    )
    lista = admin_client.get(reverse("admin:bpp_tlumaczenie_changelist"))
    assert lista.status_code == 200
    assert "Newest papers" in lista.content.decode("utf-8")

    dodaj = admin_client.get(
        reverse("admin:bpp_tlumaczenie_add") + "?tekst_zrodlowy=Najnowsze+artyku%C5%82y"
    )
    tresc = dodaj.content.decode("utf-8")
    assert 'list="bpp-teksty-katalogu"' in tresc
    assert '<datalist id="bpp-teksty-katalogu">' in tresc
    assert 'value="Najnowsze artykuły"' in tresc

    bez = admin_client.get(reverse("admin:bpp_tlumaczenie_bez_tlumaczenia"))
    assert bez.status_code == 200
    assert "Dodaj tłumaczenie" in bez.content.decode("utf-8")


@pytest.mark.django_db
def test_admin_akcja_wylacz(admin_client):
    wpis = Tlumaczenie.objects.create(
        tekst_zrodlowy="Najnowsze artykuły", tlumaczenie_en="Newest papers"
    )
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Newest papers"
    admin_client.post(
        reverse("admin:bpp_tlumaczenie_changelist"),
        {"action": "wylacz", "_selected_action": [wpis.pk]},
    )
    wpis.refresh_from_db()
    assert wpis.aktywne is False
    assert _po_angielsku('{% translate "Najnowsze artykuły" %}') == "Latest articles"
