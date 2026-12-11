from dspace_api.adapters.base import BaseDSpaceAdapter


class _PracaJednoautorskaAdapter(BaseDSpaceAdapter):
    def wartosci(self):
        w = self.wartosci_wspolne()
        autor = getattr(self.rec, "autor", None)
        if autor:
            w["autorzy"] = [f"{autor.nazwisko}, {autor.imiona}"]
        promotor = getattr(self.rec, "promotor", None)
        if promotor:
            w["promotor"] = [f"{promotor.nazwisko}, {promotor.imiona}"]
        return w


class PracaDoktorskaDSpaceAdapter(_PracaJednoautorskaAdapter):
    dc_type = "doctoralThesis"


class PracaHabilitacyjnaDSpaceAdapter(_PracaJednoautorskaAdapter):
    dc_type = "Thesis"
