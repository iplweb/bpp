from dspace_api.adapters.base import BaseDSpaceAdapter


class WydawnictwoZwarteDSpaceAdapter(BaseDSpaceAdapter):
    dc_type = "book"

    def wartosci(self):
        w = self.wartosci_wspolne()
        rec = self.rec
        w["autorzy"] = self._autorzy_wg_typu(None)
        w["isbn"] = [getattr(rec, "isbn", "")]
        if getattr(rec, "wydawca_id", None):
            w["wydawca"] = [str(rec.wydawca)]
        elif getattr(rec, "wydawca_opis", ""):
            w["wydawca"] = [rec.wydawca_opis]
        return w
