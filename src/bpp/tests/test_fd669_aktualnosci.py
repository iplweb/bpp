"""FD 669: aktualności w wersji angielskiej (django-site-blog >= 0.3).

Artykuł ma język, opcjonalne tłumaczenie (tytuł, własny slug, treść)
i przełącznik „Pokazuj w innych językach, gdy brak tłumaczenia”.
"""

import pytest
from cacheops import invalidate_all
from django.conf import settings
from django.contrib.auth.models import Group
from django.urls import reverse
from siteblog.models import Article, ArticleTranslation


def _artykul(uczelnia, slug="nowosc", tytul="Nowość PL", **kwargs):
    kwargs.setdefault("status", Article.STATUS.published)
    a = Article.objects.create(
        title=tytul, slug=slug, article_body=f"Treść {slug}", **kwargs
    )
    a.sites.set([uczelnia.site])
    invalidate_all()
    return a


def _tlumaczenie(artykul, slug="news", tytul="News EN"):
    t = ArticleTranslation.objects.create(
        article=artykul,
        language="en",
        title=tytul,
        slug=slug,
        article_body=f"Body {slug}",
    )
    invalidate_all()
    return t


def _get(client, url, jezyk):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = jezyk
    return client.get(url)


def _strona_glowna(uczelnia):
    return reverse("bpp:browse_uczelnia", args=(uczelnia.slug,))


def _url(uczelnia, slug):
    return reverse("bpp:browse_artykul", args=(uczelnia.slug, slug))


@pytest.mark.django_db
def test_lista_aktualnosci_wg_jezyka(client, uczelnia):
    oba = _artykul(uczelnia, slug="oba", tytul="Dla obu")
    _artykul(uczelnia, slug="tylko-pl", tytul="Tylko PL", show_untranslated=False)
    _artykul(
        uczelnia,
        slug="only-en",
        tytul="Only EN",
        language="en",
        show_untranslated=False,
    )
    _tlumaczenie(oba, slug="for-both", tytul="For both EN")

    pl = _get(client, _strona_glowna(uczelnia), "pl").content.decode()
    assert "Dla obu" in pl and "Tylko PL" in pl
    assert "Only EN" not in pl and "For both EN" not in pl

    en = _get(client, _strona_glowna(uczelnia), "en").content.decode()
    assert "For both EN" in en and "Only EN" in en
    assert "Tylko PL" not in en and "Dla obu" not in en
    # Link w wersji angielskiej prowadzi pod angielski slug.
    assert _url(uczelnia, "for-both") in en


@pytest.mark.django_db
def test_artykul_bez_tlumaczenia_pokazany_po_polsku_w_en(client, uczelnia):
    _artykul(uczelnia)
    res = _get(client, _url(uczelnia, "nowosc"), "en")
    assert res.status_code == 200
    assert "Nowość PL" in res.content.decode()


@pytest.mark.django_db
def test_artykul_tylko_pl_ukryty_w_en(client, uczelnia):
    _artykul(uczelnia, show_untranslated=False)
    assert _get(client, _url(uczelnia, "nowosc"), "en").status_code == 404
    assert _get(client, _url(uczelnia, "nowosc"), "pl").status_code == 200


@pytest.mark.django_db
def test_slug_innej_wersji_przekierowuje(client, uczelnia):
    a = _artykul(uczelnia)
    _tlumaczenie(a)

    res = _get(client, _url(uczelnia, "nowosc"), "en")
    assert res.status_code == 302
    assert res["Location"] == _url(uczelnia, "news")

    res = _get(client, _url(uczelnia, "news"), "en")
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "News EN" in tresc and "Body news" in tresc

    res = _get(client, _url(uczelnia, "news"), "pl")
    assert res.status_code == 302
    assert res["Location"] == _url(uczelnia, "nowosc")


@pytest.mark.django_db
def test_przekierowanie_z_adresu_siteblog_na_slug_w_jezyku(client, uczelnia):
    a = _artykul(uczelnia)
    _tlumaczenie(a)
    res = _get(client, reverse("siteblog:article-detail", args=("news",)), "pl")
    assert res.status_code == 302
    # Najpierw przekierowanie na stronę uczelni (slug PL w wersji polskiej).
    assert res["Location"] == _url(uczelnia, "nowosc")


@pytest.mark.django_db
def test_zmiana_tlumaczenia_odswieza_strone_glowna(client, uczelnia):
    a = _artykul(uczelnia)
    t = _tlumaczenie(a)
    assert "News EN" in _get(client, _strona_glowna(uczelnia), "en").content.decode()
    t.title = "Updated news"
    t.save()  # bez invalidate_all(): unieważnia sygnał
    assert (
        "Updated news" in _get(client, _strona_glowna(uczelnia), "en").content.decode()
    )


@pytest.mark.django_db
def test_grupa_web_moze_edytowac_tlumaczenia():
    from bpp.system import odtworz_grupy

    odtworz_grupy()
    kody = set(
        Group.objects.get(name="web").permissions.values_list("codename", flat=True)
    )
    assert {
        "add_articletranslation",
        "change_articletranslation",
        "delete_articletranslation",
    } <= kody


@pytest.mark.django_db
def test_panel_artykulu_ma_tlumaczenia(admin_client):
    res = admin_client.get(reverse("admin:siteblog_article_add"))
    assert res.status_code == 200
    tresc = res.content.decode()
    assert "translations-TOTAL_FORMS" in tresc
    assert "Pokazuj w innych językach, gdy brak tłumaczenia" in tresc


@pytest.mark.django_db
def test_strona_glowna_przekazuje_jezyk_do_kontekstu(client, uczelnia, monkeypatch):
    """Kontekst strony głównej jest zapamiętywany z językiem w kluczu — bez
    niego „/” mogło pokazać aktualności w języku poprzedniego gościa. (Testy
    mają wyłączone cacheops, więc sprawdzamy argument, nie sam cache)."""
    from bpp.views import browse

    jezyki = []
    oryginal = browse.get_uczelnia_context_data

    def podgladaj(*args, **kwargs):
        jezyki.append(kwargs.get("jezyk"))
        return oryginal(*args, **kwargs)

    monkeypatch.setattr(browse, "get_uczelnia_context_data", podgladaj)

    assert _get(client, "/", "pl").status_code == 200
    assert _get(client, "/", "en").status_code == 200
    assert jezyki == ["pl", "en"]
