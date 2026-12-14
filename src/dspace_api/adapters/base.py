from dspace_api.dyscypliny import dyscypliny_rekordu
from dspace_api.links import adres_rekordu_w_bpp
from dspace_api.pola import WartoscZAuthority, authority_autora, zbuduj_metadane


class BaseDSpaceAdapter:
    """Bazowy adapter: rekord BPP → wartości pól źródłowych.

    Adapter zwraca słownik „źródło → lista wartości” (klucze z
    ``dspace_api.pola.ZRODLA``); na pola metadanych DSpace tłumaczy go
    ``dspace_api.pola.zbuduj_metadane`` według mapowania uczelni."""

    dc_type = None

    #: Pola dodatkowe (domyślnie niewysyłane) czytane wprost z atrybutu
    #: rekordu o tej samej nazwie — gdy model go ma.
    POLA_PROSTE = (
        "e_issn",
        "e_isbn",
        "www",
        "public_www",
        "pubmed_id",
        "pmc_id",
        "tom",
        "nr_zeszytu",
        "strony",
    )

    def __init__(self, rec, domyslny_jezyk="pl", uczelnia=None):
        self.rec = rec
        self.domyslny_jezyk = domyslny_jezyk
        # Uczelnia, do której DSpace wysyłamy — wyznacza domenę adresu
        # strony pracy w BPP (``adres_bpp``); bez niej adresu nie wysyłamy.
        self.uczelnia = uczelnia
        # Identyfikatory autorów BPP/ORCID w ``authority`` — tylko gdy
        # uczelnia to włączyła: DSpace odrzuca cały zapis, gdy pole nie jest
        # w nim kontrolowane słownikiem (authority-controlled).
        self.authority_autorow = bool(
            uczelnia is not None
            and getattr(uczelnia, "dspace_authority_autorow", False)
        )

    def _streszczenie(self):
        rec = self.rec
        bezposrednie = getattr(rec, "streszczenie", "")
        if bezposrednie:
            return bezposrednie
        # Rekordy BPP (Ciagle/Zwarte) trzymają streszczenia w powiązanej
        # kolekcji `streszczenia` (po jednym per język) — bierzemy pierwsze
        # niepuste.
        streszczenia = getattr(rec, "streszczenia", None)
        if streszczenia is not None and hasattr(streszczenia, "all"):
            for s in streszczenia.all():
                tekst = getattr(s, "streszczenie", "")
                if tekst:
                    return tekst
        return ""

    def _jezyk_iso(self):
        jezyk = getattr(self.rec, "jezyk", None)
        if jezyk and getattr(jezyk, "skrot", ""):
            return jezyk.skrot
        return self.domyslny_jezyk

    def _autor(self, autor):
        """Autor jako wartość pola: „Nazwisko, Imiona”, z ``authority``,
        gdy uczelnia wysyła identyfikatory autorów."""
        nazwa = f"{autor.nazwisko}, {autor.imiona}"
        if self.authority_autorow:
            authority = authority_autora(autor)
            if authority:
                return WartoscZAuthority(nazwa, authority)
        return nazwa

    def _autorzy_wg_typu(self, skrot_typu):
        wynik = []
        qs = self.rec.autorzy_set.select_related(
            "autor", "typ_odpowiedzialnosci"
        ).order_by("kolejnosc")
        for p in qs:
            typ = getattr(p.typ_odpowiedzialnosci, "skrot", "")
            if skrot_typu is None or typ == skrot_typu:
                wynik.append(self._autor(p.autor))
        return wynik

    def wartosci_wspolne(self):
        rec = self.rec
        w = {
            "tytul": [getattr(rec, "tytul_oryginalny", "")],
            "rok": [str(rec.rok)] if getattr(rec, "rok", None) else [],
            "streszczenie": [self._streszczenie()],
            "doi": [getattr(rec, "doi", "")],
            # FD#707: link do surowych danych badawczych (np. RepOD).
            "dane_badawcze": [getattr(rec, "dane_badawcze_url", "")],
            "adres_bpp": [adres_rekordu_w_bpp(rec, self.uczelnia)],
            "jezyk": [self._jezyk_iso()],
            "typ": [self.dc_type],
        }
        slowa = []
        if getattr(rec, "slowa_kluczowe", None) is not None:
            slowa += [t.name for t in rec.slowa_kluczowe.all()]
        eng = getattr(rec, "slowa_kluczowe_eng", None) or []
        slowa += list(eng)
        w["slowa_kluczowe"] = slowa
        # Dyscypliny autorów jako wartości słownika ``dyscypliny`` DSpace.
        w["dyscypliny"] = dyscypliny_rekordu(rec)
        for pole in self.POLA_PROSTE:
            wartosc = getattr(rec, pole, None)
            if wartosc not in (None, ""):
                w[pole] = [str(wartosc)]
        return w

    def wartosci(self):
        """Słownik „źródło → lista wartości” dla tego rekordu."""
        raise NotImplementedError

    def to_dspace_dict(self, mapowanie=None):
        """Metadane DSpace rekordu; ``mapowanie`` — z
        ``dspace_api.pola.mapowanie_pol_dla`` (``None`` = domyślne z kodu)."""
        return zbuduj_metadane(self.wartosci(), mapowanie)
