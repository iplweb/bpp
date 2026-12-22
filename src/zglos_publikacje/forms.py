import re

from crispy_forms.helper import FormHelper
from crispy_forms_foundation.layout import Fieldset, Layout
from dal import autocomplete, forward
from dal_select2_queryset_sequence.widgets import (
    QuerySetSequenceSelect2,
)
from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.forms import inlineformset_factory
from django.forms.widgets import HiddenInput
from django.urls import reverse_lazy
from django.utils.text import format_lazy
from django.utils.translation import gettext, gettext_lazy
from django_altcha import AltchaField

from bpp.models import Autor, Dyscyplina_Naukowa, Jednostka, Uczelnia
from bpp.util.typowe_dyscypliny import (
    MIEJSCE_ZGLOSZENIE,
    dopisywanie_dyscyplin_dozwolone,
)
from zglos_publikacje.identyfikatory import normalizuj_identyfikator
from zglos_publikacje.limity import (
    KOMUNIKAT_BRAK_MIEJSCA,
    KOMUNIKAT_LIMIT_PLIKOW,
    KOMUNIKAT_LIMIT_ZGLOSZEN,
)
from zglos_publikacje.models import (
    Zgloszenie_Publikacji,
    Zgloszenie_Publikacji_Autor,
)
from zglos_publikacje.validators import (
    MAX_LICZBA_PLIKOW,
    max_laczny_rozmiar_plikow,
    validate_file_extension_pdf,
    validate_file_size,
    validate_laczny_rozmiar,
)


class MultipleFileInput(forms.FileInput):
    """Widget umożliwiający upload wielu plików."""

    allow_multiple_selected = True

    def __init__(self, attrs=None):
        default_attrs = {"accept": ".pdf"}
        if attrs:
            default_attrs.update(attrs)
        super().__init__(attrs=default_attrs)


class TolerantQuerySetSequenceSelect2(QuerySetSequenceSelect2):
    """QSS widget odporny na zniekształcone wartości w `selected_choices`.

    Bazowy `dal_queryset_sequence.widgets.QuerySetSequenceSelectMixin
    .filter_choices_to_render` rozpakowuje
    `ctype_pk, model_pk = choice.split('-', 1)` bez wcześniejszego
    sprawdzenia formatu. Jeśli POST przyniesie wartość bez `-`
    (np. user wpisał coś w autocomplete i nie wybrał z dropdowna),
    rozpakowanie wybucha `ValueError` i cały render template-u
    crashuje z HTTP 500.

    Pre-filtrujemy `selected_choices` do wartości w formacie
    `<ctype_pk>-<pk>` przed delegacją do super().
    """

    def filter_choices_to_render(self, selected_choices):
        valid = [c for c in selected_choices if c and "-" in str(c)]
        super().filter_choices_to_render(valid)


class MultipleFileField(forms.FileField):
    """FileField obsługujący listę plików z MultipleFileInput.

    Bez tej klasy zwykły `forms.FileField` przy pojedynczym pliku
    otrzymanym z widgeta multi-select dostaje `[UploadedFile]` i
    próbuje `.name` na liście → `ValidationError('invalid')` z
    komunikatem „No file was submitted. Check the encoding type...".
    """

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        # Limit liczby liczony na znormalizowanej liście; kształt zwrotki
        # NIE zmienia się (nie-lista → pojedyncza wartość) — _process_files
        # fallback w views.py na tym polega. Normalizacja tylko dla licznika.
        znormalizowane = (
            data if isinstance(data, (list, tuple)) else [data] if data else []
        )
        if len(znormalizowane) > MAX_LICZBA_PLIKOW:
            raise ValidationError(
                gettext("Można załączyć maksymalnie %(liczba)s plików.")
                % {"liczba": MAX_LICZBA_PLIKOW}
            )
        validate_laczny_rozmiar(znormalizowane)
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_file_clean(d, initial) for d in data]
        return single_file_clean(data, initial)


# Mapowanie wartości formularza na enum Rodzaje
RODZAJ_FORM_TO_MODEL = {
    "ARTYKUL": Zgloszenie_Publikacji.Rodzaje.ARTYKUL,
    "MONOGRAFIA": Zgloszenie_Publikacji.Rodzaje.MONOGRAFIA,
    "ROZDZIAL": Zgloszenie_Publikacji.Rodzaje.ROZDZIAL_W_MONOGRAFII,
    "POZOSTALE": Zgloszenie_Publikacji.Rodzaje.INNE,
}

FORMA_DOSTEPU_FORM_TO_MODEL = {
    "OTWARTY": Zgloszenie_Publikacji.FormyDostepu.OTWARTY,
    "OGRANICZONY": Zgloszenie_Publikacji.FormyDostepu.OGRANICZONY,
}


_PBN_PREFIX = gettext_lazy(
    "Pole wymagane — system Polska Bibliografia Naukowa (PBN), do którego"
    " trafiają dane o publikacjach, wymaga podania adresu URL lub"
    " identyfikatora DOI."
)
_OA_TEKST = gettext_lazy(
    "Dla publikacji w otwartym dostępie prosimy o link do pełnego tekstu."
)
_OGR_INFO_TEKST = gettext_lazy(
    "Dla publikacji z ograniczonym dostępem prosimy o podanie linku do strony"
    " z informacją o publikacji."
)
_OGR_KATALOGI_TEKST = gettext_lazy(
    "Jeśli pełny tekst nie jest dostępny publicznie, wystarczy podać link do"
    " strony wydawcy, wpisu w katalogu Biblioteki Narodowej (bn.org.pl) lub"
    " katalogu NUKAT (nukat.edu.pl)."
)
_FULL_URL_TEKST = gettext_lazy(
    "Wklej adres strony (np. https://…) albo sam identyfikator DOI"
    " w dowolnej postaci, np. 10.1234/abcd, doi:10.1234/abcd lub"
    " https://doi.org/10.1234/abcd — system rozpozna go sam. Można też"
    " podać PMID, PMCID lub identyfikator arXiv."
)

