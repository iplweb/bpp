"""Przetwarzanie zdjęcia autora.

Wejściowy plik (dowolny format obsługiwany przez Pillow, do 5 MB) jest
korygowany wg orientacji EXIF, przycinany do kwadratu albo do portretu 3:4
(wg kadru wybranego przez użytkownika, a bez niego — centralnie do kwadratu),
skalowany do szerokości ``ROZMIAR_ZDJECIA_AUTORA`` i zapisywany jako WebP. Walidacja rozmiaru pliku
i typu MIME należy do formularza; tutaj walidujemy tylko, że da się to w ogóle
otworzyć jako obraz.
"""

import io
from pathlib import Path
from typing import NamedTuple

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ROZMIAR_ZDJECIA_AUTORA = 400
MAKS_ROZMIAR_PLIKU_ZDJECIA = 5 * 1024 * 1024  # 5 MB
JAKOSC_WEBP = 85
#: Dłuższy bok przechowywanego oryginału (``przygotuj_oryginal``).
MAKS_BOK_ORYGINALU = 2000
JAKOSC_ORYGINALU = 90
#: Maksymalna liczba pikseli (szerokość × wysokość) przyjmowanego obrazu.
#: Sprawdzana z nagłówka, PRZED dekodowaniem — mały plik potrafi rozwinąć się
#: do gigantycznej bitmapy.
MAKS_PIKSELI_ZDJECIA = 40_000_000

KOMUNIKAT_NIEODCZYTANY = "Nie udało się odczytać przesłanego pliku jako obrazu."
KOMUNIKAT_ZLY_KADR = (
    "Wybrany kadr nie pasuje do zdjęcia. Wybierz zdjęcie ponownie albo użyj "
    "kadrowania automatycznego."
)
#: O tyle pikseli kadr może wyjść poza obraz (zaokrąglenia po stronie
#: przeglądarki) — taki kadr dosuwamy do krawędzi zamiast odrzucać.
TOLERANCJA_KADRU = 2
#: Dozwolone proporcje kadru (wysokość / szerokość): kwadrat i portret 3:4.
PROPORCJA_KWADRAT = 1
PROPORCJA_PORTRET = 4 / 3
PROPORCJE_KADRU = (PROPORCJA_KWADRAT, PROPORCJA_PORTRET)
#: Względna odchyłka proporcji kadru z przeglądarki (zaokrąglenia do pikseli).
TOLERANCJA_PROPORCJI = 0.02


class Kadr(NamedTuple):
    """Wycinek zdjęcia (kwadrat albo portret 3:4), w pikselach.

    ``bok`` to szerokość kadru; ``wysokosc`` = ``None`` oznacza kwadrat
    (tak zapisywano kadry, zanim doszedł kadr portretowy).

    Współrzędne odnoszą się do obrazu PO korekcie EXIF i PO obrocie o ``obrot``
    stopni zgodnie z ruchem wskazówek zegara — czyli do tego, co użytkownik
    widzi w edytorze (``static/bpp/js/kadrowanie-zdjecia.js``).
    """

    x: int
    y: int
    bok: int
    obrot: int = 0
    wysokosc: int | None = None

    @property
    def wys(self):
        return self.bok if self.wysokosc is None else self.wysokosc


def proporcja_kadru(kadr):
    """Dozwolona proporcja (wysokość / szerokość) najbliższa kadrowi albo
    ``None``, gdy kadr nie pasuje do żadnej. Brak kadru → kwadrat."""
    if kadr is None:
        return PROPORCJA_KWADRAT
    proporcja = kadr.wys / kadr.bok
    for dozwolona in PROPORCJE_KADRU:
        if abs(proporcja / dozwolona - 1) <= TOLERANCJA_PROPORCJI:
            return dozwolona
    return None


def _wytnij_kadr(obraz, kadr):
    """Obróć obraz i wytnij z niego prostokąt wskazany przez użytkownika."""
    if kadr.obrot:
        # Pillow obraca PRZECIWNIE do wskazówek zegara.
        obraz = obraz.rotate(-kadr.obrot, expand=True)
    szerokosc, wysokosc = obraz.size
    szer = min(kadr.bok, szerokosc)
    wys = min(kadr.wys, wysokosc)
    x = min(max(kadr.x, 0), szerokosc - szer)
    y = min(max(kadr.y, 0), wysokosc - wys)
    przesuniecie = max(
        abs(x - kadr.x), abs(y - kadr.y), kadr.bok - szer, kadr.wys - wys
    )
    if przesuniecie > TOLERANCJA_KADRU:
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    return obraz.crop((x, y, x + szer, y + wys))


