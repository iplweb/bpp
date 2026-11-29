"""Przetwarzanie zdjęcia autora.

Wejściowy plik (dowolny format obsługiwany przez Pillow, do 5 MB) jest
korygowany wg orientacji EXIF, przycinany do kwadratu (wg kadru wybranego przez
użytkownika, a bez niego — centralnie), skalowany do ``ROZMIAR_ZDJECIA_AUTORA``
i zapisywany jako WebP. Walidacja rozmiaru pliku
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


class Kadr(NamedTuple):
    """Kwadratowy wycinek zdjęcia, w pikselach.

    Współrzędne odnoszą się do obrazu PO korekcie EXIF i PO obrocie o ``obrot``
    stopni zgodnie z ruchem wskazówek zegara — czyli do tego, co użytkownik
    widzi w edytorze (``static/bpp/js/kadrowanie-zdjecia.js``).
    """

    x: int
    y: int
    bok: int
    obrot: int = 0


def _wytnij_kadr(obraz, kadr):
    """Obróć obraz i wytnij z niego kwadrat wskazany przez użytkownika."""
    if kadr.obrot:
        # Pillow obraca PRZECIWNIE do wskazówek zegara.
        obraz = obraz.rotate(-kadr.obrot, expand=True)
    szerokosc, wysokosc = obraz.size
    bok = min(kadr.bok, szerokosc, wysokosc)
    x = min(max(kadr.x, 0), szerokosc - bok)
    y = min(max(kadr.y, 0), wysokosc - bok)
    przesuniecie = max(abs(x - kadr.x), abs(y - kadr.y), kadr.bok - bok)
    if przesuniecie > TOLERANCJA_KADRU:
        raise ValidationError(KOMUNIKAT_ZLY_KADR)
    return obraz.crop((x, y, x + bok, y + bok))


def przetworz_zdjecie_autora(
    plik, nazwa=None, rozmiar=ROZMIAR_ZDJECIA_AUTORA, kadr=None
):
    """Zwróć ``ContentFile`` z kwadratowym zdjęciem WebP gotowym do zapisu.

    :param kadr: ``Kadr`` wybrany przez użytkownika; ``None`` → kadr centralny.
    :raises ValidationError: gdy pliku nie da się odczytać jako obrazu
        albo kadr leży poza obrazem.
    """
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

    # Korekta orientacji wg EXIF (zdjęcia z telefonów bywają obrócone), a potem
    # spłaszczenie do RGB (WebP zapisujemy bez kanału alfa) i przycięcie+skala
    # do kwadratu jednym przejściem (ImageOps.fit centruje kadr).
    obraz = ImageOps.exif_transpose(obraz)
    obraz = obraz.convert("RGB")
    if kadr is not None:
        obraz = _wytnij_kadr(obraz, kadr)
    obraz = ImageOps.fit(
        obraz, (rozmiar, rozmiar), method=Image.LANCZOS, centering=(0.5, 0.5)
    )

    bufor = io.BytesIO()
    obraz.save(bufor, format="WEBP", quality=JAKOSC_WEBP)

    rdzen_nazwy = Path(nazwa).stem if nazwa else "zdjecie"
    return ContentFile(bufor.getvalue(), name=f"{rdzen_nazwy}.webp")
