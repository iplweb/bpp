from dal import autocomplete
from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from bpp.const import GR_WPROWADZANIE_DANYCH, TO_AUTOR, TO_REDAKTOR
from bpp.models import (
    Autor,
    Charakter_Formalny,
    Dyscyplina_Naukowa,
    Jednostka,
    Jezyk,
    Rodzaj_Prawa_Patentowego,
    Typ_KBN,
    Wydawca,
    Wydawnictwo_Zwarte,
    Zrodlo,
)
from pbn_api.models import Publication as PBNPublication

from .models import DEFAULT_STALL_TIMEOUT, ImportSession
from .providers import (
    get_all_providers,
    get_available_providers,
    get_providers_metadata,
)

User = get_user_model()


def _importer_users_queryset():
    """Użytkownicy z uprawnieniami do importera:
    superuserzy + członkowie grupy GR_WPROWADZANIE_DANYCH."""
    return User.objects.filter(
        Q(is_superuser=True) | Q(groups__name=GR_WPROWADZANIE_DANYCH)
    ).distinct()


MAX_DLUGOSC_TEKSTU = 500_000


class FetchForm(forms.Form):
    """Formularz pobierania danych od dostawcy."""

    provider = forms.ChoiceField(
        label=gettext_lazy("Źródło danych"),
        choices=[],
        widget=forms.RadioSelect,
    )
    identifier = forms.CharField(
        label=gettext_lazy("Identyfikator"),
        max_length=255,
        required=False,
    )
    text_input = forms.CharField(
        label=gettext_lazy("Dane publikacji"),
        widget=forms.Textarea(attrs={"rows": 12, "cols": 80}),
        required=False,
        # Wklejany BibTeX (także wiele rekordów naraz) — limit chroni parser
        # i wyrażenia regularne przed tekstem rzędu megabajtów.
        max_length=MAX_DLUGOSC_TEKSTU,
    )
    plik = forms.FileField(
        label=gettext_lazy("Plik PDF"),
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".pdf,application/pdf"}),
    )
    # Przenosi ``?zgloszenie=<pk>`` z linku „Użyj importera" przez rundę
    # GET → render → POST: sesję importu tworzy dopiero ``FetchView.post``,
    # więc parametr GET nieprzeniesiony ukrytym polem ginie bezpowrotnie.
    # Walidacja (istnienie, soft-delete) jest po stronie widoku — tu
    # sprawdzamy wyłącznie, czy to liczba; wartość niepoprawna nie może
    # blokować importu, więc widok ignoruje ją po cichu.
    # Zakres = zakres AutoField-a (DEFAULT_AUTO_FIELD = AutoField, int4):
    # bez tego liczba spoza zakresu poszłaby do zapytania jako pk i mogłaby
    # wywrócić request zamiast po cichu nie znaleźć zgłoszenia.
    zgloszenie = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=2147483647,
        widget=forms.HiddenInput,
    )
    # Filtry listy zgłoszeń, z której operator kliknął „Użyj importera" —
    # po imporcie przycisk „Wróć do zgłoszeń" wraca do tej samej listy
    # (FD#482). Bez ``max_length``: to pole nie może zablokować importu,
    # za długą wartość odrzuca ``normalizuj_filtry_listy_zgloszen``.
    zgloszenia_filtry = forms.CharField(
        required=False,
        strip=False,
        widget=forms.HiddenInput,
    )

    def __init__(self, *args, **kwargs):
        last_provider = kwargs.pop("last_provider", None)
        super().__init__(*args, **kwargs)
        providers = get_available_providers()
        self.providers_metadata = get_providers_metadata()
        self.fields["provider"].choices = [
            (p, self.providers_metadata.get(p, {}).get("choice_label", p))
            for p in providers
        ]
        if last_provider and last_provider in providers:
            self.fields["provider"].initial = last_provider
        elif providers:
            self.fields["provider"].initial = providers[0]

    def clean(self):
        cleaned = super().clean()

        # Śmieć w ukrytym polu (ręcznie podrasowany URL, stary link) nie może
        # zablokować importu — kasujemy błąd i traktujemy jak brak wiązania.
        # Właściwą walidację (istnienie, soft-delete) robi FetchView.post.
        if "zgloszenie" in self.errors:
            del self.errors["zgloszenie"]
            cleaned["zgloszenie"] = None

        provider_name = cleaned.get("provider")
        if not provider_name:
            return cleaned

        meta = self.providers_metadata.get(provider_name, {})
        mode = meta.get("input_mode", "identifier")

        if mode == "text":
            if not cleaned.get("text_input", "").strip():
                self.add_error(
                    "text_input",
                    _("To pole jest wymagane."),
                )
        elif mode == "file":
            self._waliduj_plik(cleaned.get("plik"))
        else:
            if not cleaned.get("identifier", "").strip():
                self.add_error(
                    "identifier",
                    _("To pole jest wymagane."),
                )

        return cleaned

    def _waliduj_plik(self, plik):
        from import_common.grobid import wyglada_na_pdf

        from .pdf_storage import MAX_ROZMIAR_PDF

        if not plik:
            self.add_error("plik", _("Wybierz plik PDF."))
            return
        if plik.size > MAX_ROZMIAR_PDF:
            self.add_error(
                "plik",
                _("Plik jest za duży (maks. %(mb)s MB).")
                % {"mb": MAX_ROZMIAR_PDF // (1024 * 1024)},
            )
            return
        poczatek = plik.read(1024)
        plik.seek(0)
        if not wyglada_na_pdf(poczatek):
            self.add_error(
                "plik",
                _("Plik „%(nazwa)s” nie jest plikiem PDF.") % {"nazwa": plik.name},
            )


class WieleDoiForm(forms.Form):
    """Lista numerów DOI do zaimportowania jednym zleceniem (FD#483)."""

    lista_doi = forms.CharField(
        label=gettext_lazy("Lista numerów DOI"),
        # 50 DOI to kilka KB; limit chroni przed zapisem megabajtów
        # w ``raw_input`` zlecenia.
        max_length=100_000,
        widget=forms.Textarea(
            attrs={
                "rows": 12,
                "cols": 80,
                "placeholder": "10.1234/abcd.2025.17\nhttps://doi.org/10.5678/xyz",
            }
        ),
    )

    def clean_lista_doi(self):
        from .wiele_doi import limit_doi, parsuj_liste_doi

        lista = parsuj_liste_doi(self.cleaned_data["lista_doi"])
        if not lista.doi:
            raise forms.ValidationError(
                _(
                    "Nie rozpoznano żadnego numeru DOI. Wklej numery w postaci "
                    "10.1234/abcd albo adresy https://doi.org/10.1234/abcd — "
                    "po jednym w linii."
                )
            )
        limit = limit_doi()
        if len(lista.doi) > limit:
            raise forms.ValidationError(
                _(
                    "Lista zawiera %(liczba)s różnych numerów DOI, a jedno "
                    "zlecenie może ich mieć najwyżej %(limit)s. Podziel listę na "
                    "mniejsze części i wyślij je osobno."
                )
                % {"liczba": len(lista.doi), "limit": limit}
            )
        self.lista = lista
        return self.cleaned_data["lista_doi"]


class VerifyForm(forms.Form):
    """Formularz weryfikacji typu publikacji.

    Trój-drożny wybór ``rodzaj_rekordu`` (ciągłe/zwarte/patent) zastępuje dawny
    boolean ``jest_wydawnictwem_zwartym`` w UI — widok wylicza boolean z radia
    (back-compat downstream). Dla patentu (``bpp.Patent``) pola
    ``charakter_formalny``/``typ_kbn``/``jezyk`` są bezsensowne (model je
    hardkoduje / nie ma ``typ_kbn``), więc są warunkowo wymagane tylko dla
    ciągłego/zwartego (``clean()``); zamiast nich pokazujemy pola patentowe.
    """

    RODZAJ_CHOICES = [
        (
            ImportSession.RodzajRekordu.CIAGLE,
            gettext_lazy("Wydawnictwo ciągłe (artykuł)"),
        ),
        (
            ImportSession.RodzajRekordu.ZWARTE,
            gettext_lazy("Wydawnictwo zwarte (książka/rozdział)"),
        ),
        (ImportSession.RodzajRekordu.PATENT, gettext_lazy("Patent")),
    ]

    rodzaj_rekordu = forms.ChoiceField(
        label=gettext_lazy("Rodzaj rekordu"),
        choices=RODZAJ_CHOICES,
        widget=forms.RadioSelect,
        required=True,
    )

    # Wyklucz D/H/PAT (praca doktorska/habilitacyjna/patent): mają własne
    # modele (Praca_Doktorska/Praca_Habilitacyjna/Patent) niedziedziczące po
    # Wydawnictwo_Ciagle/Zwarte, a fixture ma je ``ukryty=False`` — bez tego
    # wykluczenia operator mógł wybrać "Patent" tutaj i dostać zmieszany,
    # utknięty rekord (importer tworzy przez .objects.create(), więc
    # ZapobiegajNiewlasciwymCharakterom.clean_fields() — wołane tylko z
    # full_clean() — nigdy się nie odpala). Patenty mają teraz własną
    # ścieżkę (ImportSession.rodzaj_rekordu == PATENT → _create_patent).
    #
    # ``required=False`` na charakter/typ/jezyk — wymagalność egzekwuje
    # ``clean()`` warunkowo (wymagane tylko gdy rodzaj != PATENT).
    charakter_formalny = forms.ModelChoiceField(
        queryset=Charakter_Formalny.objects.filter(ukryty=False).exclude(
            skrot__in=["D", "H", "PAT"]
        ),
        label=gettext_lazy("Charakter formalny"),
        required=False,
    )
    typ_kbn = forms.ModelChoiceField(
        queryset=Typ_KBN.objects.filter(ukryty=False),
        label=gettext_lazy("Typ MNiSW"),
        required=False,
    )
    jezyk = forms.ModelChoiceField(
        queryset=Jezyk.objects.filter(widoczny=True),
        label=gettext_lazy("Język"),
        required=False,
    )
    rok = forms.IntegerField(
        label=gettext_lazy("Rok publikacji"),
        required=True,
        min_value=1900,
        max_value=2100,
        help_text=gettext_lazy(
            "Uzupełniony automatycznie ze źródła — popraw, jeśli błędny "
            "lub brakuje (np. rekordy CrossRef bez roku wydania)."
        ),
    )

    # --- Pola patentowe (widoczne/istotne tylko gdy rodzaj_rekordu == PATENT).
    # Wszystkie required=False — model Patent dopuszcza null poza tytułem/rokiem.
    # rodzaj_prawa jako zwykły <select> (słownik jest mały); wydzial przez
    # ajax select2 (Jednostka to lista setek/tysięcy — goły <select> zalewałby
    # HTML każdego kroku Verify i pokazywałby jednostki ukryte).
    numer_zgloszenia = forms.CharField(
        label=gettext_lazy("Numer zgłoszenia"),
        max_length=255,
        required=False,
    )
    data_zgloszenia = forms.DateField(
        label=gettext_lazy("Data zgłoszenia"),
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    numer_prawa_wylacznego = forms.CharField(
        label=gettext_lazy("Numer prawa wyłącznego"),
        max_length=255,
        required=False,
    )
    data_decyzji = forms.DateField(
        label=gettext_lazy("Data decyzji"),
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    rodzaj_prawa = forms.ModelChoiceField(
        queryset=Rodzaj_Prawa_Patentowego.objects.all(),
        label=gettext_lazy("Rodzaj prawa"),
        required=False,
    )
    uprawniony = forms.CharField(
        label=gettext_lazy("Uprawniony"),
        max_length=512,
        required=False,
        help_text=gettext_lazy(
            "Podmiot uprawniony z patentu (zapisywany w informacjach)."
        ),
    )
    wdrozenie = forms.NullBooleanField(
        label=gettext_lazy("Wdrożenie"),
        required=False,
        widget=forms.NullBooleanSelect,
    )
    wydzial = forms.ModelChoiceField(
        queryset=Jednostka.objects.all(),
        label=gettext_lazy("Wydział / jednostka"),
        required=False,
        widget=autocomplete.ModelSelect2(
            url="bpp:jednostka-autocomplete",
            attrs={"data-placeholder": gettext_lazy("Szukaj jednostki…")},
        ),
    )

    def __init__(self, *args, ukryty_jezyk=None, **kwargs):
        """``ukryty_jezyk`` — ukryty język wskazany przez źródło: dopuszczamy
        go na liście, a utworzenie rekordu go pokazuje (FD#513)."""
        super().__init__(*args, **kwargs)
        if ukryty_jezyk is not None:
            self.fields["jezyk"].queryset = Jezyk.objects.filter(
                Q(widoczny=True) | Q(pk=ukryty_jezyk.pk)
            )

    def clean(self):
        cleaned = super().clean()
        rodzaj = cleaned.get("rodzaj_rekordu")
        # Dla ciągłego/zwartego charakter/typ/jezyk są wymagane (jak dawniej);
        # dla patentu nie — Patent je hardkoduje / nie ma typ_kbn.
        if rodzaj and rodzaj != ImportSession.RodzajRekordu.PATENT:
            for pole in ("charakter_formalny", "typ_kbn", "jezyk"):
                if not cleaned.get(pole):
                    self.add_error(pole, _("To pole jest wymagane."))
        return cleaned


class SourceForm(forms.Form):
    """Formularz dopasowania źródła."""

    zrodlo = forms.ModelChoiceField(
        queryset=Zrodlo.objects.all(),
        label=gettext_lazy("Źródło (czasopismo)"),
        required=False,
        help_text=gettext_lazy("Wybierz istniejące źródło lub pozostaw puste"),
        widget=autocomplete.ModelSelect2(
            url="bpp:admin-zrodlo-autocomplete",
        ),
    )
    wydawca = forms.ModelChoiceField(
        queryset=Wydawca.objects.all(),
        label=gettext_lazy("Wydawca"),
        required=False,
        widget=autocomplete.ModelSelect2(
            url="bpp:wydawca-autocomplete",
        ),
    )
    wydawca_opis = forms.CharField(
        label=gettext_lazy("Wydawca - szczegóły"),
        max_length=256,
        required=False,
    )
    wydawnictwo_nadrzedne = forms.ModelChoiceField(
        queryset=Wydawnictwo_Zwarte.objects.all(),
        label=gettext_lazy("Wydawnictwo nadrzędne"),
        required=False,
    )
    wydawnictwo_nadrzedne_w_pbn = forms.ModelChoiceField(
        queryset=PBNPublication.objects.all(),
        label=gettext_lazy("Wydawnictwo nadrzędne w PBN"),
        required=False,
    )


class PunktacjaForm(forms.Form):
    """Formularz kroku punktacji — jedno pole, edytowalne."""

    punkty_kbn = forms.DecimalField(
        label=gettext_lazy("Punkty MNiSW"),
        required=False,
        min_value=0,
    )


class AuthorMatchForm(forms.Form):
    """Formularz dopasowania pojedynczego autora."""

    autor = forms.ModelChoiceField(
        queryset=Autor.objects.all(),
        label=gettext_lazy("Autor w BPP"),
        required=False,
    )
    jednostka = forms.ModelChoiceField(
        queryset=Jednostka.objects.all(),
        label=gettext_lazy("Jednostka"),
        required=False,
    )
    dyscyplina = forms.ModelChoiceField(
        queryset=Dyscyplina_Naukowa.objects.all(),
        label=gettext_lazy("Dyscyplina"),
        required=False,
    )
    zapisany_jako = forms.CharField(
        label=gettext_lazy("Zapisany jako"),
        max_length=512,
        required=False,
    )
    typ = forms.TypedChoiceField(
        label=gettext_lazy("Typ autora"),
        choices=[
            (TO_AUTOR, gettext_lazy("autor")),
            (TO_REDAKTOR, gettext_lazy("redaktor")),
        ],
        coerce=int,
        empty_value=None,
        required=False,
    )


# Pseudo-status filtra listy sesji (FD#615): sesja w stanie „w locie”
# (pobieranie / tworzenie rekordu), w której od dłuższego czasu nic się nie
# zmieniło — ten sam warunek, co watchdog ``ImportSession.is_stalled()``.
STATUS_UTKNIETE = "utkniete"

ETAP_BLEDU_CHOICES = [
    ("", "---------"),
    ("fetch", gettext_lazy("Pobieranie danych")),
    ("create", gettext_lazy("Tworzenie rekordu")),
]

REKORD_WYNIKOWY_CHOICES = [
    ("", "---------"),
    ("jest", gettext_lazy("Z rekordem")),
    ("brak", gettext_lazy("Bez rekordu")),
]


def _status_choices():
    timeout = getattr(settings, "IMPORTER_STALL_TIMEOUT", DEFAULT_STALL_TIMEOUT)
    minuty = max(1, round(timeout / 60))
    return list(ImportSession.Status.choices) + [
        (
            STATUS_UTKNIETE,
            _("Utknięte (pobieranie lub tworzenie bez postępu > %(minuty)s min)")
            % {"minuty": minuty},
        )
    ]


class SessionFilterForm(forms.Form):
    """Formularz filtrowania listy sesji importu."""

    status = forms.MultipleChoiceField(
        label=gettext_lazy("Status"),
        required=False,
        choices=[],
        widget=forms.SelectMultiple(
            attrs={
                "class": "importer-multi-select2",
                "data-placeholder": gettext_lazy("wszystkie (bez anulowanych)"),
            }
        ),
    )
    etap_bledu = forms.ChoiceField(
        label=gettext_lazy("Etap błędu"),
        required=False,
        choices=ETAP_BLEDU_CHOICES,
    )
    rekord = forms.ChoiceField(
        label=gettext_lazy("Rekord wynikowy"),
        required=False,
        choices=REKORD_WYNIKOWY_CHOICES,
    )
    # Numer paczki z „Importu wielu prac” / „Importu wielu DOI” (FD#483).
    # Zakres jak AutoField (int4) — liczba spoza zakresu nie może wywrócić
    # zapytania. Pole tekstowe, żeby przycisk „Reset” je czyścił.
    paczka = forms.IntegerField(
        label=gettext_lazy("Nr paczki"),
        required=False,
        min_value=1,
        max_value=2147483647,
        widget=forms.TextInput(attrs={"size": 6, "inputmode": "numeric"}),
    )

    date_from = forms.DateField(
        label=gettext_lazy("Data od"),
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    date_to = forms.DateField(
        label=gettext_lazy("Data do"),
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    title = forms.CharField(
        label=gettext_lazy("Tytuł"),
        required=False,
        max_length=500,
    )
    doi = forms.CharField(
        label="DOI",
        required=False,
        max_length=500,
    )
    provider_name = forms.ChoiceField(
        label=gettext_lazy("Źródło"),
        required=False,
        choices=[],
    )
    created_by = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label=gettext_lazy("Utworzył"),
        required=False,
        widget=forms.Select(
            attrs={
                "class": "importer-user-select2",
            }
        ),
    )
    modified_by = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label=gettext_lazy("Zmodyfikował"),
        required=False,
        widget=forms.Select(
            attrs={
                "class": "importer-user-select2",
            }
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = _status_choices()
        users_qs = _importer_users_queryset()
        self.fields["created_by"].queryset = users_qs
        self.fields["modified_by"].queryset = users_qs

        providers = get_all_providers()
        self.fields["provider_name"].choices = [
            ("", "---------"),
        ] + [(p, _(p)) for p in providers]
