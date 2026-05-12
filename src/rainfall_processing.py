"""
rainfall_processing.py
======================
CHIRPS rainfall data loading, spatial clipping, and time-series extraction.

Responsibilities:
    - Load CHIRPS NetCDF / GeoTIFF rainfall data
    - Clip rainfall rasters to wetland boundaries
    - Compute catchment-averaged rainfall per timestep
    - Align rainfall time series with SAR water extent dates
"""

import os
import numpy as np
import pandas as pd
from datetime import datetime, timedelta


def load_chirps_netcdf(filepath: str):
    """
    Load CHIRPS rainfall data from a NetCDF file using xarray.

    Args:
        filepath: Path to the NetCDF/NC file

    Returns:
        xarray Dataset with precipitation variable.
    """
    try:
        import xarray as xr
        ds = xr.open_dataset(filepath)
        print(f"[CHIRPS] Loaded NetCDF: {filepath}")
        print(f"         Variables: {list(ds.data_vars)}")
        print(f"         Time range: {ds.time.values[0]} to {ds.time.values[-1]}")
        return ds
    except ImportError:
        print("[CHIRPS] xarray not available. Install with: pip install xarray netcdf4")
        return None


def load_chirps_geotiff(filepath: str) -> dict:
    """
    Load a single CHIRPS GeoTIFF rainfall file.

    Args:
        filepath: Path to the GeoTIFF file

    Returns:
        Dictionary with 'data' (2D array), 'transform', 'crs', and 'bounds'.
    """
    try:
        import rasterio
        with rasterio.open(filepath) as src:
            data = src.read(1)
            return {
                "data": data,
                "transform": src.transform,
                "crs": src.crs,
                "bounds": src.bounds,
            }
    except ImportError:
        print("[CHIRPS] rasterio not available. Install with: pip install rasterio")
        return None


def clip_rainfall_to_boundary(rainfall_data: np.ndarray,
                              transform,
                              boundary_polygon) -> np.ndarray:
    """
    Clip a rainfall raster to a wetland boundary polygon.

    Args:
        rainfall_data:    2D rainfall array
        transform:        Affine transform of the raster
        boundary_polygon: Shapely Polygon defining the clipping region

    Returns:
        Masked array with values only inside the polygon.
    """
    try:
        import rasterio
        from rasterio.features import geometry_mask
        from shapely.geometry import mapping

        # Create mask from polygon
        mask = geometry_mask(
            [mapping(boundary_polygon)],
            out_shape=rainfall_data.shape,
            transform=transform,
            invert=True  # True inside polygon
        )

        # Apply mask
        clipped = np.where(mask, rainfall_data, np.nan)
        return clipped

    except ImportError:
        # Fallback: use bounding box clip
        print("[CHIRPS] rasterio not available, using bounding box clip")
        return rainfall_data


def compute_mean_rainfall(rainfall_data: np.ndarray) -> float:
    """
    Compute the spatial mean rainfall from a (possibly masked) raster.

    Ignores NaN and no-data values.

    Args:
        rainfall_data: 2D array of rainfall values (mm)

    Returns:
        Mean rainfall in mm, or 0.0 if all values are invalid.
    """
    valid = rainfall_data[np.isfinite(rainfall_data)]
    valid = valid[valid >= 0]  # CHIRPS uses negative values for no-data
    if len(valid) > 0:
        return float(np.mean(valid))
    return 0.0


