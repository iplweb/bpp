"""Akcje na wierszach podglądu: dopasowanie autora, przepięcia, odpięcia."""

from braces.views import GroupRequiredMixin
from django.contrib import messages
from django.http import Http404, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.functional import cached_property
from django.views import View

from bpp.models import Autor
from import_pracownikow.models import (
    ImportPracownikow,
    ImportPracownikowOdpiecie,
    ImportPracownikowRow,
    wiersz_kwalifikuje_do_przepiecia,
)
from import_pracownikow.pbn import adnotuj_pbn_instytucjonalny
from import_pracownikow.pewnosc import (
    STATUS_BRAK,
    STATUS_RECZNY,
    odtworz_autor_jednostka,
)

from .przepiecia import oznacz_przepiecie_prac
from .wspolne import GROUP_REQUIRED, WymagajUczelniZRequestuMixin


class _ImportPodgladMixin(GroupRequiredMixin, WymagajUczelniZRequestuMixin, View):
    """Wspólna bramka podglądu importu (owner/superuser scoping + stan
    ``przeanalizowany``) dla widoków HTMX modyfikujących decyzje wiersza/odpięcia
    (Faza 3/4). Wydzielona, żeby scoping i bramka żyły w JEDNYM miejscu —
    dziedziczą po niej ``_WierszImportuMixin`` (dokłada ``row``/``_render_wiersz``)
    i ``PrzelaczOdpiecieView`` (dokłada ``odpiecie``)."""

    group_required = GROUP_REQUIRED

    @cached_property
    def parent_object(self):
        obj = get_object_or_404(ImportPracownikow, pk=self.kwargs["pk"])
        if obj.owner_id != self.request.user.pk and not self.request.user.is_superuser:
            raise Http404
        self.sprawdz_uczelnie(obj)  # multi-hosted: obcy import → 404
        return obj

    def _blad_jesli_nie_podglad(self):
        """G3: modyfikacje decyzji o osobach (wybór/edycja autora, odpięcie,
        utwórz-nowego, przepięcie) dozwolone dla importu w fazie edytowalnej —
        podgląd (``przeanalizowany``) LUB faza osób po zapisie struktury
        (``struktura_zintegrowana``). Bez tej bramki bezpośredni POST (retry
        HTMX, back-button, wyścig z Zatwierdź) na imporcie już `zintegrowanym`
        nadpisałby audyt ``log_zmian`` po commicie / zmienił decyzję odpięcia po
        jej wykonaniu. Zwraca ``HttpResponseBadRequest`` (blokada) albo ``None``."""
        if not self.parent_object.edytowalny_podglad:
            return HttpResponseBadRequest(
                "Decyzje o osobach można edytować tylko przed zapisem osób."
            )
        return None


class _WierszImportuMixin(_ImportPodgladMixin):
    """Wspólny fetch wiersza importu (dokłada ``row`` do bazowej bramki
    ``_ImportPodgladMixin``). Render partiala do odpowiedzi HTMX.

    Odpowiedź HTMX to SAM partial komórek (``_wiersz_preview_kom.html``) — bez
    wrappera ``<tr>``. Akcje wiersza swapują ``innerHTML`` istniejącego ``<tr>``,
    więc węzeł zostaje stały i DataTables odczytuje go po swapie (uwaga #6)."""

    partial_template = "import_pracownikow/partials/_wiersz_preview_kom.html"

    @cached_property
    def row(self):
        return get_object_or_404(
            ImportPracownikowRow, pk=self.kwargs["row_pk"], parent=self.parent_object
        )

    def _render_wiersz(self):
        # Re-pobierz wiersz przez get_details_set(), żeby partial miał adnotacje
        # nr_arkusza/nr_wiersza (RawSQL) oraz autor_z_pbn_inst (Exists) — inaczej
        # te komórki/badge byłyby puste po swapie HTMX. Odzwierciedla zapisane
        # właśnie zmiany.
        row = adnotuj_pbn_instytucjonalny(self.parent_object.get_details_set()).get(
            pk=self.row.pk
        )
        oznacz_przepiecie_prac([row], self.parent_object)
        return render(
            self.request,
            self.partial_template,
            {"row": row, "parent_object": self.parent_object},
        )


