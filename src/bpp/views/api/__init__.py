from decimal import Decimal, InvalidOperation

from django.db import models, transaction
from django.http import HttpResponseForbidden, JsonResponse
from django.http.response import HttpResponseNotFound
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import View

from bpp.models import Autor, Autor_Dyscyplina, Uczelnia, Zrodlo
from bpp.models.abstract import POLA_PUNKTACJI
from bpp.models.praca_habilitacyjna import Praca_Habilitacyjna
from bpp.models.zrodlo import Punktacja_Zrodla
from bpp.permissions import (
    WprowadzanieDanychRequiredMixin,
    moze_korzystac_z_podpowiedzi_zgloszen,
)
from bpp.util.ukryte_statusy import widoczni_autorzy

# Pola punktacji będące liczbami dziesiętnymi (DecimalField). Bibliotekarze
# w Polsce naturalnie wpisują je z przecinkiem dziesiętnym ("3,2"), a
# DecimalField wymaga kropki — bez normalizacji zapis wywala się na
# ValidationError / decimal.InvalidOperation. Pola całkowite (kwartyle)
# celowo pomijamy, żeby nie ruszać wartości nie-dziesiętnych.
POLA_DZIESIETNE = frozenset(
    pole
    for pole in POLA_PUNKTACJI
    if isinstance(Punktacja_Zrodla._meta.get_field(pole), models.DecimalField)
)


class RokHabilitacjiView(WprowadzanieDanychRequiredMixin, View):
    def post(self, request, *args, **kw):
        try:
            autor = Autor.objects.get(pk=int(request.POST.get("autor_pk")))
        except Autor.DoesNotExist:
            return HttpResponseNotFound("Autor")

        # Jawne zapytanie po `objects` (menedżer filtrujący kosz), a NIE po
        # akcesorze odwrotnym. Wcześniej `autor.praca_habilitacyjna` szło przez
        # `ReverseOneToOneDescriptor`, ten pyta `_base_manager` — z definicji
        # NIEprzefiltrowany — i habilitacja z kosza była tą ścieżką nadal
        # osiągalna, więc trzeba było dokładać ręczny warunek na `deleted_at`.
        #
        # Od czasu, gdy `Praca_Habilitacyjna.autor` jest zwykłym `ForeignKey`
        # (warunkowy unique, faza 03), tamten akcesor już nie istnieje.
        # `first()` zamiast `get()`, bo unikalność jest teraz pilnowana
        # warunkowo — a niepowtarzalny jest tylko wiersz ŻYWY, czyli dokładnie
        # ten, którego `objects` szuka.
        habilitacja = Praca_Habilitacyjna.objects.filter(autor=autor).first()
        if habilitacja is None:
            return HttpResponseNotFound("Habilitacja")

        return JsonResponse({"rok": habilitacja.rok})


class PunktacjaZrodlaView(WprowadzanieDanychRequiredMixin, View):
    def post(self, request, zrodlo_id, rok, *args, **kw):
        try:
            z = Zrodlo.objects.get(pk=zrodlo_id)
        except Zrodlo.DoesNotExist:
            return HttpResponseNotFound("Zrodlo")

        try:
            pz = Punktacja_Zrodla.objects.get(zrodlo=z, rok=rok)
        except Punktacja_Zrodla.DoesNotExist:
            return HttpResponseNotFound("Rok")

        # d = dict([(pole, str(getattr(pz, pole))) for pole in POLA_PUNKTACJI])
        d = {pole: getattr(pz, pole) for pole in POLA_PUNKTACJI}
        return JsonResponse(d)


