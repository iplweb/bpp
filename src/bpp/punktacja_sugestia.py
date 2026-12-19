"""Sugerowanie punktacji ministerialnej (punkty_kbn).

Jedno źródło prawdy o progach zwartych — współdzielone przez importer
publikacji (krok „Punktacja"), komendę ``ustaw_zwrotnie_punkty_zwartych``
i kalkulator slotów (``bpp.models.sloty.core``), który sprawdza punkty
rekordu przy zapisie. Dzięki temu sugestia i walidacja się zgadzają.
"""

import enum
from dataclasses import dataclass
from decimal import Decimal

from django.utils.translation import gettext, gettext_noop


class RodzajBraku(enum.Enum):
    """Dlaczego nie da się zaproponować punktów.

    Rozróżnia anomalię DANYCH (brak wydawcy/roku/autorstwa/punktacji źródła) od
    luki w logice (nieobsłużona kombinacja typu) — komenda mapuje to na
    skip+raport vs twardy ``NotImplementedError``.
    """

    BRAK_DANYCH_ZRODLA = "brak_danych_zrodla"
    BRAK_ROKU = "brak_roku"
    BRAK_WYDAWCY = "brak_wydawcy"
    BRAK_AUTORSTWA = "brak_autorstwa"
    NIEOBSLUZONA_KOMBINACJA = "nieobsluzona_kombinacja"


@dataclass
class SugestiaPunktacji:
    punkty: Decimal | None
    podstawa: str = ""
    rodzaj_braku: RodzajBraku | None = None
    powod_braku: str | None = None


# PROGI_ZWARTE[poziom] — poziom 0 (spoza wykazu) / I / II.
PROGI_ZWARTE = [
    {"KS": Decimal(20), "RED": Decimal(5), "ROZ": Decimal(5)},
    {"KS": Decimal(80), "RED": Decimal(20), "ROZ": Decimal(20)},
    {"KS": Decimal(200), "RED": Decimal(100), "ROZ": Decimal(50)},
]

# Wariant progów dla publikacji, w których WSZYSTKIE dyscypliny autorów
# należą do dziedzin HST (humanistyczne, społeczne, teologiczne, o rodzinie).
# Zwiększenie wg rozporządzenia (§ 8 ust. 5 — wartości bazowe z PROGI_ZWARTE):
# monografia 200/80 pkt → +50% (300/120), redakcja 100 pkt → +50% (150),
# redakcja 20 pkt → +100% (40), redakcja 5 pkt → +100% (10),
# rozdział 50 pkt → +50% (75). Pozostałe wartości bez zmian.
PROGI_ZWARTE_HST = [
    {"KS": Decimal(20), "RED": Decimal(10), "ROZ": Decimal(5)},
    {"KS": Decimal(120), "RED": Decimal(40), "ROZ": Decimal(20)},
    {"KS": Decimal(300), "RED": Decimal(150), "ROZ": Decimal(75)},
]

_OPIS_POZIOMU = {0: gettext_noop("spoza wykazu"), 1: "I", 2: "II"}


def tryb_hst(flagi_hst):
    """Rozstrzygnij tryb HST publikacji z flag ``dyscyplina_hst`` jej dyscyplin.

    Zwraca ``True`` — wszystkie dyscypliny HST (punktacja zwiększona),
    ``False`` — żadna nie jest HST, ``None`` — mieszane HST i nie-HST
    (dla rekordu wpisuje się punktację bazową, zwiększenie dla autorów HST
    liczy kalkulator slotów) albo brak dyscyplin.
    """
    rodzaje = set(bool(x) for x in flagi_hst)
    if len(rodzaje) == 1:
        return rodzaje.pop()
    return None


def tryb_hst_dyscyplin(dyscypliny_ids):
    """:func:`tryb_hst` dla zbioru id dyscyplin (``dyscyplina_hst`` to
    właściwość modelu liczona z kodu dziedziny, nie kolumna w bazie)."""
    from bpp.models import Dyscyplina_Naukowa

    return tryb_hst(
        d.dyscyplina_hst
        for d in Dyscyplina_Naukowa.objects.filter(pk__in=set(dyscypliny_ids))
    )


