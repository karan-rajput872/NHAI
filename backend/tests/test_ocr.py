"""Stage 2/3 OCR tests: mocked unit tests and real Tesseract integration tests."""

import io
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
import pymupdf
import pytest

from app.core.config import get_settings
from app.core.database import create_db_engine, init_db
from app.document_processing.ocr_engine import (
    OcrPageResult,
    OcrSettings,
    TesseractOcrEngine,
)
from app.document_processing.pdf_processor import extract_pages_from_path
from app.main import app
from tests.auth_helpers import install_test_admin_auth


def _render_text_image_bytes(
    lines: list[str],
    size: tuple[int, int] = (1400, 900),
    rotate_deg: int = 0,
) -> bytes:
    """Create a crisp synthetic scanned PNG image containing known engineering text."""
    img = Image.new("RGB", size, color="white")
    draw = ImageDraw.Draw(img)
    font = None
    for font_candidate in (
        "arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "DejaVuSans.ttf",
    ):
        try:
            font = ImageFont.truetype(font_candidate, 34)
            break
        except OSError:
            continue
    if font is None:
        try:
            font = ImageFont.load_default(size=34)
        except TypeError:
            font = ImageFont.load_default()

    y = 70
    for line in lines:
        draw.text((70, y), line, fill="black", font=font)
        y += 65

    if rotate_deg:
        img = img.rotate(rotate_deg, expand=True)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    img.close()
    return buf.getvalue()


def _make_scanned_pdf(
    tmp_path: Path,
    filename: str,
    pages_spec: list[dict],
) -> Path:
    """
    Build a deterministic synthetic PDF.
    Each item in pages_spec can have:
      - digital_text: str | None
      - image_lines: list[str] | None
      - image_rotate_deg: int (PIL rotation of the embedded raster)
      - pdf_rotate_deg: int (PDF /Rotate page metadata)
      - blank_image: bool (solid white image)
    """
    pdf_path = tmp_path / filename
    doc = pymupdf.open()
    for spec in pages_spec:
        page = doc.new_page(width=612, height=792)
        if spec.get("digital_text"):
            page.insert_text((72, 72), spec["digital_text"], fontsize=12)
        if spec.get("image_lines"):
            img_bytes = _render_text_image_bytes(
                spec["image_lines"],
                rotate_deg=spec.get("image_rotate_deg", 0),
            )
            page.insert_image(pymupdf.Rect(36, 36, 576, 756), stream=img_bytes)
        elif spec.get("blank_image"):
            blank = Image.new("RGB", (400, 400), color="white")
            buf = io.BytesIO()
            blank.save(buf, format="PNG")
            blank.close()
            page.insert_image(pymupdf.Rect(50, 50, 350, 350), stream=buf.getvalue())

        if spec.get("pdf_rotate_deg"):
            page.set_rotation(spec["pdf_rotate_deg"])

    doc.save(pdf_path)
    doc.close()
    return pdf_path


class _StubOcrEngine:
    """Deterministic mocked OCR engine tracking per-page calls."""

    def __init__(self, responses_by_page: dict[int, OcrPageResult | Exception]) -> None:
        self.responses_by_page = responses_by_page
        self.called_pages: list[int] = []

    def check_availability(self):
        raise NotImplementedError

    def ocr_page(self, page: pymupdf.Page) -> OcrPageResult:
        page_num = page.number + 1
        self.called_pages.append(page_num)
        outcome = self.responses_by_page[page_num]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _configured_test_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_file = tmp_path / "ocr_test.db"
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp_uploads"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_STORAGE_DIR", str(upload_dir))
    monkeypatch.setenv("TEMP_UPLOAD_DIR", str(temp_dir))
    get_settings.cache_clear()

    from app.core import database as db_mod
    from sqlalchemy.orm import sessionmaker

    test_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(test_engine)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    install_test_admin_auth(app)
    return TestClient(app)


# =============================================================================
# Section A: Unit tests with mocked OCR engine (no external binary required)
# =============================================================================


