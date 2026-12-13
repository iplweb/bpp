"""Szkic artykułu z Aktualności nie może wyciec przez ``bpp:browse_artykul``.

Lista na stronie uczelni pokazuje tylko opublikowane artykuły, ale widok
szczegółu kiedyś nie sprawdzał statusu — kto znał slug, czytał szkic.
"""

from datetime import timedelta

import pytest
from cacheops import invalidate_all
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from siteblog.models import Article

TRESC = "Tajna treść szkicu"


def _artykul(uczelnia, **kwargs):
    kwargs.setdefault("status", Article.STATUS.published)
    kwargs.setdefault("slug", "artykul-testowy")
    a = Article.objects.create(title="Tytuł", article_body=TRESC, **kwargs)
    a.sites.set([uczelnia.site])
    invalidate_all()
    return a


def _url(uczelnia, artykul):
    return reverse("bpp:browse_artykul", args=(uczelnia.slug, artykul.slug))


@pytest.fixture
def redaktor(django_user_model):
    """Zwykły użytkownik (nie superuser) z uprawnieniem do edycji artykułów."""
    user = baker.make(django_user_model, is_staff=True, is_superuser=False)
    user.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="siteblog", codename="change_article"
        )
    )
    return user


@pytest.mark.django_db
def test_artykul_szkic_anonim_404(client, uczelnia):
    a = _artykul(uczelnia, status=Article.STATUS.draft)
    res = client.get(_url(uczelnia, a))
    assert res.status_code == 404
    assert TRESC.encode() not in res.content


@pytest.mark.django_db
def test_artykul_z_przyszla_data_anonim_404(client, uczelnia):
    a = _artykul(uczelnia, published_on=timezone.now() + timedelta(days=3))
    res = client.get(_url(uczelnia, a))
    assert res.status_code == 404

    # Ani na liście aktualności na stronie uczelni.
    res = client.get(reverse("bpp:browse_uczelnia", args=(uczelnia.slug,)))
    assert TRESC.encode() not in res.content


@pytest.mark.django_db
def test_artykul_szkic_zalogowany_bez_uprawnien_404(client, uczelnia, normal_django_user):
    a = _artykul(uczelnia, status=Article.STATUS.draft)
    client.force_login(normal_django_user)
    assert client.get(_url(uczelnia, a)).status_code == 404


@pytest.mark.django_db
def test_artykul_szkic_redaktor_200(client, uczelnia, redaktor):
    a = _artykul(uczelnia, status=Article.STATUS.draft)
    client.force_login(redaktor)
    res = client.get(_url(uczelnia, a))
    assert res.status_code == 200
    assert TRESC in res.content.decode()
    assert "niewidoczny dla odwiedzających" in res.content.decode()


@pytest.mark.django_db
def test_artykul_szkic_superuser_200(admin_client, uczelnia):
    a = _artykul(uczelnia, published_on=timezone.now() + timedelta(days=3))
    res = admin_client.get(_url(uczelnia, a))
    assert res.status_code == 200
    assert TRESC in res.content.decode()


@pytest.mark.django_db
def test_artykul_szkic_redaktor_nie_zatruwa_cache_anonima(client, uczelnia, redaktor):
    """Podgląd redaktora nie może trafić do cache'u, który dostanie anonim."""
    a = _artykul(uczelnia, status=Article.STATUS.draft)
    client.force_login(redaktor)
    assert client.get(_url(uczelnia, a)).status_code == 200
    client.logout()
    assert client.get(_url(uczelnia, a)).status_code == 404


@pytest.mark.django_db
def test_artykul_opublikowany_anonim_200(client, uczelnia):
    a = _artykul(uczelnia)
    res = client.get(_url(uczelnia, a))
    assert res.status_code == 200
    assert TRESC in res.content.decode()
    assert "niewidoczny dla odwiedzających" not in res.content.decode()
