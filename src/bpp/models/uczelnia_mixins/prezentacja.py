"""Uczelnia: co widać na stronach publicznych, w formularzach i na wydrukach."""

from django.db import models
from django.utils import translation
from tinymce.models import HTMLField

from bpp.const import GR_RAPORTY_WYSWIETLANIE
from bpp.models.fields import OpcjaWyswietlaniaField


class TypZnaczkaAltmetric(models.TextChoices):
    """Warianty znaczka Altmetric (atrybut ``data-badge-type``).

    Lista wg https://docs.altmetric.com/badges/customizations/. ``badge`` nie
    jest wartością Altmetric — oznacza znaczek domyślny (bez atrybutu
    ``data-badge-type``), poziomy z wynikiem; zostaje pod tym kluczem, żeby
    nie przepisywać zapisanych ustawień."""

    DONUT = "donut", "Mały „pączek” (64×64 px)"
    MEDIUM_DONUT = "medium-donut", "Średni „pączek” (120×120 px)"
    LARGE_DONUT = "large-donut", "Duży „pączek” (180×180 px)"
    BADGE = "badge", "Poziomy znaczek z wynikiem (88×18 px)"
    TYP_1 = "1", "Wąski znaczek z wynikiem (110×20 px)"
    TYP_4 = "4", "Mały znaczek z wynikiem (85×15 px)"
    BAR = "bar", "Kolorowy pasek bez wyniku (100×15 px)"
    MEDIUM_BAR = "medium-bar", "Średni kolorowy pasek bez wyniku (120×18 px)"
    LARGE_BAR = "large-bar", "Duży kolorowy pasek (180×27 px)"
    TEXT = "text", "Sam tekst z wynikiem (link w kroju strony)"


class WygladPlumX(models.TextChoices):
    """Warianty widżetu PlumX (atrybut ``display`` elementu ``plumx-widget``;
    wartości odczytane ze skryptu ``plumx-widget.js``)."""

    PLUMPRINT = "plumprint", "Kwiatek „Plum Print”, szczegóły po najechaniu"
    BADGE = "badge", "Mały znaczek"
    SUMMARY = "summary", "Podsumowanie z liczbami w kategoriach"
    DETAILS = "details", "Pełna lista metryk"


