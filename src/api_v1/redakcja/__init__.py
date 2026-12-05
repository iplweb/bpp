"""Redagowanie prac przez ``/api/v1/redakcja/`` (także z asystentów AI, MCP).

Spec: ``docs/deweloper/spec-redakcja-przez-api-i-mcp.md``. Każda operacja
zapisu ma dwa kroki — podgląd (operacja w wycofywanej transakcji) i zapis
z tokenem z podglądu — a każdy zapis trafia do historii rekordu
(django-reversion, źródło „API / MCP”).
"""
