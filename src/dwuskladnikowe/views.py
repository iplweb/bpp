from functools import wraps
from urllib.parse import urlencode

import segno
from django.contrib import messages
from django.contrib.auth import BACKEND_SESSION_KEY, authenticate
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from loginas.utils import is_impersonated_session

from django_bpp.external_auth import EXTERNAL_AUTH_BACKENDS
from django_bpp.reset_hasla import ma_haslo_lokalne
from dwuskladnikowe import klucze, logika, logowanie

PANEL = "dwuskladnikowe:panel"
SESJA_SEKRET = "2fa_nowy_sekret"
SESJA_KODY = "2fa_nowe_kody"
#: Od tylu pozostałych kodów przypominamy o wygenerowaniu nowych.
MALO_KODOW = 3


def _sprawdz_skladnik(request, user):
    """Sprawdza przesłany kod albo odpowiedź klucza.

    Zwraca komunikat błędu albo ``None``, gdy składnik jest poprawny.
    """
    if request.POST.get("odpowiedz_klucza"):
        if klucze.sprawdz_klucz(request, user, request.POST["odpowiedz_klucza"]):
            return None
        return _("Klucz nie został przyjęty. Spróbuj jeszcze raz.")
    try:
        rodzaj = logika.sprawdz_kod(user, request.POST.get("kod", ""))
    except logika.ZaDuzoProb as e:
        return _(
            "Zbyt wiele błędnych kodów. Spróbuj ponownie za %(minut)s min "
            "albo użyj klucza sprzętowego."
        ) % {"minut": e.minut}
    if rodzaj is None:
        return _(
            "Niepoprawny kod. Kod z aplikacji zmienia się co 30 sekund i działa "
            "tylko raz; sprawdź też, czy telefon ma dobrze ustawiony czas."
        )
    if rodzaj == "zapasowy":
        zostalo = logika.stan(user).kodow
        tekst = _("Zużyto kod zapasowy. Pozostało kodów: %(zostalo)s.") % {
            "zostalo": zostalo
        }
        if zostalo <= MALO_KODOW:
            tekst += " " + _("Wygeneruj nowe na stronie „Mój profil”.")
        messages.warning(request, tekst)
    return None


def _kontekst_skladnika(request, user, blad):
    stan = logika.stan(user)
    opcje = klucze.zacznij_logowanie(request, user)
    return {
        "blad": blad,
        "stan": stan,
        "opcje_klucza": opcje,
        # Klucz działa tylko w domenie, w której go dodano.
        "klucz_z_innej_domeny": bool(stan.klucze) and opcje is None,
    }


def _adres_logowania(request, panel_admina):
    if panel_admina:
        adres = reverse("admin:login")
    else:
        try:
            adres = reverse("local_login_form")
        except NoReverseMatch:
            # Bez logowania instytucjonalnego formularz BPP jest pod login_form.
            adres = reverse("login_form")
    dalej = logowanie.adres_powrotu(request)
    return f"{adres}?{urlencode({'next': dalej})}" if dalej else adres


@never_cache
@sensitive_post_parameters("kod", "odpowiedz_klucza")
def drugi_krok(request, panel_admina=False):
    """Drugi krok logowania — po haśle, przed ``login()``.

    ``panel_admina``: strona w wyglądzie ``/admin/login/`` (te same zasady).
    """
    krok = logowanie.pierwszy_krok(request)
    if krok is None:
        if request.user.is_authenticated:
            return redirect("/")
        messages.error(
            request, _("Logowanie wygasło. Podaj nazwę użytkownika i hasło ponownie.")
        )
        return redirect(_adres_logowania(request, panel_admina))
    blad = None
    if request.method == "POST":
        blad = _sprawdz_skladnik(request, krok.user)
        if blad is None:
            logowanie.zakoncz_logowanie(request, krok)
            return redirect(krok.dalej)
    return render(
        request,
        "dwuskladnikowe/drugi_krok_admin.html"
        if panel_admina
        else "dwuskladnikowe/drugi_krok.html",
        _kontekst_skladnika(request, krok.user, blad)
        | {
            "adres_logowania": _adres_logowania(request, panel_admina),
            "akcja": request.path,
            "title": _("Drugi krok logowania"),
        },
    )


# --- Ustawienia na stronie profilu ---------------------------------------------


def _ustawienia(widok):
    """Zalogowany właściciel konta (nie „zaloguj jako”), który przed chwilą
    potwierdził tożsamość — inaczej wystarczyłaby przejęta sesja albo cudzy
    niezablokowany komputer, żeby wyłączyć 2FA lub podpiąć własny telefon."""

    @never_cache
    @login_required
    @wraps(widok)
    def opakowany(request, *args, **kwargs):
        if is_impersonated_session(request):
            messages.error(
                request,
                _(
                    "Logowania dwuskładnikowego nie można zmieniać w trakcie "
                    "logowania jako inny użytkownik."
                ),
            )
            return redirect("bpp:profil-uzytkownika")
        if not logowanie.tozsamosc_potwierdzona(request):
            dalej = request.path if request.method == "GET" else reverse(PANEL)
            return redirect(
                f"{reverse('dwuskladnikowe:potwierdz')}?{urlencode({'next': dalej})}"
            )
        return widok(request, *args, **kwargs)

    return opakowany


def _haslo_poprawne(request):
    # Przez backendy logowania, a nie samo porównanie z bazą: działa też z LDAP
    # i liczy się do blokady django-axes.
    user = authenticate(
        request,
        username=request.user.get_username(),
        password=request.POST.get("password", ""),
    )
    return user is not None and user.pk == request.user.pk


