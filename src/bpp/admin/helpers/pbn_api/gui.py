from django.contrib import messages
from django.urls import reverse
from django.utils.html import format_html

from bpp.admin.helpers import link_do_obiektu
from bpp.admin.helpers.pbn_api.common import (
    sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego,
    sprawdz_wysylke_do_pbn_w_parametrach_uczelni,
    sprobuj_wyslac_do_pbn,
)
from bpp.const import PBN_MAX_ROK, PBN_MIN_ROK
from bpp.models.sloty.core import ISlot
from bpp.models.sloty.exceptions import CannotAdapt, PracaNiepunktowana
from pbn_api.exceptions import (
    AlreadyEnqueuedError,
    BrakZdefiniowanegoObiektuUczelniaWSystemieError,
    CharakterFormalnyNieobslugiwanyError,
)
from pbn_export_queue.models import PBN_Export_Queue
from pbn_export_queue.tasks import task_sprobuj_wyslac_do_pbn


def sprobuj_policzyc_sloty(request, obj):
    if obj.rok >= PBN_MIN_ROK and obj.rok <= PBN_MAX_ROK:
        try:
            ISlot(obj)
            messages.success(
                request,
                format_html(
                    'Punkty dla dyscyplin dla "{}" będą mogły być obliczone.',
                    link_do_obiektu(obj),
                ),
            )
        except PracaNiepunktowana:
            # FD#645: 0 pkt to świadoma wartość (np. podręcznik, który nie
            # jest monografią naukową), nie błąd — ostrzeżenie zamiast błędu.
            messages.warning(
                request,
                format_html(
                    'Praca "{}" ma 0 punktów MNiSW, więc nie jest punktowana '
                    "— punkty dla dyscyplin nie będą liczone. Jeżeli praca "
                    "powinna mieć punkty, uzupełnij pole „Punkty MNiSW”.",
                    link_do_obiektu(obj),
                ),
            )
        except CannotAdapt as e:
            messages.error(
                request,
                format_html(
                    'Nie można obliczyć punktów dla dyscyplin dla "{}": {}',
                    link_do_obiektu(obj),
                    e,
                ),
            )
    else:
        messages.warning(
            request,
            format_html(
                'Punkty dla dyscyplin dla "{}" nie będą liczone - '
                "rok poza zakresem ({})",
                link_do_obiektu(obj),
                obj.rok,
            ),
        )


def sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui(request, obj):
    from bpp.models.uczelnia import Uczelnia

    uczelnia = Uczelnia.objects.get_for_request(request)
    try:
        res = sprawdz_wysylke_do_pbn_w_parametrach_uczelni(uczelnia)
    except BrakZdefiniowanegoObiektuUczelniaWSystemieError:
        messages.info(
            request,
            format_html(
                'Rekord "{}" nie zostanie wyeksportowany do PBN, ponieważ w '
                'systemie brakuje obiektu "Uczelnia", a co za tym idzie, '
                "jakchkolwiek ustawień",
                link_do_obiektu(obj),
            ),
        )
        return

    return res


def sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui(request, obj):
    try:
        sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego(obj.charakter_formalny)
    except CharakterFormalnyNieobslugiwanyError:
        messages.info(
            request,
            format_html(
                'Rekord "{}" nie będzie eksportowany do PBN zgodnie z '
                "ustawieniem dla charakteru formalnego.",
                link_do_obiektu(obj),
            ),
        )
        return False
    return True


