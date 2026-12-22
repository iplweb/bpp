"""Logo uczelni na pasku menu (konfigurator wyglądu) — przycinanie.

Źródłem jest logo zapisane w ``Uczelnia``: ``logo_svg``, a gdy go nie ma —
``logo_www``. Kadr (``Uczelnia.logo_kadr``) to prostokąt we współrzędnych
względnych ``"x,y,szerokosc,wysokosc"`` (ułamki 0–1 wymiarów obrazka), więc
nie zależy od rozdzielczości pliku. Wybiera się go w module redagowania
(``static/bpp/js/admin-kadr-logo.js``).

- **SVG** nie jest wycinany: zmieniamy tylko obszar widoku (``viewBox``)
  i wymiary korzenia. Rysunek zostaje wektorowy (ostry w każdym rozmiarze),
  a to, co poza kadrem, jest w pliku, tylko niewidoczne.
- **Bitmapa** (PNG, JPG, WebP, GIF) jest wycinana i zapisywana jako PNG
  (zachowuje przezroczystość), zmniejszona do ``MAKS_WYSOKOSC_BITMAPY``.

Opcjonalnie (``Uczelnia.logo_usun_biale_tlo``) usuwamy białe tło: w bitmapie
białe piksele połączone z krawędzią obrazka stają się przezroczyste, w SVG
znika biały prostokąt pod całym rysunkiem.

Wynik trafia do ``Uczelnia.logo_pasek``; nazwa pliku zawiera skrót źródła
i ustawień, więc ``odswiez_logo_paska`` wie, czy plik jest aktualny. Kształt
(ramka) i wygląd na ciemnym pasku to tylko klasy CSS (_logo-uczelni.scss).
"""

import hashlib
import io
import logging
import re
from typing import NamedTuple

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from lxml import etree
from PIL import Image, ImageOps, UnidentifiedImageError

from bpp.util.pliki_uczelni import MAKS_ROZMIAR_SVG, _parsuj_svg

logger = logging.getLogger(__name__)

#: Pasek ma 28 px wysokości; zapas na ekrany o dużej gęstości pikseli.
MAKS_WYSOKOSC_BITMAPY = 168
#: Najmniejszy kadr (ułamek boku) — mniejszy to raczej pomyłka.
MIN_BOK_KADRU = 0.02
#: Zaokrąglenia w przeglądarce: tyle kadr może wyjść poza obrazek.
TOLERANCJA = 0.001

KOMUNIKAT_ZLY_KADR = "Niepoprawny kadr logo. Wybierz kadr ponownie."
KOMUNIKAT_SVG_BEZ_WYMIAROW = (
    "Tego pliku SVG nie da się przyciąć: nie ma obszaru widoku (viewBox) ani "
    "wymiarów (width, height) w pikselach. Zapisz logo bez kadru albo wgraj "
    "plik SVG z atrybutem viewBox."
)

RE_LICZBA = re.compile(r"^\s*([0-9]*\.?[0-9]+(?:[eE][-+]?[0-9]+)?)\s*(px)?\s*$")


class KadrLogo(NamedTuple):
    x: float
    y: float
    szerokosc: float
    wysokosc: float

    def czy_caly(self):
        return (
            self.x <= TOLERANCJA
            and self.y <= TOLERANCJA
            and self.szerokosc >= 1 - TOLERANCJA
            and self.wysokosc >= 1 - TOLERANCJA
        )


def parsuj_kadr(tekst):
    """``"x,y,szer,wys"`` → ``KadrLogo``; pusty albo cały obrazek → ``None``.

    Rzuca ``ValidationError`` dla niepoprawnego zapisu.
    """
    if not tekst or not tekst.strip():
        return None
    try:
        liczby = [float(v) for v in tekst.split(",")]
    except ValueError as e:
        raise ValidationError(KOMUNIKAT_ZLY_KADR) from e
    if len(liczby) != 4:
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    x, y, szer, wys = liczby
    if (
        x < 0
        or y < 0
        or szer < MIN_BOK_KADRU
        or wys < MIN_BOK_KADRU
        or x + szer > 1 + TOLERANCJA
        or y + wys > 1 + TOLERANCJA
    ):
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    kadr = KadrLogo(x, y, min(szer, 1 - x), min(wys, 1 - y))
    if kadr.czy_caly():
        return None
    return kadr