class UploadPunktacjaZrodlaView(WprowadzanieDanychRequiredMixin, View):
    def ok(self):
        return JsonResponse({"result": "ok"})

    @staticmethod
    def zbierz_punktacje(post):
        """Wyciąga z POST pola punktacji, normalizując polski przecinek
        dziesiętny (``"3,2"``) na kropkę dla pól ``DecimalField``.

        Zwraca ``(kw_punktacji, bledne_pola)`` — słownik wartości gotowych
        do zapisu oraz listę pól, których po normalizacji nie dało się
        sparsować jako liczby (zamiast wywalać się gołym 500).
        """
        kw_punktacji = {}
        bledne_pola = []
        for element in list(post.keys()):
            if element not in POLA_PUNKTACJI:
                continue
            value = post.get(element)
            if value == "":
                continue
            value = value or "0.0"
            if element in POLA_DZIESIETNE:
                value = value.replace(",", ".")
                try:
                    value = Decimal(value)
                except InvalidOperation:
                    bledne_pola.append(element)
                    continue
            kw_punktacji[element] = value
        return kw_punktacji, bledne_pola

    @transaction.atomic
    def post(self, request, zrodlo_id, rok, *args, **kw):
        try:
            z = Zrodlo.objects.get(pk=zrodlo_id)
        except Zrodlo.DoesNotExist:
            return HttpResponseNotFound("Zrodlo")

        kw_punktacji, bledne_pola = self.zbierz_punktacje(request.POST)
        if bledne_pola:
            return JsonResponse(
                {
                    "result": "error",
                    "reason": "Nieprawidłowa wartość liczbowa w polach: "
                    + ", ".join(sorted(bledne_pola)),
                },
                status=400,
            )

        try:
            pz = Punktacja_Zrodla.objects.get(zrodlo=z, rok=rok)
        except Punktacja_Zrodla.DoesNotExist:
            Punktacja_Zrodla.objects.create(zrodlo=z, rok=rok, **kw_punktacji)
            return self.ok()

        if request.POST.get("overwrite") == "1":
            for key, value in list(kw_punktacji.items()):
                setattr(pz, key, value or "0.0")
            pz.save()
            return self.ok()
        return JsonResponse(dict(result="exists"))


def ostatnia_jednostka(request, a):
    uczelnia = Uczelnia.objects.get_for_request(request)

    jed = a.aktualna_jednostka
    if jed is None:
        # Brak aktualnej jednostki, spróbuj podpowiedzieć obcą jednostkę:
        if uczelnia is None:
            return None

        else:
            # uczelnia is not None
            if uczelnia.obca_jednostka_id is not None:
                return uczelnia.obca_jednostka
    else:
        return jednostka_dla_uczelni(jed, uczelnia, autor=a)


def jednostka_dla_uczelni(jed, uczelnia, autor=None):
    """Jednostka, którą podpowiadamy dla pracy ``uczelnia``.

    Serwer z kilkoma uczelniami (federacja): autor z aktualną jednostką
    obcą INNEJ uczelni (np. „Obca jednostka UAFM” w pracy UV) dostaje
    jednostkę obcą uczelni pracy — z cudzą obcą jednostką praca miałaby
    afiliację do jednostki, która afiliacji nie przyjmuje.

    FD#721: autor zatrudniony na dwóch uczelniach federacji, którego
    aktualna jednostka należy do INNEJ uczelni, dostaje swoją jednostkę
    na uczelni pracy (o ile podano ``autor`` i takie zatrudnienie ma).
    To samo, gdy aktualną jednostką jest zaślepka importu („Jednostka
    Domyślna …”), a autor ma na uczelni pracy prawdziwą jednostkę.
    """
    from bpp.jednostki_autora import (
        jednostka_autora_na_uczelni,
        jest_zaslepka_importu,
    )

    if (
        autor is not None
        and jed is not None
        and uczelnia is not None
        and (jed.uczelnia_id != uczelnia.pk or jest_zaslepka_importu(jed))
    ):
        na_uczelni = jednostka_autora_na_uczelni(autor, uczelnia)
        if na_uczelni is not None:
            return na_uczelni

    if (
        jed is not None
        and jed.skupia_pracownikow is False
        and uczelnia is not None
        and uczelnia.obca_jednostka_id is not None
        and jed.uczelnia_id != uczelnia.pk
    ):
        return uczelnia.obca_jednostka
    return jed


def ostatnia_dyscyplina(request, a, rok):
    uczelnia = Uczelnia.objects.get_for_request(request)

    if uczelnia is not None and uczelnia.podpowiadaj_dyscypliny and rok:
        ad = Autor_Dyscyplina.objects.filter(autor=a, rok=rok)

        if ad.exists():
            # Jest wpis Autor_Dyscyplina dla tego autora i roku.
            ad = ad.first()
            if (
                ad.dyscyplina_naukowa_id is not None
                and ad.subdyscyplina_naukowa_id is not None
            ):
                return None

            return ad.dyscyplina_naukowa or ad.subdyscyplina_naukowa


