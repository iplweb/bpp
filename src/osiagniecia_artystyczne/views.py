from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import escape
from django.utils.translation import gettext as _
from django.views import View
from django.views.generic import DetailView, ListView

from bpp.metadane_cytowan import odnosnik_autora
from bpp.models import Uczelnia
from bpp.seo import StronaSeo, bez_pustych

from .forms import FORMSETY, Osiagniecie_ArtystyczneForm, UwagiForm
from .models import Osiagniecie_Artystyczne, StatusOsiagniecia
from .powiadomienia import powiadom_redakcje
from .widocznosc import moze_widziec_ukryte


def formularz_dostepny(request):
    """Czy uczelnia włączyła zgłaszanie osiągnięć artystycznych."""
    uczelnia = Uczelnia.objects.get_for_request(request)
    return uczelnia is not None and uczelnia.sprawdz_uprawnienie(
        "formularz_zglaszania_osiagniec_artystycznych", request, "ignoruj_grupe"
    )


class ZglosOsiagniecieView(LoginRequiredMixin, View):
    """Zgłoszenie osiągnięcia przez pracownika (nowe albo poprawa własnego,
    jeszcze nieprzyjętego zgłoszenia). Zapis tworzy rekord ze statusem
    „zgłoszone” — redaktor akceptuje go w module redagowania."""

    template_name = "osiagniecia_artystyczne/formularz.html"

    def _obiekt(self, request, pk):
        if pk is None:
            return None
        obj = get_object_or_404(Osiagniecie_Artystyczne, pk=pk)
        if not obj.moze_edytowac_zglaszajacy(request.user):
            raise Http404("Tego zgłoszenia nie można już poprawiać.")
        return obj

    def _formularze(self, request, obj, data=None):
        form = Osiagniecie_ArtystyczneForm(data, instance=obj)
        formsety = [
            {
                "prefiks": prefiks,
                "naglowek": naglowek,
                "opis": opis,
                "formset": klasa(data, instance=obj, prefix=prefiks),
            }
            for prefiks, klasa, naglowek, opis in FORMSETY
        ]
        uwagi = UwagiForm(
            data,
            initial={"uwagi_zglaszajacego": obj.uwagi_zglaszajacego if obj else ""},
        )
        return form, formsety, uwagi

    def _initial_autora(self, request, formsety):
        """Nowe zgłoszenie: pierwszy autor = autor powiązany z kontem."""
        autor = getattr(request.user, "autor", None)
        if autor is not None and getattr(request.user, "autor_potwierdzony", False):
            formsety[0]["formset"].forms[0].initial["autor"] = autor.pk

    def _render(self, request, obj, form, formsety, uwagi):
        media = form.media
        for f in formsety:
            media += f["formset"].media
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "formsety": formsety,
                "uwagi": uwagi,
                "object": obj,
                "media": media,
            },
        )

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not formularz_dostepny(request):
            raise Http404("Zgłaszanie osiągnięć artystycznych jest wyłączone.")
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, pk=None):
        obj = self._obiekt(request, pk)
        form, formsety, uwagi = self._formularze(request, obj)
        if obj is None:
            self._initial_autora(request, formsety)
        return self._render(request, obj, form, formsety, uwagi)

    def post(self, request, pk=None):
        obj = self._obiekt(request, pk)
        form, formsety, uwagi = self._formularze(request, obj, request.POST)
        poprawne = form.is_valid() & uwagi.is_valid()
        for f in formsety:
            poprawne &= f["formset"].is_valid()
        if not poprawne:
            return self._render(request, obj, form, formsety, uwagi)

        with transaction.atomic():
            rekord = form.save(commit=False)
            rekord.status = StatusOsiagniecia.ZGLOSZONE
            # Uwagi redaktora dotyczyły poprzedniej wersji (zostają w historii).
            rekord.przyczyna_zwrotu = ""
            rekord.uwagi_zglaszajacego = uwagi.cleaned_data["uwagi_zglaszajacego"]
            if obj is None:
                rekord.zglosil = request.user
            rekord.save()
            for f in formsety:
                f["formset"].instance = rekord
                f["formset"].save()

        if not powiadom_redakcje(request, rekord):
            messages.warning(
                request,
                "Zgłoszenie zapisano, ale nie udało się wysłać powiadomienia "
                "do redakcji. Prosimy dać znać redaktorowi BPP.",
            )
        messages.success(
            request,
            "Dziękujemy! Zgłoszenie trafiło do redaktora BPP. Po akceptacji "
            "osiągnięcie pojawi się w Twoim profilu i raporcie.",
        )
        return redirect("osiagniecia_artystyczne:moje")


