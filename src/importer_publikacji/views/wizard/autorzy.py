"""Krok „Autorzy”: dopasowanie, tworzenie, ORCID i PBN UID autorów."""

from django.db import transaction
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views import View

from bpp.models import Uczelnia
from bpp.views.api import ostatnia_dyscyplina, ostatnia_jednostka

from ...forms import AuthorMatchForm
from ...inny_pbn_uid import inny_pbn_uid, jest_zgoda, wiersze_bez_zgody, zapisz_zgode
from ...inny_pbn_uid import komunikat as komunikat_innego_pbn_uid
from ...models import ImportedAuthor, ImportSession
from ...permissions import ImporterPermissionMixin
from ...zrodla import przyjmij_osobe_z_pbn
from ..authors import (
    _create_single_author,
    _create_unmatched_authors,
    _orcid_settable_qs,
    _ustaw_orcid_autora,
    _ustaw_pbn_uid_autora,
    dociagnij_osoby_pbn,
    mozna_ustawic_orcid,
)
from ..helpers import _is_htmx_partial
from ..steps import _render_authors_step, _render_punktacja_step


class AuthorsView(ImporterPermissionMixin, View):
    """Lista autorów z paginacją."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        if _is_htmx_partial(request):
            return _render_authors_step(request, session)
        from ..steps import _render_authors_full

        return _render_authors_full(request, session)


class AuthorCandidatesModalView(ImporterPermissionMixin, View):
    """Zwraca HTML partial z listą kandydatów dla ImportedAuthor.

    Używane w modalu edycji żeby pokazać użytkownikowi listę autorów
    BPP pasujących do importowanego — z metadanymi (pewnosc, powod,
    publikacji_count, ORCID, jednostka) i klikalnym wyborem.
    """

    def get(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        imported_author = get_object_or_404(
            ImportedAuthor, pk=author_id, session=session
        )
        candidates = imported_author.candidates.select_related(
            "autor", "autor__aktualna_jednostka"
        ).order_by("-pewnosc", "-publikacji_count")
        return render(
            request,
            "importer_publikacji/partials/modal_candidates.html",
            {
                "session": session,
                "author": imported_author,
                "candidates": candidates,
            },
        )


class AuthorInfoView(ImporterPermissionMixin, View):
    """Zwraca JSON z metadanymi autora BPP (pk, slug, orcid, pbn_uid_id,
    pbn_url) — używane w modalu edycji do aktualizacji linków do admina/BPP/
    PBN/ORCID po zmianie wybranego autora w select2.

    ``pbn_url`` składa BACKEND (``Autor.link_do_pbn`` z uczelnią z requestu).
    Wcześniej adres sklejał JavaScript z wpisanego na sztywno
    ``https://pbn.nauka.gov.pl/core/#/person/view/``, więc w instalacji
    multi-hosted link prowadził do cudzego (publicznego) PBN. Pusty string,
    gdy autor nie ma PBN UID albo uczelni nie da się ustalić.

    Parameter ``author_id`` to PK ``Autor`` (nie ``ImportedAuthor``).
    """

    def get(self, request, session_id, author_id):
        self.get_scoped_or_404(ImportSession, pk=session_id)
        from bpp.models import Autor, Uczelnia

        autor = get_object_or_404(Autor, pk=author_id)
        uczelnia = Uczelnia.objects.get_for_request(request)
        return JsonResponse(
            {
                "pk": autor.pk,
                "slug": autor.slug,
                "display": str(autor),
                "orcid": autor.orcid or "",
                "pbn_uid_id": autor.pbn_uid_id or "",
                "pbn_url": autor.link_do_pbn(uczelnia=uczelnia) or "",
            }
        )


class AuthorMatchView(ImporterPermissionMixin, View):
    """Aktualizacja dopasowania pojedynczego autora."""

    def _wolno_wybrac(self, request, imported_author, wybrany) -> bool:
        """FD#512: autor z innym PBN UID tylko z jawną zgodą redaktora."""
        if not inny_pbn_uid(imported_author, wybrany) or jest_zgoda(
            imported_author, wybrany
        ):
            return True
        if request.POST.get("inny_pbn_uid") != "1":
            return False
        zapisz_zgode(imported_author, wybrany, request.user)
        return True

    def _odmow(self, request, session, imported_author, wybrany):
        """Inny PBN UID to inna osoba — bez zgody nic nie zapisuj."""
        imported_author.refresh_from_db()
        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {
                "session": session,
                "author": imported_author,
                "row_error": _(
                    "Nie zapisano: %(autor)s ma w BPP inny PBN UID "
                    "(%(pbn_uid_bpp)s) niż osoba w danych pracy "
                    "(%(pbn_uid_pracy)s). Zaznacz w „Edytuj” "
                    "„Tak, wybieram osobę z innym PBN UID”."
                )
                % {
                    "autor": wybrany,
                    "pbn_uid_bpp": wybrany.pbn_uid_id,
                    "pbn_uid_pracy": imported_author.pbn_uid,
                },
            },
        )

    def _uzupelnij_jednostke_i_dyscypline(self, request, session, imported_author):
        if imported_author.matched_dyscyplina:
            imported_author.dyscyplina_source = ImportedAuthor.DyscyplinaSource.MANUAL

        if not imported_author.matched_jednostka:
            imported_author.matched_jednostka = ostatnia_jednostka(
                request,
                imported_author.matched_autor,
            )
        if not imported_author.matched_dyscyplina:
            year = session.normalized_data.get("year")
            if year:
                dyscyplina = ostatnia_dyscyplina(
                    request,
                    imported_author.matched_autor,
                    year,
                )
                imported_author.matched_dyscyplina = dyscyplina
                if dyscyplina:
                    imported_author.dyscyplina_source = (
                        ImportedAuthor.DyscyplinaSource.AUTO_JEDYNA
                    )

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        imported_author = get_object_or_404(
            ImportedAuthor,
            pk=author_id,
            session=session,
        )

        form = AuthorMatchForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                "importer_publikacji/partials/author_row.html",
                {
                    "session": session,
                    "author": imported_author,
                },
            )

        # "Zapisany jako" jest niezależne od stanu dopasowania —
        # user może chcieć ustawić zapis nawet dla niedopasowanego autora.
        zj = (form.cleaned_data.get("zapisany_jako") or "").strip()
        if zj:
            imported_author.zapisany_jako = zj

        # Typ autora (autor/redaktor) — również niezależny od dopasowania.
        typ = form.cleaned_data.get("typ")
        if typ is not None:
            imported_author.typ_ogolny = typ

        wybrany = form.cleaned_data.get("autor")
        if not self._wolno_wybrac(request, imported_author, wybrany):
            return self._odmow(request, session, imported_author, wybrany)

        if form.cleaned_data.get("autor"):
            imported_author.matched_autor = form.cleaned_data["autor"]
            imported_author.match_status = ImportedAuthor.MatchStatus.MANUAL
            imported_author.matched_jednostka = form.cleaned_data.get("jednostka")
            imported_author.matched_dyscyplina = form.cleaned_data.get("dyscyplina")

            self._uzupelnij_jednostke_i_dyscypline(request, session, imported_author)
        else:
            imported_author.match_status = ImportedAuthor.MatchStatus.UNMATCHED
            imported_author.matched_autor = None
            imported_author.matched_jednostka = None
            imported_author.matched_dyscyplina = None
            imported_author.dyscyplina_source = ""

        imported_author.save()

        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {
                "session": session,
                "author": imported_author,
            },
        )


