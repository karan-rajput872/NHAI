"""Maintainable OCR engine abstraction using PyMuPDF rendering and Tesseract OCR."""

from dataclasses import dataclass, field
import io
import os
from pathlib import Path
import shutil
from typing import Protocol
from PIL import Image, ImageOps
import pymupdf

try:
    import pytesseract
    from pytesseract import Output as TesseractOutput
    from pytesseract import TesseractError, TesseractNotFoundError
except ImportError:  # pragma: no cover - covered via runtime availability check
    pytesseract = None  # type: ignore[assignment]
    TesseractOutput = None  # type: ignore[assignment]

    class TesseractError(RuntimeError):
        pass

    class TesseractNotFoundError(RuntimeError):
        pass


@dataclass(frozen=True)
class OcrSettings:
    """Runtime configuration for PDF page OCR."""

    enabled: bool = True
    tesseract_cmd: str = ""
    languages: str = "eng"
    dpi: int = 200
    timeout_seconds: int = 30
    min_text_chars: int = 20
    preprocess_contrast: bool = True


@dataclass
class OcrAvailability:
    """Availability status of the OCR binary and requested language packs."""

    available: bool
    executable_path: str | None = None
    installed_languages: list[str] = field(default_factory=list)
    missing_languages: list[str] = field(default_factory=list)
    reason: str | None = None


@dataclass
class OcrPageResult:
    """Result of running OCR on a single rendered PDF page."""

    status: str  # "completed" | "empty" | "unavailable" | "failed"
    text: str = ""
    char_count: int = 0
    mean_confidence: float | None = None
    language_used: str = ""
    extraction_method: str = "tesseract"
    error_message: str | None = None


class OcrEngine(Protocol):
    """Protocol for pluggable page OCR engines."""

    def check_availability(self) -> OcrAvailability:
        """Check whether OCR binary and configured language packs are usable."""

    def ocr_page(self, page: pymupdf.Page) -> OcrPageResult:
        """Run OCR on a single PyMuPDF page and release temporary image memory."""


def resolve_tesseract_executable(configured_cmd: str = "") -> str | None:
    """Resolve Tesseract executable path from config, PATH, or common install locations."""
    cleaned = (configured_cmd or "").strip()
    if cleaned:
        candidate = Path(cleaned)
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(cleaned)
        return found

    env_cmd = os.environ.get("TESSERACT_CMD", "").strip()
    if env_cmd and Path(env_cmd).is_file():
        return env_cmd

    on_path = shutil.which("tesseract")
    if on_path:
        return on_path

    common_windows_paths = [
        Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
        Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
        Path.home() / "AppData/Local/Programs/Tesseract-OCR/tesseract.exe",
    ]
    for path in common_windows_paths:
        if path.is_file():
            return str(path)

    return None


def _parse_languages(languages: str) -> list[str]:
    return [part.strip() for part in (languages or "eng").split("+") if part.strip()]


def _mean_tesseract_confidence(data: dict) -> float | None:
    """Compute mean word confidence (0.0-1.0) from Tesseract TSV data without fabrication."""
    confs = data.get("conf") or []
    texts = data.get("text") or []
    valid: list[float] = []
    for raw_conf, raw_txt in zip(confs, texts):
        if not str(raw_txt or "").strip():
            continue
        try:
            c_val = float(raw_conf)
        except (TypeError, ValueError):
            continue
        if c_val >= 0:
            valid.append(c_val / 100.0)
    if not valid:
        return None
    return round(sum(valid) / len(valid), 4)


def _auto_orient_with_osd(image: Image.Image, timeout_seconds: int) -> Image.Image:
    """Attempt Tesseract OSD rotation correction on scanned images when rotated 90/180/270 deg."""
    if pytesseract is None:
        return image
    try:
        osd = pytesseract.image_to_osd(
            image,
            output_type=TesseractOutput.DICT,
            timeout=min(timeout_seconds, 10),
        )
        rotate_deg = int(osd.get("rotate", 0) or 0) % 360
        if rotate_deg in {90, 180, 270}:
            # PIL rotates counter-clockwise; clockwise rotate_deg correction is -rotate_deg
            return image.rotate(-rotate_deg, expand=True)
    except Exception:
        # OSD fails cleanly on sparse/short text pages; keep original orientation
        return image
    return image


