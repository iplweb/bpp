"""Zakładka „POL-on” na stronie (poza panelem admina): połączenie
użytkownika z POL-on (logowanie z OTP, wybór instytucji), pobieranie danych
jego tokenem oraz importy dyscyplin i autorów z podglądem zmian.

Dostęp: superużytkownik albo osoba z uprawnieniem „add” na połączeniu
z POL-on (``polon_api.add_polontoken``) — tak samo jak dotąd w adminie.
Surowe pobrane rekordy i ich historia zostają w adminie (tylko odczyt).
"""

from datetime import UTC, datetime, timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from polon2_client import PolonError, PolonReloginRequired

from .forms import (
    ImportAutorowForm,
    ImportDyscyplinForm,
    ImportNieobecnosciForm,
    PolaczForm,
    WybierzInstytucjeForm,
)
from .models import (
    KOMUNIKAT_PONOWNE_LOGOWANIE,
    ImportAutorowPolon,
    InstytucjaNiepasujaca,
    NiegotowePolaczenie,
    PolonInstytucja,
    PolonPobranie,
    PolonRekord,
    PolonToken,
    RodzajDanych,
    WierszImportuAutorowPolon,
    niezgodnosc_z_uczelnia,
)
from .straz import (
    BEZ_POSTEPU_MINUT,
    ostatni_postep,
    przerwij_pobieranie,
    straz_pobierania,
)
from .teksty import tekst_z_polon

UPRAWNIENIE = "polon_api.add_polontoken"

KOMUNIKAT_POBIERANIE_TRWA = (
    "Pobieranie danych z POL-on dla tej uczelni już trwa — poczekaj na "
    "jego koniec (stan na stronie „POL-on”)."
)


def ma_dostep(user) -> bool:
    """Czy użytkownik widzi zakładkę „POL-on” (menu i strony)."""
    return user.is_authenticated and (user.is_superuser or user.has_perm(UPRAWNIENIE))


def wymaga_dostepu(widok):
    @login_required
    @wraps(widok)
    def opakowany(request, *args, **kwargs):
        if not ma_dostep(request.user):
            raise PermissionDenied
        return widok(request, *args, **kwargs)

    return opakowany


def _url(nazwa, *args):
    return reverse(f"polon_api:{nazwa}", args=args)


def token_uzytkownika(user) -> PolonToken | None:
    return (
        PolonToken.objects.select_related("uczelnia")
        .filter(uzytkownik_id=user.pk)
        .first()
    )


def uczelnia_do_importu(token):
    """Uczelnia, której dotyczą importy użytkownika: z jego połączenia z
    POL-on, a bez połączenia — jedyna uczelnia powiązana z POL-on.
    Importy nie łączą się z API (korzystają z pobranych rekordów)."""
    if token is not None and token.uczelnia_id:
        return token.uczelnia
    powiazania = list(PolonInstytucja.objects.select_related("uczelnia")[:2])
    if len(powiazania) == 1:
        return powiazania[0].uczelnia
    return None


STANY_IMPORTU = {
    "NOT_STARTED": "w kolejce",
    "STARTED": "w toku",
    "FINISHED_OK": "zakończony",
    "FINISHED_ERROR": "błąd",
    "CANCELLED": "anulowany",
}


def _ze_stanem(importy):
    """Lista importów z opisem stanu (``stan``) do wyświetlenia."""
    wynik = list(importy)
    for imp in wynik:
        imp.stan = STANY_IMPORTU.get(imp.get_state(), imp.get_state())
    return wynik


def _ma_szczegoly(uczelnia):
    return PolonRekord.objects.filter(
        uczelnia=uczelnia,
        rodzaj=RodzajDanych.PRACOWNIK,
        szczegoly_pobrano__isnull=False,
    ).exists()


#: Jak długo po kliknięciu „Pobierz” czekamy, aż zadanie w tle zacznie
#: pobieranie (strona pokazuje wtedy „uruchamianie…” zamiast przycisku).
CZEKAJ_NA_START = timedelta(minutes=2)


def _czas_zlecenia(request):
    """Chwila kliknięcia „Pobierz” z parametru ``zlecono`` (znacznik
    czasu w sekundach) albo ``None``."""
    try:
        return datetime.fromtimestamp(float(request.GET["zlecono"]), tz=UTC)
    except (KeyError, ValueError, OverflowError):
        return None


