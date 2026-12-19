import json
import uuid
from collections import Counter

from PIL import Image, ImageDraw, ImageFont

from app.config import RESULT_DIR
from app.vision.image_utils import check_image_file, ImageError
from app.vision.detector import detect_vehicles, detect_damage


def _draw(path, vehicles, damages, out_path):
    img = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=18)
    except TypeError:
        font = ImageFont.load_default()
    for items, color in ((vehicles, "blue"), (damages or [], "red")):
        for d in items:
            x1, y1, x2, y2 = d["box"]
            draw.rectangle([x1, y1, x2, y2], outline=color, width=3)
            draw.text((x1 + 4, y1 + 4), f'{d["class"]} {d["confidence"]:.2f}',
                      fill=color, font=font)
    img.save(out_path)


def analyze_image(path) -> dict:
    """Check an accident image for a vehicle and for damage."""
    try:
        path = check_image_file(path)
    except ImageError as e:
        return {"success": False, "error": str(e)}

    try:
        vehicles = detect_vehicles(path)
        damages = detect_damage(path)       # None = damage model not installed
    except Exception as e:
        return {"success": False, "error": f"Image analysis failed: {e}"}

    # Plain-English status
    if damages is None:
        damage_status = ("Damage model not installed. Only the vehicle check was done. "
                         "See Stage 5B.")
    elif len(damages) == 0:
        damage_status = ("No damage detected by the model. This does not prove "
                         "the vehicle is undamaged.")
    else:
        damage_status = "Possible damage detected. A human should review the image."

    vehicle_note = ("Vehicle clearly visible." if vehicles else
                    "No full vehicle detected. This may be a close-up of damage, "
                    "which is acceptable.")

    # Save annotated image and results
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex
    annotated_path = RESULT_DIR / f"{name}_annotated.jpg"
    json_path = RESULT_DIR / f"{name}_result.json"
    _draw(path, vehicles, damages, annotated_path)

    result = {
        "success": True,
        "image_path": str(path),
        "vehicle_detected": len(vehicles) > 0,
        "vehicles": vehicles,
        "vehicle_note": vehicle_note,
        "damage_model_available": damages is not None,
        "damages": damages or [],
        "damage_summary": dict(Counter(d["class"] for d in (damages or []))),
        "damage_status": damage_status,
        "annotated_image_path": str(annotated_path),
        "result_json_path": str(json_path),
        "disclaimer": "Detections are AI estimates for review. They are not proof of fraud.",
    }
    json_path.write_text(json.dumps(result, indent=2))
    return result