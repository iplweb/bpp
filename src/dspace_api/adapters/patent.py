from dspace_api.adapters.base import BaseDSpaceAdapter


class PatentDSpaceAdapter(BaseDSpaceAdapter):
    dc_type = "patent"

    def wartosci(self):
        w = self.wartosci_wspolne()
        rec = self.rec
        w["autorzy"] = self._autorzy_wg_typu(None)
        numer = getattr(rec, "numer_prawa_wylacznego", "") or getattr(
            rec, "numer_zgloszenia", ""
        )
        w["patent_numer"] = [numer]
        # Gdy jest już numer prawa wyłącznego, numer zgłoszenia nie ginie —
        # to osobne źródło (domyślnie dc.identifier.other).
        numer_zgloszenia = getattr(rec, "numer_zgloszenia", "") or ""
        if numer_zgloszenia and numer_zgloszenia != numer:
            w["patent_numer_zgloszenia"] = [numer_zgloszenia]
        data_zgloszenia = getattr(rec, "data_zgloszenia", None)
        if data_zgloszenia:
            w["patent_data_zgloszenia"] = [data_zgloszenia.isoformat()]
        return w
