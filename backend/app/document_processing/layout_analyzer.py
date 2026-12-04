"""Layout-aware PDF block ordering, header/footer filtering, and mixed-region detection."""

from collections import Counter
from dataclasses import dataclass, field
import re
import pymupdf

_PROTECTED_ENGINEERING_RE = re.compile(
    r"(?:\b\d{1,4}\+\d{3}\b|\b(?:carriageway|formation|shoulder|median|pavement|culvert|bridge|boq|gsb|wmm|dbm|bc|pqc|aadt|cbr|msa)\b|\b(?:mm|cm|m|km|kmph|km/h|crore|lakh|inr|rs\.?)\b)",
    re.IGNORECASE,
)


@dataclass
class TextBlockInfo:
    """Single PyMuPDF block with coordinates and column classification."""

    block_index: int
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    block_type: int  # 0 = text, 1 = image
    column_index: int | None = None

    def to_dict(self) -> dict:
        return {
            "block_index": self.block_index,
            "bbox": [round(self.x0, 2), round(self.y0, 2), round(self.x1, 2), round(self.y1, 2)],
            "block_type": self.block_type,
            "column_index": self.column_index,
        }


@dataclass
class PageLayoutAnalysis:
    """Layout-aware analysis result for one PDF page."""

    ordered_text: str
    blocks: list[TextBlockInfo] = field(default_factory=list)
    image_regions: list[dict] = field(default_factory=list)
    page_width: float = 0.0
    page_height: float = 0.0
    rotation: int = 0
    is_two_column: bool = False
    reading_order_uncertain: bool = False
    warnings: list[str] = field(default_factory=list)


def analyze_page_layout(page: pymupdf.Page) -> PageLayoutAnalysis:
    """Extract blocks with bounding boxes and compute deterministic column-aware reading order."""
    rect = getattr(page, "rect", None)
    width = float(getattr(rect, "width", 612.0) or 612.0)
    height = float(getattr(rect, "height", 792.0) or 792.0)
    rotation = int(getattr(page, "rotation", 0) or 0)

    raw_blocks = page.get_text("blocks") or []
    text_blocks: list[TextBlockInfo] = []
    image_regions: list[dict] = []

    for idx, blk in enumerate(raw_blocks):
        x0, y0, x1, y1 = float(blk[0]), float(blk[1]), float(blk[2]), float(blk[3])
        btext = str(blk[4] or "").strip()
        btype = int(blk[6]) if len(blk) > 6 else 0

        if btype == 1:
            area = max(0.0, (x1 - x0) * (y1 - y0))
            page_area = max(1.0, width * height)
            if (x1 - x0) >= 120.0 and (y1 - y0) >= 60.0 and (area / page_area) >= 0.05:
                image_regions.append(
                    {
                        "block_index": idx,
                        "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                        "area_ratio": round(area / page_area, 4),
                    }
                )
            continue

        if not btext:
            continue

        text_blocks.append(
            TextBlockInfo(
                block_index=idx,
                x0=x0,
                y0=y0,
                x1=x1,
                y1=y1,
                text=btext,
                block_type=0,
            )
        )

    # Also inspect get_image_info for embedded raster images not surfaced as type=1 blocks
    if not image_regions:
        try:
            for img_idx, info in enumerate(page.get_image_info(xrefs=False) or []):
                bbox = info.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                x0, y0, x1, y1 = [float(v) for v in bbox]
                area = max(0.0, (x1 - x0) * (y1 - y0))
                page_area = max(1.0, width * height)
                if (x1 - x0) >= 120.0 and (y1 - y0) >= 60.0 and (area / page_area) >= 0.05:
                    image_regions.append(
                        {
                            "block_index": img_idx,
                            "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                            "area_ratio": round(area / page_area, 4),
                        }
                    )
        except Exception:
            pass

    if not text_blocks:
        return PageLayoutAnalysis(
            ordered_text="",
            blocks=[],
            image_regions=image_regions,
            page_width=round(width, 2),
            page_height=round(height, 2),
            rotation=rotation,
        )

    mid_x = width / 2.0
    left_margin_limit = width * 0.48
    right_margin_start = width * 0.52

    left_col: list[TextBlockInfo] = []
    right_col: list[TextBlockInfo] = []
    spanning: list[TextBlockInfo] = []

    for tb in text_blocks:
        if tb.x1 <= left_margin_limit:
            tb.column_index = 0
            left_col.append(tb)
        elif tb.x0 >= right_margin_start:
            tb.column_index = 1
            right_col.append(tb)
        else:
            spanning.append(tb)

    is_two_column = len(left_col) >= 2 and len(right_col) >= 2
    warnings: list[str] = []
    uncertain = False

    if is_two_column:
        col_top = min(b.y0 for b in left_col + right_col)
        col_bot = max(b.y1 for b in left_col + right_col)
        # Check if spanning blocks overlap vertically inside the column zone
        overlapping_spans = [
            s for s in spanning if s.y1 > col_top + 4 and s.y0 < col_bot - 4 and (s.x1 - s.x0) > width * 0.4
        ]
        if overlapping_spans:
            # Uncertain column structure: preserve original PyMuPDF order and record warning
            uncertain = True
            is_two_column = False
            warnings.append("Overlapping multi-column blocks detected; preserved native block order.")
            ordered = text_blocks
        else:
            top_spans = sorted([s for s in spanning if s.y1 <= col_top + 4], key=lambda b: (b.y0, b.x0))
            bot_spans = sorted([s for s in spanning if s.y0 >= col_bot - 4], key=lambda b: (b.y0, b.x0))
            left_sorted = sorted(left_col, key=lambda b: (b.y0, b.x0))
            right_sorted = sorted(right_col, key=lambda b: (b.y0, b.x0))
            ordered = top_spans + left_sorted + right_sorted + bot_spans
    else:
        ordered = sorted(text_blocks, key=lambda b: (round(b.y0, 1), round(b.x0, 1)))

    ordered_text = "\n".join(b.text for b in ordered if b.text).strip()
    return PageLayoutAnalysis(
        ordered_text=ordered_text,
        blocks=ordered,
        image_regions=image_regions,
        page_width=round(width, 2),
        page_height=round(height, 2),
        rotation=rotation,
        is_two_column=is_two_column,
        reading_order_uncertain=uncertain,
        warnings=warnings,
    )


