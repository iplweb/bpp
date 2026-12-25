"""Kto utworzył i kto ostatnio zmienił rekord — z historii admina.

``Rekord`` nie ma takich kolumn; jedynym źródłem jest ``django_admin_log``
(dopisują do niego także importery, patrz ``bpp.wersjonowanie``). Z tego
modułu korzystają: język zapytań, tabela krzyżowa i wyszukiwanie precyzyjne.

To nazwiska pracowników redakcji, więc wszędzie widzi je tylko redakcja.
"""

from dataclasses import dataclass

from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db.models import (
    Exists,
    Lookup,
    OuterRef,
    Q,
    Subquery,
    TextField,
)
from django.db.models.functions import Cast
from django.utils.translation import gettext_lazy as _

from bpp.models import (
    BppUser,
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
)
from bpp.models.fields import TupleField

MODELE_PRAC = (
    Wydawnictwo_Ciagle,
    Wydawnictwo_Zwarte,
    Patent,
    Praca_Doktorska,
    Praca_Habilitacyjna,
)


def _wpisy_prac(flagi):
    typy = ContentType.objects.get_for_models(*MODELE_PRAC).values()
    return LogEntry.objects.filter(
        content_type_id__in=[typ.pk for typ in typy],
        object_id__isnull=False,
        action_flag__in=flagi,
    )


@TupleField.register_lookup
class MaWpis(Lookup):
    """``Rekord.id`` ma wpis wśród podanych (queryset z kolumnami
    ``content_type_id``, ``object_id``).

    ``EXISTS``, a nie ``id IN (…)``: zaprzeczone ``NOT IN`` z listą większą
    niż ``work_mem`` PostgreSQL przegląda od nowa dla każdej pracy i przy
    100 tys. prac zapytanie trwało ponad 5 minut."""

    lookup_name = "ma_wpis"
    prepare_rhs = False

    def as_sql(self, compiler, connection):
        lhs, lhs_params = self.process_lhs(compiler, connection)
        wpisy, wpisy_params = compiler.compile(self.rhs)
        return (
            f"EXISTS (SELECT 1 FROM {wpisy} wpis"
            f" WHERE wpis.content_type_id = ({lhs})[1]"
            f" AND wpis.object_id = (({lhs})[2])::text)",
            (*wpisy_params, *lhs_params, *lhs_params),
        )


@dataclass(frozen=True)
class Slad:
    """Który wpis historii pracy się liczy: pierwszy „utworzono” albo
    ostatni „utworzono lub zmieniono”."""

    klucz: str
    etykieta: str
    flagi: tuple
    ostatni: bool

    def uzytkownik(self):
        """Wyrażenie dla ``Rekord``: id użytkownika albo NULL (brak wpisu).
        ``Rekord.id`` to para (content_type_id, object_id)."""
        kolejnosc = ("-action_time", "-pk") if self.ostatni else ("action_time", "pk")
        return Subquery(
            LogEntry.objects.filter(
                content_type_id=OuterRef("id__0"),
                object_id=Cast(OuterRef("id__1"), TextField()),
                action_flag__in=self.flagi,
            )
            .order_by(*kolejnosc)
            .values("user_id")[:1]
        )

    def _wpisy(self, uzytkownicy=None):
        """Wpisy, które się liczą i należą do ``uzytkownicy``; bez argumentu:
        wszystkie wpisy o tych flagach."""
        wpisy = _wpisy_prac(self.flagi)
        if uzytkownicy is not None:
            strona = "gt" if self.ostatni else "lt"
            wazniejszy = LogEntry.objects.filter(
                Q(**{f"action_time__{strona}": OuterRef("action_time")})
                | Q(action_time=OuterRef("action_time"))
                & Q(**{f"pk__{strona}": OuterRef("pk")}),
                content_type_id=OuterRef("content_type_id"),
                object_id=OuterRef("object_id"),
                action_flag__in=self.flagi,
            )
            wpisy = wpisy.filter(~Exists(wazniejszy), user__in=uzytkownicy)
        return wpisy.order_by().values("content_type_id", "object_id")

    def warunek(self, uzytkownicy, sciezka=()):
        """``Q`` na prace tych użytkowników; ``None`` = prace bez wpisu.
        ``sciezka``: relacje prowadzące do ``Rekord``."""
        pole = "__".join([*sciezka, "id", MaWpis.lookup_name])
        if uzytkownicy is None:
            return ~Q(**{pole: self._wpisy()})
        return Q(**{pole: self._wpisy(uzytkownicy)})


UTWORZYL = Slad("utworzyl", _("Utworzone przez"), (ADDITION,), ostatni=False)
OSTATNIO_ZMIENIL = Slad(
    "ostatnio_zmienil",
    _("Ostatnio zmienione przez"),
    (ADDITION, CHANGE),
    ostatni=True,
)
SLADY = (UTWORZYL, OSTATNIO_ZMIENIL)


def szukaj_uzytkownikow(tekst):
    """Użytkownicy, u których każde słowo pasuje do imienia, nazwiska albo
    loginu (kolejność słów dowolna)."""
    qs = BppUser.objects.all()
    for slowo in tekst.replace("(", " ").replace(")", " ").split():
        qs = qs.filter(
            Q(last_name__icontains=slowo)
            | Q(first_name__icontains=slowo)
            | Q(username__icontains=slowo)
        )
    return qs


def redaktorzy(tekst=""):
    """Podpowiedzi: tylko osoby, które mają wpis w historii jakiejś pracy."""
    return (
        szukaj_uzytkownikow(tekst)
        .filter(pk__in=_wpisy_prac((ADDITION, CHANGE)).values("user_id"))
        .order_by("last_name", "first_name", "username")
    )
