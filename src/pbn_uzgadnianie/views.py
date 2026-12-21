"""Strony operacji „Uzgodnij z PBN” (FD#477)."""

import logging
from urllib.parse import urlencode

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic import TemplateView
from kombu.exceptions import OperationalError

from bpp import const
from bpp.models import Uczelnia
from pbn_downloader_app.views import group_required

from .forms import LataForm, StartForm
from .models import UzgodnienieZPBN
from .raport import opis_dyscyplin, pogrupuj, wiersze_roznic, zbuduj_xlsx
from .silnik import DUPLIKAT_W_BPP, ZGODNE, ZMIENIAJACE
from .swiezosc import stan_danych
from .tasks import uzgodnij_z_pbn

logger = logging.getLogger(__name__)

wymaga_uprawnien = method_decorator(
    group_required(const.GR_WPROWADZANIE_DANYCH), name="dispatch"
)


class _UczelniaMixin:
    """Wszystko dzieje się w obrębie uczelni z żądania (multi-hosted)."""

    def uczelnia(self):
        uczelnia = Uczelnia.objects.get_for_request(self.request)
        if uczelnia is None:
            raise Http404("Nie ustalono uczelni dla tego adresu.")
        return uczelnia

    def przebiegi(self):
        return UzgodnienieZPBN.objects.filter(uczelnia=self.uczelnia())

    def przebieg(self):
        # Cudzy przebieg (innej uczelni) = 404, nie 403 — nie zdradzamy istnienia.
        return get_object_or_404(self.przebiegi(), pk=self.kwargs["pk"])


def _powod_blokady(uczelnia, user):
    """Dlaczego nie da się teraz uruchomić uzgadniania (albo ``None``)."""
    if not uczelnia.pbn_integracja or not uczelnia.pbn_uid_id:
        return (
            "Uczelnia nie ma włączonej integracji z PBN albo nie ma ustawionego "
            "identyfikatora instytucji w PBN."
        )
    pbn_user = user.get_pbn_user()
    # Token PBN jest osobny dla każdej uczelni (aplikacji PBN).
    if not pbn_user.pbn_token_dla(uczelnia):
        return "Nie jesteś zalogowany w PBN — najpierw wybierz „autoryzuj PBN API”."
    if not pbn_user.pbn_token_possibly_valid(uczelnia):
        return "Twoja autoryzacja w PBN wygasła — wybierz „autoryzuj PBN API”."
    return None


def _swiezy_profil(uczelnia):
    """Ostatnie pobranie, którego lista prac z profilu jest jeszcze świeża
    (ten sam próg co ostrzeżenie o starych danych) — albo ``None``."""
    pobranie = UzgodnienieZPBN.ostatnie_pobranie(uczelnia)
    if pobranie is None:
        return None
    stan = stan_danych(pobranie.zakres)
    profil = next(
        (z for z in (stan or {}).get("zrodla", []) if z["klucz"] == "profil"), None
    )
    if profil is None or profil["stare"]:
        return None
    return pobranie


def _uruchom(request, uczelnia, **pola):
    """Tworzy przebieg i zleca zadanie w tle. Zwraca przebieg albo ``None``."""
    UzgodnienieZPBN.oznacz_przerwane(uczelnia)
    try:
        with transaction.atomic():
            przebieg = UzgodnienieZPBN.objects.create(
                uczelnia=uczelnia, user=request.user, **pola
            )
    except IntegrityError:
        # Constraint „jeden aktywny przebieg na uczelnię”.
        messages.error(
            request,
            "Uzgadnianie z PBN dla tej uczelni już trwa — poczekaj na jego "
            "zakończenie albo je anuluj.",
        )
        return None

    def zlec():
        try:
            uzgodnij_z_pbn.delay(przebieg.pk)
        except (OperationalError, RuntimeError):
            logger.exception("Nie udało się zlecić uzgodnienia z PBN #%s", przebieg.pk)
            przebieg.status = UzgodnienieZPBN.Status.BLAD
            przebieg.blad = "Nie udało się uruchomić zadania w tle."
            przebieg.zakonczono = timezone.now()
            przebieg.save()

    transaction.on_commit(zlec)
    return przebieg


def adres_strony(rok_od, rok_do):
    """Strona uzgadniania z wybranymi latami (krok 1 zapamiętany w adresie)."""
    return f"{reverse('pbn_uzgadnianie:main')}?{urlencode({'rok_od': rok_od, 'rok_do': rok_do})}"