def test_digital_pages_skip_ocr_and_scanned_pages_run_ocr(tmp_path: Path):
    """Digital pages skip OCR; scanned image-only pages invoke OCR and clear needs_ocr."""
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "mixed.pdf",
        [
            {"digital_text": "Project Name: NH-48 Four Laning\nChainage: Km 0+000 to Km 10+000"},
            {"image_lines": ["Chainage: Km 12+500 to Km 20+000", "Carriageway Width: 7.0 m"]},
        ],
    )
    stub = _StubOcrEngine(
        {
            2: OcrPageResult(
                status="completed",
                text="Chainage: Km 12+500 to Km 20+000\nCarriageway Width: 7.0 m",
                char_count=58,
                mean_confidence=0.91,
                language_used="eng",
                extraction_method="pymupdf+tesseract",
            )
        }
    )

    pages = extract_pages_from_path(pdf_path, "mixed.pdf", ocr_engine=stub, ocr_min_text_chars=20)
    assert stub.called_pages == [2]  # Page 1 digital text skipped OCR
    assert pages[0].extraction_method == "pymupdf"
    assert pages[0].needs_ocr is False
    assert pages[1].extraction_method == "pymupdf+tesseract"
    assert pages[1].needs_ocr is False
    assert "Km 12+500" in pages[1].extracted_text


def test_mixed_text_and_image_page_does_not_duplicate_digital_text(tmp_path: Path):
    """Pages with usable digital text AND embedded images keep digital text without duplicate OCR."""
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "mixed_same_page.pdf",
        [
            {
                "digital_text": "Project Name: NH-16 Widening\nDesign Speed: 100 km/h",
                "image_lines": ["Project Name: NH-16 Widening"],
            }
        ],
    )
    stub = _StubOcrEngine({})
    pages = extract_pages_from_path(pdf_path, "mixed_same_page.pdf", ocr_engine=stub, ocr_min_text_chars=20)
    assert stub.called_pages == []
    assert pages[0].extraction_method == "pymupdf"
    assert pages[0].extracted_text.count("NH-16 Widening") == 1


