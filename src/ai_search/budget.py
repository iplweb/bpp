import time
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal

from django.conf import settings
from django.db import connection
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from ai_search import fx, pricing, ustawienia
from ai_search.models import AISearchQuery
from django_bpp.db_locks import advisory_lock_id

#: Tyle następne pytanie tej samej osoby czeka na koniec poprzedniego. Po
#: „Anuluj” poprzednie jeszcze chwilę pracuje, a nowe ma się mimo to udać.
CZEKANIE_S = 15
ODSTEP_S = 0.25


@dataclass
class BudgetStatus:
    ok: bool
    reason: str | None = None


class InnePytanieTrwa(Exception):
    """Poprzednie pytanie tej osoby nadal czeka na odpowiedź modelu."""

    def __str__(self):
        return _(
            "Poprzednie pytanie do AI jeszcze trwa. Poczekaj na odpowiedź "
            "i spróbuj ponownie."
        )


@contextmanager
def jedno_pytanie_naraz(user):
    """Pytania jednej osoby idą po kolei.

    Koszt trafia do dziennika dopiero po odpowiedzi, więc pytania wysłane
    równocześnie nie widziałyby się nawzajem i razem przekroczyły limit. Blok
    ma objąć sprawdzenie limitu, rozmowę z modelem i zapis w dzienniku.

    Blokada należy do połączenia z bazą, więc znika także wtedy, gdy proces
    padnie. Nie jest transakcyjna: transakcja wisiałaby przez całą odpowiedź
    modelu."""
    klucz = [advisory_lock_id(f"ai_search.pytanie:{user.pk}")]
    koniec = time.monotonic() + CZEKANIE_S
    with connection.cursor() as cur:
        while True:
            cur.execute("SELECT pg_try_advisory_lock(%s)", klucz)
            if cur.fetchone()[0]:
                break
            if time.monotonic() >= koniec:
                raise InnePytanieTrwa
            time.sleep(ODSTEP_S)
    try:
        yield
    finally:
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_unlock(%s)", klucz)


def _koszt_w_toku(usage: dict | None) -> Decimal:
    """Koszt (PLN) pytania, którego nie ma jeszcze w dzienniku."""
    if not usage:
        return Decimal("0")
    usd = pricing.cost_usd_from_usage(
        usage, pricing.active_prices(), timezone.localdate()
    )
    return usd * fx.ostatni_kurs()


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


def check_budget(user=None, w_toku: dict | None = None) -> BudgetStatus:
    """Twardy blok, gdy budżet PLN jest wyczerpany: dzienny lub miesięczny
    wspólny albo dzienny osoby ``user`` (liczony w bieżącej uczelni).

    ``w_toku``: tokeny zużyte już przez bieżące pytanie. Jedno pytanie to
    czasem kilka wywołań modelu, a do dziennika trafia dopiero na końcu."""
    koszt = _koszt_w_toku(w_toku)
    dzis = _poczatek_dnia()
    u = ustawienia.biezace()
    if user is not None and (
        _wydano(dzis, user=user, uczelnia_id=u.uczelnia_id) + koszt >= _limit_osoby(u)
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
        if dzienny is not None and _wydano(dzis, **filtr) + koszt >= dzienny:
            return BudgetStatus(
                ok=False,
                reason=_(
                    "Dzienny limit kosztów AI został osiągnięty. "
                    "Spróbuj jutro lub użyj „szukaj zapytaniem”."
                ),
            )
        if miesieczny is not None and _wydano(miesiac, **filtr) + koszt >= miesieczny:
            return BudgetStatus(
                ok=False,
                reason=_(
                    "Miesięczny limit kosztów AI został osiągnięty. "
                    "Użyj „szukaj zapytaniem”."
                ),
            )
    return BudgetStatus(ok=True)
