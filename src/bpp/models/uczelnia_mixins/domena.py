"""Uczelnia: domena serwisu i endpoint OAI-PMH."""

from django.db import models


class UczelniaDomenaMixin(models.Model):
    """Domena (``Site``) uczelni i identyfikatory OAI-PMH."""

    site = models.OneToOneField(
        "sites.Site",
        verbose_name="Strona (domena)",
        on_delete=models.PROTECT,
        related_name="uczelnia",
        help_text="Powiązanie z obiektem Site (domena internetowa tej uczelni).",
    )

    oai_pmh_aktywny = models.BooleanField(
        "Udostępniaj endpoint OAI-PMH",
        default=True,
        help_text="Gdy wyłączone, adres /oai/ tej uczelni odpowiada błędem "
        "404. Nie wpływa na pozostałe uczelnie w tej instalacji.",
    )

    oai_identyfikator_repozytorium = models.CharField(
        "Identyfikator repozytorium OAI-PMH",
        max_length=255,
        blank=True,
        default="",
        help_text="Środkowy człon identyfikatorów wystawianych przez endpoint "
        "/oai/ (postać: oai:IDENTYFIKATOR:model/id). Puste = domena z pola "
        "„Strona (domena)”. Raz opublikowanego identyfikatora nie należy "
        "zmieniać — harvestery (OpenAIRE, Primo, BASE) używają go jako "
        "trwałej części klucza rekordu.",
    )

    class Meta:
        abstract = True

    def oai_repository_identifier(self) -> str:
        """Środkowy człon identyfikatorów OAI-PMH tej uczelni.

        Domyślnie domena serwisu, ale jawne ustawienie
        ``oai_identyfikator_repozytorium`` pozwala zachować dotychczasowe
        identyfikatory po zmianie domeny (są one trwałym kluczem rekordu po
        stronie harvesterów).

        Używane zarówno przez feed ``oai_dc`` dla Primo, jak i przez eksport
        CERIF — obie warstwy muszą wydawać identyfikatory z tego samego
        namespace'u.
        """
        return self.oai_identyfikator_repozytorium.strip() or self.site.domain
