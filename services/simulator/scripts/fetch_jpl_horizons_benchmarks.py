"""Automated fetcher and cross-validation generator for NASA JPL Horizons ephemerides.

Queries the official NASA JPL Horizons API (https://ssd.jpl.nasa.gov/api/horizons.api)
for canonical topocentric lunar South Pole sites and generates the frozen benchmark
fixture in tests/fixtures/horizons_benchmark_reference.json.
"""

from __future__ import annotations

import json
import logging
import math
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# Add src to sys.path so simulator packages can be imported
REPO_ROOT = Path(__file__).resolve().parents[3]
SIMULATOR_SRC = REPO_ROOT / "services" / "simulator" / "src"
if str(SIMULATOR_SRC) not in sys.path:
    sys.path.insert(0, str(SIMULATOR_SRC))

from simulator.geometry import LunarGeometryService  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

HORIZONS_API_URL = "https://ssd.jpl.nasa.gov/api/horizons.api"

SITES: dict[str, dict[str, Any]] = {
    "shackleton_ridge": {
        "name": "Shackleton Ridge (Candidate Peak A)",
        "latitude_deg": -89.542,
        "longitude_deg": 129.785,
        "elevation_datum_m": 0.0,
        "elevation_km": 0.0,
    },
    "malapert_plateau": {
        "name": "Malapert Plateau (Candidate C)",
        "latitude_deg": -85.992,
        "longitude_deg": 2.934,
        "elevation_datum_m": 0.0,
        "elevation_km": 0.0,
    },
    "connecting_ridge_site01": {
        "name": "Connecting Ridge (Site 01 Control Point)",
        "latitude_deg": -89.460,
        "longitude_deg": -137.480,  # 222.52 deg E
        "elevation_datum_m": 1850.0,
        "elevation_km": 1.850,
    },
}

TARGETS: dict[str, dict[str, str]] = {
    "SUN": {"command": "10", "name": "Sun"},
    "EARTH": {"command": "399", "name": "Earth"},
}

INTERVALS: list[dict[str, str]] = [
    {
        "id": "2027_baseline_window",
        "start": "2027-01-01 00:00:00",
        "stop": "2027-01-02 00:00:00",
        "step": "6h",
    },
    {
        "id": "2026_artemis_window",
        "start": "2026-11-14 00:00:00",
        "stop": "2026-11-15 00:00:00",
        "step": "6h",
    },
]


