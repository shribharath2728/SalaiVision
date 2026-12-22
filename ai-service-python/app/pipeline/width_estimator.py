import math
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np

from app.camera_presets import resolve_focal_length_px
from app.models import CameraCalibration

BEV_W = 480
BEV_H = 480


@dataclass
class BevGeometry:
    h_mat: np.ndarray
    h_inv: np.ndarray
    meters_per_px_x: float
    meters_per_px_z: float
    horizon_y_px: int
    focal_length_px: float
    pitch_deg: float
    z_near_m: float
    z_far_m: float
    x_half_m: float


@dataclass
class WidthMeasurement:
    width_m: float
    left_x_px: int
    right_x_px: int
    horizon_y_px: int
    bev_preview: np.ndarray
    left_edge_pts: np.ndarray
    right_edge_pts: np.ndarray
    centerline_pts: Optional[np.ndarray] = None
    visible_road_length_m: float = 0.0


def _project_ground_to_image(
    x_m: float,
    z_m: float,
    mount_height_m: float,
    pitch_rad: float,
    focal_length_px: float,
    cx: float,
    cy: float,
) -> Tuple[float, float]:
    """Project ground-plane point (X right, Z forward) into camera pixel (u, v)."""
    x_c = x_m
    y_c = mount_height_m * math.cos(pitch_rad) - z_m * math.sin(pitch_rad)
    z_c = mount_height_m * math.sin(pitch_rad) + z_m * math.cos(pitch_rad)
    z_c = max(0.05, z_c)
    u = cx + focal_length_px * (x_c / z_c)
    v = cy + focal_length_px * (y_c / z_c)
    return u, v


def build_bev_geometry(
    width: int, height: int, calibration: CameraCalibration
) -> BevGeometry:
    """Build true metric pinhole Bird's-Eye-View homography from camera geometry."""
    f = resolve_focal_length_px(
        frame_width=width,
        phone_model=calibration.phone_model,
        fallback_focal_length_px=calibration.focal_length_px,
    )
    cx = width * 0.5
    cy = height * 0.5
    h_cam = max(0.4, min(3.5, float(calibration.mount_height_m)))

    # Clamp pitch to realistic forward-facing vehicle survey range
    pitch_deg = max(2.0, min(30.0, float(calibration.pitch_deg)))
    pitch_rad = math.radians(pitch_deg)

    # Horizon row in image pixels: where ray y_c / z_c = -tan(pitch)
    horizon_y = int(round(cy - f * math.tan(pitch_rad)))
    horizon_y = max(int(height * 0.15), min(int(height * 0.58), horizon_y))

    # Nearest ground distance visible at the very bottom of the frame
    bottom_v = height * 0.99
    ray_down_angle = pitch_rad + math.atan((bottom_v - cy) / f)
    z_near_m = max(1.2, min(6.0, h_cam / max(math.tan(ray_down_angle), 0.18)))

    # Far ground distance (~24m ahead gives wider coverage for curved roads + optical flow)
    z_far_m = max(z_near_m + 14.0, min(30.0, z_near_m + 24.0))

    # Lateral half-width of the metric BEV canvas (meters) — widened so curves don't clip
    x_half_m = 7.0

    src = np.float32(
        [
            _project_ground_to_image(-x_half_m, z_far_m, h_cam, pitch_rad, f, cx, cy),
            _project_ground_to_image(x_half_m, z_far_m, h_cam, pitch_rad, f, cx, cy),
            _project_ground_to_image(x_half_m, z_near_m, h_cam, pitch_rad, f, cx, cy),
            _project_ground_to_image(-x_half_m, z_near_m, h_cam, pitch_rad, f, cx, cy),
        ]
    )

    dst = np.float32(
        [
            [0.0, 0.0],
            [float(BEV_W), 0.0],
            [float(BEV_W), float(BEV_H)],
            [0.0, float(BEV_H)],
        ]
    )

    h_mat = cv2.getPerspectiveTransform(src, dst)
    h_inv = cv2.getPerspectiveTransform(dst, src)

    meters_per_px_x = (2.0 * x_half_m) / float(BEV_W)
    meters_per_px_z = (z_far_m - z_near_m) / float(BEV_H)

    return BevGeometry(
        h_mat=h_mat,
        h_inv=h_inv,
        meters_per_px_x=meters_per_px_x,
        meters_per_px_z=meters_per_px_z,
        horizon_y_px=horizon_y,
        focal_length_px=f,
        pitch_deg=pitch_deg,
        z_near_m=z_near_m,
        z_far_m=z_far_m,
        x_half_m=x_half_m,
    )