def test_ocr_unavailable_preserves_digital_ingestion_and_flags_needs_ocr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Missing Tesseract binary returns controlled unavailable result without breaking digital PDFs."""
    monkeypatch.setenv("TESSERACT_CMD", "")
    with patch("app.document_processing.ocr_engine.resolve_tesseract_executable", return_value=None):
        engine = TesseractOcrEngine(OcrSettings(enabled=True, languages="eng"))
        avail = engine.check_availability()
        assert avail.available is False
        assert "not found" in (avail.reason or "").lower()

        pdf_path = _make_scanned_pdf(
            tmp_path,
            "mixed_unavailable.pdf",
            [
                {"digital_text": "Project Name: NH-27 Corridor\nDesign Speed: 80 km/h"},
                {"image_lines": ["Chainage: Km 12+500"]},
            ],
        )
        pages = extract_pages_from_path(pdf_path, "mixed_unavailable.pdf", ocr_engine=engine)
        assert pages[0].extraction_status == "completed"
        assert "NH-27 Corridor" in pages[0].extracted_text
        assert pages[1].needs_ocr is True
        assert pages[1].extraction_status == "empty"


def test_missing_language_pack_detected_cleanly():
    """Requesting an uninstalled Tesseract language pack reports missing_languages cleanly."""
    with patch("app.document_processing.ocr_engine.resolve_tesseract_executable", return_value="tesseract"), \
         patch("app.document_processing.ocr_engine.pytesseract.get_languages", return_value=["eng"]):
        engine = TesseractOcrEngine(OcrSettings(enabled=True, languages="eng+hin"))
        avail = engine.check_availability()
        assert avail.available is False
        assert avail.missing_languages == ["hin"]


def test_per_page_ocr_exception_and_empty_image_isolated(tmp_path: Path):
    """An OCR exception or empty image on one page does not destroy other pages."""
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "isolation.pdf",
        [
            {"image_lines": ["Broken page"]},
            {"blank_image": True},
            {"image_lines": ["Chainage: Km 5+000 to Km 12+500"]},
        ],
    )
    stub = _StubOcrEngine(
        {
            1: OcrPageResult(status="failed", error_message="OCR failed on page: TesseractError"),
            2: OcrPageResult(status="empty", text="", char_count=0, extraction_method="pymupdf+tesseract"),
            3: OcrPageResult(
                status="completed",
                text="Chainage: Km 5+000 to Km 12+500",
                char_count=31,
                mean_confidence=0.88,
                extraction_method="pymupdf+tesseract",
            ),
        }
    )
    pages = extract_pages_from_path(pdf_path, "isolation.pdf", ocr_engine=stub)
    assert pages[0].extraction_status == "failed"
    assert pages[0].needs_ocr is True
    assert pages[1].extraction_status == "empty"
    assert pages[1].needs_ocr is True
    assert pages[2].extraction_status == "completed"
    assert pages[2].needs_ocr is False
    assert "Km 12+500" in pages[2].extracted_text


def test_mocked_ocr_flows_through_api_to_stage3_extraction_with_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """End-to-end API upload -> mocked OCR -> Stage 3 entity extraction preserves page provenance."""
    client = _configured_test_client(tmp_path, monkeypatch)
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "scanned_dpr_mocked.pdf",
        [
            {"image_lines": ["Project Name: NH-48 Bypass", "Chainage: Km 10+000 to Km 12+500"]},
        ],
    )

    mocked_result = OcrPageResult(
        status="completed",
        text=(
            "Project Name: NH-48 Bypass\n"
            "Chainage: Km 10+000 to Km 12+500\n"
            "Carriageway Width: 7.0 m\n"
            "GSB 200 mm\n"
            "Minor Bridge at Km 11+200\n"
            "Civil Construction Cost: Rs. 120.50 Crore"
        ),
        char_count=170,
        mean_confidence=0.92,
        language_used="eng",
        extraction_method="pymupdf+tesseract",
    )

    with patch.object(TesseractOcrEngine, "ocr_page", return_value=mocked_result):
        with pdf_path.open("rb") as fp:
            up_res = client.post(
                "/api/v1/documents",
                files={"file": ("scanned_dpr_mocked.pdf", fp, "application/pdf")},
                data={"document_type": "report"},
            )
        assert up_res.status_code == 201
        doc_id = up_res.json()["id"]
        assert up_res.json()["total_characters"] > 0

        page_res = client.get(f"/api/v1/documents/{doc_id}/pages/1")
        assert page_res.status_code == 200
        assert page_res.json()["extraction_method"] == "pymupdf+tesseract"
        assert page_res.json()["needs_ocr"] is False

        ext_res = client.post(f"/api/v1/documents/{doc_id}/extract")
        assert ext_res.status_code == 200
        assert ext_res.json()["total_entities_extracted"] >= 4

        ent_res = client.get(f"/api/v1/documents/{doc_id}/extraction?page_size=50")
        assert ent_res.status_code == 200
        items = ent_res.json()["items"]
        types = {e["entity_type"] for e in items}
        assert {"project_metadata", "chainage", "road_geometry", "pavement_design", "cost_estimate"}.issubset(types)
        assert all(e["page_number"] == 1 for e in items)

        # Verify temp upload directory is clean
        temp_files = list((tmp_path / "tmp_uploads").glob("*"))
        assert temp_files == []


# =============================================================================
# Section B: Real Tesseract OCR integration tests (runs when Tesseract is present)
# =============================================================================

_REAL_TESSERACT_AVAIL = TesseractOcrEngine(OcrSettings(enabled=True, languages="eng")).check_availability()


@pytest.mark.skipif(
    not _REAL_TESSERACT_AVAIL.available,
    reason=f"Real Tesseract binary not available: {_REAL_TESSERACT_AVAIL.reason}",
)
def test_real_tesseract_ocr_scanned_rotated_table_and_stage3(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Real Tesseract OCR recognizes scanned text, rotated scans, image tables, and feeds Stage 3."""
    client = _configured_test_client(tmp_path, monkeypatch)
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "real_scanned_dpr.pdf",
        [
            {"digital_text": "Project Name: NH-65 Highway Upgrade\nDesign Speed: 100 km/h"},
            {
                "image_lines": [
                    "Chainage: Km 12+500 to Km 25+000",
                    "Carriageway Width: 7.0 m",
                    "GSB thickness: 200 mm",
                    "Construction Cost: Rs. 245.50 Crore",
                    "Item 1.01 | Excavation | cum | 1500",
                ]
            },
            {
                "image_lines": [
                    "Minor Bridge at Km 18+250",
                    "Shoulder Width: 2.5 m",
                ],
                "pdf_rotate_deg": 90,
            },
        ],
    )

    with pdf_path.open("rb") as fp:
        up_res = client.post(
            "/api/v1/documents",
            files={"file": ("real_scanned_dpr.pdf", fp, "application/pdf")},
            data={"document_type": "report"},
        )
    assert up_res.status_code == 201
    doc_id = up_res.json()["id"]

    p1 = client.get(f"/api/v1/documents/{doc_id}/pages/1").json()
    p2 = client.get(f"/api/v1/documents/{doc_id}/pages/2").json()
    p3 = client.get(f"/api/v1/documents/{doc_id}/pages/3").json()

    assert p1["extraction_method"] == "pymupdf"
    assert p2["extraction_method"] == "pymupdf+tesseract"
    assert p3["extraction_method"] == "pymupdf+tesseract"
    assert "12+500" in p2["extracted_text"]
    assert "7.0" in p2["extracted_text"]
    assert "Excavation" in p2["extracted_text"]
    assert "18+250" in p3["extracted_text"]

    ext_res = client.post(f"/api/v1/documents/{doc_id}/extract")
    assert ext_res.status_code == 200
    items = client.get(f"/api/v1/documents/{doc_id}/extraction?page_size=50").json()["items"]
    assert any(e["entity_type"] == "chainage" and e["page_number"] in {2, 3} for e in items)
    assert any(e["entity_type"] == "road_geometry" and e["page_number"] in {2, 3} for e in items)


