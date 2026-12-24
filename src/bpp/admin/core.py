import logging
from decimal import Decimal
from hashlib import md5

from dal import autocomplete
from dal_select2.fields import Select2ListChoiceField, Select2ListCreateChoiceField
from django import forms
from django.conf import settings
from django.contrib import admin
from django.core.cache import cache
from django.db.models import FETCH_PEERS
from django.db.models.fields import BLANK_CHOICE_DASH
from django.forms import NullBooleanField
from django.forms.widgets import HiddenInput

from bpp.admin.helpers import WspolneListyWyboruFormSetMixin
from bpp.admin.helpers.autocomplete_zbiorczo import (
    AutocompleteZbiorczoFormSetMixin,
    ModelSelect2Zbiorczo,
)
from bpp.admin.zglos_publikacje_helpers import KorzystaZNumeruZgloszeniaInlineMixin
from bpp.jezyk_polski import warianty_zapisanego_nazwiska
from bpp.models import (
    Autor,
    Dyscyplina_Naukowa,
    Jednostka,
    Kierunek_Studiow,
    Typ_Odpowiedzialnosci,
    Uczelnia,
)
from bpp.models.abstract.authors import KOMUNIKAT_DUPLIKAT_AUTORA, UNIQUE_AUTOR_TYP
from bpp.util import zaloguj_polkniety_wyjatek

logger = logging.getLogger(__name__)

UPOWAZNIENIE_PBN = "upowaznienie_pbn"


# Proste tabele


class DynamicAdminFilterMixin:
    dynamic_filter_counts_enable = True

    def get_urls(self):
        """
        Dodaje custom URL pattern dla endpointu licznika filtrów.
        """
        from django.urls import re_path

        urls = super().get_urls()

        custom_urls = [
            re_path(
                r"^filter-count/$",
                self.admin_site.admin_view(self.filter_count_view),
                name=f"{self.model._meta.app_label}_{self.model._meta.model_name}_filter_count",
            ),
        ]

        return custom_urls + urls

    def filter_count_view(self, request):
        """
        Zwraca liczbę obiektów dla danego query stringa filtru jako plain text.

        Wynik jest cache'owany na 1 godzinę (3600s) z uwzględnieniem pełnego query stringa
        i użytkownika. Różne kombinacje filtrów mają różne cache keys.

        Wymaga uprawnienia do oglądania listy (jak sama changelista).

        Używane przez HTMX do lazy loadingu liczników w filtrach admin changelist.
        """
        from django.core.exceptions import PermissionDenied
        from django.http import HttpResponse

        # Licznik zdradza liczbę rekordów pasujących do wyszukiwania — wolno
        # go pytać tylko temu, kto może oglądać listę tych rekordów.
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied

        try:
            # Wygeneruj unikalny cache key bazując na modelu i query stringu.
            # Klucz zawiera użytkownika: queryset changelisty zależy od jego
            # uprawnień (np. zawężenie do uczelni), więc wynik policzony dla
            # jednej osoby nie może trafić do innej.
            query_string = request.GET.urlencode()
            query_hash = md5(query_string.encode()).hexdigest()
            model_label = self.model._meta.label
            site_pk = getattr(getattr(request, "site", None), "pk", 0)
            user_pk = getattr(request.user, "pk", None) or 0
            cache_key = f"filter_count_{site_pk}_{user_pk}_{model_label}_{query_hash}"

            # Sprawdź czy wynik jest już w cache
            count = cache.get(cache_key)

            if count is None:
                # Pobierz ChangeList instance z obecnym requestem (zawiera query string z filtrami)
                cl = self.get_changelist_instance(request)

                # Pobierz queryset z zastosowanymi filtrami z query stringa
                # ChangeList automatycznie parsuje query string i aplikuje filtry
                queryset = cl.get_queryset(request)

                # Policz obiekty
                count = queryset.count()

                # Zapisz w cache na 1 godzinę (3600 sekund)
                cache.set(cache_key, count, 3600)

            # Zwróć cyfrę jako HTML dla HTMX innerHTML
            return HttpResponse(f"{count}", content_type="text/html; charset=utf-8")
        except Exception:
            zaloguj_polkniety_wyjatek(
                f"Liczenie obiektów dla licznika filtru HTMX "
                f"(model={self.model._meta.label}, "
                f"query={request.GET.urlencode()})",
                logger=logger,
            )
            # W przypadku błędu zwróć myślnik
            return HttpResponse("-", content_type="text/html; charset=utf-8")