def zapis_kadru(kadr):
    """Odwrotność ``parsuj_kadr``."""
    if kadr is None:
        return ""
    return ",".join(f"{v:.4f}".rstrip("0").rstrip(".") or "0" for v in kadr)


def _liczba(wartosc):
    """Wymiar SVG w pikselach (``"120"``, ``"120px"``) albo ``None`` (``"5cm"``,
    ``"100%"``, brak)."""
    if not wartosc:
        return None
    m = RE_LICZBA.match(wartosc)
    if not m:
        return None
    liczba = float(m.group(1))
    return liczba if liczba > 0 else None


def _obszar_widoku(korzen):
    """``(x, y, szer, wys)`` rysunku: z ``viewBox``, a bez niego z ``width``
    i ``height`` w pikselach. ``None``, gdy się nie da."""
    viewbox = korzen.get("viewBox")
    if viewbox:
        try:
            liczby = [float(v) for v in viewbox.replace(",", " ").split()]
        except ValueError:
            liczby = []
        if len(liczby) == 4 and liczby[2] > 0 and liczby[3] > 0:
            return tuple(liczby)
    szer = _liczba(korzen.get("width"))
    wys = _liczba(korzen.get("height"))
    if szer and wys:
        return (0.0, 0.0, szer, wys)
    return None


def _krotko(liczba):
    return f"{liczba:.3f}".rstrip("0").rstrip(".") or "0"


def _kolor_bialy(wartosc):
    wartosc = (wartosc or "").strip().lower().replace(" ", "")
    return wartosc in {
        "#fff",
        "#ffffff",
        "#ffff",
        "#ffffffff",
        "white",
        "rgb(255,255,255)",
        "rgba(255,255,255,1)",
    }


def _wypelnienie(el):
    """Kolor wypełnienia elementu z atrybutu ``fill`` albo ``style``."""
    for deklaracja in (el.get("style") or "").split(";"):
        nazwa, _, wartosc = deklaracja.partition(":")
        if nazwa.strip().lower() == "fill":
            return wartosc
    return el.get("fill")


def _wymiar_wzgledem(wartosc, calosc):
    if wartosc is None:
        return None
    wartosc = wartosc.strip()
    if wartosc.endswith("%"):
        try:
            return float(wartosc[:-1]) / 100 * calosc
        except ValueError:
            return None
    return _liczba(wartosc)


def _usun_biale_tlo_svg(korzen, obszar):
    """Usuwa biały prostokąt pod całym rysunkiem (pierwszy element
    rysowany). Zwraca True, gdy coś usunięto."""
    vx, vy, vw, vh = obszar
    for el in korzen:
        if not isinstance(el.tag, str):
            continue  # komentarz
        nazwa = etree.QName(el.tag).localname.lower()
        if nazwa in ("defs", "title", "desc", "metadata", "style"):
            continue
        if nazwa != "rect" or not _kolor_bialy(_wypelnienie(el)):
            return False
        x = _wymiar_wzgledem(el.get("x") or "0", vw) or 0.0
        y = _wymiar_wzgledem(el.get("y") or "0", vh) or 0.0
        szer = _wymiar_wzgledem(el.get("width"), vw) or 0.0
        wys = _wymiar_wzgledem(el.get("height"), vh) or 0.0
        if (
            x <= vx + 0.02 * vw
            and y <= vy + 0.02 * vh
            and x + szer >= vx + 0.98 * vw
            and y + wys >= vy + 0.98 * vh
        ):
            korzen.remove(el)
            return True
        return False
    return False


def przetworz_svg(dane, kadr, usun_biale_tlo=False):
    """Bajty SVG → bajty SVG: ``viewBox`` zawężony do kadru, opcjonalnie bez
    białego prostokąta tła."""
    drzewo = _parsuj_svg(dane)
    korzen = drzewo.getroot()
    obszar = _obszar_widoku(korzen)
    if obszar is None:
        if kadr is not None:
            raise ValidationError(KOMUNIKAT_SVG_BEZ_WYMIAROW)
    elif usun_biale_tlo:
        _usun_biale_tlo_svg(korzen, obszar)
    if kadr is not None:
        vx, vy, vw, vh = obszar
        nowy = (
            vx + kadr.x * vw,
            vy + kadr.y * vh,
            kadr.szerokosc * vw,
            kadr.wysokosc * vh,
        )
        korzen.set("viewBox", " ".join(_krotko(v) for v in nowy))
        # Wymiary = nowy obszar widoku: proporcje pliku zgadzają się z kadrem
        # (na pasku i tak skaluje go CSS do wysokości 28 px).
        korzen.set("width", _krotko(nowy[2]))
        korzen.set("height", _krotko(nowy[3]))
        korzen.attrib.pop("preserveAspectRatio", None)
    return etree.tostring(drzewo, xml_declaration=True, encoding="utf-8")


