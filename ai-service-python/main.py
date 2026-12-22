import json
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from app.camera_presets import (
    MOUNT_POSITION_PRESETS,
    PHONE_CAMERA_PRESETS,
    get_mount_preset,
)
from app.config import OUTPUTS_DIR
from app.models import CameraCalibration, SurveyProcessResponse, TelemetryPoint
from app.pipeline.processor import get_detector_info, process_survey

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_SURVEY_ID_RE = re.compile(r"^[a-f0-9]{10,32}$")
_ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
_DEFAULT_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]
_ENV_ORIGINS = os.getenv("ALLOWED_ORIGINS", "")
ALLOWED_ORIGINS = (
    [o.strip() for o in _ENV_ORIGINS.split(",") if o.strip() and o.strip() != "*"]
    if _ENV_ORIGINS
    else _DEFAULT_ORIGINS
)

app = FastAPI(
    title="Smartphone Road Survey AI Service",
    description="OpenCV + YOLOv8 + GeoPandas processing engine",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")


def _validate_survey_id(survey_id: str) -> Path:
    sid = (survey_id or "").strip()
    if not _SURVEY_ID_RE.match(sid):
        raise HTTPException(status_code=400, detail="Invalid survey_id format.")
    root = OUTPUTS_DIR.resolve()
    target = (root / sid).resolve()
    if not target.is_relative_to(root) or target == root:
        raise HTTPException(status_code=400, detail="Invalid survey path.")
    return target


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "kkh18-ai-service-python",
        **get_detector_info(),
    }


@app.get("/api/v1/camera-presets")
def camera_presets() -> dict:
    return {
        "phone_models": PHONE_CAMERA_PRESETS,
        "mount_positions": MOUNT_POSITION_PRESETS,
    }


@app.post("/api/v1/process-survey", response_model=SurveyProcessResponse)
async def process_survey_endpoint(
    video_file: UploadFile = File(...),
    telemetry_json: Optional[UploadFile] = File(None),
    mount_height_m: Optional[float] = Form(None),
    pitch_deg: Optional[float] = Form(None),
    focal_length_px: float = Form(920.0),
    phone_model: Optional[str] = Form("generic_smartphone"),
    mount_position: Optional[str] = Form("two_wheeler_handlebar"),
    reference_length_m: Optional[float] = Form(None),
    reference_width_m: Optional[float] = Form(None),
) -> SurveyProcessResponse:
    suffix = Path(video_file.filename or "survey.mp4").suffix.lower() or ".mp4"
    if suffix not in _ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{suffix}'. Allowed: {', '.join(sorted(_ALLOWED_VIDEO_EXTENSIONS))}.",
        )

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_vid:
        shutil.copyfileobj(video_file.file, tmp_vid)
        temp_video_path = Path(tmp_vid.name)

    try:
        telemetry_points: Optional[List[TelemetryPoint]] = None
        if telemetry_json is not None:
            raw_bytes = await telemetry_json.read()
            if raw_bytes.strip():
                try:
                    parsed_json = json.loads(raw_bytes.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise HTTPException(
                        status_code=400,
                        detail=f"telemetry_json is not valid UTF-8 JSON: {exc}",
                    ) from exc
                if not isinstance(parsed_json, list):
                    raise HTTPException(
                        status_code=400,
                        detail="telemetry_json must be a JSON array of telemetry readings.",
                    )
                telemetry_points = [TelemetryPoint(**item) for item in parsed_json]

        mount_preset = get_mount_preset(mount_position)
        resolved_height = (
            mount_height_m
            if mount_height_m is not None
            else (mount_preset["mount_height_m"] if mount_preset else 1.15)
        )
        resolved_pitch = (
            pitch_deg
            if pitch_deg is not None
            else (mount_preset["pitch_deg"] if mount_preset else 12.0)
        )

        calibration = CameraCalibration(
            mount_height_m=resolved_height,
            pitch_deg=resolved_pitch,
            focal_length_px=focal_length_px,
            phone_model=phone_model or "generic_smartphone",
            mount_position=mount_position or "two_wheeler_handlebar",
            reference_length_m=reference_length_m,
            reference_width_m=reference_width_m,
        )
        result = await run_in_threadpool(
            process_survey,
            str(temp_video_path),
            telemetry_points,
            calibration,
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Survey processing failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        if temp_video_path.exists():
            temp_video_path.unlink(missing_ok=True)


@app.get("/api/v1/surveys/{survey_id}/export/{fmt}")
def download_export(survey_id: str, fmt: str):
    survey_dir = _validate_survey_id(survey_id)
    normalized = fmt.lower().strip()
    media_types = {
        "geojson": "application/geo+json",
        "kml": "application/vnd.google-earth.kml+xml",
        "kmz": "application/vnd.google-earth.kmz",
    }
    if normalized not in media_types:
        raise HTTPException(
            status_code=400,
            detail="Unsupported format. Use geojson, kml, or kmz.",
        )

    file_path = (survey_dir / f"survey_{survey_id.strip()}.{normalized}").resolve()
    if not file_path.is_relative_to(survey_dir) or not file_path.exists():
        raise HTTPException(status_code=404, detail="Export file not found.")

    return FileResponse(
        path=str(file_path),
        media_type=media_types[normalized],
        filename=file_path.name,
    )


@app.delete("/api/v1/surveys/{survey_id}")
def delete_survey_outputs(survey_id: str) -> dict:
    survey_dir = _validate_survey_id(survey_id)
    if survey_dir.exists():
        shutil.rmtree(survey_dir)
        return {"deleted": True, "survey_id": survey_id.strip()}
    return {"deleted": False, "survey_id": survey_id.strip()}
