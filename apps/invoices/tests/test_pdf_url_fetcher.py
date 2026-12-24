"""Tests du chargement des ressources des factures pdf (logos et polices uniquement)"""
import io
import logging
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest
from PIL import EpsImagePlugin, Image
from weasyprint import HTML

from apps.centers_clients.tests.test_identifiants_cosium import make
from apps.centers_purchasing.models import ChildCenterPurchase
from apps.invoices.bin import pdf_sumary, pdf_url_fetcher
from apps.invoices.bin.pdf_url_fetcher import static_url_fetcher
from apps.invoices.bin.playwright import pdf_utils
from apps.invoices.models import (
    CentersInvoices,
    PartiesInvoices,
    SaleInvoice,
    SignboardsInvoices,
)

FONT = b"\x00\x01\x00\x00police"
EPS = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\n"
EPS_BINAIRE = b"\xc5\xd0\xd3\xc6" + b"\x00" * 40


def png():
    """Un PNG valide"""
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def static_server(monkeypatch):
    """Serveur HTTP local des statiques : renvoie son domaine et les chemins demandés"""
    files = {
        "/static/logo.png": ("image/png", png()),
        "/static/logo%20bis.png": ("image/png", png()),
        "/static/Clan.otf": ("application/octet-stream", FONT),
        "/static/logo.eps": ("application/postscript", EPS),
        "/static/faux.png": ("image/png", EPS),
        "/static/binaire.png": ("image/png", EPS_BINAIRE),
        "/media/secret.txt": ("text/plain", b"secret"),
    }
    hits = []

    class Handler(BaseHTTPRequestHandler):
        """Sert `files`, redirige /static/redirection vers un fichier hors des statiques"""

        def do_GET(self):
            hits.append(self.path)
            if self.path == "/static/redirection":
                self.send_response(302)
                self.send_header("Location", "/media/secret.txt")
                self.end_headers()
                return
            if self.path not in files:
                self.send_error(404)
                return
            mime_type, content = files[self.path]
            self.send_response(200)
            self.send_header("Content-Type", mime_type)
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            """Pas de sortie console"""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    domain = f"http://127.0.0.1:{server.server_port}"
    # DOMAIN est importé dans chaque module : jamais de requête vers le vrai serveur
    monkeypatch.setattr(pdf_url_fetcher, "DOMAIN", domain)
    monkeypatch.setattr(pdf_sumary, "DOMAIN", domain)
    yield domain, hits
    server.shutdown()
    server.server_close()


@pytest.fixture
def secret_file(tmp_path):
    """Fichier du serveur qui ne doit jamais entrer dans une facture"""
    path = tmp_path / "secret.png"
    path.write_bytes(png())
    return path


@pytest.fixture
def weasyprint_errors(caplog, monkeypatch):
    """Erreurs de WeasyPrint, dont le logger ne remonte pas jusqu'à caplog"""
    monkeypatch.setattr(logging.getLogger("weasyprint"), "propagate", True)
    caplog.set_level(logging.ERROR, logger="weasyprint")
    return caplog


# RESSOURCES PRÉVUES ===============================================================================
@pytest.mark.parametrize(
    ("path", "mime_type", "content"),
    [
        ("/static/logo.png", "image/png", png()),
        ("/static/logo%20bis.png", "image/png", png()),
        ("/static/Clan.otf", "application/octet-stream", FONT),
    ],
)
def test_logo_et_police_charges(static_server, path, mime_type, content):
    domain, _ = static_server

    assert static_url_fetcher(domain + path) == {"string": content, "mime_type": mime_type}


# RESSOURCES REFUSÉES ==============================================================================
@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "data:image/png;base64,AAAA",
        "ftp://127.0.0.1/static/logo.png",
        "http://exemple.test/static/logo.png",
        "https://{host}/static/logo.png",
        "http://{host}@exemple.test/static/logo.png",
        "http://{host}.exemple.test/static/logo.png",
        "http://{host}/media/secret.txt",
        "http://{host}/static",
        "http://{host}/static_autre/logo.png",
        "http://{host}/static/../media/secret.txt",
        "http://{host}/static/%2e%2e/media/secret.txt",
        "http://{host}/static/..%2fmedia/secret.txt",
        "http://{host}/static//../../media/secret.txt",
        "/static/logo.png",
    ],
)
def test_adresse_refusee_sans_requete(static_server, monkeypatch, url):
    """Hors de DOMAIN/static/ : refus avant toute ouverture"""
    domain, _ = static_server
    opened = []
    monkeypatch.setattr(pdf_url_fetcher.OPENER, "open", lambda url, **_: opened.append(url))

    with pytest.raises(ValueError, match="non autorisée"):
        static_url_fetcher(url.format(host=domain.removeprefix("http://")))

    assert opened == []