class AuthorDeleteView(ImporterPermissionMixin, View):
    """Usuń pojedynczy wiersz importowanego autora z sesji.

    Freshdesk #332: gdy dostawca (CrossRef / DOI) zwrócił błędny lub
    pusty wpis autora, operator musi móc go usunąć, żeby import mógł
    przebiec bez niego. Usuwamy rekord ``ImportedAuthor`` — kolejne kroki
    odpytują ``session.authors``, więc usunięcie jest trwałe i wiersz nie
    trafi do tworzonego rekordu publikacji. Pozostała luka w polu
    ``order`` nie szkodzi — służy ono tylko do sortowania.
    """

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        imported_author = get_object_or_404(
            ImportedAuthor,
            pk=author_id,
            session=session,
        )
        imported_author.delete()

        # Przerysuj cały krok autorów — statystyki (liczniki dopasowań,
        # niedopasowanych) i przyciski nawigacji muszą się odświeżyć po
        # usunięciu wiersza, więc nie wystarczy zwrócić samego wiersza.
        return _render_authors_step(request, session)


class AuthorCreateNewView(ImporterPermissionMixin, View):
    """Utwórz NOWEGO autora dla pojedynczego wiersza ("Edytuj" → "Utwórz
    nowego autora").

    Pozwala rozwiązać niedopasowany wiersz bezpośrednio z modala edycji,
    bez wracania do zbiorczego żółtego przycisku na górze listy. Tworzy
    (lub dopasowuje po ORCID) rekord ``Autor`` z danych dostawcy
    i przypisuje go do obcej jednostki — reużywa ``_create_single_author``,
    czyli ten sam rdzeń co masowy ``CreateUnmatchedAuthorsView``.

    Opcjonalne pola POST ``nazwisko`` / ``imiona`` / ``zapisany_jako``
    pozwalają skorygować dane przed utworzeniem (np. literówka w danych
    dostawcy). Puste pola → użycie wartości z ``ImportedAuthor``.
    """

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        imported_author = get_object_or_404(
            ImportedAuthor,
            pk=author_id,
            session=session,
        )

        uczelnia = Uczelnia.objects.get_for_request(request)
        obca = uczelnia.obca_jednostka if uczelnia else None
        if not obca:
            return render(
                request,
                "importer_publikacji/partials/author_row.html",
                {
                    "session": session,
                    "author": imported_author,
                    "row_error": _(
                        "Brak skonfigurowanej obcej jednostki w "
                        "ustawieniach uczelni. Skontaktuj się z "
                        "administratorem."
                    ),
                },
            )

        # Korekta danych przed utworzeniem (opcjonalna).
        # Przycięte do długości pól ``ImportedAuthor`` — dłuższy tekst
        # z formularza kończył się błędem bazy (500).
        nazwisko = (request.POST.get("nazwisko") or "").strip()[:255]
        imiona = (request.POST.get("imiona") or "").strip()[:255]
        zapisany_jako = (request.POST.get("zapisany_jako") or "").strip()[:512]
        if nazwisko:
            imported_author.family_name = nazwisko
        if imiona:
            imported_author.given_name = imiona
        if zapisany_jako:
            imported_author.zapisany_jako = zapisany_jako

        dociagnij_osoby_pbn(session, [imported_author])
        utworzony = _create_single_author(imported_author, obca, request.user)

        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {
                "session": session,
                "author": imported_author,
                # ORCID zajęty przez autora z innym PBN UID — nic nie powstało.
                "row_error": "" if utworzony else imported_author.pbn_uwagi,
            },
        )


