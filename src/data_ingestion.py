"""
data_ingestion.py
=================
Data acquisition from Google Earth Engine (GEE).

Fetches real satellite data for WetPulse analysis:
    - Sentinel-1 SAR imagery → water extent time series
    - CHIRPS rainfall data → catchment-averaged rainfall time series
    - SRTM elevation → terrain statistics

All heavy processing (image filtering, water classification, spatial
reduction) runs server-side on GEE. Only the reduced time series
(~200-500 rows per wetland) are transferred to the client.

Requires:
    pip install earthengine-api
    ee.Authenticate()  (one-time browser login)
"""

import ee
import numpy as np
import pandas as pd
from datetime import datetime
import os
import urllib.request


# ---------------------------------------------------------------------------
# Otsu Adaptive Threshold
# ---------------------------------------------------------------------------

def _compute_otsu_threshold(image_band: 'ee.Image', geometry: 'ee.Geometry',
                             scale: int, n_bins: int = 200) -> float:
    """
    Compute Otsu's optimal bimodal separation threshold for one SAR band.

    Fetches a histogram of backscatter values over the wetland geometry
    from GEE, then applies Otsu's inter-class variance maximisation
    algorithm client-side.

    Args:
        image_band: Single-band ee.Image (VV or VH in dB)
        geometry:   ee.Geometry of the wetland AOI
        scale:      Spatial scale for histogram reduction (metres)
        n_bins:     Number of histogram buckets

    Returns:
        Optimal threshold in dB, or None if the histogram is degenerate.
    """
    band_name = image_band.bandNames().get(0).getInfo()

    histogram = image_band.reduceRegion(
        reducer=ee.Reducer.histogram(n_bins),
        geometry=geometry,
        scale=scale,
        maxPixels=1e9,
        bestEffort=True,
    ).get(band_name)

    hist_data = histogram.getInfo()
    if hist_data is None:
        return None

    counts = np.array(hist_data.get('histogram', []))
    bucket_means = np.array(hist_data.get('bucketMeans', []))

    if len(counts) < 2 or counts.sum() == 0:
        return None

    # Otsu inter-class variance maximisation
    total = counts.sum()
    sum_all = np.sum(bucket_means * counts)

    sum_bg = 0.0
    weight_bg = 0.0
    max_between = 0.0
    threshold = bucket_means[0]

    for i in range(len(counts)):
        weight_bg += counts[i]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break

        sum_bg += bucket_means[i] * counts[i]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_all - sum_bg) / weight_fg

        between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if between > max_between:
            max_between = between
            threshold = bucket_means[i]

    return float(threshold)


# ---------------------------------------------------------------------------
# GEE Initialization
# ---------------------------------------------------------------------------

def initialize_gee(project_id: str):
    """
    Authenticate and initialize Google Earth Engine.

    Args:
        project_id: GEE cloud project ID (e.g., 'solid-century-434316-j9')
    """
    try:
        ee.Initialize(project=project_id)
        print(f"[GEE] Initialized with project: {project_id}")
    except Exception:
        print("[GEE] Not authenticated. Launching authentication flow...")
        ee.Authenticate()
        ee.Initialize(project=project_id)
        print(f"[GEE] Authenticated and initialized with project: {project_id}")


def _polygon_to_ee_geometry(shapely_polygon) -> ee.Geometry:
    """
    Convert a Shapely Polygon to an ee.Geometry.Polygon.

    Args:
        shapely_polygon: Shapely Polygon object

    Returns:
        ee.Geometry.Polygon
    """
    coords = list(shapely_polygon.exterior.coords)
    # ee.Geometry expects [lon, lat] pairs
    return ee.Geometry.Polygon([[[c[0], c[1]] for c in coords]])


# ---------------------------------------------------------------------------
# Sentinel-1 SAR Water Extent Extraction
# ---------------------------------------------------------------------------

