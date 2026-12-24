"""Każdy admin z licznikami przy filtrach ma adres licznika (GlitchTip BPP-51).

Licznik dodaje ``DynamicAdminFilterMixin.get_urls``. Gdy w MRO przed nim
stoi ``admin.ModelAdmin`` (np. przez bazę ``RestrictDeletionToAdministracjaGroupAdmin``
zamiast mixina), ``ModelAdmin.get_urls`` nie woła ``super()``, adres nie
powstaje, a każde otwarcie listy kończy się ``NoReverseMatch`` w logach
i pustymi licznikami.
"""

from django.contrib import admin
from django.urls import NoReverseMatch, reverse


def test_admin_z_licznikami_filtrow_ma_adres_licznika():
    bez_adresu = []
    for model, model_admin in admin.site._registry.items():
        if not getattr(model_admin, "dynamic_filter_counts_enable", False):
            continue
        meta = model._meta
        try:
            reverse(f"admin:{meta.app_label}_{meta.model_name}_filter_count")
        except NoReverseMatch:
            bez_adresu.append(meta.label)

    assert bez_adresu == []