def progi_zwarte(poziom, *, hst=False):
    """Progi (KS/RED/ROZ) dla poziomu wydawcy; ``hst=True`` → wariant HST."""
    if poziom in (-1, None):
        poziom = 0
    return (PROGI_ZWARTE_HST if hst else PROGI_ZWARTE)[poziom]


def zaproponuj_punkty_zwarte(
    *, poziom, ksiazka, rozdzial, autorstwo, redakcja, hst=False
):
    """Zaproponuj punkty_kbn dla wydawnictwa zwartego na bazie prymitywów.

    ``poziom`` = wynik ``Wydawca.get_tier(rok)`` (-1/None → 0 „spoza wykazu").
    ``ksiazka``/``rozdzial`` z ``charakter_sloty``; ``autorstwo``/``redakcja`` z
    ról autorów. ``hst`` — wynik :func:`tryb_hst`: tylko ``True`` (wszystkie
    dyscypliny HST) daje punktację zwiększoną; mieszane HST/nie-HST dostają
    punktację bazową. Nie dotyka bazy, nie rzuca — braki zwraca w
    ``rodzaj_braku``.
    """
    if poziom in (-1, None):
        poziom = 0
    hst = hst is True
    progi = progi_zwarte(poziom, hst=hst)
    bazowe = progi_zwarte(poziom)
    # FD#745: opis w języku strony (liczony przy wyświetleniu, nie zapisywany).
    opis = gettext(_OPIS_POZIOMU[poziom])

    def _sugestia(klucz, nazwa):
        podstawa = gettext("Wydawca poziom %(poziom)s — %(rodzaj)s") % {
            "poziom": opis,
            "rodzaj": nazwa,
        }
        if hst and progi[klucz] != bazowe[klucz]:
            podstawa += gettext(
                "; dyscypliny HST — zwiększenie z %(z)s pkt do %(do)s pkt"
            ) % {"z": bazowe[klucz], "do": progi[klucz]}
        return SugestiaPunktacji(progi[klucz], podstawa)

    if not autorstwo and not redakcja:
        return SugestiaPunktacji(
            punkty=None,
            rodzaj_braku=RodzajBraku.BRAK_AUTORSTWA,
            powod_braku=gettext("Brak punktowalnego autorstwa/redakcji"),
        )
    if ksiazka and rozdzial:
        return SugestiaPunktacji(
            punkty=None,
            rodzaj_braku=RodzajBraku.NIEOBSLUZONA_KOMBINACJA,
            powod_braku=gettext("Rekord jest jednocześnie książką i rozdziałem"),
        )
    if ksiazka and autorstwo:
        return _sugestia("KS", gettext("monografia"))
    if ksiazka and redakcja:
        return _sugestia("RED", gettext("redakcja"))
    if rozdzial and autorstwo:
        return _sugestia("ROZ", gettext("rozdział"))
    return SugestiaPunktacji(
        punkty=None,
        rodzaj_braku=RodzajBraku.NIEOBSLUZONA_KOMBINACJA,
        powod_braku=(
            f"Nieobsłużona kombinacja: ksiazka={ksiazka} rozdzial={rozdzial} "
            f"autorstwo={autorstwo} redakcja={redakcja}"
        ),
    )


def zaproponuj_punkty_ciagle(zrodlo, rok):
    """Zaproponuj punkty_kbn dla wydawnictwa ciągłego z Punktacja_Zrodla.

    Bez PBN-owego fallbacku „5 pkt" — importer pokazuje uczciwe „brak danych".
    """
    from bpp.models import Punktacja_Zrodla

    if not rok:
        return SugestiaPunktacji(
            punkty=None,
            rodzaj_braku=RodzajBraku.BRAK_ROKU,
            powod_braku=gettext(
                "Brak roku publikacji — nie można dobrać punktacji źródła"
            ),
        )
    try:
        pz = Punktacja_Zrodla.objects.get(zrodlo=zrodlo, rok=rok)
    except Punktacja_Zrodla.DoesNotExist:
        return SugestiaPunktacji(
            punkty=None,
            rodzaj_braku=RodzajBraku.BRAK_DANYCH_ZRODLA,
            powod_braku=gettext("Brak punktacji źródła „%(zrodlo)s” za %(rok)s")
            % {"zrodlo": zrodlo, "rok": rok},
        )
    return SugestiaPunktacji(
        pz.punkty_kbn, gettext("Punktacja źródła %(rok)s") % {"rok": rok}
    )
