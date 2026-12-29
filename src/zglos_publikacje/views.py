import logging
import sys
import time
import unicodedata
import uuid

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import connection, transaction
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import translation
from django.utils.functional import cached_property
from django.utils.translation import gettext, gettext_lazy
from django.views.generic import TemplateView
from formtools.wizard.forms import ManagementForm
from formtools.wizard.views import SessionWizardView
from messages_extends import messages

from bpp.const import PUSTY_ADRES_EMAIL, TO_AUTOR
from bpp.core import zgloszenia_publikacji_emails
from bpp.models import Typ_Odpowiedzialnosci, Uczelnia
from bpp.models.wydawca import Wydawca
from bpp.models.wydawnictwo_zwarte import Wydawnictwo_Zwarte
from bpp.permissions import moze_wprowadzac_dane
from bpp.poczta import wyslij_szablon
from bpp.util import zaloguj_polkniety_wyjatek
from bpp.views.mixins import UczelniaSettingRequiredMixin
from bpp.zglaszanie_bledow import capture_exception, capture_message
from django_bpp.db_locks import advisory_lock_id
from import_common.grobid import grobid_dostepny
from import_common.normalization import normalize_tytul_publikacji
from pbn_api.models.publication import (
    Publication as PBN_Publication,
)
from pbn_api.models.publisher import Publisher as PBN_Publisher
from zglos_publikacje import const
from zglos_publikacje.forms import (
    FORMA_DOSTEPU_FORM_TO_MODEL,
    RODZAJ_FORM_TO_MODEL,
    FormaDostepuForm,
    RodzajPublikacjiForm,
    Zgloszenie_Publikacji_AutorFormSet,
    Zgloszenie_Publikacji_DaneForm,
    Zgloszenie_Publikacji_KosztPublikacjiForm,
)
from zglos_publikacje.limity import (
    KOMUNIKAT_LIMIT_ZGLOSZEN,
    katalog_tmp_przepelniony,
    limit_wyczerpany,
    zarezerwuj_bajty,
    zarezerwuj_zgloszenie,
)
from zglos_publikacje.models import (
    Obslugujacy_Zgloszenia_Wydzialow,
    Zgloszenie_Publikacji,
    Zgloszenie_Publikacji_Zalacznik,
    skroc_nazwe_pliku,
)
from zglos_publikacje.pdf_autorzy import wiersze_autorow
from zglos_publikacje.powiadomienia import wyslij_potwierdzenie_odbioru
from zglos_publikacje.storage import zglos_tmp_dir
from zglos_publikacje.validators import (
    MAX_LICZBA_PLIKOW,
    MAX_ROZMIAR_PLIKU,
    max_laczny_rozmiar_plikow,
)

# Maksymalna długość tytułu w nagłówku Subject maila do zespołu.
MAX_DLUGOSC_TYTULU_W_TEMACIE = 100


def tytul_do_tematu(tytul, max_dlugosc=MAX_DLUGOSC_TYTULU_W_TEMACIE):
    """Tytuł bezpieczny dla nagłówka Subject: jedna linia, bez znaków
    sterujących/formatujących, przycięty do ``max_dlugosc`` znaków."""
    tytul = "".join(
        " " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c
        for c in (tytul or "")
    )
    tytul = " ".join(tytul.split())
    if len(tytul) > max_dlugosc:
        tytul = tytul[: max_dlugosc - 1].rstrip() + "…"
    return tytul


logger = logging.getLogger(__name__)


class Sukces(TemplateView):
    template_name = "zglos_publikacje/sukces.html"


def pokazuj_formularz_platnosci(wizard):
    """Pokaż formularz opłat jeśli uczelnia wymaga tego
    dla wybranego rodzaju publikacji."""
    uczelnia = Uczelnia.objects.get_for_request(wizard.request)
    if uczelnia is None:
        return False

    cleaned = wizard.get_cleaned_data_for_step("0") or {}
    rodzaj = cleaned.get("rodzaj")
    if not rodzaj:
        return False

    mapping = {
        "ARTYKUL": uczelnia.wymagaj_oplatach_artykul,
        "MONOGRAFIA": uczelnia.wymagaj_oplatach_monografia,
        "ROZDZIAL": uczelnia.wymagaj_oplatach_rozdzial,
        "POZOSTALE": uczelnia.wymagaj_oplatach_inne,
    }
    return mapping.get(rodzaj, False)


def _resolve_qss_value(value_str):
    """Rozwiąż wartość z QuerySetSequenceSelect2.

    Format wartości: "content_type_id-pk"
    Zwraca tuple (model_instance, content_type) lub (None, None).
    """
    if not value_str or not isinstance(value_str, str):
        return None, None

    parts = value_str.split("-", 1)
    if len(parts) != 2:
        return None, None

    try:
        ct_id = int(parts[0])
        pk = parts[1]
    except (ValueError, TypeError):
        return None, None

    try:
        ct = ContentType.objects.get(pk=ct_id)
        model_class = ct.model_class()
        if model_class is None:
            return None, None
        instance = model_class.objects.get(pk=pk)
        return instance, ct
    except ContentType.DoesNotExist:
        return None, None
    except Exception:
        zaloguj_polkniety_wyjatek(
            f"Rozwiązywanie wartości QuerySetSequenceSelect2 (ct_id={ct_id}, pk={pk})",
            logger=logger,
        )
        return None, None


def _process_autorzy_formset(
    autorzy_formset, publication_object, typ_odpowiedzialnosci
):
    """Process the authors formset and save author records.

    FD#640: zapisuje wyłącznie dane zgłoszenia — wybrana dyscyplina zostaje
    propozycją w ``Zgloszenie_Publikacji_Autor``; ``Autor_Dyscyplina`` (ani
    ``Autor_Jednostka``) przy zapisie zgłoszenia nie powstaje."""
    if not autorzy_formset.is_valid():
        return

    do_usuniecia = autorzy_formset.deleted_forms
    for no, form in enumerate(autorzy_formset):
        # FD#640: usunięcie PRZED walidacją wiersza — formset pomija błędy
        # wierszy oznaczonych do usunięcia, więc przy poprawce zwróconego
        # zgłoszenia niepoprawny stary wiersz (np. obcy autor z dyscypliną)
        # musi dać się usunąć, a nie zostać po cichu.
        if form in do_usuniecia:
            if form.instance.pk:
                form.instance.delete()
            continue

        if not form.is_valid():
            continue

        if not form.cleaned_data:
            continue

        instance = form.save(commit=False)
        instance.rekord = publication_object
        instance.kolejnosc = no
        instance.typ_odpowiedzialnosci = typ_odpowiedzialnosci
        instance.save()


