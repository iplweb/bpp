"""Daty z PBN (FD#741).

PBN zapisuje datę dzienną (np. datę udostępnienia OA) jako północ czasu
polskiego wyrażoną w UTC: 20 grudnia 2025 przychodzi z API jako
``"2025-12-19T23:00:00Z"`` (zimą; latem ``…T22:00:00Z``). Ucięcie napisu do
pierwszych 10 znaków daje dzień wcześniej. Starsze wersje rekordów mają
``"2025-12-20T00:00:00Z"`` albo samą datę ``"2025-12-20"`` — te muszą dalej
dawać 20 grudnia.
"""

import datetime
import zoneinfo

#: Strefa, w której PBN liczy dni (strona PBN pokazuje datę w tej strefie).
STREFA_PBN = zoneinfo.ZoneInfo("Europe/Warsaw")


def data_z_pbn(wartosc) -> datetime.date:
    """Dzień kalendarzowy z wartości daty zwróconej przez API PBN.

    Napis z czasem i strefą (``…Z``, ``…+00:00``) przeliczamy na czas
    polski i bierzemy dzień. Napis bez strefy albo sama data — bierzemy
    dzień tak, jak jest zapisany. Nieprawidłowa wartość → ``ValueError``.
    """
    if isinstance(wartosc, datetime.datetime):
        chwila = wartosc
    elif isinstance(wartosc, datetime.date):
        return wartosc
    else:
        napis = str(wartosc).strip()
        if "T" not in napis:
            return datetime.date.fromisoformat(napis)
        chwila = datetime.datetime.fromisoformat(napis)
    if chwila.tzinfo is None:
        return chwila.date()
    return chwila.astimezone(STREFA_PBN).date()
