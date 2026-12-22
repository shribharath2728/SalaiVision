import uuid
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np

from app.config import OUTPUTS_DIR, TARGET_FPS, WIDTH_DROP_THRESHOLD_PCT
from app.models import (
    CameraCalibration,
    DetectedFeature,
    DownloadUrls,
    SurveyProcessResponse,
    TelemetryPoint,
    WidthProfilePoint,
)
from app.pipeline.calibration_auto import estimate_auto_pitch
from app.pipeline.detector import RoadDetector
from app.pipeline.frame_sync import (
    OdometryDiagnostics,
    extract_and_sync_frames,
    extract_frames_video_only_with_diagnostics,
)
from app.pipeline.geo_export import (
    compute_road_length_m,
    generate_gis_exports,
    reverse_geocode,
)
from app.pipeline.width_estimator import estimate_carriageway_width

_DETECTOR = RoadDetector()


def _annotate_frame(
    frame: np.ndarray,
    left_pts: np.ndarray,
    right_pts: np.ndarray,
    bev_preview: np.ndarray,
    width_m: float,
    narrowing_alert: bool,
    detections: List[dict],
    timestamp_ms: float,
    accel_z: float,
    centerline_pts: Optional[np.ndarray] = None,
    road_length_m: float = 0.0,
) -> np.ndarray:
    canvas = frame.copy()
    h, w = canvas.shape[:2]

    # Draw semi-transparent curved carriageway corridor overlay
    poly = np.vstack([left_pts, right_pts[::-1]]).astype(np.int32)
    overlay = canvas.copy()
    corridor_color = (0, 100, 255) if narrowing_alert else (60, 210, 110)
    cv2.fillPoly(overlay, [poly], corridor_color)
    cv2.addWeighted(overlay, 0.16, canvas, 0.84, 0, canvas)
    cv2.polylines(canvas, [left_pts], False, corridor_color, 3)
    cv2.polylines(canvas, [right_pts], False, corridor_color, 3)
    if centerline_pts is not None and len(centerline_pts) >= 2:
        cv2.polylines(canvas, [centerline_pts], False, (0, 220, 255), 2)

    # Draw detection bounding boxes
    for det in detections:
        x1, y1, x2, y2 = det["bbox"]
        is_defect = det["category"] == "defect"
        color = (30, 50, 245) if is_defect else (245, 165, 30)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        tag = f"{det['label']} {det['confidence']:.0%}"
        if det.get("imu_verified"):
            tag += " [IMU]"
        ty = max(20, y1 - 8)
        cv2.rectangle(canvas, (x1, ty - 16), (x1 + len(tag) * 7 + 8, ty + 4), color, -1)
        cv2.putText(
            canvas,
            tag,
            (x1 + 4, ty - 1),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.46,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    # HUD bar (display calculated road length in metres only)
    cv2.rectangle(canvas, (0, 0), (w, 42), (18, 28, 42), -1)
    status = "NARROWING ALERT!" if narrowing_alert else "OK"
    hud = f"Road Length: {road_length_m:.2f} metres | Width: {width_m:.2f}m [{status}]"
    cv2.putText(
        canvas,
        hud,
        (12, 27),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.58,
        (0, 180, 255) if narrowing_alert else (235, 245, 255),
        2,
        cv2.LINE_AA,
    )

    # Embed small Bird's-Eye-View inset top-right
    inset_w, inset_h = min(180, w // 4), min(135, h // 3)
    if inset_w > 60 and inset_h > 45:
        bev_small = cv2.resize(bev_preview, (inset_w, inset_h))
        canvas[48 : 48 + inset_h, w - inset_w - 10 : w - 10] = bev_small
        cv2.rectangle(
            canvas,
            (w - inset_w - 10, 48),
            (w - 10, 48 + inset_h),
            (255, 255, 255),
            1,
        )

    return canvas


def _classify_road_condition(
    defects: List[DetectedFeature], narrowing_count: int, total_length_m: float
) -> str:
    if not defects and narrowing_count == 0:
        return "Good"
    length_km = max(0.05, total_length_m / 1000.0)
    high_defects = sum(1 for d in defects if d.severity == "high")
    score = (len(defects) + high_defects * 1.5 + narrowing_count) / length_km
    if score <= 8:
        return "Good"
    if score <= 22:
        return "Fair"
    return "Poor"


def get_detector_info() -> dict:
    return _DETECTOR.model_info()


def process_survey(
    video_path: str,
    raw_telemetry: Optional[List[TelemetryPoint]],
    calibration: CameraCalibration,
) -> SurveyProcessResponse:
    survey_id = uuid.uuid4().hex[:10]
    survey_dir = OUTPUTS_DIR / survey_id
    frames_dir = survey_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    auto_pitch = estimate_auto_pitch(video_path=video_path, calibration=calibration)
    effective_calibration = calibration.model_copy(
        update={"pitch_deg": auto_pitch.pitch_deg}
    )

    has_gps = bool(raw_telemetry and len(raw_telemetry) >= 2)
    odometry_diag: Optional[OdometryDiagnostics] = None
    if has_gps:
        synced_frames, ordered_telemetry = extract_and_sync_frames(
            video_path=video_path,
            raw_telemetry=raw_telemetry,
            target_fps=TARGET_FPS,
        )
    else:
        synced_frames, ordered_telemetry, odometry_diag = extract_frames_video_only_with_diagnostics(
            video_path=video_path,
            calibration=effective_calibration,
            target_fps=TARGET_FPS,
        )

    raw_measurements = [
        estimate_carriageway_width(sf.image, effective_calibration) for sf in synced_frames
    ]
    raw_widths = [wm.width_m for wm in raw_measurements]
    # Rolling 3-frame median smoothing reduces single-frame width jitter & false narrowing alerts
    smoothed_widths: List[float] = []
    for i in range(len(raw_widths)):
        win = raw_widths[max(0, i - 1) : min(len(raw_widths), i + 2)]
        smoothed_widths.append(round(float(np.median(win)), 2))

    width_profile: List[WidthProfilePoint] = []
    detected_defects: List[DetectedFeature] = []
    detected_assets: List[DetectedFeature] = []
    prev_width: float | None = None
    narrowing_count = 0

    for sf, wm, smooth_w in zip(synced_frames, raw_measurements, smoothed_widths):
        drop_pct = 0.0
        narrowing_alert = False
        if prev_width is not None and prev_width > 0:
            drop_pct = round(((prev_width - smooth_w) / prev_width) * 100.0, 1)
            if drop_pct > WIDTH_DROP_THRESHOLD_PCT:
                narrowing_alert = True
                narrowing_count += 1
        prev_width = smooth_w

        frame_detections = _DETECTOR.detect_frame(
            sf.image, sf.telemetry.accel_z, sf.frame_index
        )

        filename = f"frame_{sf.frame_index:04d}.jpg"
        frame_url = f"/outputs/{survey_id}/frames/{filename}"

        annotated = _annotate_frame(
            frame=sf.image,
            left_pts=wm.left_edge_pts,
            right_pts=wm.right_edge_pts,
            bev_preview=wm.bev_preview,
            width_m=smooth_w,
            narrowing_alert=narrowing_alert,
            detections=frame_detections,
            timestamp_ms=sf.timestamp_ms,
            accel_z=sf.telemetry.accel_z,
            centerline_pts=wm.centerline_pts,
            road_length_m=sf.distance_m,
        )
        cv2.imwrite(str(frames_dir / filename), annotated, [cv2.IMWRITE_JPEG_QUALITY, 86])

        width_profile.append(
            WidthProfilePoint(
                frame_index=sf.frame_index,
                timestamp_ms=sf.timestamp_ms,
                distance_m=sf.distance_m,
                lat=sf.telemetry.lat,
                lon=sf.telemetry.lon,
                width_m=smooth_w,
                narrowing_alert=narrowing_alert,
                drop_pct=max(0.0, drop_pct),
                frame_url=frame_url,
            )
        )

        for idx, det in enumerate(frame_detections):
            feature = DetectedFeature(
                id=f"{survey_id}_{det['category'][0]}{sf.frame_index}_{idx}",
                category=det["category"],
                label=det["label"],
                confidence=det["confidence"],
                lat=sf.telemetry.lat,
                lon=sf.telemetry.lon,
                distance_m=sf.distance_m,
                timestamp_ms=sf.timestamp_ms,
                accel_z=sf.telemetry.accel_z,
                imu_verified=bool(det.get("imu_verified", False)),
                severity=det.get("severity", "medium"),
                bbox=det["bbox"],
                frame_url=frame_url,
            )
            if det["category"] == "defect":
                detected_defects.append(feature)
            else:
                detected_assets.append(feature)

    widths = [wp.width_m for wp in width_profile]
    raw_avg_width = sum(widths) / len(widths) if widths else 0.0

    # Apply optional known-scale reference calibration (tightens monocular scale ambiguity)
    width_scale = 1.0
    length_scale = 1.0
    if calibration.reference_width_m and raw_avg_width > 0:
        width_scale = max(0.35, min(3.0, float(calibration.reference_width_m) / raw_avg_width))
        for wp in width_profile:
            wp.width_m = round(wp.width_m * width_scale, 2)
        widths = [wp.width_m for wp in width_profile]

    if has_gps:
        line, total_length_m = compute_road_length_m(ordered_telemetry)
        start_geo = reverse_geocode(ordered_telemetry[0].lat, ordered_telemetry[0].lon)
        end_geo = reverse_geocode(ordered_telemetry[-1].lat, ordered_telemetry[-1].lon)
    else:
        line = None
        raw_total_length_m = float(width_profile[-1].distance_m) if width_profile else 0.0
        if calibration.reference_length_m and raw_total_length_m > 0:
            length_scale = max(0.25, min(4.0, float(calibration.reference_length_m) / raw_total_length_m))
        elif calibration.reference_width_m and raw_avg_width > 0:
            # Propagate known road-width scale factor to longitudinal distance when length isn't given
            length_scale = width_scale

        if length_scale != 1.0:
            for wp in width_profile:
                wp.distance_m = round(wp.distance_m * length_scale, 2)
            for feat in detected_defects:
                feat.distance_m = round(feat.distance_m * length_scale, 2)
            for feat in detected_assets:
                feat.distance_m = round(feat.distance_m * length_scale, 2)

        total_length_m = round(raw_total_length_m * length_scale, 2)
        start_geo = {
            "road_name": "Road Survey",
            "village": "",
            "panchayat": "",
            "display_name": "",
        }
        end_geo = start_geo

    avg_width_m = round(sum(widths) / len(widths), 2) if widths else 0.0
    min_width_m = round(min(widths), 2) if widths else 0.0
    max_width_m = round(max(widths), 2) if widths else 0.0

    road_condition = _classify_road_condition(
        detected_defects, narrowing_count, total_length_m
    )

    if has_gps:
        tracking_confidence_pct = 95.0
        length_uncertainty_m = round(max(2.0, total_length_m * 0.03), 1)
    else:
        ok_steps = odometry_diag.flow_steps_ok if odometry_diag else 0
        fail_steps = odometry_diag.flow_steps_failed if odometry_diag else 0
        total_steps = max(1, ok_steps + fail_steps)
        tracking_confidence_pct = round((ok_steps / total_steps) * 100.0, 1)
        fail_ratio = fail_steps / total_steps
        if calibration.reference_length_m:
            rel_unc = min(0.12, 0.03 + fail_ratio * 0.25)
        elif calibration.reference_width_m:
            rel_unc = min(0.22, 0.05 + auto_pitch.pitch_uncertainty_deg * 0.03 + fail_ratio * 0.25)
        else:
            rel_unc = min(0.45, 0.05 + auto_pitch.pitch_uncertainty_deg * 0.065 + fail_ratio * 0.35)
        length_uncertainty_m = round(max(1.0, total_length_m * rel_unc), 1)

    width_std = float(np.std(widths)) if len(widths) > 1 else 0.25
    if calibration.reference_width_m:
        width_uncertainty_m = round(max(0.08, min(0.6, width_std * 0.35)), 2)
    else:
        width_uncertainty_m = round(
            max(0.20, min(1.5, width_std * 0.5 + auto_pitch.pitch_uncertainty_deg * 0.14)),
            2,
        )

    geojson_doc = generate_gis_exports(
        survey_id=survey_id,
        survey_dir=survey_dir,
        line=line,
        road_name=start_geo["road_name"],
        village=start_geo["village"],
        panchayat=start_geo["panchayat"],
        total_length_m=total_length_m,
        avg_width_m=avg_width_m,
        min_width_m=min_width_m,
        max_width_m=max_width_m,
        road_condition=road_condition,
        width_profile=width_profile,
        defects=detected_defects,
        assets=detected_assets,
    )

    return SurveyProcessResponse(
        survey_id=survey_id,
        road_name=start_geo["road_name"],
        village=start_geo["village"],
        panchayat=start_geo["panchayat"],
        district="Kanniyakumari",
        start_address=start_geo["display_name"],
        end_address=end_geo["display_name"],
        total_length_m=total_length_m,
        total_length_km=round(total_length_m / 1000.0, 3),
        avg_width_m=avg_width_m,
        min_width_m=min_width_m,
        max_width_m=max_width_m,
        narrowing_alerts_count=narrowing_count,
        frames_processed=len(synced_frames),
        road_condition=road_condition,
        model_used=_DETECTOR.model_name,
        length_uncertainty_m=length_uncertainty_m,
        width_uncertainty_m=width_uncertainty_m,
        estimated_pitch_deg=auto_pitch.pitch_deg,
        pitch_source=auto_pitch.source,
        tracking_confidence_pct=tracking_confidence_pct,
        width_profile=width_profile,
        detected_defects=detected_defects,
        detected_assets=detected_assets,
        geojson=geojson_doc,
        download_urls=DownloadUrls(
            geojson=f"/api/v1/surveys/{survey_id}/export/geojson",
            kml=f"/api/v1/surveys/{survey_id}/export/kml",
            kmz=f"/api/v1/surveys/{survey_id}/export/kmz",
        ),
    )
