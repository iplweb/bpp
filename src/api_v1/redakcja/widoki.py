"""Widoki ``/api/v1/redakcja/`` — spec:
``docs/deweloper/spec-redakcja-przez-api-i-mcp.md``.

Kody odpowiedzi: podgląd zawsze 200 (także z błędami — to wynik podglądu,
nie błąd żądania); zapis 201/200, a gdy się nie udał (zły token, błędy
walidacji) — 400 z tym samym kształtem JSON-a (``zapisano: false``,
``bledy``). Błędy żądania (brak uprawnień, nieznany rekord) — zwykłe kody
DRF.
"""

from contextlib import contextmanager

from django.core.exceptions import ValidationError
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from bpp.models import Uczelnia
from bpp.util.uczelnia_scope import scope_publikacje_do_uczelni
from bpp.wersjonowanie import jako_uzytkownik
from bpp.zrodlo_zmian import ZRODLO_API, zrodlo_zmian

from . import dopasowanie, operacje
from . import pdf as pdf_mod
from . import pola as pola_mod
from . import token as token_mod
from .typy import TYPY, WZORZEC_TYPU, model_typu
from .uprawnienia import MozeRedagowac, ma_uprawnienie_modelu

TYP = rf"(?P<typ>{WZORZEC_TYPU})"
REKORD = rf"{TYP}/(?P<pk>[0-9]+)"

PRAWDA = (True, "true", "True", "1", 1, "on", "tak")


def _tresc(request):
    """Treść żądania jako zwykły słownik (multipart: bez pliku)."""
    dane = request.data
    if hasattr(dane, "getlist"):
        return {k: dane.get(k) for k in dane if k != "plik"}
    return dict(dane) if isinstance(dane, dict) else {}