class UczelniaPrezentacjaMixin(models.Model):
    """Opcje „pokazuj…”/„wymagaj…” oraz sprawdzanie, kto co może zobaczyć."""

    ranking_autorow_rozbij_domyslnie = models.BooleanField(
        'Zaznacz domyślnie "Rozbij punktację na jednostki i wydziały" dla rankingu autorów',
        default=False,
    )

    pokazuj_punktacje_wewnetrzna = models.BooleanField(
        "Pokazuj punktację wewnętrzną na stronie rekordu", default=True
    )
    pokazuj_index_copernicus = models.BooleanField(
        "Pokazuj Index Copernicus na stronie rekordu", default=True
    )
    pokazuj_punktacja_snip = models.BooleanField(
        "Pokazuj punktację SNIP na stronie rekordu", default=True
    )
    pokazuj_altmetric = models.BooleanField(
        "Pokazuj znaczek Altmetric na stronie rekordu",
        default=False,
        help_text="Znaczek Altmetric pokazuje, ile uwagi publikacja zebrała "
        "poza światem nauki (media, blogi, Wikipedia, dokumenty polityczne, "
        "sieci społecznościowe). Widoczny tylko przy rekordach z DOI lub "
        "identyfikatorem PubMed i tylko wtedy, gdy Altmetric zna jakieś "
        "wzmianki. UWAGA: znaczek ładuje skrypt i dane z serwerów Altmetric, "
        "więc przeglądarka odwiedzającego łączy się z firmą trzecią "
        "(adres IP, adres oglądanej strony).",
    )
    altmetric_typ_znaczka = models.CharField(
        "Wygląd znaczka Altmetric",
        max_length=20,
        choices=TypZnaczkaAltmetric.choices,
        default=TypZnaczkaAltmetric.DONUT,
    )
    pokazuj_dimensions = models.BooleanField(
        "Pokazuj znaczek Dimensions na stronie rekordu",
        default=False,
        help_text="Znaczek Dimensions (Digital Science) pokazuje liczbę "
        "cytowań publikacji w bazie Dimensions. Widoczny tylko przy rekordach "
        "z DOI i tylko wtedy, gdy Dimensions zna jakieś cytowania. Instytucja "
        "powinna się zarejestrować w Dimensions (bezpłatnie dla uczelni, na "
        "otwartych, niekomercyjnych stronach). UWAGA: dane pobiera przeglądarka "
        "odwiedzającego z serwerów Dimensions (adres IP, adres oglądanej "
        "strony trafiają do firmy trzeciej).",
    )
    pokazuj_plumx = models.BooleanField(
        "Pokazuj znaczek PlumX na stronie rekordu",
        default=False,
        help_text="Znaczek PlumX (Elsevier, „Plum Print”) pokazuje użycie, "
        "zapisy, wzmianki, media społecznościowe i cytowania publikacji. "
        "Widoczny tylko przy rekordach z DOI i tylko wtedy, gdy PlumX ma dla "
        "nich dane. Warunki Elsevier nie pozwalają na użycie komercyjne. "
        "UWAGA: dane pobiera przeglądarka odwiedzającego z serwerów Elsevier "
        "(adres IP, adres oglądanej strony trafiają do firmy trzeciej).",
    )
    plumx_wyglad = models.CharField(
        "Wygląd znaczka PlumX",
        max_length=20,
        choices=WygladPlumX.choices,
        default=WygladPlumX.PLUMPRINT,
    )
    pokazuj_scite = models.BooleanField(
        "Pokazuj znaczek scite na stronie rekordu",
        default=False,
        help_text="Znaczek scite (Smart Citations) pokazuje, ile cytowań "
        "publikację potwierdza, ile jej przeczy, a ile tylko o niej wspomina. "
        "Widoczny tylko przy rekordach z DOI, które scite cytuje. scite "
        "udostępnia znaczek bezpłatnie do użytku osobistego; instytucja "
        "powinna przed włączeniem skontaktować się ze scite (patrz "
        "dokumentacja). UWAGA: dane pobiera przeglądarka odwiedzającego "
        "z serwerów scite (adres IP, adres oglądanej strony trafiają do firmy "
        "trzeciej).",
    )
    zwijaj_dlugie_listy_autorow = models.BooleanField(
        "Zwijaj długie listy autorów na stronie rekordu",
        default=True,
        help_text="Gdy lista autorów publikacji przekracza 25 nazwisk, "
        "domyślnie zwijaj ją na stronie rekordu (widoczni pierwsi autorzy "
        "oraz autorzy z naszej uczelni; resztę użytkownik rozwija "
        "przyciskiem). Ustawienie domyślne dla całej uczelni — zalogowany "
        "użytkownik może je nadpisać we własnym profilu.",
    )
    pokazuj_status_korekty = OpcjaWyswietlaniaField(
        "Pokazuj status korekty na stronie rekordu",
    )

    pokazuj_ranking_autorow = OpcjaWyswietlaniaField(
        "Pokazuj ranking autorów",
    )

    ranking_autorow_bez_kol_naukowych = models.BooleanField(
        "Ranking autorów bez kół naukowych", default=True
    )

    pokazuj_praca_recenzowana = OpcjaWyswietlaniaField(
        'Pokazuj opcję "Praca recenzowana"'
    )

    pokazuj_formularz_zglaszania_publikacji = OpcjaWyswietlaniaField(
        "Pokazuj opcję 'Zgłoś nową publikację'",
        help_text="Czy pokazywać formularz zgłaszania publikacji?",
    )

    wymagaj_logowania_zglos_publikacje = models.BooleanField(
        "Wymagaj zalogowania użytkownika dla formularza zgłaszania publikacji",
        default=False,
        help_text="Jeśli zaznaczone, użytkownik musi się zalogować przed zgłoszeniem publikacji, "
        "niezależnie od ustawienia widoczności przycisku 'Zgłoś nową publikację'. "
        "Niezalogowani użytkownicy zostaną przekierowani na stronę logowania.",
    )

    pokazuj_formularz_zglaszania_osiagniec_artystycznych = OpcjaWyswietlaniaField(
        "Pokazuj opcję 'Zgłoś osiągnięcie artystyczne'",
        default=OpcjaWyswietlaniaField.POKAZUJ_NIGDY,
        help_text="Czy pokazywać przycisk i pozycję menu „Zgłoś osiągnięcie "
        "artystyczne”? Sam formularz zawsze wymaga zalogowania; zgłoszenie "
        "trafia do akceptacji redaktora.",
    )

    zakladki_w_formularzach_edycji = models.BooleanField(
        "Formularze edycji publikacji podzielone na zakładki",
        default=True,
        help_text="Formularze edycji publikacji w module redagowania "
        "(wydawnictwa ciągłe i zwarte, patenty, prace doktorskie "
        "i habilitacyjne) są podzielone na zakładki (Opis, Autorzy, "
        "Punktacja…). Odznacz, by pokazywać wszystkie sekcje na jednej "
        "stronie, jak dawniej. Ustawienie domyślne dla całej uczelni — "
        "użytkownik może je nadpisać we własnym profilu.",
    )
    domyslnie_afiliuje = models.BooleanField(
        "Domyślnie zaznaczaj, że autor afiliuje",
        help_text="""Przy powiązaniach autor + wydawnictwo, zaznaczaj domyślnie,
        że autor afiliuje do jednostki, która jest wpisywana.""",
        default=True,
    )

    nowy_autor_z_formularza_pokazuj = models.BooleanField(
        "Nowy autor tworzony przez autocomplete jest widoczny",
        help_text="""Gdy zaznaczone, autorzy tworzeni automatycznie przez formularze z rozwijaną listą wyboru
        (autocomplete) będą widoczni na stronach jednostek oraz w rankingach
        (pola 'Pokazuj na stronie jednostki' i 'Pokazuj w rankingu'). Gdy odznaczone (domyślnie), nowi autorzy będą ukryci.""",
        default=False,
    )

    pokazuj_liczbe_cytowan_w_rankingu = OpcjaWyswietlaniaField(
        "Pokazuj liczbę cytowań w rankingu"
    )

    pokazuj_liczbe_cytowan_na_stronie_autora = OpcjaWyswietlaniaField(
        "Pokazuj liczbę cytowań na podstronie autora",
        help_text="""Liczba cytowań będzie wyświetlana, gdy większa od 0""",
    )

    pokazuj_telefony = OpcjaWyswietlaniaField(
        "Pokazuj numery telefonów autorów",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
        help_text="Dotyczy telefonu autora i telefonu autora w jednostce na "
        "stronie autora (to dane osobowe). Ogólny telefon jednostki jest "
        "widoczny na stronie jednostki zawsze.",
    )

    pokazuj_tabele_slotow_na_stronie_rekordu = OpcjaWyswietlaniaField(
        "Pokazuj tabelę slotów na stronie rekordu",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    # FD#707: kolejność i widoczność linków w karcie „Linki zewnętrzne”.
    kolejnosc_linkow_zewnetrznych = models.JSONField(
        "Kolejność linków zewnętrznych",
        blank=True,
        null=True,
        default=None,
        help_text="Kolejność i widoczność linków w karcie „Linki zewnętrzne” "
        "na stronie pracy. Puste = kolejność domyślna (repozytorium, DOI, "
        "strona WWW, surowe dane badawcze, PubMed, PMC, profil instytucji, PBN).",
    )

    etykieta_linku_repozytorium = models.CharField(
        "Etykieta linku do repozytorium",
        max_length=100,
        blank=True,
        default="",
        help_text="Nazwa linku do rekordu w repozytorium tej uczelni na "
        "stronie pracy, np. „Repozytorium eRIKA”. Puste = „Repozytorium "
        "DSpace”.",
    )

    podpis_linku_repozytorium = models.CharField(
        "Podpis pod etykietą linku do repozytorium",
        max_length=200,
        blank=True,
        default="",
        help_text="Tekst pod etykietą linku do repozytorium, np. nazwa "
        "repozytorium. Puste = nazwa uczelni.",
    )

    uklad_profilu_autora = models.JSONField(
        "Układ profilu autora",
        blank=True,
        null=True,
        default=None,
        help_text="Kolejność, kolumna, widoczność i limity sekcji podstrony "
        "autora (globalnie dla całej uczelni). Lista pozycji "
        '{"klucz", "kolumna", "widoczna", "limit"}. Puste = układ domyślny.',
    )

    # FD#708: kolejność i widoczność identyfikatorów (ORCID, PBN, WoS, Most
    # Wiedzy, …) na stronie autora — lista ``{"pk", "widoczny"}`` typów
    # z ``Typ_Identyfikatora_Autora`` (format: ``parsuj_kolejnosc``).
    kolejnosc_identyfikatorow_autora = models.JSONField(
        "Kolejność identyfikatorów na stronie autora",
        blank=True,
        null=True,
        default=None,
        help_text="Puste = kolejność ze słownika „Typy identyfikatorów "
        "autorów”, wszystkie widoczne. Gdy uczelnia ma własne ustawienie "
        "(kolejność, schowane identyfikatory), ono wygrywa; typy dodane "
        "później trafiają na koniec.",
    )

    # FD#698: uczelnie z niepełnymi danymi historycznymi chcą ukryć część
    # informacji na podstronie autora. Domyślnie „zawsze” = zachowanie
    # sprzed wprowadzenia opcji.
    pokazuj_historie_zatrudnienia_na_stronie_autora = OpcjaWyswietlaniaField(
        "Pokazuj historię zatrudnienia na podstronie autora",
        help_text="Sekcja „Historia zatrudnienia” w karcie afiliacji. Przy "
        "jednym miejscu zatrudnienia sekcji i tak nie ma — jednostkę widać "
        "w „Aktualna jednostka”.",
    )

    pokazuj_metryki_na_stronie_autora = OpcjaWyswietlaniaField(
        "Pokazuj metryki ewaluacyjne na podstronie autora",
        help_text="Przyciski „Metryka dla …” w sekcji „Metryki ewaluacyjne”. "
        "Niezależnie od tej opcji widzą je tylko osoby z uprawnieniami do "
        "ewaluacji i sam autor — opcja może je wyłącznie dodatkowo ukryć. "
        "„zawsze” = dotychczasowe zachowanie.",
    )

    pokazuj_raport_autora_za_4_lata = OpcjaWyswietlaniaField(
        "Pokazuj przycisk „Raport za ostatnie 4 lata” na podstronie autora",
        help_text="Przycisk w sekcji „Raport autora”. Pozostałe przyciski "
        "(raport za bieżący rok, raport szczegółowy) zostają.",
    )

    komunikat_strony_glownej = HTMLField(
        "Komunikat na stronie głównej",
        blank=True,
        default="",
        help_text="Wyróżniona ramka z tym tekstem pod tytułem strony głównej, "
        "widoczna dla wszystkich, np. „Baza jest uzupełniana — dane sprzed "
        "2026 r. nie są kompletne.” Puste = brak komunikatu.",
    )
    komunikat_strony_glownej_en = HTMLField(
        "Komunikat na stronie głównej po angielsku",
        blank=True,
        default="",
        help_text="Komunikat w angielskiej wersji strony głównej. Puste = "
        "komunikat polski (o ile jest).",
    )

    pokazuj_raport_slotow_autor = OpcjaWyswietlaniaField(
        "Pokazuj raport slotów - autor",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    pokazuj_raport_slotow_zerowy = OpcjaWyswietlaniaField(
        "Pokazuj raport slotów zerowy",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    pokazuj_raport_slotow_uczelnia = OpcjaWyswietlaniaField(
        "Pokazuj raport slotów - uczelnia",
        default=OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM,
    )

    wymagaj_informacji_o_oplatach = models.BooleanField(
        "Wymagaj informacji o opłatach (legacy)",
        default=True,
        help_text=(
            "LEGACY: używaj pól wymagaj_oplatach_* poniżej."
            " To pole zachowane dla kompatybilności."
        ),
    )

    wymagaj_oplatach_artykul = models.BooleanField(
        "Wymagaj informacji o opłatach: artykuł",
        default=True,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za artykuły naukowe."
        ),
    )
    wymagaj_oplatach_monografia = models.BooleanField(
        "Wymagaj informacji o opłatach: monografia",
        default=True,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za monografie."
        ),
    )
    wymagaj_oplatach_rozdzial = models.BooleanField(
        "Wymagaj informacji o opłatach: rozdział",
        default=False,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za rozdziały."
        ),
    )
    wymagaj_oplatach_inne = models.BooleanField(
        "Wymagaj informacji o opłatach: inne",
        default=False,
        help_text=(
            "Gdy zaznaczone, formularz zgłaszania publikacji"
            " będzie pytać o opłaty za pozostałe publikacje."
        ),
    )

    wydruk_logo = models.BooleanField("Pokazuj logo na wydrukach", default=False)

    wydruk_logo_szerokosc = models.SmallIntegerField(
        "Szerokość logo na wydrukach",
        default=250,
        help_text="Podaj wartość w pikselach. Wysokość zostanie przeskalowana"
        " proporcjonalnie. ",
    )

    wydruk_parametry_zapytania = models.BooleanField(
        "Pokazuj parametry zapytania na wydrukach", default=True
    )

    wyszukiwanie_rekordy_na_strone_anonim = models.SmallIntegerField(
        "Ilość rekordów na stronę - anonim",
        default=2000,
        help_text="Ilość rekordów w wyszukiwaniu powyżej której znika opcja"
        '"Pokaż wszystkie" i "Drukuj" dla użytkownika anonimowego. '
        "Nie jest zalecane ustawianie powyżej 2000. ",
    )

    wyszukiwanie_rekordy_na_strone_zalogowany = models.SmallIntegerField(
        "Ilość rekordów na stronę - zalogowany",
        default=10000,
        help_text="Ilość rekordów w wyszukiwaniu powyżej której znika opcja"
        '"Pokaż wszystkie" i "Drukuj" dla użytkownika zalogowanego. '
        "Nie jest zalecane ustawianie powyżej 10000. ",
    )

    podpowiadaj_dyscypliny = models.BooleanField(
        default=True,
        help_text="""W sytuacji gdy to pole ma wartość "PRAWDA", system będzie podpowiadał dyscyplinę
        naukową dla powiązania rekordu wydawnictwa i autora w sytuacji, gdy autor ma na dany rok
        określoną tylko jedną dyscyplinę. W sytuacji przypisania dla autora dwóch dyscyplin na dany rok,
        pożądaną dyscyplinę będzie trzeba wybrać ręcznie, niezależnie od ustawienia tego pola. """,
    )

    dopisuj_dyscypliny_w_imporcie_prac = models.BooleanField(
        "Importer prac: dopisuj autorom brakujące dyscypliny",
        default=True,
        help_text="Dotyczy importera publikacji (moduł redagowania). Gdy "
        "zaznaczone: autor uczelni bez przypisanej dyscypliny na rok pracy "
        "dostaje w oknie edycji autora podpowiedź dyscypliny (z "
        "wcześniejszego roku albo typowe dla uczelni), a przy tworzeniu "
        "rekordu importer przypisuje mu wybraną dyscyplinę na ten rok (wpis "
        "w historii autora). Gdy odznaczone: importer nie zmienia dyscyplin "
        "autorów — można wybrać tylko dyscyplinę już przypisaną autorowi na "
        "rok pracy, a dyscypliny ze zgłoszenia i z oświadczeń w PBN dla "
        "autora bez przypisania są pomijane. Pracy z autorem, który ma "
        "wybraną dyscyplinę bez przypisania na rok, nie da się utworzyć.",
    )

    dopisuj_dyscypliny_w_zgloszeniach = models.BooleanField(
        "Formularz zgłaszania prac: podpowiadaj dyscypliny autorom bez przypisania",
        default=True,
        help_text="Dotyczy publicznego formularza zgłaszania publikacji. Gdy "
        "zaznaczone: dla autora uczelni bez przypisanej dyscypliny na rok "
        "publikacji lista podpowiada jego dyscypliny z wcześniejszego roku "
        "(albo typowe dla uczelni), a zgłaszający może wybrać jedną z nich "
        "jako propozycję dla redakcji. Gdy odznaczone: formularz przyjmuje "
        "wyłącznie dyscyplinę przypisaną autorowi na rok publikacji; autorowi "
        "bez przypisania pole dyscypliny zostaje puste. Zgłoszenie samo nigdy "
        "nie zmienia dyscyplin autora — przypisanie zakłada importer prac "
        "(patrz ustawienie powyżej).",
    )

    sortuj_jednostki_alfabetycznie = models.BooleanField(
        default=True,
        help_text="""Jeżeli ustawione na 'FAŁSZ', sortowanie jednostek będzie odbywało się ręcznie
        tzn za pomocą ustalonej przez administratora systemu kolejności. """,
    )

    class Meta:
        abstract = True

    @property
    def komunikat_strony_glownej_wyswietlany(self):
        """Komunikat strony głównej w języku strony; po angielsku wersja
        angielska, a bez niej polska (FD 669)."""
        if translation.get_language() == "en" and self.komunikat_strony_glownej_en:
            return self.komunikat_strony_glownej_en
        return self.komunikat_strony_glownej

    def ukryte_statusy(self, dla_funkcji: str) -> list[int]:
        """
        :param dla_funkcji: nazwa kanału (pola :class:`Ukryj_Status_Korekty`):
            "multiwyszukiwarka", "podglad", "raporty", "rankingi", "sloty",
            "api" (REST API JSON oraz OAI-PMH dla Primo) albo "cerif"
            (eksport CERIF/OpenAIRE)
        :return: lista numerów PK obiektów :class:`bpp.models.system.Status_Korekty`
        """
        return self.ukryj_status_korekty_set.filter(**{dla_funkcji: True}).values_list(
            "status_korekty", flat=True
        )

    def _sprawdz_uprawnienie_zalogowany(self, request, ignoruj_grupe):
        """Helper method to check permissions for logged-in users."""
        if request.user.is_anonymous:
            return False

        if request.user.is_superuser:
            return True

        if str(ignoruj_grupe) != "ignoruj_grupe":
            return request.user.groups.filter(name=GR_RAPORTY_WYSWIETLANIE).exists()

        return True

    def sprawdz_uprawnienie(self, attr, request, ignoruj_grupe=None):
        res = getattr(self, f"pokazuj_{attr}")

        if res == OpcjaWyswietlaniaField.POKAZUJ_ZAWSZE:
            return True

        if res == OpcjaWyswietlaniaField.POKAZUJ_ZALOGOWANYM:
            return self._sprawdz_uprawnienie_zalogowany(request, ignoruj_grupe)

        if res == OpcjaWyswietlaniaField.POKAZUJ_GDY_W_ZESPOLE:
            return not request.user.is_anonymous and request.user.is_staff

        if res == OpcjaWyswietlaniaField.POKAZUJ_NIGDY:
            return False

        raise NotImplementedError()
