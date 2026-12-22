import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.config import ACCEL_Z_SPIKE_THRESHOLD, FALLBACK_WEIGHTS, WEIGHTS_PATH

logger = logging.getLogger(__name__)

DEFECT_CLASSES = {"pothole", "crack", "edge_failure", "waterlogging"}
ASSET_CLASSES = {"streetlight", "culvert", "drain", "signboard", "bus_stop"}

# Normalize third-party road-damage dataset class names (e.g., RSDD / RDD2022)
# into canonical KKH-18 defect labels.
CUSTOM_CLASS_MAP: Dict[str, Tuple[str, str]] = {
    "pothole": ("defect", "pothole"),
    "crack": ("defect", "crack"),
    "lateral crack": ("defect", "crack"),
    "longitudinal crack": ("defect", "crack"),
    "center crack": ("defect", "crack"),
    "wheel path crack": ("defect", "crack"),
    "alligator": ("defect", "crack"),
    "alligator crack": ("defect", "crack"),
    "edge_failure": ("defect", "edge_failure"),
    "surface wear": ("defect", "edge_failure"),
    "unknown damage": ("defect", "edge_failure"),
    "waterlogging": ("defect", "waterlogging"),
    # Canonical asset names
    "streetlight": ("asset", "streetlight"),
    "culvert": ("asset", "culvert"),
    "drain": ("asset", "drain"),
    "signboard": ("asset", "signboard"),
    "bus_stop": ("asset", "bus_stop"),
}

# Mapping from generic COCO classes (when yolov8n.pt is active)
# to approximate roadside assets.
COCO_ASSET_MAP: Dict[str, str] = {
    "traffic light": "streetlight",
    "stop sign": "signboard",
    "bench": "bus_stop",
}

# Dynamic road-user classes from COCO used to suppress false-positive heuristic
# detections on vehicles (e.g. orange trucks flagged as signboard/culvert).
COCO_EXCLUDE_CLASSES = {
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "bus",
    "truck",
    "auto rickshaw",
}


def _is_corrupted_label(raw_label: str) -> bool:
    """Identify garbage labels leaked from README/metadata into YOLO data.yaml."""
    s = raw_label.strip().lower()
    if not s:
        return True
    if s in {"0", "d0w0"}:
        return True
    if set(s) <= {"-", "_", "=", ".", " "}:
        return True
    if "roboflow" in s or "rsdd" in s or "end-to-end computer vision" in s:
        return True
    return False


