"""Ustawienia systemowe

groups - lista grup wraz z uprawnieniami do edycji poszczególnych obiektów.
"""

from dbtemplates.models import Template
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.contrib.sites.models import Site
from django.db import transaction
from dynamic_admin_columns.models import ModelAdmin, ModelAdminColumn
from favicon.models import Favicon, FaviconImg
from flexible_reports import models as flexible_models
from formdefaults.models import FormFieldRepresentation, FormRepresentation
from multiseek.models import SearchForm
from siteblog.models import Article, ArticleTranslation

from bpp.const import (
    GR_EKSPORT_DSPACE,
    GR_INDEKS_AUTOROW,
    GR_RAPORTY_WYSWIETLANIE,
    GR_WPROWADZANIE_DANYCH,
    GR_ZGLOSZENIA_PUBLIKACJI,
)
from bpp.models import (
    Autor,
    Autor_Dyscyplina,
    Autor_Jednostka,
    BppMultiseekVisibility,
    Charakter_Formalny,
    Crossref_Mapper,
    Dyscyplina_Naukowa,
    Dyscyplina_Zrodla,
    Element_Repozytorium,
    Finansowanie,
    Funkcja_Autora,
    Grant,
    Grant_Rekordu,
    Grupa_Pracownicza,
    Identyfikator_Autora,
    Instytucja_Finansujaca,
    Jednostka,
    Jezyk,
    Kierunek_Studiow,
    Patent,
    Patent_Autor,
    Praca_Doktorska,
    Praca_Habilitacyjna,
    Projekt,
    Projekt_Autor,
    Punktacja_Zrodla,
    Redakcja_Zrodla,
    Rodzaj_Prawa_Patentowego,
    Rodzaj_Zrodla,
    RodzajJednostki,
    Status_Korekty,
    Tlumaczenie,
    Typ_Identyfikatora_Autora,
    Typ_KBN,
    Typ_Odpowiedzialnosci,
    Tytul,
    Uczelnia,
    Ukryj_Status_Korekty,
    Wydawnictwo_Ciagle,
    Wydawnictwo_Ciagle_Autor,
    Wydawnictwo_Ciagle_Streszczenie,
    Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych,
    Wydawnictwo_Zwarte,
    Wydawnictwo_Zwarte_Autor,
    Wydawnictwo_Zwarte_Streszczenie,
    Wydawnictwo_Zwarte_Zewnetrzna_Baza_Danych,
    Wymiar_Etatu,
    Zewnetrzna_Baza_Danych,
    Zrodlo,
    Zrodlo_Informacji,
)
from bpp.models.konferencja import Konferencja
from bpp.models.nagroda import Nagroda, OrganPrzyznajacyNagrody
from bpp.models.openaccess import (
    Czas_Udostepnienia_OpenAccess,
    Licencja_OpenAccess,
    Tryb_OpenAccess_Wydawnictwo_Ciagle,
    Tryb_OpenAccess_Wydawnictwo_Zwarte,
    Wersja_Tekstu_OpenAccess,
)
from bpp.models.praca_habilitacyjna import Publikacja_Habilitacyjna
from bpp.models.profile import BppUser
from bpp.models.seria_wydawnicza import Seria_Wydawnicza
from bpp.models.struktura import Jednostka_Rodzic
from bpp.models.system import Charakter_PBN
from bpp.models.wydawca import Poziom_Wydawcy, Wydawca
from deduplikator_autorow.models import IgnoredScientist, LogScalania, NotADuplicate
from dspace_api.models import (
    Dopasowanie_DSpace,
    Mapowanie_DSpace,
    Odpowiednik_DSpace,
    Propozycja_Odpowiednika_DSpace,
    Przeliczenie_Kolekcji_DSpace,
    Regula_Kolekcji_DSpace,
    SentToDSpace,
)
from ewaluacja_common.models import Rodzaj_Autora
from ewaluacja_liczba_n.models import (
    IloscUdzialowDlaAutoraZaCalosc,
    IloscUdzialowDlaAutoraZaRok,
    LiczbaNDlaUczelni,
)
from historia_zmian.models import ArchiwalnyPlik
from import_polon.models import ImportPolonOverride
from osiagniecia_artystyczne.models import (
    Kraj,
    Osiagniecie_Artystyczne,
    Osiagniecie_Artystyczne_Autor,
    Osiagniecie_Artystyczne_Kolekcja,
    Osiagniecie_Artystyczne_Link,
    Osiagniecie_Artystyczne_Nagroda,
    Rodzaj_Osiagniecia,
    Typ_Osiagniecia,
    Zasieg_Osiagniecia,
)
from pbn_api.models import (
    Conference,
    Discipline,
    Institution,
    Journal,
    OswiadczenieInstytucji,
    PBNOdpowiedziNiepozadane,
    Publication,
    Publisher,
    Scientist,
    SentData,
)
from pbn_api.models.discipline import DisciplineGroup
from przemapuj_zrodla_pbn.models import PrzeMapowanieZrodla
from przemapuj_zrodlo.models import PrzemapowaZrodla
from rozbieznosci.models import IgnorowanaRozbieznosc, RozbieznoscLog
from rozbieznosci_dyscyplin.models import RozbieznosciView, RozbieznosciZrodelView
from zglos_publikacje.models import (
    Obslugujacy_Zgloszenia_Wydzialow,
    Zgloszenie_Publikacji,
    Zgloszenie_Publikacji_Autor,
)