MAKSYMALNA_LICZBA_OBIEKTOW_NA_STRONIE_KASOWANIA = 100
"""Ile obiektów wypisać na stronie potwierdzenia kasowania w adminie.

Trafia do ``ModelAdmin.delete_confirmation_max_display`` (Django >= 6.1).

DLACZEGO w ogóle: strona potwierdzenia kasowania enumeruje KAŻDY obiekt,
który poleci kaskadą. Dla ``Autor``, ``Zrodlo`` czy dowolnego masowego
``delete_selected`` na przefiltrowanej changeliście to dziesiątki tysięcy
``<li>`` z linkiem do zmiany — kilkanaście MB HTML-a, którego przeglądarka
i tak nie jest w stanie sensownie pokazać, a człowiek przeczytać.

DLACZEGO akurat 100:

* to wartość z przykładu w docstringu samego filtra Django
  (``{{ deleted_objects|truncated_unordered_list:100 }}``) — nie wymyślamy
  własnego standardu tam, gdzie upstream ma swój,
* to 2× ``list_per_page`` (50) — cała strona changelisty zaznaczona do
  kasowania nadal wypisuje się co do sztuki,
* powyżej ~100 pozycji lista i tak przestaje być narzędziem weryfikacji,
  a staje się ścianą tekstu.

CZEGO NIE TRACIMY: sekcja „Podsumowanie" (``object_delete_summary.html``)
renderuje PEŁNE liczniki per model (``model_count``) i jest ponad listą.
Obcięcie zabiera więc tylko wyliczankę pojedynczych obiektów — informacja
o SKALI kasowania zostaje nienaruszona. Dodatkowo filtr sam dopisuje na
końcu „…i N innych obiektów".

CZEGO TO NIE ZAŁATWIA (żeby nie było złudzeń): opcja działa WYŁĄCZNIE na
etapie renderowania. ``get_deleted_objects`` nadal zbiera i formatuje
komplet obiektów (``NestedObjects.collect`` + ``format_callback`` z
``reverse()`` per obiekt), więc zapytań do bazy ani szczytowego zużycia
pamięci po stronie Pythona to nie zmniejsza. Zyskiem jest rozmiar
odpowiedzi i to, że przeglądarka nie umiera na renderowaniu listy.
"""