class AuthorsConfirmView(ImporterPermissionMixin, View):
    """Potwierdź wszystkie dopasowania autorów."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )

        unmatched = session.authors.filter(
            matched_autor=None,
        ).count()
        if unmatched:
            error = ngettext(
                "Nie można przejść dalej — pozostał %(liczba)s "
                "niedopasowany autor. Dopasuj go ręcznie "
                "lub utwórz jako nowego autora w systemie.",
                "Nie można przejść dalej — pozostało %(liczba)s "
                "niedopasowanych autorów. Dopasuj ich ręcznie "
                "lub utwórz jako nowych autorów w systemie.",
                unmatched,
            ) % {"liczba": unmatched}
            return _render_authors_step(request, session, error=error)

        problemy = wiersze_bez_zgody(session)
        if problemy:
            return _render_authors_step(
                request, session, error=komunikat_innego_pbn_uid(problemy)
            )

        # BPP-3V: ta sama osoba na kilku pozycjach z tym samym typem — rekord
        # przyjmuje ją tylko raz, więc tworzenie pracy by się wywróciło.
        from ..publikacja import komunikat_zdublowanych_autorow, zdublowani_autorzy

        zdublowani = zdublowani_autorzy(session)
        if zdublowani:
            return _render_authors_step(
                request, session, error=komunikat_zdublowanych_autorow(zdublowani)
            )

        # FD#749: dopasowany autor bez jednostki nie trafiłby do rekordu.
        # Sesja dodająca autorów do istniejącego rekordu (FD#517) sprawdza
        # to sama, razem z resztą swoich warunków.
        from ...wzbogacanie import dodawanie_autorow
        from ..publikacja import autorzy_bez_jednostki, komunikat_autorow_bez_jednostki

        if not dodawanie_autorow.jest_sesja_wzbogacania(session):
            bez_jednostki = autorzy_bez_jednostki(session)
            if bez_jednostki:
                return _render_authors_step(
                    request,
                    session,
                    error=komunikat_autorow_bez_jednostki(bez_jednostki),
                )

        # FD#517: sesja dodająca autorów do istniejącego rekordu kończy się
        # tutaj — nie przechodzi do punktacji ani tworzenia rekordu.
        if dodawanie_autorow.jest_sesja_wzbogacania(session):
            return dodawanie_autorow.potwierdz(request, session, _render_authors_step)

        session.status = ImportSession.Status.AUTHORS_MATCHED
        session.modified_by = request.user
        session.save()

        return _render_punktacja_step(request, session)


class CreateUnmatchedAuthorsView(ImporterPermissionMixin, View):
    """Utwórz rekordy Autor dla niedopasowanych."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        uczelnia = Uczelnia.objects.get_for_request(request)
        obca = uczelnia.obca_jednostka if uczelnia else None

        if not obca:
            return _render_authors_step(
                request,
                session,
                error=_(
                    "Brak skonfigurowanej obcej jednostki w "
                    "ustawieniach uczelni. Skontaktuj się z "
                    "administratorem."
                ),
            )

        dociagnij_osoby_pbn(
            session,
            session.authors.filter(match_status=ImportedAuthor.MatchStatus.UNMATCHED),
        )
        _create_unmatched_authors(session, obca, request.user)
        return _render_authors_step(request, session)


