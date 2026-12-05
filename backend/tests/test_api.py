"""Backend API tests for health check, PDF extraction, and invalid file handling."""

from pathlib import Path
import pymupdf
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth


def _build_sample_pdf(pages_text: list[str]) -> bytes:
    """Create an in-memory multi-page PDF using PyMuPDF."""
    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_health_check() -> None:
    app = create_app()
    install_test_admin_auth(app)
    client = TestClient(app)

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "service" in data
    assert "version" in data
    assert "timestamp" in data


def test_process_valid_pdf_extracts_pages_and_text() -> None:
    app = create_app()
    install_test_admin_auth(app)
    client = TestClient(app)

    pdf_bytes = _build_sample_pdf(
        [
            "NHAI Highway Project Section A\nChainage 0+000 to 12+500",
            "Pavement Design Summary\nFlexible Pavement 4-Lane",
        ]
    )

    response = client.post(
        "/api/v1/documents/process",
        files={"file": ("sample_dpr.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["document_name"] == "sample_dpr.pdf"
    assert payload["page_count"] == 2
    assert payload["file_size_bytes"] == len(pdf_bytes)
    assert len(payload["pages"]) == 2
    assert payload["pages"][0]["page_number"] == 1
    assert "Chainage 0+000 to 12+500" in payload["pages"][0]["text"]
    assert payload["pages"][1]["page_number"] == 2
    assert "Flexible Pavement 4-Lane" in payload["pages"][1]["text"]


def test_rejects_non_pdf_extension() -> None:
    app = create_app()
    install_test_admin_auth(app)
    client = TestClient(app)

    response = client.post(
        "/api/v1/documents/process",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 400
    assert "PDF" in response.json()["detail"]


def test_rejects_fake_pdf_magic_bytes() -> None:
    app = create_app()
    install_test_admin_auth(app)
    client = TestClient(app)

    response = client.post(
        "/api/v1/documents/process",
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert "not a valid PDF" in response.json()["detail"]


def test_rejects_corrupted_pdf() -> None:
    app = create_app()
    install_test_admin_auth(app)
    client = TestClient(app)

    response = client.post(
        "/api/v1/documents/process",
        files={"file": ("corrupt.pdf", b"%PDF-1.4\n%%corrupted-body", "application/pdf")},
    )

    assert response.status_code == 422
    assert "Unable to read PDF" in response.json()["detail"]


def test_rejects_empty_pdf() -> None:
    app = create_app()
    install_test_admin_auth(app)
    client = TestClient(app)

    response = client.post(
        "/api/v1/documents/process",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_rejects_oversized_pdf(tmp_path: Path) -> None:
    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_settings] = lambda: Settings(
        max_upload_size_mb=1,
        temp_upload_dir=str(tmp_path),
    )
    client = TestClient(app)

    oversized_bytes = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 100))
    response = client.post(
        "/api/v1/documents/process",
        files={"file": ("large.pdf", oversized_bytes, "application/pdf")},
    )

    assert response.status_code == 413
    assert "maximum allowed size" in response.json()["detail"].lower()
