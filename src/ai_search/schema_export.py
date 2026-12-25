from django.conf import settings
from django.core.cache import cache
from djangoql.llm import describe_schema_for_llm

from bpp.djangoql_schema import RekordLLMSchema
from bpp.views.zapytanie import MODEL_REKORD, MODELS

#: Inny klucz niż dawne ``ai_search:schema:<model>``, żeby po aktualizacji
#: nie użyć opisu z jednym modelem startowym.
CACHE_KEY = "ai_search:schema"

START_REKORDU = "start model: bpp.rekord\n"
START_DOWOLNY = "start model: bpp.rekord (model=rekord) or bpp.autor (model=autor)\n"


def _build() -> str:
    """Zbuduj opis schematu bazy, wspólny dla „rekord” i „autor”.

    Z obu modeli startowych dochodzi się do tych samych tabel, więc opisy
    różnią się tylko linią „start model” (pilnuje tego test) — wystarcza
    jeden, z dwoma dozwolonymi początkami. describe_schema_for_llm sięga bazy
    dla pól z suggest_options — dlatego wynik jest cache'owany. Zwraca
    zwarty (compact), samodokumentujący się string, gotowy do wstrzyknięcia
    do promptu LLM.

    Używa ``RekordLLMSchema`` (kanoniczny, agent-facing schemat LLM z gałęzi
    dev: allow-lista rdzenia bibliograficznego + blocklista PII + osadzanie
    wartości tylko dla bezpiecznych słowników). To ten sam schemat, którego
    używa komenda ``opisz_schemat_djangoql_dla_llm`` oraz API agenta
    ``api_v1``. NIE bazowa ``BppQLSchema`` — ta jest pełna (dla adminów) i
    wyciekłaby modele/pola wrażliwe (np. ``bppuser.password``) do promptu."""
    opis = describe_schema_for_llm(
        RekordLLMSchema(MODELS[MODEL_REKORD]),
        format="compact",
        max_fk_options=settings.BPP_AI_MAX_FK_OPTIONS,
    )
    if START_REKORDU not in opis:
        raise ValueError("Opis schematu DjangoQL nie ma linii „start model”.")
    return opis.replace(START_REKORDU, START_DOWOLNY, 1)


def regenerate() -> str:
    data = _build()
    cache.set(CACHE_KEY, data, settings.BPP_AI_SCHEMA_CACHE_TTL)
    return data


def schema_for_llm() -> str:
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    return regenerate()
