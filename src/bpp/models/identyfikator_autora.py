"""Identyfikatory autora w serwisach zewnętrznych definiowanych w słowniku
(FD#708): Web of Science, Scopus, Google Scholar, profil w portalu uczelni,
Ludzie Nauki, Most Wiedzy, OpenAlex, ResearchGate i kolejne, które
administrator doda sam.

Szablon adresu ma znacznik ``{id}``, w który wstawiamy identyfikator, np.
``https://mostwiedzy.pl/pl/{id}`` albo — w parametrze zapytania —
``https://scholar.google.com/citations?user={id}``. Użytkownik może wkleić
cały adres profilu: jeśli pasuje do szablonu, zapisujemy sam identyfikator,
a jeśli nie pasuje (serwis zmienił adresy, szablon jest pusty) — zapisujemy
adres w całości i linkujemy do niego wprost.

Słownik ma też wpisy **systemowe** (``klucz_systemowy``): ORCID, PBN, numer
w systemie kadrowym i BPP ID. Ich wartości są w polach ``Autor`` (system
z nich korzysta: integracja z PBN, ORCID, import pracowników), a wpis
w słowniku służy tylko do ustalenia etykiety i kolejności na stronie autora.
Wpisów systemowych nie da się usunąć ani przypisać autorowi ręcznie.

Kolejność wyświetlania: przeciąganie na liście słownika (``kolejnosc``),
chyba że uczelnia zapisała własną
(``Uczelnia.kolejnosc_identyfikatorow_autora``) — wtedy ta wygrywa
(``typy_w_kolejnosci``). Uczelnia może też schować wybrane identyfikatory
(także systemowe) ze stron autorów.

Format zapisu uczelni: lista ``{"pk": int, "widoczny": bool}``. Starszy
zapis — sama lista ``pk`` — oznacza, że wszystkie są widoczne.
"""

import re
import unicodedata
from urllib.parse import parse_qsl, quote, unquote, urlsplit

from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.db.models import CASCADE, PROTECT

from bpp.models.autor import Autor

__all__ = [
    "Typ_Identyfikatora_Autora",
    "Identyfikator_Autora",
    "typy_w_kolejnosci",
    "uloz_typy",
    "parsuj_kolejnosc",
]

ZNACZNIK_ID = "{id}"

KLUCZ_ORCID = "orcid"
KLUCZ_PBN = "pbn"
KLUCZ_SYSTEM_KADROWY = "system_kadrowy"
KLUCZ_BPP_ID = "bpp_id"

#: Nazwy wpisów systemowych; kolejność jak na stronie autora sprzed FD#708.
NAZWY_SYSTEMOWE = {
    KLUCZ_ORCID: "ORCID",
    KLUCZ_PBN: "PBN",
    KLUCZ_SYSTEM_KADROWY: "System kadrowy",
    KLUCZ_BPP_ID: "BPP ID",
}
#: Wpisy systemowe odtwarzane na początku listy (reszta trafia na koniec).
NA_POCZATKU = (KLUCZ_ORCID, KLUCZ_PBN)

KLUCZE_SYSTEMOWE = (
    (KLUCZ_ORCID, "ORCID (pole autora)"),
    (KLUCZ_PBN, "PBN / POL-on (pole autora)"),
    (KLUCZ_SYSTEM_KADROWY, "System kadrowy (pole autora, tylko dla zalogowanych)"),
    (KLUCZ_BPP_ID, "BPP ID (numer autora w BPP)"),
)

_ADRES_WWW = re.compile(r"^https?://", re.IGNORECASE)


def ma_znaki_sterujace(wartosc):
    """Znaki sterujące (NUL, nowa linia, tabulator, C1…) — PostgreSQL nie
    przyjmuje NUL w polu tekstowym, a reszta nie ma sensu w identyfikatorze."""
    return any(unicodedata.category(znak) == "Cc" for znak in wartosc or "")


def odkoduj(wartosc):
    """``przemys%C5%82aw`` → ``przemysław``. Wartość zostaje bez zmian, gdy:

    - po odkodowaniu zostaje ``%`` — kolejne zapisy dekodowałyby dalej
      (``%2525`` → ``%25`` → ``%``),
    - bajty nie są poprawnym UTF-8 (``%B3`` z Latin-2, ``%FF``) — ``unquote``
      zamieniłby je na „�” i oryginału nie dałoby się odtworzyć,
    - odkodowana zawiera znaki sterujące (``%00``) — taką wartość odrzuca
      walidacja (``waliduj_wartosc``)."""
    try:
        odkodowana = unquote(wartosc, errors="strict")
    except UnicodeDecodeError:
        return wartosc
    if "%" in odkodowana or ma_znaki_sterujace(odkodowana):
        return wartosc
    return odkodowana


