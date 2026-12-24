"""Wersjonowanie osiągnięć artystycznych (django-reversion, FD#587).

Razem z rekordem wersjonowani są autorzy, nagrody, kolekcje i linki —
przywrócenie wersji przywraca też te listy.
"""

from bpp.wersjonowanie import zarejestruj_wersjonowanie
from osiagniecia_artystyczne.models import Osiagniecie_Artystyczne

zarejestruj_wersjonowanie(
    Osiagniecie_Artystyczne,
    follow=("autorzy_set", "nagrody", "kolekcje", "linki"),
)
