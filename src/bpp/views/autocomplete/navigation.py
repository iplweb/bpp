"""Navigation autocomplete views for global and admin search."""

from collections import OrderedDict

from dal_select2_queryset_sequence.views import Select2QuerySetSequenceView
from django.contrib.auth import get_permission_codename
from django.contrib.auth.mixins import UserPassesTestMixin
from django.db.models import IntegerField
from django.db.models.expressions import RawSQL
from django.db.models.query_utils import Q
from django.utils.html import escape, format_html
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _
from queryset_sequence import QuerySetSequence

from bpp.models import Uczelnia
from bpp.models.autor import Autor
from bpp.models.cache import Rekord
from bpp.models.jednostka import Jednostka
from bpp.models.konferencja import Konferencja
from bpp.models.patent import Patent
from bpp.models.praca_doktorska import Praca_Doktorska
from bpp.models.praca_habilitacyjna import Praca_Habilitacyjna
from bpp.models.profile import BppUser
from bpp.models.wydawnictwo_ciagle import Wydawnictwo_Ciagle
from bpp.models.wydawnictwo_zwarte import Wydawnictwo_Zwarte
from bpp.models.zrodlo import Zrodlo
from bpp.permissions import moze_wprowadzac_dane
from bpp.util.isbn import adnotacje_isbn, warunek_po_isbn
from bpp.util.orm import build_fulltext_search_query
from bpp.util.ukryte_statusy import wyklucz_ukryte_statusy

from .mixins import SanitizedAutocompleteMixin
from .search_services import (
    globalne_wyszukiwanie_autora,
    globalne_wyszukiwanie_jednostki,
    globalne_wyszukiwanie_journal,
    globalne_wyszukiwanie_publication,
    globalne_wyszukiwanie_scientist,
    globalne_wyszukiwanie_zrodla,
    jest_pbn_uid,
)
from .ustawienia import UstawienieUczelni, wyszukaj_ustawienia_uczelni


class StaffRequired(UserPassesTestMixin):
    """Mixin requiring user to be staff."""

    def test_func(self):
        return self.request.user.is_staff


class DjangoApp:
    """Pseudo-model representing a Django app in search results."""

    def __init__(self, app_label, verbose_name, app_url):
        self.pk = f"app:{app_label}"
        self.app_label = app_label
        self.verbose_name = verbose_name
        self.app_url = app_url

    def __str__(self):
        return self.verbose_name


class DjangoModel:
    """Pseudo-model representing a Django model in search results."""

    def __init__(
        self,
        app_label,
        model_name,
        verbose_name,
        changelist_url,
        add_url=None,
        can_add=False,
        is_add_action=False,
    ):
        # Distinguish between list and add actions in the pk
        action_suffix = ":add" if is_add_action else ""
        self.pk = f"model:{app_label}:{model_name}{action_suffix}"
        self.app_label = app_label
        self.model_name = model_name
        self.verbose_name = verbose_name
        self.changelist_url = changelist_url
        self.add_url = add_url
        self.can_add = can_add
        self.is_add_action = is_add_action

    def __str__(self):
        if self.is_add_action:
            return f"Dodaj {self.verbose_name.lower()}"
        return self.verbose_name


#: Nazwy grup wyników publicznego wyszukiwania (FD 669) — polskie msgid
#: równe dotychczasowym ``verbose_name`` modeli.
NAZWY_GRUP_WYSZUKIWANIA = {
    Autor: _("Autor"),
    Jednostka: _("Jednostka"),
    Zrodlo: _("Źródło"),
    Rekord: _("Rekord"),
}


