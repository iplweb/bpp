"""Kroki opisu pracy: weryfikacja, klasyfikacja, źródło i punktacja."""

from django.utils.translation import gettext as _
from django.views import View

from ...forms import PunktacjaForm, SourceForm, VerifyForm
from ...models import ImportSession
from ...permissions import ImporterPermissionMixin
from ..helpers import _is_htmx_partial
from ..steps import (
    _is_chapter,
    _render_authors_step,
    _render_klasyfikacja_full,
    _render_klasyfikacja_step,
    _render_punktacja_step,
    _render_review_step,
    _render_source_step,
    _render_verify_full,
    _render_verify_step,
)
from .wspolne import _patent_guard


def _date_to_iso(value):
    """``datetime.date`` → string ISO ``YYYY-MM-DD`` (JSON-owalny) lub None."""
    return value.isoformat() if value else None


class VerifyView(ImporterPermissionMixin, View):
    """Weryfikacja typu publikacji i duplikatów."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        if _is_htmx_partial(request):
            return _render_verify_step(request, session)
        return _render_verify_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        form = VerifyForm(request.POST, ukryty_jezyk=session.ukryty_jezyk)

        if not form.is_valid():
            # Formularz jest w kroku „Klasyfikacja” — tam pokazujemy błędy.
            return _render_klasyfikacja_step(request, session, form=form)

        rodzaj = form.cleaned_data["rodzaj_rekordu"]
        session.rodzaj_rekordu = rodzaj
        # back-compat: downstream (dispatch tworzenia, punktacja, krok źródła)
        # nadal czyta boolean; wyliczamy go z radia.
        session.jest_wydawnictwem_zwartym = rodzaj == ImportSession.RodzajRekordu.ZWARTE
        # Rok wpisany/poprawiony przez operatora → jedyne źródło prawdy o roku.
        # Ustawiamy go tu (najwcześniejszy edytowalny krok), żeby działały
        # kroki zależne od roku: dopasowanie dyscyplin autorów, punktacja
        # źródła, sugestia punktów, tworzenie rekordu.
        session.normalized_data["year"] = form.cleaned_data["rok"]
        session.status = ImportSession.Status.VERIFIED
        session.modified_by = request.user

        if rodzaj == ImportSession.RodzajRekordu.PATENT:
            self._apply_patent_fields(session, form)
            session.save()
            # Patent pomija krok Source (brak źródła/wydawcy) → prosto Autorzy.
            return _render_authors_step(request, session)

        session.charakter_formalny = form.cleaned_data["charakter_formalny"]
        session.typ_kbn = form.cleaned_data["typ_kbn"]
        session.jezyk = form.cleaned_data["jezyk"]
        session.save()

        return _render_source_step(request, session)

    @staticmethod
    def _apply_patent_fields(session, form):
        """Zapisz pola patentowe do ``normalized_data`` i wyczyść stale stan
        nie-patentowy (scenariusz toggle CIAGLE/ZWARTE → PATENT).

        Wszystkie klucze patentowe są zapisywane bezwarunkowo (nawet jako
        ``None``), żeby prefill kroku Verify odróżnił „operator wyczyścił pole"
        (klucz obecny = None) od „pierwsze wejście" (klucz nieobecny → dozwolony
        best-effort z BibTeX).
        """
        cd = form.cleaned_data
        # Patent hardkoduje charakter_formalny/jezyk i nie ma typ_kbn — wyzeruj
        # ewentualne wartości sesyjne (żeby _create_publication nie zbudował
        # z nich common_fields trujących Patent.objects.create()).
        session.charakter_formalny = None
        session.typ_kbn = None
        session.jezyk = None
        # Wyczyść pola źródła/PBN — stale wartości (toggle po kroku Source/PBN)
        # inaczej: uzupelnij_punktacje_z_zrodla wlałaby punktację czasopisma do
        # patentu, a stale pbn_mongo_id → _link_pbn_uid ustawiłby pole pbn_uid,
        # którego Patent NIE MA (create task by się wywalił).
        session.zrodlo = None
        session.wydawca = None
        session.wydawnictwo_nadrzedne = None
        session.wydawnictwo_nadrzedne_w_pbn = None
        session.matched_data.pop("pbn_mongo_id", None)
        session.matched_data.pop("wydawca_opis", None)
        # Punkty policzone na ścieżce czasopisma nie dotyczą patentu (brak
        # źródła) — wyczyść, żeby krok Punktacja patentu nie prefillował ich.
        session.matched_data.pop("punkty_kbn", None)

        nd = session.normalized_data
        nd["patent_number"] = cd.get("numer_zgloszenia") or None
        nd["filing_date"] = _date_to_iso(cd.get("data_zgloszenia"))
        nd["patent_grant_number"] = cd.get("numer_prawa_wylacznego") or None
        nd["grant_date"] = _date_to_iso(cd.get("data_decyzji"))
        nd["patent_holder"] = cd.get("uprawniony") or None
        rodzaj_prawa = cd.get("rodzaj_prawa")
        nd["rodzaj_prawa_id"] = rodzaj_prawa.pk if rodzaj_prawa else None
        nd["wdrozenie"] = cd.get("wdrozenie")
        wydzial = cd.get("wydzial")
        nd["wydzial_id"] = wydzial.pk if wydzial else None


class KlasyfikacjaView(ImporterPermissionMixin, View):
    """Formularz rodzaju rekordu, roku, charakteru, typu MNiSW i języka.

    Krok po „Danych pracy” (``verify``). Zapis idzie przez ``VerifyView.post``
    (formularz wysyła się na adres ``verify``)."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        if _is_htmx_partial(request):
            return _render_klasyfikacja_step(request, session)
        return _render_klasyfikacja_full(request, session)