def _zwiaz_autora_z_wierszem(row, autor):
    """Wiąże wiersz importu z WSKAZANYM autorem (ręczny wybór / override) i
    przelicza powiązanie ``Autor_Jednostka`` + ``zmiany_potrzebne``. Wspólny
    rdzeń ``WybierzKandydataView`` (wybór spośród policzonych kandydatów) i
    ``DopasujAutoraView`` (dowolny autor z autocomplete).

    - ustawia ``row.autor = autor`` PRZED liczeniem (``odtworz_autor_jednostka``
      / ``check_if_integration_needed`` czytają ``self.autor``);
    - **guard ``jednostka=None``**: wiersz z odroczoną jednostką NIE może wołać
      ``odtworz_autor_jednostka`` — ta odłożyłaby AJ z ``jednostka=None`` do
      ``diff_do_utworzenia`` → integracja (``_materializuj_diff``)
      ``get_or_create(jednostka_id=None)`` → ``IntegrityError`` ubijający cały
      task liveops. Mirror ``analyze._przetworz_wiersz`` (jednostka odroczona →
      ``autor_jednostka=None``, zdejmij wpis AJ, ``zmiany_potrzebne=False``);
    - ręczny wybór jest jednoznaczny → ``confidence = STATUS_RECZNY``
      (świadomy wybór operatora — NIE „twardy match" z auto-analizy, badge nie
      kłamie), ``utworz_nowego=False``, ``przepnij_prace=False`` (G2: zmiana
      autora unieważnia opt-in przepięcia poprzedniego autora);
    - zeruje ``wybrany_kandydat`` (``WybierzKandydataView`` przywraca je PO
      helperze jako provenance wyboru spośród kandydatów).

    Zapisuje wiersz KOMPLETNYM ``update_fields`` — bez zerowanych flag
    (``utworz_nowego``/``przepnij_prace``/``wybrany_kandydat``) reset nie
    trafiłby do bazy.
    """
    row.autor = autor
    if row.jednostka_id is None:
        row.diff_do_utworzenia.pop("autor_jednostka", None)
        row.autor_jednostka = None
        row.zmiany_potrzebne = False
        # Zmiana autora unieważnia decyzję okresu (odtworz robi to sam w else).
        row._zapomnij_okres()
    else:
        odtworz_autor_jednostka(row, autor)
    row.confidence = STATUS_RECZNY
    row.utworz_nowego = False
    row.przepnij_prace = False
    row.wybrany_kandydat = None
    # Zmiana autora przestawia praktycznie każdy stan pola (ekstraktory czytają
    # autora i jego powiązanie), a filtr listy wyników działa na zmaterializowanym
    # `stany_pol_snapshot` w SQL — bez przeliczenia tutaj filtr kłamałby po cichu
    # aż do końca fazy osób. Liczymy przez `stany_pol_live()`, bo `stany_pol()`
    # przy niepustym snapshocie zwróciłoby po prostu starą wartość.
    row.stany_pol_snapshot = row.stany_pol_live()
    row.save(
        update_fields=[
            "autor",
            "confidence",
            "autor_jednostka",
            "diff_do_utworzenia",
            "zmiany_potrzebne",
            "utworz_nowego",
            "przepnij_prace",
            "wybrany_kandydat",
            "stany_pol_snapshot",
        ]
    )


class WybierzKandydataView(_WierszImportuMixin):
    """POST: ustaw wybranego kandydata dla wiersza ``wielu`` → materializuj
    ``row.autor`` i przelicz ``zmiany_potrzebne``. Zwraca partial wiersza."""

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        row = self.row
        try:
            wybrany_id = int(request.POST.get("wybrany_kandydat", ""))
        except (TypeError, ValueError):
            return HttpResponseBadRequest("Brak lub błędny wybrany_kandydat.")
        kandydat = row.kandydaci.filter(autor_id=wybrany_id).first()
        if kandydat is None:
            # Wybór musi być jednym z zapisanych kandydatów tego wiersza.
            return HttpResponseBadRequest("Autor nie jest kandydatem tego wiersza.")

        autor = kandydat.autor
        _zwiaz_autora_z_wierszem(row, autor)
        # Provenance kandydata: helper wyzerował ``wybrany_kandydat`` na None,
        # tu nadpisujemy go wybranym autorem (ślad, że wybór padł spośród
        # policzonych kandydatów — nie override z autocomplete).
        row.wybrany_kandydat = autor
        row.save(update_fields=["wybrany_kandydat"])
        return self._render_wiersz()