def _send_notification_email(publication_object, request):
    """Send notification email about new publication submission."""
    recipient_list = None

    jednostka_do_powiadomienia = None

    for zpa in publication_object.zgloszenie_publikacji_autor_set.all().select_related(
        "jednostka"
    ):
        if zpa.jednostka_id is None:
            # Autor bez jednostki nie wskazuje wydziału — pomijamy go; gdy
            # żaden autor nie ma jednostki, poniżej idzie powiadomienie do
            # grupy obsługi zgłoszeń.
            continue

        jednostka_do_powiadomienia = zpa.jednostka
        if jednostka_do_powiadomienia.skupia_pracownikow:
            break

    if jednostka_do_powiadomienia is not None:
        # Faza B (#438) II-2: ``Obslugujacy_Zgloszenia_Wydzialow.wydzial`` to
        # teraz FK→Jednostka (korzeń drzewa) — routing wprost przez
        # ``get_root()`` jednostki autora (dla korzenia zwraca ją samą).
        manager = Obslugujacy_Zgloszenia_Wydzialow.objects
        recipient_list = manager.emaile_dla_obslugujacego(
            jednostka_do_powiadomienia.get_root()
        )

    if not recipient_list:
        recipient_list = zgloszenia_publikacji_emails()

    try:
        # FD#672: nadawca i serwer SMTP uczelni, na której stronie złożono
        # zgłoszenie. FD 669: mail do redakcji zawsze po polsku, także gdy
        # zgłoszenie złożono w angielskiej wersji strony.
        with translation.override("pl"):
            wyslij_szablon(
                Uczelnia.objects.get_for_request(request),
                "nowe_zgloszenie",
                recipient_list,
                {
                    "object": publication_object,
                    "tytul_w_temacie": tytul_do_tematu(
                        publication_object.tytul_oryginalny
                    ),
                    "site_url": request.get_host(),
                },
                headers={"reply-to": publication_object.email},
            )
    except Exception:
        capture_exception(sys.exc_info())

        messages.add_message(
            request,
            messages.WARNING,
            gettext(
                "Z uwagi na błąd wysyłania komunikatu"
                " z powiadomieniem, zespół Biblioteki nie"
                " został powiadomiony o dodaniu zgłoszenia."
                " Prosimy wysłać e-mail bądź skontaktować"
                " się drogą telefoniczną."
            ),
        )


# Mapowanie rodzaju formularza na wartość modelu Rodzaje
# dla reverse mapping (edycja)
MODEL_RODZAJ_TO_FORM = {
    Zgloszenie_Publikacji.Rodzaje.ARTYKUL: "ARTYKUL",
    Zgloszenie_Publikacji.Rodzaje.MONOGRAFIA: "MONOGRAFIA",
    Zgloszenie_Publikacji.Rodzaje.ROZDZIAL_W_MONOGRAFII: "ROZDZIAL",
    Zgloszenie_Publikacji.Rodzaje.INNE: "POZOSTALE",
    # Legacy
    Zgloszenie_Publikacji.Rodzaje.ARTYKUL_LUB_MONOGRAFIA: "ARTYKUL",
    Zgloszenie_Publikacji.Rodzaje.POZOSTALE: "POZOSTALE",
}

MODEL_FORMA_DOSTEPU_TO_FORM = {
    Zgloszenie_Publikacji.FormyDostepu.OTWARTY: "OTWARTY",
    Zgloszenie_Publikacji.FormyDostepu.OGRANICZONY: "OGRANICZONY",
}


# Marker w storage.extra_data: krok 0 z poprawnym ALTCHA już przeszedł, więc
# przy rewalidacji w render_done pole captcha nie powstaje (unik re-solve /
# replay-block). Trzymany w extra_data (NIE w sesji) — render_done po done()
# i GET-restart robią storage.reset() → 1 PoW = 1 przebieg wizardu (sekcja B).
# Wartość to czas weryfikacji (epoch): przejście jest ważne
# ``ZGLOS_CAPTCHA_WAZNOSC_MIN`` minut, żeby ciasteczka sesji z zaliczoną
# weryfikacją nie dało się używać bez końca (np. rozdane wielu adresom IP).
ZGLOS_CAPTCHA_OK_KEY = "captcha_ok"

#: Górna granica ``ZGLOS_CAPTCHA_WAZNOSC_MIN`` (minuty).
ZGLOS_CAPTCHA_WAZNOSC_MAX_MIN = 20

KOMUNIKAT_CAPTCHA_WYGASLA = gettext_lazy(
    "Weryfikacja straciła ważność. Przejdź ją ponownie i wybierz rodzaj"
    " publikacji — wpisane dotąd dane zostały zachowane, wystarczy potwierdzić"
    " kolejne kroki."
)


def captcha_waznosc_s() -> int:
    """Ważność przejścia weryfikacji w sekundach (1–20 minut)."""
    minuty = int(getattr(settings, "ZGLOS_CAPTCHA_WAZNOSC_MIN", 10))
    return max(1, min(minuty, ZGLOS_CAPTCHA_WAZNOSC_MAX_MIN)) * 60


# Identyfikator jednego przebiegu kreatora (extra_data, nadawany w kroku 0).
# Po nim drugie, równoległe wysłanie ostatniego kroku rozpoznaje, że zgłoszenie
# już zapisano (``render_done``).
ZGLOS_PRZEBIEG_KEY = "przebieg"
# Jak długo pamiętamy numer zgłoszenia zapisanego w danym przebiegu.
PAMIEC_PRZEBIEGU_SEKUNDY = 60 * 60

# Kod nie wie, dlaczego krok nie pasuje do stanu kreatora ani czy zgłoszenie
# wcześniej wysłano — komunikaty podają możliwe przyczyny i warunek, nie fakt.
KOMUNIKAT_NIEZGODNY_KROK = gettext_lazy(
    "Nie można było przyjąć wysłanego kroku zgłoszenia: nie pasuje on do danych"
    " zapamiętanych w tej sesji przeglądarki (na przykład sesja wygasła,"
    " formularz otwarto od nowa albo w drugiej karcie, albo zgłoszenie już"
    " zakończono). Dane z tego kroku nie zostały zapisane, a formularz zaczyna"
    " się od początku. Jeśli przed chwilą wysłano to zgłoszenie i pojawiło się"
    " potwierdzenie (na stronie albo e-mailem), nie trzeba wysyłać go drugi raz."
)
KOMUNIKAT_LINK_POPRAWY_NIEAKTUALNY = gettext_lazy(
    "Nie można było przyjąć wysłanego kroku: link do poprawy zgłoszenia jest już"
    " nieaktualny. Dane z tego kroku nie zostały zapisane. Jeśli przed chwilą"
    " wysłano poprawione zgłoszenie i pojawiło się potwierdzenie (na stronie albo"
    " e-mailem), nie trzeba wysyłać go drugi raz."
)


