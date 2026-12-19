import json
from PIL import Image, ImageDraw, ImageFont

from app.config import DATA_DIR
from app.ocr.ocr_engine import save_upload, DocumentError
from app.ocr.analyze import analyze_document

SAMPLE_DIR = DATA_DIR / "samples"
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

# ---- Make a sample repair bill image ----
try:
    font = ImageFont.truetype("arial.ttf", 32)
except OSError:
    font = ImageFont.load_default(size=32)

img = Image.new("RGB", (1000, 600), "white")
draw = ImageDraw.Draw(img)
lines = [
    "ABC AUTO REPAIR WORKS - REPAIR BILL",
    "Customer Name: Ravi Kumar",
    "Policy Number: POL-482913",
    "Repair Amount: 45,000",
    "Claim Amount: 52,000",
]
for i, line in enumerate(lines):
    draw.text((40, 40 + i * 70), line, fill="black", font=font)
bill_path = SAMPLE_DIR / "sample_repair_bill.png"
img.save(bill_path)

# ---- A blank image (to test unreadable documents) ----
blank_path = SAMPLE_DIR / "blank.png"
Image.new("RGB", (600, 300), "white").save(blank_path)

# ---- Claims to compare with ----
good_claim = {"policy_number": "POL-482913", "customer_name": "Ravi Kumar",
              "claim_amount": 52000, "repair_amount": 45000}
bad_claim = {"policy_number": "POL-482913", "customer_name": "Ravi Kumar",
             "claim_amount": 90000, "repair_amount": 45000}

print("=== TEST 1: matching claim (expect Verified) ===")
saved = save_upload(bill_path.read_bytes(), "sample_repair_bill.png")
r = analyze_document(saved, good_claim)
print("Fields found:", r["extracted_fields"])
print("Result:", r["verification"]["overall"])

print("\n=== TEST 2: wrong claim amount (expect Needs review) ===")
r = analyze_document(saved, bad_claim)
print(json.dumps(r["verification"]["details"]["claim_amount"], indent=2))
print("Result:", r["verification"]["overall"])

print("\n=== TEST 3: invalid file type (expect error) ===")
try:
    save_upload(b"hello", "notes.txt")
except DocumentError as e:
    print("Correctly rejected:", e)

print("\n=== TEST 4: blank image (expect unreadable) ===")
r = analyze_document(blank_path, good_claim)
print(r)