def _parametry(zapytanie):
    """``parse_qsl`` bez cichej zamiany niepoprawnego UTF-8 na „�” — taki
    adres nie daje identyfikatora (zapisuje się w całości)."""
    try:
        return parse_qsl(zapytanie, errors="strict")
    except UnicodeDecodeError:
        return []


def jest_adresem_www(wartosc):
    return bool(_ADRES_WWW.match(wartosc or ""))


def waliduj_szablon_url(wartosc):
    if not wartosc:
        return
    if not jest_adresem_www(wartosc):
        raise ValidationError(
            "Szablon adresu musi zaczynać się od http:// albo https://.",
            code="szablon_url_bez_http",
        )
    if wartosc.count(ZNACZNIK_ID) != 1:
        raise ValidationError(
            "Szablon adresu musi zawierać dokładnie jeden znacznik {id} — "
            "w jego miejsce zostanie wstawiony identyfikator autora, np. "
            "https://mostwiedzy.pl/pl/{id}.",
            code="szablon_url_bez_znacznika",
        )


def waliduj_wzorzec(wartosc):
    if not wartosc:
        return
    try:
        re.compile(wartosc)
    except re.error as e:
        raise ValidationError(
            f"To nie jest poprawne wyrażenie regularne: {e}.",
            code="wzorzec_niepoprawny",
        ) from e


def _host(adres):
    """Host adresu bez „www.”, wielkości liter i domeny najwyższego poziomu
    — ``scholar.google.pl`` to ten sam serwis co ``scholar.google.com``."""
    host = (adres.hostname or "").lower().removeprefix("www.")
    return host.rsplit(".", 1)[0]


def _sciezka(adres):
    return adres.path.rstrip("/").lower()


def _bez_protokolu_i_www(wartosc):
    wartosc = _ADRES_WWW.sub("", wartosc)
    if wartosc.lower().startswith("www."):
        return wartosc[4:]
    return wartosc


