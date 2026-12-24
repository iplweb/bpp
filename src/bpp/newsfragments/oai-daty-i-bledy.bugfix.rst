OAI-PMH (``/oai/``): zapytanie z datą końcową (``until``) nie kończy się już
błędem serwera, a daty są liczone w czasie UTC, zgodnie z protokołem. Uszkodzony
``resumptionToken`` lub identyfikator dostaje odpowiedź przewidzianą protokołem
zamiast błędu serwera, a znak sterujący w opisie jednej pracy nie wywraca całej
strony wyników. Publikacje zmienione w tej samej chwili mają stałą kolejność na
kolejnych stronach. Działają też zapytania metodą POST.
