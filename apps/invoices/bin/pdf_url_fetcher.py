# pylint: disable=E0401
"""
FR : Chargement des ressources (logos, polices) des factures en pdf
EN : Resource loading (logos, fonts) for pdf invoices

Commentaire:

Les mentions légales, le pied de page et le message d'enseigne arrivent bruts dans le HTML des
factures : seules les ressources sous DOMAIN/static/ peuvent être chargées.
WeasyPrint journalise une ressource refusée et génère quand même la facture.

created at: 2026-12-24
created by: Paulo ALVES

modified at: 2026-12-24
modified by: Paulo ALVES
"""
from posixpath import normpath
from typing import Any
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from apps.invoices.bin.conf import DOMAIN

TIMEOUT = 10

# Signatures EPS / PS reconnues par Pillow, qui les confie à Ghostscript (CVE-2026-106443)
POSTSCRIPT_SIGNATURES = (b"%!PS", b"\xc5\xd0\xd3\xc6")


class NoRedirectHandler(HTTPRedirectHandler):
    """Refuse les redirections : leur cible échapperait au contrôle (CVE-2025-68616)."""

    def redirect_request(self, *_args: Any) -> None:
        """Ne suit pas la redirection, urllib lève alors HTTPError."""


OPENER = build_opener(NoRedirectHandler)


def static_url_fetcher(url: str) -> dict[str, Any]:
    """
    Charge une ressource de facture, uniquement sous DOMAIN/static/
    :param url: adresse absolue demandée par WeasyPrint
    :return: contenu et type mime, au format attendu par WeasyPrint
    :raises ValueError: adresse hors des statiques ou image EPS / PS
    """
    allowed = urlsplit(f"{DOMAIN}/static/")
    target = urlsplit(url)
    same_origin = (target.scheme, target.netloc) == (allowed.scheme, allowed.netloc)

    if not same_origin or not normpath(unquote(target.path)).startswith(allowed.path):
        raise ValueError(f"adresse non autorisée dans une facture : {url[:200]}")

    with OPENER.open(url, timeout=TIMEOUT) as response:
        content = response.read()
        mime_type = response.headers.get_content_type()

    if content.startswith(POSTSCRIPT_SIGNATURES):
        raise ValueError(f"image EPS / PS non autorisée dans une facture : {url[:200]}")

    return {"string": content, "mime_type": mime_type}