class TesseractOcrEngine:
    """Page-by-page PyMuPDF + pytesseract OCR engine with safe resource cleanup."""

    def __init__(self, settings: OcrSettings | None = None) -> None:
        self.settings = settings or OcrSettings()

    def check_availability(self) -> OcrAvailability:
        """Check whether OCR is enabled, pytesseract is installed, and binary/langs exist."""
        if not self.settings.enabled:
            return OcrAvailability(available=False, reason="OCR is disabled by configuration.")

        if pytesseract is None:
            return OcrAvailability(
                available=False,
                reason="pytesseract Python package is not installed.",
            )

        exe = resolve_tesseract_executable(self.settings.tesseract_cmd)
        if not exe:
            return OcrAvailability(
                available=False,
                reason="Tesseract OCR executable was not found on PATH or configured path.",
            )

        pytesseract.pytesseract.tesseract_cmd = exe
        requested = _parse_languages(self.settings.languages)
        try:
            installed = pytesseract.get_languages(config="")
        except TesseractNotFoundError:
            return OcrAvailability(
                available=False,
                reason="Tesseract OCR executable could not be invoked.",
            )
        except Exception as exc:
            return OcrAvailability(
                available=False,
                executable_path=exe,
                reason=f"Failed to query Tesseract languages: {type(exc).__name__}",
            )

        missing = [lang for lang in requested if lang not in installed]
        if missing:
            return OcrAvailability(
                available=False,
                executable_path=exe,
                installed_languages=installed,
                missing_languages=missing,
                reason=f"Requested OCR language pack(s) not installed: {', '.join(missing)}.",
            )

        return OcrAvailability(
            available=True,
            executable_path=exe,
            installed_languages=installed,
            missing_languages=[],
        )

    def ocr_page(self, page: pymupdf.Page) -> OcrPageResult:
        """Render a single PDF page via PyMuPDF and recognize text via Tesseract."""
        return self._ocr_clip(page, clip_rect=None)

    def ocr_region(self, page: pymupdf.Page, bbox: list[float]) -> OcrPageResult:
        """Render and OCR a specific bounding-box region on a mixed page."""
        if len(bbox) != 4:
            return OcrPageResult(status="failed", error_message="Invalid OCR region bbox.")
        clip = pymupdf.Rect(bbox[0], bbox[1], bbox[2], bbox[3])
        return self._ocr_clip(page, clip_rect=clip)

    def _ocr_clip(self, page: pymupdf.Page, clip_rect: pymupdf.Rect | None) -> OcrPageResult:
        """Render a page or clipped region via PyMuPDF, preprocess deterministically, and run Tesseract."""
        availability = self.check_availability()
        if not availability.available:
            return OcrPageResult(
                status="unavailable",
                language_used=self.settings.languages,
                error_message=availability.reason,
            )

        pixmap: pymupdf.Pixmap | None = None
        png_bytes: bytes | None = None
        image: Image.Image | None = None
        oriented_image: Image.Image | None = None

        try:
            # PyMuPDF get_pixmap honors PDF /Rotate metadata automatically.
            pixmap = page.get_pixmap(dpi=self.settings.dpi, clip=clip_rect, alpha=False)
            png_bytes = pixmap.tobytes("png")
            pixmap = None

            with Image.open(io.BytesIO(png_bytes)) as raw_img:
                gray = ImageOps.grayscale(raw_img)
                image = (
                    ImageOps.autocontrast(gray, cutoff=1)
                    if self.settings.preprocess_contrast
                    else gray
                )
            png_bytes = None

            oriented_image = _auto_orient_with_osd(image, self.settings.timeout_seconds)

            data = pytesseract.image_to_data(
                oriented_image,
                lang=self.settings.languages,
                output_type=TesseractOutput.DICT,
                timeout=self.settings.timeout_seconds,
            )
            raw_text = pytesseract.image_to_string(
                oriented_image,
                lang=self.settings.languages,
                timeout=self.settings.timeout_seconds,
            )
            cleaned = (raw_text or "").strip()
            mean_conf = _mean_tesseract_confidence(data)

            return OcrPageResult(
                status="completed" if cleaned else "empty",
                text=cleaned,
                char_count=len(cleaned),
                mean_confidence=mean_conf,
                language_used=self.settings.languages,
                extraction_method="pymupdf+tesseract",
            )
        except TesseractNotFoundError:
            return OcrPageResult(
                status="unavailable",
                language_used=self.settings.languages,
                error_message="Tesseract OCR executable is unavailable.",
            )
        except (TesseractError, RuntimeError, OSError, ValueError) as exc:
            return OcrPageResult(
                status="failed",
                language_used=self.settings.languages,
                error_message=f"OCR failed on page: {type(exc).__name__}",
            )
        finally:
            if oriented_image is not None and oriented_image is not image:
                try:
                    oriented_image.close()
                except Exception:
                    pass
            if image is not None:
                try:
                    image.close()
                except Exception:
                    pass
            pixmap = None
            png_bytes = None