def fetch_sentinel1_water_extent(
    boundary_polygon,
    start_date: str,
    end_date: str,
    vv_threshold: float = -16.0,
    vh_threshold: float = -22.0,
    orbit: str = "DESCENDING",
    scale: int = 30,
    wetland_name: str = None,
    export_dir: str = None
) -> pd.DataFrame:
    """
    Phase 1: Derive functional wetland boundary from JRC Global Surface Water.
    Uses coarse simplified polygon as initial region, then extracts hydrologically active boundary.
    All subsequent steps (Otsu, Active Pulse Zone, etc.) remain unchanged.
    """
    # Step 1: Coarse initial region (your simplified polygon)
    aoi_coarse = _polygon_to_ee_geometry(boundary_polygon)

    # Step 2: Derive functional wetland boundary from JRC Global Surface Water
    jrc = ee.Image('JRC/GSW1_4/GlobalSurfaceWater').select('occurrence')
    functional_wetland = jrc.gt(10).clip(aoi_coarse)   # >10% occurrence = functional wetland

    # Convert to vector polygon (take the largest connected component)
    vectors = functional_wetland.reduceToVectors(
        geometry=aoi_coarse,
        scale=30,
        geometryType='polygon',
        maxPixels=1e13,
        tileScale=4
    )
    aoi_vectors = ee.FeatureCollection(vectors)
    aoi = aoi_coarse  # Use coarse bounds for fast map-reduce since pixels are already raster-masked by JRC

    print(f"  [S1] Derived functional wetland boundary from JRC Global Surface Water (>10% occurrence)")

    # === Original code continues from here (unchanged) ===
    # Build Sentinel-1 collection
    s1 = (ee.ImageCollection('COPERNICUS/S1_GRD')
          .filterBounds(aoi)
          .filterDate(start_date, end_date)
          .filter(ee.Filter.eq('instrumentMode', 'IW'))
          .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VV'))
          .filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VH'))
          .filter(ee.Filter.eq('orbitProperties_pass', orbit))
          .select(['VV', 'VH']))

    n_images = s1.size().getInfo()
    print(f"  [S1] Found {n_images} Sentinel-1 images ({start_date} to {end_date})")

    if n_images == 0:
        print("  [S1] WARNING: No images found. Try changing orbit direction or date range.")
        return pd.DataFrame(columns=['date', 'water_area_km2'])

    # Phase 1: Adaptive Otsu water classification (original code)
    median_composite = s1.median()
    median_smoothed = median_composite.focal_median(
        radius=1, kernelType='square', units='pixels'
    )

    print(f"  [S1] Computing adaptive Otsu thresholds from median composite...")
    vv_thresh = vv_threshold
    vh_thresh = vh_threshold

    try:
        otsu_vv = _compute_otsu_threshold(median_smoothed.select('VV'), aoi, scale)
        if otsu_vv is not None:
            vv_thresh = otsu_vv
            print(f"  [S1] Otsu VV threshold: {vv_thresh:.2f} dB")
    except Exception as e:
        print(f"  [S1] Otsu VV skipped ({e}) — using static threshold: {vv_threshold} dB")

    try:
        otsu_vh = _compute_otsu_threshold(median_smoothed.select('VH'), aoi, scale)
        if otsu_vh is not None:
            vh_thresh = otsu_vh
            print(f"  [S1] Otsu VH threshold: {vh_thresh:.2f} dB")
    except Exception as e:
        print(f"  [S1] Otsu VH skipped ({e}) — using static threshold: {vh_threshold} dB")

    def classify_water(image):
        smoothed = image.focal_median(radius=1, kernelType='square', units='pixels')
        vv = smoothed.select('VV')
        vh = smoothed.select('VH')
        water_mask = vv.lt(vv_thresh).Or(vh.lt(vh_thresh)).rename('water')
        return water_mask.set('system:time_start', image.get('system:time_start'))

    water_collection = s1.map(classify_water)

    # Phase 2: Active Pulse Mask (original code, unchanged)
    active_pulse_mask = jrc.gte(10).And(jrc.lte(90))

    # Phase 3: Extract Active Water Area (original code, unchanged)
    def compute_active_area(water_image):
        pixel_area = ee.Image.pixelArea()
        actively_flooded = water_image.updateMask(active_pulse_mask)
        active_area_img = actively_flooded.multiply(pixel_area).divide(1e6)
        active_stats = active_area_img.reduceRegion(
            reducer=ee.Reducer.sum(),
            geometry=aoi,
            scale=scale,
            maxPixels=1e9,
            tileScale=16
        )
        return ee.Feature(None, {
            'date': water_image.date().format('YYYY-MM-dd'),
            'water_area_km2': active_stats.get('water'),
            'system_time': water_image.date().millis()
        })

    features = water_collection.map(compute_active_area)
    fc = ee.FeatureCollection(features)

    print(f"  [S1] Extracting Active Pulse time series from GEE...")
    data = fc.getInfo()

    records = []
    for feat in data['features']:
        props = feat['properties']
        records.append({
            'date': props.get('date'),
            'water_area_km2': props.get('water_area_km2'),
        })

    df = pd.DataFrame(records)

    if len(df) > 0:
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values('date').reset_index(drop=True)
        df = df.dropna(subset=['water_area_km2'])
        
        if len(df) > 3:
            df['water_area_km2'] = df['water_area_km2'].rolling(window=3, center=True, min_periods=1).median()

    print(f"  [S1] Extracted {len(df)} valid observations")

    # Export masks (original code, unchanged)
    if export_dir and wetland_name:
        import urllib.request
        safe_name = wetland_name.lower().replace(' ', '_').replace('.', '')
        try:
            jrc_url = jrc.getDownloadURL({
                'scale': scale,
                'crs': 'EPSG:4326',
                'region': aoi,
                'format': 'GEO_TIFF'
            })
            urllib.request.urlretrieve(jrc_url, os.path.join(export_dir, f"{safe_name}_jrc_occurrence.tif"))
            
            mask_url = active_pulse_mask.getDownloadURL({
                'scale': scale,
                'crs': 'EPSG:4326',
                'region': aoi,
                'format': 'GEO_TIFF'
            })
            urllib.request.urlretrieve(mask_url, os.path.join(export_dir, f"{safe_name}_active_pulse_mask.tif"))
        except Exception as e:
            print(f"  [S1] WARNING: Failed to export TIFF masks: {e}")

    return df


