# Salai Vision சாலை விஷன்

**AI-Powered Smartphone Road Survey & Curved Road Measurement Platform**

Salai Vision transforms smartphone road videos or single road photographs (with optional GPS/IMU telemetry) into **curved carriageway boundary overlays**, **metric road length estimates**, **width profiles**, **defect & roadside asset inventories**, and GIS-ready **GeoJSON / KML / KMZ / CSV** exports.

---

## Architecture

```mermaid
flowchart LR
    UI["React Dashboard (Vite + Tailwind)\nPort 5173"] -->|REST / Multipart Upload| API["Spring Boot Core Backend\nPort 8080 (H2 / PostgreSQL)"]
    API -->|Video + Telemetry + Calibration| AI["Python AI & OpenCV Service\nPort 8000 (FastAPI + YOLOv8)"]
    AI -->|Annotated Frames + GeoJSON/KML/KMZ| API
    API -->|Survey Data & Exports| UI
```

---

## Repository Structure

```text
.
├── ai-service-python/                # Port 8000 — FastAPI, OpenCV, YOLOv8, GeoPandas, SimpleKML
│   ├── main.py                       # FastAPI entrypoint & REST endpoints
│   ├── requirements.txt              # Python dependencies
│   ├── app/
│   │   ├── camera_presets.py         # Smartphone hFOV & mount presets
│   │   ├── config.py                 # Env configuration (weights, FPS, thresholds)
│   │   ├── models.py                 # Pydantic request/response schemas
│   │   └── pipeline/
│   │       ├── calibration_auto.py   # Auto pitch estimation via optical-flow FOE
│   │       ├── detector.py           # YOLOv8 + OpenCV defect/asset inspector
│   │       ├── frame_sync.py         # GPS sync & curved BEV optical-flow odometry
│   │       ├── geo_export.py         # OSRM road snapping & GeoJSON/KML/KMZ export
│   │       ├── processor.py          # End-to-end survey orchestration & frame HUD
│   │       └── width_estimator.py    # BEV homography, CLAHE + adaptive Canny, contour & curved length
│   └── scripts/
│       └── calibrate_benchmark.py    # Standalone CLI for photo/video length & 6-stage debug grid
├── backend-springboot/               # Port 8080 — Java 17+, Spring Boot 3.x, JPA, H2/PostgreSQL
├── frontend-dashboard/               # Port 5173 — React 18, Vite 6, Tailwind CSS, Recharts, Leaflet
│   ├── public/
│   │   └── salai-vision-logo.png     # Brand logo & favicon
│   └── src/
│       ├── styles/tokens.css         # Terracotta, Golden Yellow, Charcoal & Ivory design tokens
│       └── components/               # Header, StatsCards, ExportBar, InspectionStudio, DetectionsTable, UploadPanel
├── sample_data/
│   └── generate_sample_data.py       # Generates sample_road_survey.mp4 + telemetry.json
└── README.md
```

---

## Prerequisites

- **Python 3.10+** (tested on Python 3.13)
- **Java 17+** & **Maven 3.8+** (tested on Java 21 / Maven 3.9)
- **Node.js 18+** & **npm**

---

## Quick Start (3 Terminals)

### 0. Generate Sample Video & Telemetry *(One-time)*

```powershell
cd sample_data
python -m pip install opencv-python numpy
python generate_sample_data.py
```

Generates `sample_data/telemetry.json` and `sample_data/sample_road_survey.mp4`.

### Terminal 1 — Python AI & OpenCV Service (Port 8000)

```powershell
cd ai-service-python
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- Health check: http://localhost:8000/health
- Interactive API docs: http://localhost:8000/docs

### Terminal 2 — Spring Boot Core Backend (Port 8080)

Runs out-of-the-box with an **H2 in-memory database**:

```powershell
cd backend-springboot
mvn spring-boot:run
```

Optional **PostgreSQL** profile:

```powershell
mvn spring-boot:run -Dspring-boot.run.profiles=postgres
```

- H2 Console: http://localhost:8080/h2-console (`jdbc:h2:mem:drda_kkh18`, user `sa`, empty password)

### Terminal 3 — React Web Dashboard (Port 5173)

```powershell
cd frontend-dashboard
npm.cmd install
npm.cmd run dev
```

*(On macOS/Linux, use `npm install` and `npm run dev`.)*

Open: **http://localhost:5173**

### Production Frontend Build

```powershell
cd frontend-dashboard
npm.cmd run build
```

Output is generated in `frontend-dashboard/dist/`.

---

## Standalone OpenCV Road Measurement CLI

Measure curved road length directly from the command line using `ai-service-python/scripts/calibrate_benchmark.py`.

### Measure a Single Road Photograph (with 6-Stage Debug Grid)

```powershell
cd ai-service-python
.venv\Scripts\python.exe scripts\calibrate_benchmark.py path\to\road.jpg `
  --reference-width-m 3.75 `
  --debug-dir debug_out
