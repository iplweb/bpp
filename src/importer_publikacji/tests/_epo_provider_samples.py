"""Skrócone, realistyczne odpowiedzi EPO OPS v3.2 (``/biblio``) do testów.

Układ jak w prawdziwej odpowiedzi formatu „exchange”: ``ops:world-patent-data``
→ ``exchange-documents`` → ``exchange-document`` z ``bibliographic-data``
(numery w wariantach ``docdb``/``epodoc``/``original``, twórcy
i zgłaszający w zapisie ``epodoc`` i ``original``, tytuły w kilku
językach) oraz ``abstract``. Dane wymyślone.
"""

from unittest.mock import MagicMock

_NAGLOWEK = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<?xml-stylesheet type="text/xsl" href="/3.2/style/exchange.xsl"?>\n'
    '<ops:world-patent-data xmlns="http://www.epo.org/exchange" '
    'xmlns:ops="http://ops.epo.org" xmlns:xlink="http://www.w3.org/1999/xlink">'
    "<exchange-documents>"
)
_STOPKA = "</exchange-documents></ops:world-patent-data>"


def _dokument(kind, data_pub, tytuly, streszczenie=None, kraj="EP", numer="1234567"):
    tytuly_xml = "".join(
        f'<invention-title lang="{j}">{t}</invention-title>' for j, t in tytuly
    )
    abstrakt = (
        f'<abstract lang="en"><p>{streszczenie}</p></abstract>' if streszczenie else ""
    )
    return (
        f'<exchange-document system="ops.epo.org" family-id="12345678" '
        f'country="{kraj}" doc-number="{numer}" kind="{kind}">'
        "<bibliographic-data>"
        '<publication-reference><document-id document-id-type="docdb">'
        f"<country>{kraj}</country><doc-number>{numer}</doc-number>"
        f"<kind>{kind}</kind><date>{data_pub}</date></document-id>"
        '<document-id document-id-type="epodoc">'
        f"<doc-number>{kraj}{numer}</doc-number><date>{data_pub}</date>"
        "</document-id></publication-reference>"
        '<classifications-ipcr><classification-ipcr sequence="1">'
        "<text>A61K  31/00        A I</text></classification-ipcr>"
        "</classifications-ipcr>"
        '<application-reference doc-id="123"><document-id document-id-type="docdb">'
        f"<country>{kraj}</country><doc-number>18765432</doc-number><kind>A</kind>"
        "<date>20180315</date></document-id>"
        '<document-id document-id-type="epodoc">'
        f"<doc-number>{kraj}20180765432</doc-number><date>20180315</date>"
        "</document-id>"
        '<document-id document-id-type="original">'
        "<doc-number>18765432</doc-number></document-id>"
        "</application-reference>"
        "<parties><applicants>"
        '<applicant sequence="1" data-format="epodoc"><applicant-name>'
        "<name>UNIV MEDYCZNY W LUBLINIE [PL]</name></applicant-name></applicant>"
        '<applicant sequence="2" data-format="epodoc"><applicant-name>'
        "<name>ACME SP Z O O [PL]</name></applicant-name></applicant>"
        '<applicant sequence="1" data-format="original"><applicant-name>'
        "<name>Uniwersytet Medyczny w Lublinie</name></applicant-name></applicant>"
        '<applicant sequence="2" data-format="original"><applicant-name>'
        "<name>ACME Sp. z o.o.</name></applicant-name></applicant>"
        "</applicants><inventors>"
        '<inventor sequence="1" data-format="epodoc"><inventor-name>'
        "<name>NOWAK JAN [PL]</name></inventor-name></inventor>"
        '<inventor sequence="2" data-format="epodoc"><inventor-name>'
        "<name>KOWALSKA-WIŚNIEWSKA ANNA MARIA [PL]</name></inventor-name></inventor>"
        '<inventor sequence="3" data-format="epodoc"><inventor-name>'
        "<name>ŻÓŁW PIOTR [PL]</name></inventor-name></inventor>"
        '<inventor sequence="1" data-format="original"><inventor-name>'
        "<name>NOWAK, Jan</name></inventor-name></inventor>"
        '<inventor sequence="2" data-format="original"><inventor-name>'
        "<name>KOWALSKA-WIŚNIEWSKA, Anna Maria,</name></inventor-name></inventor>"
        "</inventors></parties>"
        f"{tytuly_xml}"
        "</bibliographic-data>"
        f"{abstrakt}"
        "</exchange-document>"
    )


TYTULY_EP = [
    ("de", "Verfahren zur Herstellung eines Wirkstoffs"),
    ("en", "Method for producing an active substance"),
    ("fr", "Procédé de fabrication d&apos;une substance active"),
]

#: Sama publikacja B1 (zapytanie z kodem rodzaju, format docdb).
XML_EP_B1 = (
    _NAGLOWEK
    + _dokument(
        "B1",
        "20210609",
        TYTULY_EP,
        streszczenie="The invention relates to a method for producing a drug.",
    )
    + _STOPKA
)

#: Zapytanie bez kodu rodzaju (epodoc) — OPS zwraca zgłoszenie A1 i patent B1.
XML_EP_A1_I_B1 = (
    _NAGLOWEK
    + _dokument("A1", "20191009", TYTULY_EP)
    + _dokument("B1", "20210609", TYTULY_EP)
    + _STOPKA
)

#: Samo zgłoszenie (A1).
XML_EP_A1 = _NAGLOWEK + _dokument("A1", "20191009", TYTULY_EP) + _STOPKA

#: Patent polski z tytułem polskim i angielskim.
XML_PL_B1 = (
    _NAGLOWEK
    + _dokument(
        "B1",
        "20200731",
        [
            ("en", "Method for producing an active substance"),
            ("pl", "Sposób wytwarzania substancji czynnej"),
        ],
        kraj="PL",
        numer="234567",
    )
    + _STOPKA
)

#: Polski wzór użytkowy (prawo ochronne Y1).
XML_PL_Y1 = (
    _NAGLOWEK
    + _dokument(
        "Y1",
        "20220131",
        [("pl", "Uchwyt do probówek")],
        kraj="PL",
        numer="71234",
    )
    + _STOPKA
)

#: Tytuł tylko po niemiecku.
XML_TYLKO_DE = (
    _NAGLOWEK
    + _dokument("A1", "20191009", [("de", "Verfahren zur Herstellung")])
    + _STOPKA
)

#: Odpowiedź OPS na nieznany numer (HTTP 404).
XML_404 = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<fault xmlns="http://ops.epo.org"><code>SERVER.EntityNotFound</code>'
    "<message>No results found</message></fault>"
)

#: Fałszywy token (sklejany, żeby skaner sekretów nie brał go za prawdziwy).
TOKEN = "tok" + "en-testowy"


def odpowiedz(status=200, text="", json_data=None, headers=None):
    resp = MagicMock()
    resp.status_code = status
    resp.text = text
    resp.headers = headers or {}
    if json_data is None:
        resp.json.side_effect = ValueError("brak JSON")
    else:
        resp.json.return_value = json_data
    return resp


def odpowiedz_tokenu(token=TOKEN, expires_in="1199"):
    return odpowiedz(
        200,
        json_data={
            "access_token": token,
            "token_type": "BearerToken",
            "expires_in": expires_in,
            "status": "approved",
        },
    )