class BaseBppAdminMixin(DynamicAdminFilterMixin):
    """Ta klasa jest potrzebna, (XXXżeby działały sygnały post_commit.XXX)

    Ta klasa KIEDYŚ była potrzebna, obecnie niespecjalnie. Aczkolwiek,
    zostawiam ją z przyczyn historycznych, w ten sposób można łatwo
    wyłowić klasy edycyjne, które grzebią COKOLWIEK w cache.
    """

    # Mój dynks do grappelli
    auto_open_collapsibles = True

    # ograniczenie wielkosci listy
    list_per_page = 50

    # Limit wyliczanki obiektów na stronie potwierdzenia kasowania.
    #
    # Ustawiamy GLOBALNIE (tu, a nie punktowo na paru „ciężkich" adminach),
    # bo eksplozja listy nie bierze się z samego modelu, tylko z jego
    # ogona kaskad — a ten potrafi urosnąć w dowolnym adminie po dodaniu
    # jednego FK w zupełnie innej aplikacji. Limit punktowy z definicji
    # nie chroni tam, gdzie nikt nie przewidział problemu, a nie ma
    # w BPP modelu, dla którego wypisanie >100 obiektów co do sztuki
    # niosłoby wartość (patrz argumentacja przy stałej wyżej).
    #
    # UWAGA: sama ta wartość NIE wystarczy. Aktywna skórka admina to
    # grappelli, a jej ``admin/delete_confirmation.html`` i
    # ``admin/delete_selected_confirmation.html`` renderują listę filtrem
    # ``|unordered_list`` (bez obcinania). Dlatego BPP nadpisuje blok
    # ``content`` obu tych szablonów w ``src/django_bpp/templates/admin/``
    # i woła tam ``|truncated_unordered_list:delete_confirmation_max_display``.
    # Jeżeli kiedyś znika grappelli — te nadpisania można skasować,
    # bo szablony samego Django honorują opcję z automatu.
    delete_confirmation_max_display = MAKSYMALNA_LICZBA_OBIEKTOW_NA_STRONIE_KASOWANIA

    def get_queryset(self, request):
        """Włącz ``FETCH_PEERS`` (Django 6.1) dla querysetów tego admina.

        Changelisty admina to najgęstsze w BPP skupisko N+1: ``list_display``
        i ``__str__`` modeli sięgają po FK, których nikt nie zadeklarował
        w ``list_select_related``, a każde takie dotknięcie to osobny SELECT
        per wiersz. ``FETCH_PEERS`` sprawia, że PIERWSZE leniwe dotknięcie
        relacji (albo pola odroczonego) dociąga ją HURTEM dla całego
        rodzeństwa z tego samego pobrania — N+1 zamienia się w 2 zapytania,
        bez zgadywania z góry, które FK dotknie szablon.

        Zmierzone na kopii bazy produkcyjnej (68 tys. autorów, 491 jednostek,
        produkcyjne reguły ``CACHEOPS``, wariant ``bench_prod``), mediana
        z dwóch niezależnych przebiegów po 25 powtórzeń na cichym hoście —
        para ``ee5e81a35`` → ``ccb9756ff``:

        * changelist jednostek        66 → 17 zapytań, 220 → 128 ms
        * changelist wyd. zwartych   220 → 36 zapytań, 248 → 209 ms
        * changelist wyd. ciągłych   190 → 34 zapytań, 233 → 213 ms
        * changelist autorów          27 → 27 zapytań, 744 → 239 ms

        Wcześniejsza wersja tego docstringu podawała 40/38 zapytań i czasy
        opisane jako rząd wielkości — powyższe są pomiarem. Uwaga na
        changelist autorów: liczba zapytań jest identyczna, a czas spada
        o 68 %, bo dotykane tam relacje są cache'owane przez ``CACHEOPS``
        i koszt to round-tripy do Redisa, niewidoczne dla licznika SQL.
        Sam ten spadek pochodzi zresztą głównie z poprawek filtrów na
        ``dev`` (``5ffc83f50``), nie z ``FETCH_PEERS``.

        WAŻNE, gdy ta gałąź pociągnie ``dev``: PR #738 dokłada na ``dev``
        jawne ``select_related`` dla tych samych relacji i schodzi z nimi
        do 16 (jednostki) i 35 (wyd. zwarte) zapytań, czyli o JEDNO mniej
        niż ``FETCH_PEERS`` — ten musi dorzucić zapytanie hurtowe na każdą
        relację, a JOIN załatwia to bez dodatkowego round-tripu. Po scaleniu
        te trzy pozycje przestaną być argumentem za ``FETCH_PEERS``.
        Zostaje właściwy: to SIATKA BEZPIECZEŃSTWA na relacje, których nikt
        nie zadeklarował — działa bez zgadywania z góry, które FK dotknie
        szablon, i chroni changelisty, do których nikt nie doszedł pomiarem.

        Dlaczego TU, a nie globalnie (podstawienie ``DEFAULT_FETCH_MODE``):
        ``track_peers`` trzyma ``weakref`` do każdej instancji z pobrania,
        więc koszt ponosiłby KAŻDY queryset w aplikacji, a zysk jest
        skoncentrowany w adminie. Samo ``get_queryset`` wystarcza, bo
        ``QuerySet._clone()`` przenosi ``_fetch_mode`` — tryb przeżywa
        filtry, sortowanie i slicing dokładane przez dalsze mixiny
        i przez sam ``ChangeList``.

        Semantyka się NIE zmienia: ``fetch_one`` i ``fetch_many`` idą tą samą
        ścieżką managera (``_base_manager``), więc tryb nie zaczyna nagle
        odfiltrowywać rekordów — istotne przy soft-delete.

        WYMAGA Django >= 6.1 (``QuerySet.fetch_mode``) — dlatego ta zmiana
        celuje w gałąź ``django-6.1``, a nie w ``dev``.
        """
        return super().get_queryset(request).fetch_mode(FETCH_PEERS)

    def save_related(self, request, form, formsets, change):
        """
        Przebuduj cache punktacji PO zapisaniu wszystkich inlines (autorzy/dyscypliny).
        Django wywołuje tę metodę OSTATNIĄ, po zapisaniu głównego obiektu i wszystkich related objects.
        """
        # Najpierw zapisz wszystkie related objects (autorzy, dyscypliny etc.)
        super().save_related(request, form, formsets, change)

        # Przebuduj cache TYLKO dla obiektów które mają punktację/sloty
        from bpp.models.sloty.core import IPunktacjaCacher

        obj = form.instance
        cacher = IPunktacjaCacher(obj)

        # canAdapt() zwraca True dla publikacji, False dla autorów/jednostek/etc.
        if cacher.canAdapt():
            cacher.removeEntries()
            cacher.rebuildEntries()


