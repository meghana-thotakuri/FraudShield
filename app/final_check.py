import json
import re
import sys
from importlib import metadata
from pathlib import Path

from sqlalchemy import inspect

from app.config import BASE_DIR, DATA_DIR, TESSERACT_CMD

counts = {"pass": 0, "fail": 0}


def check(name, ok, hint=""):
    counts["pass" if ok else "fail"] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"   -> {hint}"))


print("Python version")
v = sys.version_info
check(f"Python {v.major}.{v.minor}", (3, 10) <= (v.major, v.minor) <= (3, 12),
      "3.10 to 3.12 is recommended")

print("\nRequired files")
files = {
    "Raw dataset": DATA_DIR / "raw" / "insurance_claims.csv",
    "Processed train.csv": DATA_DIR / "processed" / "train.csv",
    "Processed test.csv": DATA_DIR / "processed" / "test.csv",
    "feature_columns.json": DATA_DIR / "processed" / "feature_columns.json",
    "XGBoost model": BASE_DIR / "app" / "ml" / "saved_model" / "xgb_fraud_model.joblib",
    "Model metrics": BASE_DIR / "app" / "ml" / "saved_model" / "metrics.json",
    "YOLO damage model": BASE_DIR / "app" / "vision" / "weights" / "damage_best.pt",
    "Tesseract program": Path(TESSERACT_CMD),
}
for label, path in files.items():
    check(label, Path(path).exists(), f"missing: {path}")

print("\nModel quality")
metrics_file = files["Model metrics"]
if metrics_file.exists():
    m = json.loads(metrics_file.read_text())
    print("     metrics:", m)
    check("metrics look realistic (not 1.0)", m["accuracy"] < 0.999)

print("\nPackages listed in requirements.txt and installed")
REQUIRED = ["fastapi", "uvicorn", "pandas", "numpy", "scikit-learn", "xgboost",
            "joblib", "pytesseract", "pillow", "pymupdf", "ultralytics", "shap",
            "sqlalchemy", "python-multipart", "httpx"]


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


req_file = BASE_DIR / "requirements.txt"
listed = set()
if req_file.exists():
    for line in req_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            listed.add(norm(re.split(r"[\[<>=!~ ;]", line)[0]))
for pkg in REQUIRED:
    try:
        version = metadata.version(pkg)
        installed = True
    except metadata.PackageNotFoundError:
        version, installed = "", False
    check(f"{pkg} {version}", installed and norm(pkg) in listed,
          "not installed" if not installed else "add it to requirements.txt")

print("\nModules load")
for module in ["app.ml.predict", "app.ml.assess", "app.ocr.analyze",
               "app.vision.analyze", "app.db.crud", "app.main"]:
    try:
        __import__(module)
        check(module, True)
    except Exception as e:
        check(module, False, str(e)[:150])

print("\nDatabase tables")
try:
    from app.db.database import init_db, engine
    init_db()
    tables = set(inspect(engine).get_table_names())
    for t in ["claims", "documents", "image_analyses"]:
        check(f"table '{t}'", t in tables)
except Exception as e:
    check("database", False, str(e)[:150])

print(f"\nResult: {counts['pass']} passed, {counts['fail']} failed")