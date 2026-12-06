SESSION_KEY = "zglos_prace_rok"

#: Klucz w ``extra_data`` kreatora: autorzy z pliku PDF, w kolejności z pliku
#: (``pdf_autorzy.pozycje_autorow``: ``{"autor": pk}`` albo opis tekstowy).
PDF_AUTORZY_KEY = "pdf_autorzy"

#: Klucz w ``extra_data`` kreatora: zgłoszenie zaczęte od pliku PDF
#: (``pdf_metadane.PdfStartView``) — dane odczytane z pliku i rozpoznany
#: rodzaj/forma dostępu do pokazania na ekranie „Sprawdź dane”.
PDF_START_KEY = "pdf_start"

#: Klucz w ``extra_data`` kreatora: lista plików tymczasowych zgłoszenia
#: (``Zgloszenie_PublikacjiWizard.process_step_files``).
PLIKI_EXTRA_KEY = "pliki_list"
