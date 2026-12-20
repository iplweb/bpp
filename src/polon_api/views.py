"""Zakładka „POL-on” na stronie (poza panelem admina): połączenie
użytkownika z POL-on (logowanie z OTP, wybór instytucji), pobieranie danych
jego tokenem oraz importy dyscyplin i autorów z podglądem zmian.

Dostęp: superużytkownik albo osoba z uprawnieniem „add” na połączeniu
z POL-on (``polon_api.add_polontoken``) — tak samo jak dotąd w adminie.
Surowe pobrane rekordy i ich historia zostają w adminie (tylko odczyt).
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from polon2_client import PolonError, PolonReloginRequired

from .forms import (
    ImportAutorowForm,
    ImportDyscyplinForm,
    PolaczForm,
    WybierzInstytucjeForm,
)
from .models import (
    KOMUNIKAT_PONOWNE_LOGOWANIE,
    ImportAutorowPolon,
    InstytucjaNiepasujaca,
    PolonInstytucja,
    PolonPobranie,
    PolonRekord,
    PolonToken,
    RodzajDanych,
    WierszImportuAutorowPolon,
    niezgodnosc_z_uczelnia,
)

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


@wymaga_dostepu
def glowna(request):
    token = token_uzytkownika(request.user)
    powiazanie = token.powiazanie() if token is not None else None
    uczelnia = uczelnia_do_importu(token)
    ostatnie = pobrania = None
    importy_autorow = importy_dyscyplin = ()
    if uczelnia is not None:
        pobrania = list(
            PolonPobranie.objects.filter(uczelnia=uczelnia)
            .select_related("uzytkownik")
            .order_by("-rozpoczeto")[:10]
        )
        ostatnie = pobrania[0] if pobrania else None

        from import_polon.models import ImportPlikuPolon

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
            "ostatnie_pobranie": ostatnie,
            "pobrania": pobrania,
            "ma_szczegoly": uczelnia is not None and _ma_szczegoly(uczelnia),
            "importy_autorow": importy_autorow,
            "importy_dyscyplin": importy_dyscyplin,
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
        messages.error(request, f"Nie udało się pobrać listy instytucji: {e}")
        return HttpResponseRedirect(glowna_url)

    if not instytucje:
        messages.error(
            request,
            "Konto nie ma aktywnych ról w żadnej instytucji POL-on — "
            "poproś administratora instytucji o nadanie ról *_PODGLAD.",
        )
        return HttpResponseRedirect(glowna_url)

    # Konto MCL może mieć role w kilku instytucjach — do wyboru tylko te,
    # które odpowiadają uczelni w BPP (UUID z PBN albo nazwa).
    pasujace = [i for i in instytucje if token.pasuje_do_uczelni(i.id, i.name)]
    if not pasujace:
        messages.error(
            request,
            f"Żadna z instytucji, w których Twoje konto ma role w POL-on "
            f"({', '.join(i.name for i in instytucje)}), nie odpowiada "
            f"uczelni {token.uczelnia} w BPP — nie można pobierać danych. "
            + niezgodnosc_z_uczelnia(
                token.uczelnia, instytucje[0].id, instytucje[0].name
            ),
        )
        return HttpResponseRedirect(glowna_url)
    instytucje = pasujace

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
        uuid = form.cleaned_data["instytucja"]
        try:
            komunikaty = token.wybierz_instytucje(uuid, form.instytucje[uuid])
        except InstytucjaNiepasujaca as e:
            messages.error(request, str(e))
            return HttpResponseRedirect(glowna_url)
        messages.success(request, f"Wybrano instytucję: {token.instytucja_nazwa}.")
        for poziom, tekst in komunikaty:
            getattr(messages, poziom)(request, tekst)
        return HttpResponseRedirect(glowna_url)

    return TemplateResponse(
        request, "polon_api/instytucja.html", {"form": form, "token": token}
    )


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
            "Twoim tokenem w tle. Odśwież tę stronę, żeby zobaczyć postęp; "
            "po zakończeniu uruchom import dyscyplin lub autorów.",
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
    uczelnia = uczelnia_do_importu(token_uzytkownika(request.user))
    if uczelnia is None:
        messages.error(
            request,
            "Nie wiadomo, której uczelni dotyczy import — zaloguj się do "
            "POL-on i wybierz instytucję.",
        )
    return uczelnia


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
    form = ImportDyscyplinForm(
        request.POST if request.method == "POST" else None,
        initial={"rok": timezone.localdate().year},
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


@wymaga_dostepu
def wyniki_importu_autorow(request, pk):
    imp = get_object_or_404(ImportAutorowPolon, pk=pk)
    wiersze = imp.wiersze.select_related("autor")
    status = request.GET.get("status", "")
    if status in WierszImportuAutorowPolon.Status.values:
        wiersze = wiersze.filter(status=status)
    szukaj = request.GET.get("q", "").strip()
    if szukaj:
        wiersze = wiersze.filter(osoba__icontains=szukaj)
    strona = Paginator(wiersze, 100).get_page(request.GET.get("strona"))
    return TemplateResponse(
        request,
        "polon_api/wyniki_importu_autorow.html",
        {
            "imp": imp,
            "strona": strona,
            "statusy": WierszImportuAutorowPolon.Status.choices,
            "status": status,
            "q": szukaj,
        },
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
