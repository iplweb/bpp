"""Próbki odpowiedzi NCBI E-utilities dla testów dostawcy PubMed.

Struktura jak w prawdziwych odpowiedziach ``efetch``/``esearch``/
``esummary`` (skrócona); dane bibliograficzne i osoby są zmyślone. Nie jest
to moduł testowy (podkreślnik na początku) — pytest go nie zbiera.
"""

import json
from unittest.mock import MagicMock

import requests

PMID = "38123456"
PMCID = "PMC10765432"
DOI = "10.1234/pjm.2024.0017"

NAGLOWEK = (
    '<?xml version="1.0" ?>\n'
    '<!DOCTYPE PubmedArticleSet PUBLIC "-//NLM//DTD PubMedArticle, 1st January '
    '2025//EN" "https://dtd.nlm.nih.gov/ncbi/pubmed/out/pubmed_250101.dtd">\n'
)

#: Artykuł po polsku (tytuł oryginalny w ``VernacularTitle``), streszczenie
#: strukturalne, ORCID jako adres, autor zbiorowy, skrócone strony
#: (``MedlinePgn``), ISSN drukowany i elektroniczny, PMC i DOI, bibliografia.
ARTYKUL_XML = (
    NAGLOWEK
    + f"""<PubmedArticleSet>
<PubmedArticle>
<MedlineCitation Status="MEDLINE" Owner="NLM">
<PMID Version="1">{PMID}</PMID>
<Article PubModel="Print-Electronic">
<Journal>
<ISSN IssnType="Print">0032-3756</ISSN>
<ISSN IssnType="Electronic">1897-4252</ISSN>
<JournalIssue CitedMedium="Internet">
<Volume>96</Volume><Issue>2</Issue>
<PubDate><Year>2024</Year><Month>Feb</Month></PubDate>
</JournalIssue>
<Title>Polski przeglad chirurgiczny</Title>
<ISOAbbreviation>Pol Przegl Chir</ISOAbbreviation>
</Journal>
<ArticleTitle>[Late results of <i>laparoscopic</i> surgery in older patients].</ArticleTitle>
<Pagination><MedlinePgn>123-30</MedlinePgn></Pagination>
<ELocationID EIdType="doi" ValidYN="Y">{DOI.upper()}</ELocationID>
<Abstract>
<AbstractText Label="INTRODUCTION" NlmCategory="BACKGROUND">Background text.</AbstractText>
<AbstractText Label="METHODS" NlmCategory="METHODS">We studied 120 patients.</AbstractText>
<AbstractText Label="RESULTS" NlmCategory="RESULTS">Outcomes were good.</AbstractText>
<CopyrightInformation>Copyright (c) 2024.</CopyrightInformation>
</Abstract>
<AuthorList CompleteYN="Y">
<Author ValidYN="Y">
<LastName>Kowalski</LastName><ForeName>Jan Adam</ForeName><Initials>JA</Initials>
<Identifier Source="ORCID">https://orcid.org/0000-0002-1825-0097</Identifier>
<AffiliationInfo><Affiliation>Klinika Chirurgii, Uniwersytet Medyczny, Lublin, Poland.</Affiliation></AffiliationInfo>
<AffiliationInfo><Affiliation>Szpital Wojewódzki, Lublin, Poland.</Affiliation></AffiliationInfo>
</Author>
<Author ValidYN="Y">
<LastName>Nowak</LastName><ForeName>Anna</ForeName><Initials>A</Initials>
<Identifier Source="ORCID">000000021694233X</Identifier>
</Author>
<Author ValidYN="Y">
<CollectiveName>Polish Surgical Study Group</CollectiveName>
</Author>
</AuthorList>
<Language>pol</Language>
<PublicationTypeList>
<PublicationType UI="D016428">Journal Article</PublicationType>
<PublicationType UI="D016454">Review</PublicationType>
</PublicationTypeList>
<VernacularTitle>Odlegle wyniki leczenia laparoskopowego u osob starszych.</VernacularTitle>
<ArticleDate DateType="Electronic"><Year>2023</Year><Month>12</Month><Day>20</Day></ArticleDate>
</Article>
<MedlineJournalInfo><Country>Poland</Country><MedlineTA>Pol Przegl Chir</MedlineTA><ISSNLinking>0032-3756</ISSNLinking></MedlineJournalInfo>
<MeshHeadingList>
<MeshHeading><DescriptorName UI="D000368" MajorTopicYN="N">Aged</DescriptorName></MeshHeading>
<MeshHeading><DescriptorName UI="D010535" MajorTopicYN="Y">Laparoscopy</DescriptorName></MeshHeading>
</MeshHeadingList>
<KeywordList Owner="NOTNLM">
<Keyword MajorTopicYN="N">laparoscopy</Keyword>
<Keyword MajorTopicYN="N">elderly</Keyword>
</KeywordList>
</MedlineCitation>
<PubmedData>
<PublicationStatus>ppublish</PublicationStatus>
<ArticleIdList>
<ArticleId IdType="pubmed">{PMID}</ArticleId>
<ArticleId IdType="pmc">{PMCID}</ArticleId>
<ArticleId IdType="doi">{DOI}</ArticleId>
</ArticleIdList>
<ReferenceList>
<Reference><Citation>Inna praca. 2020.</Citation>
<ArticleIdList><ArticleId IdType="doi">10.9999/cytowana</ArticleId>
<ArticleId IdType="pmc">PMC1111111</ArticleId></ArticleIdList></Reference>
</ReferenceList>
</PubmedData>
</PubmedArticle>
</PubmedArticleSet>
"""
).encode("utf-8")

