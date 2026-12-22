"""Generate valid mock telemetry.json and synthetic road survey MP4 for KKH-18 testing."""
import json
import math
from pathlib import Path

import cv2
import numpy as np

OUT_DIR = Path(__file__).resolve().parent
DURATION_SEC = 12
FPS = 10
WIDTH, HEIGHT = 640, 360

# Vadasery -> Kottar Link Road corridor (Kanniyakumari, Tamil Nadu)
START_LAT, START_LON = 8.1833, 77.4119
END_LAT, END_LON = 8.1893, 77.4210


def generate_telemetry() -> list:
    records = []
    # Intentional IMU vertical acceleration spikes at pothole/edge-failure moments
    spike_seconds = {3, 7, 10}
    for sec in range(DURATION_SEC + 1):
        t = sec / DURATION_SEC
        lat = round(START_LAT + (END_LAT - START_LAT) * t, 6)
        lon = round(START_LON + (END_LON - START_LON) * t, 6)
        speed = round(25.0 - (3.5 if sec in spike_seconds else 0.0) + math.sin(sec) * 1.4, 2)
        accel_z = round(15.2 if sec in spike_seconds else 9.81 + math.sin(sec * 1.7) * 0.25, 2)
        records.append(
            {
                "timestamp_ms": sec * 1000,
                "lat": lat,
                "lon": lon,
                "speed_kmh": speed,
                "accel_z": accel_z,
            }
        )
    telemetry_path = OUT_DIR / "telemetry.json"
    telemetry_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    print(f"Created {telemetry_path} ({len(records)} telemetry points)")
    return records


def generate_video() -> Path:
    video_path = OUT_DIR / "sample_road_survey.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(video_path), fourcc, FPS, (WIDTH, HEIGHT))
    if not writer.isOpened():
        raise RuntimeError("Failed to open OpenCV VideoWriter for sample_road_survey.mp4")

    total_frames = DURATION_SEC * FPS
    horizon_y = int(HEIGHT * 0.44)

    for idx in range(total_frames):
        sec = idx / FPS
        frame = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)

        # Sky & rural Kanniyakumari greenery background
        frame[:horizon_y, :] = (218, 198, 170)  # warm sky
        frame[horizon_y:, :] = (76, 122, 68)    # lush shoulder grass

        # Subtle carriageway width variation + sudden narrowing around sec 3..4 and 7..8
        narrow_factor = 1.0
        if 2.7 <= sec <= 4.1:
            narrow_factor = 0.72
        elif 6.7 <= sec <= 8.2:
            narrow_factor = 0.66

        top_half = int(42 * narrow_factor)
        bot_half = int(235 * narrow_factor)
        cx = WIDTH // 2

        road_poly = np.array(
            [
                [cx - top_half, horizon_y],
                [cx + top_half, horizon_y],
                [cx + bot_half, HEIGHT - 1],
                [cx - bot_half, HEIGHT - 1],
            ],
            dtype=np.int32,
        )
        # Drivable asphalt road surface (low saturation gray)
        cv2.fillPoly(frame, [road_poly], (88, 90, 92))
        cv2.polylines(frame, [road_poly[:2]], False, (220, 220, 220), 2)
        cv2.line(frame, tuple(road_poly[0]), tuple(road_poly[3]), (235, 235, 235), 4)
        cv2.line(frame, tuple(road_poly[1]), tuple(road_poly[2]), (235, 235, 235), 4)

        # Moving dashed centerline
        phase = (idx * 8) % 60
        for d in range(phase, HEIGHT - horizon_y, 60):
            y1 = horizon_y + d
            y2 = min(HEIGHT - 1, y1 + 24)
            cv2.line(frame, (cx, y1), (cx, y2), (240, 240, 240), 2)

        # Road defect: pothole synced with accel_z spikes (sec 3 and sec 7)
        if 2.8 <= sec <= 3.6 or 6.8 <= sec <= 7.6:
            py = int(HEIGHT * 0.74)
            cv2.ellipse(frame, (cx - 18, py), (36, 18), 8, 0, 360, (24, 24, 26), -1)
            cv2.ellipse(frame, (cx - 18, py), (38, 20), 8, 0, 360, (48, 48, 52), 2)

        # Road defect: waterlogging around sec 5..6
        if 4.9 <= sec <= 6.2:
            wy = int(HEIGHT * 0.70)
            cv2.ellipse(frame, (cx + 25, wy), (58, 24), -4, 0, 360, (195, 130, 35), -1)

        # Roadside asset: yellow signboard around sec 1.5..2.5
        if 1.3 <= sec <= 2.6:
            cv2.line(frame, (86, horizon_y - 10), (86, horizon_y + 42), (160, 160, 160), 4)
            cv2.rectangle(frame, (64, horizon_y - 52), (108, horizon_y - 12), (20, 210, 245), -1)
            cv2.rectangle(frame, (64, horizon_y - 52), (108, horizon_y - 12), (40, 40, 40), 2)

        # Roadside asset: streetlight around sec 0.4..1.2 and sec 8.5..9.5
        if 0.3 <= sec <= 1.2 or 8.5 <= sec <= 9.6:
            px = WIDTH - 80
            cv2.line(frame, (px, 42), (px, horizon_y + 50), (140, 140, 145), 4)
            cv2.circle(frame, (px - 10, 44), 14, (245, 250, 255), -1)

        # Roadside asset: orange culvert marker around sec 7.8..8.8
        if 7.8 <= sec <= 8.8:
            cv2.rectangle(frame, (55, horizon_y + 45), (95, horizon_y + 92), (20, 120, 235), -1)

        # Roadside asset: green bus stop shelter around sec 9.5..11.2
        if 9.5 <= sec <= 11.2:
            cv2.rectangle(frame, (WIDTH - 165, horizon_y - 55), (WIDTH - 35, horizon_y + 5), (50, 160, 60), -1)
            cv2.line(frame, (WIDTH - 155, horizon_y + 5), (WIDTH - 155, horizon_y + 45), (90, 90, 90), 4)
            cv2.line(frame, (WIDTH - 45, horizon_y + 5), (WIDTH - 45, horizon_y + 45), (90, 90, 90), 4)

        cv2.putText(
            frame,
            f"DRDA Kanniyakumari Demo Feed | t={sec:.1f}s",
            (12, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (30, 40, 55),
            2,
        )
        writer.write(frame)

    writer.release()
    print(f"Created {video_path} ({total_frames} frames @ {FPS} FPS)")
    return video_path


if __name__ == "__main__":
    generate_telemetry()
    generate_video()