# Mapowanie (rodzaj, forma_dostepu) → tekst pomocniczy pola `strona_www`.
STRONA_WWW_HELP_TEXT = {
    ("ARTYKUL", "OTWARTY"): format_lazy(
        "{} {} {}", _PBN_PREFIX, _OA_TEKST, _FULL_URL_TEKST
    ),
    ("ARTYKUL", "OGRANICZONY"): format_lazy(
        "{} {} {}", _PBN_PREFIX, _OGR_INFO_TEKST, _FULL_URL_TEKST
    ),
    ("MONOGRAFIA", "OTWARTY"): format_lazy(
        "{} {} {}", _PBN_PREFIX, _OA_TEKST, _FULL_URL_TEKST
    ),
    ("MONOGRAFIA", "OGRANICZONY"): format_lazy(
        "{} {} {}", _PBN_PREFIX, _OGR_KATALOGI_TEKST, _FULL_URL_TEKST
    ),
    ("ROZDZIAL", "OTWARTY"): format_lazy(
        "{} {} {}", _PBN_PREFIX, _OA_TEKST, _FULL_URL_TEKST
    ),
    ("ROZDZIAL", "OGRANICZONY"): format_lazy(
        "{} {} {}", _PBN_PREFIX, _OGR_KATALOGI_TEKST, _FULL_URL_TEKST
    ),
    ("POZOSTALE", "OTWARTY"): _FULL_URL_TEKST,
    ("POZOSTALE", "OGRANICZONY"): format_lazy(
        "{} {}", _OGR_INFO_TEKST, _FULL_URL_TEKST
    ),
}


class LinkLubIdentyfikatorField(forms.URLField):
    """Pole URL, które przyjmuje też DOI/PMID/PMCID/arXiv w dowolnej postaci.

    Rozpoznany identyfikator zamieniamy na kanoniczny URL przed walidacją
    (FD#480), a adres bez schematu (``www.…``) uzupełniamy o ``https://``.
    Widget to zwykły ``TextInput`` — ``<input type="url">`` kazałby
    przeglądarce odrzucić goły DOI, zanim formularz dotrze do serwera.
    """

    widget = forms.TextInput

    default_error_messages = {
        "invalid": gettext_lazy(
            "Podaj poprawny adres URL albo identyfikator DOI (np. 10.1234/abcd)."
        ),
    }

    def __init__(self, **kwargs):
        kwargs.setdefault("assume_scheme", "https")
        super().__init__(**kwargs)

    def to_python(self, value):
        if isinstance(value, str):
            value = normalizuj_identyfikator(value)
        return super().to_python(value)


class RodzajPublikacjiForm(forms.Form):
    """Krok 0: wybór rodzaju publikacji (kafelki)."""

    rodzaj = forms.ChoiceField(
        label=gettext_lazy("Rodzaj publikacji"),
        choices=[
            ("ARTYKUL", gettext_lazy("Artykuł")),
            ("MONOGRAFIA", gettext_lazy("Książka / Monografia")),
            ("ROZDZIAL", gettext_lazy("Rozdział")),
            ("POZOSTALE", gettext_lazy("Inne")),
        ],
        widget=forms.RadioSelect,
    )

    def __init__(self, *args, captcha_wymagany=False, z_pdf=False, **kwargs):
        super().__init__(*args, **kwargs)
        if z_pdf:
            # Zgłoszenie zaczęte od pliku PDF: ekran „Sprawdź dane” pokazuje
            # rodzaj i formę dostępu razem, oba rozpoznane z pliku i do
            # potwierdzenia. Wybraną formę kreator zapisuje jako krok 1
            # i go pomija (``Zgloszenie_PublikacjiWizard.process_step``).
            self.fields["forma_dostepu"] = forms.ChoiceField(
                label=gettext_lazy("Forma dostępu"),
                choices=FormaDostepuForm.base_fields["forma_dostepu"].choices,
                widget=forms.RadioSelect,
                error_messages={"required": gettext_lazy("Wybierz formę dostępu.")},
            )
            self.fields["rodzaj"].error_messages["required"] = gettext_lazy(
                "Wybierz rodzaj publikacji."
            )
            # Radia są ukryte w kafelkach — atrybut `required` blokowałby
            # wysłanie bez widocznego komunikatu; brak wyboru pokazuje serwer.
            self.use_required_attribute = False
        # Bramka anon-only (sekcja B): pole ALTCHA powstaje TYLKO gdy wizard
        # tak zażąda (captcha ON + anonim + brak markera). Dla zalogowanych
        # i przy captcha OFF pola nie ma → dotychczasowa suita bez zmian.
        if captcha_wymagany:
            # `auto="onload"` (nie onsubmit): kafelki kroku 0 wołają
            # form.submit() bezpośrednio, omijając zdarzenie `submit`, na
            # którym widget przechwyciłby formularz → PoW liczony przy
            # załadowaniu strony. `challengeurl` (nie challengejson) daje
            # refetchonexpire dla dłuższego wypełniania.
            self.fields["captcha"] = AltchaField(
                label=gettext_lazy("Weryfikacja"),
                challengeurl=reverse_lazy("zglos_publikacje:altcha-challenge"),
                auto="onload",
            )


class FormaDostepuForm(forms.Form):
    """Krok 1: wybór formy dostępu (kafelki)."""

    forma_dostepu = forms.ChoiceField(
        label=gettext_lazy("Forma dostępu"),
        choices=[
            ("OTWARTY", gettext_lazy("Otwarty dostęp")),
            ("OGRANICZONY", gettext_lazy("Dostęp ograniczony")),
        ],
        widget=forms.RadioSelect,
    )


