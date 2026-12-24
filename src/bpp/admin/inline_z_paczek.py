"""Inline'y z zewnętrznych paczek (siteblog, taggit) poprawione pod Django 6.1.

Bez tego usunięcie wiersza i dodanie w jego miejsce nowego w jednym zapisie
(np. tłumaczenia artykułu w tym samym języku) odrzuca walidacja constraintu —
patrz ``bpp.util.constrainty_inline``. Usuń, gdy paczki poradzą sobie z tym same.
"""

from django import forms
from django.contrib import admin
from siteblog.admin import (
    ArticleAdmin,
    ArticleTranslationForm,
    ArticleTranslationFormSet,
    ArticleTranslationInline,
)
from siteblog.models import Article
from taggit.admin import TagAdmin, TaggedItemInline
from taggit.models import Tag

from ..util.constrainty_inline import (
    ConstraintyInlineFormMixin,
    ConstraintyInlineFormSetMixin,
)


class BppArticleTranslationForm(ConstraintyInlineFormMixin, ArticleTranslationForm):
    pass


class BppArticleTranslationFormSet(
    ConstraintyInlineFormSetMixin, ArticleTranslationFormSet
):
    pass


class BppArticleTranslationInline(ArticleTranslationInline):
    form = BppArticleTranslationForm
    formset = BppArticleTranslationFormSet


class TaggedItemForm(ConstraintyInlineFormMixin, forms.ModelForm):
    pass


class TaggedItemFormSet(ConstraintyInlineFormSetMixin, forms.BaseInlineFormSet):
    pass


class BppTaggedItemInline(TaggedItemInline):
    form = TaggedItemForm
    formset = TaggedItemFormSet


admin.site.unregister([Article, Tag])


@admin.register(Article)
class BppArticleAdmin(ArticleAdmin):
    inlines = [BppArticleTranslationInline]


@admin.register(Tag)
class BppTagAdmin(TagAdmin):
    inlines = [BppTaggedItemInline]
