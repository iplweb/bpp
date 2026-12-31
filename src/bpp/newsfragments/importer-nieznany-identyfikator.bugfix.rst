Importer publikacji: identyfikator, którego źródło nie zna, nie jest już
pokazywany jak awaria. Wcześniej taki import miał na liście „Sesje
importu” czerwoną etykietę „Błąd importu” i nagłówek „Import publikacji
nie powiódł się”, choć importer zadziałał poprawnie, a zły był numer. Teraz
ma szarą etykietę „Nie znaleziono w źródle” i nagłówek „Źródło nie zna tego
identyfikatora” (CrossRef, DataCite, PubMed, PBN, EPO); na liście „Import
wielu DOI” zamiast „Błąd pobierania” jest „Nie znaleziono w źródle”.
Przyciski „Spróbuj ponownie” i „Popraw i pobierz ponownie” zostają. Błędy
połączenia i inne awarie wyglądają jak dotąd; filtr „Tylko błędy importu”
nadal pokazuje także importy nieznalezione w źródle.

Gdy CrossRef nie zna numeru DOI, importer sprawdza go w rejestrze doi.org
i nie każe szukać literówki tam, gdzie jej nie ma: dla numeru, którego
wydawca nie zarejestrował (choć podaje go na stronie artykułu), pisze, że
DOI nie jest zarejestrowany, i radzi import ze strony WWW albo z BibTeX-a;
dla numeru nadanego przez DataCite wskazuje źródło DataCite, a dla innej
agencji podaje jej nazwę. Gdy rejestr nie odpowiada, zostaje dotychczasowy
komunikat.
