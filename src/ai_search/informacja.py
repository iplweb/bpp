"""Informacja dla pytającego: jaki model odpowiada i dokąd trafia pytanie.

Pokazywana nad formularzem. Miejsce przetwarzania podajemy tylko wtedy, gdy je
znamy; obietnica „w UE” dotyczy wyłącznie europejskiego adresu Mistrala.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit

from django.utils.translation import gettext as _

from ai_search import pricing, ustawienia
from ai_search.backends import MistralBackend, active_backend_name, active_model


@dataclass(frozen=True)
class Informacja:
    model: str
    #: Dokąd trafia pytanie — całe zdanie.
    dokad: str
    #: Pytanie może opuścić UE (ramka ostrzegawcza).
    poza_ue: bool


def informacja() -> Informacja:
    """Informacja o modelu obowiązującym w bieżącej uczelni."""
    dokad, poza_ue = _dokad(active_backend_name(), ustawienia.biezace().base_url)
    return Informacja(model=active_model(), dokad=dokad, poza_ue=poza_ue)


def _dokad(backend: str, adres: str) -> tuple[str, bool]:
    # Anthropic zawsze używa własnego adresu (``backends.AnthropicBackend``).
    if backend == "anthropic":
        return _(
            "Pytanie jest wysyłane do firmy Anthropic (USA), poza Unię Europejską."
        ), True
    if backend == "mistral" and _host(adres or MistralBackend.BASE_URL) == _host(
        MistralBackend.BASE_URL
    ):
        return _(
            "Pytanie jest wysyłane do firmy Mistral (Francja), "
            "na serwer w Unii Europejskiej."
        ), False
    if backend == "deepseek" and not adres:
        return _(
            "Pytanie jest wysyłane do firmy DeepSeek (Chiny), poza Unię Europejską."
        ), True
    if backend == "openai" and pricing.is_local_url(adres):
        return _(
            "Pytanie trafia na serwer w sieci lokalnej, a nie do zewnętrznej firmy."
        ), False
    return _(
        "Pytanie jest wysyłane na serwer %(host)s. Może on być poza Unią Europejską."
    ) % {"host": _host(adres)}, True


def _host(adres: str) -> str:
    return urlsplit(adres).hostname or adres
