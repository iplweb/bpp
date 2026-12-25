"""Ścieżki w repozytorium."""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
IMAGES = REPO / "docs" / "images"