class MojeZgloszeniaView(LoginRequiredMixin, ListView):
    template_name = "osiagniecia_artystyczne/moje.html"
    context_object_name = "zgloszenia"

    def get_queryset(self):
        return (
            Osiagniecie_Artystyczne.objects.filter(zglosil=self.request.user)
            .select_related("rodzaj")
            .order_by("-utworzono")
        )

    def get_context_data(self, **kwargs):
        kwargs["formularz_dostepny"] = formularz_dostepny(self.request)
        return super().get_context_data(**kwargs)


def _kraj(kraj):
    return {"@type": "Country", "name": kraj.nazwa} if kraj else None


def seo_osiagniecia(request, osiagniecie, autorzy):
    """Metadane publicznej strony osiągnięcia.

    ``CreativeWork``: rodzaje POL-on opisują udział autora (reżyseria, rola,
    występ), a nie typ dzieła, więc trafniejszego typu nie da się ustalić.
    """
    tytul = " ".join(osiagniecie.tytul.split())
    charakterystyka = " ".join(osiagniecie.charakterystyka.split())
    osoby = [
        {
            "@type": "Person",
            **odnosnik_autora(request, a.autor),
            "name": f"{a.autor.imiona} {a.autor.nazwisko}".strip(),
        }
        for a in autorzy
    ]
    naglowek = ", ".join(
        str(x) for x in (*(o["name"] for o in osoby), osiagniecie.rok) if x
    )
    tresc = charakterystyka or str(osiagniecie.typ or osiagniecie.rodzaj)
    sciezka = osiagniecie.get_absolute_url()
    # Pola są zwykłym tekstem, a ``StronaSeo`` usuwa z wartości znaczniki
    # HTML — ``escape`` chroni znaki „<” i „&” należące do treści.
    seo = StronaSeo(
        request,
        tytul=escape(tytul),
        opis=escape(". ".join(x for x in (naglowek, tresc) if x)),
        sciezka=sciezka,
        okruszki=[(_("Osiągnięcie artystyczne"), sciezka)],
        typ_og="article",
    )
    wydawca = osiagniecie.nazwa_wydawcy.strip()
    seo.wezly.append(
        bez_pustych(
            {
                "@type": "CreativeWork",
                "@id": seo.url,
                "url": seo.url,
                "name": tytul,
                "description": charakterystyka or seo.opis,
                "genre": osiagniecie.dyscyplina.nazwa,
                "creator": osoby,
                "dateCreated": str(osiagniecie.rok_realizacji or ""),
                "datePublished": str(osiagniecie.rok_upublicznienia or ""),
                "locationCreated": _kraj(osiagniecie.kraj_realizacji),
                "publisher": {"@type": "Organization", "name": wydawca}
                if wydawca
                else None,
                "award": [
                    f"{n.nazwa_konkursu} ({n.rok})" if n.rok else n.nazwa_konkursu
                    for n in osiagniecie.nagrody.all()
                ],
            }
        )
    )
    return seo


class SzczegolyView(DetailView):
    """Strona osiągnięcia. Publiczna dla zaakceptowanych i widocznych;
    pozostałe widzi zespół redakcji, autorzy i zgłaszający."""

    template_name = "osiagniecia_artystyczne/szczegoly.html"
    context_object_name = "osiagniecie"

    def get_queryset(self):
        return Osiagniecie_Artystyczne.objects.select_related(
            "dyscyplina",
            "rodzaj",
            "typ",
            "zasieg",
            "kraj_realizacji",
            "kraj_upublicznienia",
        ).prefetch_related("nagrody__kraj")

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if obj.zaakceptowane and obj.widoczne_publicznie:
            return obj
        user = self.request.user
        if user.is_authenticated and (
            obj.zglosil_id == user.pk
            or any(
                moze_widziec_ukryte(self.request, a.autor)
                for a in obj.autorzy_set.select_related("autor")
            )
        ):
            return obj
        raise Http404

    def get_context_data(self, **kwargs):
        obj = self.object
        autorzy = list(obj.autorzy_dla_opisu())
        publiczne = obj.zaakceptowane and obj.widoczne_publicznie
        # Podgląd dla redakcji i zgłaszającego: bez metadanych, z noindex.
        seo = seo_osiagniecia(self.request, obj, autorzy) if publiczne else None
        return super().get_context_data(
            autorzy=autorzy, publiczne=publiczne, seo=seo, **kwargs
        )