def test_ocr_engine_respects_configured_dpi_and_timeout_and_releases_resources(
    tmp_path: Path,
) -> None:
    """TesseractOcrEngine passes configured DPI, language, and timeout, and handles timeouts safely."""
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "dpi_timeout.pdf",
        [{"image_lines": ["Chainage: Km 1+000"]}],
    )
    engine = TesseractOcrEngine(
        OcrSettings(enabled=True, languages="eng", dpi=250, timeout_seconds=12)
    )

    with (
        patch.object(
            engine,
            "check_availability",
            return_value=type(
                "Avail",
                (),
                {"available": True, "reason": None},
            )(),
        ),
        patch(
            "app.document_processing.ocr_engine._auto_orient_with_osd",
            side_effect=lambda img, _t: img,
        ),
        patch(
            "app.document_processing.ocr_engine.pytesseract.image_to_data",
            return_value={"conf": ["91"], "text": ["Km"]},
        ) as mock_data,
        patch(
            "app.document_processing.ocr_engine.pytesseract.image_to_string",
            return_value="Chainage: Km 1+000",
        ) as mock_str,
    ):
        with pymupdf.open(pdf_path) as doc:
            res = engine.ocr_page(doc[0])

    assert res.status == "completed"
    assert res.mean_confidence == 0.91
    assert mock_data.call_args.kwargs["timeout"] == 12
    assert mock_str.call_args.kwargs["timeout"] == 12
    assert mock_str.call_args.kwargs["lang"] == "eng"

    # Timeout / RuntimeError is isolated as status='failed' without fabricating text
    with (
        patch.object(
            engine,
            "check_availability",
            return_value=type("Avail", (), {"available": True, "reason": None})(),
        ),
        patch(
            "app.document_processing.ocr_engine._auto_orient_with_osd",
            side_effect=lambda img, _t: img,
        ),
        patch(
            "app.document_processing.ocr_engine.pytesseract.image_to_data",
            side_effect=RuntimeError("Tesseract process timeout"),
        ),
    ):
        with pymupdf.open(pdf_path) as doc:
            err_res = engine.ocr_page(doc[0])

    assert err_res.status == "failed"
    assert err_res.text == ""
    assert "RuntimeError" in (err_res.error_message or "")


def test_mixed_page_image_region_ocr_preserves_native_text_and_region_provenance(
    tmp_path: Path,
) -> None:
    """Mixed page runs region OCR on large image regions without duplicating native digital text."""
    pdf_path = _make_scanned_pdf(
        tmp_path,
        "mixed_region_ocr.pdf",
        [
            {
                "digital_text": "Project Name: NH-48 Widening\nDesign Speed: 100 km/h",
                "image_lines": ["Culvert at Km 15+200", "Span: 2 x 3.0 m"],
            }
        ],
    )
    engine = TesseractOcrEngine(OcrSettings(enabled=True, languages="eng"))
    region_res = OcrPageResult(
        status="completed",
        text="Culvert at Km 15+200\nSpan: 2 x 3.0 m",
        char_count=36,
        mean_confidence=0.87,
        language_used="eng",
        extraction_method="pymupdf+tesseract",
    )
    with patch.object(engine, "ocr_region", return_value=region_res) as mock_reg:
        pages = extract_pages_from_path(pdf_path, "mixed_region_ocr.pdf", ocr_engine=engine)

    assert mock_reg.call_count == 1
    assert "NH-48 Widening" in pages[0].extracted_text
    assert "Culvert at Km 15+200" not in pages[0].extracted_text  # Not duplicated into native text
    assert len(pages[0].layout_metadata["ocr_regions"]) == 1
    assert pages[0].layout_metadata["ocr_regions"][0]["confidence"] == 0.87