class Zgloszenie_Publikacji_DaneForm(forms.ModelForm):
    """Krok 2: formularz danych o publikacji.

    Pola zależą od wyborów z kroków 0 (rodzaj) i 1 (forma
    dostępu). Dynamicznie dodaje/usuwa pola w __init__.
    """

    rok = forms.IntegerField(
        label=gettext_lazy("Rok"),
        help_text=(
            gettext_lazy(
                "Rok publikacji zgłaszanej pracy. Rok na"
                " późniejszych etapach używany jest do ustalenia"
                " i zweryfikowania dyscyplin naukowych zgłoszonych"
                " przez autorów."
            )
        ),
    )

    tytul_oryginalny = forms.CharField(
        label=gettext_lazy("Tytuł oryginalny"),
        widget=forms.Textarea(attrs={"rows": 2, "cols": 80}),
        help_text=(
            gettext_lazy(
                "Tytuł pracy. Prosimy o wpisanie samego tytułu."
                " Proszę nie wpisywać źródła, miejsca publikacji,"
                " autorów itp. -- wyłącznie tytuł pracy."
            )
        ),
        max_length=300,
    )

    email = forms.EmailField(
        label=gettext_lazy("E-mail zgłaszającego"),
        help_text=(
            gettext_lazy(
                "Prosimy o podanie poprawnego adresu e-mail."
                " W razie problemów ze zgłoszeniem na ten adres"
                " zostanie skierowana dalsza korespondencja."
            )
        ),
    )

    zgoda_na_publikacje_pelnego_tekstu = forms.ChoiceField(
        label=gettext_lazy("Zgoda na publikację pełnego tekstu"),
        choices=[
            (None, gettext_lazy("proszę określić")),
            (
                True,
                gettext_lazy(
                    "tak, wyrażam zgodę na umieszczenie pełnego"
                    " tekstu publikacji w repozytorium"
                ),
            ),
            (
                False,
                gettext_lazy(
                    "nie, nie wyrażam zgody na umieszczenie"
                    " pełnego tekstu publikacji w repozytorium"
                ),
            ),
        ],
        required=True,
    )

    strona_www = LinkLubIdentyfikatorField(
        label=gettext_lazy("Link do publikacji lub DOI"),
        max_length=1024,
        required=True,
    )

    pliki = MultipleFileField(
        label=gettext_lazy("Pliki PDF"),
        required=False,
        help_text=(
            gettext_lazy(
                "Pliki PDF z pełnym tekstem pracy. Wymagany"
                " min. 1 plik. Możliwość dodania wielu plików."
            )
        ),
        validators=[validate_file_extension_pdf, validate_file_size],
    )

    wydawnictwo_nadrzedne = forms.CharField(
        required=False,
        widget=TolerantQuerySetSequenceSelect2(
            url=("zglos_publikacje:public-wydawnictwo-nadrzedne-autocomplete"),
        ),
        label=gettext_lazy("Wydawnictwo nadrzędne"),
        help_text=(
            gettext_lazy(
                "Wyszukaj monografię, w której jest rozdział."
                " Jeśli nie znaleziono -- wpisz tytuł ręcznie"
                " w polu poniżej."
            )
        ),
    )

    wydawnictwo_nadrzedne_tekst = forms.CharField(
        label=gettext_lazy("Wydawnictwo nadrzędne (wpisz ręcznie)"),
        max_length=512,
        required=False,
        help_text=(
            gettext_lazy(
                "Jeśli monografii nie znaleziono w wyszukiwarce, wpisz jej tytuł ręcznie."
            )
        ),
    )

    class Meta:
        model = Zgloszenie_Publikacji
        fields = [
            "tytul_oryginalny",
            "rok",
            "strona_www",
            "email",
            "zgoda_na_publikacje_pelnego_tekstu",
        ]

    def _usun_pola_wg_formy_dostepu(self, forma_dostepu):
        """Usuwa/modyfikuje pola zależne od formy dostępu."""
        if self.plik_z_pdf and forma_dostepu in ("OTWARTY", "OGRANICZONY"):
            # Zgłoszenie zaczęte od pliku PDF: plik już jest załącznikiem,
            # tu można dołożyć kolejne.
            pole = self.fields["pliki"]
            pole.label = gettext("Dodatkowe pliki PDF (nieobowiązkowo)")
            pole.help_text = gettext(
                "Plik „%(plik)s” jest już dołączony do zgłoszenia. "
                "Tu możesz dodać kolejne pliki PDF, np. suplement."
            ) % {"plik": self.plik_z_pdf}
        elif forma_dostepu == "OTWARTY":
            # Przy otwartym dostępie plik nie jest wymagany (wystarczy link),
            # ale można go dołączyć — PDF wczytany do odczytu danych trafia
            # tu sam, żeby redakcja dostała oryginalny plik.
            pole = self.fields["pliki"]
            pole.label = gettext("Plik PDF (nieobowiązkowo)")
            pole.help_text = gettext(
                "Pełny tekst pracy w PDF — nieobowiązkowy przy otwartym "
                "dostępie. Plik wczytany do odczytu danych dołącza się tu sam."
            )
        elif forma_dostepu == "OGRANICZONY":
            pass  # strona_www wymagana, pliki wymagane — nic nie zmieniamy
        else:
            self.fields.pop("pliki", None)

    def _dostosuj_strona_www(self, rodzaj, forma_dostepu):
        """Ustaw help_text i required dla `strona_www`.

        Treść pomocnicza zależy od kombinacji (rodzaj, forma dostępu) —
        dla publikacji typu „Inne" PBN nie wymaga linku, więc pole jest
        opcjonalne (przy ograniczonym dostępie wymagany pozostaje PDF).
        """
        field = self.fields["strona_www"]
        field.help_text = STRONA_WWW_HELP_TEXT.get((rodzaj, forma_dostepu), "")
        if rodzaj == "POZOSTALE":
            field.required = False

    def _usun_pola_wg_rodzaju(self, rodzaj):
        """Usuwa pola zależne od rodzaju publikacji."""
        if rodzaj == "MONOGRAFIA":
            self.fields.pop("wydawnictwo_nadrzedne", None)
            self.fields.pop("wydawnictwo_nadrzedne_tekst", None)
        elif rodzaj == "ROZDZIAL":
            pass  # wszystkie pola zostają
        else:
            # ARTYKUL, POZOSTALE -- brak wyd. nadrzędnego
            self.fields.pop("wydawnictwo_nadrzedne", None)
            self.fields.pop("wydawnictwo_nadrzedne_tekst", None)

    def _zbuduj_layout(self):
        """Buduje layout na podstawie aktualnych pól."""
        layout_fields = ["tytul_oryginalny", "rok", "email"]
        optional = [
            "zgoda_na_publikacje_pelnego_tekstu",
            "strona_www",
            "pliki",
            "wydawnictwo_nadrzedne",
            "wydawnictwo_nadrzedne_tekst",
        ]
        for name in optional:
            if name in self.fields:
                layout_fields.append(name)

        self.helper.layout = Layout(
            Fieldset(gettext_lazy("Dane o publikacji"), *layout_fields),
        )

    def __init__(
        self,
        *args,
        rodzaj=None,
        forma_dostepu=None,
        pliki_juz_zapisane=False,
        email_zablokowany=False,
        limit_przekroczony=False,
        plik_z_pdf=None,
        rozmiar_z_pdf=0,
        rezerwuj_bajty=None,
        tmp_przepelniony=False,
        **kw,
    ):
        self.rodzaj = rodzaj
        # Limity plików tymczasowych (liczone w widoku): ``rezerwuj_bajty(n)``
        # dolicza n bajtów do limitu klienta i zwraca False po jego
        # przekroczeniu; ``tmp_przepelniony`` — katalog tmp pełny. Krok
        # nieważny → wizard nie zapisuje plików.
        self.rezerwuj_bajty = rezerwuj_bajty
        self.tmp_przepelniony = tmp_przepelniony
        # Zgłoszenie zaczęte od PDF: nazwa i rozmiar pliku już dołączonego
        # do zgłoszenia — liczą się do limitów pola „pliki”.
        self.plik_z_pdf = plik_z_pdf
        self.rozmiar_z_pdf = rozmiar_z_pdf
        # Limit zgłoszeń na godzinę już wyczerpany (liczony w widoku) → krok
        # jest nieważny, więc wizard nie utrwala plików tymczasowych.
        self.limit_przekroczony = limit_przekroczony
        self.forma_dostepu = forma_dostepu
        uczelnia = kw.pop("uczelnia", None)
        # Wizard zapisuje pliki kroku 2 poza storage formtools, więc przy
        # rewalidacji (render_done) `self.files` jest puste mimo że pliki
        # są. Ta flaga pozwala `clean()` zaakceptować taki przypadek.
        self.pliki_juz_zapisane = pliki_juz_zapisane

        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.form_class = "custom"
        self.helper.form_action = "."

        super().__init__(*args, **kw)

        if uczelnia is None:
            # Multi-hosted: bez requestu nie zgadujemy — ``get()`` crashował
            # przy >1 uczelni (MultipleObjectsReturned). ``model.clean``
            # poprawnie obsługuje ``None``.
            uczelnia = Uczelnia.objects.get_single_uczelnia_or_none()

        # Przepisz uczelnię oglądającego na instancję, żeby walidacja opłat
        # w ``Zgloszenie_Publikacji.clean`` użyła JEJ, a nie zgadywała przez
        # ``Uczelnia.objects.get()`` (crash przy >1 uczelni, multi-hosted).
        self.instance._uczelnia = uczelnia

        if (
            uczelnia is not None
            and not uczelnia.pytaj_o_zgode_na_publikacje_pelnego_tekstu
        ):
            self.fields.pop("zgoda_na_publikacje_pelnego_tekstu", None)

        self._usun_pola_wg_formy_dostepu(forma_dostepu)
        self._usun_pola_wg_rodzaju(rodzaj)
        self._dostosuj_strona_www(rodzaj, forma_dostepu)

        # F2: zalogowany z realnym e-mailem → pole `email` niezmienialne.
        # `disabled=True` (NIE tylko readonly w widgecie) sprawia, że Django
        # ignoruje wartość z POST i bierze `initial` (e-mail konta, ustawiany
        # w get_form_initial kroku 2) → wymuszenie serwerowe, nie tylko wizualne.
        if email_zablokowany and "email" in self.fields:
            self.fields["email"].disabled = True

        self._zbuduj_layout()

    def _sprawdz_limity_z_plikiem_pdf(self):
        """Plik PDF, od którego zaczęto zgłoszenie, liczy się do limitu
        liczby i łącznego rozmiaru plików razem z dodanymi w tym kroku."""
        if not self.plik_z_pdf:
            return
        nowe = self.cleaned_data.get("pliki") or []
        if not isinstance(nowe, (list, tuple)):
            nowe = [nowe]
        if len(nowe) + 1 > MAX_LICZBA_PLIKOW:
            self.add_error(
                "pliki",
                gettext(
                    "Można załączyć maksymalnie %(liczba)s plików "
                    "(razem z plikiem „%(plik)s”)."
                )
                % {"liczba": MAX_LICZBA_PLIKOW, "plik": self.plik_z_pdf},
            )
            return
        rozmiar = self.rozmiar_z_pdf + sum(f.size for f in nowe)
        if rozmiar > max_laczny_rozmiar_plikow():
            self.add_error(
                "pliki",
                gettext(
                    "Łączny rozmiar plików jest za duży (razem z plikiem „%(plik)s”)."
                )
                % {"plik": self.plik_z_pdf},
            )

    def _sprawdz_limit_zgloszen(self):
        if self.limit_przekroczony:
            raise ValidationError(KOMUNIKAT_LIMIT_ZGLOSZEN)

    def _sprawdz_limit_plikow(self):
        """Ostatnia kontrola przed zapisem plików na dysk: tylko gdy formularz
        jest poza tym poprawny, żeby nie liczyć plików odrzuconego kroku."""
        if self.errors:
            return
        nowe = self.cleaned_data.get("pliki") or []
        if not isinstance(nowe, (list, tuple)):
            nowe = [nowe]
        bajty = sum(getattr(f, "size", 0) or 0 for f in nowe)
        if not bajty:
            return
        if self.tmp_przepelniony:
            raise ValidationError(KOMUNIKAT_BRAK_MIEJSCA)
        if self.rezerwuj_bajty is not None and not self.rezerwuj_bajty(bajty):
            raise ValidationError(KOMUNIKAT_LIMIT_PLIKOW)

    def clean(self):
        cleaned = super().clean()

        self._sprawdz_limit_zgloszen()

        # Dla rozdziału wymagane wyd. nadrzędne (FK lub tekst)
        if self.rodzaj == "ROZDZIAL":
            wn = cleaned.get("wydawnictwo_nadrzedne") or ""
            wn_tekst = cleaned.get("wydawnictwo_nadrzedne_tekst", "").strip()

            # Jeśli `wn` jest niepuste, ale nie ma formatu `<ct>-<pk>`,
            # znaczy user wpisał tytuł w autocomplete i nie wybrał z
            # dropdowna. Traktujemy to jako freetext (przenosimy do
            # `wn_tekst`), żeby:
            # 1) widget QSS nie wybuchał na re-renderze (`split('-', 1)`),
            # 2) `done()` zapisał wpisany tytuł zamiast cicho zgubić.
            if wn and "-" not in wn:
                if not wn_tekst:
                    wn_tekst = wn
                    cleaned["wydawnictwo_nadrzedne_tekst"] = wn_tekst
                cleaned["wydawnictwo_nadrzedne"] = ""
                wn = ""

            if not wn and not wn_tekst:
                raise ValidationError(
                    gettext(
                        "Dla rozdziału wymagane jest podanie"
                        " wydawnictwa nadrzędnego -- wybierz"
                        " z wyszukiwarki lub wpisz ręcznie."
                    )
                )

        self._sprawdz_limity_z_plikiem_pdf()

        # Dla dostępu ograniczonego wymagany min. 1 plik
        if self.forma_dostepu == "OGRANICZONY":
            pliki_key = self.add_prefix("pliki")
            # W wizardze self.files może być dict lub QueryDict
            if hasattr(self.files, "getlist"):
                pliki = self.files.getlist(pliki_key)
            else:
                pliki = self.files.get(pliki_key, [])
                # Upewnij się, że mamy listę
                if pliki and not isinstance(pliki, list):
                    pliki = [pliki]
                elif not pliki:
                    pliki = []

            if not pliki and not self.pliki_juz_zapisane:
                raise ValidationError(
                    gettext(
                        "Dla dostępu ograniczonego wymagany jest"
                        " przynajmniej jeden plik PDF."
                    )
                )

        self._sprawdz_limit_plikow()

        return cleaned