def get_first_typ_odpowiedzialnosci():
    return Typ_Odpowiedzialnosci.objects.filter(skrot="aut.").first()


def domyslna_afiliacja_nowego_autora():
    """Domyślna wartość „afiliuje” dla nowego wiersza autora.

    Formularz inline nie dysponuje requestem (świadomie — to UI-default
    nowego wiersza), więc czytamy JEDYNĄ uczelnię (single → ona; 0/>1 →
    None → neutralny default True). NIE zgadujemy pierwszej-z-brzegu.
    """
    uczelnia = Uczelnia.objects.get_single_uczelnia_or_none()
    if uczelnia is None:
        return True
    return uczelnia.domyslnie_afiliuje


def generuj_formularz_dla_autorow(  # noqa
    baseModel,
    include_rekord=False,
    include_dyscyplina=True,
):
    class baseModel_AutorForm(forms.ModelForm):
        if include_rekord:
            # Django 6.1: ForwardManyToOneDescriptor.get_queryset() wymaga
            # keyword-only `instance` (dokłada .fetch_mode() z jej stanu), a
            # tutaj jesteśmy w czasie definicji klasy — żadnej instancji nie
            # ma. Sięgamy po `_base_manager` wprost, czyli dokładnie to, co
            # deskryptor robił pod spodem w 5.2. `_base_manager`, NIE
            # `_default_manager` — to pole ma być w stanie dowiązać rekord
            # odfiltrowany przez managera domyślnego (m.in. soft-delete).
            rekord = forms.ModelChoiceField(
                widget=HiddenInput,
                queryset=baseModel.rekord.field.remote_field.model._base_manager.all(),
            )

        # Wybraną pozycję widżety autocomplete czytają jednym zapytaniem na
        # cały formset (``ModelSelect2Zbiorczo``), a jej etykieta
        # (``__str__``) czyta tytuł autora i uczelnię jednostki — stąd
        # JOIN-y w querysetach.
        autor = forms.ModelChoiceField(
            queryset=Autor.objects.select_related("tytul"),
            widget=ModelSelect2Zbiorczo(url="bpp:autor-autocomplete"),
        )

        jednostka = forms.ModelChoiceField(
            queryset=Jednostka.objects.select_related("uczelnia"),
            widget=ModelSelect2Zbiorczo(url="bpp:jednostka-autocomplete"),
        )

        kierunek_studiow = forms.ModelChoiceField(
            label="Kierunek studiów",
            help_text="W przypadku autorów-studentów, możesz wpisać tu kierunek studiów, na jakim się znajdują. "
            "Pole opcjonalne. ",
            queryset=Kierunek_Studiow.objects.all(),
            required=False,
        )

        if include_dyscyplina:
            dyscyplina_naukowa = forms.ModelChoiceField(
                queryset=Dyscyplina_Naukowa.objects.all(),
                widget=ModelSelect2Zbiorczo(
                    forward=["autor", "rok"],
                    url="bpp:dyscyplina-naukowa-przypisanie-autocomplete",
                ),
                required=False,
            )

        zapisany_jako = Select2ListChoiceField(
            widget=autocomplete.Select2(
                url="bpp:zapisany-jako-autocomplete", forward=["autor"]
            ),
        )

        typ_odpowiedzialnosci = forms.ModelChoiceField(
            queryset=Typ_Odpowiedzialnosci.objects.all(),
            initial=get_first_typ_odpowiedzialnosci,
        )

        oswiadczenie_ken = forms.NullBooleanField(
            label="Oświadczenie KEN",
            help_text="Oświadczenie Komisji Ewaluacji Nauki (Uniwersytet Medyczny w Lublinie). "
            "Wyklucza Upoważnienie PBN. ",
        )

        def __init__(self, *args, domyslnie_afiliuje=None, **kwargs):  # noqa
            super().__init__(*args, **kwargs)

            # Inicjalna wartość pola 'afiliuje'. Formset autorów liczy ją raz
            # i podaje każdemu wierszowi; formularz użyty samodzielnie liczy
            # ją sam.
            if domyslnie_afiliuje is None:
                domyslnie_afiliuje = domyslna_afiliacja_nowego_autora()
            self.fields["afiliuje"].initial = domyslnie_afiliuje

            # Nowy rekord
            instance = kwargs.get("instance")
            data = kwargs.get("data")
            if not data and not instance:
                if kwargs.get("initial"):
                    self.initial = kwargs.get("initial")
                    autor = self.initial.get("autor")
                else:
                    try:
                        autor = int(args[0]["autor"][0])
                    except (TypeError, ValueError, IndexError):
                        autor = None

                if autor is not None:
                    if isinstance(autor, int):
                        try:
                            autor = Autor.objects.get(pk=int(autor))
                        except Autor.DoesNotExist:

                            class autor:
                                imiona = "TakiAutor"
                                nazwisko = "NieIstnieje"
                                poprzednie_nazwiska = ""

                    warianty = warianty_zapisanego_nazwiska(
                        autor.imiona, autor.nazwisko, autor.poprzednie_nazwiska
                    )
                    warianty = list(warianty)

                    if self.initial.get("zapisany_jako", "") not in warianty:
                        warianty.append(self.initial.get("zapisany_jako"))

                    self.fields["zapisany_jako"] = Select2ListCreateChoiceField(
                        choice_list=list(warianty),
                        initial=self.initial.get("zapisany_jako"),
                        widget=autocomplete.Select2(
                            url="bpp:zapisany-jako-autocomplete", forward=["autor"]
                        ),
                    )

                return

            initial = None

            if instance:
                autor = instance.autor
                initial = instance.zapisany_jako

            if data:
                # "Nowe" dane z formularza przyszły
                zapisany_jako = data.get(kwargs["prefix"] + "-zapisany_jako")
                if not zapisany_jako:
                    return

                try:
                    autor = Autor.objects.get(pk=int(data[kwargs["prefix"] + "-autor"]))
                except Autor.DoesNotExist:

                    class autor:
                        imiona = "TakiAutor"
                        nazwisko = "NieIstnieje"
                        poprzednie_nazwiska = ""

            warianty = warianty_zapisanego_nazwiska(
                autor.imiona, autor.nazwisko, autor.poprzednie_nazwiska
            )
            warianty = list(warianty)

            if initial not in warianty and instance is not None:
                warianty.append(instance.zapisany_jako)

            self.initial["zapisany_jako"] = initial

            self.fields["zapisany_jako"] = Select2ListCreateChoiceField(
                choice_list=list(warianty),
                initial=initial,
                widget=autocomplete.Select2(
                    url="bpp:zapisany-jako-autocomplete", forward=["autor"]
                ),
            )

            include_oswiadczenie_ken = getattr(
                settings, "BPP_POKAZUJ_OSWIADCZENIE_KEN", False
            )
            if not include_oswiadczenie_ken:
                self.fields["oswiadczenie_ken"] = NullBooleanField(widget=HiddenInput())

        class Media:
            js = ["/static/bpp/js/autorform_dependant.js"]

        class Meta:
            DATA_OSWIADCZENIA = "data_oswiadczenia"

            fields = [
                "autor",
                "jednostka",
                "kierunek_studiow",
                "typ_odpowiedzialnosci",
                "zapisany_jako",
                "afiliuje",
                "zatrudniony",
                UPOWAZNIENIE_PBN,
                "oswiadczenie_ken",
                "procent",
                "profil_orcid",
                DATA_OSWIADCZENIA,
                "kolejnosc",
            ]

            if include_dyscyplina:
                data_oswiadczenia_idx = fields.index(DATA_OSWIADCZENIA)
                fields = (
                    fields[:data_oswiadczenia_idx]
                    + [
                        "dyscyplina_naukowa",
                        "przypieta",
                    ]
                    + fields[data_oswiadczenia_idx:]
                )

            if include_rekord:
                fields = [
                    "rekord",
                ] + fields

            model = baseModel
            widgets = {"kolejnosc": HiddenInput, "rekord": HiddenInput}

    return baseModel_AutorForm


