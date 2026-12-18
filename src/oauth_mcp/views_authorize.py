"""Ekran zgody OAuth dla asystentów AI (MCP) i innych klientów API.

Przy zakresie ``write`` użytkownik musi zaznaczyć, że rozumie, iż asystent AI
może się pomylić. Sprawdzamy to po stronie serwera: POST z „Zezwól” bez
zaznaczenia wraca na ekran zgody z komunikatem, zamiast wydać kod autoryzacji.
"""

from urllib.parse import urlencode

from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext_noop
from oauth2_provider.views import AuthorizationView

from bpp.permissions import moze_wprowadzac_dane

#: Opisy zakresów z ``OAUTH2_PROVIDER["SCOPES"]`` (settings) — tu tylko, żeby
#: trafiły do katalogu tłumaczeń; szablon zgody tłumaczy je ``{% translate %}``
#: (FD 669). Przy zmianie opisu w settings zmień go także tutaj.
OPISY_ZAKRESOW = (
    gettext_noop("Odczyt danych BPP w Twoim imieniu"),
    gettext_noop(
        "Tworzenie i poprawianie rekordów prac w Twoim imieniu "
        "(tylko gdy masz uprawnienia redaktora)"
    ),
)

#: Nazwa pola potwierdzenia na ekranie zgody (zakres ``write``).
POLE_POTWIERDZENIA = "rozumiem_ryzyko_ai"

#: Parametr GET, po którym ekran zgody pokazuje komunikat o brakującym
#: potwierdzeniu.
PARAMETR_BRAK_POTWIERDZENIA = "brak_potwierdzenia"

#: Pola formularza zgody, które wracają do adresu ekranu zgody.
_POLA_OAUTH = (
    "response_type",
    "client_id",
    "redirect_uri",
    "scope",
    "state",
    "code_challenge",
    "code_challenge_method",
    "nonce",
    "claims",
)


def _prosi_o_zapis(scope) -> bool:
    return "write" in (scope or "").split()


class AutoryzacjaBPPView(AuthorizationView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["pole_potwierdzenia"] = POLE_POTWIERDZENIA
        context["brak_potwierdzenia"] = (
            self.request.GET.get(PARAMETR_BRAK_POTWIERDZENIA) == "1"
        )
        context["moze_redagowac"] = moze_wprowadzac_dane(self.request.user)
        return context

    def form_valid(self, form):
        zgoda = form.cleaned_data.get("allow")
        if (
            zgoda
            and _prosi_o_zapis(form.cleaned_data.get("scope"))
            and self.request.POST.get(POLE_POTWIERDZENIA) != "1"
        ):
            return redirect(self._adres_ekranu_zgody(form.cleaned_data))
        return super().form_valid(form)

    @staticmethod
    def _adres_ekranu_zgody(dane) -> str:
        parametry = [(k, dane[k]) for k in _POLA_OAUTH if dane.get(k)]
        # RFC 8707: kilka zasobów to powtórzony parametr ``resource``;
        # ukryte pole formularza trzyma je rozdzielone spacją.
        parametry += [("resource", r) for r in (dane.get("resource") or "").split()]
        parametry.append((PARAMETR_BRAK_POTWIERDZENIA, "1"))
        return reverse("oauth2_provider:authorize") + "?" + urlencode(parametry)