#: Preprint (PubMed oznacza go „Preprint” i „Journal Article”), bez DOI
#: i PMC, data tylko w ``MedlineDate``, bez słów kluczowych autorów.
PREPRINT_XML = (
    NAGLOWEK
    + """<PubmedArticleSet>
<PubmedArticle>
<MedlineCitation Status="PubMed-not-MEDLINE" Owner="NLM">
<PMID Version="1">37000001</PMID>
<Article PubModel="Electronic">
<Journal>
<ISSN IssnType="Electronic">2692-8205</ISSN>
<JournalIssue CitedMedium="Internet">
<PubDate><MedlineDate>2023 Mar-Apr</MedlineDate></PubDate>
</JournalIssue>
<Title>bioRxiv : the preprint server for biology</Title>
<ISOAbbreviation>bioRxiv</ISOAbbreviation>
</Journal>
<ArticleTitle>A preprint about cells.</ArticleTitle>
<Pagination><MedlinePgn>2023.03.01.530000</MedlinePgn></Pagination>
<AuthorList CompleteYN="Y">
<Author ValidYN="Y"><LastName>Wiśniewska</LastName><Initials>M</Initials></Author>
</AuthorList>
<Language>eng</Language>
<PublicationTypeList>
<PublicationType UI="D016428">Journal Article</PublicationType>
<PublicationType UI="D000076942">Preprint</PublicationType>
</PublicationTypeList>
</Article>
<MeshHeadingList>
<MeshHeading><DescriptorName UI="D002477">Cells</DescriptorName></MeshHeading>
</MeshHeadingList>
</MedlineCitation>
<PubmedData>
<ArticleIdList><ArticleId IdType="pubmed">37000001</ArticleId></ArticleIdList>
</PubmedData>
</PubmedArticle>
</PubmedArticleSet>
"""
).encode("utf-8")

#: Rozdział z NCBI Bookshelf (``PubmedBookArticle``).
ROZDZIAL_XML = (
    NAGLOWEK
    + """<PubmedArticleSet>
<PubmedBookArticle>
<BookDocument>
<PMID Version="1">20301001</PMID>
<ArticleIdList><ArticleId IdType="bookaccession">NBK1001</ArticleId></ArticleIdList>
<Book>
<Publisher><PublisherName>University of Example</PublisherName></Publisher>
<BookTitle book="examplebook">Example Reviews</BookTitle>
<PubDate><Year>2021</Year></PubDate>
<AuthorList Type="editors">
<Author><LastName>Redaktor</LastName><ForeName>Piotr</ForeName></Author>
</AuthorList>
<Isbn>978-0-00-000000-2</Isbn>
</Book>
<ArticleTitle book="examplebook" part="chapter1">Rare Disease X.</ArticleTitle>
<Language>eng</Language>
<AuthorList Type="authors">
<Author><LastName>Zielinski</LastName><ForeName>Tomasz</ForeName></Author>
</AuthorList>
<Abstract><AbstractText>Chapter summary.</AbstractText></Abstract>
</BookDocument>
<PubmedBookData>
<ArticleIdList><ArticleId IdType="pubmed">20301001</ArticleId></ArticleIdList>
</PubmedBookData>
</PubmedBookArticle>
</PubmedArticleSet>
"""
).encode("utf-8")

#: Odpowiedź ``efetch`` dla nieistniejącego PMID.
PUSTY_XML = (NAGLOWEK + "<PubmedArticleSet></PubmedArticleSet>\n").encode()


def esearch_json(*pmidy):
    return {
        "header": {"type": "esearch", "version": "0.3"},
        "esearchresult": {
            "count": str(len(pmidy)),
            "retmax": str(len(pmidy)),
            "retstart": "0",
            "idlist": list(pmidy),
            "translationset": [],
        },
    }


def esummary_pmc_json(pmid=None, pmcid=PMCID):
    """Odpowiedź ``esummary`` (baza ``pmc``); ``pmid=None`` = brak pracy."""
    numer = pmcid.removeprefix("PMC")
    if pmid is None:
        dokument = {"uid": numer, "error": "cannot get document summary"}
    else:
        dokument = {
            "uid": numer,
            "articleids": [
                {"idtype": "pmid", "value": str(pmid)},
                {"idtype": "pmcid", "value": pmcid},
                {"idtype": "doi", "value": DOI},
            ],
        }
    return {
        "header": {"type": "esummary", "version": "0.3"},
        "result": {"uids": [numer], numer: dokument},
    }


def odpowiedz(tresc=None, *, json_data=None, status=200):
    """Atrapa ``requests.Response`` z treścią (XML) albo JSON-em."""
    resp = MagicMock()
    resp.status_code = status
    if json_data is not None:
        resp.json.return_value = json_data
        resp.content = json.dumps(json_data).encode()
    else:
        resp.content = tresc
        resp.json.side_effect = ValueError("to nie JSON")
    if status >= 400:
        resp.raise_for_status.side_effect = requests.HTTPError(
            f"{status} Server Error", response=resp
        )
    else:
        resp.raise_for_status.return_value = None
    return resp