class RoadDetector:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.model = None
        self.coco_model = None
        self.model_name = "opencv-heuristic-fallback"
        self.has_road_defect_classes = False
        self.has_asset_classes = False
        self.use_hybrid_inspector = True
        self.corrupted_labels: List[str] = []
        self.mapped_defect_classes: List[str] = []
        self.warnings: List[str] = []
        self._load_model()

    def model_info(self) -> Dict[str, Any]:
        return {
            "model_used": self.model_name,
            "has_road_defect_classes": self.has_road_defect_classes,
            "has_asset_classes": self.has_asset_classes,
            "hybrid_inspector_active": self.use_hybrid_inspector,
            "mapped_defect_classes": self.mapped_defect_classes,
            "corrupted_labels": self.corrupted_labels,
            "warnings": self.warnings,
        }

    def _load_model(self) -> None:
        try:
            from ultralytics import YOLO

            if WEIGHTS_PATH.exists():
                candidate = YOLO(str(WEIGHTS_PATH))
                raw_names = [str(v).strip() for v in (candidate.names or {}).values()]
                lower_names = [n.lower() for n in raw_names]

                corrupted = [n for n in raw_names if _is_corrupted_label(n)]
                mapped_defects = sorted(
                    {CUSTOM_CLASS_MAP[n][1] for n in lower_names if n in CUSTOM_CLASS_MAP and CUSTOM_CLASS_MAP[n][0] == "defect"}
                )
                mapped_assets = sorted(
                    {CUSTOM_CLASS_MAP[n][1] for n in lower_names if n in CUSTOM_CLASS_MAP and CUSTOM_CLASS_MAP[n][0] == "asset"}
                )

                self.corrupted_labels = corrupted
                self.mapped_defect_classes = mapped_defects

                fallback_name = Path(FALLBACK_WEIGHTS).name
                if corrupted:
                    msg = (
                        f"{WEIGHTS_PATH.name} contains {len(corrupted)} corrupted/non-class label(s) "
                        f"({corrupted[:5]}). Running in hybrid mode with {fallback_name} + OpenCV Road Inspector."
                    )
                    self.warnings.append(msg)
                    logger.warning(msg)

                if mapped_defects:
                    self.model = candidate
                    self.has_road_defect_classes = True
                    self.has_asset_classes = bool(mapped_assets)
                    # Only disable OpenCV/COCO helpers if the custom model has clean defects AND assets.
                    self.use_hybrid_inspector = (not self.has_asset_classes) or bool(corrupted)

                    if self.use_hybrid_inspector:
                        try:
                            self.coco_model = YOLO(FALLBACK_WEIGHTS)
                        except Exception as coco_exc:
                            logger.warning("Could not load %s for hybrid exclusion: %s", fallback_name, coco_exc)
                            self.coco_model = None
                        self.model_name = (
                            f"Hybrid: {WEIGHTS_PATH.name} + {fallback_name} + OpenCV"
                            if self.coco_model is not None
                            else f"Hybrid: {WEIGHTS_PATH.name} + OpenCV"
                        )
                    else:
                        self.model_name = f"YOLOv8-custom ({WEIGHTS_PATH.name})"

                    logger.info(
                        "Loaded %s (defects=%s, assets=%s, hybrid=%s)",
                        WEIGHTS_PATH.name,
                        mapped_defects,
                        mapped_assets,
                        self.use_hybrid_inspector,
                    )
                    return

                logger.warning(
                    "Ignoring %s for defect detection because its classes %s do not include road defects %s. "
                    "Falling back to %s + OpenCV Road Inspector.",
                    WEIGHTS_PATH.name,
                    sorted(set(lower_names)),
                    sorted(DEFECT_CLASSES),
                    fallback_name,
                )
                self.warnings.append(
                    f"{WEIGHTS_PATH.name} lacks road-defect classes; fell back to {fallback_name} + OpenCV."
                )

            fallback_name = Path(FALLBACK_WEIGHTS).name
            self.coco_model = YOLO(FALLBACK_WEIGHTS)
            self.model = None
            self.model_name = f"YOLOv8n ({fallback_name}) + OpenCV"
            self.has_road_defect_classes = False
            self.has_asset_classes = False
            self.use_hybrid_inspector = True
            logger.info("Loaded %s with OpenCV Road Inspector", fallback_name)
        except Exception as exc:
            logger.warning("Ultralytics YOLO unavailable, using OpenCV fallback: %s", exc)
            self.model = None
            self.coco_model = None
            self.has_road_defect_classes = False
            self.has_asset_classes = False
            self.use_hybrid_inspector = True
            self.model_name = "OpenCV Road Defect & Asset Inspector"
            self.warnings.append(f"YOLO unavailable: {exc}")

    def detect_frame(
        self, frame: np.ndarray, accel_z: float, frame_index: int
    ) -> List[Dict]:
        detections: List[Dict] = []
        excluded_boxes: List[List[int]] = []

        # Run COCO model first (if active) to get vehicle/person exclusion boxes and COCO assets
        if self.coco_model is not None:
            coco_dets, excluded_boxes = self._run_yolo(self.coco_model, frame, accel_z, allow_custom_map=False)
            detections.extend(coco_dets)

        # Run custom road-defect YOLO model (if active)
        if self.model is not None:
            custom_dets, custom_excl = self._run_yolo(self.model, frame, accel_z, allow_custom_map=True)
            # Filter out custom detections that land directly on dynamic vehicles/people
            for det in custom_dets:
                if not self._inside_excluded(det["bbox"], excluded_boxes, min_ratio=0.40):
                    detections.append(det)
            if not excluded_boxes and custom_excl:
                excluded_boxes = custom_excl

        # Run visual road defect & asset inspector whenever custom model lacks clean full coverage
        if self.use_hybrid_inspector:
            detections.extend(self._inspect_road_defects(frame, accel_z, excluded_boxes))
            detections.extend(self._inspect_roadside_assets(frame, frame_index, excluded_boxes))

        return self._nms_deduplicate(detections)

    def _run_yolo(
        self,
        model: Any,
        frame: np.ndarray,
        accel_z: float,
        allow_custom_map: bool = True,
    ) -> Tuple[List[Dict], List[List[int]]]:
        found: List[Dict] = []
        excluded_boxes: List[List[int]] = []
        try:
            with self._lock:
                results = model.predict(source=frame, conf=0.25, verbose=False)
            for res in results:
                names = res.names or {}
                for box in res.boxes:
                    cls_id = int(box.cls[0].item())
                    raw_name = str(names.get(cls_id, "")).strip().lower()
                    conf = float(box.conf[0].item())
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]

                    if _is_corrupted_label(raw_name):
                        continue

                    if raw_name in COCO_EXCLUDE_CLASSES and conf >= 0.30:
                        excluded_boxes.append([x1, y1, x2, y2])

                    label: Optional[str] = None
                    category: Optional[str] = None
                    if allow_custom_map and raw_name in CUSTOM_CLASS_MAP:
                        category, label = CUSTOM_CLASS_MAP[raw_name]
                    elif raw_name in DEFECT_CLASSES:
                        label, category = raw_name, "defect"
                    elif raw_name in ASSET_CLASSES:
                        label, category = raw_name, "asset"
                    elif raw_name in COCO_ASSET_MAP:
                        label, category = COCO_ASSET_MAP[raw_name], "asset"

                    if label and category:
                        imu_verified = False
                        if label == "pothole" and accel_z >= ACCEL_Z_SPIKE_THRESHOLD:
                            conf = min(0.99, conf + 0.18)
                            imu_verified = True
                        found.append(
                            {
                                "category": category,
                                "label": label,
                                "confidence": round(conf, 3),
                                "bbox": [x1, y1, x2, y2],
                                "imu_verified": imu_verified,
                                "severity": self._severity_for(label, conf, imu_verified),
                            }
                        )
        except Exception as exc:
            logger.debug("YOLO inference skipped for frame: %s", exc)
        return found, excluded_boxes

    @classmethod
    def _inside_excluded(cls, bbox: List[int], excluded_boxes: List[List[int]], min_ratio: float = 0.45) -> bool:
        if not excluded_boxes:
            return False
        bx1, by1, bx2, by2 = bbox
        area_b = max(1, (bx2 - bx1) * (by2 - by1))
        for ex in excluded_boxes:
            ex1, ey1, ex2, ey2 = ex
            ix1, iy1 = max(bx1, ex1), max(by1, ey1)
            ix2, iy2 = min(bx2, ex2), min(by2, ey2)
            inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
            if inter / float(area_b) >= min_ratio:
                return True
        return False

    def _inspect_road_defects(
        self, frame: np.ndarray, accel_z: float, excluded_boxes: List[List[int]]
    ) -> List[Dict]:
        """Computer-vision detection of potholes, waterlogging, cracks, and edge failure."""
        h, w = frame.shape[:2]
        road_top = int(h * 0.50)
        road_bot = int(h * 0.94)  # avoid handlebar / dashboard at bottom edge
        road_roi = frame[road_top:road_bot, :]
        rh, rw = road_roi.shape[:2]

        gray = cv2.cvtColor(road_roi, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(road_roi, cv2.COLOR_BGR2HSV)
        s_ch = hsv[:, :, 1]
        v_ch = hsv[:, :, 2]

        # Build trapezoid corridor mask covering the road plane (excluding outer buildings/trees)
        corridor = np.zeros((rh, rw), dtype=np.uint8)
        poly = np.array(
            [
                [int(rw * 0.24), 0],
                [int(rw * 0.76), 0],
                [int(rw * 0.92), rh - 1],
                [int(rw * 0.08), rh - 1],
            ],
            dtype=np.int32,
        )
        cv2.fillPoly(corridor, [poly], 255)

        # Estimate typical asphalt brightness from the central strip of the road
        center_strip = gray[int(rh * 0.15) : int(rh * 0.85), int(rw * 0.30) : int(rw * 0.70)]
        med_gray = float(np.median(center_strip)) if center_strip.size else 110.0

        found: List[Dict] = []

        # Local texture map (smooth patches = standing water / puddle)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        lap = np.abs(cv2.Laplacian(blur, cv2.CV_32F, ksize=3))
        local_tex = cv2.blur(lap, (13, 13))

        # --- 1. Water-filled potholes / standing water (waterlogging) ---
        # Real road puddles reflect bright/pale sky (high V, low S, very smooth interior)
        # OR hold murky greenish/brownish water (moderate S, very smooth interior).
        sky_puddle = (
            (v_ch >= max(165, int(med_gray + 38)))
            & (s_ch <= 48)
            & (local_tex < 5.5)
        )
        murky_puddle = (
            (hsv[:, :, 0] >= 12)
            & (hsv[:, :, 0] <= 98)
            & (s_ch >= 28)
            & (s_ch <= 135)
            & (v_ch >= 80)
            & (v_ch <= 215)
            & (local_tex < 3.6)
        )
        water_mask = ((sky_puddle | murky_puddle).astype(np.uint8) * 255)
        water_mask = cv2.bitwise_and(water_mask, corridor)
        water_mask = cv2.morphologyEx(
            water_mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        )
        water_mask = cv2.morphologyEx(
            water_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
        )

        # Require a rough/dark rim around a candidate puddle so white lane markings aren't flagged
        w_contours, _ = cv2.findContours(
            water_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        water_candidates = []
        min_puddle_area = max(450, int(w * h * 0.0009))
        max_puddle_area = int(w * h * 0.085)
        for cnt in w_contours:
            area = cv2.contourArea(cnt)
            if not (min_puddle_area <= area <= max_puddle_area):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            full_bbox = [x, y + road_top, x + bw, y + bh + road_top]
            if self._inside_excluded(full_bbox, excluded_boxes, min_ratio=0.35):
                continue
            aspect = bw / max(bh, 1)
            # Lane markings are thin/elongated; puddles are wider ovals
            if not (0.55 <= aspect <= 4.5):
                continue
            # Check rim darkness/roughness vs interior
            pad = 10
            rx1, ry1 = max(0, x - pad), max(0, y - pad)
            rx2, ry2 = min(rw, x + bw + pad), min(rh, y + bh + pad)
            ring = np.zeros((ry2 - ry1, rx2 - rx1), dtype=np.uint8)
            cv2.drawContours(
                ring,
                [cnt - np.array([[[rx1, ry1]]])],
                -1,
                255,
                thickness=-1,
            )
            dil = cv2.dilate(ring, np.ones((11, 11), np.uint8))
            rim = cv2.subtract(dil, ring)
            rim_gray = gray[ry1:ry2, rx1:rx2][rim > 0]
            rim_tex = local_tex[ry1:ry2, rx1:rx2][rim > 0]
            if rim_gray.size == 0:
                continue
            # Puddles sit in depressions -> rim is darker OR noticeably rougher than water interior
            int_gray = float(np.median(gray[ry1:ry2, rx1:rx2][ring > 0]))
            rim_med = float(np.median(rim_gray))
            rim_rough = float(np.median(rim_tex))
            if (int_gray - rim_med > 12.0) or (rim_rough > 6.5):
                water_candidates.append((area, x, y, bw, bh, int_gray - rim_med))

        water_candidates.sort(key=lambda t: t[0], reverse=True)
        for area, x, y, bw, bh, contrast in water_candidates[:2]:
            conf = round(min(0.92, 0.58 + area / 18000.0 + max(0.0, contrast) / 180.0), 3)
            # Large deep puddles with sky reflection are water-filled potholes / waterlogging
            label = "waterlogging" if area > w * h * 0.008 else "pothole"
            imu_verified = (label == "pothole") and (accel_z >= ACCEL_Z_SPIKE_THRESHOLD)
            if imu_verified:
                conf = min(0.98, round(conf + 0.12, 3))
            found.append(
                {
                    "category": "defect",
                    "label": label,
                    "confidence": conf,
                    "bbox": [x, y + road_top, x + bw, y + bh + road_top],
                    "imu_verified": imu_verified,
                    "severity": "high" if area > w * h * 0.004 or imu_verified else "medium",
                }
            )

        # --- 2. Dry / dark potholes via local contrast against surrounding asphalt ---
        dark_thresh = max(35, int(med_gray * 0.62))
        local_bg = cv2.GaussianBlur(gray, (51, 51), 0)
        dark_diff = local_bg.astype(np.int16) - gray.astype(np.int16)
        # Exclude green grass/vegetation shadows on road shoulders
        not_grass = ~((hsv[:, :, 0] >= 28) & (hsv[:, :, 0] <= 92) & (s_ch >= 38))
        pothole_mask = (
            ((gray < dark_thresh) | (dark_diff > 28))
            & (s_ch <= 95)
            & (local_tex > 3.5)
            & not_grass
        ).astype(np.uint8) * 255
        # Suppress upper edge band near horizon where curbs/bushes cast shadows
        pothole_mask[: int(rh * 0.14), :] = 0
        pothole_mask = cv2.bitwise_and(pothole_mask, corridor)
        pothole_mask = cv2.morphologyEx(
            pothole_mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        )
        pothole_mask = cv2.morphologyEx(
            pothole_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        )

        p_contours, _ = cv2.findContours(
            pothole_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        min_ph_area = max(320, int(w * h * 0.0005))
        max_ph_area = int(w * h * 0.045)
        pothole_candidates = []
        for cnt in p_contours:
            area = cv2.contourArea(cnt)
            if not (min_ph_area <= area <= max_ph_area):
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            full_bbox = [x, y + road_top, x + bw, y + bh + road_top]
            if self._inside_excluded(full_bbox, excluded_boxes, min_ratio=0.30):
                continue
            aspect = bw / max(bh, 1)
            # Potholes in perspective are wider than tall
            if not (0.65 <= aspect <= 5.0):
                continue
            # Keep inside central drivable lane area (avoid dark vehicle tires on outer edges)
            cx = x + bw * 0.5
            if not (rw * 0.22 <= cx <= rw * 0.78):
                continue
            # Exclude tall vertical shadows/tires near the horizon line
            if y < int(rh * 0.16) and bh > rh * 0.20:
                continue
            pothole_candidates.append((area, x, y, bw, bh))

        pothole_candidates.sort(key=lambda t: t[0], reverse=True)
        for area, x, y, bw, bh in pothole_candidates[:2]:
            conf = min(0.88, 0.55 + area / 12000.0)
            imu_verified = accel_z >= ACCEL_Z_SPIKE_THRESHOLD
            if imu_verified:
                conf = min(0.98, conf + 0.14)
            found.append(
                {
                    "category": "defect",
                    "label": "pothole",
                    "confidence": round(conf, 3),
                    "bbox": [x, y + road_top, x + bw, y + bh + road_top],
                    "imu_verified": imu_verified,
                    "severity": self._severity_for("pothole", conf, imu_verified),
                }
            )

        # --- 3. Surface cracks (high edge density inside asphalt center) ---
        if not found:
            edges = cv2.Canny(blur, 75, 190)
            mid_roi = edges[:, int(rw * 0.28) : int(rw * 0.72)]
            edge_density = float(np.count_nonzero(mid_roi)) / max(mid_roi.size, 1)
            if edge_density > 0.075:
                cx1, cx2 = int(rw * 0.34), int(rw * 0.66)
                cy1, cy2 = road_top + int(rh * 0.30), road_top + int(rh * 0.72)
                conf = round(min(0.86, 0.52 + edge_density * 2.0), 3)
                found.append(
                    {
                        "category": "defect",
                        "label": "crack",
                        "confidence": conf,
                        "bbox": [cx1, cy1, cx2, cy2],
                        "imu_verified": False,
                        "severity": "medium",
                    }
                )

        # --- 4. Severe vertical shock without visual dark blob -> edge_failure ---
        if accel_z >= ACCEL_Z_SPIKE_THRESHOLD + 2.0 and not any(
            d["label"] == "pothole" for d in found
        ):
            found.append(
                {
                    "category": "defect",
                    "label": "edge_failure",
                    "confidence": 0.72,
                    "bbox": [int(w * 0.16), int(h * 0.68), int(w * 0.34), int(h * 0.88)],
                    "imu_verified": True,
                    "severity": "high",
                }
            )

        return found

    def _inspect_roadside_assets(
        self, frame: np.ndarray, frame_index: int, excluded_boxes: List[List[int]]
    ) -> List[Dict]:
        """Detect roadside signboards (blue/green/red/yellow), culverts, and streetlights."""
        h, w = frame.shape[:2]
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        found: List[Dict] = []

        # --- 1. Signboards (Indian blue info, green direction, red/yellow warning) ---
        # Restrict vertical band to above the road shoulder/ground to avoid dirt/grass false positives.
        upper_h = int(h * 0.44)
        hsv_top = hsv[:upper_h, :]

        blue_sign = cv2.inRange(hsv_top, (98, 110, 55), (132, 255, 255))
        # Teal-green Indian highway direction boards (shaded boards can drop to V~40; H>=72 rejects yellow-green foliage)
        green_sign = cv2.inRange(hsv_top, (72, 90, 38), (98, 255, 220))
        # Vivid traffic yellow/amber only (S>=168 rejects tan/brown soil & dry grass around S~118,
        # while H>=15 and V>=95 still captures shaded yellow CAUTION signboards).
        yellow_sign = cv2.inRange(hsv_top, (15, 168, 95), (34, 255, 255))
        red_sign = cv2.bitwise_or(
            cv2.inRange(hsv_top, (0, 135, 95), (9, 255, 255)),
            cv2.inRange(hsv_top, (169, 135, 95), (180, 255, 255)),
        )

        sign_masks = [
            ("blue", blue_sign),
            ("green", green_sign),
            ("yellow", yellow_sign),
            ("red", red_sign),
        ]
        min_sign_area = max(450, int(w * h * 0.0009))
        max_sign_area = int(w * h * 0.065)
        sign_hits = []
        close_kernel = np.ones((9, 9), np.uint8)
        open_kernel = np.ones((3, 3), np.uint8)
        gray_full = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        for color, mask in sign_masks:
            # Larger close kernel bridges white lettering inside highway signboards
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, close_kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, open_kernel)
            s_contours, _ = cv2.findContours(
                mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            for cnt in s_contours:
                # Use filled bounding shape area so white text holes don't drop rect_fill
                x, y, bw, bh = cv2.boundingRect(cnt)
                box_area = float(bw * bh)
                raw_area = cv2.contourArea(cnt)
                if not (min_sign_area <= raw_area <= max_sign_area):
                    continue
                if box_area > max_sign_area * 1.4:
                    continue
                full_bbox = [x, y, x + bw, y + bh]
                # Skip vehicle bodies (e.g. orange trucks, yellow autos, blue buses)
                if self._inside_excluded(full_bbox, excluded_boxes, min_ratio=0.35):
                    continue
                # Positioned in roadside/overhead bands (avoid very top sky edge and ground edge)
                if y < int(h * 0.05) or ((y + bh) >= upper_h - 2 and bh < int(h * 0.06)):
                    continue
                aspect = bw / max(bh, 1)
                is_overhead_gantry = (
                    y < int(h * 0.30) and x < int(w * 0.55) and (x + bw) > int(w * 0.45)
                )
                max_aspect = 10.0 if is_overhead_gantry else 3.8
                if not (0.45 <= aspect <= max_aspect):
                    continue
                # Rectangularity / solidity check eliminates irregular foliage & vehicles
                rect_fill = raw_area / max(box_area, 1.0)
                if rect_fill < 0.52:
                    continue
                # Require internal lettering/symbol contrast so plain painted doors,
                # rolling shutters, and walls are not misclassified as signboards.
                patch_gray = gray_full[y : y + bh, x : x + bw]
                if patch_gray.size == 0:
                    continue
                gray_std = float(np.std(patch_gray))
                edges = cv2.Canny(patch_gray, 80, 180)
                edge_density = float(np.count_nonzero(edges)) / max(edges.size, 1)
                is_vivid_synthetic = False
                if color == "yellow" and (gray_std < 14.0 or edge_density < 0.04):
                    patch_hsv = hsv_top[y : y + bh, x : x + bw]
                    is_vivid_synthetic = (
                        float(np.median(patch_hsv[:, :, 1])) >= 220.0
                        and float(np.median(patch_hsv[:, :, 2])) >= 220.0
                    )
                if (gray_std < 14.0 or edge_density < 0.04) and not is_vivid_synthetic:
                    continue
                # Keep roadside signs (left/right) or overhead gantry signs
                if x < w * 0.36 or (x + bw) > w * 0.64 or y < h * 0.30:
                    conf = round(min(0.92, 0.64 + rect_fill * 0.16 + raw_area / 20000.0), 3)
                    sign_hits.append((raw_area, conf, [x, y, x + bw, y + bh]))

        sign_hits.sort(key=lambda t: t[0], reverse=True)
        for _area, conf, bbox in sign_hits[:2]:
            found.append(
                {
                    "category": "asset",
                    "label": "signboard",
                    "confidence": conf,
                    "bbox": bbox,
                    "imu_verified": False,
                    "severity": "info",
                }
            )

        # --- 2. Streetlights (compact lamp fixtures surrounded by darker background) ---
        # Strict check avoids flagging bright daytime sky peeking through palm trees.
        bright_mask = cv2.inRange(hsv, (0, 0, 245), (180, 32, 255))
        bright_mask[: int(h * 0.08), :] = 0
        bright_mask[int(h * 0.34) :, :] = 0
        b_contours, _ = cv2.findContours(
            bright_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        for cnt in b_contours:
            area = cv2.contourArea(cnt)
            if 100 <= area <= 900:
                x, y, bw, bh = cv2.boundingRect(cnt)
                aspect = bw / max(bh, 1)
                if not (0.6 <= aspect <= 2.4):
                    continue
                if not (x < w * 0.24 or (x + bw) > w * 0.76):
                    continue
                # Reject bright sky patches by requiring a noticeably darker surrounding ring
                pad = 12
                rx1, ry1 = max(0, x - pad), max(0, y - pad)
                rx2, ry2 = min(w, x + bw + pad), min(h, y + bh + pad)
                ring_patch = gray_full[ry1:ry2, rx1:rx2]
                mask_inner = np.zeros_like(ring_patch, dtype=np.uint8)
                mask_inner[y - ry1 : y - ry1 + bh, x - rx1 : x - rx1 + bw] = 255
                outer_vals = ring_patch[mask_inner == 0]
                if outer_vals.size == 0 or float(np.median(outer_vals)) > 115.0:
                    continue
                bbox = [x, y, x + bw, min(h - 1, y + bh + int(h * 0.16))]
                if self._inside_excluded(bbox, excluded_boxes, min_ratio=0.35):
                    continue
                found.append(
                    {
                        "category": "asset",
                        "label": "streetlight",
                        "confidence": 0.71,
                        "bbox": bbox,
                        "imu_verified": False,
                        "severity": "info",
                    }
                )
                break

        # --- 3. Concrete amber/yellow culvert markers on lower road shoulders ---
        orange_mask = cv2.inRange(hsv, (12, 155, 130), (24, 255, 255))
        orange_mask[: int(h * 0.48), :] = 0
        orange_mask[int(h * 0.75) :, :] = 0
        o_contours, _ = cv2.findContours(
            orange_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        for cnt in o_contours:
            area = cv2.contourArea(cnt)
            if 380 <= area <= 4200:
                x, y, bw, bh = cv2.boundingRect(cnt)
                full_bbox = [x, y, x + bw, y + bh]
                if self._inside_excluded(full_bbox, excluded_boxes, min_ratio=0.30):
                    continue
                aspect = bw / max(bh, 1)
                if not (0.4 <= aspect <= 2.2):
                    continue
                if (w * 0.16 <= x < w * 0.38) or (w * 0.62 < (x + bw) <= w * 0.84):
                    found.append(
                        {
                            "category": "asset",
                            "label": "culvert",
                            "confidence": 0.72,
                            "bbox": full_bbox,
                            "imu_verified": False,
                            "severity": "info",
                        }
                    )
                    break

        return found

    @staticmethod
    def _severity_for(label: str, confidence: float, imu_verified: bool) -> str:
        if label in ASSET_CLASSES:
            return "info"
        if label == "pothole" and (imu_verified or confidence >= 0.78):
            return "high"
        if label in {"edge_failure", "waterlogging"} and confidence >= 0.72:
            return "high"
        if confidence >= 0.62:
            return "medium"
        return "low"

    @staticmethod
    def _iou(box_a: List[int], box_b: List[int]) -> float:
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
        inter = iw * ih
        if inter == 0:
            return 0.0
        area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
        area_b = max(1, (bx2 - bx1) * (by2 - by1))
        return inter / float(area_a + area_b - inter)

    @staticmethod
    def _containment_ratio(box_a: List[int], box_b: List[int]) -> float:
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
        if inter == 0:
            return 0.0
        min_area = max(1, min((ax2 - ax1) * (ay2 - ay1), (bx2 - bx1) * (by2 - by1)))
        return inter / float(min_area)

    @classmethod
    def _nms_deduplicate(cls, items: List[Dict], iou_thresh: float = 0.40) -> List[Dict]:
        ordered = sorted(items, key=lambda d: d["confidence"], reverse=True)
        kept: List[Dict] = []
        puddle_group = {"pothole", "waterlogging"}
        for item in ordered:
            suppress = False
            for k in kept:
                same_group = (k["label"] == item["label"]) or (
                    k["label"] in puddle_group and item["label"] in puddle_group
                )
                if not same_group:
                    continue
                if cls._iou(k["bbox"], item["bbox"]) > iou_thresh:
                    suppress = True
                    break
                if cls._containment_ratio(k["bbox"], item["bbox"]) >= 0.58:
                    suppress = True
                    break
            if not suppress:
                kept.append(item)
        return kept