class AuthorSetOrcidView(ImporterPermissionMixin, View):
    """Ustaw ORCID pojedynczemu autorowi w BPP."""

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        imported = get_object_or_404(
            ImportedAuthor.objects.select_related("matched_autor"),
            pk=author_id,
            session=session,
        )

        if not mozna_ustawic_orcid(imported):
            return HttpResponseBadRequest(
                _("Warunki ustawienia ORCID nie są spełnione.")
            )

        _ustaw_orcid_autora(imported, request.user)

        return render(
            request,
            "importer_publikacji/partials/author_row.html",
            {"session": session, "author": imported},
        )


class AuthorSetPbnUidView(ImporterPermissionMixin, View):
    """Ustaw autorowi BPP odpowiednik w PBN z wiersza importu (FD#512)."""

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        imported = get_object_or_404(
            ImportedAuthor.objects.select_related("matched_autor"),
            pk=author_id,
            session=session,
        )
        if (
            not imported.pbn_uid
            or not imported.matched_autor
            or imported.matched_autor.pbn_uid_id
        ):
            return HttpResponseBadRequest(
                _("Warunki ustawienia PBN UID nie są spełnione.")
            )

        dociagnij_osoby_pbn(session, [imported])
        kontekst = {"session": session, "author": imported}
        blad = _ustaw_pbn_uid_autora(imported, request.user)
        if blad:
            kontekst["row_error"] = blad
        return render(request, "importer_publikacji/partials/author_row.html", kontekst)


class AuthorUsePbnPersonView(ImporterPermissionMixin, View):
    """Przyjmij podpowiedzianą osobę z PBN jako autora z wiersza (FD#512)."""

    def post(self, request, session_id, author_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        with transaction.atomic():
            # Blokada wiersza: dwa kliknięcia naraz nie zgubią pierwotnego zapisu.
            imported = get_object_or_404(
                ImportedAuthor.objects.select_for_update(),
                pk=author_id,
                session=session,
            )
            przyjeto = przyjmij_osobe_z_pbn(
                session, imported, request.POST.get("pbn_uid")
            )
        kontekst = {"session": session, "author": imported}
        if not przyjeto:
            kontekst["row_error"] = _(
                "Ta podpowiedź jest już nieaktualna — odśwież listę autorów."
            )
        return render(request, "importer_publikacji/partials/author_row.html", kontekst)


class AuthorsSetOrcidsView(ImporterPermissionMixin, View):
    """Ustaw ORCIDy grupowo autorom w BPP."""

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        settable = _orcid_settable_qs(session)
        for imported in settable.select_related("matched_autor", "session"):
            _ustaw_orcid_autora(imported, request.user)

        return _render_authors_step(request, session)
