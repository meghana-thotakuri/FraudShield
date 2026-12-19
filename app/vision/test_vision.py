import json

from PIL import Image

from app.config import DATA_DIR
from app.vision.image_utils import save_image, ImageError
from app.vision.analyze import analyze_image

SAMPLE_DIR = DATA_DIR / "samples"
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

print("=== TEST 1: wrong file type (expect rejected) ===")
try:
    save_image(b"hello", "notes.txt")
except ImageError as e:
    print("Correctly rejected:", e)

print("\n=== TEST 2: fake image named .jpg (expect rejected) ===")
try:
    save_image(b"this is not an image", "fake.jpg")
except ImageError as e:
    print("Correctly rejected:", e)

print("\n=== TEST 3: blank image, no car (expect vehicle_detected False) ===")
blank = SAMPLE_DIR / "blank_photo.jpg"
Image.new("RGB", (640, 480), "white").save(blank)
r = analyze_image(blank)
print("Vehicle detected:", r["vehicle_detected"])
print("Vehicle note    :", r["vehicle_note"])
print("Damage status   :", r["damage_status"])

print("\n=== TEST 4: real car photo ===")
car = SAMPLE_DIR / "car.jpg"
if not car.exists():
    print("SKIPPED: put a car photo at data/samples/car.jpg and run again.")
else:
    saved = save_image(car.read_bytes(), "car.jpg")
    r = analyze_image(saved)
    if not r["success"]:
        print("ERROR:", r["error"])
    else:
        print("Vehicle detected:", r["vehicle_detected"], r["vehicles"])
        print("Vehicle note    :", r["vehicle_note"])
        print("Damage status   :", r["damage_status"])
        print("Damages found   :", r["damages"])
        print("Annotated image :", r["annotated_image_path"])