#: Jak daleko od czystej bieli (suma różnic kanałów) piksel uznajemy za tło.
PROG_BIELI = 60


def _usun_biale_tlo_bitmapy(obraz):
    """Białe piksele połączone z krawędzią → przezroczyste (w miejscu)."""
    szer, wys = obraz.size
    piksele = obraz.load()

    def biale(xy):
        r, g, b, a = piksele[xy]
        return a > 0 and (765 - r - g - b) <= PROG_BIELI

    widziane = set()
    stos = [
        xy
        for xy in (
            [(x, 0) for x in range(szer)]
            + [(x, wys - 1) for x in range(szer)]
            + [(0, y) for y in range(wys)]
            + [(szer - 1, y) for y in range(wys)]
        )
        if biale(xy)
    ]
    while stos:
        x, y = stos.pop()
        if (x, y) in widziane:
            continue
        widziane.add((x, y))
        piksele[x, y] = (255, 255, 255, 0)
        for sasiad in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            sx, sy = sasiad
            if 0 <= sx < szer and 0 <= sy < wys and sasiad not in widziane:
                if biale(sasiad):
                    stos.append(sasiad)


def przetworz_bitmape(plik, kadr, usun_biale_tlo=False):
    """Plik obrazka → bajty PNG: wycięty kadr, zmniejszony do wysokości
    ``MAKS_WYSOKOSC_BITMAPY``, opcjonalnie bez białego tła."""
    try:
        with Image.open(plik) as obraz:
            obraz = ImageOps.exif_transpose(obraz)
            obraz = obraz.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValidationError(
            "Nie udało się odczytać logo jako obrazka (PNG, JPG, WebP, GIF)."
        ) from e
    if kadr is not None:
        szer, wys = obraz.size
        lewo = round(kadr.x * szer)
        gora = round(kadr.y * wys)
        prawo = max(lewo + 1, min(szer, round((kadr.x + kadr.szerokosc) * szer)))
        dol = max(gora + 1, min(wys, round((kadr.y + kadr.wysokosc) * wys)))
        obraz = obraz.crop((lewo, gora, prawo, dol))
    if obraz.height > MAKS_WYSOKOSC_BITMAPY:
        skala = MAKS_WYSOKOSC_BITMAPY / obraz.height
        obraz = obraz.resize(
            (max(1, round(obraz.width * skala)), MAKS_WYSOKOSC_BITMAPY),
            Image.LANCZOS,
        )
    # Po zmniejszeniu: mniej pikseli do przejrzenia.
    if usun_biale_tlo:
        _usun_biale_tlo_bitmapy(obraz)
    bufor = io.BytesIO()
    obraz.save(bufor, format="PNG", optimize=True)
    return bufor.getvalue()


class Wariant(NamedTuple):
    """Pola uczelni dla jednej wersji logo na pasek."""

    zrodla: tuple  # pola z plikiem, w kolejności pierwszeństwa
    kadr: str
    biale_tlo: str
    wynik: str  # pole z przetworzonym plikiem
    przedrostek: str  # początek nazwy przetworzonego pliku

    @property
    def pola(self):
        return (*self.zrodla, self.kadr, self.biale_tlo)


WARIANTY = {
    "jasne": Wariant(
        ("logo_svg", "logo_www"),
        "logo_kadr",
        "logo_usun_biale_tlo",
        "logo_pasek",
        "logo-pasek",
    ),
    "ciemne": Wariant(
        ("logo_ciemne",),
        "logo_ciemne_kadr",
        "logo_ciemne_usun_biale_tlo",
        "logo_ciemne_pasek",
        "logo-ciemne",
    ),
}


