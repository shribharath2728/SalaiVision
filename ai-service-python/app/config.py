from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = Path(os.getenv("OUTPUTS_DIR", BASE_DIR / "outputs"))
WEIGHTS_PATH = Path(os.getenv("YOLO_WEIGHTS_PATH", BASE_DIR / "best.pt"))
_FALLBACK_ENV = os.getenv("YOLO_FALLBACK_WEIGHTS")
FALLBACK_WEIGHTS = (
    _FALLBACK_ENV if _FALLBACK_ENV else str(BASE_DIR / "yolov8n.pt")
)
TARGET_FPS = float(os.getenv("TARGET_FPS", "2.0"))
WIDTH_DROP_THRESHOLD_PCT = float(os.getenv("WIDTH_DROP_THRESHOLD_PCT", "15.0"))
ACCEL_Z_SPIKE_THRESHOLD = float(os.getenv("ACCEL_Z_SPIKE_THRESHOLD", "12.5"))

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