@never_cache
@sensitive_post_parameters("password", "kod", "odpowiedz_klucza")
@login_required
def potwierdz(request):
    if is_impersonated_session(request):
        return redirect("bpp:profil-uzytkownika")
    user = request.user
    dalej = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(
        dalej, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        dalej = reverse(PANEL)

    ma_2fa = logika.ma_drugi_skladnik(user)
    # Konto, które loguje się wyłącznie u zewnętrznego dostawcy, nie ma hasła
    # do potwierdzenia — i nie potrzebuje 2FA w BPP.
    bez_hasla = (
        not ma_2fa
        and request.session.get(BACKEND_SESSION_KEY) in EXTERNAL_AUTH_BACKENDS
        and not ma_haslo_lokalne(user)
    )
    blad = None
    if request.method == "POST" and not bez_hasla:
        if ma_2fa:
            blad = _sprawdz_skladnik(request, user)
        elif not _haslo_poprawne(request):
            blad = _("Niepoprawne hasło.")
        if blad is None:
            logowanie.zapisz_potwierdzenie(request)
            return redirect(dalej)

    kontekst = {
        "ma_2fa": ma_2fa,
        "bez_hasla": bez_hasla,
        "blad": blad,
        "akcja": f"{request.path}?{urlencode({'next': dalej})}",
    }
    if ma_2fa:
        kontekst |= _kontekst_skladnika(request, user, blad)
    return render(request, "dwuskladnikowe/potwierdz.html", kontekst)


@_ustawienia
def panel(request):
    return render(
        request, "dwuskladnikowe/panel.html", {"stan": logika.stan(request.user)}
    )


def _po_dodaniu(request, komunikat):
    """Pierwszy składnik od razu dostaje kody zapasowe — bez nich zgubiony
    telefon oznaczałby utratę dostępu."""
    messages.success(request, komunikat)
    if logika.stan(request.user).kodow:
        return redirect(PANEL)
    request.session[SESJA_KODY] = logika.nowe_kody(request.user)
    return redirect("dwuskladnikowe:kody")


@sensitive_post_parameters("kod")
@_ustawienia
def aplikacja(request):
    sekret = request.session.get(SESJA_SEKRET)
    blad = None
    if request.method == "POST" and sekret:
        kod = "".join(request.POST.get("kod", "").split())
        krok = logika.pasujacy_krok(sekret, kod)
        if krok is not None:
            logika.zapisz_aplikacje(request.user, sekret, krok)
            del request.session[SESJA_SEKRET]
            return _po_dodaniu(request, _("Aplikacja została sparowana."))
        blad = _(
            "Niepoprawny kod. Wpisz aktualny kod z aplikacji i sprawdź, czy "
            "telefon ma dobrze ustawiony czas."
        )
    if not sekret:
        sekret = request.session[SESJA_SEKRET] = logika.nowy_sekret()

    adres = logika.adres_otpauth(
        sekret, request.user.get_username(), f"BPP {klucze.rp_id(request)}"
    )
    return render(
        request,
        "dwuskladnikowe/aplikacja.html",
        {
            "blad": blad,
            "kod_qr": segno.make(adres, error="m").svg_data_uri(scale=5, light="white"),
            "sekret": " ".join(sekret[i : i + 4] for i in range(0, len(sekret), 4)),
            "zmiana": logika.stan(request.user).aplikacja is not None,
        },
    )


@require_POST
@_ustawienia
def aplikacja_usun(request):
    logika.usun_aplikacje(request.user)
    logowanie.oznacz_wymog(request, request.user)
    messages.success(request, _("Aplikacja została odłączona."))
    return redirect(PANEL)


@_ustawienia
def klucz_dodaj(request):
    if logika.stan(request.user).komplet_kluczy:
        messages.error(
            request,
            _(
                "Na koncie może być najwyżej %(maks)s kluczy. Usuń któryś, "
                "żeby dodać nowy."
            )
            % {"maks": logika.MAKS_KLUCZY},
        )
        return redirect(PANEL)
    blad = None
    nazwa = request.POST.get("nazwa", "").strip()[:100]
    if request.method == "POST":
        klucz = klucze.dokoncz_rejestracje(
            request,
            request.user,
            request.POST.get("odpowiedz_klucza", ""),
            nazwa or _("Klucz"),
        )
        if klucz is not None:
            return _po_dodaniu(request, _("Klucz został dodany."))
        blad = _("Nie udało się dodać klucza. Spróbuj jeszcze raz.")
    return render(
        request,
        "dwuskladnikowe/klucz.html",
        {
            "blad": blad,
            "nazwa": nazwa,
            "opcje_klucza": klucze.zacznij_rejestracje(request, request.user),
        },
    )


@require_POST
@_ustawienia
def klucz_usun(request, pk):
    if logika.usun_klucz(request.user, pk):
        logowanie.oznacz_wymog(request, request.user)
        messages.success(request, _("Klucz został usunięty."))
    return redirect(PANEL)


@require_POST
@_ustawienia
def kody_nowe(request):
    if not logika.ma_drugi_skladnik(request.user):
        return redirect(PANEL)
    request.session[SESJA_KODY] = logika.nowe_kody(request.user)
    return redirect("dwuskladnikowe:kody")


@_ustawienia
def kody(request):
    """Pokazuje nowe kody jeden raz — w bazie są tylko ich skróty."""
    nowe = request.session.pop(SESJA_KODY, None)
    if not nowe:
        return redirect(PANEL)
    # Przy wymuszonym 2FA: z powrotem tam, dokąd użytkownik szedł.
    dalej = request.session.pop(logowanie.SESJA_WYMOG_DALEJ, None) or reverse(PANEL)
    return render(request, "dwuskladnikowe/kody.html", {"kody": nowe, "dalej": dalej})