class Typ_Identyfikatora_Autora(models.Model):
    nazwa = models.CharField(
        "Nazwa",
        max_length=100,
        unique=True,
        help_text="Etykieta na stronie autora i w formularzach, np. „Most Wiedzy”.",
    )
    klucz_systemowy = models.CharField(
        "Wpis systemowy",
        max_length=20,
        choices=KLUCZE_SYSTEMOWE,
        null=True,
        blank=True,
        unique=True,
        editable=False,
        help_text="Identyfikator z pola autora — wpis służy tylko do ustalenia "
        "etykiety i kolejności na stronie autora. Nie da się go usunąć.",
    )
    szablon_url = models.CharField(
        "Szablon adresu profilu",
        max_length=500,
        blank=True,
        default="",
        validators=[waliduj_szablon_url],
        help_text="Adres profilu ze znacznikiem {id} w miejscu identyfikatora, "
        "np. https://mostwiedzy.pl/pl/{id} albo "
        "https://scholar.google.com/citations?user={id}. Puste pole: przy "
        "autorze wpisuje się cały adres profilu.",
    )
    wzorzec = models.CharField(
        "Wzorzec identyfikatora",
        max_length=200,
        blank=True,
        default="",
        validators=[waliduj_wzorzec],
        help_text="Opcjonalne wyrażenie regularne, do którego musi pasować "
        "identyfikator (np. \\d{6,15} dla Scopus). Pomaga też wyciągnąć "
        "identyfikator z innego adresu w tym samym serwisie. Puste = bez "
        "sprawdzania.",
    )
    podpowiedz = models.CharField(
        "Podpowiedź",
        max_length=200,
        blank=True,
        default="",
        help_text="Tekst pomocy przy polu w formularzu autora, np. "
        "„Np. jan-kowalski,123456-0”. Pokazuje się też przy błędnym "
        "identyfikatorze.",
    )
    kolejnosc = models.PositiveSmallIntegerField(
        "Kolejność",
        default=0,
        help_text="Kolejność na stronie autora i w formularzach (rosnąco). "
        "Uczelnia może ustawić własną kolejność w swoich ustawieniach.",
    )

    class Meta:
        app_label = "bpp"
        verbose_name = "typ identyfikatora autora"
        verbose_name_plural = "typy identyfikatorów autorów"
        ordering = ("kolejnosc", "nazwa")

    def __str__(self):
        return self.nazwa

    @property
    def jest_systemowy(self):
        return bool(self.klucz_systemowy)

    def _czesci_szablonu(self):
        """``(adres szablonu, nazwa parametru z {id} albo None)``."""
        szablon = urlsplit(self.szablon_url)
        for nazwa, wartosc in parse_qsl(szablon.query, keep_blank_values=True):
            if wartosc == ZNACZNIK_ID:
                return szablon, nazwa
        return szablon, None

    @staticmethod
    def _z_parametru(adres, szablon, parametr):
        """Identyfikator z parametru zapytania (np. ``?user=…&hl=pl``) —
        kolejność i pozostałe parametry nie mają znaczenia."""
        if _sciezka(adres) != _sciezka(szablon):
            return None
        for nazwa, wartosc in _parametry(adres.query):
            if nazwa.lower() == parametr.lower() and wartosc.strip():
                return wartosc.strip()
        return None

    def _ze_sciezki(self, wartosc):
        """Identyfikator ze ścieżki adresu (szablon ``…/profil/{id}…``)."""
        przed, po = self.szablon_url.split(ZNACZNIK_ID, 1)
        przed = _bez_protokolu_i_www(przed).lower()
        bez_prefiksu = _bez_protokolu_i_www(wartosc)
        if not bez_prefiksu.lower().startswith(przed):
            return None
        srodek = bez_prefiksu[len(przed) :]
        if po:
            if not srodek.endswith(po):
                return None
            return srodek[: -len(po)] or None
        # Szablon kończy się identyfikatorem — końcówki typu „/bio”,
        # parametry i kotwice adresu nie należą do identyfikatora.
        return re.split(r"[/?#&]", srodek, maxsplit=1)[0] or None

    def _wg_wzorca(self, adres):
        """Fragment adresu (część ścieżki albo wartość parametru) pasujący do
        wzorca — np. ResearcherID z innej podstrony Web of Science."""
        kandydaci = [odkoduj(c) for c in adres.path.split("/") if c]
        kandydaci += [w for _, w in _parametry(adres.query)]
        for kandydat in kandydaci:
            if self.pasuje_do_wzorca(kandydat):
                return kandydat
        return None

    def normalizuj(self, wartosc):
        """Sam identyfikator z wklejonego adresu profilu, jeśli adres pasuje
        do szablonu; w przeciwnym razie wartość bez zmian (oczyszczona).

        Identyfikator zapisujemy odkodowany (``przemysław…``, nie
        ``przemys%C5%82aw…``) — ``url_dla`` koduje go przy budowie linku,
        więc zakodowany dostałby kodowanie podwójne (FD#708)."""
        wartosc = (wartosc or "").strip()
        if not jest_adresem_www(wartosc):
            return odkoduj(wartosc)
        if not self.szablon_url:
            return wartosc
        adres = urlsplit(wartosc)
        szablon, parametr = self._czesci_szablonu()
        if _host(adres) != _host(szablon):
            return wartosc
        if parametr is not None:
            wynik = self._z_parametru(adres, szablon, parametr)
        else:
            wynik = self._ze_sciezki(wartosc)
            wynik = odkoduj(wynik) if wynik else wynik
        if wynik and self.pasuje_do_wzorca(wynik):
            return wynik
        if self.wzorzec:
            return self._wg_wzorca(adres) or wartosc
        return wartosc

    def pasuje_do_wzorca(self, wartosc):
        if not self.wzorzec:
            return True
        return re.fullmatch(self.wzorzec, wartosc, re.IGNORECASE) is not None

    def waliduj_wartosc(self, wartosc):
        """Błąd, gdy wartość ma znaki sterujące (także zakodowane, np.
        ``abc%00``) albo identyfikator (nie adres) nie pasuje do wzorca."""
        if not wartosc:
            return
        if ma_znaki_sterujace(wartosc) or ma_znaki_sterujace(unquote(wartosc)):
            raise ValidationError(
                f"{self.nazwa}: identyfikator zawiera niedozwolone znaki "
                "sterujące (np. %00). Wpisz sam identyfikator albo adres "
                "profilu.",
                code="identyfikator_znaki_sterujace",
            )
        if jest_adresem_www(wartosc):
            return
        if not self.pasuje_do_wzorca(wartosc):
            raise ValidationError(
                f"{self.nazwa}: identyfikator ma niepoprawny format. "
                f"{self.podpowiedz}".strip(),
                code="identyfikator_niepoprawny",
            )

    def url_dla(self, wartosc):
        """Adres profilu albo pusty napis, gdy nie da się go zbudować."""
        if jest_adresem_www(wartosc):
            return wartosc
        if not wartosc or not self.szablon_url:
            return ""
        return self.szablon_url.replace(
            ZNACZNIK_ID, quote(wartosc, safe=",;:@-._~!$'()*+=")
        )