KOMUNIKAT_POWTORZONA_KOLEJNOSC = (
    "Dwóch autorów ma tę samą pozycję na liście. Przeładuj stronę i ustaw "
    "kolejność autorów ponownie, przeciągając wiersze."
)


def sprawdz_powtorzona_kolejnosc(formset):
    """Rzuca ``ValidationError``, gdy dwa wiersze inline'a autorów dostałyby
    tę samą pozycję (``kolejnosc``).

    Unikalności (rekord, kolejnosc) pilnuje w bazie odroczone ograniczenie
    (migracja 0132), którego Django nie zna -- bez tego sprawdzenia powtórzona
    pozycja kończy się IntegrityError na COMMIT. Sprawdzamy wartości DOCELOWE
    ze wszystkich wierszy naraz, a nie każdy wiersz osobno względem bazy, żeby
    zamiana dwóch wierszy miejscami przechodziła.
    """
    zajete = set()
    for form in formset.forms:
        if not form.is_valid() or form in formset.deleted_forms:
            continue
        kolejnosc = form.cleaned_data.get("kolejnosc")
        if kolejnosc is None:
            continue
        if kolejnosc in zajete:
            raise forms.ValidationError(KOMUNIKAT_POWTORZONA_KOLEJNOSC)
        zajete.add(kolejnosc)

    if not zajete or formset.instance.pk is None:
        return

    # Formularz pokazuje tylko pierwszych autorów (get_queryset formsetu tnie
    # listę); pozostali są w bazie i też zajmują swoje pozycje.
    w_formularzu = [form.instance.pk for form in formset.forms if form.instance.pk]
    if (
        formset.model.objects.filter(**{formset.fk.name: formset.instance})
        .exclude(pk__in=w_formularzu)
        .filter(kolejnosc__in=zajete)
        .exists()
    ):
        raise forms.ValidationError(KOMUNIKAT_POWTORZONA_KOLEJNOSC)


