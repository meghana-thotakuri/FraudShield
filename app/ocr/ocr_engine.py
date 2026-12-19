import uuid
from pathlib import Path

import fitz  # PyMuPDF
import pytesseract
from PIL import Image, UnidentifiedImageError

from app.config import (TESSERACT_CMD, DOCUMENT_DIR,
                        ALLOWED_DOC_TYPES, MAX_UPLOAD_MB)

pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


class DocumentError(Exception):
    """Raised when a document is invalid or cannot be read."""


def save_upload(file_bytes: bytes, original_name: str) -> Path:
    """Check the file and save it under a random name (safe)."""
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_DOC_TYPES:
        raise DocumentError(
            f"File type '{ext}' not allowed. Use: {sorted(ALLOWED_DOC_TYPES)}")
    if len(file_bytes) == 0:
        raise DocumentError("The file is empty.")
    if len(file_bytes) > MAX_UPLOAD_MB * 1024 * 1024:
        raise DocumentError(f"File is larger than {MAX_UPLOAD_MB} MB.")

    DOCUMENT_DIR.mkdir(parents=True, exist_ok=True)
    safe_path = DOCUMENT_DIR / f"{uuid.uuid4().hex}{ext}"
    safe_path.write_bytes(file_bytes)
    return safe_path


def _ocr_image(img: Image.Image) -> str:
    try:
        return pytesseract.image_to_string(img.convert("L"))
    except pytesseract.TesseractNotFoundError:
        raise DocumentError(
            "Tesseract not found. Check TESSERACT_CMD in app/config.py")


def extract_text(path):
    """Return (text, method). Works for images and PDFs."""
    path = Path(path)
    if not path.exists():
        raise DocumentError("File not found.")
    ext = path.suffix.lower()
    if ext not in ALLOWED_DOC_TYPES:
        raise DocumentError(f"File type '{ext}' not supported.")

    if ext == ".pdf":
        try:
            pdf = fitz.open(path)
        except Exception:
            raise DocumentError("This PDF cannot be opened (damaged file?).")
        pages, methods = [], set()
        for page in pdf:
            text = page.get_text().strip()
            if len(text) >= 20:          # PDF already has real text
                methods.add("PDF text")
            else:                        # scanned PDF -> use OCR
                pix = page.get_pixmap(dpi=200)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                text = _ocr_image(img)
                methods.add("OCR")
            pages.append(text)
        return "\n".join(pages), " + ".join(sorted(methods)) or "none"

    try:
        img = Image.open(path)
        img.load()
    except (UnidentifiedImageError, OSError):
        raise DocumentError("This image cannot be opened (damaged file?).")
    return _ocr_image(img), "OCR"