class GlobalNavigationAutocomplete(
    SanitizedAutocompleteMixin, Select2QuerySetSequenceView
):
    """Global navigation autocomplete for public search."""

    paginate_by = 40

    def get_result_label(self, result):
        # Etykieta renderuje się jako HTML (widget DAL z data-html: True robi
        # $result.html(text)). Nazwiska autorów oraz nazwy jednostek/źródeł to
        # zwykłe pola tekstowe bez sanityzacji — MUSZĄ być zescapowane, inaczej
        # <script> w nazwisku wykonuje się u każdego, kto wpisze frazę.
        if isinstance(result, Autor):
            # Mantis 1311: funkcję pokazujemy tylko, gdy ma się wyświetlać
            # za nazwiskiem — jak na stronie autora i jednostki.
            funkcja = (
                result.aktualna_funkcja
                if result.aktualna_funkcja_id is not None
                else None
            )
            if funkcja is not None and funkcja.pokazuj_za_nazwiskiem:
                etykieta = format_html("{}, {}", str(result), funkcja.nazwa_wyswietlana)
            else:
                etykieta = escape(str(result))
            # FD#706: skrót uczelni przy autorze (ustawienie uczelni).
            if getattr(self, "_ze_skrotem_uczelni", False):
                jednostka = result.aktualna_jednostka
                if jednostka is not None:
                    etykieta = format_html(
                        "{} ({})", etykieta, jednostka.uczelnia.skrot
                    )
            return etykieta
        elif isinstance(result, Rekord):
            # opis_bibliograficzny_cache jest budowany z pól sanityzowanych
            # (tytuły + informacje/szczegoly/uwagi czyszczone w clean()), więc
            # renderujemy jako HTML — zawiera zamierzone <i>/<sub> itp.
            return result.opis_bibliograficzny_cache
        return escape(str(result))

    def get_model_name(self, model):
        """Nazwa grupy wyników w języku strony (FD 669).

        Domyślnie DAL bierze ``verbose_name`` modelu — po polsku w każdym
        języku. Grupy publicznego wyszukiwania tłumaczymy tutaj; tekst
        polski zostaje taki jak dotąd.
        """
        nazwa = NAZWY_GRUP_WYSZUKIWANIA.get(model)
        if nazwa is not None:
            return nazwa
        return super().get_model_name(model)

    def get_results(self, context):
        """Return a list of results usable by Select2.

        It will render as a list of one <optgroup> per different content type
        containing a list of one <option> per model.
        """
        groups = OrderedDict()

        for result in context["object_list"]:
            groups.setdefault(type(result), [])
            groups[type(result)].append(result)

        return [
            {
                "id": None,
                "text": capfirst(self.get_model_name(model)),
                # Stały klucz grupy (np. do ikony w JS) — niezależny od
                # języka, w którym jest ``text``.
                "klucz": model._meta.model_name,
                "children": [
                    {
                        "id": self.get_result_value(result),
                        "text": self.get_result_label(result),
                    }
                    for result in results
                ],
            }
            for model, results in groups.items()
        ]

    def _uczelnia_scope(self):
        """Uczelnia oglądającego do zawężenia global-searcha.

        ``None`` (brak zawężenia) gdy brak requestu albo single-install
        (guard ``tylko_jedna_uczelnia`` — wyniki/wydajność jak dawniej).
        """
        from bpp.util.uczelnia_scope import tylko_jedna_uczelnia

        if not hasattr(self, "request") or tylko_jedna_uczelnia():
            return None
        return Uczelnia.objects.get_for_request(self.request)

    def _rekord_querysets(self, uczelnia):
        """Querysety Rekordów do global-searcha, zawężone do uczelni."""
        from bpp.util.uczelnia_scope import scope_rekord_do_uczelni

        ftx = scope_rekord_do_uczelni(Rekord.objects.fulltext_filter(self.q), uczelnia)

        qry = Q(pk__in=Rekord.objects.filter(doi__iexact=self.q).values_list("pk"))
        if (warunek_isbn := warunek_po_isbn(self.q, "isbn", "e_isbn")) is not None:
            qry |= Q(
                pk__in=Rekord.objects.annotate(**adnotacje_isbn("isbn", "e_isbn"))
                .filter(warunek_isbn)
                .values_list("pk")
            )
        if jest_pbn_uid(self.q):
            qry |= Q(pk__in=Rekord.objects.filter(pbn_uid_id=self.q).values_list("pk"))
        glowny = scope_rekord_do_uczelni(
            Rekord.objects.filter(qry).only("tytul_oryginalny"), uczelnia
        )

        rekordy = [ftx, glowny]

        try:
            this_is_an_id = int(self.q)
        except (TypeError, ValueError):
            this_is_an_id = None
        if this_is_an_id is not None:
            rekordy.append(
                scope_rekord_do_uczelni(
                    Rekord.objects.annotate(
                        _object_id=RawSQL("(id)[2]", [], output_field=IntegerField())
                    )
                    .filter(_object_id=this_is_an_id)
                    .only("tytul_oryginalny"),
                    uczelnia,
                )
            )

        # Rekordy o statusie ukrytym na poziomie "podglad" są niedostępne dla
        # wszystkich POZA użytkownikami z uprawnieniami redaktorskimi
        # (moze_wprowadzac_dane) — spójnie z gate'em na stronie szczegółów
        # rekordu (PracaView). Wykluczenie nakładamy na WSZYSTKIE querysety
        # (także na wyszukiwanie po numerze rekordu).
        if hasattr(self, "request"):
            rekordy = [wyklucz_ukryte_statusy(qs, self.request) for qs in rekordy]
        return rekordy

    def get_queryset(self):
        if not hasattr(self, "q") or not self.q:
            return []

        # Multi-hosted: publiczny global-search zawężamy do uczelni oglądającego
        # (jednostki/autorzy/rekordy). Zrodlo nie ma FK uczelnia (słownik
        # współdzielony). No-op przy single-install (uczelnia → None).
        uczelnia = self._uczelnia_scope()

        querysets = []
        globalne_wyszukiwanie_jednostki(querysets, self.q, uczelnia=uczelnia)
        request = getattr(self, "request", None)
        user = getattr(request, "user", None)
        uczelnia_strony = (
            Uczelnia.objects.get_for_request(request) if request is not None else None
        )
        self._ze_skrotem_uczelni = bool(
            uczelnia_strony and uczelnia_strony.pokazuj_skrot_uczelni_przy_autorach
        )
        globalne_wyszukiwanie_autora(
            querysets,
            self.q,
            uczelnia=uczelnia,
            tylko_wyszukiwalni=user is None or not moze_wprowadzac_dane(user),
            ze_skrotem_uczelni=self._ze_skrotem_uczelni,
        )
        globalne_wyszukiwanie_zrodla(querysets, self.q)
        querysets.extend(self._rekord_querysets(uczelnia))

        ret = QuerySetSequence(*querysets)
        return self.mixup_querysets(ret)