def _bez_postepu_minut(powiazanie):
    """Ile pełnych minut trwające pobieranie stoi bez postępu (0, gdy idzie
    albo nie trwa)."""
    if not (powiazanie and powiazanie.pobieranie_trwa):
        return 0
    ostatni = ostatni_postep(powiazanie)
    return int((timezone.now() - ostatni).total_seconds() // 60) if ostatni else 0


def stan_pobierania(uczelnia, powiazanie, zlecono=None):
    """Postęp bieżącego pobierania (albo wynik ostatniego) dla uczelni:
    wiersz na każdy rodzaj danych w kolejności pobierania.

    Pobieranie jednego zlecenia to kolejne :class:`PolonPobranie` (po
    jednym na rodzaj) od chwili zajęcia znacznika
    :attr:`PolonInstytucja.pobieranie_od`. U pracowników najdłużej trwa
    pobieranie szczegółów (kilkanaście zapytań na osobę) — to ono wyznacza
    pasek postępu.
    """
    trwa = bool(powiazanie and powiazanie.pobieranie_trwa)
    pobrania = PolonPobranie.objects.filter(uczelnia=uczelnia)
    uruchamianie = (
        not trwa
        and zlecono is not None
        and timezone.now() - zlecono < CZEKAJ_NA_START
        and not pobrania.filter(rozpoczeto__gte=zlecono).exists()
    )
    if trwa:
        pobrania = pobrania.filter(rozpoczeto__gte=powiazanie.pobieranie_od)
    najnowsze = {}
    for p in pobrania.order_by("-rozpoczeto")[:50]:
        najnowsze.setdefault(p.rodzaj, p)
    wiersze = []
    for rodzaj in RodzajDanych:
        p = najnowsze.get(rodzaj.value)
        wiersz = {"rodzaj": rodzaj.label, "pobranie": p, "procent": None}
        if p is None:
            wiersz["opis"] = "czeka" if trwa else "jeszcze nie pobierano"
            wiersz["procent"] = 0 if trwa else None
        elif p.status == PolonPobranie.Status.W_TOKU:
            wiersz.update(_opis_w_toku(p), aktywny=True)
        else:
            wiersz["opis"] = (
                f"{p.get_status_display()}: {p.liczba_rekordow} rekordów"
                + (f", szczegóły: {p.liczba_szczegolow}" if p.liczba_szczegolow else "")
            )
            wiersz["procent"] = 100
        wiersze.append(wiersz)
    procenty = [w["procent"] for w in wiersze if w["procent"] is not None]
    # Pracownicy (ze szczegółami) to niemal cała praca.
    wagi = [8 if i == 0 else 1 for i, _ in enumerate(wiersze)]
    ogolem = None
    if trwa and procenty:
        ogolem = sum(
            (w["procent"] or 0) * waga for w, waga in zip(wiersze, wagi, strict=True)
        ) // sum(wagi)
    return {
        "trwa": trwa,
        "bez_postepu": _bez_postepu_minut(powiazanie) if trwa else 0,
        "przerwanie_po": BEZ_POSTEPU_MINUT,
        "uruchamianie": uruchamianie,
        "zlecono": zlecono.timestamp() if uruchamianie else None,
        "wiersze": wiersze,
        "ogolem": ogolem,
        "powiazanie": powiazanie,
    }


def _opis_w_toku(pobranie):
    """Opis, procent i szacowany koniec trwającego pobierania jednego
    rodzaju — z bieżącego etapu (:attr:`PolonPobranie.postep`)."""
    etap = pobranie.postep or {}
    if etap.get("etap") == "szczegoly":
        z = max(etap.get("z") or 1, 1)
        na_osobe = max(etap.get("zapytan_na_osobe") or 1, 1)
        gotowe = etap.get("gotowe") or 0
        # Postęp w zapytaniach (także pracowników w toku), nie mniejszy
        # niż w skończonych pracownikach.
        zrobione = max(gotowe, (etap.get("zapytania") or 0) / na_osobe)
        naraz = etap.get("naraz") or 1
        return {
            "opis": f"szczegóły pracowników: {gotowe} z {z}",
            "szczegol": (
                f"wysłano {etap.get('zapytania') or 0} z ok. {z * na_osobe} "
                f"zapytań do POL-on" + (f", {naraz} naraz" if naraz > 1 else "")
            ),
            "procent": min(99, int(100 * zrobione / z)),
            "koniec": _szacowany_koniec(etap.get("od"), zrobione, z),
        }
    if etap.get("etap") == "wersje":
        return {"opis": "zapisywanie historii zmian rekordów", "procent": 99}
    strona = etap.get("strona") or pobranie.liczba_stron + 1
    stron = etap.get("stron")
    opis = f"lista: strona {strona}" + (f" z {stron}" if stron else "")
    return {
        "opis": f"{opis}, pobrano {pobranie.liczba_rekordow} rekordów",
        "procent": 1,
    }


def _szacowany_koniec(od, zrobione, razem):
    """Przewidywany koniec pobierania szczegółów (tempo od ich początku,
    ``od`` w ISO 8601) albo ``None``, gdy za wcześnie na szacunek."""
    if not od or zrobione < 1:
        return None
    try:
        poczatek = datetime.fromisoformat(od)
    except ValueError:
        return None
    uplynelo = timezone.now() - poczatek
    return timezone.now() + uplynelo / zrobione * (razem - zrobione)


@wymaga_dostepu
def glowna(request):
    token = token_uzytkownika(request.user)
    powiazanie = token.powiazanie() if token is not None else None
    uczelnia = uczelnia_do_importu(token)
    importy_autorow = importy_dyscyplin = importy_nieobecnosci = ()
    postep = None
    if uczelnia is not None:
        powiazanie = _po_strazniku(powiazanie)
        postep = stan_pobierania(uczelnia, powiazanie, _czas_zlecenia(request))

        from import_polon.models import ImportPlikuAbsencji, ImportPlikuPolon

        importy_nieobecnosci = _ze_stanem(
            ImportPlikuAbsencji.objects.filter(
                uczelnia=uczelnia, zrodlo=ImportPlikuAbsencji.Zrodlo.API
            ).order_by("-created_on")[:5]
        )
        importy_autorow = _ze_stanem(
            ImportAutorowPolon.objects.filter(uczelnia=uczelnia).order_by(
                "-created_on"
            )[:5]
        )
        importy_dyscyplin = _ze_stanem(
            ImportPlikuPolon.objects.filter(
                uczelnia=uczelnia, zrodlo=ImportPlikuPolon.Zrodlo.API
            ).order_by("-created_on")[:5]
        )
    return TemplateResponse(
        request,
        "polon_api/glowna.html",
        {
            "token": token,
            "powiazanie": powiazanie,
            "uczelnia_importu": uczelnia,
            "postep": postep,
            "ma_szczegoly": uczelnia is not None and _ma_szczegoly(uczelnia),
            "importy_autorow": importy_autorow,
            "importy_dyscyplin": importy_dyscyplin,
            "importy_nieobecnosci": importy_nieobecnosci,
            "przepiecie": _do_przepiecia(token) is not None
            and moze_przepiac(request.user),
        },
    )


@wymaga_dostepu
def postep(request):
    """Fragment z postępem pobierania (odświeżany przez htmx). Gdy
    pobieranie właśnie się skończyło, przeładowuje całą stronę, żeby
    pokazać aktualny krok importów."""
    token = token_uzytkownika(request.user)
    powiazanie = token.powiazanie() if token is not None else None
    uczelnia = uczelnia_do_importu(token)
    if uczelnia is None:
        return HttpResponse("")
    powiazanie = _po_strazniku(powiazanie)
    stan = stan_pobierania(uczelnia, powiazanie, _czas_zlecenia(request))
    if not stan["trwa"] and not stan["uruchamianie"] and request.GET.get("trwalo"):
        odpowiedz = HttpResponse("")
        odpowiedz["HX-Refresh"] = "true"
        return odpowiedz
    return TemplateResponse(request, "polon_api/_postep.html", {"postep": stan})


@wymaga_dostepu
def polaczenie(request):
    """Szczegóły połączenia z POL-on: stan tokena, instytucja, ponowne
    logowanie i wylogowanie."""
    token = token_uzytkownika(request.user)
    return TemplateResponse(
        request,
        "polon_api/polaczenie.html",
        {
            "token": token,
            "powiazanie": token.powiazanie() if token is not None else None,
            "przepiecie": _do_przepiecia(token) is not None
            and moze_przepiac(request.user),
        },
    )


@wymaga_dostepu
def zaloguj(request):
    token = token_uzytkownika(request.user)
    initial = {}
    if token is not None:
        initial = {
            "uczelnia": token.uczelnia,
            "srodowisko": token.srodowisko,
            "login": token.login,
        }
    form = PolaczForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        dane = form.cleaned_data
        obj, _ = PolonToken.objects.get_or_create(uzytkownik=request.user)
        if (
            obj.srodowisko != dane["srodowisko"]
            or obj.uczelnia_id != dane["uczelnia"].pk
        ):
            obj.instytucja_uuid = None
            obj.instytucja_nazwa = ""
        obj.uczelnia = dane["uczelnia"]
        obj.srodowisko = dane["srodowisko"]
        obj.login = dane["login"]
        obj.refresh_token = form.token.refresh_token
        obj.refresh_wygasa = form.token.refresh_expires_at
        obj.zalogowano = timezone.now()
        obj.wymaga_ponownego_logowania = False
        obj.ostatni_blad = ""
        obj.save()
        messages.success(request, "Zalogowano do POL-on. Token zapisano.")
        return HttpResponseRedirect(_url("instytucja"))

    return TemplateResponse(
        request, "polon_api/zaloguj.html", {"form": form, "token": token}
    )


def _instytucje_do_wyboru(token, instytucje, metoda):
    """Instytucje, które użytkownik może wybrać dla uczelni tokena, albo
    komunikat, dlaczego żadnej: ``(lista, blad)``.

    Konto MCL może mieć role w kilku instytucjach — do wyboru są tylko te,
    które odpowiadają uczelni w BPP (UUID z PBN albo nazwa). Gdy uczelnia
    ma już parę w POL-on, wybór jest przesądzony (zmianę pary robi
    superużytkownik w adminie, na stronie uczelni).
    """
    pasujace = [i for i in instytucje if token.pasuje_do_uczelni(i.id, i.name)]
    if not pasujace:
        return [], (
            f"Żadna z instytucji, w których Twoje konto ma role w POL-on "
            f"({', '.join(i.name for i in instytucje)}), nie odpowiada "
            f"uczelni {token.uczelnia} w BPP — nie można pobierać danych. "
            + niezgodnosc_z_uczelnia(
                token.uczelnia, instytucje[0].id, instytucje[0].name
            )
        )
    para = PolonInstytucja.objects.filter(uczelnia_id=token.uczelnia_id).first()
    if para is None or metoda == "POST":
        return pasujace, ""
    zgodne = [i for i in pasujace if i.id == str(para.instytucja_uuid)]
    if zgodne:
        return zgodne, ""
    return [], (
        f"Uczelnia {token.uczelnia} jest sparowana z instytucją POL-on "
        f"„{para.instytucja_nazwa}” ({para.instytucja_uuid}), a Twoje "
        "konto nie ma w niej ról — nie możesz pobierać danych tej "
        "uczelni. Parę zmienia superużytkownik w panelu redagowania "
        "(strona uczelni, zakładka „POL-on”)."
    )


def _zapisz_wybor_instytucji(request, token, form):
    uuid = form.cleaned_data["instytucja"]
    try:
        komunikaty = token.wybierz_instytucje(uuid, form.instytucje[uuid])
    except InstytucjaNiepasujaca as e:
        messages.error(request, str(e))
        return HttpResponseRedirect(_url("glowna"))
    messages.success(request, f"Wybrano instytucję: {token.instytucja_nazwa}.")
    if _do_przepiecia(token) is not None and moze_przepiac(request.user):
        # Zamiast ostrzeżenia „pobieranie zablokowane” — pytanie o przepięcie.
        return HttpResponseRedirect(_url("przepnij_instytucje"))
    for poziom, tekst in komunikaty:
        getattr(messages, poziom)(request, tekst)
    return HttpResponseRedirect(_url("glowna"))


@wymaga_dostepu
def instytucja(request):
    token = token_uzytkownika(request.user)
    glowna_url = _url("glowna")
    if token is None or not token.refresh_token:
        messages.error(request, "Najpierw zaloguj się do POL-on.")
        return HttpResponseRedirect(_url("zaloguj"))
    try:
        instytucje = token.klient().institutions()
    except PolonReloginRequired as e:
        token.oznacz_wymaga_logowania(e)
        messages.error(request, KOMUNIKAT_PONOWNE_LOGOWANIE)
        return HttpResponseRedirect(_url("zaloguj"))
    except PolonError as e:
        messages.error(
            request, f"Nie udało się pobrać listy instytucji: {tekst_z_polon(e)}"
        )
        return HttpResponseRedirect(glowna_url)

    if not instytucje:
        messages.error(
            request,
            "Konto nie ma aktywnych ról w żadnej instytucji POL-on — "
            "poproś administratora instytucji o nadanie ról *_PODGLAD.",
        )
        return HttpResponseRedirect(glowna_url)

    instytucje, blad = _instytucje_do_wyboru(token, instytucje, request.method)
    if blad:
        messages.error(request, blad)
        return HttpResponseRedirect(glowna_url)

    form = WybierzInstytucjeForm(
        request.POST or None,
        instytucje=instytucje,
        initial={"instytucja": str(token.instytucja_uuid or "")},
    )
    if len(instytucje) == 1 and request.method != "POST":
        form = WybierzInstytucjeForm(
            {"instytucja": instytucje[0].id}, instytucje=instytucje
        )
    if form.is_valid():
        return _zapisz_wybor_instytucji(request, token, form)

    return TemplateResponse(
        request, "polon_api/instytucja.html", {"form": form, "token": token}
    )


def moze_przepiac(user) -> bool:
    """Czy użytkownik może zmienić powiązanie uczelni z instytucją POL-on."""
    return user.is_superuser or user.has_perm("polon_api.change_poloninstytucja")


def _do_przepiecia(token):
    """Powiązanie uczelni, które różni się od instytucji (albo środowiska)
    wybranej w ``token`` — kandydat do przepięcia; inaczej ``None``."""
    if token is None or not token.instytucja_uuid or not token.uczelnia_id:
        return None
    powiazanie = token.powiazanie()
    if powiazanie is None or powiazanie.zgodna(token):
        return None
    if niezgodnosc_z_uczelnia(
        token.uczelnia, token.instytucja_uuid, token.instytucja_nazwa
    ):
        return None  # instytucja w ogóle nie pasuje do uczelni — nie przepinamy
    return powiazanie


@wymaga_dostepu
def przepnij_instytucje(request):
    """Przepięcie uczelni na instytucję (i środowisko) wybraną przy
    logowaniu — z usunięciem danych pobranych z poprzedniej."""
    token = token_uzytkownika(request.user)
    powiazanie = _do_przepiecia(token)
    if powiazanie is None:
        return HttpResponseRedirect(_url("glowna"))
    if not moze_przepiac(request.user):
        raise PermissionDenied
    if request.method == "POST":
        try:
            usuniete = powiazanie.przepnij(token, request.user)
        except (NiegotowePolaczenie, InstytucjaNiepasujaca) as e:
            messages.error(request, str(e))
            return HttpResponseRedirect(_url("glowna"))
        messages.success(
            request,
            f"Uczelnię {powiazanie.uczelnia} powiązano z instytucją POL-on "
            f"„{powiazanie.instytucja_nazwa}” (środowisko "
            f"{powiazanie.srodowisko}). Usunięto dane pobrane z poprzedniej: "
            f"{usuniete['rekordow']} rekordów, {usuniete['pobran']} pobrań. "
            "Pobierz dane od nowa.",
        )
        return HttpResponseRedirect(_url("glowna"))
    return TemplateResponse(
        request,
        "polon_api/przepnij_instytucje.html",
        {
            "token": token,
            "powiazanie": powiazanie,
            "do_usuniecia": powiazanie.dane_do_usuniecia(),
        },
    )


def _po_strazniku(powiazanie):
    """Strażnik pobierania także przy oglądaniu strony (gdy beat Celery nie
    działa, np. lokalnie) — zawieszone pobieranie od razu widać jako
    przerwane."""
    if powiazanie is not None and powiazanie.pobieranie_trwa:
        straz_pobierania()
        powiazanie.refresh_from_db(fields=["pobieranie_od"])
    return powiazanie


@wymaga_dostepu
@require_POST
def anuluj(request):
    """Przycisk „Anuluj pobieranie”: przerywa trwające pobieranie uczelni."""
    token = token_uzytkownika(request.user)
    uczelnia = uczelnia_do_importu(token)
    if uczelnia is not None and przerwij_pobieranie(
        uczelnia,
        f"Pobieranie anulowane przez użytkownika {request.user} "
        f"({timezone.localtime():%H:%M}).",
    ):
        messages.info(request, "Pobieranie anulowane. Możesz pobrać dane ponownie.")
    else:
        messages.warning(request, "Żadne pobieranie nie trwa.")
    return HttpResponseRedirect(_url("glowna"))


@require_POST
@wymaga_dostepu
def pobierz(request):
    token = token_uzytkownika(request.user)
    powiazanie = token.powiazanie() if token is not None else None
    if token is None or not token.gotowe:
        messages.error(
            request,
            token.status() if token else "Najpierw zaloguj się do POL-on.",
        )
    elif powiazanie.pobieranie_trwa:
        messages.warning(request, KOMUNIKAT_POBIERANIE_TRWA)
    else:
        from .tasks import pobierz_dane_polon

        uzytkownik_id = request.user.pk
        transaction.on_commit(lambda: pobierz_dane_polon.delay(uzytkownik_id))
        messages.info(
            request,
            f"Zlecono pobieranie danych uczelni {token.uczelnia} z POL-on "
            "Twoim tokenem w tle. Po zakończeniu uruchom import dyscyplin "
            "lub autorów.",
        )
        return HttpResponseRedirect(
            f"{_url('glowna')}?zlecono={timezone.now().timestamp():.0f}"
        )
    return HttpResponseRedirect(_url("glowna"))


@require_POST
@wymaga_dostepu
def wyloguj(request):
    usuniete, _ = PolonToken.objects.filter(uzytkownik_id=request.user.pk).delete()
    if usuniete:
        messages.success(
            request,
            "Wylogowano z POL-on — token usunięto z BPP. Pobrane dane zostają.",
        )
    return HttpResponseRedirect(_url("glowna"))


def _uczelnia_albo_komunikat(request):
    token = token_uzytkownika(request.user)
    uczelnia = uczelnia_do_importu(token)
    if uczelnia is not None:
        return uczelnia
    if token is None:
        tekst = format_html(
            "Import korzysta z danych pobranych z POL-on — najpierw "
            '<a href="{}">zaloguj się do POL-on</a>.',
            _url("zaloguj"),
        )
    else:
        # Zalogowany, ale z dostępem do kilku instytucji i bez wybranej.
        tekst = format_html(
            'Najpierw <a href="{}">wskaż instytucję w POL-on</a>, której '
            "dotyczy import.",
            _url("instytucja"),
        )
    messages.warning(request, tekst)
    return None


def _formularz_importu(request, uczelnia, form, tytul, opis):
    return TemplateResponse(
        request,
        "polon_api/import.html",
        {
            "tytul": tytul,
            "opis": opis,
            "form": form,
            "uczelnia": uczelnia,
            "bez_szczegolow": not _ma_szczegoly(uczelnia),
        },
    )


@wymaga_dostepu
def import_dyscyplin(request):
    """Import dyscyplin = import POLON (aplikacja ``import_polon``) ze
    źródłem „API POL-on”: ten sam podgląd, wyniki i „Zapisz do bazy”."""
    from import_polon.models import ImportPlikuPolon

    uczelnia = _uczelnia_albo_komunikat(request)
    if uczelnia is None:
        return HttpResponseRedirect(_url("glowna"))
    from .import_dyscyplin import pierwszy_rok_danych

    form = ImportDyscyplinForm(
        request.POST if request.method == "POST" else None,
        initial={"rok": timezone.localdate().year},
        pierwszy_rok=pierwszy_rok_danych(uczelnia),
    )
    if request.method == "POST" and form.is_valid():
        imp = ImportPlikuPolon.objects.create(
            owner=request.user,
            uczelnia=uczelnia,
            zrodlo=ImportPlikuPolon.Zrodlo.API,
            rok=form.cleaned_data["rok"],
            ukryj_niezmatchowanych_autorow=form.cleaned_data[
                "ukryj_niezmatchowanych_autorow"
            ],
            pomin_uproszczone=form.cleaned_data["pomin_uproszczone"],
            # Wszyscy pracownicy z API są z instytucji uczelni.
            ignoruj_miejsce_pracy=True,
            zapisz_zmiany_do_bazy=False,
        )
        transaction.on_commit(imp.enqueue)
        return HttpResponseRedirect(imp.get_absolute_url())
    return _formularz_importu(
        request,
        uczelnia,
        form,
        "Import dyscyplin autorów z POL-on",
        "Oświadczenia o dyscyplinach i o zaliczeniu do liczby N, udziały "
        "procentowe, wymiar etatu i grupa stanowisk z pobranych danych "
        "POL-on → dyscypliny autorów w BPP dla wybranego roku. Najpierw "
        "powstaje podgląd zmian; zapis do bazy to osobny krok.",
    )


@wymaga_dostepu
def import_nieobecnosci(request):
    """Import nieobecności = import absencji (aplikacja ``import_polon``) ze
    źródłem „API POL-on”: ten sam podgląd, wyniki, zapis i cofanie."""
    from import_polon.models import ImportPlikuAbsencji

    uczelnia = _uczelnia_albo_komunikat(request)
    if uczelnia is None:
        return HttpResponseRedirect(_url("glowna"))
    form = ImportNieobecnosciForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        imp = ImportPlikuAbsencji.objects.create(
            owner=request.user,
            uczelnia=uczelnia,
            zrodlo=ImportPlikuAbsencji.Zrodlo.API,
            zapisz_zmiany_do_bazy=False,
        )
        transaction.on_commit(imp.enqueue)
        return HttpResponseRedirect(imp.get_absolute_url())
    return _formularz_importu(
        request,
        uczelnia,
        form,
        "Import nieobecności z POL-on",
        "Nieobecności pracowników w instytucji uczelni (liczba dni w kolejnych "
        "latach) z pobranych danych POL-on → absencje autorów w BPP — to samo, "
        "co import absencji z pliku XLSX z POL-on. Nieobecności w innych "
        "instytucjach są tylko pokazywane. Najpierw powstaje podgląd zmian; "
        "zapis do bazy to osobny krok.",
    )


@wymaga_dostepu
def import_autorow(request):
    uczelnia = _uczelnia_albo_komunikat(request)
    if uczelnia is None:
        return HttpResponseRedirect(_url("glowna"))
    form = ImportAutorowForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        imp = ImportAutorowPolon.objects.create(
            owner=request.user,
            uczelnia=uczelnia,
            aktualizuj_tytuly=form.cleaned_data["aktualizuj_tytuly"],
            pomin_uproszczone=form.cleaned_data["pomin_uproszczone"],
        )
        transaction.on_commit(imp.enqueue)
        return HttpResponseRedirect(imp.get_absolute_url())
    return _formularz_importu(
        request,
        uczelnia,
        form,
        "Import autorów z POL-on",
        "Dopasowanie pracowników POL-on do autorów BPP i uzupełnienie "
        "pustych pól: identyfikator POL-on, ORCID, tytuł, a w bieżącym "
        "zatrudnieniu — grupa pracownicza, wymiar etatu, stanowisko, "
        "funkcja. Najpierw powstaje podgląd zmian; zapis to osobny krok. "
        "Nowych autorów nie tworzymy.",
    )


WIERSZY_NA_STRONIE = (25, 50, 100, 250)


def _wiersze_importu_autorow(request, imp):
    """Wiersze importu autorów po filtrach z adresu (stan, nazwisko) —
    wspólne dla listy i eksportu XLSX."""
    wiersze = imp.wiersze.select_related("autor").order_by("osoba", "pk")
    status = request.GET.get("status", "")
    if status in WierszImportuAutorowPolon.Status.values:
        wiersze = wiersze.filter(status=status)
    else:
        status = ""
    szukaj = request.GET.get("q", "").strip()
    if szukaj:
        wiersze = wiersze.filter(osoba__icontains=szukaj)
    return wiersze, status, szukaj


@wymaga_dostepu
def wyniki_importu_autorow(request, pk):
    imp = get_object_or_404(ImportAutorowPolon, pk=pk)
    wiersze, status, szukaj = _wiersze_importu_autorow(request, imp)
    try:
        na_stronie = int(request.GET.get("na_stronie", ""))
    except ValueError:
        na_stronie = WIERSZY_NA_STRONIE[0]
    if na_stronie not in WIERSZY_NA_STRONIE:
        na_stronie = WIERSZY_NA_STRONIE[0]
    paginator = Paginator(wiersze, na_stronie)
    strona = paginator.get_page(request.GET.get("page"))
    return TemplateResponse(
        request,
        "polon_api/wyniki_importu_autorow.html",
        {
            "imp": imp,
            "strona": strona,
            # Nazwy jak w ListView — dla pagination/pagination_with_anchor.html.
            "page_obj": strona,
            "paginator": paginator,
            "is_paginated": strona.has_other_pages(),
            "statusy": WierszImportuAutorowPolon.Status.choices,
            "status": status,
            "q": szukaj,
            "na_stronie": na_stronie,
            "wierszy_na_stronie": WIERSZY_NA_STRONIE,
        },
    )


@wymaga_dostepu
def wyniki_importu_autorow_xlsx(request, pk):
    """Lista zmian importu autorów (z bieżącymi filtrami) jako arkusz XLSX."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    imp = get_object_or_404(ImportAutorowPolon, pk=pk)
    wiersze, _status, _szukaj = _wiersze_importu_autorow(request, imp)

    wb = Workbook()
    ws = wb.active
    ws.title = "Import autorów z POL-on"
    naglowki = [
        "Pracownik w POL-on",
        "Identyfikator POL-on",
        "Autor w BPP",
        "ID autora w BPP",
        "Stan",
        "Zmiany",
        "Uwagi",
    ]
    ws.append(naglowki)
    for komorka in ws[1]:
        komorka.font = Font(bold=True)
    for w in wiersze.iterator():
        ws.append(
            [
                w.osoba,
                w.polon_id,
                str(w.autor) if w.autor else "",
                w.autor_id or "",
                w.get_status_display(),
                "\n".join(str(z) for z in w.zmiany),
                "\n".join(str(u) for u in w.uwagi),
            ]
        )
    for kolumna, szerokosc in zip("ABCDEFG", (30, 38, 30, 12, 16, 70, 50), strict=True):
        ws.column_dimensions[kolumna].width = szerokosc
    for wiersz in ws.iter_rows(min_row=2, min_col=6, max_col=7):
        for komorka in wiersz:
            komorka.alignment = Alignment(wrap_text=True, vertical="top")
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"

    odpowiedz = HttpResponse(
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    )
    nazwa = f"import-autorow-polon-{imp.created_on:%Y-%m-%d}.xlsx"
    odpowiedz["Content-Disposition"] = f'attachment; filename="{nazwa}"'
    wb.save(odpowiedz)
    return odpowiedz


@wymaga_dostepu
def cofnij_import_autorow(request, pk):
    from import_polon.cofanie_widok import widok_cofniecia

    imp = get_object_or_404(ImportAutorowPolon, pk=pk)
    return widok_cofniecia(
        request,
        imp,
        tytul="Cofnięcie importu autorów z POL-on",
        opis_importu=f"import autorów z POL-on nr {imp.pk}",
        url_wynikow=_url("import_autorow_wyniki", imp.pk) + "?status=zmiany",
    )


@wymaga_dostepu
def zastosuj_import_autorow(request, pk):
    """Podgląd → zapis: ponowny przebieg z zapisem do bazy (jak „Zapisz
    do bazy” w imporcie POLON z pliku)."""
    imp = get_object_or_404(ImportAutorowPolon, pk=pk)
    if imp.owner_id != request.user.pk:
        raise PermissionDenied
    if request.method == "POST":
        with transaction.atomic():
            imp = ImportAutorowPolon.objects.select_for_update().get(pk=imp.pk)
            if imp.finished_successfully and not imp.zapisz_zmiany_do_bazy:
                imp.zapisz_zmiany_do_bazy = True
                imp.on_restart()
                pola = imp.reset_liveops_state()
                imp.save(update_fields=["zapisz_zmiany_do_bazy", *pola])
                transaction.on_commit(imp.enqueue)
            else:
                messages.error(
                    request,
                    "Zapisać można tylko zakończony podgląd, który jeszcze "
                    "nie był zapisany.",
                )
        return HttpResponseRedirect(imp.get_absolute_url())
    return TemplateResponse(
        request, "polon_api/zastosuj_import_autorow.html", {"imp": imp}
    )


# --- Struktura uczelni: POL-on ↔ jednostki BPP ------------------------------


def _uprawnienia_struktury(user, operacje):
    """Brakujące uprawnienia do planu zmian (lista komunikatów)."""
    braki = []
    if any(not op.dopisanie for op in operacje) and not user.has_perm(
        "bpp.change_jednostka"
    ):
        braki.append("Powiązanie jednostek wymaga uprawnienia do zmiany jednostek.")
    if any(op.dopisanie for op in operacje) and not user.has_perm("bpp.add_jednostka"):
        braki.append("Dopisanie jednostek wymaga uprawnienia do dodawania jednostek.")
    return braki


def _plan_struktury(request, uczelnia):
    from . import struktura

    porownanie = struktura.porownaj(uczelnia)
    akcje = struktura.akcje_z_formularza(request.POST)
    operacje, bledy = struktura.zaplanuj(porownanie, akcje)
    bledy += _uprawnienia_struktury(request.user, operacje)
    return porownanie, akcje, operacje, bledy


@wymaga_dostepu
def struktura(request):
    """Porównanie jednostek z POL-on z jednostkami BPP; wybór zmian
    (powiązanie / dopisanie) idzie do podglądu."""
    from . import struktura as s

    uczelnia = _uczelnia_albo_komunikat(request)
    if uczelnia is None:
        return HttpResponseRedirect(_url("glowna"))
    porownanie = s.porownaj(uczelnia)
    stan = request.GET.get("stan", "")
    if stan not in s.Stan.values:
        stan = ""
    wiersze = [w for w in porownanie.wiersze if not stan or w.stan == stan]
    return TemplateResponse(
        request,
        "polon_api/struktura.html",
        {
            "uczelnia": uczelnia,
            "porownanie": porownanie,
            "wiersze": wiersze,
            "stan": stan,
            "stany": s.Stan.choices,
            "Stan": s.Stan,
            "AKCJA_DOPISZ": s.AKCJA_DOPISZ,
            "AKCJA_POWIAZ": s.AKCJA_POWIAZ,
        },
    )


@require_POST
@wymaga_dostepu
def struktura_podglad(request):
    """Podgląd zmian w BPP z wybranych akcji — nic jeszcze nie zapisuje."""
    from .struktura import PREFIKS_POLA

    uczelnia = _uczelnia_albo_komunikat(request)
    if uczelnia is None:
        return HttpResponseRedirect(_url("glowna"))
    porownanie, akcje, operacje, bledy = _plan_struktury(request, uczelnia)
    if not akcje:
        messages.info(request, "Nie wybrano żadnej zmiany.")
        return HttpResponseRedirect(_url("struktura"))
    return TemplateResponse(
        request,
        "polon_api/struktura_podglad.html",
        {
            "uczelnia": uczelnia,
            "opisy": [op.opis(porownanie.polon) for op in operacje],
            "bledy": bledy,
            "akcje": sorted(akcje.items()),
            "PREFIKS": PREFIKS_POLA,
        },
    )


@require_POST
@wymaga_dostepu
def struktura_zapisz(request):
    from . import struktura as s

    uczelnia = _uczelnia_albo_komunikat(request)
    if uczelnia is None:
        return HttpResponseRedirect(_url("glowna"))
    _porownanie, _akcje, operacje, bledy = _plan_struktury(request, uczelnia)
    if bledy or not operacje:
        # Stan bazy zmienił się od podglądu (albo plan jest pusty) — nic
        # nie zapisujemy, użytkownik wybiera od nowa.
        for blad in bledy or ["Brak zmian do zapisania."]:
            messages.error(request, blad)
        return HttpResponseRedirect(_url("struktura"))
    try:
        powiazane, dopisane = s.zastosuj(uczelnia, operacje, request.user)
    except s.StrukturaZmieniona as e:
        messages.error(request, str(e))
        return HttpResponseRedirect(_url("struktura"))
    messages.success(
        request,
        f"Zapisano: powiązane jednostki — {powiazane}, dopisane — {dopisane}. "
        "Każda zmiana jest w historii jednostki.",
    )
    return HttpResponseRedirect(_url("struktura"))
