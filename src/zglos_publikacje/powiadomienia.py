"""Maile do zgłaszającego publikację (Mantis 1288).

Zgłaszający dostaje:

* **potwierdzenie odbioru** zaraz po wysłaniu zgłoszenia (także po
  naniesieniu poprawek, o które prosiła redakcja),
* **powiadomienie o przyjęciu**, gdy zgłoszenie trafi do bazy BPP: redaktor
  ustawi status „zaakceptowany” w adminie albo importer prac oznaczy je jako
  „zaimportowane”. Gdy znamy rekord, mail zawiera link do niego.

Maile idą w języku zgłoszenia (FD 669, ``Zgloszenie_Publikacji.jezyk``):
zgłoszenie złożone w angielskiej wersji strony dostaje szablony ``*_en``.
Mail do redakcji (``nowe_zgloszenie``) jest zawsze po polsku.

Błąd wysyłki nie może wywrócić zapisu zgłoszenia ani importu, więc jest
logowany z tracebackiem i zgłaszany do monitoringu, a funkcja zwraca
``False``.
"""

import logging

from django.utils import translation

from bpp.poczta import wyslij_szablon
from bpp.util import zaloguj_polkniety_wyjatek

logger = logging.getLogger(__name__)


def _uczelnia(zgloszenie, site_url):
    """Uczelnia, w imieniu której idzie mail (FD#672).

    Formularz zgłoszenia ustawia ``_uczelnia`` z requestu; poza nim
    (importer, admin) — uczelnia strony ``site_url``, a gdy się nie da,
    jedyna uczelnia w systemie albo ``None`` (= ustawienia ogólne).
    """
    from django.contrib.sites.models import Site

    from bpp.models import Uczelnia

    uczelnia = getattr(zgloszenie, "_uczelnia", None)
    if uczelnia is not None:
        return uczelnia
    domena = (site_url or "").split(":")[0]
    return Uczelnia.objects.uczelnia_dla_site(
        Site.objects.filter(domain=domena).first()
    )


def nazwa_szablonu(template_name, zgloszenie):
    """Szablon maila do zgłaszającego w języku zgłoszenia (FD 669)."""
    if zgloszenie.jezyk_maili == "en":
        return f"{template_name}_en"
    return template_name


def wyslij_do_zglaszajacego(uczelnia, template_name, zgloszenie, context, headers=None):
    """``wyslij_szablon`` do zgłaszającego — w języku zgłoszenia (FD 669).

    Mail renderuje się w ``translation.override`` języka zgłoszenia, więc
    daty i teksty w szablonie nie zależą od języka bieżącego żądania (np.
    zwrot wysyłany z panelu, który jest zawsze po polsku).
    """
    with translation.override(zgloszenie.jezyk_maili):
        return wyslij_szablon(
            uczelnia,
            nazwa_szablonu(template_name, zgloszenie),
            [zgloszenie.email],
            {"object": zgloszenie, **context},
            headers=headers,
        )


def _wyslij(template_name, zgloszenie, context):
    if not zgloszenie.email:
        return False
    try:
        # FD#672: nadawca i serwer SMTP uczelni, do której trafiło zgłoszenie.
        wyslij_do_zglaszajacego(
            _uczelnia(zgloszenie, context.get("site_url")),
            template_name,
            zgloszenie,
            context,
        )
    except Exception:
        # Wysyłka maila to efekt uboczny — zgłoszenie/rekord już zapisane.
        zaloguj_polkniety_wyjatek(
            f"Wysyłka maila {template_name!r} do zgłaszającego "
            f"(zgłoszenie pk={zgloszenie.pk})",
            logger=logger,
        )
        return False
    return True


def wyslij_potwierdzenie_odbioru(zgloszenie, site_url, po_poprawkach=False):
    """Mail „otrzymaliśmy Twoje zgłoszenie” do zgłaszającego."""
    return _wyslij(
        "potwierdzenie_odbioru",
        zgloszenie,
        {"site_url": site_url, "po_poprawkach": po_poprawkach},
    )


def _url_rekordu(zgloszenie, site_url):
    """Publiczny adres rekordu powstałego ze zgłoszenia albo ``None``."""
    if zgloszenie.content_type_id is None or not zgloszenie.object_id:
        return None
    try:
        rekord = zgloszenie.odpowiednik_w_bpp
    except AttributeError:
        # GenericFK na model, którego już nie ma — mail pójdzie bez linku.
        return None
    if rekord is None or not hasattr(rekord, "get_absolute_url"):
        return None
    return f"https://{site_url}{rekord.get_absolute_url()}"


def wyslij_powiadomienie_o_przyjeciu(zgloszenie, site_url):
    """Mail „Twoje zgłoszenie zostało dodane do bazy BPP” do zgłaszającego."""
    return _wyslij(
        "zgloszenie_przyjete",
        zgloszenie,
        {"site_url": site_url, "url_rekordu": _url_rekordu(zgloszenie, site_url)},
    )


def statusy_koncowe():
    """Statusy, z których zgłoszenie NIE przechodzi w „zaakceptowane” przy
    dodaniu rekordu z redagowania: już przyjęte (drugi rekord tej samej pracy
    nie wysyła drugiego maila) albo świadomie odrzucone."""
    from zglos_publikacje.models import Zgloszenie_Publikacji

    s = Zgloszenie_Publikacji.Statusy
    return (s.ZAAKCEPTOWANY, s.ZAIMPORTOWANY, s.ODRZUCONO, s.SPAM)


def oznacz_jako_przyjete(zgloszenie_pk, rekord, site_url):
    """Redaktor dodał rekord ze zgłoszenia (``?numer_zgloszenia=``): zgłoszenie
    dostaje status „zaakceptowany – dodany do bazy BPP”, wskazuje na rekord,
    traci link do edycji, a zgłaszający — po commicie — mail z linkiem.

    Zwraca ``True``, gdy zgłoszenie zostało oznaczone.
    """
    import reversion
    from django.contrib.contenttypes.models import ContentType
    from django.db import transaction
    from django.utils import timezone

    from zglos_publikacje.models import Zgloszenie_Publikacji

    zgl = (
        Zgloszenie_Publikacji.objects.filter(pk=zgloszenie_pk)
        .exclude(status__in=statusy_koncowe())
        .first()
    )
    if zgl is None:
        return False

    zgl.status = Zgloszenie_Publikacji.Statusy.ZAAKCEPTOWANY
    zgl.content_type = ContentType.objects.get_for_model(rekord)
    zgl.object_id = rekord.pk
    zgl.kod_do_edycji = None
    zgl.ostatnio_zmieniony = timezone.now()
    zgl.save(
        update_fields=[
            "status",
            "content_type",
            "object_id",
            "kod_do_edycji",
            "ostatnio_zmieniony",
        ]
    )
    # Admin rekordu zapisuje w ``reversion.create_revision`` — dokładamy
    # zgłoszenie do tej samej wersji, żeby zmiana była w jego historii.
    if reversion.is_active() and reversion.is_registered(Zgloszenie_Publikacji):
        reversion.add_to_revision(zgl)

    transaction.on_commit(lambda: wyslij_powiadomienie_o_przyjeciu(zgl, site_url))
    return True
