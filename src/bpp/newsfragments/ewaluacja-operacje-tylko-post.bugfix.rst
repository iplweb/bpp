Wzmocniono ochronę operacji masowych w module optymalizacji ewaluacji: reset
przypięć (dla dyscypliny i dla wszystkich), odpinanie sensownych możliwości,
optymalizacja z odpinaniem, „Policz całą ewaluację”, analizy możliwości
odpinania i zamiany dyscyplin oraz ręczne wznowienie przeliczania wykonują się
wyłącznie po kliknięciu przycisku na stronie (żądanie POST z tokenem CSRF),
a nie przez samo otwarcie adresu. Przyciski wyglądają i działają jak dotąd.