@wymaga_uprawnien
class StronaGlownaView(_UczelniaMixin, TemplateView):
    """Uzgadnianie krok po kroku: 1. lata, 2. dane z PBN dla tych lat,
    3. różnice (podgląd), 4. wykonanie podglądu."""

    template_name = "pbn_uzgadnianie/main.html"

    def lata(self):
        rok = timezone.now().year
        if "rok_od" not in self.request.GET:
            return LataForm(initial={"rok_od": rok, "rok_do": rok}), rok, rok
        form = LataForm(self.request.GET)
        if form.is_valid():
            return form, form.cleaned_data["rok_od"], form.cleaned_data["rok_do"]
        return form, None, None

    def get_context_data(self, **kwargs):
        kontekst = super().get_context_data(**kwargs)
        uczelnia = self.uczelnia()
        form, rok_od, rok_do = self.lata()
        aktywny = self.przebiegi().filter(status__in=UzgodnienieZPBN.AKTYWNE).first()
        kontekst.update(
            form=form,
            rok_od=rok_od,
            rok_do=rok_do,
            przebiegi=self.przebiegi().select_related("user")[:20],
            aktywny=aktywny,
            powod_blokady=_powod_blokady(uczelnia, self.request.user),
        )
        if rok_od is None:
            return kontekst

        pobranie = UzgodnienieZPBN.ostatnie_pobranie(uczelnia, rok_od, rok_do)
        podglad = wykonanie = None
        if pobranie is not None:
            # Podgląd liczy się tylko na najnowszych danych — po ponownym
            # pobraniu trzeba go zrobić jeszcze raz.
            podglad = (
                self.przebiegi()
                .filter(
                    tryb=UzgodnienieZPBN.Tryb.PODGLAD,
                    rok_od=rok_od,
                    rok_do=rok_do,
                    na_podstawie=pobranie,
                    status=UzgodnienieZPBN.Status.ZAKONCZONE,
                )
                .order_by("-pk")
                .first()
            )
        if podglad is not None:
            wykonanie = (
                self.przebiegi()
                .filter(tryb=UzgodnienieZPBN.Tryb.WYKONANIE, na_podstawie=podglad)
                .order_by("-pk")
                .first()
            )
        kontekst.update(
            pobranie=pobranie,
            dane=stan_danych(pobranie.zakres) if pobranie else None,
            swiezy_profil=_swiezy_profil(uczelnia) is not None,
            podglad=podglad,
            ile_zmian=sum(
                ((podglad.podsumowanie if podglad else None) or {}).get(kod, 0)
                for kod in ZMIENIAJACE
            ),
            wykonanie=wykonanie,
            postep_w_kroku=(
                {
                    UzgodnienieZPBN.Tryb.POBRANIE: 2,
                    UzgodnienieZPBN.Tryb.PODGLAD: 3,
                    UzgodnienieZPBN.Tryb.WYKONANIE: 4,
                }.get(aktywny.tryb)
                if aktywny
                else None
            ),
        )
        return kontekst


def _powrot(request):
    """Powrót na stronę uzgadniania z latami, na których pracował użytkownik."""
    rok_od, rok_do = request.POST.get("rok_od"), request.POST.get("rok_do")
    if rok_od and rok_do:
        return redirect(adres_strony(rok_od, rok_do))
    return redirect("pbn_uzgadnianie:main")


@wymaga_uprawnien
class StartView(_UczelniaMixin, View):
    def post(self, request):
        uczelnia = self.uczelnia()
        powod = _powod_blokady(uczelnia, request.user)
        powrot = _powrot(request)
        if powod:
            messages.error(request, powod)
            return powrot

        form = StartForm(request.POST)
        if not form.is_valid():
            for blad in form.non_field_errors():
                messages.error(request, blad)
            for pole, bledy in form.errors.items():
                if pole != "__all__":
                    messages.error(request, f"{form[pole].label}: {'; '.join(bledy)}")
            return powrot

        pola = dict(form.cleaned_data)
        caly_profil = pola.pop("caly_profil")
        if pola["tryb"] == UzgodnienieZPBN.Tryb.POBRANIE:
            if not caly_profil:
                pola["na_podstawie"] = _swiezy_profil(uczelnia)
        else:
            # Podgląd i wykonanie niczego same nie pobierają — pracują na
            # danych pobranych wcześniej przyciskiem „Pobierz dane z PBN”.
            pola["na_podstawie"] = UzgodnienieZPBN.ostatnie_pobranie(
                uczelnia, pola["rok_od"], pola["rok_do"]
            )
            if pola["na_podstawie"] is None:
                messages.error(
                    request,
                    f"Nie ma pobranych danych z PBN dla lat {pola['rok_od']}–"
                    f"{pola['rok_do']}. Najpierw kliknij „Pobierz dane z PBN” "
                    "dla tych lat.",
                )
                return powrot

        przebieg = _uruchom(request, uczelnia, **pola)
        if przebieg is None or przebieg.to_pobranie:
            # Postęp pobierania widać na tej samej stronie, w kroku 2.
            return powrot
        return redirect("pbn_uzgadnianie:szczegoly", pk=przebieg.pk)


def _link_do_rekordu(wpis):
    model, pk = wpis.get("bpp_model"), wpis.get("bpp_pk")
    if not model or not pk:
        return None
    try:
        return reverse(f"admin:bpp_{model}_change", args=[pk])
    except NoReverseMatch:
        return None