def _normalize_hf_candidate(text: str) -> str:
    """Normalize page numbers/digits for cross-page header/footer frequency matching."""
    cleaned = " ".join(text.split())
    return re.sub(r"\b\d+\b", "<NUM>", cleaned).lower()


def filter_repeated_headers_footers(
    pages_layouts: list[PageLayoutAnalysis],
) -> tuple[list[str], list[list[dict]]]:
    """
    Identify repeated running headers/footers across multi-page PDFs without deleting
    original text or discarding protected engineering parameters.
    Returns (filtered_texts_per_page, excluded_entries_per_page).
    """
    num_pages = len(pages_layouts)
    if num_pages < 3:
        return [pl.ordered_text for pl in pages_layouts], [[] for _ in pages_layouts]

    top_counts: Counter[str] = Counter()
    bot_counts: Counter[str] = Counter()

    for pl in pages_layouts:
        h = pl.page_height or 792.0
        seen_top: set[str] = set()
        seen_bot: set[str] = set()
        for blk in pl.blocks:
            if blk.y1 <= h * 0.14:
                norm = _normalize_hf_candidate(blk.text)
                if norm and norm not in seen_top:
                    top_counts[norm] += 1
                    seen_top.add(norm)
            elif blk.y0 >= h * 0.86:
                norm = _normalize_hf_candidate(blk.text)
                if norm and norm not in seen_bot:
                    bot_counts[norm] += 1
                    seen_bot.add(norm)

    min_repeats = max(2, (num_pages + 1) // 2)
    repeated_top = {k for k, cnt in top_counts.items() if cnt >= min_repeats}
    repeated_bot = {k for k, cnt in bot_counts.items() if cnt >= min_repeats}

    filtered_texts: list[str] = []
    excluded_per_page: list[list[dict]] = []

    for pl in pages_layouts:
        h = pl.page_height or 792.0
        kept_lines: list[str] = []
        excluded: list[dict] = []
        for blk in pl.blocks:
            norm = _normalize_hf_candidate(blk.text)
            is_top_hf = blk.y1 <= h * 0.14 and norm in repeated_top
            is_bot_hf = blk.y0 >= h * 0.86 and norm in repeated_bot
            if (is_top_hf or is_bot_hf) and not _PROTECTED_ENGINEERING_RE.search(blk.text):
                excluded.append(
                    {
                        "region": "header" if is_top_hf else "footer",
                        "text": blk.text,
                        "bbox": [round(blk.x0, 2), round(blk.y0, 2), round(blk.x1, 2), round(blk.y1, 2)],
                    }
                )
            else:
                kept_lines.append(blk.text)
        filtered_texts.append("\n".join(kept_lines).strip())
        excluded_per_page.append(excluded)

    return filtered_texts, excluded_per_page