class SourceView(ImporterPermissionMixin, View):
    """Dopasowanie źródła (czasopisma/wydawcy)."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard
        if _is_htmx_partial(request):
            return _render_source_step(request, session)
        from ..steps import _render_source_full

        return _render_source_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(
            ImportSession,
            pk=session_id,
        )
        guard = _patent_guard(request, session)
        if guard is not None:
            return guard
        form = SourceForm(request.POST)

        if not form.is_valid():
            return _render_source_step(request, session, form=form)

        if session.jest_wydawnictwem_zwartym:
            wydawca = form.cleaned_data.get("wydawca")
            wydawca_opis = form.cleaned_data.get("wydawca_opis", "")
            if not wydawca and not wydawca_opis.strip():
                form.add_error(
                    "wydawca",
                    _("Podaj wydawcę lub wpisz szczegóły wydawcy."),
                )
                return _render_source_step(request, session, form=form)

            # Rozdział wymaga wydawnictwa nadrzędnego
            if _is_chapter(session):
                wn = form.cleaned_data.get("wydawnictwo_nadrzedne")
                wn_pbn = form.cleaned_data.get("wydawnictwo_nadrzedne_w_pbn")
                if not wn and not wn_pbn:
                    form.add_error(
                        "wydawnictwo_nadrzedne",
                        _("Dla rozdziału wymagane jest wydawnictwo nadrzędne."),
                    )
                    return _render_source_step(request, session, form=form)
                if wn and wn_pbn:
                    form.add_error(
                        "wydawnictwo_nadrzedne",
                        _(
                            "Podaj tylko jedno: wydawnictwo"
                            " nadrzędne lub wydawnictwo"
                            " nadrzędne w PBN."
                        ),
                    )
                    return _render_source_step(request, session, form=form)
        else:
            if not form.cleaned_data.get("zrodlo"):
                form.add_error(
                    "zrodlo",
                    _("Źródło jest wymagane dla wydawnictwa ciągłego."),
                )
                return _render_source_step(request, session, form=form)

        session.zrodlo = form.cleaned_data["zrodlo"]
        session.wydawca = form.cleaned_data["wydawca"]
        session.matched_data["wydawca_opis"] = form.cleaned_data.get("wydawca_opis", "")
        session.wydawnictwo_nadrzedne = form.cleaned_data.get("wydawnictwo_nadrzedne")
        session.wydawnictwo_nadrzedne_w_pbn = form.cleaned_data.get(
            "wydawnictwo_nadrzedne_w_pbn"
        )
        session.status = ImportSession.Status.SOURCE_MATCHED
        session.modified_by = request.user
        session.save()

        return _render_authors_step(request, session)


class PunktacjaView(ImporterPermissionMixin, View):
    """Krok sugerowania punktacji ministerialnej."""

    def get(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        if _is_htmx_partial(request):
            return _render_punktacja_step(request, session)
        from ..steps import _render_punktacja_full

        return _render_punktacja_full(request, session)

    def post(self, request, session_id):
        session = self.get_scoped_or_404(ImportSession, pk=session_id)
        form = PunktacjaForm(request.POST)
        if not form.is_valid():
            return _render_punktacja_step(request, session, form=form)

        punkty = form.cleaned_data.get("punkty_kbn")
        session.matched_data["punkty_kbn"] = "" if punkty is None else str(punkty)
        session.status = ImportSession.Status.PUNKTACJA
        session.modified_by = request.user
        session.save()

        # Odpowiednik w PBN wybiera się w kroku 2 — stąd prosto do przeglądu.
        return _render_review_step(request, session)
