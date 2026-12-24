"""GlitchTip BPP-44: „Pokaż na stronie” dla artykułu (siteblog.Article).

``Article.get_absolute_url()`` z pakietu django-site-blog reversuje
``siteblog:article-detail``, a BPP nie montował ``siteblog.urls`` — kliknięcie
„Pokaż na stronie” w module redagowania kończyło się błędem 500
(``NoReverseMatch: 'siteblog' is not a registered namespace``). Artykuły BPP
pokazuje na stronie uczelni (``bpp:browse_artykul``), więc adres
``siteblog:article-detail`` przekierowuje właśnie tam.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from model_bakery import baker
from siteblog.models import Article


def _artykul(sites=(), status=Article.STATUS.published, slug="nowy-artykul"):
    article = baker.make(
        Article,
        title="Nowy artykuł",
        slug=slug,
        article_body="Treść",
        status=status,
    )
    article.sites.set(sites)
    return article


@pytest.mark.django_db
def test_pokaz_na_stronie_artykul_bez_bledu(admin_client, uczelnia):
    article = _artykul()
    ct = ContentType.objects.get_for_model(Article)
    url = reverse("admin:view_on_site", args=[ct.pk, article.pk])

    res = admin_client.get(url, follow=True)

    assert res.status_code == 200
    assert res.redirect_chain[-1][0] == reverse(
        "bpp:browse_artykul", args=[uczelnia.slug, article.slug]
    )
    assert "Nowy artykuł" in res.content.decode()


@pytest.mark.django_db
def test_artykul_szkic_prowadzi_do_edycji(admin_client, uczelnia):
    article = _artykul(status=Article.STATUS.draft)
    assert article.get_absolute_url() == reverse(
        "admin:siteblog_article_change", args=[article.pk]
    )


@pytest.mark.django_db
def test_artykul_na_stronie_biezacej_uczelni(
    client, uczelnia1, uczelnia2, site1, site2, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    article = _artykul(sites=[site1, site2])

    res = client.get(article.get_absolute_url(), HTTP_HOST=site2.domain)

    assert res.status_code == 302
    assert res["Location"] == reverse(
        "bpp:browse_artykul", args=[uczelnia2.slug, article.slug]
    )


@pytest.mark.django_db
def test_artykul_innej_uczelni_prowadzi_do_jej_strony(
    client, uczelnia1, uczelnia2, site1, site2, settings
):
    settings.ALLOWED_HOSTS = ["*"]
    article = _artykul(sites=[site1])

    res = client.get(article.get_absolute_url(), HTTP_HOST=site2.domain)

    assert res.status_code == 302
    assert res["Location"] == reverse(
        "bpp:browse_artykul", args=[uczelnia1.slug, article.slug]
    )


@pytest.mark.django_db
def test_artykul_nieopublikowany_404(client, uczelnia):
    article = _artykul(status=Article.STATUS.draft)
    url = reverse("siteblog:article-detail", args=[article.slug])
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_artykul_nieistniejacy_404(client, uczelnia):
    url = reverse("siteblog:article-detail", args=["nie-ma-takiego"])
    assert client.get(url).status_code == 404