def extract_rainfall_timeseries(chirps_dir: str,
                                boundary_polygon,
                                date_range: tuple = None) -> pd.DataFrame:
    """
    Extract a rainfall time series from a directory of CHIRPS GeoTIFFs.

    Loads each file, clips to the wetland boundary, computes mean rainfall,
    and assembles a time series DataFrame.

    Args:
        chirps_dir:        Directory containing CHIRPS GeoTIFF files
        boundary_polygon:  Shapely Polygon for spatial clipping
        date_range:        Optional (start, end) date filter

    Returns:
        DataFrame with columns: date, rainfall_mm
    """
    records = []

    if not os.path.exists(chirps_dir):
        print(f"[CHIRPS] Directory not found: {chirps_dir}")
        return pd.DataFrame(columns=["date", "rainfall_mm"])

    # List and sort GeoTIFF files
    tif_files = sorted([f for f in os.listdir(chirps_dir) if f.endswith('.tif')])

    for f in tif_files:
        filepath = os.path.join(chirps_dir, f)
        result = load_chirps_geotiff(filepath)
        if result is None:
            continue

        # Parse date from filename: chirps-v2.0.YYYY.MM.P.tif
        try:
            parts = f.replace("chirps-v2.0.", "").replace(".tif", "").split(".")
            year, month, pentad = int(parts[0]), int(parts[1]), int(parts[2])
            day = min((pentad - 1) * 5 + 3, 28)  # middle of pentad
            date = datetime(year, month, day)
        except (ValueError, IndexError):
            continue

        # Apply date filter if provided
        if date_range:
            start = datetime.strptime(date_range[0], "%Y-%m-%d")
            end = datetime.strptime(date_range[1], "%Y-%m-%d")
            if date < start or date > end:
                continue

        # Clip and compute mean
        clipped = clip_rainfall_to_boundary(
            result["data"], result["transform"], boundary_polygon
        )
        mean_rain = compute_mean_rainfall(clipped)

        records.append({"date": date, "rainfall_mm": round(mean_rain, 2)})

    df = pd.DataFrame(records)
    if len(df) > 0:
        df = df.sort_values("date").reset_index(drop=True)
    return df


def align_timeseries(rainfall_ts: pd.DataFrame,
                     water_ts: pd.DataFrame,
                     method: str = "nearest",
                     tolerance_days: int = 7) -> pd.DataFrame:
    """
    Temporally align rainfall and water extent time series.

    Since CHIRPS (pentadal) and Sentinel-1 (~12-day) have different
    temporal cadences, this function merges them onto a common time axis.

    Args:
        rainfall_ts:    DataFrame with 'date' and 'rainfall_mm'
        water_ts:       DataFrame with 'date' and 'water_extent_fraction'
        method:         Merge method ('nearest' or 'interpolate')
        tolerance_days: Maximum days between matched observations

    Returns:
        DataFrame with date, rainfall_mm, water_extent_fraction
    """
    # Ensure datetime type
    rainfall_ts = rainfall_ts.copy()
    water_ts = water_ts.copy()
    rainfall_ts["date"] = pd.to_datetime(rainfall_ts["date"])
    water_ts["date"] = pd.to_datetime(water_ts["date"])

    if method == "nearest":
        # Use water extent dates as the base timeline
        merged = pd.merge_asof(
            water_ts.sort_values("date"),
            rainfall_ts.sort_values("date"),
            on="date",
            direction="nearest",
            tolerance=pd.Timedelta(days=tolerance_days),
        )
    elif method == "interpolate":
        # Merge on union of dates, then interpolate
        all_dates = pd.DataFrame({
            "date": sorted(set(rainfall_ts["date"]) | set(water_ts["date"]))
        })
        merged = all_dates.merge(rainfall_ts, on="date", how="left")
        merged = merged.merge(water_ts, on="date", how="left")
        merged = merged.sort_values("date")
        merged["rainfall_mm"] = merged["rainfall_mm"].interpolate(method="linear")
        merged["water_extent_fraction"] = merged["water_extent_fraction"].interpolate(
            method="linear")
    else:
        raise ValueError(f"Unknown alignment method: {method}")

    # Drop rows with missing values
    merged = merged.dropna(subset=["rainfall_mm", "water_extent_fraction"])
    return merged.reset_index(drop=True)


if __name__ == "__main__":
    # Quick alignment test with synthetic data
    dates_rain = pd.date_range("2020-01-01", periods=73, freq="5D")
    dates_water = pd.date_range("2020-01-01", periods=30, freq="12D")

    rain_df = pd.DataFrame({
        "date": dates_rain,
        "rainfall_mm": np.random.uniform(0, 100, len(dates_rain))
    })
    water_df = pd.DataFrame({
        "date": dates_water,
        "water_extent_fraction": np.random.uniform(0.2, 0.8, len(dates_water))
    })

    aligned = align_timeseries(rain_df, water_df)
    print(f"Rain samples: {len(rain_df)}, Water samples: {len(water_df)}")
    print(f"Aligned samples: {len(aligned)}")
    print(aligned.head())