class Zgloszenie_PublikacjiWizard(UczelniaSettingRequiredMixin, SessionWizardView):
    uczelnia_attr = "pokazuj_formularz_zglaszania_publikacji"

    @cached_property
    def file_storage(self):
        # Katalog tmp liczony w RUNTIME (nie zamrożony na import modułu),
        # żeby @override_settings(MEDIA_ROOT=...) w testach działał.
        # MUSI być cached_property na klasie, NIE ustawienie w __init__:
        # formtools `get_initkwargs` sprawdza `hasattr(cls, "file_storage")`
        # na KLASIE — cached_property jest widoczny jako deskryptor klasy
        # (hasattr=True), a getattr(self, ...) w dispatch odpala go per-
        # instancja i czyta MEDIA_ROOT w runtime. Osobny katalog tmp od
        # trwałego (protected/zglos_publikacje/) daje komendzie cleanup
        # gwarancję z konstrukcji, że nie tknie pliku realnego zgłoszenia.
        return FileSystemStorage(location=zglos_tmp_dir())

    form_list = [
        RodzajPublikacjiForm,  # "0"
        FormaDostepuForm,  # "1"
        Zgloszenie_Publikacji_DaneForm,  # "2"
        Zgloszenie_Publikacji_AutorFormSet,  # "3"
        Zgloszenie_Publikacji_KosztPublikacjiForm,  # "4"
    ]
    condition_dict = {
        "4": pokazuj_formularz_platnosci,
    }

    object = None
    # Czy to żądanie zapisało zgłoszenie (``object`` ustawia też poprawka).
    zapisano = False

    #: Ekran „Masz plik PDF pracy?” zamiast kafelków kroku 0 (ustawia ``get``).
    ekran_pdf = False

    def get_template_names(self):
        if self.ekran_pdf:
            return ["zglos_publikacje/step_pdf.html"]
        if self.steps.current == "0" and self._tryb_pdf():
            return ["zglos_publikacje/step_rodzaj_z_pdf.html"]
        templates = {
            "0": "zglos_publikacje/step_rodzaj.html",
            "1": "zglos_publikacje/step_forma_dostepu.html",
            "2": "zglos_publikacje/step_dane.html",
            "3": "zglos_publikacje/step_autorzy.html",
            "4": "zglos_publikacje/step_platnosci.html",
        }
        return [templates[self.steps.current]]

    def dispatch(self, request, *args, **kwargs):
        uczelnia = Uczelnia.objects.get_for_request(request)
        if uczelnia and uczelnia.wymagaj_logowania_zglos_publikacje:
            if not request.user.is_authenticated:
                from django.contrib.auth.views import (
                    redirect_to_login,
                )

                return redirect_to_login(request.get_full_path())

        return super().dispatch(request, *args, **kwargs)

    def _captcha_dotyczy(self):
        """Czy to żądanie w ogóle podlega weryfikacji (captcha ON + anonim)."""
        return settings.ZGLOS_CAPTCHA_ENABLED and not self.request.user.is_authenticated

    def _captcha_zaliczona(self):
        """Czy w tym przebiegu kreatora przeszła weryfikacja (także dawniej)."""
        return bool(self.storage.extra_data.get(ZGLOS_CAPTCHA_OK_KEY))

    def _captcha_wazna(self):
        """Czy weryfikacja z tego przebiegu jest jeszcze ważna."""
        kiedy = self.storage.extra_data.get(ZGLOS_CAPTCHA_OK_KEY)
        # ``True`` to marker sprzed wprowadzenia ważności — traktujemy jak
        # wygasły (ponowna weryfikacja), nie jak czas „1”.
        if isinstance(kiedy, bool) or not isinstance(kiedy, (int, float)):
            return False
        return time.time() - kiedy <= captcha_waznosc_s()

    def get_form_kwargs(self, step=None):
        kwargs = super().get_form_kwargs(step)
        if step == "0":
            # Bramka anon-only (sekcja B). Flag czytany CALL-TIME
            # (settings.ZGLOS_CAPTCHA_ENABLED), by @override_settings w testach
            # działał. Marker w extra_data → po zaliczonym PoW pole znika, więc
            # rewalidacja w render_done nie wymusza re-solve.
            kwargs["captcha_wymagany"] = (
                self._captcha_dotyczy() and not self._captcha_wazna()
            )
            kwargs["z_pdf"] = self._tryb_pdf()
        if step == "2":
            step0 = self.get_cleaned_data_for_step("0") or {}
            step1 = self.get_cleaned_data_for_step("1") or {}
            kwargs["rodzaj"] = step0.get("rodzaj")
            kwargs["forma_dostepu"] = step1.get("forma_dostepu")
            # F2: pole `email` niezmienialne dla zalogowanego z realnym e-mailem
            # (liczone call-time z request.user — stabilne w przebiegu wizardu).
            kwargs["email_zablokowany"] = (
                self.request.user.is_authenticated
                and self.request.user.email != PUSTY_ADRES_EMAIL
            )
            # Multi-hosted: forma musi dostać uczelnię z requestu, inaczej
            # spada do Uczelnia.objects.get() (crash przy >1 uczelni).
            kwargs["uczelnia"] = Uczelnia.objects.get_for_request(self.request)
            # Pliki kroku 2 zapisujemy sami do extra_data (patrz
            # process_step_files) i NIE oddajemy ich do storage formtools,
            # więc przy rewalidacji w render_done `self.files` jest puste.
            # Flaga mówi formularzowi, że pliki już są — żeby wymóg
            # „min. 1 plik" dla OGRANICZONY nie wywalił submitu na końcu.
            kwargs["pliki_juz_zapisane"] = bool(
                self.storage.extra_data.get(self.PLIKI_EXTRA_KEY)
            )
            # Limit zgłoszeń na godzinę: wyczerpany → krok 2 nieważny, więc
            # pliki tymczasowe nie są zapisywane (process_step_files woła się
            # tylko dla ważnego formularza).
            kwargs["limit_przekroczony"] = limit_wyczerpany(self.request)
            # Pliki kroku 2 idą na dysk przed zakończeniem zgłoszenia — limit
            # bajtów na klienta i próg katalogu tmp (anty-DoS na dysk).
            request = self.request
            kwargs["rezerwuj_bajty"] = lambda n: zarezerwuj_bajty(request, n)
            kwargs["tmp_przepelniony"] = (
                self.request.method == "POST" and katalog_tmp_przepelniony()
            )
            plik = self._plik_z_pdf()
            if plik:
                kwargs["plik_z_pdf"] = plik["name"]
                kwargs["rozmiar_z_pdf"] = plik.get("size") or 0
        if step == "3":
            # FD#640: formularz autora sprawdza „autora uczelni” względem
            # uczelni z requestu (multi-hosted).
            kwargs["form_kwargs"] = {
                "uczelnia": Uczelnia.objects.get_for_request(self.request),
                # FD#561: dla nie-redaktora autor ukryty w wyszukiwaniu może
                # nie mieć dyscypliny (podpowiedź jej nie zwraca).
                "ukryj_dane_ukrytych_autorow": not moze_wprowadzac_dane(
                    self.request.user
                ),
            }
            # Autorzy z pliku PDF (z BPP i spoza BPP) — każdy we własnym
            # wierszu (wartości początkowe z ``get_form_initial``). Lista
            # z pliku jest narzucona (``z_pdf``): wiersze z pliku tylko do
            # odczytu poza dyscypliną autorów z bazy i wskazaniem w bazie
            # autora z uczelni; pod nimi można dopisać autorów z bazy.
            rok = self.request.session.get(const.SESSION_KEY)
            wiersze = self._autorzy_z_pdf(rok)
            kwargs["wierszy"] = len(wiersze)
            kwargs["z_pdf"] = bool(wiersze)
        if step == "4":
            # Krok opłat to też ModelForm na Zgloszenie_Publikacji → odpala
            # model.clean (walidacja opłat). Bez uczelni z requestu spada do
            # Uczelnia.objects.get() (crash przy >1 uczelni — Rollbar #400).
            kwargs["uczelnia"] = Uczelnia.objects.get_for_request(self.request)
        return kwargs

    def get_form_instance(self, step):
        kod_do_edycji = self.kwargs.get("kod_do_edycji")
        if kod_do_edycji:
            try:
                self.object = Zgloszenie_Publikacji.objects.get(
                    kod_do_edycji=kod_do_edycji
                )
            except Zgloszenie_Publikacji.DoesNotExist:
                raise Http404 from None

            # Tylko krok danych i autorów używa instancji
            if step in ("2", "3"):
                return self.object

        return None

    def _initial_dla_edycji_rodzaju(self):
        """Pre-populacja rodzaju przy edycji (krok 0)."""
        if not self.object:
            return None
        rodzaj_form = MODEL_RODZAJ_TO_FORM.get(self.object.rodzaj_zglaszanej_publikacji)
        if rodzaj_form:
            return {"rodzaj": rodzaj_form}
        return None

    def _initial_dla_edycji_formy_dostepu(self):
        """Pre-populacja formy dostepu przy edycji (krok 1)."""
        if not (self.object and self.object.forma_dostepu):
            return None
        forma_form = MODEL_FORMA_DOSTEPU_TO_FORM.get(self.object.forma_dostepu)
        if forma_form:
            return {"forma_dostepu": forma_form}
        return None

    def get_form_initial(self, step):
        edycja = self.kwargs.get("kod_do_edycji")

        if step == "0" and edycja:
            ret = self._initial_dla_edycji_rodzaju()
            if ret:
                return ret

        if step == "1" and edycja:
            ret = self._initial_dla_edycji_formy_dostepu()
            if ret:
                return ret

        if step == "0" and self._tryb_pdf():
            return self._initial_z_pdf_rodzaj()

        if step == "2":
            initial = self._initial_dane()
            if initial:
                return initial

        if step == "3":
            rok = self.request.session.get(const.SESSION_KEY)
            wiersze = self._autorzy_z_pdf(rok)
            if wiersze:
                return wiersze
            return [{"rok": rok}] * 512

        return super().get_form_initial(step)

    # --- Zgłoszenie zaczęte od pliku PDF ---------------------------------------

    def _ekran_pdf_dostepny(self):
        """Czy nowe zgłoszenie może zacząć się od pliku PDF: zalogowany
        zgłaszający i włączony GROBID; poprawka zwróconego zgłoszenia — nie."""
        return (
            not self.kwargs.get("kod_do_edycji")
            and self.request.user.is_authenticated
            and grobid_dostepny()
        )

    def _dane_z_pdf(self):
        """Dane z pliku PDF, od którego zaczęto zgłoszenie (``PdfStartView``),
        albo ``None`` w zwykłym przebiegu."""
        if not self._ekran_pdf_dostepny():
            return None
        return self.storage.extra_data.get(const.PDF_START_KEY) or None

    def _tryb_pdf(self):
        return self._dane_z_pdf() is not None

    def _plik_z_pdf(self):
        """Plik, od którego zaczęto zgłoszenie (wpis listy plików tymczasowych)."""
        for info in self.storage.extra_data.get(self.PLIKI_EXTRA_KEY) or []:
            if info.get("z_pdf"):
                return info
        return None

    def _initial_z_pdf_rodzaj(self):
        rozpoznanie = (self._dane_z_pdf() or {}).get("rozpoznanie") or {}
        initial = {}
        if rozpoznanie.get("rodzaj"):
            initial["rodzaj"] = rozpoznanie["rodzaj"]
        if rozpoznanie.get("forma"):
            initial["forma_dostepu"] = rozpoznanie["forma"]
        return initial

    def _initial_dane(self):
        """Wartości początkowe kroku „Dane”: e-mail konta i dane z PDF."""
        initial = self._initial_z_pdf_dane()
        user = self.request.user
        if user.is_authenticated and user.email != PUSTY_ADRES_EMAIL:
            initial["email"] = user.email
        return initial

    def _initial_z_pdf_dane(self):
        """Wartości początkowe kroku „Dane” odczytane z pliku PDF."""
        dane = self._dane_z_pdf()
        if not dane:
            return {}
        initial = dict(dane.get("pola") or {})
        rodzaj = (self.get_cleaned_data_for_step("0") or {}).get("rodzaj")
        # Przy rozdziale źródłem jest książka — jej tytuł trafia do pola
        # „Wydawnictwo nadrzędne (wpisz ręcznie)”.
        if rodzaj == "ROZDZIAL" and dane.get("tytul_zrodla"):
            initial["wydawnictwo_nadrzedne_tekst"] = dane["tytul_zrodla"]
        return initial

    def _kroki_widoczne(self):
        """Kroki w kolejności, bez kroku „Dostęp”, gdy formę dostępu wybrano
        razem z rodzajem (zgłoszenie zaczęte od PDF)."""
        kroki = list(self.get_form_list())
        if self._tryb_pdf():
            kroki = [k for k in kroki if k != "1"]
        return kroki

    def _autorzy_z_pdf(self, rok):
        """Wiersze kroku „Autorzy” dla autorów z pliku PDF — z BPP i spoza
        BPP, w kolejności z pliku.

        Tylko przy nowym zgłoszeniu — przy poprawce zwróconego zgłoszenia
        krok pokazuje autorów zapisanych w zgłoszeniu.
        """
        if self.kwargs.get("kod_do_edycji"):
            return []
        pozycje = self.storage.extra_data.get(const.PDF_AUTORZY_KEY) or []
        if not pozycje:
            return []
        # Ta sama reguła co w formularzu kroku 3 (``get_form_kwargs``).
        return wiersze_autorow(
            pozycje,
            rok,
            ukryj_dane_ukrytych_autorow=not moze_wprowadzac_dane(self.request.user),
        )

    def process_step(self, form):
        if self.steps.current == "0":
            # Krok 0 przeszedł walidację (process_step woła się PO is_valid),
            # więc ALTCHA — jeśli pole było obecne — jest zweryfikowane. Marker
            # w extra_data zdejmuje pole przy rewalidacji w render_done.
            extra = self.storage.extra_data
            # Czas liczymy od rozwiązania: krok 0 wysłany bez pola captcha
            # (weryfikacja jeszcze ważna) nie przedłuża jej ważności.
            if "captcha" in form.fields:
                extra[ZGLOS_CAPTCHA_OK_KEY] = int(time.time())
            extra.setdefault(ZGLOS_PRZEBIEG_KEY, uuid.uuid4().hex)
            self.storage.extra_data = extra
            forma = form.cleaned_data.get("forma_dostepu")
            if forma:
                # Zgłoszenie zaczęte od PDF: forma dostępu wybrana razem
                # z rodzajem staje się danymi kroku 1 (``render_next_step``
                # go pomija).
                self.storage.set_step_data("1", {"1-forma_dostepu": [forma]})
        if self.steps.current == "2":
            self.request.session[const.SESSION_KEY] = form.cleaned_data.get("rok")
        return super().process_step(form)

    PLIKI_EXTRA_KEY = const.PLIKI_EXTRA_KEY

    def render_next_step(self, form, **kwargs):
        # Zgłoszenie zaczęte od PDF: po ekranie „Sprawdź dane” (rodzaj
        # i forma dostępu razem) od razu krok „Dane”.
        if (
            self.steps.current == "0"
            and self._tryb_pdf()
            and self.storage.get_step_data("1") is not None
        ):
            nowy = self.get_form(
                "2",
                data=self.storage.get_step_data("2"),
                files=self.storage.get_step_files("2"),
            )
            self.storage.current_step = "2"
            return self.render(nowy, **kwargs)
        return super().render_next_step(form, **kwargs)

    def process_step_files(self, form):
        """Utrwal WYŁĄCZNIE zwalidowane pliki kroku 2; nie oddaj nic formtoolsowi.

        formtools utrwala każdy plik zwrócony stąd do `file_storage`
        (`storage/base.py`). Oddanie mu surowego `request.FILES` (jak
        robił poprzedni override dla kroków 0/1/3/4) pozwalało botowi
        doczepić pliki pod dowolnymi kluczami do WAŻNEGO kroku 0 i
        ominąć limity. Dlatego:

        - krok ≠ „2" → return {} (żaden inny krok nie ma pól plikowych),
        - krok „2" ale pole `pliki` usunięte (forma OTWARTY) → czyścimy
          ew. tmp z wcześniejszego przejścia jako OGRANICZONY i return {},
        - inaczej → zapisujemy przefiltrowane (`_pliki_w_limicie`) pliki
          `2-pliki` do `file_storage`, metadane do extra_data, return {}.

        KRYTYCZNE: NIGDY nie rzucamy tu ValidationError — formtools woła
        `process_step_files` PO `form.is_valid()` i nic nie łapie → wyjątek
        = HTTP 500. Limity egzekwuje walidacja formularza (A2, ładny błąd);
        tu jest tylko obrona w głębi (`_pliki_w_limicie` filtruje, nie rzuca).
        """
        if self.steps.current != "2":
            return {}

        # Anti-bypass (review 2026-07, H2): pliki utrwalamy TYLKO gdy krok 0
        # (z captchą, jeśli wymagana) został realnie zaliczony — marker
        # `captcha_ok` w extra_data. formtools pozwala klientowi ustawić
        # management-form `current_step` i przeskoczyć do kroku 2 z pominięciem
        # kroku 0; bez tej bramki bot mógłby utrwalić pliki (disk-exhaustion)
        # nie rozwiązując PoW. Marker jest server-side (extra_data) — nie da
        # się go podrobić z klienta. Tu liczy się samo zaliczenie, nie jego
        # ważność: po upływie czasu nie gubimy po cichu plików człowieka,
        # a zgłoszenia i tak nie da się wysłać bez ponownej weryfikacji
        # (``render_done`` rewaliduje krok 0).
        if self._captcha_dotyczy() and not self._captcha_zaliczona():
            return {}

        # Bez pola `pliki` plików nie oczekujemy — wyczyść ew. tmp
        # z wcześniejszego przejścia, inaczej `_process_files` doczepiłoby
        # stare pliki do zgłoszenia.
        if "pliki" not in form.fields:
            self._wyczysc_tmp_pliki(zostaw_z_pdf=True)
            return {}

        files = form.files or {}
        if not hasattr(files, "getlist") and form.forma_dostepu == "OTWARTY":
            # OTWARTY: plik jest nieobowiązkowy i nie ma wymogu „pliki już
            # zapisane” — wysłanie kroku bez pliku znaczy „bez załącznika”.
            # Tmp z przejścia jako OGRANICZONY (OGRANICZONY → krok 1 →
            # OTWARTY) nie może się doczepić. Plik, od którego zaczęto
            # zgłoszenie (PDF), zostaje — jest załącznikiem przy każdej formie.
            self._wyczysc_tmp_pliki(zostaw_z_pdf=True)
        if hasattr(files, "getlist"):
            z_pdf = [p for p in [self._plik_z_pdf()] if p]
            pliki = self._pliki_w_limicie(files.getlist("2-pliki"), zajete=z_pdf)
            if not pliki and form.forma_dostepu == "OTWARTY":
                self._wyczysc_tmp_pliki(zostaw_z_pdf=True)  # jw.
            if pliki:
                # Wyczyść poprzednie tmp pliki (powrót do kroku 2).
                self._wyczysc_tmp_pliki(zostaw_z_pdf=True)
                saved = list(z_pdf)
                for f in pliki:
                    tmp_name = self.file_storage.save(f.name, f)
                    saved.append(
                        {
                            "tmp_name": tmp_name,
                            "name": f.name,
                            "content_type": (
                                getattr(f, "content_type", None) or "application/pdf"
                            ),
                            "size": f.size,
                        }
                    )
                extra = self.storage.extra_data
                extra[self.PLIKI_EXTRA_KEY] = saved
                self.storage.extra_data = extra
        # Wszystkie pliki obsłużyliśmy ręcznie — formtools nie utrwala już
        # żadnego surowego klucza z request.FILES.
        return {}

    def _pliki_w_limicie(self, pliki, zajete=()):
        """Defensywny filtr: podlista mieszcząca się w limitach. NIE rzuca.

        Odrzuca pliki > MAX_ROZMIAR_PLIKU, przycina do MAX_LICZBA_PLIKOW
        i do łącznego limitu rozmiaru (``max_laczny_rozmiar_plikow``).
        Jeśli cokolwiek odrzuci/przytnie → alarmuje przez monitoring błędów: to „nie
        powinno się zdarzyć", bo walidacja formularza (A2) już przepuściła
        dokładnie tę listę — rozjazd = błąd w warstwie walidacji.
        """
        pliki = list(pliki or [])
        w_limicie = [f for f in pliki if f.size <= MAX_ROZMIAR_PLIKU]
        odrzucone_rozmiar = len(pliki) - len(w_limicie)

        # ``zajete`` — pliki już dołączone (PDF, od którego zaczęto zgłoszenie).
        przyciete = []
        suma = sum(info.get("size") or 0 for info in zajete)
        limit_laczny = max_laczny_rozmiar_plikow()
        for f in w_limicie[: MAX_LICZBA_PLIKOW - len(zajete)]:
            if suma + f.size > limit_laczny:
                break
            suma += f.size
            przyciete.append(f)
        odrzucone_liczba = len(w_limicie) - len(przyciete)

        if odrzucone_rozmiar or odrzucone_liczba:
            capture_message(
                "process_step_files: _pliki_w_limicie odrzuciło pliki mimo"
                " że walidacja formularza (A2) je przepuściła —"
                f" odrzucone_rozmiar={odrzucone_rozmiar},"
                f" odrzucone_liczba={odrzucone_liczba}",
                level="warning",
            )
        return przyciete

    def _wyczysc_tmp_pliki(self, zostaw_z_pdf=False):
        """Usuń tymczasowe pliki z poprzedniego submita kroku 2.

        ``zostaw_z_pdf`` — nie ruszaj pliku, od którego zaczęto zgłoszenie.
        """
        extra = self.storage.extra_data
        zostaja = []
        for info in extra.get(self.PLIKI_EXTRA_KEY, []) or []:
            if zostaw_z_pdf and info.get("z_pdf"):
                zostaja.append(info)
                continue
            tmp_name = info.get("tmp_name")
            if not tmp_name:
                continue
            try:
                self.file_storage.delete(tmp_name)
            except FileNotFoundError:
                pass  # Już usunięty — nie problem
        extra[self.PLIKI_EXTRA_KEY] = zostaja
        self.storage.extra_data = extra

    def get(self, request, *args, **kwargs):
        # B3: GET na URL wizardu restartuje kreator — `super().get()` robi
        # `storage.reset()` (zeruje extra_data). Czyścimy tmp PRZED super(),
        # bo po resecie nie ma już listy `pliki_list` do skasowania → sieroty
        # w żywej sesji. `self.storage` istnieje (ustawione w dispatch);
        # pierwsze wejście (brak extra_data) → no-op, bezpieczne.
        if request.GET.get("z_pdf") and self._tryb_pdf():
            # Powrót z odczytu pliku (``PdfStartView``) — przebieg już
            # zaczęty, bez restartu: ekran „Sprawdź dane” (albo bieżący krok
            # przy odświeżeniu strony).
            return self.render(
                self.get_form(
                    data=self.storage.current_step_data,
                    files=self.storage.current_step_files,
                )
            )
        self._wyczysc_tmp_pliki()
        if self._link_poprawy_nieaktualny():
            # Link do edycji zgłoszenia, którego nie ma albo jest w koszu
            # (``objects`` kosza nie widzi) — 404 od razu, nie dopiero po
            # przejściu dwóch kroków kreatora.
            raise Http404
        # Zalogowany przy włączonym GROBID-zie zaczyna od pliku PDF; link
        # „Nie mam pliku PDF” (``?bez_pdf=1``) prowadzi do kafelków kroku 0.
        self.ekran_pdf = self._ekran_pdf_dostepny() and not request.GET.get("bez_pdf")
        return super().get(request, *args, **kwargs)

    def post(self, *args, **kwargs):
        # GlitchTip BPP-2Q: formtools bierze krok z żądania (management form)
        # i nie sprawdza, czy sesja pamięta kroki poprzednie. Krok opłat bez
        # kroku 0 kończył się ``KeyError: '4'`` (500), pozostałe renderowały
        # się bez kontekstu albo po cichu pokazywały krok 0.
        krok = self._krok_z_zadania()
        # ``None`` = brak/uszkodzony management form → 400 z formtools.
        if krok is not None and not self._krok_zgodny_ze_stanem(krok):
            return self._wroc_na_poczatek(krok)
        return super().post(*args, **kwargs)

    def _krok_z_zadania(self):
        """Krok, który obsłuży formtools — ta sama kolejność co w jego
        ``post()``: najpierw cofnięcie, potem management form."""
        cel = self.request.POST.get("wizard_goto_step")
        if cel and cel in self.get_form_list():
            return cel
        management_form = ManagementForm(self.request.POST, prefix=self.prefix)
        if not management_form.is_valid():
            return None
        return management_form.cleaned_data["current_step"]

    def _krok_zgodny_ze_stanem(self, krok):
        """Czy ``krok`` obowiązuje w tym przebiegu i sesja ma dane wszystkich
        kroków przed nim. Same dane, bez ich ważności: formtools zapisuje tylko
        kroki ważne, a na końcu i tak waliduje je ponownie."""
        for klucz in self.get_form_list():
            if klucz == krok:
                return True
            if self.storage.get_step_data(klucz) is None:
                return False
        return False

    def _link_poprawy_nieaktualny(self):
        kod_do_edycji = self.kwargs.get("kod_do_edycji")
        return bool(
            kod_do_edycji
            and not Zgloszenie_Publikacji.objects.filter(
                kod_do_edycji=kod_do_edycji
            ).exists()
        )

    def _wroc_na_poczatek(self, krok):
        """Przekieruj na początek kreatora z komunikatem.

        Stan i pliki tymczasowe zeruje GET pod tym samym adresem. Zużyty link
        do poprawy nie ma „początku” (GET → 404), a nowe zgłoszenie
        zachęcałoby do wysłania duplikatu — wtedy strona główna."""
        logger.info(
            "Kreator zgłoszeń: krok %r niezgodny ze stanem"
            " (bieżący krok w sesji: %r, zapamiętane kroki: %s)",
            krok,
            self.storage.current_step,
            [k for k in self.form_list if self.storage.get_step_data(k) is not None],
        )
        if self._link_poprawy_nieaktualny():
            messages.add_message(
                self.request, messages.WARNING, KOMUNIKAT_LINK_POPRAWY_NIEAKTUALNY
            )
            return HttpResponseRedirect("/")
        messages.add_message(self.request, messages.WARNING, KOMUNIKAT_NIEZGODNY_KROK)
        return HttpResponseRedirect(self.request.path)

    def render_done(self, form, **kwargs):
        przebieg = self.storage.extra_data.get(ZGLOS_PRZEBIEG_KEY)
        if not przebieg:
            # Kreator zaczęty przed wdrożeniem identyfikatora przebiegu.
            return self._render_done(form, **kwargs)

        # Podwójne kliknięcie „Zakończ i wyślij”: oba żądania mają ten sam stan
        # sesji, więc drugie czeka na pierwsze (blokada do końca transakcji)
        # i dostaje potwierdzenie zamiast drugiego zgłoszenia i drugiego maila.
        klucz = f"zglos_publikacje:przebieg:{przebieg}"
        with transaction.atomic():
            with connection.cursor() as cur:
                cur.execute(
                    "SELECT pg_advisory_xact_lock(%s)", [advisory_lock_id(klucz)]
                )
            # Sprawdzane w bazie: numer mógł zapamiętać przebieg wycofany przy COMMIT.
            pk = cache.get(klucz)
            zapisane = pk and Zgloszenie_Publikacji.objects.filter(pk=pk).first()
            if zapisane:
                logger.info(
                    "Kreator zgłoszeń: ponowne wysłanie zapisanego zgłoszenia %s", pk
                )
                self.storage.reset()
                return render(
                    self.request,
                    "zglos_publikacje/sukces.html",
                    {"object": zapisane},
                )
            odpowiedz = self._render_done(form, **kwargs)
            if self.zapisano:
                cache.set(klucz, self.object.pk, PAMIEC_PRZEBIEGU_SEKUNDY)
            return odpowiedz

    def _render_done(self, form, **kwargs):
        # B2: odporność na late-completion. Cleanup kasuje tmp po 24 h, a
        # sesja żyje 14 dni — user kończący wizard po > 24 h trafiłby na
        # FileNotFoundError w `_process_files` → HTTP 500. Sprawdzamy istnienie
        # PRZED wejściem w `done()`. NIE rzucamy ValidationError (`render_done`
        # woła `done()` wprost i i tak zrobi storage.reset() → 500 / reset).
        brakujace = [
            info
            for info in self.storage.extra_data.get(self.PLIKI_EXTRA_KEY, []) or []
            if not self.file_storage.exists(info["tmp_name"])
        ]
        if brakujace:
            # Kasujemy CAŁĄ listę (1 wygasły → wszystkie do ponownego wgrania)
            # — świadoma prostota.
            self._wyczysc_tmp_pliki()
            self.storage.current_step = "2"
            messages.warning(
                self.request,
                gettext("Wgrane pliki wygasły — wgraj ponownie."),
            )
            return self.render(self.get_form("2", data=self.storage.get_step_data("2")))
        if self._captcha_dotyczy() and not self._captcha_wazna():
            # Weryfikacja wygasła w trakcie wypełniania. Rewalidacja kroku 0
            # i tak by nie przeszła (pole captcha bez rozwiązania) — wracamy
            # na krok 0 z czytelnym komunikatem; dane kroków zostają w sesji.
            self.storage.current_step = "0"
            messages.warning(self.request, KOMUNIKAT_CAPTCHA_WYGASLA)
            return self.render(self.get_form("0"))
        return super().render_done(form, **kwargs)

    RODZAJ_ETYKIETY = {
        "ARTYKUL": gettext_lazy("artykuł"),
        "MONOGRAFIA": gettext_lazy("książkę / monografię"),
        "ROZDZIAL": gettext_lazy("rozdział"),
        "POZOSTALE": gettext_lazy("inną publikację"),
    }
    RODZAJ_IKONY = {
        "ARTYKUL": "📄",
        "MONOGRAFIA": "📚",
        "ROZDZIAL": "📖",
        "POZOSTALE": "📎",
    }
    FORMA_ETYKIETY = {
        "OTWARTY": gettext_lazy("w otwartym dostępie"),
        "OGRANICZONY": gettext_lazy("w ograniczonym dostępie"),
    }

    def _tytul_strony(self):
        step0 = self.get_cleaned_data_for_step("0") or {}
        rodzaj = step0.get("rodzaj")
        if not rodzaj:
            return gettext("Zgłoś publikację")

        tytul = gettext("Zgłaszasz: %(rodzaj)s") % {
            "rodzaj": self.RODZAJ_ETYKIETY.get(rodzaj, rodzaj)
        }

        step1 = self.get_cleaned_data_for_step("1") or {}
        forma = step1.get("forma_dostepu")
        if forma:
            tytul += " " + str(self.FORMA_ETYKIETY.get(forma, forma))

        return tytul

    BREADCRUMB_LABELS = {
        "0": gettext_lazy("Rodzaj"),
        "1": gettext_lazy("Dostęp"),
        "2": gettext_lazy("Dane"),
        "3": gettext_lazy("Autorzy"),
        "4": gettext_lazy("Płatności"),
    }

    def _wizard_breadcrumbs(self):
        if self.ekran_pdf:
            return [{"step": "0", "label": gettext("Plik PDF"), "current": True}]
        current = int(self.steps.current)
        tryb_pdf = self._tryb_pdf()
        breadcrumbs = []
        for i in range(current + 1):
            step_str = str(i)
            if tryb_pdf and step_str == "1":
                continue  # forma dostępu wybrana razem z rodzajem
            label = self.BREADCRUMB_LABELS.get(step_str, step_str)
            if tryb_pdf and step_str == "0":
                label = gettext("Rodzaj i dostęp")
            breadcrumbs.append(
                {"step": step_str, "label": label, "current": i == current}
            )
        return breadcrumbs

    def get_context_data(self, form, **kwargs):
        if self.request.session.get(const.SESSION_KEY):
            kwargs["rok"] = self.request.session.get(const.SESSION_KEY)
        kwargs["tytul_strony"] = self._tytul_strony()
        kwargs["wizard_breadcrumbs"] = self._wizard_breadcrumbs()
        kroki = self._kroki_widoczne()
        kwargs["numer_kroku"] = (
            kroki.index(self.steps.current) + 1 if self.steps.current in kroki else 1
        )
        kwargs["liczba_krokow"] = len(kroki)
        kwargs["poprzedni_krok"] = self.steps.prev
        kwargs["ekran_pdf"] = self.ekran_pdf
        if self.ekran_pdf:
            kwargs["pdf_start_url"] = reverse("zglos_publikacje:pdf-start")
        dane_z_pdf = self._dane_z_pdf()
        if dane_z_pdf:
            kwargs["dane_z_pdf"] = dane_z_pdf
            kwargs["plik_z_pdf"] = self._plik_z_pdf()
            if self.steps.current == "2":
                # Krok „Dostęp” pominięty — wstecz od razu do rodzaju.
                kwargs["poprzedni_krok"] = "0"
        # Add banner for all steps after step 0
        if self.steps.current != "0":
            step0 = self.get_cleaned_data_for_step("0") or {}
            rodzaj = step0.get("rodzaj")
            if rodzaj:
                rodzaj_choices = dict(
                    RodzajPublikacjiForm.base_fields["rodzaj"].choices
                )
                kwargs["wybrany_rodzaj_ikona"] = self.RODZAJ_IKONY.get(rodzaj, "")
                kwargs["wybrany_rodzaj_label"] = rodzaj_choices.get(rodzaj, rodzaj)
        # Anonim przy włączonym GROBID-zie: podpowiedź pod weryfikacją, że po
        # zalogowaniu zgłoszenie można zacząć od pliku PDF.
        kwargs["pdf_po_zalogowaniu"] = (
            not self.request.user.is_authenticated and grobid_dostepny()
        )
        # Uzupełnianie danych z PDF (GROBID) — tylko krok „Dane o publikacji”
        # i tylko dla zalogowanych (endpoint i tak odmawia anonimom).
        if (
            self.steps.current == "2"
            and self.request.user.is_authenticated
            and grobid_dostepny()
            and not dane_z_pdf
        ):
            kwargs["pdf_metadane_url"] = reverse("zglos_publikacje:pdf-metadane")
        return super().get_context_data(form, **kwargs)

    def done(self, form_list, **kwargs):
        # Atomowa rezerwacja w limicie zgłoszeń na godzinę (krok 2 sprawdza
        # limit wcześniej; to domyka wyścig równoległych żądań). Po done()
        # formtools resetuje storage, więc sprzątamy pliki tymczasowe od razu
        # i wracamy na początek kreatora z komunikatem — bez zapisu i maila.
        if not zarezerwuj_zgloszenie(self.request):
            self._wyczysc_tmp_pliki()
            messages.add_message(self.request, messages.ERROR, KOMUNIKAT_LIMIT_ZGLOSZEN)
            return HttpResponseRedirect(self.request.path)
        return self._zapisz_z_historia(form_list, **kwargs)

    def _zapisz_z_historia(self, form_list, **kwargs):
        """Zapis zgłoszenia jako wersja w historii (FD#587): nowe zgłoszenie
        i poprawka zgłaszającego (link z e-maila) to rewizje ze zgłoszonymi
        autorami i załącznikami. Przy poprawce najpierw stan sprzed zmiany —
        żeby dało się porównać, co zgłaszający zmienił."""
        nowe = self.object is None
        # Jedna transakcja na zgłoszenie i jego historię: gdyby zapis wersji
        # się nie udał, nie zostanie zgłoszenie bez historii ani wysłany
        # e-mail (``on_commit``) — zgłaszający zobaczy błąd i nic nie
        # zostanie zapisane (bez duplikatów przy ponownej próbie).
        with transaction.atomic():
            return self._zapisz_w_transakcji(nowe, form_list, **kwargs)

    def _zapisz_w_transakcji(self, nowe, form_list, **kwargs):
        import reversion

        from bpp.wersjonowanie import zapewnij_wersje_poczatkowa

        if not nowe:
            zapewnij_wersje_poczatkowa(self.object)
        odpowiedz = self._zapisz_zgloszenie(form_list, **kwargs)
        # Wersja PO zapisie (osobny, kolejny blok reversion, a nie rewizja
        # wokół zapisu): zapis zgłoszenia sam zapisuje historię innych
        # rekordów (np. dyscyplina autora), a bloki reversion nie mogą się
        # zagnieżdżać.
        with reversion.create_revision():
            reversion.add_to_revision(
                Zgloszenie_Publikacji.objects.get(pk=self.object.pk)
            )
            if self.request.user.is_authenticated:
                reversion.set_user(self.request.user)
            reversion.set_comment(
                (
                    "Zgłoszono publikację przez formularz na stronie"
                    if nowe
                    else "Zgłaszający poprawił zgłoszenie (link z e-maila)"
                )
                + f" (zgłaszający: {self.object.email})."
            )
        self.zapisano = True
        return odpowiedz

    @transaction.atomic
    def _zapisz_zgloszenie(self, form_list, **kwargs):
        form_list = list(form_list)

        # Krok 0: rodzaj publikacji
        rodzaj_str = form_list[0].cleaned_data["rodzaj"]
        rodzaj_model = RODZAJ_FORM_TO_MODEL[rodzaj_str]

        # Krok 1: forma dostępu
        forma_str = form_list[1].cleaned_data["forma_dostepu"]
        forma_model = FORMA_DOSTEPU_FORM_TO_MODEL[forma_str]

        # Krok 2: dane publikacji
        dane = form_list[2].cleaned_data

        # Krok 3: autorzy (zawsze indeks 3)
        autorzy_formset = form_list[3]

        # Krok 4: opłaty (opcjonalnie)
        oplaty = {}
        if len(form_list) > 4:
            oplaty = form_list[4].cleaned_data

        # Utwórz lub aktualizuj obiekt
        if self.object is None:
            self.object = Zgloszenie_Publikacji(
                status=Zgloszenie_Publikacji.Statusy.NOWY
            )
        else:
            self.object.status = Zgloszenie_Publikacji.Statusy.PO_ZMIANACH
            self.object.kod_do_edycji = None
            self.object.przyczyna_zwrotu = ""

        # Ustaw rodzaj i formę dostępu
        self.object.rodzaj_zglaszanej_publikacji = rodzaj_model
        self.object.forma_dostepu = forma_model

        # Ustaw pola z formularza danych
        for field in [
            "tytul_oryginalny",
            "rok",
            "email",
            "strona_www",
        ]:
            if field in dane:
                setattr(self.object, field, dane[field])

        # Zgoda na publikację
        zgoda = dane.get("zgoda_na_publikacje_pelnego_tekstu")
        if zgoda is not None:
            self.object.zgoda_na_publikacje_pelnego_tekstu = zgoda

        # Wydawca (z QSS autocomplete)
        self._set_wydawca(dane)

        # Wydawnictwo nadrzędne (z QSS autocomplete)
        self._set_wydawnictwo_nadrzedne(dane)

        # Opłaty
        for field, value in oplaty.items():
            setattr(self.object, field, value)

        if self.request.user.is_authenticated and self.object.utworzyl_id is None:
            self.object.utworzyl = self.request.user

        # FD 669: maile do zgłaszającego idą w języku strony, na której
        # złożył (albo poprawił) zgłoszenie.
        self.object.ustaw_jezyk_z_biezacego()

        if self.object.tytul_oryginalny:
            self.object.tytul_oryginalny = normalize_tytul_publikacji(
                self.object.tytul_oryginalny
            )

        self.object.save()

        # Obsługa plików (wiele plików)
        self._process_files(dane)

        # Autorzy
        typ_odpowiedzialnosci = Typ_Odpowiedzialnosci.objects.filter(
            typ_ogolny=TO_AUTOR
        ).first()

        if typ_odpowiedzialnosci is None:
            raise ValidationError(
                "Nie można utworzyć danych -- w systemie nie"
                " jest skonfigurowany żaden typ"
                " odpowiedzialnosci z typem ogólnym = autor."
            )

        _process_autorzy_formset(autorzy_formset, self.object, typ_odpowiedzialnosci)

        transaction.on_commit(
            lambda: _send_notification_email(self.object, self.request)
        )
        # Mantis 1288: potwierdzenie odbioru dla zgłaszającego.
        po_poprawkach = self.object.status == Zgloszenie_Publikacji.Statusy.PO_ZMIANACH
        transaction.on_commit(
            lambda: wyslij_potwierdzenie_odbioru(
                self.object, self.request.get_host(), po_poprawkach=po_poprawkach
            )
        )

        return render(
            self.request,
            "zglos_publikacje/sukces.html",
            {
                "form_data": [form.cleaned_data for form in form_list],
                "object": self.object,
            },
        )

    def _set_wydawca(self, dane):
        """Ustaw pola wydawcy na podstawie danych z formularza."""
        if "wydawca" not in dane and "wydawca_zgloszenia" not in dane:
            return
        # Reset
        self.object.wydawca_bpp = None
        self.object.wydawca_pbn = None
        self.object.wydawca_zgloszenia = ""

        wydawca_val = dane.get("wydawca")
        if wydawca_val:
            instance, ct = _resolve_qss_value(wydawca_val)
            if isinstance(instance, Wydawca):
                self.object.wydawca_bpp = instance
                self.object.wydawca_zgloszenia = instance.nazwa
            elif isinstance(instance, PBN_Publisher):
                self.object.wydawca_pbn = instance
                self.object.wydawca_zgloszenia = instance.publisherName

        # Freetext fallback
        wydawca_tekst = dane.get("wydawca_zgloszenia", "").strip()
        if wydawca_tekst and not self.object.wydawca_zgloszenia:
            self.object.wydawca_zgloszenia = wydawca_tekst

    def _set_wydawnictwo_nadrzedne(self, dane):
        """Ustaw pola wyd. nadrzędnego z formularza."""
        # Reset
        self.object.wydawnictwo_nadrzedne_bpp = None
        self.object.wydawnictwo_nadrzedne_pbn = None
        self.object.wydawnictwo_nadrzedne_tekst = ""

        wn_val = dane.get("wydawnictwo_nadrzedne")
        if wn_val:
            instance, ct = _resolve_qss_value(wn_val)
            if isinstance(instance, Wydawnictwo_Zwarte):
                self.object.wydawnictwo_nadrzedne_bpp = instance
                self.object.wydawnictwo_nadrzedne_tekst = instance.tytul_oryginalny
            elif isinstance(instance, PBN_Publication):
                self.object.wydawnictwo_nadrzedne_pbn = instance
                self.object.wydawnictwo_nadrzedne_tekst = instance.title

        # Freetext fallback
        wn_tekst = dane.get("wydawnictwo_nadrzedne_tekst", "").strip()
        if wn_tekst and not self.object.wydawnictwo_nadrzedne_tekst:
            self.object.wydawnictwo_nadrzedne_tekst = wn_tekst

    def _process_files(self, dane):
        """Obsługa wielu plików PDF.

        Pliki zapisaliśmy w `process_step_files` do `file_storage`,
        a metadane wylądowały w `storage.extra_data[PLIKI_EXTRA_KEY]`.
        Tu odczytujemy listę i tworzymy dla każdego elementu rekord
        `Zgloszenie_Publikacji_Zalacznik`.

        Fallback do `dane["pliki"]` zostawiony dla scenariuszy
        z jednym plikiem (formtools storage trzyma jeden plik per
        klucz pola, więc to nigdy nie zwróci więcej niż jednego).
        """
        from django.core.files.uploadedfile import SimpleUploadedFile

        pliki_list = self.storage.extra_data.get(self.PLIKI_EXTRA_KEY) or []

        if pliki_list:
            for idx, info in enumerate(pliki_list):
                with self.file_storage.open(info["tmp_name"]) as fh:
                    content = fh.read()
                upload = SimpleUploadedFile(info["name"], content, info["content_type"])
                Zgloszenie_Publikacji_Zalacznik.objects.create(
                    zgloszenie=self.object,
                    plik=upload,
                    oryginalna_nazwa_pliku=skroc_nazwe_pliku(info["name"]),
                    kolejnosc=idx,
                )
            # Sprzątamy tmp pliki po przeniesieniu do permanent storage
            self._wyczysc_tmp_pliki()
            return

        # Fallback: pojedynczy plik z formtools storage
        files = dane.get("pliki") or []
        if not isinstance(files, list):
            files = [files]
        for idx, uploaded_file in enumerate(files):
            Zgloszenie_Publikacji_Zalacznik.objects.create(
                zgloszenie=self.object,
                plik=uploaded_file,
                oryginalna_nazwa_pliku=skroc_nazwe_pliku(uploaded_file.name),
                kolejnosc=idx,
            )