def _build_homography(
    width: int, height: int, calibration: CameraCalibration
) -> Tuple[np.ndarray, np.ndarray, float, int]:
    """Backward-compatible wrapper returning BEV homography & lateral meters/px."""
    geom = build_bev_geometry(width, height, calibration)
    return geom.h_mat, geom.h_inv, geom.meters_per_px_x, geom.horizon_y_px


def _segment_asphalt_mask(bev: np.ndarray) -> np.ndarray:
    """Segment drivable asphalt/concrete carriageway while rejecting grass, mud, and vivid vehicles."""
    bev_hsv = cv2.cvtColor(bev, cv2.COLOR_BGR2HSV)
    bev_gray = cv2.cvtColor(bev, cv2.COLOR_BGR2GRAY)
    bev_lab = cv2.cvtColor(bev, cv2.COLOR_BGR2LAB)

    h_ch, s_ch, v_ch = cv2.split(bev_hsv)
    _, a_ch, b_ch = cv2.split(bev_lab)

    # Estimate road surface color statistics from a central anchor strip near the vehicle
    anchor = bev_lab[int(BEV_H * 0.60) : int(BEV_H * 0.96), int(BEV_W * 0.34) : int(BEV_W * 0.66)]
    med_a = float(np.median(anchor[:, :, 1]))
    med_b = float(np.median(anchor[:, :, 2]))
    med_l = float(np.median(anchor[:, :, 0]))

    # Color similarity to central asphalt in LAB chroma + luminance (shadow-tolerant)
    chroma_dist = np.sqrt(
        (a_ch.astype(np.float32) - med_a) ** 2
        + (b_ch.astype(np.float32) - med_b) ** 2
    )
    luma_dist = np.abs(bev_lab[:, :, 0].astype(np.float32) - med_l)

    chroma_ok = chroma_dist <= 20.0
    luma_ok = luma_dist <= 95.0
    low_sat = s_ch <= 68
    val_ok = (v_ch >= 28) & (v_ch <= 240)

    # Exclude vivid green vegetation (grass/bushes on shoulder)
    not_grass = ~((h_ch >= 30) & (h_ch <= 90) & (s_ch >= 40))

    # Exclude warm brown/ochre dirt shoulder
    not_dirt = ~((h_ch >= 8) & (h_ch <= 30) & (s_ch >= 52))

    # Include white painted road lane markings (high V, very low S) so they don't break asphalt
    white_line = (v_ch >= 160) & (s_ch <= 38)

    raw_mask = ((chroma_ok & luma_ok & low_sat & val_ok & not_grass & not_dirt) | white_line).astype(np.uint8) * 255

    # Remove black warp padding triangles outside the camera FOV
    valid_fov = (bev_gray > 5).astype(np.uint8) * 255
    raw_mask = cv2.bitwise_and(raw_mask, valid_fov)

    kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    cleaned = cv2.morphologyEx(raw_mask, cv2.MORPH_CLOSE, kernel_close)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, kernel_open)
    return cleaned


def _find_edge_lines_in_bev(bev_gray: np.ndarray, bev_hsv: np.ndarray) -> Tuple[int | None, int | None]:
    """Detect painted left/right white road edge lines if clearly present."""
    v_ch = bev_hsv[:, :, 2]
    s_ch = bev_hsv[:, :, 1]
    white_mask = ((v_ch >= 175) & (s_ch <= 38)).astype(np.uint8) * 255

    # Focus on near/mid road rows where lane markings are sharpest
    roi = white_mask[int(BEV_H * 0.25) : int(BEV_H * 0.92), :]
    col_sum = np.sum(roi > 0, axis=0)
    min_votes = max(14, int(roi.shape[0] * 0.14))

    mid = BEV_W // 2
    left_candidates = np.where(col_sum[: mid - 45] >= min_votes)[0]
    right_candidates = np.where(col_sum[mid + 45 :] >= min_votes)[0]

    left_edge = None
    right_edge = None

    if left_candidates.size > 0:
        # Take the strongest edge cluster on the left side (outermost painted edge line)
        best_idx = int(left_candidates[np.argmax(col_sum[left_candidates])])
        # Reject center dashed line if it drifted too close
        if best_idx < mid - 55:
            left_edge = best_idx

    if right_candidates.size > 0:
        rc = right_candidates + (mid + 45)
        best_idx = int(rc[np.argmax(col_sum[rc])])
        if best_idx > mid + 55:
            right_edge = best_idx

    return left_edge, right_edge


