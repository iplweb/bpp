OAI-PMH (``/oai/``): zapytanie z datą końcową (``until``) nie kończy się już
błędem serwera, a daty są liczone w czasie UTC, zgodnie z protokołem. Uszkodzony
``resumptionToken`` lub identyfikator dostaje odpowiedź przewidzianą protokołem
zamiast błędu serwera, a znak sterujący w opisie jednej pracy nie wywraca całej
strony wyników. Publikacje zmienione w tej samej chwili mają stałą kolejność na
kolejnych stronach. Działają też zapytania metodą POST.

Tytuły i opisy źródła są zwykłym tekstem, bez znaczników i encji HTML
(``<i>``, ``&amp;``), a odpowiedź ``Identify`` podaje wymagany protokołem adres
administratora. Eksport CERIF (``/cerif-oai/``) nie pomija już pracy, która ma
w tytule znak sterujący, i nie odpowiada błędem serwera na takie znaki
w zapytaniu.