```

Outputs **`Road Length: XX.XX metres`** and saves 6 individual stage images plus a combined 2×3 `debug_grid.jpg`:
1. Original Photograph
2. Adaptive Canny Edges (BEV)
3. Morphological Closing (BEV)
4. Road-Region Mask (BEV)
5. Extracted Road Boundaries
6. Final Centreline Overlay

### Benchmark a Survey Video

```powershell
cd ai-service-python
.venv\Scripts\python.exe scripts\calibrate_benchmark.py ..\sample_data\sample_road_survey.mp4 `
  --phone-model generic_smartphone `
  --mount-height-m 1.15 `
  --pitch-deg 6.5
```

### Optional CLI Flags

| Flag | Description | Default |
| :--- | :--- | :--- |
| `--phone-model` | Smartphone hFOV preset ID from `camera_presets.py` | `generic_smartphone` |
| `--mount-height-m` | Camera mount height above ground (m) | `1.15` |
| `--pitch-deg` | Camera downward pitch angle (degrees) | `6.5` |
| `--reference-width-m` | Known road width (m) for scale calibration | `None` |
| `--reference-length-m` | Known visible road length (m) for scale calibration | `None` |
| `--debug-dir` | Save 6-stage debug images + `debug_grid.jpg` | `None` |
| `--gt-length-m` / `--gt-width-m` | Optional ground-truth values for video benchmarking | `None` |

---

## How Road Measurement Works

1. **Perspective Correction (BEV):** `build_bev_geometry()` projects the camera ground plane into a metric Bird's-Eye-View using pinhole camera intrinsics (`phone_model` hFOV, `mount_height_m`, and `pitch_deg`).
2. **Adaptive Canny & Morphological Closing:** Local contrast equalization (`cv2.createCLAHE`), Gaussian blur, blended median/Otsu Canny thresholds, and closing kernels connect broken road edges across shadows and sunlight.
3. **Continuous Road-Region Extraction:** Shadow-tolerant LAB/HSV asphalt segmentation combined with bottom-center-anchored `cv2.findContours` selects the primary visible road surface while rejecting grass and dirt shoulders.
4. **Curved Boundary Tracking:** Bottom-up row scanning tracks the road centroid (`curr_cx`) to follow curves, refining outer boundaries against closed Canny edges and fitting smooth polynomial curves.
5. **Curved Centreline Arc Length:** Integrates metric distance along the curved centreline:
   $$L = \sum_{i=1}^{n-1} \sqrt{\bigl((x_{i+1} - x_i)\cdot s_x\bigr)^2 + \bigl((y_{i+1} - y_i)\cdot s_z\bigr)^2}$$
   Video-only odometry similarly integrates both lateral ($\Delta x \cdot s_x$) and longitudinal ($\Delta y \cdot s_z$) optical-flow displacements.

> **Calibration Note:** A single uncalibrated photograph without camera geometry (`--mount-height-m`, `--pitch-deg`, `--phone-model`) or a known reference distance (`--reference-width-m` / `--reference-length-m`) has monocular scale ambiguity. Single-frame estimates cover only the visible ground plane ahead of the camera.

---

## Key AI Service Endpoints (Port 8000)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service status & loaded detector metadata |
| `GET` | `/api/v1/camera-presets` | Smartphone hFOV & mount height/pitch presets |
| `POST` | `/api/v1/process-survey` | Multipart video (+ optional `telemetry_json`) processing |
| `GET` | `/api/v1/surveys/{survey_id}/export/{fmt}` | Download `geojson`, `kml`, or `kmz` export |
| `DELETE` | `/api/v1/surveys/{survey_id}` | Remove stored survey frames & exports |

---

## UI Brand Palette & Typography

Defined in `frontend-dashboard/src/styles/tokens.css` and `frontend-dashboard/tailwind.config.js`:

| Token | Hex | Role |
| :--- | :--- | :--- |
| Terracotta (`--accent`) | `#C4552D` | Primary actions, active filters, chart stroke |
| Golden Yellow (`--gold`) | `#E5B22A` | Progress bars, reference lines, highlights |
| Charcoal (`--charcoal`) | `#262421` | Primary text, dark preview backdrops |
| Ivory (`--bg-canvas`) | `#FAF6EE` | Warm canvas background (`#FFFDF9` cards) |

Fonts: **Space Grotesk** / **Plus Jakarta Sans** + **Noto Sans Tamil** (loaded via Google Fonts with system fallbacks).

---

## Custom YOLOv8 Weights

Place custom road-damage weights at `ai-service-python/best.pt` (classes: `pothole`, `crack`, `edge_failure`, `waterlogging`, `streetlight`, `culvert`, `drain`, `signboard`, `bus_stop`). If missing or containing invalid labels, the service automatically runs in hybrid mode with `yolov8n.pt` + the built-in OpenCV Road Inspector.

---

## Troubleshooting

- **PowerShell blocks `npm.ps1`:** Use `npm.cmd install` and `npm.cmd run dev`.
- **Port already in use:** Stop existing processes on ports `8000`, `8080`, or `5173` before restarting.
- **No GPS telemetry uploaded:** The AI service automatically switches to video-only BEV optical-flow odometry.
