"""Skrócone, realistyczne odpowiedzi API DataCite (``GET /dois/<doi>``).

Układ pól jak w prawdziwych odpowiedziach (stan 12.2026): preprint arXiv
z odnośnikiem do wersji w czasopiśmie, stary rekord arXiv (typ ``Text``),
zbiór danych z Zenodo (ORCID, afiliacje, concept DOI, ``IsSupplementTo``)
oraz artykuł z kontenerem czasopisma i redaktorem.
"""

from unittest.mock import MagicMock

import requests

ARXIV_DOI = "10.48550/arxiv.2401.01234"

SAMPLE_ARXIV = {
    "data": {
        "id": ARXIV_DOI,
        "type": "dois",
        "attributes": {
            "doi": ARXIV_DOI,
            "identifiers": [{"identifier": "2401.01234", "identifierType": "arXiv"}],
            "creators": [
                {
                    "name": "Kowalska, Anna",
                    "nameType": "Personal",
                    "givenName": "Anna",
                    "familyName": "Kowalska",
                    "affiliation": [],
                    "nameIdentifiers": [
                        {
                            "nameIdentifier": "https://orcid.org/0000-0002-1825-0097",
                            "nameIdentifierScheme": "ORCID",
                            "schemeUri": "https://orcid.org",
                        }
                    ],
                },
                {
                    "name": "Nowak, Piotr",
                    "nameType": "Personal",
                    "givenName": "Piotr",
                    "familyName": "Nowak",
                    "affiliation": [],
                    "nameIdentifiers": [],
                },
            ],
            "titles": [{"title": "Uczenie głębokich sieci resztkowych"}],
            "publisher": "arXiv",
            "publicationYear": 2024,
            "types": {
                "ris": "GEN",
                "bibtex": "misc",
                "citeproc": "article",
                "schemaOrg": "CreativeWork",
                "resourceType": "Article",
                "resourceTypeGeneral": "Preprint",
            },
            "subjects": [
                {
                    "lang": "en",
                    "subject": "Machine Learning (cs.LG)",
                    "subjectScheme": "arXiv",
                },
                {
                    "subject": "FOS: Computer and information sciences",
                    "subjectScheme": "Fields of Science and Technology (FOS)",
                },
            ],
            "contributors": [],
            "dates": [
                {
                    "date": "2024-01-03T10:00:00Z",
                    "dateType": "Submitted",
                    "dateInformation": "v1",
                },
                {"date": "2024", "dateType": "Issued"},
            ],
            "language": "en",
            "relatedIdentifiers": [
                {
                    "relationType": "IsVersionOf",
                    "relatedIdentifier": "10.1103/PhysRevD.110.012345",
                    "relatedIdentifierType": "DOI",
                }
            ],
            "rightsList": [
                {
                    "rights": "Creative Commons Attribution 4.0 International",
                    "rightsUri": "https://creativecommons.org/licenses/by/4.0/legalcode",
                }
            ],
            "descriptions": [
                {
                    "description": "Przedstawiamy metodę uczenia sieci.",
                    "descriptionType": "Abstract",
                },
                {"description": "12 stron, 3 rysunki", "descriptionType": "Other"},
            ],
            "url": "https://arxiv.org/abs/2401.01234",
            "container": {},
            "version": "2",
        },
    }
}

SAMPLE_ARXIV_STARY = {
    "data": {
        "id": "10.48550/arxiv.hep-th/9711200",
        "type": "dois",
        "attributes": {
            "doi": "10.48550/arxiv.hep-th/9711200",
            "creators": [
                {
                    "name": "Maldacena, Juan M.",
                    "nameType": "Personal",
                    "givenName": "Juan M.",
                    "familyName": "Maldacena",
                    "affiliation": [],
                    "nameIdentifiers": [],
                }
            ],
            "titles": [
                {
                    "title": "The Large N Limit of Superconformal Field Theories "
                    "and Supergravity"
                }
            ],
            "publisher": "arXiv",
            "publicationYear": 1997,
            "types": {
                "ris": "RPRT",
                "bibtex": "article",
                "resourceType": "Article",
                "resourceTypeGeneral": "Text",
            },
            "subjects": [],
            "contributors": [],
            "language": None,
            "relatedIdentifiers": [
                {
                    "relationType": "IsVersionOf",
                    "relatedIdentifier": "10.1023/a:1026654312961",
                    "relatedIdentifierType": "DOI",
                }
            ],
            "rightsList": [
                {
                    "rights": "Assumed arXiv.org perpetual, non-exclusive license",
                    "rightsUri": "http://arxiv.org/licenses/assumed-1991-2003/",
                }
            ],
            "descriptions": [],
            "url": "https://arxiv.org/abs/hep-th/9711200",
            "container": {},
        },
    }
}

ZENODO_DOI = "10.5281/zenodo.15706117"