@method_decorator(csrf_exempt, name="dispatch")
class OstatniaJednostkaIDyscyplinaView(View):
    """Zwraca jako JSON ostatnią jednostkę danego autora oraz ewentualnie jego
    dyscyplinę naukową, w sytuacji gdy jest ona jedna i określona na dany rok.

    Widok jest ŚWIADOMIE dostępny bez roli redaktora, bez logowania i bez
    CSRF — dla każdego, komu uczelnia udostępnia formularz zgłaszania prac
    (ta sama reguła, co ``Dyscyplina_Naukowa_PrzypisanieAutocomplete``).
    Każda z poniższych bramek była tu osobnym błędem:

    - ``WprowadzanieDanychRequiredMixin`` (``e892142ff``) → 403 dla każdego
      zgłaszającego bez roli redaktora (Rollbar #4283-4294 i ~19 bliźniaczych),
    - ``LoginRequiredMixin`` (``84673573c``) → 302 na login dla anonimów,
    - CSRF → wymóg świeżego tokenu z formularza.

    Konsumentem jest ``autorform_dependant.js``, ładowany do PUBLICZNEGO
    formularza ``zglos_publikacje`` (patrz ``zglos_publikacje.forms``), którego
    ``Zgloszenie_PublikacjiWizard`` nie ma żadnej bramki logowania. Odcięci
    użytkownicy tracili podpowiedź jednostki i dyscypliny PO CICHU, bo to AJAX
    — ``.done()`` po prostu się nie wykonywał.

    Dlaczego poluzowanie jest bezpieczne:

    - widok niczego nie MUTUJE — czyta ``Autor``/``Autor_Dyscyplina`` i zwraca
      JSON; CSRF chroni wyłącznie przed wymuszoną zmianą stanu, więc na
      czystym odczycie nie wnosi ochrony, a psuje konsumenta,
    - nie-redaktor dostaje dane tylko autorów widocznych w wyszukiwaniu
      (``pokazuj_w_wyszukiwaniu`` — tych samych, których podpowiada mu
      formularz zgłoszenia); dla pozostałych odpowiedź jest taka, jak dla
      nieistniejącego autora, a przy wyłączonym formularzu zgłoszeń — 403,
    - podpowiadanie dyscypliny i tak pozostaje pod kontrolą wdrożenia przez
      ``Uczelnia.podpowiadaj_dyscypliny`` (patrz :func:`ostatnia_dyscyplina`).

    Bramki redaktorskie zostają na widokach MUTUJĄCYCH obok — pilnuje tego
    ``test_pozostale_api_nadal_wymagaja_uprawnien_redaktorskich``.
    """

    def post(self, request, *args, **kw):
        if not moze_korzystac_z_podpowiedzi_zgloszen(request):
            return HttpResponseForbidden()

        autorzy = widoczni_autorzy(
            Autor.objects.all(), request, lookup="pokazuj_w_wyszukiwaniu"
        )
        try:
            a = autorzy.get(pk=int(request.POST.get("autor_id", None)))
        except (Autor.DoesNotExist, TypeError, ValueError):
            return JsonResponse({"status": "error", "reason": "autor nie istnieje"})

        ost_jed = ostatnia_jednostka(request, a)

        ret = {}

        if ost_jed is None:
            ret.update(dict(jednostka_id=None, nazwa=None, status="ok"))
        else:
            ret.update(
                dict(
                    jednostka_id=ost_jed.pk,
                    nazwa=ost_jed.nazwa,
                    # FD#640: JS odznacza „Afiliuje” dla jednostki obcej.
                    jednostka_przyjmuje_afiliacje=ost_jed.przyjmuje_afiliacje(),
                    status="ok",
                )
            )

        try:
            rok = int(request.POST.get("rok"))
        except (TypeError, ValueError):
            rok = None

        # FD#640: formularz zgłaszania prac ukrywa pole dyscypliny dla autora
        # spoza uczelni i ustawia mu jednostkę obcą uczelni
        # (``autorform_dependant.js``, tylko pola oznaczone ``data-*``).
        uczelnia = Uczelnia.objects.get_for_request(request)
        ret["autor_uczelni"] = a.jest_autorem_uczelni(uczelnia)
        if (
            not ret["autor_uczelni"]
            and uczelnia is not None
            and uczelnia.obca_jednostka_id is not None
        ):
            ret["obca_jednostka_id"] = uczelnia.obca_jednostka_id
            ret["obca_jednostka_nazwa"] = uczelnia.obca_jednostka.nazwa

        ost_dys = ostatnia_dyscyplina(request, a, rok)

        if ost_dys is not None:
            ret["dyscyplina_nazwa"] = ost_dys.nazwa
            ret["dyscyplina_id"] = ost_dys.pk
            ret["status"] = "ok"

        return JsonResponse(ret)