def _otworz(plik):
    """Obraz RGB po korekcie EXIF (zdjęcia z telefonów bywają obrócone)."""
    try:
        obraz = Image.open(plik)
        szerokosc, wysokosc = obraz.size
        if szerokosc * wysokosc > MAKS_PIKSELI_ZDJECIA:
            raise ValidationError(
                "Obraz ma zbyt dużą rozdzielczość (maksymalnie "
                f"{MAKS_PIKSELI_ZDJECIA // 1_000_000} Mpx)."
            )
        obraz.load()
    except Image.DecompressionBombError as e:
        # Nie jest podklasą OSError — Pillow zgłasza go już w ``open()``.
        raise ValidationError(
            "Obraz ma zbyt dużą rozdzielczość "
            f"(maksymalnie {MAKS_PIKSELI_ZDJECIA // 1_000_000} Mpx)."
        ) from e
    except (UnidentifiedImageError, OSError) as e:
        raise ValidationError(KOMUNIKAT_NIEODCZYTANY) from e

    # WebP zapisujemy bez kanału alfa, stąd spłaszczenie do RGB.
    return ImageOps.exif_transpose(obraz).convert("RGB")


def _zapisz_webp(obraz, nazwa, jakosc):
    # Bez argumentu ``exif`` Pillow nie zapisuje metadanych (m.in. GPS).
    obraz.info.pop("exif", None)
    obraz.info.pop("xmp", None)
    bufor = io.BytesIO()
    obraz.save(bufor, format="WEBP", quality=jakosc)
    return ContentFile(bufor.getvalue(), name=nazwa)


def przetworz_zdjecie_autora(
    plik, nazwa=None, rozmiar=ROZMIAR_ZDJECIA_AUTORA, kadr=None
):
    """Zwróć ``ContentFile`` ze zdjęciem WebP gotowym do zapisu: kwadrat
    ``rozmiar`` × ``rozmiar`` albo portret 3:4 o szerokości ``rozmiar``.

    :param kadr: ``Kadr`` wybrany przez użytkownika; ``None`` → centralny
        kwadrat.
    :raises ValidationError: gdy pliku nie da się odczytać jako obrazu
        albo kadr leży poza obrazem.
    """
    proporcja = proporcja_kadru(kadr)
    if proporcja is None:
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    obraz = _otworz(plik)
    if kadr is not None:
        obraz = _wytnij_kadr(obraz, kadr)
    # Przycięcie (centralne, wyrównuje też zaokrąglenia kadru z przeglądarki)
    # i skala do docelowego rozmiaru jednym przejściem.
    obraz = ImageOps.fit(
        obraz,
        (rozmiar, round(rozmiar * proporcja)),
        method=Image.LANCZOS,
        centering=(0.5, 0.5),
    )
    rdzen_nazwy = Path(nazwa).stem if nazwa else "zdjecie"
    return _zapisz_webp(obraz, f"{rdzen_nazwy}.webp", JAKOSC_WEBP)


def przygotuj_oryginal(plik, kadr=None):
    """``(ContentFile, kadr)`` do przechowania: zmniejszony do
    ``MAKS_BOK_ORYGINALU``, już obrócony wg EXIF i bez metadanych; kadr
    przeliczony na piksele zmniejszonego obrazu.
    """
    plik.seek(0)
    obraz = _otworz(plik)
    skala = min(1, MAKS_BOK_ORYGINALU / max(obraz.size))
    if skala < 1:
        obraz = obraz.resize(
            [max(1, round(bok * skala)) for bok in obraz.size], Image.LANCZOS
        )
        if kadr is not None:
            kadr = Kadr(
                *(round(v * skala) for v in (kadr.x, kadr.y)),
                max(1, round(kadr.bok * skala)),
                kadr.obrot,
                None if kadr.wysokosc is None else max(1, round(kadr.wys * skala)),
            )
    return _zapisz_webp(obraz, "oryginal.webp", JAKOSC_ORYGINALU), kadr