class Zgloszenie_Publikacji_Plik(forms.ModelForm):
    """Legacy: formularz pliku (zachowany dla kompatybilności)."""

    plik = forms.FileField(
        label=gettext_lazy("Plik załącznika"),
        required=False,
        help_text=(
            gettext_lazy(
                "Ponieważ w poprzednim formularzu nie podano"
                " adresu WWW ani adresu DOI publikacji, prosimy"
                " o załączenie pełnego tekstu pracy w formacie"
                " PDF. Dodawany plik wyłącznie na potrzeby"
                " zarejestrowania rekordu w bazie publikacji -"
                " do wglądu Biblioteki; nie będzie dalej"
                " udostępniany."
            )
        ),
        validators=[validate_file_extension_pdf, validate_file_size],
    )

    class Meta:
        model = Zgloszenie_Publikacji
        fields = ["plik"]

    def __init__(self, *args, **kw):
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.form_class = "custom"
        self.helper.form_action = "."
        self.helper.layout = Layout(
            Fieldset(
                gettext_lazy("Plik załącznika"),
                "plik",
            ),
        )
        super().__init__(*args, **kw)

    def clean_plik(self):
        if self.cleaned_data["plik"] is None:
            raise ValidationError(
                gettext(
                    "Kliknij przycisk 'Przeglądaj' aby uzupełnić"
                    " plik PDF z pełnym tekstem zgłaszanej"
                    " publikacji. "
                )
            )
        return self.cleaned_data["plik"]


