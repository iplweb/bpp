from dspace_api.adapters.base import BaseDSpaceAdapter


class WydawnictwoCiagleDSpaceAdapter(BaseDSpaceAdapter):
    dc_type = "article"

    def wartosci(self):
        w = self.wartosci_wspolne()
        rec = self.rec
        w["autorzy"] = self._autorzy_wg_typu(None)
        w["issn"] = [getattr(rec, "issn", "")]
        if getattr(rec, "zrodlo_id", None):
            w["zrodlo"] = [str(rec.zrodlo)]
        return w