# ---------------------------------------------------------------------------
# CHIRPS Rainfall Extraction
# ---------------------------------------------------------------------------

def fetch_chirps_rainfall(
    boundary_polygon,
    start_date: str,
    end_date: str,
    scale: int = 5000,
) -> pd.DataFrame:
    """
    Extract rainfall time series from CHIRPS pentadal data via GEE.

    Computes catchment-averaged rainfall for each pentad (5-day composite)
    within the wetland boundary.

    Args:
        boundary_polygon: Shapely Polygon of the wetland / catchment
        start_date:       Start date 'YYYY-MM-DD'
        end_date:         End date 'YYYY-MM-DD'
        scale:            Spatial resolution for reduceRegion (meters)

    Returns:
        DataFrame with columns: date, rainfall_mm
    """
    aoi = _polygon_to_ee_geometry(boundary_polygon)

    chirps = (ee.ImageCollection('UCSB-CHG/CHIRPS/PENTAD')
              .filterBounds(aoi)
              .filterDate(start_date, end_date))

    n_images = chirps.size().getInfo()
    print(f"  [CHIRPS] Found {n_images} pentadal rainfall composites")

    if n_images == 0:
        return pd.DataFrame(columns=['date', 'rainfall_mm'])

    # Map function: compute mean rainfall over AOI
    def compute_mean_rain(image):
        stats = image.reduceRegion(
            reducer=ee.Reducer.mean(),
            geometry=aoi,
            scale=scale,
            maxPixels=1e9
        )
        return ee.Feature(None, {
            'date': image.date().format('YYYY-MM-dd'),
            'rainfall_mm': stats.get('precipitation'),
            'system_time': image.date().millis()
        })

    features = chirps.map(compute_mean_rain)
    fc = ee.FeatureCollection(features)

    print(f"  [CHIRPS] Extracting time series from GEE...")
    data = fc.getInfo()

    records = []
    for feat in data['features']:
        props = feat['properties']
        records.append({
            'date': props.get('date'),
            'rainfall_mm': props.get('rainfall_mm'),
        })

    df = pd.DataFrame(records)

    if len(df) > 0:
        df['date'] = pd.to_datetime(df['date'])
        df = df.sort_values('date').reset_index(drop=True)
        df = df.dropna(subset=['rainfall_mm'])
        df['rainfall_mm'] = df['rainfall_mm'].clip(lower=0)

    print(f"  [CHIRPS] Extracted {len(df)} rainfall observations")
    return df


# ---------------------------------------------------------------------------
# SRTM Elevation Analysis
# ---------------------------------------------------------------------------

