"""Klasy pomocnicze dla klas ModelAdmin które chcą korzystać z parametru
GET ``numer_zgloszenia`` czyli wypełniać dane wstępne wg zawartości zgłoszenia
o danym numerze ID."""

from django.contrib import messages
from django.contrib.auth import get_permission_codename
from django.utils import timezone

from bpp import const
from bpp.admin.helpers.fieldsets import MODEL_Z_OPLATA_ZA_PUBLIKACJE


def _ma_prawo_do_zgloszen(user, *akcje):
    from zglos_publikacje.models import Zgloszenie_Publikacji

    if user is None or not user.is_active:
        return False
    if user.is_superuser:
        return True
    opts = Zgloszenie_Publikacji._meta
    return any(
        user.has_perm(f"{opts.app_label}.{get_permission_codename(akcja, opts)}")
        for akcja in akcje
    )


def moze_czytac_zgloszenia(user):
    """Czy użytkownik może czytać zgłoszenia publikacji — ta sama reguła, co
    w adminie zgłoszeń (``has_view_permission``: prawo ``view`` albo
    ``change`` do ``Zgloszenie_Publikacji``; daje je grupa „zgłoszenia
    publikacji”). Bez niej parametr ``?numer_zgloszenia=`` w formularzu
    rekordu pozwalał po samym numerze odczytać cudze zgłoszenie (dane,
    autorzy, e-mail, pliki)."""
    return _ma_prawo_do_zgloszen(user, "view", "change")


def moze_przyjmowac_zgloszenia(user):
    """Oznaczenie zgłoszenia jako przyjętego zmienia jego stan i wysyła
    zgłaszającemu e-mail — wymaga prawa ``change``, jak „Zwróć do autora”
    w adminie zgłoszeń."""
    return _ma_prawo_do_zgloszen(user, "change")


def ostrzez_o_braku_prawa_do_zgloszen(request):
    """Komunikat raz na żądanie (formularz pyta o zgłoszenie kilka razy:
    dane wstępne, wiersze autorów, liczba wierszy)."""
    if getattr(request, "_bpp_brak_prawa_do_zgloszen_zgloszony", False):
        return
    request._bpp_brak_prawa_do_zgloszen_zgloszony = True
    messages.warning(
        request,
        "Nie masz uprawnień do zgłoszeń publikacji — numer zgłoszenia "
        "pominięto: formularz nie został wypełniony danymi zgłoszenia, "
        "a samo zgłoszenie pozostaje bez zmian.",
        fail_silently=True,
    )


class KorzystaZNumeruZgloszeniaMixin:
    """Mixin dla klas korzystajacych z parametru 'numer_zgloszenia', który to numer
    powoduje wypełnienie wstępnych parametrów wg zgłoszenia o ID podanym jako parametr GET.
    """

    def get_zgloszenie_publikacji(self, request):
        if request.method == "GET":
            nz = request.GET.get(const.NUMER_ZGLOSZENIA_PARAM, "")
            if nz.isnumeric():
                from zglos_publikacje.models import Zgloszenie_Publikacji

                if not moze_czytac_zgloszenia(getattr(request, "user", None)):
                    ostrzez_o_braku_prawa_do_zgloszen(request)
                    return None

                try:
                    return Zgloszenie_Publikacji.objects.get(pk=nz)
                except Zgloszenie_Publikacji.DoesNotExist:
                    pass


class KorzystaZNumeruZgloszeniaInlineMixin(KorzystaZNumeruZgloszeniaMixin):
    """Mixin dla klas Inline znajdujacych się w formualrzach ModelAdmin,
    korzystajacych ze zgłoszeń prac przez uzytkownikow. Funkcja ``get_extra`` zwraca
    ilosc formularzy, jaka powinna byc wyswietlona aby pokryc zapotrzebowanie na
    inicjalne wartosci dla autorów."""

    def get_extra(self, request, obj=None, **kwargs):
        z = self.get_zgloszenie_publikacji(request)
        if z is not None:
            # Autorów spoza BPP nie da się wpisać w wiersz rekordu (nie ma
            # ich w bazie) — ``get_formset_kwargs`` wymienia ich redaktorowi.
            return z.zgloszenie_publikacji_autor_set.filter(autor__isnull=False).count()
        return super().get_extra(request=request, obj=obj, **kwargs)


