Otwarcie zwykłej strony nie obciąża już bazy danych przy podłączaniu
powiadomień na żywo. Strony czekające na wynik operacji (np. importu) działają
jak dotąd: wynik dochodzi także wtedy, gdy operacja skończyła się, zanim
przeglądarka zdążyła się podłączyć.
