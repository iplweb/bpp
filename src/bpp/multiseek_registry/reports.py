from django.utils.translation import gettext_lazy as _

from .fields import PunktacjaWewnetrznaReportType, ReportType, multiseek_fields  # noqa


class BibTeXReportType(ReportType):
    """Custom ReportType for BibTeX export format."""


multiseek_report_types = [
    ReportType("list", _("lista")),
    ReportType("table", _("tabela")),
    PunktacjaWewnetrznaReportType(
        "pkt_wewn", _("punktacja sumaryczna z punktacją wewnętrzna")
    ),
    ReportType("pkt_wewn_bez", _("punktacja sumaryczna")),
    ReportType("numer_list", _("numerowana lista z uwagami"), public=False),
    ReportType("table_cytowania", _("tabela z liczbą cytowań"), public=False),
    PunktacjaWewnetrznaReportType(
        "pkt_wewn_cytowania",
        _("punktacja sumaryczna z punktacją wewnętrzna z liczbą cytowań"),
        public=False,
    ),
    ReportType(
        "pkt_wewn_bez_cytowania",
        _("punktacja sumaryczna z liczbą cytowań"),
        public=False,
    ),
    BibTeXReportType("bibtex", "BibTeX"),
    ReportType("pivot", _("tabela krzyżowa")),
]
