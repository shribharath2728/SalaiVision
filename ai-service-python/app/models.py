from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class TelemetryPoint(BaseModel):
    timestamp_ms: float
    lat: float
    lon: float
    speed_kmh: float = 0.0
    accel_z: float = 9.81


class CameraCalibration(BaseModel):
    mount_height_m: float = Field(default=1.15, gt=0.1, le=4.0)
    pitch_deg: float = Field(default=12.0, ge=1.0, le=75.0)
    focal_length_px: float = Field(default=920.0, gt=50.0, le=5000.0)
    phone_model: Optional[str] = Field(default="generic_smartphone")
    mount_position: Optional[str] = Field(default="two_wheeler_handlebar")
    reference_length_m: Optional[float] = Field(default=None, gt=0.5, le=100000.0)
    reference_width_m: Optional[float] = Field(default=None, gt=0.5, le=30.0)


class WidthProfilePoint(BaseModel):
    frame_index: int
    timestamp_ms: float
    distance_m: float
    lat: float
    lon: float
    width_m: float
    narrowing_alert: bool = False
    drop_pct: float = 0.0
    frame_url: str


class DetectedFeature(BaseModel):
    id: str
    category: str  # "defect" or "asset"
    label: str
    confidence: float
    lat: float
    lon: float
    distance_m: float
    timestamp_ms: float
    accel_z: float
    imu_verified: bool = False
    severity: str = "medium"
    bbox: List[int] = Field(default_factory=list)
    frame_url: str


class DownloadUrls(BaseModel):
    geojson: str
    kml: str
    kmz: str


class SurveyProcessResponse(BaseModel):
    survey_id: str
    road_name: str
    village: str
    panchayat: str
    district: str = "Kanniyakumari"
    start_address: str
    end_address: str
    total_length_m: float
    total_length_km: float
    avg_width_m: float
    min_width_m: float
    max_width_m: float
    narrowing_alerts_count: int
    frames_processed: int
    road_condition: str
    model_used: str
    length_uncertainty_m: Optional[float] = None
    width_uncertainty_m: Optional[float] = None
    estimated_pitch_deg: Optional[float] = None
    pitch_source: Optional[str] = None
    tracking_confidence_pct: Optional[float] = None
    width_profile: List[WidthProfilePoint]
    detected_defects: List[DetectedFeature]
    detected_assets: List[DetectedFeature]
    geojson: Dict[str, Any]
    download_urls: DownloadUrls
