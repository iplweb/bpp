"""Receivery sygnałów aplikacji ``bpp``.

Importowane w ``BppConfig.ready()``, więc działają w każdym procesie: w
appserverze, ale też w ``manage.py shell``, poleceniach i zadaniach Celery.
Wcześniej receivery czyszczące cache uczelni siedziały w module context
processora, który ładuje dopiero silnik szablonów, więc zapis Uczelni poza
żądaniem HTTP nie czyścił cache.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from bpp.cache_strony_glownej import uniewaznij_strone_glowna
from bpp.context_processors.uczelnia import _wyczysc_cache_kontekstu
from bpp.models.rzeczownik import Rzeczownik
from bpp.models.struktura import Uczelnia


@receiver(post_save, sender=Uczelnia)
def invalidate_uczelnia_caches(sender, instance, **kw):
    """Wyczyść cache zależne od ustawień uczelni po jej zapisie.

    Dwie niezależne warstwy trzymają migawkę obiektu ``Uczelnia``:

    * cache context processora (górny pasek) — kluczowany per-site
      (``bpp_uczelnia_{site_pk}``), patrz ``_wyczysc_cache_kontekstu``,
    * ``get_uczelnia_context_data`` — ``@cached`` z cacheops, kontekst
      strony głównej (także jej top-bara: kontekst widoku nadpisuje ten
      z context processora). Unieważniany zmianą generacji — patrz
      ``bpp.cache_strony_glownej``.
    """
    _wyczysc_cache_kontekstu()
    uniewaznij_strone_glowna()


@receiver(post_save, sender=Rzeczownik)
def invalidate_lematy_cache(*args, **kw):
    """Zmiana nazwy w Rzeczowniku odświeża lematy w kontekście.

    Lematy są globalne (tabela ``Rzeczownik``), ale trafiają do cache'u
    context processora kluczowanego per-site, więc czyścimy wszystkie.
    """
    _wyczysc_cache_kontekstu()
