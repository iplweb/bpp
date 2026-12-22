"""Widok „Wzbogać z CrossRef / PBN” w module redagowania (FD#517, FD#518)."""

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.utils import quote, unquote
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponseNotAllowed, HttpResponseRedirect
from django.shortcuts import render
from django.urls import path, reverse
from django.utils import translation
from django.utils.http import urlencode
from django.utils.translation import gettext

from bpp.wersjonowanie import zmiana_rekordu

from . import zrodla
from .autorzy import BRAK_W_BPP, porownaj_autorow, usun_nadmiarowych
from .blokada import zablokuj_rekord
from .dodawanie_autorow import LIMIT_OSOB
from .pola import porownaj, zastosuj

#: ``extra_tags`` komunikatów akcji na autorach: szablon porównania pokazuje je
#: w sekcji „Autorzy” (tam, gdzie redaktor kliknął), a nie u góry strony.
KOMUNIKAT_AUTOROW = "autorzy"


def _token_pbn_redaktora(user, uczelnia) -> str:
    """Osobisty token PBN redaktora dla aplikacji PBN danej uczelni, jeśli
    (prawdopodobnie) jeszcze ważny."""
    if user.pbn_token_possibly_valid(uczelnia):
        return user.pbn_token_dla(uczelnia)
    return ""


def _etykiety(wiersze):
    return ", ".join(dict.fromkeys(str(w.etykieta) for w in wiersze))


def opis_przeniesienia(dane, przeniesione):
    """Opis zmiany: skąd i które pola — w bieżącym języku."""
    pola = _etykiety(przeniesione)
    if dane.zrodlo == zrodla.PBN and dane.wczesniejsza_wersja:
        # FD#518: odtworzenie danych ze starszej wersji w PBN.
        return gettext("Odtworzono z PBN, wersja z dnia %(data)s: pola %(pola)s") % {
            "data": dane.wersja.data_tekst,
            "pola": pola,
        }
    if dane.zrodlo == zrodla.PBN:
        return gettext("Wzbogacono z PBN (wersja %(wersja)s): pola %(pola)s") % {
            "wersja": dane.wersja.opis,
            "pola": pola,
        }
    return gettext("Wzbogacono z %(zrodlo)s: pola %(pola)s") % {
        "zrodlo": dane.nazwa,
        "pola": pola,
    }


def komentarz_historii(dane, przeniesione):
    """Opis zmiany do historii rekordu — zawsze po polsku, także gdy zapis
    przyszedł ze strony w innym języku (strzałka komparatora PBN, FD#745)."""
    with translation.override(settings.LANGUAGE_CODE):
        return opis_przeniesienia(dane, przeniesione)


