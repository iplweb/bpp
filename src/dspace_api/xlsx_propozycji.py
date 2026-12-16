"""Eksport propozycji odpowiedników w DSpace do pliku XLSX.

Plik służy do przejrzenia porównania „rekord w BPP ↔ rekord w repozytorium”
poza BPP (np. przez bibliotekę uczelni), zanim propozycje zostaną
zatwierdzone albo odrzucone w panelu administracyjnym.
"""

from django.urls import NoReverseMatch, reverse
from django.utils.html import strip_tags
from import_export import resources
from import_export.fields import Field

from bpp.util import site_url_for_request
from dspace_api.links import url_z_handle
from dspace_api.models import Propozycja_Odpowiednika_DSpace

#: Kolejność kolumn w pliku (nazwy pól zasobu).
KOLUMNY = (
    "tytul_bpp",
    "rok_bpp",
    "doi_bpp",
    "adres_bpp",
    "adres_bpp_admin",
    "tytul_dspace",
    "rok_dspace",
    "doi_dspace",
    "handle",
    "adres_dspace",
    "pewnosc",
    "decyzja",
    "id",
)

#: Kolumny z adresami — w pliku są klikalnymi linkami.
KOLUMNY_Z_ADRESAMI = ("adres_bpp", "adres_bpp_admin", "adres_dspace")


class Propozycja_Odpowiednika_DSpaceResource(resources.ModelResource):
    """Porównanie rekordu BPP z proponowanym rekordem w repozytorium.

    Wymaga querysetu z ``prefetch_related("rekord")`` i
    ``select_related("dopasowanie__uczelnia", "content_type")`` — inaczej
    każdy wiersz to osobne zapytania o rekord i uczelnię."""

    tytul_bpp = Field(column_name="Tytuł w BPP")
    rok_bpp = Field(attribute="rok_bpp", column_name="Rok w BPP")
    doi_bpp = Field(column_name="DOI w BPP")
    adres_bpp = Field(column_name="Rekord w BPP (strona)")
    adres_bpp_admin = Field(column_name="Rekord w BPP (redagowanie)")
    tytul_dspace = Field(attribute="tytul_dspace", column_name="Tytuł w repozytorium")
    rok_dspace = Field(attribute="rok_dspace", column_name="Rok w repozytorium")
    doi_dspace = Field(attribute="doi_dspace", column_name="DOI w repozytorium")
    handle = Field(attribute="handle", column_name="Handle w repozytorium")
    adres_dspace = Field(column_name="Rekord w repozytorium (adres)")
    pewnosc = Field(column_name="Pewność dopasowania")
    decyzja = Field(column_name="Decyzja")
    id = Field(attribute="id", column_name="Nr propozycji")

    class Meta:
        model = Propozycja_Odpowiednika_DSpace
        fields = KOLUMNY
        export_order = KOLUMNY

    def __init__(self, request=None, **kwargs):
        super().__init__(**kwargs)
        self.request = request

    def export(self, *args, **kwargs):
        dataset = super().export(*args, **kwargs)
        dataset.title = "Propozycje odpowiedników"
        # Zamrożony tytuł BPP (kolumna A) i wiersz nagłówka.
        dataset.prettyxlsx_freeze_panes = "B2"
        # Adresy klikalne, z pełnym adresem widocznym w komórce.
        dataset.prettyxlsx_visible_url_columns = [
            self.fields[nazwa].column_name for nazwa in KOLUMNY_Z_ADRESAMI
        ]
        return dataset

    def _adres_serwisu(self):
        return site_url_for_request(self.request)

    def dehydrate_tytul_bpp(self, obj):
        return strip_tags(obj.tytul_bpp)

    def dehydrate_doi_bpp(self, obj):
        return getattr(obj.rekord, "doi", None) or ""

    def dehydrate_adres_bpp(self, obj):
        if obj.rekord is None:
            return ""
        return self._adres_serwisu() + reverse(
            "bpp:browse_praca", args=(obj.content_type.model, obj.object_id)
        )

    def dehydrate_adres_bpp_admin(self, obj):
        ct = obj.content_type
        try:
            sciezka = reverse(
                f"admin:{ct.app_label}_{ct.model}_change", args=[obj.object_id]
            )
        except NoReverseMatch:
            return ""
        return self._adres_serwisu() + sciezka

    def dehydrate_adres_dspace(self, obj):
        return url_z_handle(obj.dopasowanie.uczelnia, obj.handle) or obj.url

    def dehydrate_pewnosc(self, obj):
        return obj.get_pewnosc_display()

    def dehydrate_decyzja(self, obj):
        return obj.get_decyzja_display()
