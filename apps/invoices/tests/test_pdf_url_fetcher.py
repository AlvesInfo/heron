# pylint: disable=E0401,W0621
"""FR : Tests du chargement des ressources des factures pdf (logos et polices uniquement)

EN : Tests for pdf invoices resource loading

created at: 2026-12-24
created by: Paulo ALVES
"""

import io
import logging
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError

import pytest
from PIL import EpsImagePlugin, Image
from weasyprint import HTML

from apps.invoices.bin import pdf_url_fetcher
from apps.invoices.bin.pdf_formation import invoice_formation_pdf
from apps.invoices.bin.pdf_url_fetcher import static_url_fetcher
from apps.invoices.models import CentersInvoices, SignboardsInvoices
from apps.invoices.tests.helpers_pdf import page_count

FONT = b"\x00\x01\x00\x00police"
EPS = b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\n"
EPS_BINAIRE = b"\xc5\xd0\xd3\xc6" + b"\x00" * 40


def png() -> bytes:
    """Un PNG valide"""
    buffer = io.BytesIO()
    Image.new("RGB", (10, 10), "red").save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def static_server(settings):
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
    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        """Sert `files`, redirige /static/redirection vers un fichier hors des statiques"""

        def do_GET(self):
            hits.append(self.path)
            if self.path == "/static/redirection":
                self.send_response(302)
                self.send_header("Location", "/media/secret.txt")
                self.end_headers()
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
    settings.PDF_STATIC_DOMAIN = f"http://127.0.0.1:{server.server_port}"
    yield settings.PDF_STATIC_DOMAIN, hits
    server.shutdown()
    server.server_close()


@pytest.fixture
def secret_file(tmp_path) -> Path:
    """Fichier du serveur qui ne doit jamais entrer dans une facture"""
    path = tmp_path / "secret.png"
    path.write_bytes(png())
    return path


@pytest.fixture
def weasyprint_errors(caplog, monkeypatch):
    """Erreurs de WeasyPrint, dont le logger ne remonte pas jusqu'à caplog"""
    logger = logging.getLogger("weasyprint")
    monkeypatch.setattr(logger, "propagate", True)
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
    """Hors de PDF_STATIC_DOMAIN/static/ : refus avant toute ouverture"""
    domain, _ = static_server
    opened: list[str] = []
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
@pytest.mark.django_db
def test_facture_generee_malgre_les_ressources_refusees(
    static_server,
    secret_file,
    tmp_path,
    make_sale_with_lines,
    monkeypatch,
    weasyprint_errors,
):
    """Fichier local en pièce jointe et en image, redirection, logo EPS : la facture sort sans eux"""
    domain, hits = static_server
    monkeypatch.setattr(
        EpsImagePlugin, "Ghostscript", lambda *_a, **_k: pytest.fail("Ghostscript appelé")
    )
    secret = secret_file.as_uri()
    sale = make_sale_with_lines([{"first_name": "Jean"}], slug="formation")
    SignboardsInvoices.objects.update(logo_signboard="logos/faux.png")
    CentersInvoices.objects.update(
        legal_notice_center=(
            f'<link rel="attachment" href="{secret}">'
            f'<a rel="attachment" href="{secret}">pièce</a>'
            f'<img src="{secret}"><img src="{domain}/static/redirection">'
        )
    )
    pdf_path = tmp_path / "formation.pdf"

    invoice_formation_pdf(uuid_invoice=sale.uuid_identification, pdf_path=pdf_path)

    assert page_count(pdf_path) >= 1
    assert b"EmbeddedFile" not in pdf_path.read_bytes()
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