_NIE_PODANO = object()


RODZAJ_BPP = "bpp"
RODZAJ_SPOZA = "spoza"

#: Pola wiersza autora spoza BPP (opis osoby tekstem).
POLA_AUTORA_SPOZA_BPP = ("imiona", "nazwisko", "orcid", "afiliacja")

_ORCID_RE = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dXx])")


def normalizuj_orcid(wartosc) -> str:
    """ORCID w postaci ``0000-0000-0000-000X`` — także z adresu
    ``https://orcid.org/…``. Gdy nie da się go rozpoznać, wartość bez
    zmian (walidator pola zgłosi błąd)."""
    wartosc = (wartosc or "").strip()
    znaleziony = _ORCID_RE.search(wartosc)
    if znaleziony:
        return znaleziony.group(1).upper()
    return wartosc


class Zgloszenie_Publikacji_AutorForm(forms.ModelForm):
    """Wiersz kroku „Autorzy”: autor z BPP albo autor spoza BPP.

    Autor z BPP — wybrany w polu „Autor”, z jednostką (i dyscypliną dla
    autora uczelni, FD#640). Autor spoza BPP — pole „Autor” puste, osoba
    opisana tekstem (imiona, nazwisko, ORCID, afiliacja); jednostki ani
    dyscypliny się dla niego nie podaje. Rodzaj wiersza wybiera zgłaszający
    (ukryte pole ``rodzaj``); pola drugiego rodzaju są pomijane.
    """

    class Media:
        js = ["/static/bpp/js/autorform_dependant.js"]

    class Meta:
        model = Zgloszenie_Publikacji_Autor
        fields = [
            "autor",
            "jednostka",
            "dyscyplina_naukowa",
            "imiona",
            "nazwisko",
            "orcid",
            "afiliacja",
            "rok",
        ]

    autor = forms.ModelChoiceField(
        label=gettext_lazy("Autor"),
        queryset=Autor.objects.all(),
        widget=autocomplete.ModelSelect2(url="bpp:public-autor-autocomplete"),
        required=False,
        help_text=(
            gettext_lazy(
                "Wyszukaj autora w bazie. Jeśli go nie ma, wybierz „Zmień na "
                "autora spoza bazy BPP” i podaj imiona i nazwisko."
            )
        ),
    )

    #: Rodzaj wiersza, wybrany jawnie w interfejsie (plakietka wiersza):
    #: ``bpp`` — autor z bazy, ``spoza`` — autor spoza bazy (opis tekstem).
    #: Pola drugiego rodzaju są wtedy pomijane. Bez wartości (np. stary
    #: formularz) rodzaj wynika z danych: wybrany autor → ``bpp``.
    rodzaj = forms.ChoiceField(
        choices=[
            (RODZAJ_BPP, gettext_lazy("autor z bazy")),
            (RODZAJ_SPOZA, gettext_lazy("autor spoza bazy")),
        ],
        required=False,
        widget=HiddenInput,
    )

    imiona = forms.CharField(
        label=gettext_lazy("Imiona"), max_length=512, required=False
    )
    nazwisko = forms.CharField(
        label=gettext_lazy("Nazwisko"), max_length=256, required=False
    )
    orcid = forms.CharField(
        label="ORCID",
        max_length=64,
        required=False,
        help_text=gettext_lazy("Opcjonalnie, np. 0000-0002-1825-0097."),
    )
    afiliacja = forms.CharField(
        label=gettext_lazy("Afiliacja"),
        max_length=1024,
        required=False,
        help_text=gettext_lazy("Opcjonalnie: uczelnia lub instytucja autora."),
    )

    jednostka = forms.ModelChoiceField(
        label=gettext_lazy("Jednostka"),
        # FD#640: także (zwykle niewidoczne) obce jednostki uczelni — jedyny
        # dozwolony wybór dla autora spoza uczelni.
        queryset=Jednostka.objects.filter(
            Q(pk__in=Jednostka.objects.publiczne().values("pk"))
            | Q(
                pk__in=Uczelnia.objects.exclude(obca_jednostka=None).values(
                    "obca_jednostka"
                )
            )
        ),
        # Wymagana dla autora z BPP — sprawdza ``clean`` (autor spoza BPP
        # jednostki nie ma).
        required=False,
        widget=autocomplete.ModelSelect2(
            url="bpp:zgloszenie-jednostka-autocomplete",
            # FD#640: autorowi spoza uczelni lista podpowiada tylko jednostkę
            # obcą, a ``autorform_dependant.js`` ustawia ją po wybraniu
            # autora (tylko pola z tym atrybutem — admin bez zmian).
            forward=["autor"],
            attrs={"data-obcy-tylko-obca-jednostka": "1"},
        ),
    )

    dyscyplina_naukowa = forms.ModelChoiceField(
        label=gettext_lazy("Dyscyplina naukowa"),
        queryset=Dyscyplina_Naukowa.objects.all(),
        widget=autocomplete.ModelSelect2(
            url="bpp:dyscyplina-naukowa-przypisanie-autocomplete",
            # FD#620: ``typowe`` — autor bez dyscypliny na rok pracy dostaje
            # podpowiedź (jego dyscypliny z wcześniejszego roku albo typowe
            # dla uczelni).
            forward=[
                "autor",
                "rok",
                forward.Const(True, "typowe"),
                forward.Const("zgloszenie", "miejsce"),
            ],
            # FD#640: ``autorform_dependant.js`` ukrywa pole, gdy wybrany
            # autor nie jest autorem uczelni.
            attrs={"data-tylko-autor-uczelni": "1"},
        ),
        required=False,
        help_text=(
            gettext_lazy(
                "Dyscyplinę podaje się tylko dla autorów uczelni — dla autora "
                "spoza uczelni to pole nie jest pokazywane. "
                "Jeśli autor nie ma przypisanej dyscypliny na rok publikacji, "
                "lista podpowiada jego dyscypliny z wcześniejszego roku (a gdy "
                "nie miał ich nigdy — dyscypliny typowe dla uczelni). Wybrana "
                "dyscyplina to propozycja dla redakcji — autorowi zostanie "
                "przypisana dopiero po zatwierdzeniu zgłoszenia."
            )
        ),
    )

    rok = forms.IntegerField(widget=HiddenInput)

    def __init__(
        self,
        *args,
        uczelnia=_NIE_PODANO,
        zablokowany=False,
        tylko_z_bazy=False,
        ukryj_dane_ukrytych_autorow=True,
        **kw,
    ):
        self.zablokowany = zablokowany
        #: Wiersz dopisany pod listą z pliku PDF: wyłącznie autor z bazy.
        self.tylko_z_bazy = tylko_z_bazy
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.form_class = "custom"
        self.helper.form_action = "."
        self.helper.layout = Layout(
            Fieldset(
                gettext_lazy("Autor"),
                "autor",
                "jednostka",
                "dyscyplina_naukowa",
                *POLA_AUTORA_SPOZA_BPP,
                "rok",
            )
        )
        super().__init__(*args, **kw)
        # FD#620: zgoda na dyscyplinę z podpowiedzi dla autora bez
        # przypisania na rok pracy (sprawdza ``Zgloszenie_Publikacji_Autor
        # .clean``); w module redagowania walidacja zostaje ścisła.
        # Uczelnia z wyłączonym dopisywaniem dyscyplin — walidacja ścisła:
        # tylko dyscyplina przypisana autorowi na rok pracy.
        dozwolone = dopisywanie_dyscyplin_dozwolone(
            MIEJSCE_ZGLOSZENIE, None if uczelnia is _NIE_PODANO else uczelnia
        )
        self.instance.dopusc_propozycje_dyscypliny = dozwolone
        # FD#561: zgłaszający bez uprawnień redaktorskich nie widzi danych
        # autorów ukrytych w wyszukiwaniu (podpowiedź dyscypliny nic mu nie
        # zwraca) — dla takich autorów dyscyplina jest opcjonalna (sprawdza
        # ``Zgloszenie_Publikacji_Autor.clean``). Domyślnie włączone: to
        # formularz publiczny; kreator wyłącza to dla redaktora.
        self.instance.ukryj_dane_ukrytych_autorow = ukryj_dane_ukrytych_autorow
        if not dozwolone:
            self.fields["dyscyplina_naukowa"].help_text = gettext(
                "Dyscyplinę podaje się tylko dla autorów uczelni — dla autora "
                "spoza uczelni to pole nie jest pokazywane. Można wybrać "
                "wyłącznie dyscyplinę przypisaną autorowi na rok publikacji; "
                "jeśli autor nie ma przypisania na ten rok, pozostaw to pole "
                "puste."
            )
        # FD#640: „autor uczelni” liczony względem uczelni z requestu
        # (multi-hosted). Kreator przekazuje ją zawsze — także ``None``, które
        # model traktuje fail-closed. Bez argumentu (kod, testy) model bierze
        # uczelnię jednostki albo jedyną w systemie.
        if uczelnia is not _NIE_PODANO:
            self.instance._uczelnia = uczelnia

        if not self.initial.get("rodzaj"):
            # Kopia: formset podaje wielu wierszom ten sam słownik ``initial``.
            self.initial = dict(self.initial)
            self.initial["rodzaj"] = (
                RODZAJ_SPOZA
                if not self.initial.get("autor") and self.initial.get("nazwisko")
                else RODZAJ_BPP
            )
        if zablokowany:
            self._zablokuj()
        elif tylko_z_bazy:
            self.initial["rodzaj"] = RODZAJ_BPP
            self.fields["rodzaj"].disabled = True
            self.fields["autor"].help_text = gettext(
                "Wyszukaj w bazie BPP autora z uczelni, którego brakuje na "
                "liście z pliku."
            )

    def _zablokuj(self):
        """Wiersz listy autorów z pliku PDF: lista jest narzucona przez plik.

        Pola ``disabled`` — Django bierze ich wartości z ``initial`` (z listy
        zapamiętanej w sesji), a nie z żądania, więc serwer wymusza blokadę
        niezależnie od interfejsu. Autorowi z bazy można zmienić wyłącznie
        dyscyplinę (i wybrać jednostkę, gdy z pliku nie dało się jej ustalić).
        Dane autora spoza bazy są tylko do odczytu; zgłaszający może jedynie
        wskazać, że to autor z uczelni, i wybrać go w bazie („To autor
        z uczelni — wskaż w bazie”) — wiersz zostaje na swoim miejscu listy.
        """
        z_bazy = bool(self.initial.get("autor"))
        if z_bazy:
            zablokowane = ["rodzaj", "autor", *POLA_AUTORA_SPOZA_BPP]
            if self.initial.get("jednostka"):
                zablokowane.append("jednostka")
        else:
            zablokowane = list(POLA_AUTORA_SPOZA_BPP)
        for pole in zablokowane:
            self.fields[pole].disabled = True
        self.autor_z_pliku = (
            Autor.objects.filter(pk=self.initial["autor"]).first() if z_bazy else None
        )
        self.jednostka_z_pliku = (
            Jednostka.objects.filter(pk=self.initial["jednostka"]).first()
            if z_bazy and self.initial.get("jednostka")
            else None
        )

    @property
    def tryb(self):
        """Rodzaj wiersza do wyświetlenia (``bpp`` albo ``spoza``)."""
        wartosc = self["rodzaj"].value()
        return RODZAJ_SPOZA if wartosc == RODZAJ_SPOZA else RODZAJ_BPP

    def has_changed(self):
        if self.zablokowany:
            # Wiersz listy z pliku PDF zawsze jest zapisywany.
            return True
        # Wiersz z wybranym autorem (albo z nazwiskiem autora spoza BPP) to
        # zawsze wiersz do zapisu — także gdy pochodzi z wartości
        # początkowych (autorzy z pliku PDF) i zgłaszający niczego w nim nie
        # zmienił. Bez tego formset uznałby taki wiersz za pusty i po cichu
        # go pominął.
        if self.is_bound and (
            self.data.get(self.add_prefix("autor"))
            or (self.data.get(self.add_prefix("nazwisko")) or "").strip()
        ):
            return True
        # Sam wybór rodzaju (np. pusty wiersz przełączony na „spoza bazy”)
        # nie czyni wiersza wypełnionym — pusty wiersz jest pomijany.
        return any(pole != "rodzaj" for pole in self.changed_data)

    def clean_orcid(self):
        return normalizuj_orcid(self.cleaned_data.get("orcid"))

    def clean_jednostka(self):
        # #438: zgłoszony autor dostaje ``afiliuje=True`` (formularz nie ma
        # pola do odznaczenia), więc jednostka MUSI przyjmować afiliację.
        # Odrzucamy tu — czytelnie na polu „Jednostka" — zamiast pozwolić na
        # nieczytelny błąd walidacji modelu (o polu 'Afiliuje') przy zapisie.
        jednostka = self.cleaned_data.get("jednostka")
        if jednostka is None:
            return jednostka

        autor = self.cleaned_data.get("autor")
        if autor is None:
            # Autor spoza BPP nie ma jednostki (``clean``) — wybór pomijamy.
            return None

        # FD#640: autor spoza uczelni może mieć wyłącznie obcą jednostkę
        # uczelni, bez afiliacji (obca jednostka nigdy nie afiliuje).
        uczelnia = getattr(self.instance, "_uczelnia", jednostka.uczelnia)
        if autor is not None and not autor.jest_autorem_uczelni(uczelnia):
            blad = Zgloszenie_Publikacji_Autor.blad_jednostki_autora_spoza_uczelni(
                autor, jednostka, uczelnia
            )
            if blad is not None:
                raise forms.ValidationError(blad)
            self.instance.afiliuje = False
            return jednostka
        self.instance.afiliuje = True

        if not jednostka.przyjmuje_afiliacje():
            raise forms.ValidationError(
                gettext(
                    "Do jednostki „%(jednostka)s” nie można afiliować autora "
                    "(np. jest to wydział albo jednostka obca). Wybierz "
                    "jednostkę podrzędną, do której autor faktycznie się "
                    "afiliuje."
                )
                % {"jednostka": jednostka}
            )
        return jednostka

    def _post_clean(self):
        # Wiersz „z bazy” bez wybranego autora ma już czytelny błąd przy
        # polu „Autor”; walidacja modelu dodałaby drugi (o nazwisku autora
        # spoza bazy), mylący w tym trybie.
        if getattr(self, "cleaned_data", {}).get(
            "rodzaj"
        ) == RODZAJ_BPP and self.has_error("autor"):
            return
        super()._post_clean()

    def _clean_autor_spoza_bpp(self, cleaned_data):
        """Wiersz bez autora z BPP: osoba opisana tekstem."""
        cleaned_data["jednostka"] = None
        cleaned_data["dyscyplina_naukowa"] = None
        self.instance.afiliuje = False
        # Brak nazwiska zgłasza ``Zgloszenie_Publikacji_Autor.clean``.
        for pole in ("imiona", "nazwisko", "afiliacja"):
            if pole in cleaned_data:
                cleaned_data[pole] = (cleaned_data[pole] or "").strip()

    def clean(self):
        cleaned_data = super().clean()
        rodzaj = cleaned_data.get("rodzaj") or (
            RODZAJ_BPP if cleaned_data.get("autor") is not None else RODZAJ_SPOZA
        )
        cleaned_data["rodzaj"] = rodzaj
        if rodzaj == RODZAJ_SPOZA:
            # Wiersz „spoza bazy”: pola autora z bazy są pomijane.
            cleaned_data["autor"] = None
            self.errors.pop("autor", None)
            self.errors.pop("jednostka", None)
            self.errors.pop("dyscyplina_naukowa", None)
            self._clean_autor_spoza_bpp(cleaned_data)
            return cleaned_data

        # Wiersz „z bazy”: opis tekstowy jest pomijany.
        for pole in POLA_AUTORA_SPOZA_BPP:
            cleaned_data[pole] = ""
        self.errors.pop("orcid", None)
        autor = cleaned_data.get("autor")
        if autor is None:
            if not self.has_error("autor"):
                self.add_error("autor", gettext("Wybierz autora z bazy."))
            return cleaned_data
        if cleaned_data.get("jednostka") is None and not self.has_error("jednostka"):
            self.add_error(
                "jednostka",
                forms.ValidationError(
                    self.fields["jednostka"].error_messages["required"],
                    code="required",
                ),
            )

        # FD#640: autor spoza uczelni bez wybranej jednostki — zamiast
        # ogólnego „To pole jest wymagane” pokaż, jaką jednostkę można mu
        # wybrać (albo że uczelnia nie ma obcej jednostki). Gdy uczelnia jej
        # nie ma, wyszukiwarka jednostek nie podpowiada temu autorowi nic,
        # więc ogólny komunikat byłby jedynym, jaki zobaczy zgłaszający.
        if self.has_error("jednostka", code="required"):
            if hasattr(self.instance, "_uczelnia"):
                uczelnia = self.instance._uczelnia
            else:
                uczelnia = Uczelnia.objects.get_single_uczelnia_or_none()
            if not autor.jest_autorem_uczelni(uczelnia):
                blad = Zgloszenie_Publikacji_Autor.blad_jednostki_autora_spoza_uczelni(
                    autor, None, uczelnia
                )
                self.errors["jednostka"] = self.error_class([blad])
        return cleaned_data