class DopasujAutoraView(_WierszImportuMixin):
    """POST (HTMX): dopasuj wiersz do WSKAZANEGO autora BPP z autocomplete
    ``import-autor-autocomplete`` — override dla ``twardy``/``zgadywanie``,
    wybór dla ``brak``, „inny autor" dla ``wielu``. Wiąże ``row.autor`` i
    przelicza jak ``WybierzKandydataView`` przez wspólny
    ``_zwiaz_autora_z_wierszem`` (ustawia ``STATUS_RECZNY``).

    ``autor`` (pk) walidowany ``get_object_or_404`` — przy ręcznym ajaxie
    zamiast pk może przyjść tekst. Owner/superuser-scoped + bramka stanu
    ``przeanalizowany`` (via ``_WierszImportuMixin``). Zwraca partial wiersza.
    """

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        row = self.row
        autor = get_object_or_404(Autor, pk=request.POST.get("autor"))
        _zwiaz_autora_z_wierszem(row, autor)
        return self._render_wiersz()


class PrzelaczUtworzNowegoView(_WierszImportuMixin):
    """POST (HTMX): przełącz flagę ``utworz_nowego`` dla wiersza ``brak``
    (D2). Tworzenie nowego autora nastąpi dopiero w fazie commit (integracja) —
    dry-run nic nie tworzy. Wzorzec jak ``WybierzKandydataView``: owner-scoped,
    bramka stanu ``przeanalizowany``. Zwraca partial wiersza."""

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        row = self.row
        if row.confidence != STATUS_BRAK:
            return HttpResponseBadRequest(
                "„Utwórz nowego” dotyczy tylko wierszy bez dopasowania."
            )
        # Radio grupy Pomiń/Utwórz/Dopasuj: „utworz" → flaga True, cokolwiek
        # innego (Pomiń) → False. Legacy param `utworz_nowego` (checkbox) nadal
        # akceptowany, żeby stare wywołania/testy nie padły.
        wybor = request.POST.get("wybor")
        if wybor is not None:
            row.utworz_nowego = wybor == "utworz"
        else:
            row.utworz_nowego = request.POST.get("utworz_nowego") is not None
        row.save(update_fields=["utworz_nowego"])
        return self._render_wiersz()


class PrzepnijPraceView(_WierszImportuMixin):
    """POST (HTMX): przełącz flagę ``przepnij_prace`` wiersza (§10 D6/D7).

    Samo przepięcie prac wykona się dopiero w fazie commit (integracja).
    Owner/superuser-scoped + bramka stanu ``przeanalizowany`` — via
    ``_WierszImportuMixin``. F2/G2: odrzuca 400 TYLKO przy WŁĄCZANIU, gdy wiersz
    nie kwalifikuje się do przepięcia (autor/jednostka nieustawione,
    aktualna==jednostka, albo stara jednostka jest „parą z pliku”) — inaczej
    commit crashowałby na ``Jednostka.objects.get(pk=None)`` / przepinałby wbrew
    guardowi F1. ODZNACZANIE jest zawsze dozwolone: wiersz mógł przestać się
    kwalifikować po fakcie (inny wiersz rozstrzygnięto na starą jednostkę,
    rematch zmienił autora) i renderuje „—”, ale flagę-zombie w DB trzeba dać
    zdjąć. Warunek IDENTYCZNY z commit i bulk
    (``wiersz_kwalifikuje_do_przepiecia``). Zwraca partial wiersza."""

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        row = self.row
        nowa_wartosc = request.POST.get("przepnij_prace") is not None
        # G2: waliduj kwalifikację TYLKO przy włączaniu — odznaczanie musi
        # przejść nawet dla wiersza-zombie, który przestał się kwalifikować.
        if nowa_wartosc:
            pary_z_pliku = self.parent_object.pary_z_pliku()
            stara_id = row.autor.aktualna_jednostka_id if row.autor_id else None
            if not wiersz_kwalifikuje_do_przepiecia(
                row.autor_id,
                stara_id,
                row.jednostka_id,
                pary_z_pliku,
                jednostki_innej_uczelni=self.parent_object.jednostki_innej_uczelni(
                    [stara_id]
                ),
            ):
                return HttpResponseBadRequest(
                    "Wiersz nie kwalifikuje się do przepięcia prac."
                )
        row.przepnij_prace = nowa_wartosc
        row.save(update_fields=["przepnij_prace"])
        return self._render_wiersz()