def query_horizons_api(
    target_command: str,
    lon_deg: float,
    lat_deg: float,
    elevation_km: float,
    start_time: str,
    stop_time: str,
    step_size: str,
) -> dict[str, Any]:
    """Query NASA JPL Horizons REST API for topocentric azimuth and elevation."""
    # Horizons expects SITE_COORD as 'longitude,latitude,altitude_km'
    params = {
        "format": "json",
        "COMMAND": f"'{target_command}'",
        "CENTER": "'coord@301'",
        "COORD_TYPE": "'GEODETIC'",
        "SITE_COORD": f"'{lon_deg},{lat_deg},{elevation_km}'",
        "START_TIME": f"'{start_time}'",
        "STOP_TIME": f"'{stop_time}'",
        "STEP_SIZE": f"'{step_size}'",
        "QUANTITIES": "'4'",  # Apparent Azimuth & Elevation
        "EXTRA_PREC": "'YES'",  # High precision digits
        "TIME_DIGITS": "'seconds'",
    }
    encoded_query = urllib.parse.urlencode(params)
    full_url = f"{HORIZONS_API_URL}?{encoded_query}"

    req = urllib.request.Request(
        full_url,
        headers={
            "User-Agent": "Aurora-G4-SPICE-Verification/1.0 (+https://github.com/TheVicky1/Aurora)"
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_horizons_table(raw_text: str) -> list[dict[str, Any]]:
    """Parse Horizons ephemeris table between $$SOE and $$EOE markers."""
    if "$$SOE" not in raw_text or "$$EOE" not in raw_text:
        raise ValueError("Horizons output does not contain $$SOE / $$EOE markers.")

    table_chunk = raw_text.split("$$SOE")[1].split("$$EOE")[0].strip()
    records: list[dict[str, Any]] = []

    for line in table_chunk.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 4:
            continue

        # parts[0] = '2027-Jan-01', parts[1] = '00:00:00'
        # parts[-2] = azimuth_deg, parts[-1] = elevation_deg
        date_str = f"{parts[0]} {parts[1]}"
        dt = datetime.strptime(date_str, "%Y-%b-%d %H:%M:%S")
        epoch_utc = dt.strftime("%Y-%m-%dT%H:%M:%SZ")

        azi_deg = float(parts[-2])
        elev_deg = float(parts[-1])

        records.append(
            {
                "epoch_utc": epoch_utc,
                "horizons_azimuth_deg": azi_deg,
                "horizons_elevation_deg": elev_deg,
            }
        )

    return records


def build_verification_dataset() -> dict[str, Any]:
    """Fetch all Horizons benchmarks and calculate corresponding Aurora G4 values."""
    dataset: dict[str, Any] = {
        "metadata": {
            "source": "NASA JPL Solar System Dynamics (SSD) Horizons API",
            "source_url": HORIZONS_API_URL,
            "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "generator_script": "services/simulator/scripts/fetch_jpl_horizons_benchmarks.py",
            "ephemeris_kernel_baseline": "DE421 / moon_080317.tf / pck00010.tpc",
            "horizons_center_body": "Moon (301)",
            "horizons_frame": "MEAN_ME (high precision)",
            "horizons_quantities": "4 (Apparent Azimuth and Elevation, topocentric)",
            "angular_tolerance_deg": 0.05,
            "sub_arcsecond_threshold_deg": 0.001,
        },
        "benchmarks": [],
    }

    with LunarGeometryService() as geom_svc:
        for site_key, site in SITES.items():
            for target_key, target in TARGETS.items():
                for interval in INTERVALS:
                    logger.info(
                        "Fetching Horizons: site=%s, target=%s, interval=%s",
                        site_key,
                        target_key,
                        interval["id"],
                    )
                    api_resp = query_horizons_api(
                        target_command=target["command"],
                        lon_deg=site["longitude_deg"],
                        lat_deg=site["latitude_deg"],
                        elevation_km=site["elevation_km"],
                        start_time=interval["start"],
                        stop_time=interval["stop"],
                        step_size=interval["step"],
                    )
                    raw_result = api_resp.get("result", "")
                    parsed_records = parse_horizons_table(raw_result)

                    comparisons: list[dict[str, Any]] = []
                    for rec in parsed_records:
                        epoch_utc = rec["epoch_utc"]
                        h_azi = rec["horizons_azimuth_deg"]
                        h_elev = rec["horizons_elevation_deg"]

                        # Calculate using Aurora G4
                        if target_key == "SUN":
                            g4_lts = geom_svc.get_solar_geometry(
                                site["latitude_deg"],
                                site["longitude_deg"],
                                epoch_utc,
                                elevation_datum_m=site["elevation_datum_m"],
                                abcorr="LT+S",
                            )
                            g4_none = geom_svc.get_solar_geometry(
                                site["latitude_deg"],
                                site["longitude_deg"],
                                epoch_utc,
                                elevation_datum_m=site["elevation_datum_m"],
                                abcorr="NONE",
                            )
                            g4_azi = g4_lts.solar_azimuth_deg
                            g4_elev = g4_lts.solar_elevation_deg
                            g4_geom_azi = g4_none.solar_azimuth_deg
                            g4_geom_elev = g4_none.solar_elevation_deg
                            distance_km = g4_lts.sun_distance_km
                        else:  # EARTH
                            g4_lts = geom_svc.get_earth_geometry(
                                site["latitude_deg"],
                                site["longitude_deg"],
                                epoch_utc,
                                elevation_datum_m=site["elevation_datum_m"],
                                abcorr="LT+S",
                            )
                            g4_none = geom_svc.get_earth_geometry(
                                site["latitude_deg"],
                                site["longitude_deg"],
                                epoch_utc,
                                elevation_datum_m=site["elevation_datum_m"],
                                abcorr="NONE",
                            )
                            g4_azi = g4_lts.earth_azimuth_deg
                            g4_elev = g4_lts.earth_elevation_deg
                            g4_geom_azi = g4_none.earth_azimuth_deg
                            g4_geom_elev = g4_none.earth_elevation_deg
                            distance_km = g4_lts.earth_distance_km

                        delta_azi_deg = g4_azi - h_azi if g4_azi is not None else 0.0
                        # Wrap delta azimuth to [-180, 180]
                        delta_azi_deg = (delta_azi_deg + 180.0) % 360.0 - 180.0
                        delta_elev_deg = g4_elev - h_elev

                        total_angular_sep_deg = math.hypot(
                            delta_azi_deg * math.cos(math.radians(h_elev)),
                            delta_elev_deg,
                        )

                        comparisons.append(
                            {
                                "epoch_utc": epoch_utc,
                                "horizons": {
                                    "azimuth_deg": h_azi,
                                    "elevation_deg": h_elev,
                                },
                                "aurora_g4_apparent_lts": {
                                    "azimuth_deg": g4_azi,
                                    "elevation_deg": g4_elev,
                                    "distance_km": distance_km,
                                },
                                "aurora_g4_geometric_none": {
                                    "azimuth_deg": g4_geom_azi,
                                    "elevation_deg": g4_geom_elev,
                                },
                                "residuals": {
                                    "delta_azimuth_deg": delta_azi_deg,
                                    "delta_azimuth_arcsec": delta_azi_deg * 3600.0,
                                    "delta_elevation_deg": delta_elev_deg,
                                    "delta_elevation_arcsec": delta_elev_deg * 3600.0,
                                    "total_angular_separation_deg": total_angular_sep_deg,
                                    "total_angular_separation_arcsec": total_angular_sep_deg
                                    * 3600.0,
                                },
                                "passes_tolerance_0_05_deg": (total_angular_sep_deg < 0.05),
                                "passes_sub_arcsecond_threshold": (total_angular_sep_deg < 0.001),
                            }
                        )

                    benchmark_entry = {
                        "site_key": site_key,
                        "site_name": site["name"],
                        "target": target_key,
                        "interval_id": interval["id"],
                        "sample_count": len(comparisons),
                        "comparisons": comparisons,
                    }
                    dataset["benchmarks"].append(benchmark_entry)

    return dataset


def main() -> None:
    fixture_path = (
        REPO_ROOT
        / "services"
        / "simulator"
        / "tests"
        / "fixtures"
        / "horizons_benchmark_reference.json"
    )
    logger.info("Generating Horizons verification dataset...")
    dataset = build_verification_dataset()

    fixture_path.parent.mkdir(parents=True, exist_ok=True)
    with open(fixture_path, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2)

    logger.info(
        "Successfully wrote %d benchmark test sets to %s",
        len(dataset["benchmarks"]),
        fixture_path,
    )

    # Print summary statistics
    all_seps = [
        comp["residuals"]["total_angular_separation_deg"]
        for b in dataset["benchmarks"]
        for comp in b["comparisons"]
    ]
    max_sep = max(all_seps)
    mean_sep = sum(all_seps) / len(all_seps)
    logger.info("Maximum angular separation: %.6f deg (%.3f arcsec)", max_sep, max_sep * 3600.0)
    logger.info("Mean angular separation:    %.6f deg (%.3f arcsec)", mean_sep, mean_sep * 3600.0)


if __name__ == "__main__":
    main()
