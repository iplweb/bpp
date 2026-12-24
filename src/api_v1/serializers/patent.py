from rest_framework import serializers
from taggit.serializers import TagListSerializerField

from api_v1.serializers.util import (
    AbsoluteUrlSerializerMixin,
    ListaSlowSerializerField,
    Wydawnictwo_AutorSerializerMixin,
    WydawnictwoSerializerMixin,
)
from bpp.models import Patent, Patent_Autor


class Patent_AutorSerializer(
    Wydawnictwo_AutorSerializerMixin, serializers.HyperlinkedModelSerializer
):
    rekord = serializers.HyperlinkedRelatedField(
        view_name="api_v1:patent-detail", read_only=True
    )

    class Meta:
        model = Patent_Autor
        fields = [
            "id",
            "autor",
            "jednostka",
            "zapisany_jako",
            "typ_odpowiedzialnosci",
            "afiliuje",
            "zatrudniony",
            "kolejnosc",
            "rekord",
            "procent",
            "dyscyplina_naukowa",
        ]


class PatentSerializer(
    AbsoluteUrlSerializerMixin,
    WydawnictwoSerializerMixin,
    serializers.HyperlinkedModelSerializer,
):
    slowa_kluczowe = TagListSerializerField()
    slowa_kluczowe_eng = ListaSlowSerializerField()

    # FK -> bpp.Rodzaj_Prawa_Patentowego (ModelZNazwa; __str__ zwraca nazwa).
    # Goły ``RelatedField`` jest abstrakcyjny (brak to_representation) i wywala
    # serializację patentu z ustawionym rodzaj_prawa. StringRelatedField daje
    # ``nazwa`` i jest spójny z resztą API (zasieg, licencja, status_korekty...).
    rodzaj_prawa = serializers.StringRelatedField(read_only=True)

    # Faza B (#438) II-2: ``Patent.wydzial`` to teraz FK->Jednostka (korzeń
    # drzewa, mirror dawnego Wydzial) — link musi wskazywać jednostka-detail.
    wydzial = serializers.HyperlinkedRelatedField(
        view_name="api_v1:jednostka-detail", read_only=True
    )

    autorzy_set = serializers.HyperlinkedRelatedField(
        many=True, view_name="api_v1:patent_autor-detail", read_only=True
    )

    class Meta:
        model = Patent
        fields = [
            "id",
            #
            "tytul_oryginalny",
            #
            "data_zgloszenia",
            "numer_zgloszenia",
            "data_decyzji",
            "data_opublikowania",
            "numer_prawa_wylacznego",
            "rodzaj_prawa",
            "typ_patentu",
            "kraj",
            "pierwszenstwo_nr_zgloszenia",
            "wdrozenie",
            "wydzial",
            "uprawnieni",
            #
            "rok",
            "status_korekty",
            #
            "jezyk",
            "jezyk_alt",
            "charakter_formalny",
            "typ_kbn",
            "typ_mnisw",
            #
            "www",
            "dostep_dnia",
            "public_www",
            "public_dostep_dnia",
            #
            "pbn_id",
            #
            "impact_factor",
            "punkty_kbn",
            "punkty_mnisw",
            #
            "informacje",
            "szczegoly",
            "uwagi",
            "slowa_kluczowe",
            "slowa_kluczowe_eng",
            "strony",
            "tom",
            #
            "utworzono",
            "ostatnio_zmieniony",
            #
            "absolute_url",
            #
            "tekst_przed_pierwszym_autorem",
            "autorzy_set",
            "tekst_po_ostatnim_autorze",
        ]