class UzupelniajWstepneDanePoNumerzeZgloszeniaMixin(
    KorzystaZNumeruZgloszeniaMixin,
):
    """Mixin dla klas ModelAdmin które chcą miec wypełniane parametry wg zgłoszenia
    z parametru requestu GET ``numer_zgloszenia``.

    Obecnie dla Wydawnictwo_Ciagle i Wydawnictwo_Zwarte.

    """

    def get_changeform_initial_data(self, request):
        z = self.get_zgloszenie_publikacji(request)
        if z is not None:
            ret = {
                "tytul_oryginalny": z.tytul_oryginalny,
                "rok": z.rok,
                "public_www": z.strona_www,
                "public_dostep_dnia": timezone.now().date(),
            }

            for pole in MODEL_Z_OPLATA_ZA_PUBLIKACJE:
                ret[pole] = getattr(z, pole)

            # Wydawca z nowego formularza
            if z.wydawca_bpp_id:
                ret["wydawca"] = z.wydawca_bpp_id

            # Wydawnictwo nadrzędne z nowego formularza
            if z.wydawnictwo_nadrzedne_bpp_id:
                ret["wydawnictwo_nadrzedne"] = z.wydawnictwo_nadrzedne_bpp_id

            ret["adnotacje"] = (
                f"E-mail zgłaszającego: <{z.email}>.\n"
                f"Numer zgłoszenia: {z.id} -- {z}\n"
                f"Pole 'Dostęp dnia' ustawione automatycznie"
                f" na datę utworzenia rekordu. "
            )

            return ret

        return super().get_changeform_initial_data(request)

    def response_add(self, request, obj, post_url_continue=None):
        """Mantis 1288: rekord dodany ze zgłoszenia oznacza zgłoszenie jako
        przyjęte i wysyła zgłaszającemu mail z linkiem do rekordu.

        Formularz dodawania wysyła POST pod ten sam adres, więc
        ``numer_zgloszenia`` zostaje w ``request.GET``.
        """
        nz = request.GET.get(const.NUMER_ZGLOSZENIA_PARAM, "")
        if nz.isnumeric() and not moze_czytac_zgloszenia(
            getattr(request, "user", None)
        ):
            ostrzez_o_braku_prawa_do_zgloszen(request)
        elif nz.isnumeric():
            self._dolacz_pliki_zgloszenia(request, obj, int(nz))

            from zglos_publikacje.powiadomienia import oznacz_jako_przyjete

            if not moze_przyjmowac_zgloszenia(getattr(request, "user", None)):
                messages.warning(
                    request,
                    f"Nie masz uprawnień do zmiany zgłoszeń publikacji — "
                    f"zgłoszenia nr {nz} nie oznaczono jako przyjętego.",
                    fail_silently=True,
                )
            elif oznacz_jako_przyjete(int(nz), obj, request.get_host()):
                messages.info(
                    request,
                    f"Zgłoszenie nr {nz} oznaczono jako przyjęte; zgłaszający "
                    "dostanie e-mail z linkiem do rekordu.",
                    fail_silently=True,
                )
        return super().response_add(request, obj, post_url_continue)

    def _dolacz_pliki_zgloszenia(self, request, obj, pk):
        """Plik i załączniki zgłoszenia — kopie jako niejawne elementy
        repozytorium nowego rekordu (ten sam helper co w importerze)."""
        from bpp.pliki_repozytorium import dolacz_pliki_do_rekordu, pliki_zgloszenia
        from zglos_publikacje.models import Zgloszenie_Publikacji

        z = Zgloszenie_Publikacji.objects.filter(pk=pk).first()
        if z is None:
            return
        wynik = dolacz_pliki_do_rekordu(obj, pliki_zgloszenia(z))
        if wynik.dolaczone:
            messages.info(request, wynik.komunikat_o_dolaczonych(), fail_silently=True)
        if wynik.brakujace:
            messages.warning(
                request, wynik.komunikat_o_brakujacych(), fail_silently=True
            )

    def get_formset_kwargs(self, request, obj, inline, prefix):
        if not (
            prefix == "autorzy_set"
            and obj.pk is None
            and str(type(inline)).find("<locals>.baseModel_AutorInline") > -1
        ):
            return super().get_formset_kwargs(request, obj, inline, prefix)

        z = self.get_zgloszenie_publikacji(request)

        if z is None:
            return super().get_formset_kwargs(request, obj, inline, prefix)

        from bpp.models import Uczelnia
        from zglos_publikacje.dyscypliny import podpowiedz_dla_redakcji

        # FD#640: dane zgłoszenia to propozycja — obcemu autorowi nie
        # przenosimy jednostki uczelni ani dyscypliny, a dyscypliny bez
        # przypisania na rok pracy nie wpisujemy (redaktor dostaje komunikat).
        uczelnia = Uczelnia.objects.get_for_request(request)
        initial = []
        spoza_bpp = []
        for nr, zpa in enumerate(
            z.zgloszenie_publikacji_autor_set.select_related(
                "autor", "jednostka", "dyscyplina_naukowa"
            ),
            start=1,
        ):
            if zpa.spoza_bpp:
                spoza_bpp.append(f"{nr}. {zpa.opis_autora_spoza_bpp()}")
                continue
            if uczelnia is not None:
                zpa._uczelnia = uczelnia
            wiersz, uwagi = podpowiedz_dla_redakcji(zpa, z.rok)
            initial.append(wiersz)
            for uwaga in uwagi:
                messages.warning(request, uwaga, fail_silently=True)

        if spoza_bpp:
            messages.warning(
                request,
                "Zgłoszenie zawiera autorów spoza BPP (nie ma ich w bazie), "
                "których nie wpisano do rekordu: "
                + "; ".join(spoza_bpp)
                + ". Najpierw dopasuj ich do autorów w BPP na stronie zgłoszenia "
                "(„🔗 Dopasuj autorów spoza BPP”) i otwórz ten formularz "
                "ponownie, dodaj ich tu ręcznie we właściwej kolejności albo "
                "przyjmij zgłoszenie importerem publikacji.",
                fail_silently=True,
            )

        return {
            **super().get_formset_kwargs(request, obj, inline, prefix),
            "initial": initial,
        }