MAKSYMALNA_ILOSC_AUTOROW_W_FORMULARZU = 25


class BazowyFormsetAutorow(
    AutocompleteZbiorczoFormSetMixin,
    WspolneListyWyboruFormSetMixin,
    forms.BaseInlineFormSet,
):
    """Część formsetu autorów publikacji odpowiedzialna za wydajność."""

    # Typ odpowiedzialności i kierunek studiów: ta sama lista w każdym
    # wierszu — przy 25 autorach ~75 zapytań o te same słowniki.
    pola_ze_wspolna_lista = ("typ_odpowiedzialnosci", "kierunek_studiow")

    # Wybrany autor, jednostka i dyscyplina: jedno zapytanie na pole
    # zamiast jednego na wiersz.
    pola_autocomplete_zbiorczo = ("autor", "jednostka", "dyscyplina_naukowa")

    def get_queryset(self):
        # Formset woła ``get_queryset()`` wielokrotnie (przy liczeniu
        # formularzy i budowie KAŻDEGO z nich). Nowy wycinek przy każdym
        # wywołaniu to nowe zapytanie — przy 25 autorach było ich ~140
        # i ~2300 utworzonych obiektów na jedno otwarcie formularza.
        # Wycinek liczymy więc raz na formset (jak ``LimitingFormset``).
        # ``select_related``: formularz czyta ``instance.autor`` (warianty
        # „zapisany jako”), a nagłówek wiersza (``__str__``) autora z tytułem
        # i skrót jednostki — bez JOIN-ów to odczyty w każdym wierszu.
        if not hasattr(self, "_queryset_ograniczony"):
            qs = super().get_queryset().select_related("autor__tytul", "jednostka")
            self._queryset_ograniczony = qs[:MAKSYMALNA_ILOSC_AUTOROW_W_FORMULARZU]
        return self._queryset_ograniczony

    def get_form_kwargs(self, index):
        # Jedno ustalenie uczelni na formset zamiast jednego na wiersz.
        kwargs = super().get_form_kwargs(index)
        if not hasattr(self, "_domyslnie_afiliuje"):
            self._domyslnie_afiliuje = domyslna_afiliacja_nowego_autora()
        kwargs.setdefault("domyslnie_afiliuje", self._domyslnie_afiliuje)
        return kwargs


