import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from app.config import IMAGE_DIR, ALLOWED_IMAGE_TYPES, MAX_IMAGE_MB


class ImageError(Exception):
    """Raised when an image is invalid or cannot be read."""


def check_image_file(path) -> Path:
    """Make sure the file exists, has an allowed type and is a real image."""
    path = Path(path)
    if not path.exists():
        raise ImageError("File not found.")
    if path.suffix.lower() not in ALLOWED_IMAGE_TYPES:
        raise ImageError(
            f"File type '{path.suffix}' not allowed. Use: {sorted(ALLOWED_IMAGE_TYPES)}")
    try:
        with Image.open(path) as img:
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ImageError("This is not a valid image (damaged or fake file).")
    return path


def save_image(file_bytes: bytes, original_name: str) -> Path:
    """Check an uploaded image and save it under a random name."""
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_IMAGE_TYPES:
        raise ImageError(
            f"File type '{ext}' not allowed. Use: {sorted(ALLOWED_IMAGE_TYPES)}")
    if len(file_bytes) == 0:
        raise ImageError("The file is empty.")
    if len(file_bytes) > MAX_IMAGE_MB * 1024 * 1024:
        raise ImageError(f"Image is larger than {MAX_IMAGE_MB} MB.")

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    safe_path = IMAGE_DIR / f"{uuid.uuid4().hex}{ext}"
    safe_path.write_bytes(file_bytes)
    try:
        check_image_file(safe_path)       # confirm it is a real image
    except ImageError:
        safe_path.unlink(missing_ok=True)  # delete fake files
        raise
    return safe_path