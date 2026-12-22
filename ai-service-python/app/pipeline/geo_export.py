import json
import logging
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import geopandas as gpd
import requests
import simplekml
from shapely.geometry import LineString, Point

from app.models import DetectedFeature, TelemetryPoint, WidthProfilePoint

logger = logging.getLogger(__name__)

# Offline Kanniyakumari rural panchayat lookup for GPS coordinates
_LOCAL_PANCHAYATS = [
    (8.1833, 77.4119, "Nagercoil Rural", "Vadasery Panchayat", "Vadasery - Kottar Link Road"),
    (8.0883, 77.5385, "Kanniyakumari", "Agastheeswaram Panchayat", "Agastheeswaram - Cape Rural Road"),
    (8.2215, 77.3198, "Colachel", "Mandaikadu Panchayat", "Mandaikadu Coastal Feeder Road"),
    (8.3082, 77.2248, "Marthandam", "Kuzhithurai Panchayat", "Kuzhithurai - Kaliyakkavilai Rural Road"),
    (8.2500, 77.4400, "Boothapandi", "Thovalai Panchayat", "Thovalai - Aralvaimozhi Panchayat Road"),
]


def reverse_geocode(lat: float, lon: float) -> Dict[str, str]:
    nearest = min(
        _LOCAL_PANCHAYATS,
        key=lambda row: (row[0] - lat) ** 2 + (row[1] - lon) ** 2,
    )
    _, _, village, panchayat, road_name = nearest
    return {
        "road_name": road_name,
        "village": village,
        "panchayat": panchayat,
        "display_name": f"{road_name}, {village}, {panchayat}, Kanniyakumari, Tamil Nadu",
    }


def _snap_coords_to_roads(telemetry: List[TelemetryPoint]) -> List[Tuple[float, float]]:
    """Snap GPS telemetry trace to actual OpenStreetMap roads via OSRM.

    Tries OSRM Map Matching first (best for real GPS traces), falls back to
    OSRM Route (handles sparse/synthetic traces), and finally falls back to raw
    coordinates if the network or service is unavailable.
    """
    raw_coords = [(p.lon, p.lat) for p in telemetry]
    if len(raw_coords) < 2:
        return [raw_coords[0], (raw_coords[0][0] + 0.0001, raw_coords[0][1])]

    # Downsample if trace is very long so the GET URL stays compact
    max_pts = 90
    if len(telemetry) > max_pts:
        step = (len(telemetry) - 1) / (max_pts - 1)
        sampled = [telemetry[round(i * step)] for i in range(max_pts)]
    else:
        sampled = telemetry

    coord_str = ";".join(f"{p.lon:.6f},{p.lat:.6f}" for p in sampled)
    timestamps = ";".join(str(int(round(p.timestamp_ms / 1000.0))) for p in sampled)
    radiuses = ";".join("35" for _ in sampled)

    # 1. Try OSRM Map Matching (best for actual smartphone GPS traces)
    try:
        match_url = f"https://router.project-osrm.org/match/v1/driving/{coord_str}"
        resp = requests.get(
            match_url,
            params={
                "geometries": "geojson",
                "overview": "full",
                "timestamps": timestamps,
                "radiuses": radiuses,
                "gaps": "ignore",
            },
            timeout=10,
        )
        if resp.ok:
            data = resp.json()
            matchings = data.get("matchings") or []
            if data.get("code") == "Ok" and matchings:
                best_coords: List[Tuple[float, float]] = []
                for m in matchings:
                    geom_coords = (m.get("geometry") or {}).get("coordinates") or []
                    for c in geom_coords:
                        pt = (float(c[0]), float(c[1]))
                        if not best_coords or best_coords[-1] != pt:
                            best_coords.append(pt)
                if len(best_coords) >= 2:
                    logger.info("OSRM map-matching snapped %d telemetry pts -> %d road pts", len(sampled), len(best_coords))
                    return best_coords
    except Exception as exc:
        logger.warning("OSRM map-matching failed: %s", exc)

    # 2. Fallback: OSRM Route between start & end waypoints
    try:
        start, end = sampled[0], sampled[-1]
        route_str = f"{start.lon:.6f},{start.lat:.6f};{end.lon:.6f},{end.lat:.6f}"
        route_url = f"https://router.project-osrm.org/route/v1/driving/{route_str}"
        resp = requests.get(
            route_url,
            params={"geometries": "geojson", "overview": "full"},
            timeout=10,
        )
        if resp.ok:
            data = resp.json()
            routes = data.get("routes") or []
            if data.get("code") == "Ok" and routes:
                geom_coords = (routes[0].get("geometry") or {}).get("coordinates") or []
                snapped = [(float(c[0]), float(c[1])) for c in geom_coords]
                if len(snapped) >= 2:
                    logger.info("OSRM route snapping aligned path -> %d road pts", len(snapped))
                    return snapped
    except Exception as exc:
        logger.warning("OSRM route snapping failed: %s", exc)

    logger.warning("Using raw GPS telemetry coordinates (road snapping unavailable)")
    return raw_coords