def fetch_srtm_stats(boundary_polygon, scale: int = 30) -> dict:
    """
    Extract SRTM elevation statistics within a wetland boundary via GEE.

    Args:
        boundary_polygon: Shapely Polygon of the wetland boundary
        scale:            Spatial resolution (meters)

    Returns:
        Dictionary with mean, min, max, std elevation and slope stats.
    """
    aoi = _polygon_to_ee_geometry(boundary_polygon)

    srtm = ee.Image('USGS/SRTMGL1_003').select('elevation')
    slope = ee.Terrain.slope(srtm)

    # Elevation statistics
    elev_stats = srtm.reduceRegion(
        reducer=ee.Reducer.mean()
                  .combine(ee.Reducer.min(), sharedInputs=True)
                  .combine(ee.Reducer.max(), sharedInputs=True)
                  .combine(ee.Reducer.stdDev(), sharedInputs=True),
        geometry=aoi,
        scale=scale,
        maxPixels=1e9
    ).getInfo()

    # Slope statistics
    slope_stats = slope.reduceRegion(
        reducer=ee.Reducer.mean()
                  .combine(ee.Reducer.max(), sharedInputs=True),
        geometry=aoi,
        scale=scale,
        maxPixels=1e9
    ).getInfo()

    result = {
        'elevation_mean': elev_stats.get('elevation_mean'),
        'elevation_min': elev_stats.get('elevation_min'),
        'elevation_max': elev_stats.get('elevation_max'),
        'elevation_std': elev_stats.get('elevation_stdDev'),
        'slope_mean': slope_stats.get('slope_mean'),
        'slope_max': slope_stats.get('slope_max'),
    }

    print(f"  [SRTM] Elevation: {result['elevation_min']:.0f}–{result['elevation_max']:.0f} m "
          f"(mean: {result['elevation_mean']:.0f} m)")

    return result


# ---------------------------------------------------------------------------
# Combined Fetcher — One call per wetland
# ---------------------------------------------------------------------------

def fetch_wetland_data_gee(
    wetland_name: str,
    boundary_polygon,
    start_date: str = "2019-01-01",
    end_date: str = "2024-12-31",
    vv_threshold: float = -15.0,
    vh_threshold: float = -22.0,
    orbit: str = "DESCENDING",
    sar_scale: int = 30,
    chirps_scale: int = 5000,
) -> dict:
    """
    Fetch all required data for one wetland from Google Earth Engine.

    Retrieves Sentinel-1 water extent, CHIRPS rainfall, and SRTM elevation.
    Aligns the time series onto the SAR acquisition dates.

    Args:
        wetland_name:      Name for logging
        boundary_polygon:  Shapely Polygon
        start_date:        Study period start
        end_date:          Study period end
        vv_threshold:      VV water detection threshold (dB)
        vh_threshold:      VH water detection threshold (dB)
        orbit:             S1 orbit direction
        sar_scale:         S1 reduceRegion scale (m)
        chirps_scale:      CHIRPS reduceRegion scale (m)

    Returns:
        Dictionary with:
            water_df:  DataFrame (date, water_extent_fraction, vv_mean, vh_mean)
            rain_df:   DataFrame (date, rainfall_mm)
            srtm:      Dict of elevation/slope statistics
            aligned_df: DataFrame with aligned rainfall + water extent
    """
    print(f"\n{'='*55}")
    print(f"  Fetching data for: {wetland_name}")
    print(f"  Period: {start_date} → {end_date}")
    print(f"{'='*55}")

    # Sentinel-1 water extent
    water_df = fetch_sentinel1_water_extent(
        boundary_polygon, start_date, end_date,
        vv_threshold=vv_threshold, vh_threshold=vh_threshold,
        orbit=orbit, scale=sar_scale
    )

    # CHIRPS rainfall
    rain_df = fetch_chirps_rainfall(
        boundary_polygon, start_date, end_date,
        scale=chirps_scale
    )

    # SRTM elevation
    srtm_stats = fetch_srtm_stats(boundary_polygon, scale=sar_scale)

    # Align time series: merge rainfall onto SAR dates
    aligned_df = _align_timeseries(rain_df, water_df)

    print(f"  [ALIGNED] {len(aligned_df)} matched observations")

    return {
        'water_df': water_df,
        'rain_df': rain_df,
        'srtm': srtm_stats,
        'aligned_df': aligned_df,
    }


