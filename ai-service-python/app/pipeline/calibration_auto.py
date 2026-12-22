import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import cv2
import numpy as np

from app.camera_presets import resolve_focal_length_px
from app.models import CameraCalibration


@dataclass
class AutoPitchResult:
    pitch_deg: float
    pitch_uncertainty_deg: float
    horizon_y_px: int
    source: str  # "auto_foe" or "mount_preset"
    valid_samples: int
    total_samples: int


def _fit_foe_from_flow(
    pts_prev: np.ndarray,
    pts_curr: np.ndarray,
    w: int,
    h: int,
) -> Optional[Tuple[float, float, int]]:
    """Estimate Focus of Expansion (u, v) from forward-motion optical-flow rays via least squares + MAD pruning."""
    dx = pts_curr[:, 0] - pts_prev[:, 0]
    dy = pts_curr[:, 1] - pts_prev[:, 1]
    mag = np.sqrt(dx * dx + dy * dy)

    # Keep clear motion vectors (ignore stationary pixels & extreme outliers)
    keep = (mag >= 2.0) & (mag <= max(45.0, w * 0.08))
    if np.count_nonzero(keep) < 12:
        return None

    px = pts_prev[keep, 0]
    py = pts_prev[keep, 1]
    vx = dx[keep]
    vy = dy[keep]
    vmag = mag[keep]

    # Unit normal vector to each flow ray: n = (-vy/m, vx/m)
    nx = -vy / vmag
    ny = vx / vmag
    # Line equation: nx * u + ny * v = nx * px + ny * py
    a_mat = np.column_stack([nx, ny])
    b_vec = nx * px + ny * py

    try:
        sol, _, rank, _ = np.linalg.lstsq(a_mat, b_vec, rcond=None)
    except np.linalg.LinAlgError:
        return None
    if rank < 2:
        return None

    # Iteratively prune outlier rays (moving cars, wind-blown trees, mismatched corners)
    for thresh in (12.0, 6.0):
        residuals = np.abs(a_mat @ sol - b_vec)
        inliers = residuals <= thresh
        if np.count_nonzero(inliers) < 10:
            return None
        a_in = a_mat[inliers]
        b_in = b_vec[inliers]
        try:
            sol, _, rank, _ = np.linalg.lstsq(a_in, b_in, rcond=None)
        except np.linalg.LinAlgError:
            return None
        if rank < 2:
            return None
        a_mat, b_vec = a_in, b_in

    u_foe, v_foe = float(sol[0]), float(sol[1])
    # Sanity-check horizon lies inside plausible forward-facing band
    if not (0.20 * w <= u_foe <= 0.80 * w):
        return None
    if not (0.16 * h <= v_foe <= 0.56 * h):
        return None

    return u_foe, v_foe, int(len(b_vec))


def estimate_auto_pitch(
    video_path: str,
    calibration: CameraCalibration,
    max_pairs: int = 36,
) -> AutoPitchResult:
    """Auto-estimate camera pitch (deg) from optical-flow Focus of Expansion (FOE).

    Falls back cleanly to calibration.pitch_deg when video texture/motion is insufficient.
    """
    fallback_pitch = max(2.0, min(30.0, float(calibration.pitch_deg)))
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return AutoPitchResult(
            pitch_deg=fallback_pitch,
            pitch_uncertainty_deg=2.0,
            horizon_y_px=0,
            source="mount_preset",
            valid_samples=0,
            total_samples=0,
        )

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    if math.isnan(fps) or fps <= 0:
        fps = 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 360)

    f = resolve_focal_length_px(
        frame_width=w,
        phone_model=calibration.phone_model,
        fallback_focal_length_px=calibration.focal_length_px,
    )
    cy = h * 0.5

    # Step every ~3-4 frames for clean parallax (without losing tracking)
    step_frames = max(1, int(round(fps / 8.0)))
    # Sample across the whole video instead of only the first seconds
    usable_pairs = max(1, (total_frames // step_frames) - 1) if total_frames > 0 else max_pairs
    pair_stride = max(1, usable_pairs // max_pairs)

    lk_params = dict(
        winSize=(21, 21),
        maxLevel=3,
        criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03),
    )

    pitch_samples: List[float] = []
    horizon_samples: List[float] = []
    total_checked = 0
    frame_idx = 0
    prev_gray: Optional[np.ndarray] = None
    pair_idx = 0

    while total_checked < max_pairs:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % step_frames == 0:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                if pair_idx % pair_stride == 0:
                    total_checked += 1
                    pts_prev = cv2.goodFeaturesToTrack(
                        prev_gray,
                        maxCorners=260,
                        qualityLevel=0.015,
                        minDistance=10,
                    )
                    if pts_prev is not None and len(pts_prev) >= 16:
                        pts_curr, st_fwd, _ = cv2.calcOpticalFlowPyrLK(
                            prev_gray, gray, pts_prev, None, **lk_params
                        )
                        if pts_curr is not None and st_fwd is not None:
                            pts_back, st_bwd, _ = cv2.calcOpticalFlowPyrLK(
                                gray, prev_gray, pts_curr, None, **lk_params
                            )
                            if pts_back is not None and st_bwd is not None:
                                fb_err = np.linalg.norm(pts_prev - pts_back, axis=2).flatten()
                                good = (
                                    (st_fwd.flatten() == 1)
                                    & (st_bwd.flatten() == 1)
                                    & (fb_err < 1.8)
                                )
                                p0 = pts_prev[good].reshape(-1, 2)
                                p1 = pts_curr[good].reshape(-1, 2)
                                foe = _fit_foe_from_flow(p0, p1, w, h)
                                if foe is not None:
                                    _, v_foe, _ = foe
                                    pitch_est = math.degrees(math.atan((cy - v_foe) / f))
                                    if 2.5 <= pitch_est <= 18.0:
                                        pitch_samples.append(pitch_est)
                                        horizon_samples.append(v_foe)
                pair_idx += 1
            prev_gray = gray

        frame_idx += 1

    cap.release()

    if len(pitch_samples) >= 4:
        med_pitch = float(np.median(pitch_samples))
        q25, q75 = np.percentile(pitch_samples, [25, 75])
        iqr_half = float((q75 - q25) * 0.5)
        # Floor uncertainty at 0.5 deg to reflect mount height / lens tolerance
        unc_deg = round(max(0.5, min(3.5, iqr_half)), 2)
        return AutoPitchResult(
            pitch_deg=round(med_pitch, 2),
            pitch_uncertainty_deg=unc_deg,
            horizon_y_px=int(round(float(np.median(horizon_samples)))),
            source="auto_foe",
            valid_samples=len(pitch_samples),
            total_samples=total_checked,
        )

    default_horizon = int(round(cy - f * math.tan(math.radians(fallback_pitch))))
    return AutoPitchResult(
        pitch_deg=round(fallback_pitch, 2),
        pitch_uncertainty_deg=2.0,
        horizon_y_px=max(0, min(h - 1, default_horizon)),
        source="mount_preset",
        valid_samples=len(pitch_samples),
        total_samples=total_checked,
    )