def compute_road_length_m(telemetry: List[TelemetryPoint]) -> Tuple[LineString, float]:
    coords = _snap_coords_to_roads(telemetry)
    if len(coords) < 2:
        coords = [coords[0], (coords[0][0] + 0.0001, coords[0][1])]
    line = LineString(coords)
    gdf = gpd.GeoDataFrame({"name": ["centerline"]}, geometry=[line], crs="EPSG:4326")
    # Project to UTM Zone 43N (Kanniyakumari / South Tamil Nadu) for accurate metric length
    gdf_utm = gdf.to_crs("EPSG:32643")
    length_m = float(gdf_utm.geometry.length.iloc[0])
    return line, round(length_m, 2)


def generate_gis_exports(
    survey_id: str,
    survey_dir: Path,
    line: Optional[LineString],
    road_name: str,
    village: str,
    panchayat: str,
    total_length_m: float,
    avg_width_m: float,
    min_width_m: float,
    max_width_m: float,
    road_condition: str,
    width_profile: List[WidthProfilePoint],
    defects: List[DetectedFeature],
    assets: List[DetectedFeature],
) -> Dict[str, Any]:
    survey_dir.mkdir(parents=True, exist_ok=True)
    features: List[Dict[str, Any]] = []
    has_gps = line is not None

    # 1. Road centerline feature (only when GPS coordinates are available)
    if line is not None:
        centerline_feature = {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[round(c[0], 7), round(c[1], 7)] for c in line.coords],
            },
            "properties": {
                "feature_type": "road_centerline",
                "survey_id": survey_id,
                "road_name": road_name,
                "village": village,
                "panchayat": panchayat,
                "district": "Kanniyakumari",
                "total_length_m": total_length_m,
                "total_length_km": round(total_length_m / 1000.0, 3),
                "avg_width_m": avg_width_m,
                "min_width_m": min_width_m,
                "max_width_m": max_width_m,
                "road_condition": road_condition,
                "estimation_mode": "gps_osrm_snapped",
            },
        }
        features.append(centerline_feature)

    # 2. Detected road defects
    if has_gps:
        for d in defects:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [d.lon, d.lat]},
                    "properties": {
                        "feature_type": "defect",
                        "id": d.id,
                        "label": d.label,
                        "confidence": d.confidence,
                        "severity": d.severity,
                        "imu_verified": d.imu_verified,
                        "accel_z": d.accel_z,
                        "distance_m": d.distance_m,
                        "frame_url": d.frame_url,
                    },
                }
            )

    # 3. Detected roadside assets
    if has_gps:
        for a in assets:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [a.lon, a.lat]},
                    "properties": {
                        "feature_type": "asset",
                        "id": a.id,
                        "label": a.label,
                        "confidence": a.confidence,
                        "distance_m": a.distance_m,
                        "frame_url": a.frame_url,
                    },
                }
            )

    # 4. Width narrowing alerts
    if has_gps:
        for wp in width_profile:
            if wp.narrowing_alert:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [wp.lon, wp.lat]},
                        "properties": {
                            "feature_type": "narrowing_alert",
                            "width_m": wp.width_m,
                            "drop_pct": wp.drop_pct,
                            "distance_m": wp.distance_m,
                            "frame_url": wp.frame_url,
                        },
                    }
                )

    geojson_doc = {
        "type": "FeatureCollection",
        "name": f"KKH18_{survey_id}",
        "crs": {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
        },
        "properties": {
            "gps_available": has_gps,
            "estimation_mode": "gps_osrm_snapped" if has_gps else "video_optical_flow",
            "total_length_m": total_length_m,
            "avg_width_m": avg_width_m,
        },
        "features": features,
    }

    geojson_path = survey_dir / f"survey_{survey_id}.geojson"
    geojson_path.write_text(json.dumps(geojson_doc, indent=2), encoding="utf-8")

    # Build KML & KMZ with SimpleKML
    kml = simplekml.Kml(name=f"DRDA Kanniyakumari - {road_name}")

    if line is not None:
        ls = kml.newlinestring(name=road_name)
        ls.coords = [(c[0], c[1]) for c in line.coords]
        ls.description = (
            f"Survey ID: {survey_id}\n"
            f"Panchayat: {panchayat}\n"
            f"Length: {total_length_m:.1f} m\n"
            f"Width (min/avg/max): {min_width_m:.2f} / {avg_width_m:.2f} / {max_width_m:.2f} m\n"
            f"Condition: {road_condition}"
        )
        ls.style.linestyle.width = 5
        ls.style.linestyle.color = (
            simplekml.Color.green
            if road_condition == "Good"
            else simplekml.Color.orange
            if road_condition == "Fair"
            else simplekml.Color.red
        )

    if has_gps:
        defect_folder = kml.newfolder(name="Road Defects")
        for d in defects:
            pt = defect_folder.newpoint(
                name=f"{d.label.upper()} ({d.confidence:.0%})",
                coords=[(d.lon, d.lat)],
            )
            pt.description = (
                f"Severity: {d.severity}\n"
                f"Distance: {d.distance_m:.1f} m\n"
                f"IMU Accel-Z: {d.accel_z:.2f} m/s²\n"
                f"IMU Verified: {'Yes' if d.imu_verified else 'No'}"
            )
            pt.style.iconstyle.color = simplekml.Color.red
            pt.style.iconstyle.icon.href = (
                "http://maps.google.com/mapfiles/kml/shapes/caution.png"
            )

        asset_folder = kml.newfolder(name="Roadside Assets")
        for a in assets:
            pt = asset_folder.newpoint(
                name=f"{a.label.replace('_', ' ').title()}",
                coords=[(a.lon, a.lat)],
            )
            pt.description = (
                f"Confidence: {a.confidence:.0%}\n"
                f"Distance: {a.distance_m:.1f} m"
            )
            pt.style.iconstyle.color = simplekml.Color.blue
            pt.style.iconstyle.icon.href = (
                "http://maps.google.com/mapfiles/kml/shapes/placemark_circle.png"
            )

        alert_folder = kml.newfolder(name="Width Narrowing Alerts")
        for wp in width_profile:
            if wp.narrowing_alert:
                pt = alert_folder.newpoint(
                    name=f"Narrowing -{wp.drop_pct:.1f}% ({wp.width_m:.2f}m)",
                    coords=[(wp.lon, wp.lat)],
                )
                pt.description = f"Carriageway width dropped to {wp.width_m:.2f} m at {wp.distance_m:.1f} m"
                pt.style.iconstyle.color = simplekml.Color.yellow
                pt.style.iconstyle.icon.href = (
                    "http://maps.google.com/mapfiles/kml/shapes/triangle.png"
                )

    kml_path = survey_dir / f"survey_{survey_id}.kml"
    kml.save(str(kml_path))

    kmz_path = survey_dir / f"survey_{survey_id}.kmz"
    with zipfile.ZipFile(kmz_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(kml_path, arcname="doc.kml")

    return geojson_doc