def zrodlo_logo(uczelnia, wariant="jasne"):
    """Pole pliku, z którego bierze się logo na pasku (albo ``None``)."""
    for pole in WARIANTY[wariant].zrodla:
        plik = getattr(uczelnia, pole)
        if plik:
            return plik
    return None


def czy_svg(plik):
    return plik.name.lower().endswith(".svg")


def przetworz(plik, kadr, usun_biale_tlo=False):
    """Pole/plik źródła → ``(bajty, rozszerzenie)`` logo na pasek."""
    with plik.open("rb") as otwarty:
        if czy_svg(plik):
            dane = otwarty.read(MAKS_ROZMIAR_SVG + 1)
            return przetworz_svg(dane, kadr, usun_biale_tlo), ".svg"
        return przetworz_bitmape(otwarty, kadr, usun_biale_tlo), ".png"


def _skrot(zrodlo, kadr, usun_biale_tlo):
    tekst = f"{zrodlo.name}|{zapis_kadru(kadr)}|{int(usun_biale_tlo)}"
    return hashlib.sha256(tekst.encode("utf-8")).hexdigest()[:12]


def oczekiwana_nazwa(uczelnia, wariant="jasne"):
    """Początek nazwy przetworzonego pliku pasującego do źródła i ustawień
    albo ``None``, gdy przetwarzać nie trzeba (brak logo albo ustawień)."""
    w = WARIANTY[wariant]
    zrodlo = zrodlo_logo(uczelnia, wariant)
    biale_tlo = getattr(uczelnia, w.biale_tlo)
    try:
        kadr = parsuj_kadr(getattr(uczelnia, w.kadr))
    except ValidationError:
        return None
    if zrodlo is None or (kadr is None and not biale_tlo):
        return None
    return f"{w.przedrostek}-{uczelnia.pk}-{_skrot(zrodlo, kadr, biale_tlo)}"


def odswiez_logo_paska(uczelnia, wariant="jasne"):
    """Po zapisie uczelni: przygotuj logo na pasek, jeśli źródło, kadr albo
    usuwanie tła się zmieniły. Zwraca True, gdy zmieniło się pole wyniku.

    Zapis przez ``update()`` — bez ponownego ``save()`` (i jego sygnałów).
    """
    w = WARIANTY[wariant]
    wynik = getattr(uczelnia, w.wynik)
    nazwa = oczekiwana_nazwa(uczelnia, wariant)
    obecny = wynik.name if wynik else ""
    if nazwa is None:
        if not obecny:
            return False
        nowa_wartosc = ""
    else:
        # Magazyn plików może dopisać do nazwy przyrostek (plik już istniał).
        if obecny.rsplit("/", 1)[-1].startswith(nazwa):
            return False
        try:
            dane, rozszerzenie = przetworz(
                zrodlo_logo(uczelnia, wariant),
                parsuj_kadr(getattr(uczelnia, w.kadr)),
                getattr(uczelnia, w.biale_tlo),
            )
        except (ValidationError, FileNotFoundError):
            # Formularz sprawdza kadr przed zapisem; tu trafia np. plik
            # usunięty z dysku. Pasek pokaże wtedy logo bez zmian.
            logger.exception(
                "Nie udało się przygotować logo (%s) uczelni %s", wariant, uczelnia.pk
            )
            nowa_wartosc = ""
        else:
            wynik.save(nazwa + rozszerzenie, ContentFile(dane), save=False)
            nowa_wartosc = wynik.name
    if nowa_wartosc == obecny:
        return False
    wynik.name = nowa_wartosc
    type(uczelnia)._base_manager.filter(pk=uczelnia.pk).update(
        **{w.wynik: nowa_wartosc}
    )
    return True


def waliduj_kadr_dla_pliku(plik, tekst_kadru):
    """Sprawdzenie w formularzu: czy da się przyciąć ``plik`` (zapisany albo
    świeżo wgrany) tym kadrem. Rzuca ``ValidationError``."""
    kadr = parsuj_kadr(tekst_kadru)
    if kadr is None or plik is None or not czy_svg(plik):
        return
    plik.seek(0)
    dane = plik.read(MAKS_ROZMIAR_SVG + 1)
    plik.seek(0)
    if _obszar_widoku(_parsuj_svg(dane).getroot()) is None:
        raise ValidationError(KOMUNIKAT_SVG_BEZ_WYMIAROW)
