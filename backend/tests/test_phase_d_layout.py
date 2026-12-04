"""Gate D2 tests: layout-aware reading order, header/footer filtering, mixed pages, and rotation."""

from pathlib import Path
import io
from PIL import Image
import pymupdf

from app.document_processing.pdf_processor import extract_pages_from_path


def test_two_column_reading_order_and_block_bboxes(tmp_path: Path) -> None:
    """Two-column PDFs extract left column top-to-bottom before right column, preserving block bboxes."""
    pdf_path = tmp_path / "two_col.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((50, 60), "Section 1: Alignment Summary", fontsize=12)
    # Left column blocks
    page.insert_text((50, 140), "Left A: Chainage Km 0+000 to Km 10+000", fontsize=10)
    page.insert_text((50, 220), "Left B: Carriageway Width: 7.0 m", fontsize=10)
    # Right column blocks
    page.insert_text((340, 140), "Right C: Design Speed: 100 km/h", fontsize=10)
    page.insert_text((340, 220), "Right D: GSB 200 mm", fontsize=10)
    doc.save(pdf_path)
    doc.close()

    pages = extract_pages_from_path(pdf_path, "two_col.pdf")
    assert len(pages) == 1
    meta = pages[0].layout_metadata
    assert meta is not None
    assert meta["is_two_column"] is True
    assert len(meta["blocks"]) >= 4
    txt = pages[0].extracted_text
    assert txt.index("Left A") < txt.index("Left B") < txt.index("Right C") < txt.index("Right D")


def test_repeated_headers_footers_filtered_while_preserving_original_and_protected_params(
    tmp_path: Path,
) -> None:
    """Running headers/footers are filtered in body text without deleting original text or engineering params."""
    pdf_path = tmp_path / "headers_footers.pdf"
    doc = pymupdf.open()
    for p_num in range(1, 5):
        page = doc.new_page(width=612, height=792)
        # Running header near top
        page.insert_text((50, 35), "NHAI DPR Draft Report - Package II", fontsize=9)
        # Body text
        page.insert_text((50, 200), f"Page {p_num} Body: Carriageway Width: 7.0 m", fontsize=11)
        # Running footer near bottom (except page 4 has a legitimate engineering parameter near bottom)
        if p_num < 4:
            page.insert_text((50, 745), f"Confidential Page {p_num} of 4", fontsize=9)
        else:
            page.insert_text((50, 745), "Km 12+500 Shoulder Width: 2.5 m", fontsize=9)
    doc.save(pdf_path)
    doc.close()

    pages = extract_pages_from_path(pdf_path, "headers_footers.pdf")
    assert len(pages) == 4
    # Original extracted_text preserves running headers
    assert "NHAI DPR Draft Report - Package II" in pages[0].extracted_text
    # Filtered body text excludes running headers/footers
    filt0 = pages[0].layout_metadata["filtered_body_text"]
    assert "NHAI DPR Draft Report - Package II" not in filt0
    assert "Confidential Page 1 of 4" not in filt0
    assert len(pages[0].layout_metadata["headers_footers_filtered"]) == 2
    # Protected engineering parameter near bottom on page 4 is preserved!
    filt3 = pages[3].layout_metadata["filtered_body_text"]
    assert "Km 12+500 Shoulder Width: 2.5 m" in filt3


def test_mixed_page_large_image_warning_and_rotated_empty_pages(tmp_path: Path) -> None:
    """Mixed digital+image pages record image region warnings; rotated and empty pages are handled."""
    pdf_path = tmp_path / "mixed_rotated.pdf"
    doc = pymupdf.open()

    # Page 1: digital text + large raster image
    p1 = doc.new_page(width=612, height=792)
    p1.insert_text((50, 60), "Project Name: NH-48 Mixed Page Inspection", fontsize=11)
    img = Image.new("RGB", (600, 400), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    img.close()
    p1.insert_image(pymupdf.Rect(50, 120, 500, 520), stream=buf.getvalue())

    # Page 2: rotated landscape page
    p2 = doc.new_page(width=842, height=595)
    p2.insert_text((60, 80), "Chainage: Km 0+000 to Km 5+000", fontsize=11)
    p2.set_rotation(90)

    # Page 3: completely blank page
    doc.new_page(width=612, height=792)
    doc.save(pdf_path)
    doc.close()

    pages = extract_pages_from_path(pdf_path, "mixed_rotated.pdf")
    assert pages[0].layout_metadata["mixed_page_with_large_images"] is True
    assert len(pages[0].layout_metadata["image_regions"]) == 1
    assert pages[1].layout_metadata["rotation"] == 90
    assert pages[2].is_empty_text is True
    assert pages[2].extraction_status == "empty"
