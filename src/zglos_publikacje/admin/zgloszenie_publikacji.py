import logging
import sys
import uuid
from functools import update_wrapper

import reversion
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.contrib.admin.options import IS_POPUP_VAR
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.contrib.auth import get_permission_codename
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.http import urlencode
from django_sendfile import sendfile
from reversion_compare.admin import CompareVersionAdmin

from bpp.admin.core import DynamicAdminFilterMixin
from bpp.admin.helpers.djangoql import BppDjangoQLSearchMixin
from bpp.admin.helpers.fieldsets import MODEL_Z_OPLATA_ZA_PUBLIKACJE
from bpp.admin.helpers.mixins import BppSoftDeleteAdminMixin
from bpp.admin.helpers.wersje import HistoriaWersjiMixin
from bpp.models import Autor, Uczelnia
from bpp.util import zaloguj_polkniety_wyjatek
from bpp.wersjonowanie import zapewnij_wersje_poczatkowa
from bpp.zglaszanie_bledow import capture_exception
from import_common.normalization import extract_doi_from_url
from zglos_publikacje.models import (
    Zgloszenie_Publikacji,
    Zgloszenie_Publikacji_Autor,
    Zgloszenie_Publikacji_Zalacznik,
)
from zglos_publikacje.powiadomienia import wyslij_do_zglaszajacego

from .filters import (
    DzienTygodniaFilter,
    MaPlikFilter,
    MaPrzyczyneZwrotuFilter,
    StanObslugiFilter,
    WydzialJednostkiPierwszegoAutora,
)
from .forms import DopasujAutoraForm, ZwrocEmailForm

logger = logging.getLogger(__name__)


def _nazwa_pliku_do_pobrania(plik, oryginalna_nazwa_pliku=""):
    if oryginalna_nazwa_pliku:
        return oryginalna_nazwa_pliku
    return plik.name.rsplit("/", 1)[-1]


class Zgloszenie_Publikacji_AutorInline(admin.StackedInline):
    model = Zgloszenie_Publikacji_Autor
    fields = [
        "kolejnosc",
        "autor",
        "autor_spoza_bpp",
        "jednostka",
        "dyscyplina_naukowa",
    ]
    readonly_fields = ["autor_spoza_bpp"]
    extra = 0

    @admin.display(description="Autor spoza BPP")
    def autor_spoza_bpp(self, obj):
        """Osoba wpisana tekstem (nie ma jej w BPP) — redaktor dopasowuje ją
        do autora w BPP („🔗 Dopasuj autorów spoza BPP”). Po dopasowaniu
        zostaje ślad, jak osobę zgłoszono."""
        if obj is None:
            return "-"
        if obj.spoza_bpp:
            url = reverse(
                "admin:zglos_publikacje_zgloszenie_publikacji_dopasuj_autorow",
                args=[obj.rekord_id],
            )
            return format_html(
                '<a href="{}?{}" class="autor-spoza-bpp-link">👤 <strong>{}</strong>'
                " — spoza bazy</a> · kliknij, aby dodać go jako nowego autora "
                "albo wskazać istniejącego",
                url,
                urlencode({"wiersz": obj.pk}),
                obj.opis_autora_spoza_bpp(),
            )
        if obj.nazwisko:
            return format_html(
                "🔗 dopasowany przez redakcję; zgłoszono jako: {}",
                obj.opis_autora_spoza_bpp(),
            )
        return "-"


class Zgloszenie_Publikacji_ZalacznikInline(admin.TabularInline):
    model = Zgloszenie_Publikacji_Zalacznik
    fields = [
        "plik_do_pobrania",
        "oryginalna_nazwa_pliku",
        "kolejnosc",
    ]
    readonly_fields = ["plik_do_pobrania", "oryginalna_nazwa_pliku"]
    extra = 0

    @admin.display(description="Plik załącznika")
    def plik_do_pobrania(self, obj):
        if not obj.pk or not obj.plik:
            return "-"

        url = reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_pobierz_zalacznik",
            args=[obj.zgloszenie_id, obj.pk],
        )
        display_name = _nazwa_pliku_do_pobrania(obj.plik, obj.oryginalna_nazwa_pliku)
        return format_html('<a href="{}">{}</a>', url, display_name)


