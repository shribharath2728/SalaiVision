import math
from typing import Dict, List, Optional

# Real-world 1x main camera horizontal FOV (degrees) for common survey smartphones.
# Using horizontal FOV lets us compute the exact pixel focal length for ANY video
# resolution: fx = (frame_width / 2) / tan(hfov_deg / 2).
PHONE_CAMERA_PRESETS: List[Dict] = [
    {
        "id": "generic_smartphone",
        "label": "Generic Smartphone (Default)",
        "hfov_deg": 69.0,
        "eq_focal_mm": 26,
    },
    {
        "id": "iphone_16_15_pro",
        "label": "Apple iPhone 16 / 15 Pro",
        "hfov_deg": 73.7,
        "eq_focal_mm": 24,
    },
    {
        "id": "iphone_15_14_13",
        "label": "Apple iPhone 15 / 14 / 13",
        "hfov_deg": 69.4,
        "eq_focal_mm": 26,
    },
    {
        "id": "samsung_s24_s23_s22",
        "label": "Samsung Galaxy S24 / S23 / S22",
        "hfov_deg": 74.0,
        "eq_focal_mm": 23,
    },
    {
        "id": "samsung_a55_a54_a34",
        "label": "Samsung Galaxy A55 / A54 / A34",
        "hfov_deg": 71.0,
        "eq_focal_mm": 25,
    },
    {
        "id": "google_pixel_8_7_6",
        "label": "Google Pixel 8 / 7 / 6",
        "hfov_deg": 72.0,
        "eq_focal_mm": 24,
    },
    {
        "id": "oneplus_12_11_nord",
        "label": "OnePlus 12 / 11 / Nord Series",
        "hfov_deg": 73.0,
        "eq_focal_mm": 24,
    },
    {
        "id": "redmi_note_poco",
        "label": "Xiaomi Redmi Note 13 / 12 / Poco",
        "hfov_deg": 73.0,
        "eq_focal_mm": 24,
    },
    {
        "id": "vivo_v30_v29_y",
        "label": "Vivo V30 / V29 / Y-Series",
        "hfov_deg": 71.0,
        "eq_focal_mm": 25,
    },
    {
        "id": "realme_oppo",
        "label": "Realme / Oppo Series",
        "hfov_deg": 71.0,
        "eq_focal_mm": 25,
    },
    {
        "id": "action_cam_linear",
        "label": "GoPro / Action Cam (Linear)",
        "hfov_deg": 86.0,
        "eq_focal_mm": 19,
    },
]

MOUNT_POSITION_PRESETS: List[Dict] = [
    {
        "id": "two_wheeler_handlebar",
        "label": "Two-Wheeler Handlebar",
        "mount_height_m": 1.15,
        "pitch_deg": 6.5,
    },
    {
        "id": "car_dashboard",
        "label": "Car / Auto Dashboard",
        "mount_height_m": 1.25,
        "pitch_deg": 5.5,
    },
    {
        "id": "helmet_chest",
        "label": "Helmet / Chest Mount",
        "mount_height_m": 1.45,
        "pitch_deg": 7.5,
    },
    {
        "id": "handheld_walking",
        "label": "Handheld Walking",
        "mount_height_m": 1.40,
        "pitch_deg": 10.0,
    },
]

_PHONE_MAP: Dict[str, Dict] = {p["id"]: p for p in PHONE_CAMERA_PRESETS}
_MOUNT_MAP: Dict[str, Dict] = {m["id"]: m for m in MOUNT_POSITION_PRESETS}


def get_phone_preset(phone_model: Optional[str]) -> Optional[Dict]:
    if not phone_model:
        return None
    return _PHONE_MAP.get(phone_model.strip().lower())


def get_mount_preset(mount_position: Optional[str]) -> Optional[Dict]:
    if not mount_position:
        return None
    return _MOUNT_MAP.get(mount_position.strip().lower())


def focal_length_px_for_frame(
    frame_width: int,
    hfov_deg: float,
) -> float:
    """Compute horizontal focal length in pixels for a given video width and hFOV."""
    clamped_fov = max(35.0, min(110.0, float(hfov_deg)))
    return float((frame_width * 0.5) / math.tan(math.radians(clamped_fov * 0.5)))


def resolve_focal_length_px(
    frame_width: int,
    phone_model: Optional[str],
    fallback_focal_length_px: float,
) -> float:
    """Resolve accurate pixel focal length from phone model preset or safe fallback."""
    preset = get_phone_preset(phone_model)
    if preset is not None:
        return focal_length_px_for_frame(frame_width, preset["hfov_deg"])

    # Guard against grossly unrealistic manual focal lengths (e.g. 200px on 1280px wide)
    min_reasonable = frame_width * 0.45  # ~96 deg hFOV
    max_reasonable = frame_width * 2.20  # ~25 deg hFOV
    if min_reasonable <= fallback_focal_length_px <= max_reasonable:
        return float(fallback_focal_length_px)

    # Default to generic smartphone ~69 deg hFOV scaled to actual frame width
    return focal_length_px_for_frame(frame_width, 69.0)