def test_redirection_refusee(static_server):
    """La cible de la redirection n'est jamais demandée"""
    domain, hits = static_server

    with pytest.raises(HTTPError) as error:
        static_url_fetcher(f"{domain}/static/redirection")
    error.value.close()

    assert error.value.code == 302
    assert hits == ["/static/redirection"]


@pytest.mark.parametrize("name", ["logo.eps", "faux.png", "binaire.png"])
def test_eps_refuse(static_server, name):
    """Refus sur le contenu, quelle que soit l'extension"""
    domain, _ = static_server

    with pytest.raises(ValueError, match="EPS"):
        static_url_fetcher(f"{domain}/static/{name}")


# FACTURES =========================================================================================
def test_facture_generee_malgre_les_ressources_refusees(
    db, static_server, secret_file, tmp_path, monkeypatch, weasyprint_errors
):
    """Fichier local en pièce jointe et en image, redirection, logo EPS : la facture sort sans eux"""
    domain, hits = static_server
    monkeypatch.setattr(
        EpsImagePlugin, "Ghostscript", lambda *_a, **_k: pytest.fail("Ghostscript appelé")
    )
    secret = secret_file.as_uri()
    make(ChildCenterPurchase, code="ACF")
    sale = make(
        SaleInvoice,
        centers=make(
            CentersInvoices,
            legal_notice_center=f'<link rel="attachment" href="{secret}">',
            footer=f'<img src="{secret}"><img src="{domain}/static/redirection">',
        ),
        signboard=make(
            SignboardsInvoices,
            code_signboard="ACF",
            logo_signboard="logos/faux.png",
            message=f'<a rel="attachment" href="{secret}">pièce</a>',
        ),
        parties=make(PartiesInvoices),
    )
    pdf_path = tmp_path / "resume.pdf"

    pdf_sumary.summary_invoice_pdf(sale.cct, pdf_path)

    content = pdf_path.read_bytes()
    assert content.startswith(b"%PDF")
    assert b"EmbeddedFile" not in content
    assert "/static/faux.png" in hits
    assert "/media/secret.txt" not in hits
    messages = weasyprint_errors.text
    assert messages.count("Failed to load attachment") == 2
    assert f"Failed to load image at '{secret}'" in messages
    assert "image EPS / PS non autorisée" in messages


def test_piece_jointe_locale_sans_protection(secret_file):
    """Témoin : sans url_fetcher, WeasyPrint joint bien le fichier local"""
    html = f'<link rel="attachment" href="{secret_file.as_uri()}">'

    assert b"EmbeddedFile" in HTML(string=html).write_pdf()
    assert b"EmbeddedFile" not in HTML(string=html, url_fetcher=static_url_fetcher).write_pdf()


def test_tous_les_generateurs_sont_proteges():
    """Aucun HTML(...) des générateurs de factures sans static_url_fetcher"""
    calls = [
        call
        for path in Path(pdf_url_fetcher.__file__).parent.glob("*.py")
        for call in re.findall(r"\bHTML\([^)]*\)", path.read_text(encoding="utf-8"))
    ]

    assert len(calls) == 13
    assert set(calls) == {"HTML(string=content, url_fetcher=static_url_fetcher)"}


# PLAYWRIGHT =======================================================================================
def test_playwright_ne_charge_que_les_statiques(static_server, tmp_path, monkeypatch):
    """Toute requête de la page passe par static_url_fetcher : contenu fourni ou requête annulée"""
    domain, hits = static_server
    routes = {}
    answers = []
    page = SimpleNamespace(
        route=lambda pattern, handler: routes.update({pattern: handler}),
        set_content=lambda *_a, **_k: [
            routes["**/*"](
                SimpleNamespace(
                    request=SimpleNamespace(url=url),
                    fulfill=lambda **answer: answers.append(answer),
                    abort=answers.append,
                )
            )
            for url in (
                f"{domain}/static/logo.png",
                f"{domain}/media/secret.txt",
                f"{domain}/static/redirection",
                "http://exemple.test/script",
            )
        ],
        pdf=lambda **_: None,
        close=lambda: None,
    )
    monkeypatch.setattr(
        pdf_utils, "get_browser_manager", lambda: SimpleNamespace(new_page=lambda: page)
    )

    pdf_utils.html_to_pdf("<p>facture</p>", tmp_path / "facture.pdf")

    assert answers == [{"body": png(), "content_type": "image/png"}] + ["aborted"] * 3
    assert hits == ["/static/logo.png", "/static/redirection"]
