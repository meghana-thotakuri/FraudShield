from functools import lru_cache

from ultralytics import YOLO

from app.config import VEHICLE_MODEL, VEHICLE_CONF, DAMAGE_MODEL_PATH, DAMAGE_CONF

VEHICLE_CLASSES = {"car", "motorcycle", "bus", "truck"}


@lru_cache(maxsize=1)
def get_vehicle_model():
    return YOLO(VEHICLE_MODEL)       # downloads yolov8m.pt the first time


@lru_cache(maxsize=1)
def get_damage_model():
    if not DAMAGE_MODEL_PATH.exists():
        return None                  # damage model not installed yet
    return YOLO(str(DAMAGE_MODEL_PATH))


def _to_list(result):
    names = result.names
    items = []
    for box in result.boxes:
        items.append({
            "class": names[int(box.cls[0])],
            "confidence": round(float(box.conf[0]), 3),
            "box": [round(float(v), 1) for v in box.xyxy[0].tolist()],
        })
    return items


def detect_vehicles(image_path):
    """Find cars, trucks, buses and motorcycles using the standard YOLO model."""
    result = get_vehicle_model().predict(
        str(image_path), conf=VEHICLE_CONF, imgsz=960, verbose=False)[0]
    return [d for d in _to_list(result) if d["class"] in VEHICLE_CLASSES]


def detect_damage(image_path):
    """Find damage using the damage model. Returns None if the model is missing."""
    model = get_damage_model()
    if model is None:
        return None
    result = model.predict(str(image_path), conf=DAMAGE_CONF, verbose=False)[0]
    return _to_list(result)