@admin.register(Zgloszenie_Publikacji)
class Zgloszenie_PublikacjiAdmin(
    BppDjangoQLSearchMixin,
    DynamicAdminFilterMixin,
    # Kosz jak w reszcie admina (filtr „♻️ Kosz", „Usuń do kosza", „♻️
    # Przywróć"). OSTATNI przed ``ModelAdmin`` — patrz docstring mixinu.
    BppSoftDeleteAdminMixin,
    # Historia zmian (FD#587): tuż przed terminalną klasą admina.
    HistoriaWersjiMixin,
    CompareVersionAdmin,
):
    djangoql_completion_enabled_by_default = False
    djangoql_completion = True

    search_fields = ["email", "tytul_oryginalny", "przyczyna_zwrotu"]
    date_hierarchy = "utworzono"

    list_display = [
        "tytul_oryginalny",
        "utworzono",
        "ostatnio_zmieniony",
        "wydzial_pierwszego_autora",
        "email",
        "status",
        "zaimportowano",
        "zgoda_na_publikacje_pelnego_tekstu",
    ]
    list_filter = [
        StanObslugiFilter,
        "status",
        # ``RelatedOnlyFieldListFilter``, nie gołe pole: inaczej sidebar
        # dostaje ``<li>`` dla KAŻDEGO użytkownika w bazie (plus HTMX-owy
        # licznik z ``DynamicAdminFilterMixin`` do każdej pozycji).
        ("zaimportowal", admin.RelatedOnlyFieldListFilter),
        WydzialJednostkiPierwszegoAutora,
        DzienTygodniaFilter,
        "rodzaj_zglaszanej_publikacji",
        "rok",
        "zgoda_na_publikacje_pelnego_tekstu",
        MaPlikFilter,
        MaPrzyczyneZwrotuFilter,
        "utworzono",
        "ostatnio_zmieniony",
    ]

    fields = (
        (
            "tytul_oryginalny",
            "rok",
            "rodzaj_zglaszanej_publikacji",
            "forma_dostepu",
        )
        + MODEL_Z_OPLATA_ZA_PUBLIKACJE
        + (
            "email",
            "strona_www_link",
            "pliki_do_pobrania",
            "wydawca_zgloszenia",
            "wydawca_bpp",
            "wydawca_pbn",
            "wydawnictwo_nadrzedne_tekst",
            "wydawnictwo_nadrzedne_bpp",
            "wydawnictwo_nadrzedne_pbn",
            "status",
            "przyczyna_zwrotu",
            "kod_do_edycji",
            "zgoda_na_publikacje_pelnego_tekstu",
        )
    )

    # Audyt domknięcia zgłoszenia importerem prac (FD#443) NIE jest polami
    # formularza — całość pokazuje panel „📥 Zaimportowane …" nad formularzem
    # (patrz ``change_view`` + ``change_form.html``). Jedno źródło prawdy:
    # dublowanie tego w ``readonly_fields`` dawało dwa linki do tego samego
    # rekordu i dwa komplety zapytań na każdy render strony.
    readonly_fields = [
        "pliki_do_pobrania",
        "strona_www_link",
    ]

    inlines = [
        Zgloszenie_Publikacji_AutorInline,
        Zgloszenie_Publikacji_ZalacznikInline,
    ]

    def get_queryset(self, request):
        # ``zaimportowal`` czyta panel audytu (strona zgłoszenia) — bez
        # ``select_related`` to dodatkowy SELECT na użytkownika przy każdym
        # renderze; na liście oszczędza zapytanie na wiersz przy filtrze.
        return super().get_queryset(request).select_related("zaimportowal")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def moze_zwracac(self, request):
        """„Zwróć do autora” zmienia status zgłoszenia i wysyła zgłaszającemu
        nowy link do edycji — wymaga uprawnienia ``change`` do zgłoszeń
        (formularz zgłoszenia nie jest edytowalny, więc pytamy wprost)."""
        opts = self.model._meta
        return request.user.has_perm(
            f"{opts.app_label}.{get_permission_codename('change', opts)}"
        )

    def moze_przywracac(self, request):
        """Przywracanie z kosza = ``delete`` + ``change`` (jak wszędzie).

        Formularz zgłoszenia nie jest edytowalny (``has_change_permission``
        zawsze ``False``), więc o ``change`` pytamy użytkownika wprost.
        """
        opts = self.model._meta
        return self.has_delete_permission(request) and request.user.has_perm(
            f"{opts.app_label}.{get_permission_codename('change', opts)}"
        )

    def get_urls(self):
        from django.urls import re_path as url

        def wrap(view):
            def wrapper(*args, **kwargs):
                return self.admin_site.admin_view(view)(*args, **kwargs)

            return update_wrapper(wrapper, view)

        info = self.model._meta.app_label, self.model._meta.model_name

        urls = [
            url(
                r"^(.+)/zwroc/$",
                wrap(self.zwroc_view),
                name=f"{info[0]}_{info[1]}_zwroc",
            ),
            url(
                r"^(.+)/dopasuj-autorow/$",
                wrap(self.dopasuj_autorow_view),
                name=f"{info[0]}_{info[1]}_dopasuj_autorow",
            ),
            url(
                r"^(.+)/pobierz_plik/$",
                wrap(self.pobierz_plik_view),
                name=f"{info[0]}_{info[1]}_pobierz_plik",
            ),
            url(
                r"^(.+)/pobierz_zalacznik/(\d+)/$",
                wrap(self.pobierz_zalacznik_view),
                name=f"{info[0]}_{info[1]}_pobierz_zalacznik",
            ),
        ]

        super_urls = super().get_urls()

        return urls + super_urls

    def changelist_view(self, request, extra_context=None):
        # FD#640: bez obcej jednostki uczelni nie da się zgłosić autora spoza
        # uczelni — przypominamy redakcji tam, gdzie obsługuje zgłoszenia.
        for uczelnia in Uczelnia.objects.filter(obca_jednostka=None).order_by("nazwa"):
            messages.warning(
                request,
                f"Uczelnia „{uczelnia}” nie ma ustawionej obcej jednostki — "
                "w formularzu zgłaszania prac nie da się zgłosić autora spoza "
                "uczelni. Ustaw ją ręcznie: Uczelnia → „Obca jednostka”.",
                fail_silently=True,
            )
        return super().changelist_view(request, extra_context=extra_context)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        # Udostępnij szablonowi URL importera, by przycisk „Użyj importera"
        # mógł stanąć w pasku akcji nad tabelą (blok object-tools), a nie w
        # readonly wierszu tabeli (Freshdesk #430).
        extra_context = extra_context or {}
        extra_context["moze_zwracac"] = self.moze_zwracac(request)
        obj = self.get_object(request, object_id)
        if obj is not None:
            # Zgłoszenie z kosza jest tylko do odczytu: bez importera, zwrotu
            # i dodawania rekordu (najpierw „♻️ Przywróć").
            if obj.deleted_at is None:
                # ``_changelist_filters`` — filtry listy, z której operator tu
                # wszedł (admin dokleja je przy ``preserve_filters``).
                # Importer wraca z nimi przyciskiem „Wróć do zgłoszeń"
                # (FD#482).
                extra_context["importer_url"] = self.importer_url(
                    obj, changelist_filters=request.GET.get("_changelist_filters")
                )
            extra_context["autorow_spoza_bpp"] = (
                obj.zgloszenie_publikacji_autor_set.filter(autor=None).count()
            )
            if obj.czy_zaimportowane:
                # Panel „📥 Zaimportowane …" nad formularzem (FD#443, §8).
                url, nazwa = self._rekord_url_i_nazwa(obj)
                extra_context["zaimportowany_rekord_url"] = url
                extra_context["zaimportowany_rekord_nazwa"] = nazwa
                sesja = self._ostatnia_sesja_importu(obj)
                extra_context["sesja_importu_url"] = (
                    self._sesja_importu_url(sesja) if sesja is not None else None
                )
        return super().change_view(request, object_id, form_url, extra_context)

    def _rekord_url_i_nazwa(self, obj):
        """``(url_admina, etykieta)`` rekordu powstałego ze zgłoszenia.

        Zwraca ``(None, None)``, gdy ``odpowiednik_w_bpp`` nie jest ustawiony
        albo wskazuje na rekord, którego nie da się już załadować (skasowany
        model / nieistniejący wiersz — GenericFK nie ma integralności).
        """
        if obj is None or obj.content_type_id is None or not obj.object_id:
            return None, None

        try:
            rekord = obj.odpowiednik_w_bpp
            if rekord is None:
                return None, None

            opts = rekord._meta
            return (
                reverse(
                    f"admin:{opts.app_label}_{opts.model_name}_change",
                    args=[rekord.pk],
                ),
                str(rekord),
            )
        except Exception:
            # Zerwany GenericFK to w adminie brak danych do pokazania, nie
            # awaria — logujemy traceback, bez alarmu Rollbara.
            zaloguj_polkniety_wyjatek(
                f"Budowanie linku do odpowiednika w BPP (zgłoszenie pk={obj.pk})",
                logger=logger,
                do_monitoringu=False,
            )
            return None, None

    @staticmethod
    def _sesja_importu_url(sesja) -> str:
        return reverse(
            "admin:importer_publikacji_importsession_change", args=[sesja.pk]
        )

    @staticmethod
    def _ostatnia_sesja_importu(obj):
        """Najnowsza sesja importu związana ze zgłoszeniem albo ``None``.

        ``ImportSession.Meta.ordering`` to ``["-created"]``, więc ``first()``
        zwraca **najnowszą** sesję — i o to chodzi: gdy import był ponawiany,
        operatora interesuje ostatnie podejście, nie pierwsze.

        ``sesje_importu`` to relacja odwrotna z ``importer_publikacji``.
        ``getattr`` z wartością domyślną — relacja jest dokładana osobną
        migracją tej samej gałęzi, a admin zgłoszeń nie może się wywalić,
        gdy jej jeszcze nie ma.
        """
        manager = getattr(obj, "sesje_importu", None)
        if manager is None:
            return None
        return manager.first()

    zwroc_view_template = (
        "admin/zglos_publikacje/zgloszenie_publikacji/zwroc_zgloszenie.html"
    )

    @transaction.atomic
    def zwroc_view(self, request, id, form_url="", extra_context=None):
        opts = Zgloszenie_Publikacji._meta
        # Sam dostęp do panelu (``admin_view``) nie wystarcza: zwrot zmienia
        # zgłoszenie i wysyła e-mail z linkiem do edycji.
        if not self.moze_zwracac(request):
            raise PermissionDenied
        # Przez ``get_object`` (zakres admina), a zgłoszenia z kosza nie
        # zwracamy (najpierw „Przywróć").
        obj = self.get_object(request, id)
        if obj is None or obj.deleted_at is not None:
            raise Http404("Zgłoszenie nie istnieje albo jest w koszu")
        form_class = ZwrocEmailForm

        add = False

        if request.method == "POST":
            form = form_class(request.POST, request.FILES, instance=obj)
            form_validated = form.is_valid()
            if form_validated:
                change_message = f"Rekord został zwrócony, przyczyna {form.cleaned_data['przyczyna_zwrotu']}"
                # Zwrot jako wersja w historii (FD#587): stan sprzed zwrotu
                # i po nim, z przyczyną w opisie zmiany.
                zapewnij_wersje_poczatkowa(Zgloszenie_Publikacji.objects.get(pk=obj.pk))
                with transaction.atomic(), reversion.create_revision():
                    new_object = self.save_form(request, form, change=True)
                    new_object.status = Zgloszenie_Publikacji.Statusy.WYMAGA_ZMIAN
                    new_object.kod_do_edycji = uuid.uuid4()
                    self.save_model(request, new_object, form, not add)
                    reversion.add_to_revision(new_object)
                    reversion.set_user(request.user)
                    reversion.set_comment(change_message)
                self.log_change(request, new_object, change_message)

                def _():
                    sent_okay = None
                    try:
                        # FD#672: nadawca i serwer SMTP uczelni z adresu,
                        # pod którym redakcja obsługuje zgłoszenie.
                        # FD 669: mail w języku zgłoszenia (panel jest
                        # zawsze po polsku).
                        wyslij_do_zglaszajacego(
                            Uczelnia.objects.get_for_request(request),
                            "zwroc_zgloszenie",
                            obj,
                            {"site_url": request.get_host()},
                            headers={"reply-to": request.user.email},
                        )
                        sent_okay = True
                    except Exception:
                        capture_exception(sys.exc_info())

                        messages.add_message(
                            request,
                            messages.WARNING,
                            f"Z uwagi na błąd wysyłania komunikatu z powiadomieniem, użytkownik {obj.email} "
                            "nie został powiadomiony o dodaniu zgłoszenia. Prosimy wysłać e-mail ręcznie. ",
                        )

                    if sent_okay:
                        messages.add_message(
                            request,
                            messages.INFO,
                            f"Użytkownik {obj.email} został powiadomiony o zwróceniu zgłoszenia przez e-mail.",
                        )

                transaction.on_commit(_)
                return HttpResponseRedirect("../..")

        preserved_filters = self.get_preserved_filters(request)
        form_url = add_preserved_filters(
            {"preserved_filters": preserved_filters, "opts": opts}, form_url
        )

        fieldsets = [(None, {"fields": ["przyczyna_zwrotu"]})]

        adminForm = helpers.AdminForm(form_class(), fieldsets, {}, model_admin=self)

        context = {
            "title": f"Zwróć zgłoszenie {obj}",
            "has_change_permission": True,
            "has_view_permission": True,
            "has_editable_inline_admin_formsets": False,
            "has_delete_permission": False,
            "has_add_permission": False,
            "form_url": form_url,
            "adminform": adminForm,
            "opts": opts,
            "app_label": opts.app_label,
            "original": obj,
            "add": add,
            "change": True,
            "is_popup": False,
            "save_as": False,
            "show_save": False,
            "show_save_and_add_another": False,
            "show_save_and_continue": True,
        }
        context.update(extra_context or {})

        return render(request, self.zwroc_view_template, context)

    dopasuj_autorow_template = (
        "admin/zglos_publikacje/zgloszenie_publikacji/dopasuj_autorow.html"
    )

    def dopasuj_autorow_view(self, request, id):
        """Redakcja dopasowuje autorów spoza BPP ze zgłoszenia do autorów
        w BPP (wybór z podpowiedzi albo wyszukiwarka z zakładaniem autora).

        Dopasowany wiersz staje się zwykłym autorem z BPP z jednostką;
        imiona, nazwisko, ORCID i afiliacja zostają jako ślad, jak osobę
        zgłoszono. Zmiana to wersja w historii zgłoszenia (FD#587).
        Reguła kreatora „co najmniej jeden autor uczelni” tu nie obowiązuje.
        """
        from django.forms import formset_factory

        from zglos_publikacje.pdf_autorzy import kandydaci_w_bpp

        if not self.moze_zwracac(request):
            raise PermissionDenied
        obj = self.get_object(request, id)
        if obj is None or obj.deleted_at is not None:
            raise Http404("Zgłoszenie nie istnieje albo jest w koszu")

        jeden_wiersz = request.GET.get("wiersz", "")
        wiersze = self._wiersze_do_dopasowania(obj, jeden_wiersz)
        pozycje = {
            pk: nr
            for nr, pk in enumerate(
                obj.zgloszenie_publikacji_autor_set.values_list("pk", flat=True),
                start=1,
            )
        }
        uczelnia = Uczelnia.objects.get_for_request(request)
        kandydaci = {zpa.pk: kandydaci_w_bpp(zpa) for zpa in wiersze}
        po_pk = {zpa.pk: zpa for zpa in wiersze}

        FormSet = formset_factory(DopasujAutoraForm, extra=0)

        def _formset(data=None):
            fs = FormSet(
                data,
                initial=[{"wiersz": zpa.pk} for zpa in wiersze],
                form_kwargs={"uczelnia": uczelnia, "wiersze": po_pk, "rok": obj.rok},
                prefix="dopasuj",
            )
            for form, zpa in zip(fs.forms, wiersze, strict=False):
                form.fields["kandydat"].choices = [("", "— nie wybieraj —")] + [
                    (str(a.pk), f"{a} ({opis})") for a, opis in kandydaci[zpa.pk]
                ]
            return fs

        if request.method == "POST":
            formset = _formset(request.POST)
            if formset.is_valid():
                odpowiedz = self._obsluz_dopasowanie(request, obj, formset, po_pk)
                if odpowiedz is not None:
                    return odpowiedz
        else:
            formset = _formset()

        context = {
            **self.admin_site.each_context(request),
            "title": f"Dopasuj autorów spoza BPP — {obj.tytul_oryginalny}",
            "jeden_wiersz": bool(jeden_wiersz),
            "moze_dodac_autora": self._moze_dodac_autora(request),
            "opts": self.model._meta,
            "original": obj,
            "formset": formset,
            "wiersze": [
                (
                    form,
                    po_pk[form.initial["wiersz"]],
                    pozycje[form.initial["wiersz"]],
                    self._url_nowego_autora(po_pk[form.initial["wiersz"]]),
                )
                for form in formset.forms
            ],
        }
        return render(request, self.dopasuj_autorow_template, context)

    def _obsluz_dopasowanie(self, request, obj, formset, po_pk):
        """Zapis poprawnego formsetu dopasowania. Zwraca przekierowanie albo
        ``None``, gdy zapis się nie udał (strona pokazuje się ponownie)."""
        zmiany = []
        for form in formset:
            autor = form.cleaned_data.get("wybrany_autor")
            zpa = po_pk.get(form.cleaned_data.get("wiersz"))
            if autor is None or zpa is None:
                continue
            zmiany.append(
                (
                    zpa,
                    autor,
                    form.cleaned_data["wybrana_jednostka"],
                    form.cleaned_data.get("wybrana_dyscyplina"),
                )
            )
        if not zmiany:
            messages.warning(request, "Nie wybrano żadnego autora.")
            return HttpResponseRedirect("../change/")
        try:
            self._zapisz_dopasowanie(request, obj, zmiany)
        except ValidationError as e:
            # Formularz sprawdza wiersze walidacją modelu; tu trafia tylko
            # to, co zmieniło się w bazie w międzyczasie. Zapis jest
            # w transakcji — nic nie zostało zmienione.
            messages.error(
                request, "Nie zapisano dopasowania: " + "; ".join(e.messages)
            )
            return None
        messages.info(
            request,
            f"Dopasowano autorów spoza BPP: {len(zmiany)}. Sprawdź "
            "jednostkę i dyscyplinę przy dopasowanym autorze.",
        )
        return HttpResponseRedirect("../change/")

    @staticmethod
    def _wiersze_do_dopasowania(obj, jeden_wiersz=""):
        """Autorzy spoza BPP zgłoszenia. ``jeden_wiersz`` (``?wiersz=<pk>``,
        kliknięcie autora spoza BPP na stronie zgłoszenia) zawęża do niego."""
        wiersze = obj.zgloszenie_publikacji_autor_set.filter(autor=None)
        if jeden_wiersz:
            if not jeden_wiersz.isdigit():
                raise Http404("Nieprawidłowy wiersz")
            wiersze = wiersze.filter(pk=jeden_wiersz)
        return list(wiersze.order_by("kolejnosc", "pk"))

    def _moze_dodac_autora(self, request):
        autor_admin = self.admin_site._registry.get(Autor)
        return autor_admin is not None and autor_admin.has_add_permission(request)

    @staticmethod
    def _url_nowego_autora(zpa):
        """Formularz dodawania autora (okno popup) z imionami, nazwiskiem
        i ORCID z wiersza zgłoszenia."""
        dane = {IS_POPUP_VAR: 1, "imiona": zpa.imiona, "nazwisko": zpa.nazwisko}
        if zpa.orcid:
            dane["orcid"] = zpa.orcid
        return reverse("admin:bpp_autor_add") + "?" + urlencode(dane)

    @transaction.atomic
    def _zapisz_dopasowanie(self, request, obj, zmiany):
        zapewnij_wersje_poczatkowa(Zgloszenie_Publikacji.objects.get(pk=obj.pk))
        opisy = []
        with reversion.create_revision():
            for zpa, autor, jednostka, dyscyplina in zmiany:
                opis = f"{jednostka}" + (f", {dyscyplina}" if dyscyplina else "")
                opisy.append(f"{zpa.opis_autora_spoza_bpp()} → {autor} ({opis})")
                zpa.autor = autor
                zpa.jednostka = jednostka
                zpa.dyscyplina_naukowa = dyscyplina
                zpa.afiliuje = jednostka.przyjmuje_afiliacje()
                if uczelnia := Uczelnia.objects.get_for_request(request):
                    zpa._uczelnia = uczelnia
                zpa.save()
            reversion.add_to_revision(Zgloszenie_Publikacji.objects.get(pk=obj.pk))
            reversion.set_user(request.user)
            komentarz = "Redakcja dopasowała autorów spoza BPP: " + "; ".join(opisy)
            reversion.set_comment(komentarz)
        self.log_change(request, obj, komentarz)

    def pobierz_plik_view(self, request, id):
        """Pobierz plik załącznika przez X-Accel-Redirect (legacy)."""
        obj = self.get_object(request, id)
        if obj is None:
            raise Http404("Zgłoszenie nie istnieje")

        if not self.has_view_permission(request, obj):
            raise Http404("Zgłoszenie nie istnieje")

        if not obj.plik:
            raise Http404("Brak pliku")

        filename = _nazwa_pliku_do_pobrania(obj.plik, obj.oryginalna_nazwa_pliku)
        return sendfile(
            request,
            obj.plik.path,
            attachment=True,
            attachment_filename=filename,
        )

    def pobierz_zalacznik_view(self, request, id, zalacznik_id):
        """Pobierz konkretny załącznik przez X-Accel-Redirect."""
        obj = self.get_object(request, id)
        if obj is None:
            raise Http404("Zgłoszenie nie istnieje")

        if not self.has_view_permission(request, obj):
            raise Http404("Zgłoszenie nie istnieje")

        try:
            zalacznik = obj.zalaczniki.get(pk=zalacznik_id)
        except Zgloszenie_Publikacji_Zalacznik.DoesNotExist:
            raise Http404("Załącznik nie istnieje") from None

        if not zalacznik.plik:
            raise Http404("Brak pliku")

        filename = _nazwa_pliku_do_pobrania(
            zalacznik.plik, zalacznik.oryginalna_nazwa_pliku
        )
        return sendfile(
            request,
            zalacznik.plik.path,
            attachment=True,
            attachment_filename=filename,
        )

    @admin.display(description="Plik załącznika")
    def plik_do_pobrania(self, obj):
        """Legacy - pokazuje tylko stare pole plik."""
        if not obj.plik:
            return "-"

        url = reverse(
            "admin:zglos_publikacje_zgloszenie_publikacji_pobierz_plik",
            args=[obj.pk],
        )
        display_name = _nazwa_pliku_do_pobrania(obj.plik, obj.oryginalna_nazwa_pliku)
        return format_html(
            '<a href="{}">{}</a>',
            url,
            display_name,
        )

    @admin.display(description="Dostępna w sieci pod adresem")
    def strona_www_link(self, obj):
        """Adres pracy otwierany w nowej karcie (FD#456).

        Domyślny render ``URLField`` w adminie to link w tej samej karcie —
        klik wyrzucał operatora z oglądanego zgłoszenia.
        """
        if not obj.strona_www:
            return "-"
        return format_html(
            '<a href="{}" target="_blank" rel="noopener noreferrer">{}</a>',
            obj.strona_www,
            obj.strona_www,
        )

    @admin.display(description="Pliki")
    def pliki_do_pobrania(self, obj):
        """Wyświetla wszystkie pliki - stare pole plik + nowe załączniki."""
        parts = []

        # Stare pole plik (legacy)
        if obj.plik:
            url = reverse(
                "admin:zglos_publikacje_zgloszenie_publikacji_pobierz_plik",
                args=[obj.pk],
            )
            display_name = _nazwa_pliku_do_pobrania(
                obj.plik, obj.oryginalna_nazwa_pliku
            )
            parts.append(
                format_html(
                    '<a href="{}">📄 {} (legacy)</a>',
                    url,
                    display_name,
                )
            )

        # Nowe załączniki
        for zalacznik in obj.zalaczniki.all():
            url = reverse(
                "admin:zglos_publikacje_zgloszenie_publikacji_pobierz_zalacznik",
                args=[obj.pk, zalacznik.pk],
            )
            parts.append(
                format_html(
                    '<a href="{}">📎 {}</a>',
                    url,
                    _nazwa_pliku_do_pobrania(
                        zalacznik.plik, zalacznik.oryginalna_nazwa_pliku
                    ),
                )
            )

        if not parts:
            return "-"

        return format_html_join("<br/>", "{}", ((part,) for part in parts))

    def importer_url(
        self, obj: Zgloszenie_Publikacji, changelist_filters: str | None = None
    ) -> str | None:
        """Zbuduj URL importera dla adresu zgłoszenia albo zwróć ``None``.

        Priorytet: jeśli z pola „Dostępna w sieci pod adresem" (lub z pola
        DOI zgłoszenia) da się wyłuskać DOI — importer z providerem CrossRef
        i wypełnionym identyfikatorem. W przeciwnym razie, jeśli adres w
        ogóle jest — importer z providerem „Pozostałe strony WWW" (import z
        ogólnej strony), z adresem w polu identyfikatora. Gdy adresu nie ma
        — ``None`` (przycisku importera nie pokazujemy).

        Zgłoszenie już domknięte importerem także zwraca ``None``: przycisk
        znika, żeby operator nie zaimportował tej samej pracy drugi raz
        (FD#443, §7 specyfikacji).

        ``changelist_filters`` (querystring filtrów listy zgłoszeń) jedzie
        do importera jako ``zgloszenia_filtry`` — po imporcie przycisk
        „Wróć do zgłoszeń" wraca na tę samą listę (FD#482).
        """
        if obj.status == Zgloszenie_Publikacji.Statusy.ZAIMPORTOWANY:
            return None

        doi = extract_doi_from_url(obj.strona_www) or extract_doi_from_url(
            getattr(obj, "doi", None)
        )

        if doi:
            params = {"provider": "CrossRef", "identifier": doi}
        elif obj.strona_www:
            # Nazwa providera musi zgadzać się z WWWProvider.name.
            params = {
                "provider": "Pozostałe strony WWW",
                "identifier": obj.strona_www,
            }
        else:
            return None

        # Kontekst zgłoszenia musi przeżyć skok do importera — bez niego
        # sesja importu nie ma jak domknąć zgłoszenia (FD#443, §6 ścieżka A).
        params["zgloszenie"] = obj.pk
        if changelist_filters:
            params["zgloszenia_filtry"] = changelist_filters

        return "{}?{}".format(
            reverse("importer_publikacji:index"),
            urlencode(params),
        )

    def wydzial_pierwszego_autora(self, obj: Zgloszenie_Publikacji):
        try:
            return (
                obj.zgloszenie_publikacji_autor_set.filter(
                    jednostka__skupia_pracownikow=True
                )
                .first()
                .jednostka.wydzial.nazwa
            )
        except Exception:
            # Kolumna admina — brak autora/jednostki/wydziału to często
            # oczekiwany brak danych; logujemy traceback, bez alarmu Rollbara.
            zaloguj_polkniety_wyjatek(
                f"Ustalanie wydziału pierwszego autora zgłoszenia (pk={obj.pk})",
                logger=logger,
                do_monitoringu=False,
            )

    wydzial_pierwszego_autora.short_description = "Wydział pierwszego autora"