_AutorFormSetBazowy = inlineformset_factory(
    Zgloszenie_Publikacji,
    Zgloszenie_Publikacji_Autor,
    form=Zgloszenie_Publikacji_AutorForm,
    extra=1,
    validate_min=True,
)


KOMUNIKAT_BRAK_AUTORA_UCZELNI = gettext_lazy(
    "Zgłoszenie musi mieć co najmniej jednego autora z uczelni, wybranego "
    "z bazy w polu „Autor” (z jednostką). Autorów spoza BPP możesz dopisać "
    "obok, ale nie zastąpią oni autora z uczelni. Jeśli nie możesz znaleźć "
    "siebie ani współautora z uczelni w wyszukiwarce, skontaktuj się "
    "z biblioteką lub redakcją."
)


#: Ilu autorów z bazy można dopisać pod listą z pliku PDF.
MAKS_DOPISANYCH_AUTOROW = 50


class Zgloszenie_Publikacji_AutorFormSet(_AutorFormSetBazowy):
    """Formset autorów; ``wierszy`` — ile pustych wierszy pokazać na start.

    Kreator podaje tu liczbę autorów uczelni rozpoznanych w pliku PDF
    (``pdf_autorzy``), żeby każdy dostał własny, wypełniony wiersz.
    """

    def __init__(self, *args, wierszy=None, z_pdf=False, **kwargs):
        #: Lista autorów narzucona przez plik PDF (tryb tylko do odczytu).
        self.z_pdf = bool(z_pdf and wierszy)
        #: Liczba wierszy z pliku PDF — pierwsze wiersze formsetu.
        self.wierszy_z_pliku = wierszy if self.z_pdf else 0
        if self.z_pdf:
            # Wiersze z pliku zostają (bez usuwania i zmiany kolejności);
            # pod nimi można dopisać autorów z bazy (``tylko_z_bazy``).
            # Liczbę wierszy sprawdza walidacja formsetu.
            self.extra = 0
            self.min_num = wierszy
            self.max_num = self.absolute_max = wierszy + MAKS_DOPISANYCH_AUTOROW
            self.validate_min = self.validate_max = True
        elif wierszy:
            self.extra = wierszy
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        if self.z_pdf:
            if index is not None and index < self.wierszy_z_pliku:
                kwargs["zablokowany"] = True
            else:
                kwargs["tylko_z_bazy"] = True
        return kwargs

    def add_fields(self, form, index):
        super().add_fields(form, index)
        # Wiersza z pliku nie da się usunąć — tylko dopisane.
        if self.z_pdf and index is not None and index < self.wierszy_z_pliku:
            form.fields.pop("DELETE", None)

    @property
    def ma_autora_uczelni(self):
        """Czy lista z pliku PDF ma autora uczelni z bazy — bez niego
        zgłaszający musi dopisać albo wskazać autora z uczelni."""
        for form in self.forms[: self.wierszy_z_pliku]:
            autor = getattr(form, "autor_z_pliku", None)
            if autor is not None and autor.jest_autorem_uczelni(
                form.instance.uczelnia_zgloszenia()
            ):
                return True
        return False

    def clean(self):
        """Zgłoszenie musi mieć co najmniej jednego autora uczelni wybranego
        z bazy (ta sama reguła „autora uczelni”, co FD#640). Same osoby
        spoza BPP (albo spoza uczelni) nie wskazują, czyja to praca.

        Formset służy wyłącznie kreatorowi zgłaszającego (nowe zgłoszenie
        i poprawka zwróconego); moduł redagowania tej reguły nie stosuje.
        """
        super().clean()
        if any(self.errors):
            return
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            autor = (getattr(form, "cleaned_data", None) or {}).get("autor")
            if autor is not None and autor.jest_autorem_uczelni(
                form.instance.uczelnia_zgloszenia()
            ):
                return
        raise ValidationError(KOMUNIKAT_BRAK_AUTORA_UCZELNI, code="brak_autora_uczelni")