class AdminNavigationAutocomplete(
    SanitizedAutocompleteMixin, StaffRequired, Select2QuerySetSequenceView
):
    """Admin navigation autocomplete for staff search."""

    paginate_by = 60

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.django_items = []
        self.ustawienia = []

    def get_result_value(self, result):
        """Get the value to use for the result's ID."""
        if isinstance(result, DjangoApp | DjangoModel | UstawienieUczelni):
            return result.pk
        return super().get_result_value(result)

    def get_result_label(self, result):
        """Format the display of results in the dropdown."""
        if isinstance(result, DjangoApp):
            return f"📁 {result.verbose_name}"
        elif isinstance(result, DjangoModel):
            if result.is_add_action:
                return f"➕ Dodaj {result.verbose_name.lower()}"
            return f"📄 {result.verbose_name}"
        elif isinstance(result, UstawienieUczelni):
            # Etykiety pól i nazwy sekcji to stałe z kodu, ale nazwa uczelni
            # pochodzi z bazy — escapujemy całość.
            return format_html("⚙️ {}", str(result))

        # Publikacje - wyświetl opis_bibliograficzny_cache
        elif isinstance(
            result,
            (
                Wydawnictwo_Zwarte,
                Wydawnictwo_Ciagle,
                Patent,
                Praca_Doktorska,
                Praca_Habilitacyjna,
            ),
        ):
            # cache jest sanityzowany (safe_html w clean); fallback str()
            # (nazwiska/nazwy) escapujemy — etykieta renderuje się jako HTML.
            return result.opis_bibliograficzny_cache or escape(str(result))

        # Default (autorzy, jednostki, źródła, konferencje, użytkownicy) —
        # etykieta renderuje się jako HTML, więc escapujemy nazwy.
        return escape(str(result))

    def get_model_name(self, model):
        """Return the display name for grouping results."""
        if model == DjangoApp:
            return "Aplikacje modułu redagowania"
        elif model == DjangoModel:
            return "Modele modułu redagowania"

        # Default handling for other types
        return super().get_model_name(model)

    def get_results(self, context):
        """Override to include Django items and use get_result_label for formatting."""
        # Build results with get_result_label instead of str()
        # (the parent library uses str() which doesn't call our get_result_label)
        groups = OrderedDict()

        for result in context["object_list"]:
            groups.setdefault(type(result), [])
            groups[type(result)].append(result)

        results = []

        # Ustawienia uczelni na samej górze: trafień jest mało i są precyzyjne,
        # a pod długą listą publikacji nikt by ich nie zauważył.
        if self.ustawienia:
            results.append(
                {
                    "id": None,
                    "text": "Ustawienia uczelni",
                    "children": [
                        {
                            "id": self.get_result_value(ustawienie),
                            "text": self.get_result_label(ustawienie),
                        }
                        for ustawienie in self.ustawienia
                    ],
                }
            )

        results += [
            {
                "id": None,
                "text": capfirst(self.get_model_name(model)),
                "children": [
                    {
                        "id": self.get_result_value(result),
                        "text": self.get_result_label(result),
                    }
                    for result in model_results
                ],
            }
            for model, model_results in groups.items()
        ]

        # If we have Django items, add them to the results
        if self.django_items:
            # Group Django items by type
            apps = [item for item in self.django_items if isinstance(item, DjangoApp)]
            models = [
                item for item in self.django_items if isinstance(item, DjangoModel)
            ]

            # Add Django apps group
            if apps:
                results.append(
                    {
                        "id": None,
                        "text": "Aplikacje Django",
                        "children": [
                            {
                                "id": self.get_result_value(app),
                                "text": self.get_result_label(app),
                            }
                            for app in apps
                        ],
                    }
                )

            # Add Django models group
            if models:
                results.append(
                    {
                        "id": None,
                        "text": "Modele Django",
                        "children": [
                            {
                                "id": self.get_result_value(model),
                                "text": self.get_result_label(model),
                            }
                            for model in models
                        ],
                    }
                )

        return results

    def _moze_ogladac(self, model):
        user = getattr(getattr(self, "request", None), "user", None)
        if user is None:
            return False
        opts = model._meta
        return user.has_perm(
            f"{opts.app_label}.{get_permission_codename('view', opts)}"
        ) or user.has_perm(
            f"{opts.app_label}.{get_permission_codename('change', opts)}"
        )

    def _check_model_permissions(self, user, app_label, model_name):
        """Check permissions for a model and return permission dict."""
        return {
            "view": user.has_perm(f"{app_label}.view_{model_name}"),
            "add": user.has_perm(f"{app_label}.add_{model_name}"),
            "change": user.has_perm(f"{app_label}.change_{model_name}"),
            "delete": user.has_perm(f"{app_label}.delete_{model_name}"),
        }

    def _model_matches_query(self, model):
        """Check if model matches the search query."""
        model_verbose_name = model._meta.verbose_name_plural
        model_verbose_name_singular = getattr(
            model._meta, "verbose_name", model._meta.verbose_name_plural
        )
        q_lower = self.q.lower()
        return (
            q_lower in model_verbose_name.lower()
            or q_lower in model._meta.model_name.lower()
            or q_lower in model_verbose_name_singular.lower()
        )

    def _add_model_entries(self, results, model, perms, changelist_url, add_url):
        """Add model entries to results if they match the search query."""
        from django.utils.text import capfirst

        if not self._model_matches_query(model):
            return

        app_label = model._meta.app_label
        model_verbose_name = model._meta.verbose_name_plural
        model_verbose_name_singular = getattr(
            model._meta, "verbose_name", model._meta.verbose_name_plural
        )

        # Add entry for model list (changelist)
        django_model = DjangoModel(
            app_label=app_label,
            model_name=model._meta.model_name,
            verbose_name=capfirst(model_verbose_name),
            changelist_url=changelist_url,
            add_url=add_url,
            can_add=perms["add"],
            is_add_action=False,
        )
        results.append(django_model)

        # Add separate entry for adding new instance if user has permission
        if perms["add"]:
            django_model_add = DjangoModel(
                app_label=app_label,
                model_name=model._meta.model_name,
                verbose_name=capfirst(model_verbose_name_singular),
                changelist_url=changelist_url,
                add_url=add_url,
                can_add=True,
                is_add_action=True,
            )
            results.append(django_model_add)

    def get_django_apps_and_models(self):
        """Get Django apps and models accessible to the current user."""
        from django.apps import apps
        from django.contrib import admin
        from django.urls import reverse
        from django.utils.text import capfirst

        results = []

        if not hasattr(self, "request"):
            return results

        user = self.request.user
        admin_site = admin.site
        app_dict = {}

        for model, _model_admin in admin_site._registry.items():
            app_label = model._meta.app_label

            # Check if user has any permission for this model
            if not user.has_module_perms(app_label):
                continue

            # Check specific permissions
            perms = self._check_model_permissions(
                user, app_label, model._meta.model_name
            )

            # Skip if no view permission
            if not perms["view"] and not perms["change"]:
                continue

            # Get URLs
            changelist_url = reverse(
                f"admin:{app_label}_{model._meta.model_name}_changelist"
            )
            add_url = None
            if perms["add"]:
                add_url = reverse(f"admin:{app_label}_{model._meta.model_name}_add")

            # Add model entries to results if they match the search query
            self._add_model_entries(results, model, perms, changelist_url, add_url)

            # Build app dict for app-level search
            if app_label not in app_dict:
                app_config = apps.get_app_config(app_label)
                app_dict[app_label] = {
                    "name": capfirst(app_config.verbose_name),
                    "app_label": app_label,
                    "app_url": reverse(
                        "admin:app_list", kwargs={"app_label": app_label}
                    ),
                    "has_models": True,
                }

        # Add matching apps to results
        for app_label, app_info in app_dict.items():
            if (
                self.q.lower() in app_info["name"].lower()
                or self.q.lower() in app_label.lower()
            ):
                django_app = DjangoApp(
                    app_label=app_label,
                    verbose_name=app_info["name"],
                    app_url=app_info["app_url"],
                )
                results.append(django_app)

        return results

    def _build_publication_filter(self, klass):
        """Build filter for publication models."""
        query_filter = Q(tytul_oryginalny__icontains=self.q)

        # Pełnotekstowe wyszukiwanie po ``search_index`` (tytuł waga A,
        # autorzy waga B, rok, opis bibliograficzny) — identyczne z publiczną
        # wyszukiwarką spod „/". Dzięki temu wpisanie słowa z TYTUŁU oraz
        # słowa z NAZWISKA autora naraz odnajduje pracę, czego sam
        # ``tytul_oryginalny__icontains`` (cały ciąg jako jeden ILIKE) nie
        # potrafił. Kolumna i indeks GIN już istnieją — bez migracji.
        search_query = build_fulltext_search_query(self.q)
        if search_query is not None:
            query_filter |= Q(search_index=search_query)

        # Try to add primary key filter if q is an integer
        try:
            int(self.q)
            query_filter |= Q(pk=self.q)
        except (TypeError, ValueError):
            pass

        # Add DOI filter for non-Patent models
        if klass != Patent:
            query_filter |= Q(doi__iexact=self.q)

        # Add PBN UID filter if applicable
        if len(self.q) == 24 and self.q.find(" ") == -1:
            if "pbn_uid" in [fld.name for fld in klass._meta.fields]:
                query_filter |= Q(pbn_uid__pk=self.q)

        return query_filter

    def _add_publication_querysets(self, querysets):
        """Add querysets for publication models."""
        for klass in [
            Wydawnictwo_Zwarte,
            Wydawnictwo_Ciagle,
            Patent,
            Praca_Doktorska,
            Praca_Habilitacyjna,
        ]:
            query_filter = self._build_publication_filter(klass)

            # ISBN: porównanie po formie znormalizowanej PO OBU STRONACH.
            # W bazie numery zapisane są tak, jak wpisał je użytkownik — raz
            # z myślnikami, raz ze spacjami, raz bez niczego — więc samo
            # zdjęcie separatorów z wpisanego tekstu nie wystarcza. Szukamy
            # też po ``e_isbn`` i po odpowiedniku ISBN-10/ISBN-13, bo rekord
            # bywa zapisany w innej długości niż ta, którą pamięta użytkownik.
            pola_isbn = [pole for pole in ("isbn", "e_isbn") if hasattr(klass, pole)]
            warunek_isbn = warunek_po_isbn(self.q, *pola_isbn) if pola_isbn else None

            if warunek_isbn is not None:
                query_filter |= warunek_isbn
                qset = klass.objects.annotate(**adnotacje_isbn(*pola_isbn)).filter(
                    query_filter
                )
            else:
                qset = klass.objects.filter(query_filter)

            querysets.append(
                qset.only("tytul_oryginalny", "opis_bibliograficzny_cache")
            )

    def get_queryset(self):
        if not self.q or len(self.q) < 1:
            return []

        querysets = []

        # Add user queryset
        querysets.append(
            BppUser.objects.filter(username__icontains=self.q).only("pk", "username")
        )

        # Add organizational units and other querysets
        globalne_wyszukiwanie_jednostki(querysets, self.q)

        querysets.append(
            Konferencja.objects.filter(
                Q(nazwa__icontains=self.q) | Q(skrocona_nazwa__icontains=self.q)
            ).only("pk", "nazwa", "baza_inna", "baza_wos", "baza_scopus")
        )

        globalne_wyszukiwanie_autora(querysets, self.q)
        globalne_wyszukiwanie_zrodla(querysets, self.q)
        globalne_wyszukiwanie_scientist(querysets, self.q)
        globalne_wyszukiwanie_journal(querysets, self.q)
        globalne_wyszukiwanie_publication(querysets, self.q)

        # Add publication querysets
        self._add_publication_querysets(querysets)

        # ``StaffRequired`` wpuszcza każdego pracownika — podpowiedzi danego
        # modelu (publikacje, autorzy, użytkownicy, rekordy PBN…) dostaje
        # tylko ten, kto może oglądać jego listę w adminie (prawo ``view``
        # albo ``change``; superużytkownik ma wszystkie).
        querysets = [qs for qs in querysets if self._moze_ogladac(qs.model)]

        # Store Django apps and models separately (don't add to QuerySetSequence)
        self.django_items = self.get_django_apps_and_models()
        self.ustawienia = wyszukaj_ustawienia_uczelni(
            getattr(self, "request", None), self.q
        )

        ret = QuerySetSequence(*querysets)
        return self.mixup_querysets(ret)