OSIAGNIECIA_ARTYSTYCZNE_MODELE = [
    Osiagniecie_Artystyczne,
    Osiagniecie_Artystyczne_Autor,
    Osiagniecie_Artystyczne_Nagroda,
    Osiagniecie_Artystyczne_Kolekcja,
    Osiagniecie_Artystyczne_Link,
    Rodzaj_Osiagniecia,
    Typ_Osiagniecia,
    Zasieg_Osiagniecia,
    Kraj,
]

User = get_user_model()

groups = {
    "dane systemowe": [
        Charakter_Formalny,
        Crossref_Mapper,
        Kierunek_Studiow,
        RodzajJednostki,
        Charakter_PBN,
        Funkcja_Autora,
        Zrodlo_Informacji,
        Jezyk,
        Typ_Odpowiedzialnosci,
        Rodzaj_Zrodla,
        Status_Korekty,
        Tytul,
        Typ_KBN,
        Tryb_OpenAccess_Wydawnictwo_Ciagle,
        Tryb_OpenAccess_Wydawnictwo_Zwarte,
        Czas_Udostepnienia_OpenAccess,
        Licencja_OpenAccess,
        Wersja_Tekstu_OpenAccess,
        OrganPrzyznajacyNagrody,
        Rodzaj_Prawa_Patentowego,
        # FD 697: słowniki POL-on osiągnięć artystycznych.
        Rodzaj_Osiagniecia,
        Typ_Osiagniecia,
        Zasieg_Osiagniecia,
        Kraj,
        Dyscyplina_Naukowa,
        Zewnetrzna_Baza_Danych,
        # Słownik serwisów z profilami autorów (FD#708).
        Typ_Identyfikatora_Autora,
        Grant,
        # Słownik grantodawców — jak ``Grant`` wypełniany raz i rzadko
        # zmieniany, nie przy okazji wprowadzania publikacji.
        Instytucja_Finansujaca,
        FormFieldRepresentation,
        FormRepresentation,
        Grupa_Pracownicza,
        Wymiar_Etatu,
        Journal,
        Institution,
        Conference,
        Publisher,
        Scientist,
        SentData,
        # Dziennik niepożądanych odpowiedzi PBN — w menu „PBN API” tej grupy.
        PBNOdpowiedziNiepozadane,
        Discipline,
        Publication,
        OswiadczenieInstytucji,
        DisciplineGroup,
        BppMultiseekVisibility,
        Rodzaj_Autora,
        ImportPolonOverride,
    ],
    "struktura": [
        Uczelnia,
        LiczbaNDlaUczelni,
        Jednostka,
        Jednostka_Rodzic,
        Ukryj_Status_Korekty,
    ],
    GR_WPROWADZANIE_DANYCH: [
        # Powiązania prac z repozytorium DSpace (linki na stronie pracy)
        # i wyszukiwanie odpowiedników — praca redakcyjna.
        Odpowiednik_DSpace,
        Dopasowanie_DSpace,
        Propozycja_Odpowiednika_DSpace,
        Zrodlo,
        Autor,
        Autor_Dyscyplina,
        # Identyfikatory autora ze słownika typów (FD#708) — inline autora.
        Identyfikator_Autora,
        Wydawnictwo_Ciagle,
        Wydawnictwo_Zwarte,
        Punktacja_Zrodla,
        Dyscyplina_Zrodla,
        Wydawnictwo_Ciagle_Autor,
        Wydawnictwo_Zwarte_Autor,
        Autor_Jednostka,
        Redakcja_Zrodla,
        Praca_Doktorska,
        Praca_Habilitacyjna,
        Patent,
        Patent_Autor,
        Publikacja_Habilitacyjna,
        Konferencja,
        Seria_Wydawnicza,
        Nagroda,
        Wydawnictwo_Ciagle_Zewnetrzna_Baza_Danych,
        Wydawnictwo_Ciagle_Streszczenie,
        Wydawnictwo_Zwarte_Zewnetrzna_Baza_Danych,
        Wydawnictwo_Zwarte_Streszczenie,
        Wydawca,
        Poziom_Wydawcy,
        Grant_Rekordu,
        # Dane wprowadzane przez redakcję na bieżąco — jak ``Grant_Rekordu``,
        # w odróżnieniu od słownikowego ``Grant``/``Instytucja_Finansujaca``.
        Projekt,
        Projekt_Autor,
        Finansowanie,
        Element_Repozytorium,
        # Archiwum plików (FD#587) — tylko do odczytu; lista i pobieranie są
        # zawężone do modeli, które użytkownik może oglądać.
        ArchiwalnyPlik,
        IloscUdzialowDlaAutoraZaRok,
        # Podrzędny wobec ``Autor`` (FK z CASCADE), jak wariant „za rok" wyżej:
        # bez tego uprawnienia admin nie pozwoli skasować autora, dla którego
        # policzono udziały za cały okres.
        IloscUdzialowDlaAutoraZaCalosc,
        RozbieznosciView,
        RozbieznosciZrodelView,
        # Podrzędne wobec ``Wydawnictwo_Ciagle`` (FK z CASCADE): bez tych
        # uprawnień admin nie pozwoli skasować publikacji, do której powstał
        # log zmiany punktacji albo wpis o ignorowanej rozbieżności.
        IgnorowanaRozbieznosc,
        RozbieznoscLog,
        NotADuplicate,
        LogScalania,
        IgnoredScientist,
        # Logi przemapowań źródeł (FD#508) — podgląd dla tych, którzy
        # przemapowują. Admin obu modeli jest tylko do odczytu (bez
        # dodawania i edycji, usuwanie wyłącznie dla superużytkownika).
        PrzemapowaZrodla,
        PrzeMapowanieZrodla,
        # FD 697: osiągnięcia artystyczne i ich słowniki (redaktor dopisuje
        # rodzaje i typy spoza słownika POL-on).
        *OSIAGNIECIA_ARTYSTYCZNE_MODELE,
    ],
    GR_INDEKS_AUTOROW: [Autor, Autor_Jednostka],
    "administracja": [
        User,
        Group,
        SearchForm,
        Obslugujacy_Zgloszenia_Wydzialow,
        ModelAdminColumn,
        ModelAdmin,
    ],
    # Tłumaczenia tekstów interfejsu z panelu (FD 669) — wygląd strony WWW,
    # w menu „WWW”.
    "web": [
        Site,
        Favicon,
        FaviconImg,
        Article,
        ArticleTranslation,
        Template,
        Tlumaczenie,
    ],
    "raporty": [
        flexible_models.Report,
        flexible_models.ReportElement,
        flexible_models.Table,
        flexible_models.Column,
        flexible_models.Datasource,
        flexible_models.ColumnOrder,
    ],
    GR_ZGLOSZENIA_PUBLIKACJI: [
        Zgloszenie_Publikacji,
        Zgloszenie_Publikacji_Autor,
        ArchiwalnyPlik,
    ],
    GR_RAPORTY_WYSWIETLANIE: [],
    # Wysyłka rekordów do repozytorium DSpace (akcje admina) i konfiguracja
    # mapowań kolekcji. Grupy nie nadaje się automatycznie — przydziela ją
    # superuser.
    GR_EKSPORT_DSPACE: [
        Mapowanie_DSpace,
        Regula_Kolekcji_DSpace,
        Przeliczenie_Kolekcji_DSpace,
        SentToDSpace,
        Odpowiednik_DSpace,
        Dopasowanie_DSpace,
        Propozycja_Odpowiednika_DSpace,
    ],
}

# Słownik na podstawie którego dodajemy użytkowników z danej grupy automatycznie
# do innej:
groups_auto_add = {
    GR_WPROWADZANIE_DANYCH: [
        GR_RAPORTY_WYSWIETLANIE,
    ]
}


@transaction.atomic
def odtworz_grupy(**kwargs):
    for name, models in groups.items():
        group, _ = Group.objects.get_or_create(name=name)

        permission_ids = list(
            Permission.objects.filter(
                content_type__in=[
                    ContentType.objects.get_for_model(model) for model in models
                ]
            ).values_list("id", flat=True)
        )
        group.permissions.set(permission_ids)

    all_groups = {g.name: g for g in Group.objects.all()}
    for trigger_name, extra_names in groups_auto_add.items():
        trigger_group = all_groups.get(trigger_name)
        if trigger_group is None:
            continue
        for extra_name in extra_names:
            extra_group = all_groups.get(extra_name)
            if extra_group is None:
                continue
            for user in BppUser.objects.filter(groups=trigger_group):
                user.groups.add(extra_group)
