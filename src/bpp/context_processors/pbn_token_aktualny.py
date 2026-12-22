#: Znacznik (``extra_tags``) komunikatu o kolejce czekającej na token PBN.
#: Po nim — a nie po treści, która zależy od języka strony — rozpoznajemy,
#: że przypomnienie już wisi w kolejce komunikatów i nie dokładamy drugiego.
ZNACZNIK_KOMUNIKATU = "pbn-kolejka-bez-tokena"


def _komunikat_juz_jest(request):
    from django.contrib import messages

    existing_messages = messages.get_messages(request)
    try:
        return any(
            ZNACZNIK_KOMUNIKATU in (msg.extra_tags or "").split()
            for msg in existing_messages
        )
    finally:
        # Przeglądanie oznacza komunikaty jako użyte — zostawiamy je w kolejce,
        # żeby szablon nadal je pokazał.
        existing_messages.used = False


def pbn_token_aktualny(request):
    if not request.user.is_authenticated:
        return {}

    from bpp.models import Uczelnia

    pbn_user = request.user.get_pbn_user()
    # Token PBN jest osobny dla każdej uczelni: liczy się token uczelni,
    # na której stronie jest użytkownik, i tylko jej wpisy kolejki.
    uczelnia = Uczelnia.objects.get_for_request(request)

    if pbn_user.pbn_token_possibly_valid(uczelnia):
        return {}

    from pbn_export_queue.models import PBN_Export_Queue

    cnt = (
        PBN_Export_Queue.objects.dla_uczelni(uczelnia)
        .filter(zamowil=request.user, zakonczono_pomyslnie=None)
        .count()
    )

    # Jest zalogowany, ma rekordy, nie ma tokena z PBN
    if not cnt or _komunikat_juz_jest(request):
        return {}

    from django.contrib import messages
    from django.urls import reverse
    from django.utils.html import format_html
    from django.utils.http import urlencode
    from django.utils.translation import gettext, ngettext

    dla_uczelni = ""
    if uczelnia is not None:
        dla_uczelni = gettext(" dla uczelni %(uczelnia)s") % {"uczelnia": uczelnia}

    if pbn_user.pk == request.user.pk:
        # Zwykły tekst (bez HTML) — format_html niżej go escapuje.
        tekst = ngettext(
            "W kolejce na wysłanie do PBN czeka %(liczba)s wyedytowany przez "
            "Ciebie rekord, ale nie jesteś zalogowany/a do PBN%(dla_uczelni)s.",
            "W kolejce na wysłanie do PBN czeka %(liczba)s wyedytowanych przez "
            "Ciebie rekordów, ale nie jesteś zalogowany/a do PBN%(dla_uczelni)s.",
            cnt,
        ) % {"liczba": cnt, "dla_uczelni": dla_uczelni}
        # Powrót po autoryzacji na bieżącą stronę — adres składa serwer
        # (dawniej atrybut onclick, blokowany przez CSP bez 'unsafe-inline').
        # TokenRedirectPage i tak przepuszcza ``next`` przez _safe_local_url.
        authorize_url = "{}?{}".format(
            reverse("pbn_api:authorize"),
            urlencode({"next": request.get_full_path()}),
        )
        messages.info(
            request,
            format_html(
                '{} <a href="{}">{}</a>. ',
                tekst,
                authorize_url,
                gettext("Kliknij tutaj, aby autoryzować się w PBN"),
            ),
            extra_tags=ZNACZNIK_KOMUNIKATU,
        )
    else:
        messages.info(
            request,
            ngettext(
                "W kolejce na wysłanie do PBN czeka %(liczba)s wyedytowany przez "
                "Ciebie rekord, ale %(uzytkownik)s, z którego konta wysyłasz "
                "do PBN, nie jest zalogowany/a do PBN%(dla_uczelni)s. Przypomnij "
                "temu użytkownikowi, aby dokonał autoryzacji.",
                "W kolejce na wysłanie do PBN czeka %(liczba)s wyedytowanych przez "
                "Ciebie rekordów, ale %(uzytkownik)s, z którego konta wysyłasz "
                "do PBN, nie jest zalogowany/a do PBN%(dla_uczelni)s. Przypomnij "
                "temu użytkownikowi, aby dokonał autoryzacji.",
                cnt,
            )
            % {
                "liczba": cnt,
                "uzytkownik": pbn_user.username,
                "dla_uczelni": dla_uczelni,
            },
            extra_tags=ZNACZNIK_KOMUNIKATU,
        )

    return {}