def _odtworz_wpisy_systemowe(brakujace):
    """Wpisy systemowe dodaje migracja 0569 i nie da się ich usunąć z admina;
    to zabezpieczenie na bazy, z których i tak zniknęły (np. TRUNCATE)."""
    for klucz in brakujace:
        kolejnosc = 0
        if klucz not in NA_POCZATKU:
            ostatni = Typ_Identyfikatora_Autora.objects.order_by("-kolejnosc").first()
            kolejnosc = (ostatni.kolejnosc + 1) if ostatni else 0
        nazwa = NAZWY_SYSTEMOWE[klucz]
        try:
            with transaction.atomic():
                Typ_Identyfikatora_Autora.objects.create(
                    klucz_systemowy=klucz, nazwa=nazwa, kolejnosc=kolejnosc
                )
        except IntegrityError:
            # Nazwę zajął zwykły typ ze słownika.
            Typ_Identyfikatora_Autora.objects.get_or_create(
                klucz_systemowy=klucz,
                defaults={"nazwa": f"{nazwa} (pole autora)", "kolejnosc": kolejnosc},
            )


def parsuj_kolejnosc(wartosc):
    """Zapisana konfiguracja uczelni → lista ``(pk, widoczny)``.

    Przyjmuje listę słowników ``{"pk", "widoczny"}`` i starszy format —
    samą listę ``pk`` (wszystkie widoczne). Śmieci i powtórzenia odpadają."""
    if not isinstance(wartosc, list):
        return []
    wynik = []
    widziane = set()
    for pozycja in wartosc:
        widoczny = True
        if isinstance(pozycja, dict):
            widoczny = bool(pozycja.get("widoczny", True))
            pozycja = pozycja.get("pk")
        if isinstance(pozycja, bool):
            continue
        try:
            pk = int(pozycja)
        except (TypeError, ValueError):
            continue
        if pk in widziane:
            continue
        widziane.add(pk)
        wynik.append((pk, widoczny))
    return wynik


def typy_w_kolejnosci(uczelnia=None):
    """Typy widoczne na stronie autora uczelni, w kolejności wyświetlania."""
    return [
        typ
        for typ, widoczny in uloz_typy(
            getattr(uczelnia, "kolejnosc_identyfikatorow_autora", None)
        )
        if widoczny
    ]


def uloz_typy(zapisana):
    """Wszystkie typy jako ``(typ, widoczny)`` w kolejności ``zapisana``
    (format: ``parsuj_kolejnosc``); puste = słownik, wszystkie widoczne.

    Zapisana kolejność wygrywa ze słownikiem; typy, których w niej nie ma
    (dodane później), idą na koniec w kolejności słownika, jako widoczne."""
    typy = list(Typ_Identyfikatora_Autora.objects.all())
    brakujace = set(NAZWY_SYSTEMOWE) - {t.klucz_systemowy for t in typy}
    if brakujace:
        _odtworz_wpisy_systemowe(sorted(brakujace, key=list(NAZWY_SYSTEMOWE).index))
        typy = list(Typ_Identyfikatora_Autora.objects.all())
    wg_pk = {typ.pk: typ for typ in typy}
    wynik = [
        (wg_pk.pop(pk), widoczny)
        for pk, widoczny in parsuj_kolejnosc(zapisana)
        if pk in wg_pk
    ]
    return wynik + [(typ, True) for typ in typy if typ.pk in wg_pk]


class Identyfikator_Autora(models.Model):
    autor = models.ForeignKey(Autor, CASCADE, related_name="identyfikatory")
    typ = models.ForeignKey(
        Typ_Identyfikatora_Autora,
        PROTECT,
        verbose_name="Serwis",
        related_name="identyfikatory_autorow",
        # Wartości wpisów systemowych (ORCID, PBN, …) są w polach autora.
        limit_choices_to={"klucz_systemowy__isnull": True},
    )
    wartosc = models.CharField(
        "Identyfikator lub adres profilu",
        max_length=1024,
        help_text="Można wkleić cały adres profilu.",
    )

    class Meta:
        app_label = "bpp"
        verbose_name = "identyfikator autora"
        verbose_name_plural = "identyfikatory autora w innych serwisach"
        ordering = ("typ__kolejnosc", "typ__nazwa")
        constraints = [
            models.UniqueConstraint(
                fields=["autor", "typ"],
                name="bpp_identyfikator_autora_jeden_na_serwis",
                violation_error_message="Ten autor ma już identyfikator "
                "w tym serwisie.",
            )
        ]

    def __str__(self):
        return f"{self.typ}: {self.wartosc}"

    def save(self, *args, **kwargs):
        self._normalizuj()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        self._normalizuj()
        if self.typ_id is not None:
            try:
                self.typ.waliduj_wartosc(self.wartosc)
            except ValidationError as e:
                raise ValidationError({"wartosc": e.messages}) from e

    def _normalizuj(self):
        if self.typ_id is not None:
            self.wartosc = self.typ.normalizuj(self.wartosc)

    @property
    def url(self):
        return self.typ.url_dla(self.wartosc)

    @property
    def jest_adresem(self):
        """Zapisano cały adres (nie pasował do szablonu) — na stronie
        pokazujemy wtedy „Profil”, a nie długi adres."""
        return jest_adresem_www(self.wartosc)
