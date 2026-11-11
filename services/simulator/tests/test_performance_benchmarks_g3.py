"""Workstream F quantitative performance and memory benchmarks on synthetic GeoTIFFs."""

from __future__ import annotations

import json
import os
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from simulator.contracts import LunarCoordinate
from simulator.data_validation import RedistributionTier, sha256_file
from simulator.geodesy import canonical_south_pole_crs
from simulator.horizon.models import HorizonRequest
from simulator.terrain_adapter import (
    MultiScaleHorizonApplicationService,
    MultiScaleLayerConfig,
    MultiScaleSeamPolicy,
    RealHorizonApplicationService,
    RealRasterSourceSpec,
    TerrainTier,
)


def _write_tiled_dem(path: Path, size_px: int = 512, pixel_size_m: float = 50.0) -> Path:
    half = (size_px * pixel_size_m) / 2.0
    x = np.linspace(-half, half, size_px, dtype=np.float32)
    y = np.linspace(half, -half, size_px, dtype=np.float32)
    xx, yy = np.meshgrid(x, y)
    arr = (-1500.0 + 0.01 * xx - 0.008 * yy).astype(np.float32)
    profile = {
        "driver": "GTiff",
        "width": size_px,
        "height": size_px,
        "count": 1,
        "dtype": "float32",
        "crs": canonical_south_pole_crs(),
        "transform": from_origin(-half, half, pixel_size_m, pixel_size_m),
        "nodata": -9999.0,
        "tiled": True,
        "blockxsize": 128,
        "blockysize": 128,
        "compress": "DEFLATE",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.update_tags(AREA_OR_POINT="Area")
        dst.write(arr, 1)
    return path


def test_g3_synthetic_performance_and_memory_benchmarks(tmp_path: Path) -> None:
    """Measure latency, LRU hit rate, multi-scale overhead, concurrency, and traced heap.

    Limitation: benchmarks operate on local 512x512 tiled GeoTIFFs (~1 MiB uncompressed)
    over local temp storage rather than multi-gigabyte cold PGDA production imagery.
    """
    dem_path = _write_tiled_dem(tmp_path / "bench_single.tif", size_px=512, pixel_size_m=50.0)
    dem_sha = sha256_file(dem_path)
    coarse_path = _write_tiled_dem(tmp_path / "bench_coarse.tif", size_px=256, pixel_size_m=150.0)
    coarse_sha = sha256_file(coarse_path)

    single_spec = RealRasterSourceSpec(
        source_id="bench-50m",
        raster_path=dem_path,
        expected_sha256=dem_sha,
        product_identifier="NAC_DTM",
        redistribution_tier=RedistributionTier.PUBLIC_ALLOWED,
        native_resolution_m=50.0,
    )
    coarse_spec = RealRasterSourceSpec(
        source_id="bench-150m",
        raster_path=coarse_path,
        expected_sha256=coarse_sha,
        product_identifier="PGDA-90-120M",
        redistribution_tier=RedistributionTier.PRIVATE_RESEARCH_ONLY,
        native_resolution_m=150.0,
    )

    azimuths_360 = tuple(float(a) for a in range(360))
    req = HorizonRequest(
        observer=LunarCoordinate(latitude_deg=-90.0, longitude_deg=0.0, elevation_datum_m=-1500.0),
        observer_height_m=2.0,
        azimuths_deg=azimuths_360,
        maximum_distance_m=10_000.0,
        sampling_interval_m=200.0,  # 360 * 50 = 18,000 ray samples
    )

    tracemalloc.start()
    t0 = time.perf_counter()
    single_svc = RealHorizonApplicationService(tile_size=128, max_cached_tiles=32)
    single_res = single_svc.calculate(req, single_spec)
    single_elapsed_s = time.perf_counter() - t0
    _, peak_single_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    total_tile_lookups = (
        single_res.provenance.tile_cache_hits + single_res.provenance.tile_cache_misses
    )
    hit_ratio = (
        single_res.provenance.tile_cache_hits / total_tile_lookups if total_tile_lookups else 0.0
    )
    assert single_res.provenance.open_count == 1
    assert single_res.provenance.sha256_check_count == 1
    assert hit_ratio > 0.99
    assert peak_single_bytes < 64 * 1024 * 1024
    run_timing_assertions = os.getenv("AURORA_RUN_BENCHMARKS") == "1"
    if run_timing_assertions:
        assert single_elapsed_s < 10.0

    # Provenance serialization cost
    tp0 = time.perf_counter()
    serialized = json.dumps(single_res.provenance.to_dict())
    prov_ms = (time.perf_counter() - tp0) * 1000.0
    assert len(serialized) > 0
    if run_timing_assertions:
        assert prov_ms < 50.0

    # Multi-scale 2-tier evaluation latency
    ms_layers = [
        MultiScaleLayerConfig(
            single_spec, tier=TerrainTier.TIER_1_NEAR_FIELD, max_distance_m=4_000.0
        ),
        MultiScaleLayerConfig(
            coarse_spec, tier=TerrainTier.TIER_2_MID_FIELD, max_distance_m=12_000.0
        ),
    ]
    t1 = time.perf_counter()
    ms_res = MultiScaleHorizonApplicationService(
        policy=MultiScaleSeamPolicy(4_000.0, 12_000.0, 20_000.0),
        max_cached_tiles=32,
    ).calculate(req, ms_layers)
    ms_elapsed_s = time.perf_counter() - t1
    assert ms_res.provenance.open_count == 2
    if run_timing_assertions:
        assert ms_elapsed_s < 15.0

    # Two-worker concurrent throughput check
    t2 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(single_svc.calculate, req, single_spec)
        f2 = pool.submit(single_svc.calculate, req, single_spec)
        r1 = f1.result()
        r2 = f2.result()
    conc_elapsed_s = time.perf_counter() - t2
    assert len(r1.profile.directions) == 360 and len(r2.profile.directions) == 360
    if run_timing_assertions:
        assert conc_elapsed_s < 15.0