class WzbogacanieRekorduAdminMixin:
    """Dodaje do admina publikacji widok porównania rekordu ze źródłem
    zewnętrznym i przenoszenia wybranych pól."""

    wzbogacanie_template = "admin/wzbogacanie/porownanie.html"

    def get_urls(self):
        opts = self.model._meta
        return [
            path(
                "<path:object_id>/wzbogac/<str:zrodlo>/usun-autorow/",
                self.admin_site.admin_view(self.wzbogac_usun_autorow_view),
                name=f"{opts.app_label}_{opts.model_name}_wzbogac_usun_autorow",
            ),
            path(
                "<path:object_id>/wzbogac/<str:zrodlo>/autorzy/",
                self.admin_site.admin_view(self.wzbogac_autorzy_view),
                name=f"{opts.app_label}_{opts.model_name}_wzbogac_autorzy",
            ),
            path(
                "<path:object_id>/wzbogac/<str:zrodlo>/",
                self.admin_site.admin_view(self.wzbogac_view),
                name=f"{opts.app_label}_{opts.model_name}_wzbogac",
            ),
            *super().get_urls(),
        ]

    def _autorzy_url(self, obj, zrodlo, wersja):
        """Porównanie przewinięte do sekcji „Autorzy” — tam też pokazujemy
        komunikaty akcji na autorach (``KOMUNIKAT_AUTOROW``)."""
        return self._wzbogac_url(obj, zrodlo, wersja=wersja) + "#autorzy"

    def _wzbogac_url(self, obj, zrodlo, **parametry):
        opts = self.model._meta
        url = reverse(
            f"admin:{opts.app_label}_{opts.model_name}_wzbogac",
            args=(quote(obj.pk), zrodlo),
        )
        parametry = {k: v for k, v in parametry.items() if v}
        return f"{url}?{urlencode(parametry)}" if parametry else url

    def _pobierz_dane_zrodla(self, request, obj, zrodlo, wersja):
        """Dane źródła bez łączenia z siecią przy każdym wyświetleniu:
        PBN z lokalnej kopii, CrossRef z pamięci podręcznej BPP."""
        from bpp.models import Uczelnia

        if zrodlo == zrodla.CROSSREF:
            return zrodla.pobierz_z_crossref(obj)
        return zrodla.pobierz_z_pbn(
            obj, Uczelnia.objects.get_for_request(request), wersja=wersja
        )

    def _wzbogac_odswiez(self, request, obj, zrodlo, wersja):
        """„Odśwież z CrossRef / PBN”: jedno zapytanie do źródła z krótkim
        limitem czasu; przy błędzie zostają dane pobrane wcześniej."""
        from bpp.models import Uczelnia

        uwaga = ""
        if zrodlo == zrodla.CROSSREF:
            blad = zrodla.odswiez_z_crossref(obj)
        else:
            uczelnia = Uczelnia.objects.get_for_request(request)
            blad = zrodla.odswiez_z_pbn(obj, uczelnia)
            if not blad:
                # FD#723: przy okazji — która wersja jest przypięta na
                # profilu instytucji (wymaga zalogowania redaktora do PBN).
                uwaga = zrodla.odswiez_profil_instytucji_z_pbn(
                    obj, uczelnia, _token_pbn_redaktora(request.user, uczelnia)
                )
        nazwa = zrodla.NAZWY_ZRODEL[zrodlo]
        if blad:
            messages.error(request, f"{blad} Pokazuję dane pobrane wcześniej.")
        else:
            messages.success(request, f"Pobrano aktualne dane z {nazwa}.")
        if uwaga:
            messages.warning(request, uwaga)
        return HttpResponseRedirect(self._wzbogac_url(obj, zrodlo, wersja=wersja))

    def _wzbogacany_rekord(self, request, object_id, zrodlo):
        """Rekord do wzbogacenia — reguła dostępu jak w formularzu rekordu:
        ten sam queryset admina (``get_object``) i ``has_change_permission``.
        Kto może otworzyć i zmienić rekord w module redagowania, ten może go
        wzbogacić; w instalacji wielouczelnianej wspólny dostęp redaktorów
        do publikacji jest zamierzony, więc nie ma tu zawężenia do uczelni."""
        if zrodlo not in zrodla.NAZWY_ZRODEL:
            raise Http404("Nieznane źródło danych.")
        obj = self.get_object(request, unquote(object_id))
        if obj is None:
            raise Http404("Nie ma takiego rekordu.")
        if not self.has_change_permission(request, obj):
            raise PermissionDenied
        if getattr(obj, "deleted_at", None) is not None:
            raise Http404("Rekord jest w koszu — najpierw przywróć go z kosza.")
        return obj

    @staticmethod
    def _moze_uzywac_importera(request):
        """Krok „Autorzy” jest częścią importera publikacji — te same
        uprawnienia (``ImporterPermissionMixin``)."""
        from bpp.const import GR_WPROWADZANIE_DANYCH

        user = request.user
        return (
            user.is_superuser
            or user.groups.filter(name=GR_WPROWADZANIE_DANYCH).exists()
        )

    def wzbogac_autorzy_view(self, request, object_id, zrodlo):
        """Załóż sesję importera z brakującymi autorami i otwórz jej krok
        „Autorzy”; dodani tam autorzy trafią do tego rekordu."""
        from bpp.models import Uczelnia

        from . import dodawanie_autorow

        obj = self._wzbogacany_rekord(request, object_id, zrodlo)
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        if not self._moze_uzywac_importera(request):
            raise PermissionDenied
        wersja = request.POST.get("wersja") or ""
        powrot = self._autorzy_url(obj, zrodlo, wersja)
        tag = KOMUNIKAT_AUTOROW
        if "porzuc" in request.POST:
            # „Wróć do porównania bez dodawania” z kroku „Autorzy”.
            dodawanie_autorow.usun_sesje(
                obj, request.user, pk=request.POST.get("porzuc")
            )
            return HttpResponseRedirect(powrot)
        dane = self._pobierz_dane_zrodla(request, obj, zrodlo, wersja)
        if dane.publikacja is None:
            messages.error(request, dane.blad, extra_tags=tag)
            return HttpResponseRedirect(powrot)
        brakujacy = [
            w
            for w in porownaj_autorow(obj, dane.publikacja.authors).wiersze
            if w.status == BRAK_W_BPP
        ]
        if request.POST.get("nr"):
            # Przycisk „Dodaj” przy jednej osobie w tabeli autorów.
            brakujacy = [w for w in brakujacy if str(w.nr_zrodlo) == request.POST["nr"]]
        osoby = [w.osoba for w in brakujacy]
        if not osoby:
            messages.warning(
                request,
                "W rekordzie nie brakuje już tego autora — sprawdź porównanie.",
                extra_tags=tag,
            )
            return HttpResponseRedirect(powrot)
        if len(osoby) > dodawanie_autorow.LIMIT_OSOB:
            messages.error(
                request,
                f"W rekordzie brakuje {len(osoby)} autorów — to za dużo na "
                f"dodawanie tą drogą (limit: {dodawanie_autorow.LIMIT_OSOB}). "
                "Zaimportuj pracę importerem publikacji albo dodaj autorów "
                "w formularzu rekordu.",
                extra_tags=tag,
            )
            return HttpResponseRedirect(powrot)
        session = dodawanie_autorow.utworz_sesje(
            request.user,
            Uczelnia.objects.get_for_request(request),
            obj,
            dane.nazwa,
            (obj.doi if zrodlo == zrodla.CROSSREF else obj.pbn_uid_id) or "",
            osoby,
            powrot,
            porzuc=request.path,
        )
        return HttpResponseRedirect(
            reverse("importer_publikacji:authors", kwargs={"session_id": session.pk})
        )

    def wzbogac_usun_autorow_view(self, request, object_id, zrodlo):
        """Usuń z rekordu zaznaczonych autorów, których nie ma w źródle
        („tylko w BPP”). Ponowne porównanie pod blokadą: usuwamy tylko tych,
        którzy nadal są nadmiarowi; zmiana trafia do historii rekordu (z niej
        można ją cofnąć)."""
        obj = self._wzbogacany_rekord(request, object_id, zrodlo)
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        wersja = request.POST.get("wersja") or ""
        powrot = HttpResponseRedirect(self._autorzy_url(obj, zrodlo, wersja))
        tag = KOMUNIKAT_AUTOROW
        try:
            wybrane = [int(pk) for pk in request.POST.getlist("usun_autora")]
        except ValueError:
            wybrane = []
        if not wybrane:
            messages.warning(
                request,
                gettext("Nie zaznaczono żadnego autora — nic nie zmieniono."),
                extra_tags=tag,
            )
            return powrot
        if not self._ta_sama_publikacja(request, obj, zrodlo, wersja, tag):
            return powrot
        dane = self._pobierz_dane_zrodla(request, obj, zrodlo, wersja)
        if dane.publikacja is None:
            messages.error(request, dane.blad, extra_tags=tag)
            return powrot

        with transaction.atomic():
            # Ta sama kolejność blokad co przy przenoszeniu pól.
            zablokuj_rekord(obj)
            obj = self._wzbogacany_rekord(request, str(obj.pk), zrodlo)
            if not self._ta_sama_publikacja(request, obj, zrodlo, wersja, tag):
                return powrot
            with zmiana_rekordu(request.user, obj, "") as zmiana:
                usunieci, pominieci = usun_nadmiarowych(
                    obj, dane.publikacja.authors, wybrane
                )
                if usunieci:
                    zmiana.komentarz = gettext(
                        "Usunięto autorów nieobecnych w %(zrodlo)s: %(kto)s"
                    ) % {"zrodlo": dane.nazwa, "kto": ", ".join(usunieci)}
                else:
                    zmiana.pomin = True

        if usunieci:
            messages.success(
                request,
                gettext(
                    "Usunięto z rekordu autorów nieobecnych w %(zrodlo)s: %(kto)s. "
                    "Zmiana jest w historii rekordu — stamtąd można ją cofnąć."
                )
                % {"zrodlo": dane.nazwa, "kto": ", ".join(usunieci)},
                extra_tags=tag,
            )
        if pominieci:
            messages.warning(
                request,
                gettext(
                    "Części zaznaczonych autorów nie usunięto, bo od podglądu "
                    "przestali być nadmiarowi (np. rekord poprawił w międzyczasie "
                    "inny redaktor) — sprawdź porównanie jeszcze raz."
                ),
                extra_tags=tag,
            )
        return powrot

    def wzbogac_view(self, request, object_id, zrodlo):
        obj = self._wzbogacany_rekord(request, object_id, zrodlo)

        wersja = request.POST.get("wersja") or request.GET.get("wersja") or ""
        if request.method == "POST" and "odswiez" in request.POST:
            return self._wzbogac_odswiez(request, obj, zrodlo, wersja)
        if request.method == "POST":
            return self._wzbogac_zastosuj(request, obj, zrodlo, wersja)

        dane = self._pobierz_dane_zrodla(request, obj, zrodlo, wersja)
        return self._wzbogac_pokaz(request, obj, dane)

    @staticmethod
    def _adres_w_zrodle(request, obj, zrodlo):
        """Strona publikacji w źródle: w PBN (instancja PBN uczelni) albo
        w CrossRef (adres DOI); ``None``, gdy nie da się go ustalić."""
        from bpp.models import Uczelnia

        if zrodlo == zrodla.PBN:
            return obj.link_do_pbn(Uczelnia.objects.get_for_request(request))
        return f"https://doi.org/{obj.doi}" if obj.doi else None

    def _ta_sama_publikacja(self, request, obj, zrodlo, wersja, extra_tags=""):
        """Czy rekord wskazuje w źródle tę samą publikację (i wersję), którą
        redaktor widział na podglądzie. Jeśli nie — komunikat i ``False``."""
        if zrodla.identyfikator(obj, zrodlo, wersja) == request.POST.get("zrodlo_id"):
            return True
        if zrodlo == zrodla.CROSSREF:
            tekst = gettext(
                "Nic nie zmieniono: od otwarcia porównania zmienił się numer "
                "DOI rekordu albo porównywana wersja — dane, które widziałeś, "
                "dotyczą innej publikacji. Sprawdź porównanie jeszcze raz."
            )
        else:
            tekst = gettext(
                "Nic nie zmieniono: od otwarcia porównania zmienił się "
                "odpowiednik w PBN rekordu albo porównywana wersja — dane, które "
                "widziałeś, dotyczą innej publikacji. Sprawdź porównanie "
                "jeszcze raz."
            )
        messages.error(request, tekst, extra_tags=extra_tags)
        return False

    def _wzbogac_zastosuj(self, request, obj, zrodlo, wersja):
        powrot = HttpResponseRedirect(self._wzbogac_url(obj, zrodlo, wersja=wersja))
        wybrane = request.POST.getlist("pole")
        if not wybrane:
            messages.warning(
                request, gettext("Nie zaznaczono żadnego pola — nic nie zmieniono.")
            )
            return powrot
        # Wybór pól dotyczy publikacji z podglądu. Sprawdzamy to, ZANIM
        # sięgniemy po dane źródła (dla zmienionego DOI byłyby to dane innej
        # pracy), i jeszcze raz pod blokadą.
        if not self._ta_sama_publikacja(request, obj, zrodlo, wersja):
            return powrot
        # Bez łączenia ze źródłem: stosujemy dane, które były na podglądzie.
        dane = self._pobierz_dane_zrodla(request, obj, zrodlo, wersja)
        if dane.publikacja is None:
            messages.error(request, dane.blad)
            return powrot

        with transaction.atomic():
            # Blokada wiersza rekordu jako pierwsze zapytanie transakcji —
            # ta sama kolejność blokad co przy zapisie formularza rekordu
            # (``BlokujRekordPrzedZapisemMixin``, Rollbar #5363) — i odczyt
            # stanu rekordu JUŻ pod blokadą: te same kontrole co przy wejściu
            # i porównanie liczone z tym, co naprawdę jest w bazie.
            zablokuj_rekord(obj)
            obj = self._wzbogacany_rekord(request, str(obj.pk), zrodlo)
            if not self._ta_sama_publikacja(request, obj, zrodlo, wersja):
                return powrot
            with zmiana_rekordu(request.user, obj, "") as zmiana:
                wiersze = porownaj(obj, dane.publikacja)
                przeniesione, pominiete = zastosuj(obj, wiersze, wybrane)
                if przeniesione:
                    zmiana.komentarz = komentarz_historii(dane, przeniesione)
                else:
                    zmiana.pomin = True

        if przeniesione:
            messages.success(
                request,
                gettext("%(opis)s. Zmiana jest w historii rekordu.")
                % {"opis": opis_przeniesienia(dane, przeniesione)},
            )
        if pominiete:
            messages.warning(
                request,
                gettext(
                    "Nie przeniesiono, bo rekord albo dane w źródle zmieniły się "
                    "od podglądu (np. rekord poprawił w międzyczasie inny "
                    "redaktor) — sprawdź porównanie jeszcze raz: %(pola)s."
                )
                % {"pola": _etykiety(pominiete)},
            )
        return powrot

    def _wzbogac_pokaz(self, request, obj, dane):
        opts = self.model._meta
        nazwa = f"admin:{opts.app_label}_{opts.model_name}"
        wiersze = porownaj(obj, dane.publikacja) if dane.publikacja else []
        rozne = [w for w in wiersze if w.rozni_sie]
        identyfikator_wersji = dane.wersja.identyfikator if dane.wersja else ""
        autorzy = (
            porownaj_autorow(obj, dane.publikacja.authors) if dane.publikacja else None
        )
        moze_dodawac = self._moze_uzywac_importera(request)
        context = {
            **self.admin_site.each_context(request),
            "opts": opts,
            "app_label": opts.app_label,
            "title": f"Wzbogać z {dane.nazwa}: {obj}",
            "original": obj,
            "dane": dane,
            "wiersze": wiersze,
            "rozne": rozne,
            "do_przeniesienia": [w for w in wiersze if w.mozna_przeniesc],
            "tylko_w_bpp": [w for w in wiersze if w.status == "brak_w_zrodle"],
            "autorzy": autorzy,
            # Komunikaty akcji na autorach idą do sekcji „Autorzy”; u góry —
            # reszta (bez pustej listy, gdy wszystkie dotyczą autorów).
            "messages_poza_autorami": any(
                KOMUNIKAT_AUTOROW not in m.extra_tags
                for m in messages.get_messages(request)
            ),
            "kolumna_akcji": bool(
                autorzy and (autorzy.nadmiarowi or (autorzy.brakujacy and moze_dodawac))
            ),
            "zrodlo_url": self._adres_w_zrodle(request, obj, dane.zrodlo),
            "rekord_url": obj.get_absolute_url(),
            "zakladki": [
                (
                    zrodla.NAZWY_ZRODEL[z],
                    self._wzbogac_url(obj, z),
                    z == dane.zrodlo,
                )
                for z in (zrodla.CROSSREF, zrodla.PBN)
            ],
            "wersje": [
                (
                    w,
                    self._wzbogac_url(obj, zrodla.PBN, wersja=w.identyfikator),
                    w is dane.wersja,
                )
                for w in dane.wersje
            ],
            "identyfikator_wersji": identyfikator_wersji,
            "zrodlo_id": zrodla.identyfikator(obj, dane.zrodlo, identyfikator_wersji),
            "moze_dodawac_autorow": moze_dodawac,
            "limit_dodawania": LIMIT_OSOB,
            "autorzy_url": reverse(
                f"{nazwa}_wzbogac_autorzy", args=(quote(obj.pk), dane.zrodlo)
            ),
            "usun_autorow_url": reverse(
                f"{nazwa}_wzbogac_usun_autorow", args=(quote(obj.pk), dane.zrodlo)
            ),
            "changelist_url": reverse(f"{nazwa}_changelist"),
            "change_url": reverse(f"{nazwa}_change", args=(quote(obj.pk),)),
            "history_url": reverse(f"{nazwa}_history", args=(quote(obj.pk),)),
        }
        return render(request, self.wzbogacanie_template, context)
