# FraudShield - AI-Driven Automobile Insurance Fraud Detection and Risk Assessment

FraudShield takes an automobile insurance claim, its documents and accident photos, and gives an
explainable fraud **risk level (Low, Medium or High)**. The score is a risk estimate for human
review. It is **not proof of fraud**.

## What it does
1. A customer fills in a claim form, uploads documents (optional) and accident photos.
2. **Tesseract OCR** reads the documents and compares them with the claim.
3. **YOLO** checks the photos for the vehicle and for damage.
4. **XGBoost** calculates the fraud probability from the claim details.
5. **SHAP** explains which details raised or lowered the score. A plain-English summary shows
   the amounts, repair bill, deductible and fact checks.
6. Everything is saved in a **SQLite** database.
7. Investigators review claims on a dashboard, with High risk claims first.

## Technologies
| Part | Technology |
|---|---|
| Backend API | Python, FastAPI, Pydantic |
| Fraud model | XGBoost, scikit-learn, pandas, NumPy |
| Explanation | SHAP |
| Document reading | Tesseract OCR, PyMuPDF, Pillow |
| Damage detection | YOLO (Ultralytics) |
| Database | SQLite with SQLAlchemy (MySQL possible through `DATABASE_URL`) |
| Frontend | HTML, CSS, JavaScript |

## Requirements
- Windows, Python 3.10 to 3.12
- Tesseract OCR (64-bit installer from UB Mannheim). Default path:
  `C:\Program Files\Tesseract-OCR\tesseract.exe`. If you installed it elsewhere, change
  `TESSERACT_CMD` in `app/config.py`.
- Internet on the first run (YOLO downloads `yolov8m.pt` once, unless the file is already in the project folder)

## Setup (first time only)
Open a terminal in the project folder:
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Run
```
venv\Scripts\activate
uvicorn app.main:app
```
Wait for `Application startup complete`, then open:
- Website: http://127.0.0.1:8000/app/
- Investigator dashboard: http://127.0.0.1:8000/app/dashboard.html
- API documentation: http://127.0.0.1:8000/docs

If port 8000 is busy, add `--port 8001` and use that number in the addresses.

## Data and models (already included in this project)

## Data and models

- **Claims dataset (not included):** Download the public Auto Insurance Claims Data (`insurance_claims.csv`) from Kaggle and save it as `data/raw/insurance_claims.csv`.
- Trained fraud model: `app/ml/saved_model/xgb_fraud_model.joblib` (test results in `metrics.json`)
- Damage model: `app/vision/weights/damage_best.pt` (trained on a public car-damage image dataset from Roboflow)
- Sample files for testing: `data/samples/`
- `yolov8m.pt` downloads automatically on the first image analysis.


## Tests
```
python -m app.run_all_tests
```
Runs every test and writes `TEST_REPORT.md`. Full outputs are saved in `test_logs/`.

## Folder structure
```
FraudShield/
  app/
    main.py, config.py
    api/      health, claims, predict, schemas
    ml/       preprocess, train_model, predict, explain, risk, assess, narrative, saved_model/
    ocr/      Tesseract reading, field extraction, verification
    vision/   YOLO detection and analysis, weights/
    db/       database, models, crud
  frontend/   index.html, result.html, dashboard.html, css/, js/
  data/       raw/, processed/, samples/
  uploads/    documents/, images/, results/
  fraudshield.db, requirements.txt, TEST_REPORT.md
```

## Limitations
- The claims dataset is small (about 1,000 claims), so results are a demonstration, not production accuracy.
- OCR works best on clear, printed documents. Unreadable fields are reported as missing.
- The damage model detects only the damage types in its training data and misses some damage.
- OCR and YOLO findings are review flags. They do not change the XGBoost score.
- There is no login. The investigator view is not protected.
- The document type chosen on the form (policy, repair bill and so on) is only a label.
- There is no "delete claim" feature.