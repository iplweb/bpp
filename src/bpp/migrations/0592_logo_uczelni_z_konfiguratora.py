"""FD#746: logo uczelni i grafika w tle nie siedzą już w ustawieniach motywu.

Konfigurator wyglądu trzymał je w konfigu jako data URL (``logo_uczelni``,
``tlo_obraz``) i wysyłał przy każdym „Zastosuj”, „Zapisz” i przymiarce —
żądania po kilkaset KB odrzucał WAF. Teraz pliki są w ``Uczelnia``
(``logo_svg``/``logo_www``, ``tlo_obraz``), a motyw ma tylko przełączniki
``logo_uczelni_na_pasku`` i ``tlo_obraz_pokaz``.

Migracja (celowo prosta — z obrazków w konfiguratorze prawie nikt nie
korzystał):

- obrazek z ZASTOSOWANEGO motywu trafia do pola uczelni, jeśli to pole jest
  puste (logo SVG → ``logo_svg``, bitmapa → ``logo_www``; tło →
  ``tlo_obraz``); obrazki z wersji roboczej, historii i motywów zapisanych
  pod nazwą przepadają,
- we wszystkich konfigach obrazki zamieniają się na przełączniki.

Zastosowany CSS się nie zmienia: do ponownego „Zastosuj” (albo
``odswiez_motywy``) strona pokazuje obrazki wkompilowane w CSS.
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

# (stary klucz konfigu, przełącznik, który go zastępuje)
OBRAZKI = (
    ("logo_uczelni", "logo_uczelni_na_pasku"),
    ("tlo_obraz", "tlo_obraz_pokaz"),
)


def bez_obrazkow(konfig):
    """Konfig bez obrazków (kopia) albo ``None``, gdy nie trzeba zmian."""
    if not isinstance(konfig, dict):
        return None
    stare = [k for k, _ in OBRAZKI] + ["logo_uczelni_szerokosc"]
    if not any(k in konfig for k in stare):
        return None
    nowy = dict(konfig)
    nowy.pop("logo_uczelni_szerokosc", None)
    for klucz, przelacznik in OBRAZKI:
        obraz = nowy.pop(klucz, "")
        if klucz in konfig and przelacznik not in nowy:
            nowy[przelacznik] = bool(obraz)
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


def przenies_obrazek(uczelnia, klucz, data_url, wypisz=print):
    """Zapisz obrazek z konfigu w pustym polu uczelni. Zwraca nazwę pola
    albo ``None`` (uszkodzony, niebezpieczny SVG, pole zajęte)."""
    from bpp.util.pliki_uczelni import waliduj_svg

    nazwa = "logo" if klucz == "logo_uczelni" else "tlo"
    plik = plik_z_data_url(data_url, f"{nazwa}-z-konfiguratora-{uczelnia.pk}")
    if plik is None:
        wypisz(f"  uczelnia {uczelnia.pk}: {klucz} w motywie uszkodzone — pomijam")
        return None
    svg = plik.name.endswith(".svg")
    if klucz == "logo_uczelni":
        pole = "logo_svg" if svg else "logo_www"
        zajete = uczelnia.logo_svg or uczelnia.logo_www
    else:
        pole = "tlo_obraz"
        zajete = uczelnia.tlo_obraz
    if zajete:
        wypisz(f"  uczelnia {uczelnia.pk}: ma już plik — {klucz} z motywu pomijam")
        return None
    if svg:
        try:
            waliduj_svg(plik)
        except ValidationError:
            wypisz(
                f"  uczelnia {uczelnia.pk}: SVG z motywu ({klucz}) nie przeszło "
                "kontroli bezpieczeństwa — pomijam"
            )
            return None
        plik.seek(0)
    getattr(uczelnia, pole).save(plik.name, plik, save=False)
    uczelnia.save(update_fields=[pole])
    wypisz(f"  uczelnia {uczelnia.pk}: {klucz} z motywu zapisane w polu {pole}")
    return pole


def przenies(apps, schema_editor):
    MotywWlasny = apps.get_model("bpp", "MotywWlasny")
    MotywWersja = apps.get_model("bpp", "MotywWersja")
    MotywZapisany = apps.get_model("bpp", "MotywZapisany")

    for wlasny in MotywWlasny.objects.select_related("uczelnia"):
        konfig = wlasny.konfig if isinstance(wlasny.konfig, dict) else {}
        for klucz, _ in OBRAZKI:
            if konfig.get(klucz):
                przenies_obrazek(wlasny.uczelnia, klucz, konfig[klucz])

    for model, pola in (
        (MotywWlasny, ("konfig", "konfig_roboczy")),
        (MotywWersja, ("konfig",)),
        (MotywZapisany, ("konfig",)),
    ):
        for obiekt in model.objects.all():
            zmiany = {}
            for pole in pola:
                nowy = bez_obrazkow(getattr(obiekt, pole))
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