class RedakcjaViewSet(viewsets.ViewSet):
    """Tworzenie i poprawianie prac, pliki, historia i przywracanie wersji.

    Każda operacja zapisu: najpierw bez ``zatwierdz`` (podgląd + ``token``),
    potem z ``zatwierdz: true`` i tym tokenem."""

    permission_classes = [MozeRedagowac]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    # --- pomocniki -----------------------------------------------------

    def _uczelnia(self):
        return Uczelnia.objects.get_for_request(self.request)

    def _kontekst(self):
        return operacje.Kontekst(
            user=self.request.user,
            uczelnia=self._uczelnia(),
            aplikacja=getattr(self.request.auth, "application", None),
            request=self.request._request,
        )

    @contextmanager
    def _historia(self, ctx):
        """Rewizje: autor = użytkownik żądania (także z tokenu OAuth, którego
        ``UzytkownikHistoriiMiddleware`` nie widzi), źródło „API / MCP” z nazwą
        aplikacji OAuth."""
        with (
            zrodlo_zmian(ZRODLO_API, aplikacja=ctx.aplikacja),
            jako_uzytkownik(ctx.user),
        ):
            yield

    def _wymagaj(self, model, akcja):
        if not ma_uprawnienie_modelu(self.request.user, model, akcja):
            raise PermissionDenied(
                f"Brak uprawnienia „{akcja}” dla {model._meta.verbose_name_plural}."
            )

    def _rekord(self, model, pk):
        qs = model._default_manager.all()
        if not self.request.user.is_superuser:
            qs = scope_publikacje_do_uczelni(qs, self._uczelnia())
        obj = qs.filter(pk=pk).first()
        if obj is None:
            raise NotFound("Brak takiego rekordu w zakresie Twojej uczelni.")
        return obj

    def _wykonaj(self, operacja, tresc, stan, uruchom, *, dodatkowo=b"", nowy=False):
        """Wspólny przebieg podgląd → zapis z tokenem."""
        zatwierdz = tresc.get("zatwierdz") in PRAWDA
        skrot = token_mod.skrot_tresci(tresc, dodatkowo)
        user = self.request.user
        if zatwierdz:
            blad = token_mod.sprawdz(
                tresc.get("token"),
                user=user,
                operacja=operacja,
                skrot=skrot,
                stan=stan,
            )
            if blad:
                return Response(
                    {"podglad": False, "zapisano": False, "bledy": [blad]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        ctx = self._kontekst()
        with self._historia(ctx):
            wynik = uruchom(ctx, zatwierdz)
        cialo = {
            "podglad": not zatwierdz,
            **wynik.dane,
            "bledy": wynik.bledy,
            "ostrzezenia": wynik.ostrzezenia,
        }
        if wynik.kandydaci:
            cialo["kandydaci_autorow"] = wynik.kandydaci
        if not zatwierdz:
            cialo["mozna_zatwierdzic"] = not wynik.bledy
            if not wynik.bledy:
                cialo["token"] = token_mod.wystaw(
                    user=user, operacja=operacja, skrot=skrot, stan=stan
                )
            return Response(cialo)
        cialo["zapisano"] = not wynik.bledy
        if wynik.bledy:
            return Response(cialo, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            cialo, status=status.HTTP_201_CREATED if nowy else status.HTTP_200_OK
        )

    # --- endpointy -----------------------------------------------------

    def list(self, request):
        return Response(
            {
                "opis": "Redagowanie prac. Każdy zapis: podgląd (bez "
                "„zatwierdz”) → zapis z „zatwierdz”: true i tokenem z podglądu.",
                "typy": list(TYPY),
                "operacje": {
                    "pola/<typ>/": "GET — pola, które można ustawić",
                    "dopasuj/": "POST — dopasowanie autorów, źródła, duplikatów",
                    "pdf/": "POST — metadane z PDF-a (GROBID) + dopasowanie",
                    "<typ>/": "POST — utwórz rekord (dane, autorzy)",
                    "<typ>/<id>/zmien/": "POST — zmień pola (zmiany) i/lub autorów",
                    "<typ>/<id>/plik/": "POST — dołącz plik (multipart albo base64)",
                    "<typ>/<id>/historia/": "GET — wersje rekordu",
                    "<typ>/<id>/przywroc/": "POST — przywróć wersję",
                },
                "uzytkownik": str(request.user),
            }
        )

    @action(detail=False, methods=["get"], url_path=rf"pola/{TYP}")
    def pola(self, request, typ):
        model = model_typu(typ)
        return Response({"typ": typ, "pola": pola_mod.opis_pol(model)})

    @action(detail=False, methods=["post"], url_path="dopasuj")
    def dopasuj(self, request):
        return Response(dopasowanie.dopasuj(_tresc(request)))

    @action(detail=False, methods=["post"], url_path="pdf")
    def pdf(self, request):
        """Metadane z PDF-a (GROBID) i dopasowanie z bazą — bez zapisu.

        Każdy błąd (brak GROBID-a, nie-PDF, GROBID zajęty/niedostępny) to 400
        z ``bledy``: bpp-mcp oddaje modelowi treść 400, a 404/5xx zamienia na
        ogólnikowy komunikat, w którym zginęłoby „GROBID nie jest włączony”.
        """
        tresc = _tresc(request)
        try:
            bajty, nazwa = operacje.zawartosc_pliku(tresc, request.FILES.get("plik"))
            wynik = pdf_mod.analizuj(
                bajty, nazwa, dopasuj=tresc.get("dopasuj", True) in PRAWDA
            )
        except ValidationError as e:
            return Response({"bledy": e.messages}, status=status.HTTP_400_BAD_REQUEST)
        except pdf_mod.BladAnalizy as e:
            # Konkretny powód (nie PDF, brak/zajęty GROBID) — bez niego model
            # nie wie, czy poprawić plik, ponowić, czy przepisać dane sam.
            return Response(
                {"bledy": [e.komunikat]}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(wynik)

    @action(detail=False, methods=["post"], url_path=TYP)
    def utworz(self, request, typ):
        model = model_typu(typ)
        self._wymagaj(model, "add")
        tresc = _tresc(request)
        return self._wykonaj(
            f"utworz:{typ}",
            tresc,
            "",
            lambda ctx, zatwierdz: operacje.utworz(
                model, tresc, ctx, zatwierdz=zatwierdz
            ),
            nowy=True,
        )

    @action(detail=False, methods=["post"], url_path=rf"{REKORD}/zmien")
    def zmien(self, request, typ, pk):
        model = model_typu(typ)
        self._wymagaj(model, "change")
        obj = self._rekord(model, pk)
        tresc = _tresc(request)
        return self._wykonaj(
            f"zmien:{typ}:{pk}",
            tresc,
            token_mod.stan_rekordu(obj),
            lambda ctx, zatwierdz: operacje.zmien(obj, tresc, ctx, zatwierdz=zatwierdz),
        )

    @action(detail=False, methods=["post"], url_path=rf"{REKORD}/plik")
    def plik(self, request, typ, pk):
        model = model_typu(typ)
        self._wymagaj(model, "change")
        obj = self._rekord(model, pk)
        tresc = _tresc(request)
        try:
            bajty, nazwa = operacje.zawartosc_pliku(tresc, request.FILES.get("plik"))
        except ValidationError as e:
            return Response({"bledy": e.messages}, status=status.HTTP_400_BAD_REQUEST)
        # Treść base64 nie trafia do skrótu dwa razy — liczy się sam plik.
        tresc_bez_pliku = {k: v for k, v in tresc.items() if k != "plik_base64"}
        tresc_bez_pliku["zatwierdz"] = tresc.get("zatwierdz")
        tresc_bez_pliku["token"] = tresc.get("token")
        return self._wykonaj(
            f"plik:{typ}:{pk}",
            tresc_bez_pliku,
            token_mod.stan_rekordu(obj),
            lambda ctx, zatwierdz: operacje.dolacz_plik(
                obj, tresc_bez_pliku, bajty, nazwa, ctx, zatwierdz=zatwierdz
            ),
            dodatkowo=bajty,
        )

    @action(detail=False, methods=["get"], url_path=rf"{REKORD}/historia")
    def historia(self, request, typ, pk):
        model = model_typu(typ)
        obj = self._rekord(model, pk)
        return Response(
            {**operacje.adresy(obj), "opis": str(obj), "wersje": operacje.historia(obj)}
        )

    @action(detail=False, methods=["post"], url_path=rf"{REKORD}/przywroc")
    def przywroc(self, request, typ, pk):
        model = model_typu(typ)
        self._wymagaj(model, "change")
        obj = self._rekord(model, pk)
        tresc = _tresc(request)
        try:
            wersja = int(tresc.get("wersja"))
        except (TypeError, ValueError):
            return Response(
                {"bledy": ["Podaj „wersja”: ID wersji z …/historia/."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return self._wykonaj(
            f"przywroc:{typ}:{pk}",
            tresc,
            token_mod.stan_rekordu(obj),
            lambda ctx, zatwierdz: operacje.przywroc(
                obj, wersja, ctx, zatwierdz=zatwierdz
            ),
        )
