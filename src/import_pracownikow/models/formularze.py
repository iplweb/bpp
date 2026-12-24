"""Formularze walidujące surowe dane wiersza z pliku."""

from django import forms

from import_common.forms import ExcelDateField


class JednostkaForm(forms.Form):
    nazwa_jednostki = forms.CharField(max_length=10240)
    wydział = forms.CharField(max_length=500, required=False)


class AutorForm(forms.Form):
    nazwisko = forms.CharField(max_length=200)
    imię = forms.CharField(max_length=200)

    numer = forms.IntegerField(required=False)
    orcid = forms.CharField(max_length=19, required=False)
    tytuł_stopień = forms.CharField(max_length=200, required=False)
    pbn_uuid = forms.CharField(required=False, max_length=24, min_length=24)
    bpp_id = forms.IntegerField(required=False)

    stanowisko = forms.CharField(max_length=200, required=False)
    grupa_pracownicza = forms.CharField(max_length=200, required=False)
    data_zatrudnienia = ExcelDateField(required=False)
    data_końca_zatrudnienia = ExcelDateField(required=False)
    # CharField, NIE BooleanField: forms.BooleanField.to_python("N") → bool("N")
    # → True (tylko „false"/„0" dają False), więc „N" (= NIE podstawowe) trafiłby
    # do dane_znormalizowane jako True. Właściwy bool liczy pole WIERSZA z
    # normalize_nullboleanfield(elem[...]) (analyze._przetworz_wiersz); tu tylko
    # zachowujemy surowe „T"/„N" do audytu, bez błędnej koercji.
    podstawowe_miejsce_pracy = forms.CharField(max_length=20, required=False)
    wymiar_etatu = forms.CharField(max_length=200, required=False)
    # email tolerancyjny: CharField (nie EmailField), max_length=128 =
    # Autor.email.max_length — dłuższy adres wywaliłby Autor.objects.create
    # przez nieprzechwycony DataError. Miękkie czyszczenie/porównywarka = Plan 4.
    email = forms.CharField(max_length=128, required=False)
    stopień_służbowy = forms.CharField(max_length=200, required=False)
    stanowisko_dydaktyczne = forms.CharField(max_length=200, required=False)