def generuj_inline_dla_autorow(baseModel, include_dyscyplina=True):
    class baseModel_AutorFormset(BazowyFormsetAutorow):
        def clean(self):
            # ``BaseModelFormSet.clean()`` to jedyne miejsce, z którego Django
            # woła ``validate_unique()`` -- sprawdzenie unikalności MIĘDZY
            # wierszami tego samego POST-a. Bez ``super()`` dwa nowe wiersze
            # z tym samym autorem i typem odpowiedzialności przechodziły
            # walidację, a drugi INSERT kończył się IntegrityError (500).
            super().clean()
            sprawdz_powtorzona_kolejnosc(self)

            # get forms that actually have valid data
            percent = Decimal("0.00")
            for form in self.forms:
                try:
                    if form.cleaned_data:
                        percent += form.cleaned_data.get(
                            "procent", Decimal("0.00")
                        ) or Decimal("0.00")
                except AttributeError:
                    # annoyingly, if a subform is invalid Django explicity raises
                    # an AttributeError for cleaned_data
                    pass
            if percent > Decimal("100.00"):
                raise forms.ValidationError(
                    "Liczba podanych procent odpowiedzialności przekracza 100.0"
                )

        def get_unique_error_message(self, unique_check):
            if frozenset(unique_check) | {self.fk.name} == UNIQUE_AUTOR_TYP:
                return KOMUNIKAT_DUPLIKAT_AUTORA
            return super().get_unique_error_message(unique_check)

    baseClass = admin.StackedInline
    extraRows = 0

    from django.conf import settings

    if getattr(settings, "INLINE_DLA_AUTOROW", "stacked") == "tabular":
        baseClass = admin.TabularInline
        extraRows = 1

    class baseModel_AutorInline(
        KorzystaZNumeruZgloszeniaInlineMixin,
        baseClass,
    ):
        model = baseModel
        extra = extraRows
        form = generuj_formularz_dla_autorow(
            baseModel,
            include_rekord=False,
            include_dyscyplina=include_dyscyplina,
        )
        formset = baseModel_AutorFormset
        sortable_field_name = "kolejnosc"
        sortable_excludes = [
            "typ_odpowiedzialnosci",
            "zapisany_jako",
            "afiliuje",
        ]

        # Maksymalna ilosć autorów edytowanych w ramach formularza. Pozostałych
        # autorów nalezy edytować przez opcję "Edycja autorów"
        max_num = MAKSYMALNA_ILOSC_AUTOROW_W_FORMULARZU
        verbose_name_plural = (
            f"Powiązania autorów z rekordem - jeżeli potrzebujesz więcej, jak {max_num}, "
            f"edytuj je przy pomocy przycisku 'Autorzy' na górze formularza"
        )

    return baseModel_AutorInline


#
# Kolumny ze skrótami
#


class KolumnyZeSkrotamiMixin:
    def charakter_formalny__skrot(self, obj):
        return obj.charakter_formalny.skrot

    charakter_formalny__skrot.short_description = "Char. form."
    charakter_formalny__skrot.admin_order_field = "charakter_formalny__skrot"

    def typ_kbn__skrot(self, obj):
        return obj.typ_kbn.skrot

    typ_kbn__skrot.short_description = "typ MNiSW"
    typ_kbn__skrot.admin_order_field = "typ_kbn__skrot"


class RestrictDeletionToAdministracjaGroupMixin:
    def get_action_choices(self, request, default_choices=BLANK_CHOICE_DASH):
        if "administracja" in [x.name for x in request.user.cached_groups]:
            return admin.ModelAdmin.get_action_choices(self, request, default_choices)
        return []

    def has_delete_permission(self, request, obj=None):
        if "administracja" in [x.name for x in request.user.cached_groups]:
            return admin.ModelAdmin.has_delete_permission(self, request, obj=obj)
        return False


class RestrictDeletionToAdministracjaGroupAdmin(
    RestrictDeletionToAdministracjaGroupMixin, admin.ModelAdmin
):
    pass


class PreventDeletionMixin:
    def has_delete_permission(self, request, obj=None):
        return False

    def get_action_choices(self, request, default_choices=BLANK_CHOICE_DASH):
        return []


class PreventDeletionAdmin(PreventDeletionMixin, admin.ModelAdmin):
    pass
