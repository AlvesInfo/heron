# pylint: disable=E0401
"""
FR : Module d'accès à l'API Pennylane (v2)
EN : Pennylane API access module (v2)

https://pennylane.readme.io/reference/getsupplierinvoices

Commentaire:

created at: 2026-12-23
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
import json

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PENNYLANE_HOST = "https://app.pennylane.com/"
INVOICES_URL = PENNYLANE_HOST + "api/external/v2/supplier_invoices"


def get_session() -> requests.Session:
    """Session HTTP qui respecte la limite de Pennylane (25 requêtes / 5 s, puis 429)"""
    session = requests.Session()
    retry = Retry(total=5, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
    session.mount("https://", HTTPAdapter(max_retries=retry))

    return session


def get(session: requests.Session, url: str, params: dict = None) -> requests.Response:
    """GET authentifié. Le jeton ne part que chez Pennylane, pas chez l'hébergeur des fichiers"""
    headers = {}

    if url.startswith(PENNYLANE_HOST):
        headers["Authorization"] = f"Bearer {settings.PENNYLANE_API_TOKEN}"

    response = session.get(url, params=params, headers=headers, timeout=(10, 60))
    response.raise_for_status()

    return response


def get_pages(session: requests.Session, after_id: int | None = None):
    """
    Pages des factures fournisseurs, de la plus ancienne à la plus récente.
    Les fichiers se téléchargent page par page, car leurs liens expirent après 30 minutes.
    :param after_id: ne lit que les factures d'id supérieur, toutes si None
    """
    params = {"limit": 100, "sort": "id"}

    if after_id is not None:
        params["filter"] = json.dumps([{"field": "id", "operator": "gt", "value": after_id}])

    while True:
        page = get(session, INVOICES_URL, params).json()
        yield page["items"]

        if not page["has_more"]:
            return

        params["cursor"] = page["next_cursor"]


def get_file_url(item: dict) -> str:
    """
    Lien du fichier électronique, None si la facture n'est pas électronique.
    source_file_url est vide quand le fichier d'origine est le PDF lui-même (Factur-X).
    """
    return item.get("source_file_url") or (
        item.get("public_file_url") if item.get("e_invoicing") else None
    )
