from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from ai_search import ustawienia
from ai_search.models import AISearchQuery


@dataclass
class BudgetStatus:
    ok: bool
    reason: str | None = None


def _poczatek_dnia():
    return timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)


def _wydano(od, **filtr) -> Decimal:
    agg = AISearchQuery.objects.filter(created__gte=od, **filtr).aggregate(
        s=Sum("cost_pln")
    )
    return agg["s"] or Decimal("0")


def _limity(u) -> list[tuple[dict, Decimal | None, Decimal | None]]:
    """Limity do sprawdzenia: (które zapytania liczyć, dzienny, miesięczny).

    Własny klucz: liczą się tylko zapytania tej uczelni na jej kluczu. Klucz
    serwera jest wspólny, więc limit serwera obejmuje wszystkie uczelnie
    razem, a limit ustawiony przez uczelnię może go tylko zaostrzyć."""
    serwer_dzienny = Decimal(str(settings.BPP_AI_DAILY_BUDGET_PLN))
    serwer_miesieczny = Decimal(str(settings.BPP_AI_MONTHLY_BUDGET_PLN))
    uczelnia = {"uczelnia_id": u.uczelnia_id, "wlasny_klucz": u.wlasny_klucz}
    if u.wlasny_klucz:
        return [
            (
                uczelnia,
                serwer_dzienny if u.limit_dzienny is None else u.limit_dzienny,
                serwer_miesieczny if u.limit_miesieczny is None else u.limit_miesieczny,
            )
        ]
    return [
        ({"wlasny_klucz": False}, serwer_dzienny, serwer_miesieczny),
        (uczelnia, u.limit_dzienny, u.limit_miesieczny),
    ]


def _limit_osoby(u) -> Decimal:
    if u.limit_osoby is not None:
        return u.limit_osoby
    return Decimal(str(settings.BPP_AI_USER_DAILY_BUDGET_PLN))


def check_budget(user=None) -> BudgetStatus:
    """Twardy blok, gdy budżet PLN jest wyczerpany: dzienny lub miesięczny
    wspólny albo dzienny osoby ``user`` (liczony w bieżącej uczelni)."""
    dzis = _poczatek_dnia()
    u = ustawienia.biezace()
    if user is not None and (
        _wydano(dzis, user=user, uczelnia_id=u.uczelnia_id) >= _limit_osoby(u)
    ):
        return BudgetStatus(
            ok=False,
            reason=_(
                "Twój dzienny limit pytań do AI został osiągnięty. "
                "Spróbuj jutro lub użyj „szukaj zapytaniem”."
            ),
        )
    miesiac = dzis.replace(day=1)
    for filtr, dzienny, miesieczny in _limity(u):
        if dzienny is not None and _wydano(dzis, **filtr) >= dzienny:
            return BudgetStatus(
                ok=False,
                reason=_(
                    "Dzienny limit kosztów AI został osiągnięty. "
                    "Spróbuj jutro lub użyj „szukaj zapytaniem”."
                ),
            )
        if miesieczny is not None and _wydano(miesiac, **filtr) >= miesieczny:
            return BudgetStatus(
                ok=False,
                reason=_(
                    "Miesięczny limit kosztów AI został osiągnięty. "
                    "Użyj „szukaj zapytaniem”."
                ),
            )
    return BudgetStatus(ok=True)