class ZaznaczWszystkiePrzepieciaView(_ImportPodgladMixin):
    """POST: zaznacz ``przepnij_prace`` dla WSZYSTKICH wierszy KWALIFIKUJĄCYCH
    się do przepięcia. Owner/superuser-scoped + bramka podglądu. Redirect na
    tabelę.

    F1: warunek kwalifikacji IDENTYCZNY z podglądem i commit
    (``wiersz_kwalifikuje_do_przepiecia`` z guardem „para z pliku”). Guardu
    „stara jednostka jest w pliku” nie da się wprost wyrazić jednym
    ``.exclude(F())``, więc zbieramy pary z pliku w Pythonie i aktualizujemy po
    ``pk__in`` liście kwalifikujących wierszy."""

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        parent = self.parent_object
        pary_z_pliku = parent.pary_z_pliku()
        wiersze = list(
            parent.importpracownikowrow_set.filter(
                autor__isnull=False, jednostka__isnull=False
            ).select_related("autor")
        )
        innej_uczelni = parent.jednostki_innej_uczelni(
            row.autor.aktualna_jednostka_id for row in wiersze
        )
        kwalifikujace = []
        for row in wiersze:
            if wiersz_kwalifikuje_do_przepiecia(
                row.autor_id,
                row.autor.aktualna_jednostka_id,
                row.jednostka_id,
                pary_z_pliku,
                jednostki_innej_uczelni=innej_uczelni,
            ):
                kwalifikujace.append(row.pk)
        n = parent.importpracownikowrow_set.filter(pk__in=kwalifikujace).update(
            przepnij_prace=True
        )
        messages.success(request, f"Zaznaczono przepięcie prac dla {n} wierszy.")
        return HttpResponseRedirect(
            reverse(
                "import_pracownikow:importpracownikow-results",
                kwargs={"pk": parent.pk},
            )
        )


class PrzelaczOdpiecieView(_ImportPodgladMixin):
    """POST (HTMX): ustaw ``zaznaczone`` odpięcia (§9) z obecności pola
    ``zaznaczone`` w POST. Owner/superuser-scoped + bramka stanu
    ``przeanalizowany`` — via ``_ImportPodgladMixin``. Zwraca partial
    ``_odpiecie_row.html``."""

    # Odpowiedź HTMX to SAM partial komórek (bez wrappera <tr>) — toggle swapuje
    # innerHTML istniejącego <tr>, węzeł zostaje stały (DataTables, uwaga #6).
    partial_template = "import_pracownikow/partials/_odpiecie_row_kom.html"

    @cached_property
    def odpiecie(self):
        return get_object_or_404(
            ImportPracownikowOdpiecie,
            pk=self.kwargs["odp_pk"],
            parent=self.parent_object,
        )

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        odp = self.odpiecie
        odp.zaznaczone = request.POST.get("zaznaczone") is not None
        odp.save(update_fields=["zaznaczone"])
        # Re-pobierz z adnotacją autor_z_pbn_inst (Exists) — inaczej badge „PBN"
        # zniknąłby po swapie HTMX (partial czyta odp.autor_z_pbn_inst).
        odp = adnotuj_pbn_instytucjonalny(
            self.parent_object.odpiecia.select_related(
                "autor_jednostka__autor", "autor_jednostka__autor__tytul"
            ),
            autor_path="autor_jednostka__autor",
        ).get(pk=odp.pk)
        return render(
            request,
            self.partial_template,
            {"odp": odp, "parent_object": self.parent_object},
        )


class ZaznaczOdpieciaView(_ImportPodgladMixin):
    """POST: ustaw ``zaznaczone`` dla listy odpięć podanej w ``odp_pk`` — wiersze
    z bieżącego filtra tabeli DataTables, zebrane po stronie klienta. Flaga
    ``zaznacz`` (``1``/``0``) decyduje zaznacz/odznacz. Owner/superuser-scope +
    bramka podglądu (``_ImportPodgladMixin``). Redirect na tabelę odpięć.

    Analogicznie do ``ZaznaczWszystkiePrzepieciaView`` (form POST → redirect),
    ale zakres bierze z jawnej listy ``odp_pk`` (nie „wszystkie") — dzięki temu
    działa na podzbiorze przefiltrowanym w tabeli."""

    def post(self, request, *args, **kwargs):
        blad = self._blad_jesli_nie_podglad()
        if blad is not None:
            return blad
        parent = self.parent_object
        zaznacz = request.POST.get("zaznacz") == "1"
        # Tylko numeryczne pk — odporność na śmieci w POST (pk__in z nie-intem
        # rzuciłby ValueError). Filtr po parent = scoping (cudze odpięcia poza).
        pks = [p for p in request.POST.getlist("odp_pk") if p.isdigit()]
        n = parent.odpiecia.filter(pk__in=pks).update(zaznaczone=zaznacz)
        akcja = "zaznaczono do odpięcia" if zaznacz else "odznaczono"
        messages.success(request, f"Zbiorczo {akcja}: {n} powiązań.")
        return HttpResponseRedirect(
            reverse("import_pracownikow:odpiecia", kwargs={"pk": parent.pk})
        )
