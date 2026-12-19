"""Przynależność rekordów lustra PBN do uczelni (instalacja wielouczelniana).

Lustro PBN (publikacje, naukowcy) jest wspólne dla całej instalacji. Na
pulpicie komparatora PBN i w listach admina, do których prowadzą jego kafelki,
każda uczelnia ma widzieć tylko swoje rekordy (FD#720). Reguły:

* publikacja PBN należy do uczelni, gdy PBN wiąże ją z instytucją uczelni
  (oświadczenie albo publikacja instytucji z ``institutionId ==
  uczelnia.pbn_uid``) LUB gdy jej odpowiednik w BPP ma autora z jednostki
  uczelni (tak jak ``scope_rekord_do_uczelni``) — druga część łapie
  publikacje skasowane w PBN, które nie mają już oświadczeń;
* naukowiec PBN należy do uczelni, gdy w PBN jest zatrudniony w instytucji
  uczelni (``currentEmployments``, jak w imporcie autorów) LUB gdy jego
  odpowiednik w BPP jest związany z uczelnią (``scope_autor_do_uczelni``).

Uczelnia bez „Odpowiednika w PBN” korzysta tylko z części BPP.
"""

from django.db.models import Exists, OuterRef, Q


def q_publikacje_pbn_uczelni(uczelnia):
    """``Q`` na ``Publication``: publikacje PBN należące do ``uczelnia``."""
    from bpp.models.cache import Rekord
    from bpp.util.uczelnia_scope import scope_rekord_do_uczelni
    from pbn_api.models import OswiadczenieInstytucji, PublikacjaInstytucji

    odpowiednik_w_bpp = scope_rekord_do_uczelni(
        Rekord.objects.filter(pbn_uid_id=OuterRef("pk")), uczelnia
    )
    warunek = Q(Exists(odpowiednik_w_bpp))
    if uczelnia.pbn_uid_id is not None:
        warunek |= Q(
            Exists(
                OswiadczenieInstytucji.objects.filter(
                    publicationId_id=OuterRef("pk"),
                    institutionId_id=uczelnia.pbn_uid_id,
                )
            )
        ) | Q(
            Exists(
                PublikacjaInstytucji.objects.filter(
                    publicationId_id=OuterRef("pk"),
                    institutionId_id=uczelnia.pbn_uid_id,
                )
            )
        )
    return warunek


def q_naukowcy_pbn_uczelni(uczelnia):
    """``Q`` na ``Scientist``: naukowcy PBN należący do ``uczelnia``."""
    from bpp.models import Autor
    from bpp.util.uczelnia_scope import scope_autor_do_uczelni

    odpowiednik_w_bpp = scope_autor_do_uczelni(
        Autor.objects.filter(pbn_uid_id=OuterRef("pk")), uczelnia
    )
    warunek = Q(Exists(odpowiednik_w_bpp))
    if uczelnia.pbn_uid_id is not None:
        warunek |= Q(
            versions__0__object__currentEmployments__contains=[
                {"institutionId": str(uczelnia.pbn_uid_id)}
            ]
        )
    return warunek