class Zgloszenie_Publikacji_KosztPublikacjiForm(forms.ModelForm):
    class Meta:
        model = Zgloszenie_Publikacji
        fields = [
            "opl_pub_cost_free",
            "opl_pub_research_potential",
            "opl_pub_research_or_development_projects",
            "opl_pub_other",
            "opl_pub_amount",
        ]
        # Etykiety pól modelu (``ModelZOplataZaPublikacje``) — z tłumaczeniem
        # dla angielskiej wersji kreatora (FD 669).
        labels = {
            "opl_pub_cost_free": gettext_lazy("Publikacja bezkosztowa"),
            "opl_pub_research_potential": gettext_lazy(
                "Środki finansowe art. 365 pkt 2 ustawy"
            ),
            "opl_pub_research_or_development_projects": gettext_lazy(
                "Środki finansowe na realizację projektu"
            ),
            "opl_pub_other": gettext_lazy("Inne środki finansowe"),
            "opl_pub_amount": gettext_lazy("Kwota brutto (zł)"),
        }
        help_texts = {
            "opl_pub_research_potential": gettext_lazy(
                "Środki finansowe, o których mowa w art. 365 pkt 2 ustawy"
            ),
            "opl_pub_research_or_development_projects": gettext_lazy(
                "Środki finansowe przyznane na realizację projektu "
                "w zakresie badań naukowych lub prac rozwojowych"
            ),
        }

    def __init__(self, *args, **kw):
        uczelnia = kw.pop("uczelnia", None)
        self.helper = FormHelper()
        self.helper.form_class = "custom"
        self.helper.form_action = "."
        self.helper.layout = Layout(
            Fieldset(
                gettext_lazy("Opłata za publikację"),
                "opl_pub_cost_free",
                "opl_pub_research_potential",
                "opl_pub_research_or_development_projects",
                "opl_pub_other",
                "opl_pub_amount",
            ),
        )
        super().__init__(*args, **kw)

        # Multi-hosted: przepisz uczelnię oglądającego na instancję, żeby
        # walidacja opłat w ``Zgloszenie_Publikacji.clean`` użyła JEJ, a nie
        # zgadywała przez ``Uczelnia.objects.get()`` (crash przy >1 uczelni,
        # Rollbar #400).
        self.instance._uczelnia = uczelnia

    def clean_opl_pub_cost_free(self):
        v = self.cleaned_data.get("opl_pub_cost_free")
        if v is None:
            raise forms.ValidationError(gettext("Wybierz jakąś wartość"))
        return v