@wymaga_uprawnien
class SzczegolyView(_UczelniaMixin, TemplateView):
    template_name = "pbn_uzgadnianie/szczegoly.html"

    def get_context_data(self, **kwargs):
        kontekst = super().get_context_data(**kwargs)
        przebieg = self.przebieg()
        uczelnia = przebieg.uczelnia
        grupy = []
        for kod, etykieta, wpisy in pogrupuj(przebieg.wynik or []):
            for wpis in wpisy:
                wpis["bpp_url"] = _link_do_rekordu(wpis)
                wpis["roznice_wiersze"] = wiersze_roznic(wpis)
                if wpis.get("blizniak"):
                    wpis["blizniak"]["bpp_url"] = _link_do_rekordu(wpis["blizniak"])
                wpis["dyscypliny_opis"] = opis_dyscyplin(wpis)
                if wpis.get("pbn_uid"):
                    wpis["pbn_url"] = const.LINK_PBN_DO_PUBLIKACJI.format(
                        pbn_api_root=uczelnia.pbn_api_root,
                        pbn_uid_id=wpis["pbn_uid"],
                    )
            grupy.append(
                {
                    "kod": kod,
                    "etykieta": etykieta,
                    "wpisy": wpisy,
                    "zwinieta": kod == ZGODNE,
                    "zmienia": kod in ZMIENIAJACE,
                    "duplikaty": kod == DUPLIKAT_W_BPP,
                }
            )
        zakres = przebieg.zakres or {}
        kontekst.update(
            przebieg=przebieg,
            adres_strony_lat=adres_strony(przebieg.rok_od, przebieg.rok_do),
            grupy=grupy,
            dane=stan_danych(zakres),
            ile_na_profilu=len(zakres.get("profil") or {}),
            ile_w_latach=len(zakres.get("w_zakresie") or []),
            bledy_pobierania=zakres.get("bledy_pobierania") or [],
            mozna_wykonac=(
                przebieg.to_podglad
                and przebieg.status == UzgodnienieZPBN.Status.ZAKONCZONE
            ),
            ile_zmian=sum(
                (przebieg.podsumowanie or {}).get(kod, 0) for kod in ZMIENIAJACE
            ),
        )
        return kontekst


@wymaga_uprawnien
class StanView(_UczelniaMixin, View):
    def get(self, request, pk):
        przebieg = self.przebieg()
        return JsonResponse(
            {
                "status": przebieg.status,
                "status_opis": przebieg.get_status_display(),
                "aktywne": przebieg.aktywne,
                "etap": przebieg.etap,
                "postep": przebieg.postep,
            }
        )


@wymaga_uprawnien
class AnulujView(_UczelniaMixin, View):
    def post(self, request, pk):
        przebieg = self.przebieg()
        zmieniono = (
            self.przebiegi()
            .filter(pk=przebieg.pk, status__in=UzgodnienieZPBN.AKTYWNE)
            .update(anuluj=True)
        )
        if zmieniono:
            messages.info(
                request,
                "Zlecono anulowanie — przebieg zatrzyma się po bieżącej pracy.",
            )
        return redirect("pbn_uzgadnianie:szczegoly", pk=przebieg.pk)


@wymaga_uprawnien
class WykonajPodgladView(_UczelniaMixin, View):
    """Wykonanie dokładnie tego, co pokazał zakończony podgląd."""

    def post(self, request, pk):
        podglad = self.przebieg()
        if (
            not podglad.to_podglad
            or podglad.status != UzgodnienieZPBN.Status.ZAKONCZONE
        ):
            messages.error(request, "Wykonać można tylko zakończony podgląd.")
            return redirect("pbn_uzgadnianie:szczegoly", pk=podglad.pk)
        powod = _powod_blokady(podglad.uczelnia, request.user)
        if powod:
            messages.error(request, powod)
            return redirect("pbn_uzgadnianie:szczegoly", pk=podglad.pk)

        przebieg = _uruchom(
            request,
            podglad.uczelnia,
            rok_od=podglad.rok_od,
            rok_do=podglad.rok_do,
            tryb=UzgodnienieZPBN.Tryb.WYKONANIE,
            na_podstawie=podglad,
        )
        if przebieg is None:
            return redirect("pbn_uzgadnianie:szczegoly", pk=podglad.pk)
        return redirect("pbn_uzgadnianie:szczegoly", pk=przebieg.pk)


@wymaga_uprawnien
class RaportXlsxView(_UczelniaMixin, View):
    def get(self, request, pk):
        przebieg = self.przebieg()
        odpowiedz = HttpResponse(
            zbuduj_xlsx(przebieg),
            content_type="application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet",
        )
        odpowiedz["Content-Disposition"] = (
            f'attachment; filename="uzgodnienie-z-pbn-{przebieg.rok_od}-'
            f'{przebieg.rok_do}-{przebieg.pk}.xlsx"'
        )
        return odpowiedz