def _detect_canny_edges_bev(bev_gray: np.ndarray, valid_fov: np.ndarray) -> np.ndarray:
    """Detect road boundary candidates in BEV space using CLAHE + adaptive Canny Edge Detection."""
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    enhanced = clahe.apply(bev_gray)
    blurred = cv2.GaussianBlur(enhanced, (5, 5), 0)

    valid_pixels = blurred[valid_fov > 0]
    if valid_pixels.size > 0:
        med = float(np.median(valid_pixels))
        otsu_val, _ = cv2.threshold(valid_pixels, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        ref = 0.55 * med + 0.45 * float(otsu_val)
    else:
        ref = 100.0

    sigma = 0.33
    low_thresh = int(max(25, (1.0 - sigma) * ref))
    high_thresh = int(min(225, max(low_thresh + 30, (1.0 + sigma) * ref)))

    edges = cv2.Canny(blurred, low_thresh, high_thresh)
    # Erode valid FOV slightly so the black perspective-warp border does not trigger false edges
    eroded_fov = cv2.erode(valid_fov, np.ones((9, 9), np.uint8))
    return cv2.bitwise_and(edges, eroded_fov)


def _close_canny_edges(edges: np.ndarray) -> np.ndarray:
    """Apply gentle morphological closing to bridge broken road boundary segments without flooding texture."""
    k_vert = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 7))
    k_iso = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, k_vert)
    closed = cv2.morphologyEx(closed, cv2.MORPH_CLOSE, k_iso)
    return closed