def sprobuj_utworzyc_zlecenie_eksportu_do_PBN_gui(request, obj):
    if not sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui(request, obj):
        return

    try:
        res = sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui(request, obj)
    except BrakZdefiniowanegoObiektuUczelniaWSystemieError:
        messages.error(request, "Brak zdefiniowanego w systemie obiektu Uczelnia.")
        return

    if res is False or res is None:
        messages.error(request, "Wysyłka do PBN nie skonfigurowana w obiektu Uczelnia.")
        return

    # Multi-hosted: wpis kolejki niesie uczelnię z requestu (jak batch path),
    # żeby wysyłka w tle użyła właściwej konfiguracji PBN zamiast zgadywać.
    from bpp.models.uczelnia import Uczelnia

    uczelnia = Uczelnia.objects.get_for_request(request)
    try:
        # Praca współautorska kilku uczelni: wpis dla każdej z nich.
        wpisy = PBN_Export_Queue.objects.sprobuj_utworzyc_wpisy(
            request.user, obj, uczelnia=uczelnia
        )
    except AlreadyEnqueuedError:
        messages.warning(
            request, f"Rekord {obj} jest już w kolejce do eksportu do PBN."
        )
        return

    for wpis in wpisy:
        link_do_kolejki = reverse(
            "admin:pbn_export_queue_pbn_export_queue_change", args=(wpis.pk,)
        )
        dla = f" (profil uczelni {wpis.uczelnia})" if len(wpisy) > 1 else ""
        messages.info(
            request,
            format_html(
                'Utworzono zlecenie wysyłki rekordu {} w tle do PBN{}. <a href="{}">'
                "Kliknij tutaj, aby śledzić stan.</a>",
                obj,
                dla,
                link_do_kolejki,
            ),
        )
        task_sprobuj_wyslac_do_pbn.delay_on_commit(wpis.pk)
    ostrzez_o_pominietych_uczelniach(request, obj, uczelnia)


def ostrzez_o_pominietych_uczelniach(request, obj, uczelnia):
    """Ostrzeżenie, gdy praca ma autorów uczelni z wyłączoną wysyłką do PBN —
    na profil takiej uczelni praca nie pójdzie."""
    for pominieta in PBN_Export_Queue.objects.uczelnie_pominiete(obj, uczelnia):
        messages.warning(
            request,
            f"Praca ma też autorów uczelni {pominieta}, ale ta uczelnia ma "
            "wyłączoną wysyłkę do PBN — na jej profil praca nie pójdzie.",
        )


class MessagesNotificator:
    def __init__(self, request):
        self.request = request

    def info(self, msg):
        messages.info(self.request, msg)

    def warning(self, msg):
        messages.warning(self.request, msg)

    def error(self, msg):
        messages.error(self.request, msg)

    def success(self, msg):
        messages.success(self.request, msg)


def sprobuj_wyslac_do_pbn_gui(request, obj, force_upload=False, pbn_client=None):
    if not sprawdz_czy_ustawiono_wysylke_tego_charakteru_formalnego_gui(request, obj):
        return

    uczelnia = sprawdz_wysylke_do_pbn_w_parametrach_uczelni_gui(request, obj)
    if uczelnia is None:
        return

    if uczelnia is False:
        messages.error(request, "Wysyłka do PBN nie skonfigurowana w obiektu Uczelnia.")
        return

    if pbn_client is None:
        pbn_client = uczelnia.pbn_client(request.user.pbn_token_dla(uczelnia))

    wynik = sprobuj_wyslac_do_pbn(
        obj=obj,
        uczelnia=uczelnia,
        force_upload=force_upload,
        pbn_client=pbn_client,
        notificator=MessagesNotificator(request),
    )
    zakolejkuj_dla_uczelni_wspolautorow(request, obj, uczelnia)
    return wynik


def zakolejkuj_dla_uczelni_wspolautorow(request, obj, uczelnia):
    """Wysyłka „od razu” idzie na profil uczelni z requestu; na profile
    pozostałych uczelni współautorów praca trafia przez kolejkę (wpis czeka,
    aż ktoś zaloguje się tam do PBN). Przy jednej uczelni — nic."""
    for inna in PBN_Export_Queue.objects.uczelnie_wysylki(obj, uczelnia)[1:]:
        try:
            wpis = PBN_Export_Queue.objects.sprobuj_utowrzyc_wpis(
                request.user, obj, uczelnia=inna
            )
        except AlreadyEnqueuedError:
            messages.info(
                request,
                f"Wysyłka na profil uczelni {inna} już czeka w kolejce.",
            )
            continue
        messages.info(
            request,
            format_html(
                "Praca ma też autorów uczelni {} — dodano ją do kolejki "
                'wysyłki na profil tej uczelni (<a href="{}">wpis kolejki</a>).',
                inna,
                reverse(
                    "admin:pbn_export_queue_pbn_export_queue_change", args=(wpis.pk,)
                ),
            ),
        )
        task_sprobuj_wyslac_do_pbn.delay_on_commit(wpis.pk)
    ostrzez_o_pominietych_uczelniach(request, obj, uczelnia)
