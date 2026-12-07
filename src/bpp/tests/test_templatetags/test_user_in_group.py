"""Filtr ``has_group``: anonim od razu dostaje False, bez zapytania."""

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.template import Context, Template
from model_bakery import baker

from bpp.templatetags.user_in_group import has_group


@pytest.mark.django_db
def test_has_group_anonim_bez_zapytan(django_assert_num_queries):
    with django_assert_num_queries(0):
        assert has_group(AnonymousUser(), "wprowadzanie danych") is False


@pytest.mark.django_db
def test_has_group_w_warunku_szablonu_dla_anonima():
    szablon = Template(
        "{% load user_in_group %}"
        '{% if user.is_superuser or user|has_group:"wprowadzanie danych" %}'
        "TAK{% else %}NIE{% endif %}"
    )
    assert szablon.render(Context({"user": AnonymousUser()})) == "NIE"


@pytest.mark.django_db
def test_has_group_zalogowany():
    grupa = Group.objects.create(name="testowa grupa")
    user = baker.make("bpp.BppUser")
    assert has_group(user, "testowa grupa") is False

    user = type(user).objects.get(pk=user.pk)  # świeże cached_groups
    user.groups.add(grupa)
    assert has_group(user, "testowa grupa") is True
