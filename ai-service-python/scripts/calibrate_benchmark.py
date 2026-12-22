"""Benchmark road length, width, auto-pitch, and tracking confidence on any survey video or photo.

Usage:
    python scripts/calibrate_benchmark.py path/to/video.mp4 [--gt-length-m 100] [--gt-width-m 4.5]
    python scripts/calibrate_benchmark.py path/to/road.jpg [--reference-width-m 3.75] [--reference-length-m 18.0]
"""
import argparse
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.models import CameraCalibration
from app.pipeline.calibration_auto import estimate_auto_pitch
from app.pipeline.frame_sync import extract_frames_video_only_with_diagnostics
from app.pipeline.width_estimator import estimate_carriageway_width

_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _save_debug_stages(debug_output: dict, debug_dir: str) -> Path:
    out_dir = Path(debug_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stages = [
        ("original", "1. Original Photograph"),
        ("canny_edges", "2. Adaptive Canny Edges (BEV)"),
        ("morph_closed", "3. Morphological Closing (BEV)"),
        ("road_mask", "4. Road-Region Mask (BEV)"),
        ("boundaries", "5. Extracted Road Boundaries"),
        ("centerline_overlay", "6. Final Centreline Overlay"),
    ]
    tiles = []
    tile_w, tile_h = 480, 270
    for key, title in stages:
        img = debug_output.get(key)
        if img is None:
            continue
        cv2.imwrite(str(out_dir / f"{key}.jpg"), img)
        tile = cv2.resize(img, (tile_w, tile_h))
        cv2.rectangle(tile, (0, 0), (tile_w, 28), (20, 28, 38), -1)
        cv2.putText(
            tile, title, (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.56, (255, 255, 255), 1, cv2.LINE_AA
        )
        tiles.append(tile)

    if len(tiles) == 6:
        top_row = np.hstack(tiles[:3])
        bot_row = np.hstack(tiles[3:])
        grid = np.vstack([top_row, bot_row])
        grid_path = out_dir / "debug_grid.jpg"
        cv2.imwrite(str(grid_path), grid)
        print(f"Debug stages saved to: {out_dir} (grid: {grid_path})")
        return grid_path
    return out_dir


def measure_photo(
    image_path: str,
    phone_model: str = "generic_smartphone",
    mount_height_m: float = 1.15,
    pitch_deg: float = 6.5,
    reference_width_m: float | None = None,
    reference_length_m: float | None = None,
    debug_dir: str | None = None,
) -> dict:
    frame = cv2.imread(image_path)
    if frame is None:
        raise ValueError(f"Unable to read image file: {image_path}")

    cal = CameraCalibration(
        mount_height_m=mount_height_m,
        pitch_deg=pitch_deg,
        focal_length_px=920.0,
        phone_model=phone_model,
        reference_width_m=reference_width_m,
        reference_length_m=reference_length_m,
    )
    debug_output: dict | None = {} if debug_dir else None
    wm = estimate_carriageway_width(frame, cal, debug_output=debug_output)
    length_m = wm.visible_road_length_m
    if reference_length_m is not None and length_m > 0:
        length_m = round(float(reference_length_m), 2)
    elif reference_width_m is not None and wm.width_m > 0:
        scale = float(reference_width_m) / wm.width_m
        length_m = round(length_m * scale, 2)

    if debug_dir and debug_output:
        _save_debug_stages(debug_output, debug_dir)

    if reference_width_m is None and reference_length_m is None:
        print(
            "Warning: Single uncalibrated photograph lacks absolute scale reference; "
            "length is estimated from camera geometry (mount_height_m, pitch_deg, phone_model)."
        )
    print(f"Road Length: {length_m:.2f} metres")
    return {
        "image": Path(image_path).name,
        "road_length_m": length_m,
        "estimated_width_m": wm.width_m,
    }


def benchmark_video(
    video_path: str,
    phone_model: str = "generic_smartphone",
    mount_height_m: float = 1.15,
    pitch_deg: float = 6.5,
    gt_length_m: float | None = None,
    gt_width_m: float | None = None,
) -> dict:
    cal = CameraCalibration(
        mount_height_m=mount_height_m,
        pitch_deg=pitch_deg,
        focal_length_px=920.0,
        phone_model=phone_model,
    )
    auto_p = estimate_auto_pitch(video_path, cal)
    eff_cal = cal.model_copy(update={"pitch_deg": auto_p.pitch_deg})

    synced, _, diag = extract_frames_video_only_with_diagnostics(video_path, eff_cal, target_fps=2.0)
    raw_widths = [estimate_carriageway_width(sf.image, eff_cal).width_m for sf in synced]
    smooth_widths = [
        round(float(np.median(raw_widths[max(0, i - 1) : min(len(raw_widths), i + 2)])), 2)
        for i in range(len(raw_widths))
    ]
    total_len = synced[-1].distance_m
    total_steps = max(1, diag.flow_steps_ok + diag.flow_steps_failed)
    track_pct = round(100.0 * diag.flow_steps_ok / total_steps, 1)

    result = {
        "video": Path(video_path).name,
        "ai_frames": len(synced),
        "flow_steps_ok": diag.flow_steps_ok,
        "flow_steps_failed": diag.flow_steps_failed,
        "tracking_confidence_pct": track_pct,
        "auto_pitch_deg": auto_p.pitch_deg,
        "pitch_source": auto_p.source,
        "pitch_unc_deg": auto_p.pitch_uncertainty_deg,
        "pitch_samples": f"{auto_p.valid_samples}/{auto_p.total_samples}",
        "length_m": round(total_len, 2),
        "raw_width_std": round(float(np.std(raw_widths)), 2),
        "smooth_width_avg": round(float(np.mean(smooth_widths)), 2),
        "smooth_width_std": round(float(np.std(smooth_widths)), 2),
    }

    print(f"=== {result['video']} ===")
    print(f"  AI frames (2 FPS): {result['ai_frames']} | Odometry steps: {diag.flow_steps_ok} ok / {diag.flow_steps_failed} fail ({track_pct}%)")
    print(f"  Pitch: {auto_p.pitch_deg:.2f} deg +/- {auto_p.pitch_uncertainty_deg:.2f} deg ({auto_p.source}, {result['pitch_samples']} valid)")
    print(f"Road Length: {result['length_m']:.2f} metres")
    print(f"  Width:  avg {result['smooth_width_avg']:.2f} m | raw std {result['raw_width_std']:.2f} m -> smoothed std {result['smooth_width_std']:.2f} m" + (f" (err: {((result['smooth_width_avg'] - gt_width_m) / gt_width_m) * 100:+.1f}%)" if gt_width_m else ""))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("media", help="Path to survey MP4 video or road photograph")
    parser.add_argument("--phone-model", default="generic_smartphone")
    parser.add_argument("--mount-height-m", type=float, default=1.15)
    parser.add_argument("--pitch-deg", type=float, default=6.5)
    parser.add_argument("--gt-length-m", type=float, default=None)
    parser.add_argument("--gt-width-m", type=float, default=None)
    parser.add_argument("--reference-width-m", type=float, default=None)
    parser.add_argument("--reference-length-m", type=float, default=None)
    parser.add_argument("--debug-dir", default=None, help="Save 6-stage debug images and grid")
    args = parser.parse_args()
    if Path(args.media).suffix.lower() in _IMAGE_EXTENSIONS:
        measure_photo(
            args.media,
            phone_model=args.phone_model,
            mount_height_m=args.mount_height_m,
            pitch_deg=args.pitch_deg,
            reference_width_m=args.reference_width_m,
            reference_length_m=args.reference_length_m,
            debug_dir=args.debug_dir,
        )
    else:
        benchmark_video(
            args.media,
            phone_model=args.phone_model,
            mount_height_m=args.mount_height_m,
            pitch_deg=args.pitch_deg,
            gt_length_m=args.gt_length_m,
            gt_width_m=args.gt_width_m,
        )
