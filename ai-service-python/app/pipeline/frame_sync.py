import math
from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np

from app.models import CameraCalibration, TelemetryPoint
from app.pipeline.width_estimator import BEV_H, BEV_W, build_bev_geometry


@dataclass
class SyncedFrame:
    frame_index: int
    timestamp_ms: float
    image: np.ndarray
    telemetry: TelemetryPoint
    distance_m: float


@dataclass
class OdometryDiagnostics:
    flow_steps_ok: int = 0
    flow_steps_failed: int = 0
    video_fps: float = 25.0
    total_video_frames: int = 0


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def normalize_telemetry(raw_points: List[TelemetryPoint]) -> List[TelemetryPoint]:
    if not raw_points:
        raise ValueError("telemetry_json must contain at least 2 GPS readings.")
    ordered = sorted(raw_points, key=lambda p: p.timestamp_ms)
    return ordered


def _nearest_telemetry(
    timestamp_ms: float, telemetry: List[TelemetryPoint]
) -> TelemetryPoint:
    return min(telemetry, key=lambda p: abs(p.timestamp_ms - timestamp_ms))


def extract_and_sync_frames(
    video_path: str,
    raw_telemetry: List[TelemetryPoint],
    target_fps: float = 2.0,
) -> Tuple[List[SyncedFrame], List[TelemetryPoint]]:
    telemetry = normalize_telemetry(raw_telemetry)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Unable to open video file: {video_path}")

    video_fps = cap.get(cv2.CAP_PROP_FPS)
    if not video_fps or video_fps <= 0 or math.isnan(video_fps):
        video_fps = 25.0

    frame_interval = max(1, int(round(video_fps / max(target_fps, 0.25))))
    t_start = telemetry[0].timestamp_ms
    t_end = telemetry[-1].timestamp_ms
    duration_ms = max(1.0, t_end - t_start)

    total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    video_duration_ms = (
        (total_video_frames / video_fps) * 1000.0 if total_video_frames > 0 else duration_ms
    )
    scale = duration_ms / max(video_duration_ms, 1.0)

    synced: List[SyncedFrame] = []
    frame_idx = 0
    sampled_idx = 0
    cum_distance = 0.0
    prev_point: TelemetryPoint | None = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % frame_interval == 0:
            raw_video_ms = (frame_idx / video_fps) * 1000.0
            mapped_ms = t_start + min(raw_video_ms * scale, duration_ms)
            matched = _nearest_telemetry(mapped_ms, telemetry)

            if prev_point is not None:
                cum_distance += haversine_m(
                    prev_point.lat, prev_point.lon, matched.lat, matched.lon
                )
            prev_point = matched

            synced.append(
                SyncedFrame(
                    frame_index=sampled_idx,
                    timestamp_ms=round(matched.timestamp_ms, 1),
                    image=frame,
                    telemetry=matched,
                    distance_m=round(cum_distance, 2),
                )
            )
            sampled_idx += 1

        frame_idx += 1

    cap.release()

    if not synced:
        raise ValueError("No frames could be extracted from the uploaded video.")

    return synced, telemetry


