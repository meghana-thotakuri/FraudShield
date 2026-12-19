import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
DOCUMENT_DIR = UPLOAD_DIR / "documents"

APP_NAME = "FraudShield - Insurance Fraud Detection"
APP_VERSION = "0.1.0"

# OCR settings
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
ALLOWED_DOC_TYPES = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".bmp"}
MAX_UPLOAD_MB = 10

# Image analysis settings
IMAGE_DIR = UPLOAD_DIR / "images"
RESULT_DIR = UPLOAD_DIR / "results"
ALLOWED_IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MAX_IMAGE_MB = 10

VISION_DIR = BASE_DIR / "app" / "vision"
VEHICLE_MODEL = "yolov8m.pt"
VEHICLE_CONF = 0.10                       # downloads automatically
DAMAGE_MODEL_PATH = VISION_DIR / "weights" / "damage_best.pt"   # added in Stage 5B
DAMAGE_CONF = 0.25                              # minimum confidence to show a detection

# Risk thresholds (based on fraud probability, 0 to 1)
RISK_MEDIUM_MIN = 0.15
RISK_HIGH_MIN = 0.75

# Database. SQLite by default. For MySQL later, set the DATABASE_URL environment
# variable (never write passwords inside the code).
DATABASE_URL = os.getenv(
    "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'fraudshield.db').as_posix()}")