def _extract_primary_road_contour_mask(road_mask: np.ndarray) -> np.ndarray:
    """Select the continuous road-surface contour anchored in the bottom-center driving region."""
    contours, _ = cv2.findContours(road_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return road_mask

    anchor_x = float(BEV_W * 0.5)
    anchor_y = float(BEV_H * 0.85)
    best_contour = None
    best_score = -1.0

    for cnt in contours:
        area = float(cv2.contourArea(cnt))
        if area < BEV_W * BEV_H * 0.03:
            continue
        x, y, cw, ch = cv2.boundingRect(cnt)
        # Prefer large contours that reach into the bottom driving zone and contain/touch center
        dist = abs(cv2.pointPolygonTest(cnt, (anchor_x, anchor_y), True))
        inside_bonus = 2.0 if cv2.pointPolygonTest(cnt, (anchor_x, anchor_y), False) >= 0 else 1.0
        bottom_bonus = 1.4 if (y + ch) >= int(BEV_H * 0.72) else 0.7
        proximity = 1.0 / (1.0 + dist / 80.0)
        score = area * inside_bonus * bottom_bonus * proximity
        if score > best_score:
            best_score = score
            best_contour = cnt

    if best_contour is None:
        best_contour = max(contours, key=cv2.contourArea)

    filtered = np.zeros_like(road_mask)
    cv2.drawContours(filtered, [best_contour], -1, 255, thickness=cv2.FILLED)
    return filtered


def _refine_x_with_canny(
    edge_row: np.ndarray, approx_x: int, search_radius_px: int, prefer_outer_dir: int = 0
) -> Optional[int]:
    """Snap an approximate road boundary x-coordinate to a closed Canny edge pixel.

    prefer_outer_dir: -1 prefers leftmost (outer left edge), +1 prefers rightmost (outer right edge).
    """
    lo = max(0, approx_x - search_radius_px)
    hi = min(len(edge_row), approx_x + search_radius_px + 1)
    hits = np.where(edge_row[lo:hi] > 0)[0]
    if hits.size == 0:
        return None
    hit_xs = lo + hits
    if prefer_outer_dir < 0:
        return int(hit_xs[0])
    if prefer_outer_dir > 0:
        return int(hit_xs[-1])
    best_idx = int(np.argmin(np.abs(hit_xs - approx_x)))
    return int(hit_xs[best_idx])


def _fit_smooth_curve_x(
    ys: np.ndarray, xs: np.ndarray, y_samples: np.ndarray
) -> np.ndarray:
    """Fit a smooth curved road boundary x(y) using 2nd-order polynomial (with linear fallback)."""
    if len(ys) < 6:
        med_x = float(np.median(xs)) if len(xs) > 0 else float(BEV_W // 2)
        return np.full_like(y_samples, med_x, dtype=np.float32)

    y_span = float(np.max(ys) - np.min(ys))
    x_min_obs = float(np.min(xs))
    x_max_obs = float(np.max(xs))

    # Try quadratic fit only when observations span enough vertical road distance
    if len(ys) >= 18 and y_span >= BEV_H * 0.25:
        coeffs_q = np.polyfit(ys, xs, deg=2)
        pred_q = np.polyval(coeffs_q, y_samples)
        # Guard against unstable curvature overshoot outside the observed x band
        margin = max(45.0, (x_max_obs - x_min_obs) * 0.65)
        if np.all(pred_q >= x_min_obs - margin) and np.all(pred_q <= x_max_obs + margin):
            return np.clip(pred_q, 0.0, float(BEV_W - 1)).astype(np.float32)

    coeffs_l = np.polyfit(ys, xs, deg=1)
    pred_l = np.polyval(coeffs_l, y_samples)
    return np.clip(pred_l, 0.0, float(BEV_W - 1)).astype(np.float32)


def compute_path_length_m(
    centerline_pts_px: np.ndarray,
    meters_per_px_x: float,
    meters_per_px_z: float,
) -> float:
    """Calculate curved road path length in metres from ordered BEV centerline points.

    Uses the discrete arc-length formula:
        L = sum(sqrt(((x_{i+1} - x_i) * s_x)^2 + ((y_{i+1} - y_i) * s_z)^2))
    """
    pts = np.asarray(centerline_pts_px, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 2:
        return 0.0
    dx_m = np.diff(pts[:, 0]) * float(meters_per_px_x)
    dz_m = np.diff(pts[:, 1]) * float(meters_per_px_z)
    segment_lengths_m = np.sqrt(dx_m * dx_m + dz_m * dz_m)
    return round(float(np.sum(segment_lengths_m)), 2)


def estimate_carriageway_width(
    frame: np.ndarray,
    calibration: CameraCalibration,
    debug_output: Optional[dict] = None,
) -> WidthMeasurement:
    h, w = frame.shape[:2]
    geom = build_bev_geometry(w, h, calibration)

    bev = cv2.warpPerspective(frame, geom.h_mat, (BEV_W, BEV_H))
    bev_hsv = cv2.cvtColor(bev, cv2.COLOR_BGR2HSV)
    bev_gray = cv2.cvtColor(bev, cv2.COLOR_BGR2GRAY)

    valid_fov = (bev_gray > 5).astype(np.uint8) * 255
    canny_edges = _detect_canny_edges_bev(bev_gray, valid_fov)
    canny_closed = _close_canny_edges(canny_edges)
    raw_asphalt_mask = _segment_asphalt_mask(bev)

    # Extract the continuous primary road-surface contour anchored at bottom-center
    road_mask = _extract_primary_road_contour_mask(raw_asphalt_mask)

    # Scan bottom-up across nearly the full BEV height so curved roads are tracked continuously
    y_start = int(BEV_H * 0.08)
    y_end = int(BEV_H * 0.98)

    row_widths_px = []
    left_xs = []
    right_xs = []
    row_ys = []
    curr_cx = BEV_W // 2

    # Bound plausible pixel span to 2.2m .. 10.5m
    min_span_px = int(2.2 / geom.meters_per_px_x)
    max_span_px = int(10.5 / geom.meters_per_px_x)
    canny_snap_radius = max(5, int(0.32 / geom.meters_per_px_x))

    for row_y in range(y_end, y_start - 1, -1):
        row = road_mask[row_y]
        # Track the road centroid from the previous row to follow curves
        if row[curr_cx] == 0:
            win_l = max(0, curr_cx - 64)
            win_r = min(BEV_W, curr_cx + 64)
            window = np.where(row[win_l:win_r] > 0)[0]
            if window.size == 0:
                continue
            center = win_l + int(window[len(window) // 2])
        else:
            center = curr_cx

        # Walk outward allowing small cracks/pothole holes (<= 16px) inside the continuous contour
        lx = center
        gap = 0
        while lx > 4:
            if row[lx - 1] > 0:
                gap = 0
                lx -= 1
            else:
                gap += 1
                if gap > 16:
                    lx += gap - 1
                    break
                lx -= 1

        rx = center
        gap = 0
        while rx < BEV_W - 5:
            if row[rx + 1] > 0:
                gap = 0
                rx += 1
            else:
                gap += 1
                if gap > 16:
                    rx -= gap - 1
                    break
                rx += 1

        # Refine approximate outer boundary using closed Canny edges (outermost in small band)
        edge_row = canny_closed[row_y]
        snapped_l = _refine_x_with_canny(edge_row, lx, canny_snap_radius, prefer_outer_dir=-1)
        snapped_r = _refine_x_with_canny(edge_row, rx, canny_snap_radius, prefer_outer_dir=1)
        if snapped_l is not None and snapped_l < center - min_span_px // 3:
            lx = snapped_l
        if snapped_r is not None and snapped_r > center + min_span_px // 3:
            rx = snapped_r

        span = rx - lx
        if min_span_px <= span <= max_span_px:
            left_xs.append(lx)
            right_xs.append(rx)
            row_ys.append(row_y)
            row_widths_px.append(span)
            # Smoothly update center to follow curved road geometry
            curr_cx = int(round(0.7 * curr_cx + 0.3 * (0.5 * (lx + rx))))
            curr_cx = max(12, min(BEV_W - 13, curr_cx))

    y_samples = np.linspace(float(y_start), float(y_end), 20, dtype=np.float32)

    if len(row_widths_px) >= 12:
        med_left = int(np.median(left_xs))
        med_right = int(np.median(right_xs))
        med_width_px = float(np.median(row_widths_px))
        ys_arr = np.asarray(row_ys, dtype=np.float32)
        left_curve_x = _fit_smooth_curve_x(ys_arr, np.asarray(left_xs, dtype=np.float32), y_samples)
        right_curve_x = _fit_smooth_curve_x(ys_arr, np.asarray(right_xs, dtype=np.float32), y_samples)
    else:
        contours, _ = cv2.findContours(road_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest = max(contours, key=cv2.contourArea)
            x, _, cw, _ = cv2.boundingRect(largest)
            med_left, med_right = x, x + cw
            med_width_px = float(max(min_span_px, min(max_span_px, cw)))
        else:
            med_left, med_right = 135, 345
            med_width_px = 210.0
        left_curve_x = np.full_like(y_samples, float(med_left))
        right_curve_x = np.full_like(y_samples, float(med_right))

    # Refine edges gently if strong painted white edge lines exist outside/near the asphalt boundary
    lane_l, lane_r = _find_edge_lines_in_bev(bev_gray, bev_hsv)
    if lane_l is not None and abs(lane_l - med_left) < int(1.6 / geom.meters_per_px_x):
        shift_l = float(lane_l - med_left)
        med_left = lane_l
        left_curve_x = np.clip(left_curve_x + shift_l, 0.0, float(BEV_W - 1))
    if lane_r is not None and abs(lane_r - med_right) < int(1.6 / geom.meters_per_px_x):
        shift_r = float(lane_r - med_right)
        med_right = lane_r
        right_curve_x = np.clip(right_curve_x + shift_r, 0.0, float(BEV_W - 1))

    if med_right > med_left + min_span_px:
        med_width_px = float(med_right - med_left)

    raw_width_m = med_width_px * geom.meters_per_px_x
    # Realistic Indian rural / semi-urban carriageway bounds (2.4m - 10.5m)
    width_m = round(max(2.4, min(10.5, raw_width_m)), 2)

    # Compute curved centerline in BEV space and integrate its metric arc length
    center_curve_x = 0.5 * (left_curve_x + right_curve_x)
    bev_left_pts = np.column_stack([left_curve_x, y_samples]).astype(np.float32)
    bev_right_pts = np.column_stack([right_curve_x, y_samples]).astype(np.float32)
    bev_center_pts = np.column_stack([center_curve_x, y_samples]).astype(np.float32)

    visible_road_length_m = compute_path_length_m(
        bev_center_pts,
        geom.meters_per_px_x,
        geom.meters_per_px_z,
    )

    # Project curved BEV boundaries and centerline back into original camera view
    orig_left = cv2.perspectiveTransform(bev_left_pts[None, :, :], geom.h_inv)[0].astype(np.int32)
    orig_right = cv2.perspectiveTransform(bev_right_pts[None, :, :], geom.h_inv)[0].astype(np.int32)
    orig_center = cv2.perspectiveTransform(bev_center_pts[None, :, :], geom.h_inv)[0].astype(np.int32)

    orig_left[:, 0] = np.clip(orig_left[:, 0], 0, w - 1)
    orig_left[:, 1] = np.clip(orig_left[:, 1], 0, h - 1)
    orig_right[:, 0] = np.clip(orig_right[:, 0], 0, w - 1)
    orig_right[:, 1] = np.clip(orig_right[:, 1], 0, h - 1)
    orig_center[:, 0] = np.clip(orig_center[:, 0], 0, w - 1)
    orig_center[:, 1] = np.clip(orig_center[:, 1], 0, h - 1)

    bev_vis = bev.copy()
    cv2.polylines(bev_vis, [bev_left_pts.astype(np.int32)], False, (0, 230, 118), 3)
    cv2.polylines(bev_vis, [bev_right_pts.astype(np.int32)], False, (0, 230, 118), 3)
    cv2.polylines(bev_vis, [bev_center_pts.astype(np.int32)], False, (0, 220, 255), 2)
    cv2.putText(
        bev_vis,
        f"BEV {width_m:.2f}m | {visible_road_length_m:.2f}m",
        (12, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.64,
        (255, 255, 255),
        2,
    )

    if debug_output is not None:
        boundaries_vis = frame.copy()
        poly = np.vstack([orig_left, orig_right[::-1]]).astype(np.int32)
        overlay = boundaries_vis.copy()
        cv2.fillPoly(overlay, [poly], (60, 210, 110))
        cv2.addWeighted(overlay, 0.18, boundaries_vis, 0.82, 0, boundaries_vis)
        cv2.polylines(boundaries_vis, [orig_left], False, (0, 230, 118), 3)
        cv2.polylines(boundaries_vis, [orig_right], False, (0, 230, 118), 3)

        centerline_vis = boundaries_vis.copy()
        cv2.polylines(centerline_vis, [orig_center], False, (0, 220, 255), 4)
        cv2.putText(
            centerline_vis,
            f"Road Length: {visible_road_length_m:.2f} metres",
            (18, 42),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 220, 255),
            3,
            cv2.LINE_AA,
        )

        debug_output["original"] = frame.copy()
        debug_output["canny_edges"] = cv2.cvtColor(canny_edges, cv2.COLOR_GRAY2BGR)
        debug_output["morph_closed"] = cv2.cvtColor(canny_closed, cv2.COLOR_GRAY2BGR)
        debug_output["road_mask"] = cv2.cvtColor(road_mask, cv2.COLOR_GRAY2BGR)
        debug_output["boundaries"] = boundaries_vis
        debug_output["centerline_overlay"] = centerline_vis

    return WidthMeasurement(
        width_m=width_m,
        left_x_px=int(orig_left[-1, 0]),
        right_x_px=int(orig_right[-1, 0]),
        horizon_y_px=geom.horizon_y_px,
        bev_preview=bev_vis,
        left_edge_pts=orig_left,
        right_edge_pts=orig_right,
        centerline_pts=orig_center,
        visible_road_length_m=visible_road_length_m,
    )