def _estimate_forward_step_m(
    prev_bev: np.ndarray,
    curr_bev: np.ndarray,
    meters_per_px_z: float,
    dt_sec: float,
    meters_per_px_x: float | None = None,
) -> Tuple[float, float, bool]:
    """Estimate curved road displacement (meters) and vertical shake proxy from metric BEV optical flow.

    Returns (step_m, accel_z_est, tracked_ok).
    """
    # Mask to valid central road plane, excluding black warp triangles & extreme outer borders
    valid_mask = ((prev_bev > 12) & (curr_bev > 12)).astype(np.uint8) * 255
    roi_mask = np.zeros_like(prev_bev)
    roi_mask[int(BEV_H * 0.14) : int(BEV_H * 0.90), int(BEV_W * 0.16) : int(BEV_W * 0.84)] = 255
    roi_mask = cv2.bitwise_and(roi_mask, valid_mask)
    # Erode slightly to avoid tracking the warp boundary seam
    roi_mask = cv2.erode(roi_mask, np.ones((11, 11), np.uint8))

    prev_pts = cv2.goodFeaturesToTrack(
        prev_bev,
        maxCorners=180,
        qualityLevel=0.012,
        minDistance=9,
        mask=roi_mask,
    )
    if prev_pts is None or len(prev_pts) < 8:
        return 0.0, 9.81, False

    lk_params = dict(
        winSize=(25, 25),
        maxLevel=4,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03),
    )
    curr_pts, status_fwd, _ = cv2.calcOpticalFlowPyrLK(
        prev_bev, curr_bev, prev_pts, None, **lk_params
    )
    if curr_pts is None or status_fwd is None:
        return 0.0, 9.81, False

    # Forward-backward check removes moving cars, shadows, and mismatched features
    back_pts, status_bwd, _ = cv2.calcOpticalFlowPyrLK(
        curr_bev, prev_bev, curr_pts, None, **lk_params
    )
    if back_pts is None or status_bwd is None:
        return 0.0, 9.81, False

    fb_err = np.linalg.norm(prev_pts - back_pts, axis=2).flatten()
    good = (status_fwd.flatten() == 1) & (status_bwd.flatten() == 1) & (fb_err < 2.2)

    good_prev = prev_pts[good]
    good_curr = curr_pts[good]
    if len(good_prev) < 6:
        return 0.0, 9.81, False

    dy = good_curr[:, 0, 1] - good_prev[:, 0, 1]
    dx = good_curr[:, 0, 0] - good_prev[:, 0, 0]

    # Forward vehicle motion produces downward flow (dy > 0) with small lateral drift
    straight_forward = (dy > 0.35) & (np.abs(dx) < np.maximum(8.0, dy * 0.75))
    cand_dy = dy[straight_forward]
    cand_dx = dx[straight_forward]

    if len(cand_dy) < 5:
        # Vehicle appears stationary or nearly stopped
        return 0.0, 9.81, True

    med_dy = float(np.median(cand_dy))
    mad_dy = float(np.median(np.abs(cand_dy - med_dy))) + 1e-3
    inliers = np.abs(cand_dy - med_dy) <= max(3.5, 2.5 * mad_dy)
    if np.count_nonzero(inliers) >= 4:
        med_dy = float(np.median(cand_dy[inliers]))
        med_dx = float(np.median(cand_dx[inliers]))
        res_dx = cand_dx[inliers] - med_dx
        res_dy = cand_dy[inliers] - med_dy
    else:
        med_dx = float(np.median(cand_dx))
        res_dx = cand_dx - med_dx
        res_dy = cand_dy - med_dy

    # Follow the curved path displacement using both lateral (x) and longitudinal (z) metres
    dz_m = med_dy * meters_per_px_z
    dx_m = med_dx * (meters_per_px_x if meters_per_px_x is not None else meters_per_px_z)
    step_m = math.sqrt(dx_m * dx_m + dz_m * dz_m)
    # Clamp plausible road vehicle step (0..32 m/s -> 0..115 km/h)
    max_step = max(0.3, 32.0 * dt_sec)
    step_m = max(0.0, min(max_step, step_m))

    # Calibrated residual jitter proxy for IMU accel_z (baseline 9.81 m/s²).
    # Normal smooth road stays near 9.8-11.0; bumps/pothole shakes push > 12.5.
    res_mag = float(np.median(np.sqrt(res_dx ** 2 + res_dy ** 2)))
    accel_z_est = round(9.81 + min(5.5, max(0.0, (res_mag - 1.2) * 0.65)), 2)

    return step_m, accel_z_est, True


def extract_frames_video_only(
    video_path: str,
    calibration: CameraCalibration,
    target_fps: float = 2.0,
) -> Tuple[List[SyncedFrame], List[TelemetryPoint]]:
    synced, telemetry, _ = extract_frames_video_only_with_diagnostics(
        video_path=video_path,
        calibration=calibration,
        target_fps=target_fps,
    )
    return synced, telemetry


