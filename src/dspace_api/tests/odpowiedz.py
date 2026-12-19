"""Prawdziwe obiekty ``requests.Response`` dla atrap sesji w testach."""

import io
import json

import requests


def odpowiedz_json(dane, status=200, naglowki=None):
    res = requests.Response()
    res.status_code = status
    res.headers.update({"Content-Type": "application/json", **(naglowki or {})})
    res.raw = io.BytesIO(json.dumps(dane).encode())
    res.url = "https://repozytorium.example.org/server/api"
    return res
