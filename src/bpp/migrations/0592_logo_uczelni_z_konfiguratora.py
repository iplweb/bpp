"""FD#746: logo uczelni na pasku menu nie siedzi już w ustawieniach motywu.

Konfigurator wyglądu trzymał je w konfigu jako data URL (``logo_uczelni``)
i wysyłał przy każdym „Zastosuj”, „Zapisz” i przymiarce — żądania po
kilkaset KB odrzucał WAF. Teraz logo bierze się z ``Uczelnia`` (``logo_svg``,
a bez niego ``logo_www``), a motyw ma tylko przełącznik
``logo_uczelni_na_pasku``.

Migracja:

- przenosi logo z zastosowanego motywu (a bez niego z zapisanego roboczo,
  z historii albo z motywów zapisanych pod nazwą) do pola uczelni — SVG do
  ``logo_svg``, bitmapę do ``logo_www``. Nie nadpisuje plików wgranych
  wcześniej w module redagowania: wtedy na pasku będzie logo z redagowania,
- we wszystkich konfigach (zastosowany, roboczy, historia, zapisane)
  zamienia ``logo_uczelni`` / ``logo_uczelni_szerokosc`` na
  ``logo_uczelni_na_pasku``.

Zastosowany CSS się nie zmienia: do ponownego „Zastosuj” (albo
``odswiez_motywy``) pasek pokazuje logo wkompilowane w CSS.
"""

import base64
import binascii
import re

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import migrations

RE_DATA_URL = re.compile(
    r"^data:image/(png|jpeg|webp|gif|svg\+xml);base64,([A-Za-z0-9+/=]+)$"
)
ROZSZERZENIA = {
    "png": ".png",
    "jpeg": ".jpg",
    "webp": ".webp",
    "gif": ".gif",
    "svg+xml": ".svg",
}


def bez_logo(konfig):
    """Konfig bez obrazka logo (kopia) albo ``None``, gdy nie trzeba zmian."""
    if not isinstance(konfig, dict):
        return None
    if "logo_uczelni" not in konfig and "logo_uczelni_szerokosc" not in konfig:
        return None
    nowy = dict(konfig)
    logo = nowy.pop("logo_uczelni", "")
    nowy.pop("logo_uczelni_szerokosc", None)
    if "logo_uczelni_na_pasku" not in nowy:
        nowy["logo_uczelni_na_pasku"] = bool(logo)
    return nowy


def plik_z_data_url(data_url, nazwa):
    """Data URL → ``ContentFile`` albo ``None`` (pusty / uszkodzony)."""
    m = RE_DATA_URL.match(data_url) if isinstance(data_url, str) else None
    if not m:
        return None
    try:
        dane = base64.b64decode(m.group(2), validate=True)
    except binascii.Error:
        return None
    return ContentFile(dane, name=nazwa + ROZSZERZENIA[m.group(1)])


def _logo_z_konfigow(konfigi):
    for konfig in konfigi:
        if isinstance(konfig, dict) and konfig.get("logo_uczelni"):
            return konfig["logo_uczelni"]
    return None


def przenies_logo(uczelnia, data_url, wypisz=print):
    """Zapisz logo z konfigu w polu uczelni. Zwraca nazwę pola albo ``None``."""
    from bpp.util.pliki_uczelni import waliduj_svg

    plik = plik_z_data_url(data_url, f"logo-z-konfiguratora-{uczelnia.pk}")
    if plik is None:
        wypisz(f"  uczelnia {uczelnia.pk}: logo w motywie uszkodzone — pomijam")
        return None
    pole = "logo_svg" if plik.name.endswith(".svg") else "logo_www"
    if pole == "logo_svg":
        try:
            waliduj_svg(plik)
        except ValidationError:
            wypisz(
                f"  uczelnia {uczelnia.pk}: logo SVG z motywu nie przeszło "
                "kontroli bezpieczeństwa — pomijam"
            )
            return None
        plik.seek(0)
    if uczelnia.logo_svg or (pole == "logo_www" and uczelnia.logo_www):
        wypisz(
            f"  uczelnia {uczelnia.pk}: ma już logo w module redagowania — "
            "zostaje ono, logo z motywu pomijam"
        )
        return None
    getattr(uczelnia, pole).save(plik.name, plik, save=False)
    uczelnia.save(update_fields=[pole])
    wypisz(f"  uczelnia {uczelnia.pk}: logo z motywu zapisane w polu {pole}")
    return pole


def przenies(apps, schema_editor):
    Uczelnia = apps.get_model("bpp", "Uczelnia")
    MotywWlasny = apps.get_model("bpp", "MotywWlasny")
    MotywWersja = apps.get_model("bpp", "MotywWersja")
    MotywZapisany = apps.get_model("bpp", "MotywZapisany")

    for uczelnia in Uczelnia._base_manager.all():
        wlasny = MotywWlasny.objects.filter(uczelnia=uczelnia).first()
        konfigi = []
        if wlasny is not None:
            konfigi += [wlasny.konfig, wlasny.konfig_roboczy]
        konfigi += list(
            MotywWersja.objects.filter(uczelnia=uczelnia)
            .order_by("-zastosowano", "-pk")
            .values_list("konfig", flat=True)
        )
        konfigi += list(
            MotywZapisany.objects.filter(uczelnia=uczelnia)
            .order_by("-zapisano")
            .values_list("konfig", flat=True)
        )
        logo = _logo_z_konfigow(konfigi)
        if logo:
            przenies_logo(uczelnia, logo)

    for model, pola in (
        (MotywWlasny, ("konfig", "konfig_roboczy")),
        (MotywWersja, ("konfig",)),
        (MotywZapisany, ("konfig",)),
    ):
        for obiekt in model.objects.all():
            zmiany = {}
            for pole in pola:
                nowy = bez_logo(getattr(obiekt, pole))
                if nowy is not None:
                    zmiany[pole] = nowy
            if zmiany:
                model.objects.filter(pk=obiekt.pk).update(**zmiany)


class Migration(migrations.Migration):
    dependencies = [
        ("bpp", "0591_uczelnia_logo_na_pasku"),
    ]

    operations = [
        migrations.RunPython(przenies, migrations.RunPython.noop),
    ]