def extract_frames_video_only_with_diagnostics(
    video_path: str,
    calibration: CameraCalibration,
    target_fps: float = 2.0,
) -> Tuple[List[SyncedFrame], List[TelemetryPoint], OdometryDiagnostics]:
    """Extract frames and estimate road length & speed purely from metric BEV optical flow."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError(f"Unable to open video file: {video_path}")

    video_fps = cap.get(cv2.CAP_PROP_FPS)
    if not video_fps or video_fps <= 0 or math.isnan(video_fps):
        video_fps = 25.0
    total_video_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    # Sample full AI frames at target_fps (default 2 FPS),
    # but run optical-flow odometry at ~8 FPS so displacements stay small & accurate.
    output_interval = max(1, int(round(video_fps / max(target_fps, 0.25))))
    flow_fps = min(video_fps, max(target_fps * 3.0, 8.0))
    flow_interval = max(1, int(round(video_fps / flow_fps)))

    synced: List[SyncedFrame] = []
    synthetic_telemetry: List[TelemetryPoint] = []
    frame_idx = 0
    sampled_idx = 0
    cum_distance = 0.0
    prev_bev: np.ndarray | None = None
    prev_flow_ms = 0.0
    last_good_speed_mps = 0.0
    recent_speeds: List[float] = []
    recent_accel_z: List[float] = []
    flow_steps_ok = 0
    flow_steps_failed = 0
    geom = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        need_flow = (frame_idx % flow_interval == 0)
        need_output = (frame_idx % output_interval == 0)

        if need_flow or need_output:
            raw_video_ms = (frame_idx / video_fps) * 1000.0
            if geom is None:
                h, w = frame.shape[:2]
                geom = build_bev_geometry(w, h, calibration)

            if need_flow:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                curr_bev = cv2.warpPerspective(gray, geom.h_mat, (BEV_W, BEV_H))
                if prev_bev is not None:
                    dt_sec = max(0.02, (raw_video_ms - prev_flow_ms) / 1000.0)
                    step_m, accel_z_est, ok = _estimate_forward_step_m(
                        prev_bev,
                        curr_bev,
                        geom.meters_per_px_z,
                        dt_sec,
                        meters_per_px_x=geom.meters_per_px_x,
                    )
                    if ok:
                        flow_steps_ok += 1
                        inst_speed = step_m / dt_sec
                        # Clamp single-step spikes against recent rolling median speed
                        if len(recent_speeds) >= 4:
                            med_sp = float(np.median(recent_speeds[-8:]))
                            if med_sp > 0.5 and inst_speed > med_sp * 2.2:
                                inst_speed = med_sp * 1.4
                                step_m = inst_speed * dt_sec
                        cum_distance += step_m
                        if inst_speed > 0.35:
                            recent_speeds.append(inst_speed)
                            last_good_speed_mps = float(np.median(recent_speeds[-6:]))
                    else:
                        flow_steps_failed += 1
                        if last_good_speed_mps > 0.0:
                            cum_distance += last_good_speed_mps * dt_sec
                        accel_z_est = 9.81
                    recent_accel_z.append(accel_z_est)
                prev_bev = curr_bev
                prev_flow_ms = raw_video_ms

            if need_output:
                if recent_accel_z:
                    accel_for_frame = round(max(recent_accel_z), 2)
                    recent_accel_z.clear()
                else:
                    accel_for_frame = 9.81
                speed_kmh = round(last_good_speed_mps * 3.6, 2) if sampled_idx > 0 else 0.0

                tp = TelemetryPoint(
                    timestamp_ms=round(raw_video_ms, 1),
                    lat=0.0,
                    lon=0.0,
                    speed_kmh=speed_kmh,
                    accel_z=accel_for_frame,
                )
                synthetic_telemetry.append(tp)
                synced.append(
                    SyncedFrame(
                        frame_index=sampled_idx,
                        timestamp_ms=round(raw_video_ms, 1),
                        image=frame,
                        telemetry=tp,
                        distance_m=round(cum_distance, 2),
                    )
                )
                sampled_idx += 1

        frame_idx += 1

    cap.release()

    if not synced:
        raise ValueError("No frames could be extracted from the uploaded video.")

    diag = OdometryDiagnostics(
        flow_steps_ok=flow_steps_ok,
        flow_steps_failed=flow_steps_failed,
        video_fps=float(video_fps),
        total_video_frames=total_video_frames,
    )
    return synced, synthetic_telemetry, diag