SAMPLE_ZENODO_DATASET = {
    "data": {
        "id": ZENODO_DOI,
        "type": "dois",
        "attributes": {
            "doi": ZENODO_DOI,
            "creators": [
                {
                    "nameType": "Personal",
                    "affiliation": ["Uniwersytet Medyczny w Lublinie"],
                    "givenName": "Stefania",
                    "familyName": "Dąbrowska",
                    "name": "Dąbrowska, Stefania",
                    "nameIdentifiers": [
                        {
                            "nameIdentifierScheme": "ORCID",
                            "nameIdentifier": "0000-0003-4073-6621",
                        }
                    ],
                },
                {
                    "nameType": "Organizational",
                    "name": "Konsorcjum Badań Terenowych",
                    "affiliation": [],
                    "nameIdentifiers": [],
                },
                {"name": "Wiśniewski, Tomasz", "affiliation": []},
            ],
            "titles": [{"title": "Zdjęcia z badań terenowych"}],
            "publisher": "Zenodo",
            "publicationYear": "2025",
            "types": {
                "schemaOrg": "Dataset",
                "resourceTypeGeneral": "Dataset",
                "citeproc": "dataset",
                "bibtex": "misc",
                "ris": "DATA",
                "resourceType": "",
            },
            "subjects": [{"subject": "archeologia"}, {"subject": "Oman"}],
            "contributors": [
                {
                    "nameType": "Personal",
                    "givenName": "Jan",
                    "familyName": "Werner",
                    "name": "Werner, Jan",
                    "contributorType": "ProjectMember",
                    "affiliation": [],
                    "nameIdentifiers": [],
                }
            ],
            "dates": [{"date": "2025-06-20", "dateType": "Issued"}],
            "language": None,
            "relatedIdentifiers": [
                {
                    "relationType": "IsSupplementTo",
                    "resourceTypeGeneral": "JournalArticle",
                    "relatedIdentifier": "10.1111/aae.12225",
                    "relatedIdentifierType": "DOI",
                },
                {
                    "relationType": "IsVersionOf",
                    "relatedIdentifier": "10.5281/zenodo.15706116",
                    "relatedIdentifierType": "DOI",
                },
            ],
            "rightsList": [
                {
                    "rights": "Open Access",
                    "rightsUri": "info:eu-repo/semantics/openAccess",
                },
                {
                    "rightsIdentifierScheme": "SPDX",
                    "rightsUri": "https://creativecommons.org/licenses/by/4.0/legalcode",
                    "rights": "Creative Commons Attribution 4.0 International",
                    "rightsIdentifier": "cc-by-4.0",
                },
            ],
            "descriptions": [
                {
                    "descriptionType": "Abstract",
                    "description": "Fotografie z badań terenowych.",
                }
            ],
            "url": "https://zenodo.org/records/15706117",
            "container": {},
        },
    }
}

SAMPLE_ARTYKUL_REPOD = {
    "data": {
        "id": "10.18150/abcdef",
        "type": "dois",
        "attributes": {
            "doi": "10.18150/ABCDEF",
            "creators": [
                {
                    "name": "Zieliński, Marek",
                    "nameType": "Personal",
                    "affiliation": [{"name": "Uniwersytet Warszawski"}],
                    "nameIdentifiers": [],
                },
                {"name": "Ewa Lis", "nameType": "Personal", "affiliation": []},
            ],
            "titles": [
                {"title": "Raport z badań", "lang": "pl"},
                {"title": "wyniki wstępne", "titleType": "Subtitle"},
                {"title": "Research report", "titleType": "TranslatedTitle"},
            ],
            "publisher": {"name": "RepOD"},
            "publicationYear": 2023,
            "types": {"resourceTypeGeneral": "JournalArticle"},
            "contributors": [
                {
                    "name": "Redaktorska, Maria",
                    "nameType": "Personal",
                    "givenName": "Maria",
                    "familyName": "Redaktorska",
                    "contributorType": "Editor",
                }
            ],
            "language": "pl",
            "relatedIdentifiers": [],
            "rightsList": [],
            "descriptions": [],
            "url": "https://repod.icm.edu.pl/dataset.xhtml?persistentId=doi:10.18150/ABCDEF",
            "container": {
                "type": "Journal",
                "identifier": "1234-5678",
                "identifierType": "ISSN",
                "title": "Przegląd Badawczy",
                "volume": "12",
                "issue": "3",
                "firstPage": "45",
                "lastPage": "67",
            },
        },
    }
}

ODPOWIEDZ_404 = {
    "errors": [
        {"status": "404", "title": "The resource you are looking for doesn't exist."}
    ]
}


def mock_response(json_data, status_code=200):
    """Atrapa ``requests.Response`` z danym JSON-em i kodem HTTP."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    if status_code >= 400:
        resp.raise_for_status.side_effect = requests.HTTPError(
            f"{status_code} Error", response=resp
        )
    else:
        resp.raise_for_status.return_value = None
    return resp