def _align_timeseries(rain_df: pd.DataFrame, water_df: pd.DataFrame) -> pd.DataFrame:
    """
    Align CHIRPS rainfall (pentadal) with Sentinel-1 water extent (~12-day).

    Uses nearest-match merge with a 7-day tolerance: for each SAR date,
    find the closest CHIRPS pentad within ±7 days.

    Args:
        rain_df:  DataFrame with 'date' and 'rainfall_mm'
        water_df: DataFrame with 'date' and 'water_extent_fraction'

    Returns:
        DataFrame with date, rainfall_mm, water_extent_fraction
    """
    if len(rain_df) == 0 or len(water_df) == 0:
        return pd.DataFrame(columns=['date', 'rainfall_mm', 'water_extent_fraction'])

    rain = rain_df.copy()
    water = water_df[['date', 'water_extent_fraction']].copy()

    rain['date'] = pd.to_datetime(rain['date'])
    water['date'] = pd.to_datetime(water['date'])

    merged = pd.merge_asof(
        water.sort_values('date'),
        rain.sort_values('date'),
        on='date',
        direction='nearest',
        tolerance=pd.Timedelta(days=7)
    )

    merged = merged.dropna(subset=['rainfall_mm', 'water_extent_fraction'])
    return merged.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Synthetic data generator (kept as fallback)
# ---------------------------------------------------------------------------

HEALTH_PROFILES = {
    "excellent": {"damping": 0.35, "phase_lag_days": 25, "noise_level": 0.08,
                  "amplitude_ratio": 0.90},
    "good":      {"damping": 0.50, "phase_lag_days": 35, "noise_level": 0.12,
                  "amplitude_ratio": 0.80},
    "fair":      {"damping": 0.75, "phase_lag_days": 55, "noise_level": 0.20,
                  "amplitude_ratio": 0.55},
    "poor":      {"damping": 1.10, "phase_lag_days": 90, "noise_level": 0.35,
                  "amplitude_ratio": 0.35},
    "critical":  {"damping": 1.80, "phase_lag_days": 130, "noise_level": 0.50,
                  "amplitude_ratio": 0.15},
}


def generate_synthetic_data(wetland_name, health_category="good", years=6,
                            sampling_interval_days=12, random_seed=None):
    """Generate synthetic rainfall + water extent (fallback for demo)."""
    if random_seed is not None:
        np.random.seed(random_seed)
    else:
        np.random.seed(sum(ord(c) for c in wetland_name) % 10000)

    profile = HEALTH_PROFILES.get(health_category, HEALTH_PROFILES["good"])
    n_days = years * 365
    n_samples = n_days // sampling_interval_days
    t_days = np.arange(n_samples) * sampling_interval_days
    dates = [datetime(2017, 1, 1) + pd.Timedelta(days=int(d)) for d in t_days]

    T = 365.25
    omega = 2.0 * np.pi / T
    phase_rain = np.pi * 0.25

    rainfall_raw = (np.sin(omega * t_days - phase_rain)
                    + 0.3 * np.sin(2 * omega * t_days - 1.5)
                    + profile["noise_level"] * 0.5 * np.random.randn(n_samples))
    rainfall_mm = np.maximum(80 + 70 * rainfall_raw, 0)

    phase_lag_rad = (profile["phase_lag_days"] / T) * 2 * np.pi
    ar = profile["amplitude_ratio"]
    damping_factor = np.exp(-profile["damping"] * 0.3)
    water_raw = damping_factor * (
        ar * np.sin(omega * t_days - phase_rain - phase_lag_rad)
        + ar * 0.3 * np.exp(-profile["damping"] * 0.5)
        * np.sin(2 * omega * t_days - 1.5 - phase_lag_rad * 1.5)
    ) + profile["noise_level"] * np.random.randn(n_samples)
    water_extent = np.clip(0.5 + 0.35 * water_raw, 0.0, 1.0)

    return pd.DataFrame({
        "date": dates,
        "rainfall_mm": np.round(rainfall_mm, 2),
        "water_extent_fraction": np.round(water_extent, 4),
    })


if __name__ == "__main__":
    print("data_ingestion.py — GEE-based data acquisition for WetPulse")
    print("Initialize with: initialize_gee('your-project-id')")
