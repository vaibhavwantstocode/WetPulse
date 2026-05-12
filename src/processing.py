"""
processing.py
=============
Data Processing Layer for WetPulse.

Responsibilities:
    - Aligns SAR-derived water extent with CHIRPS pentadal rainfall.
    - Uses interval integration: for each SAR acquisition at T_i, sums all
      CHIRPS rainfall that fell in (T_{i-1}, T_i]. This correctly assigns
      cumulative precipitation forcing to each satellite observation window,
      preserving high-frequency precipitation volumes rather than discarding
      inter-observation pentads via nearest-neighbor matching.
    - Checks for data gaps and interpolates minor missing values.
    - Caches Analysis-Ready Datasets (ARD) to `processed_data/`.

This layer transforms raw satellite acquisitions into clean, hydrologically
sound signals ready for spectral analysis.
"""

import os
import pandas as pd
import numpy as np


DEFAULT_SAMPLING_DAYS = 12
DEFAULT_LARGE_GAP_DAYS = 48


def _regularize_timeseries(rain_df: pd.DataFrame,
                           water_df: pd.DataFrame,
                           sampling_days: int = DEFAULT_SAMPLING_DAYS,
                           large_gap_days: int = DEFAULT_LARGE_GAP_DAYS) -> pd.DataFrame:
    """
    Align CHIRPS rainfall and Sentinel-1 water extent on a regular time grid.

    The downstream spectral routines assume uniform sampling. Sentinel-1
    acquisitions are not perfectly regular, and the raw collection may contain
    duplicate dates from overlapping relative orbits. This routine therefore:

    1. Aggregates duplicate SAR dates using the median water area.
    2. Creates a fixed `sampling_days` grid spanning the observed water record.
    3. Interpolates water area to that grid using time interpolation.
    4. Sums CHIRPS rainfall over each grid interval (T_i - dt, T_i].
    5. Flags grid rows interpolated across large source-data gaps.

    Args:
        rain_df:   DataFrame with columns 'date' and 'rainfall_mm'
        water_df:  DataFrame with columns 'date' and 'water_area_km2'
        sampling_days: Regular analysis cadence in days.
        large_gap_days: Gap size above which interpolated water rows are flagged.

    Returns:
        DataFrame with columns: date, rainfall_mm, water_area_km2,
        water_observed, source_gap_days, large_gap_flag.
    """
    if len(rain_df) == 0 or len(water_df) == 0:
        return pd.DataFrame(columns=[
            'date', 'rainfall_mm', 'water_area_km2',
            'water_observed', 'source_gap_days', 'large_gap_flag'
        ])

    rain = rain_df.copy()
    water = water_df[['date', 'water_area_km2']].copy()

    rain['date'] = pd.to_datetime(rain['date']).dt.normalize()
    water['date'] = pd.to_datetime(water['date']).dt.normalize()

    rain = rain.sort_values('date').reset_index(drop=True)
    water = (
        water
        .groupby('date', as_index=False)
        .agg(water_area_km2=('water_area_km2', 'median'))
        .sort_values('date')
        .reset_index(drop=True)
    )

    grid_dates = pd.date_range(
        start=water['date'].min(),
        end=water['date'].max(),
        freq=f'{int(sampling_days)}D'
    )
    if len(grid_dates) == 0:
        return pd.DataFrame(columns=[
            'date', 'rainfall_mm', 'water_area_km2',
            'water_observed', 'source_gap_days', 'large_gap_flag'
        ])

    water_series = water.set_index('date')['water_area_km2'].sort_index()
    combined_index = water_series.index.union(grid_dates).sort_values()
    interpolated_water = (
        water_series
        .reindex(combined_index)
        .interpolate(method='time')
        .reindex(grid_dates)
    )

    observed_dates = pd.Series(water_series.index)
    grid_df = pd.DataFrame({'date': grid_dates})

    prev_obs = pd.merge_asof(
        grid_df,
        pd.DataFrame({'source_prev': observed_dates}),
        left_on='date',
        right_on='source_prev',
        direction='backward'
    )
    next_obs = pd.merge_asof(
        grid_df,
        pd.DataFrame({'source_next': observed_dates}),
        left_on='date',
        right_on='source_next',
        direction='forward'
    )

    source_gap_days = (
        next_obs['source_next'] - prev_obs['source_prev']
    ).dt.days.fillna(0).astype(float)
    water_observed = grid_df['date'].isin(water_series.index)

    records = []
    for i, t_current in enumerate(grid_dates):
        t_previous = t_current - pd.Timedelta(days=sampling_days)
        interval_mask = (rain['date'] > t_previous) & (rain['date'] <= t_current)
        accumulated_rain = rain.loc[interval_mask, 'rainfall_mm'].sum()

        records.append({
            'date': t_current,
            'rainfall_mm': float(accumulated_rain),
            'water_area_km2': float(interpolated_water.iloc[i]),
            'water_observed': bool(water_observed.iloc[i]),
            'source_gap_days': float(source_gap_days.iloc[i]),
            'large_gap_flag': bool((not water_observed.iloc[i]) and
                                   source_gap_days.iloc[i] > large_gap_days),
        })

    aligned_df = pd.DataFrame(records).dropna(subset=['water_area_km2'])
    aligned_df = aligned_df.dropna(subset=['rainfall_mm', 'water_area_km2'])
    return aligned_df.reset_index(drop=True)


def process_data(wetland_name: str, raw_data: dict,
                 processed_dir: str, verbose: bool = True) -> pd.DataFrame:
    """
    Layer 2: Data Processing.

    Converts raw time series into Analysis-Ready Datasets (ARD) using
    hydrologically correct interval rainfall integration.

    Args:
        wetland_name:   Wetland identifier for cache file naming
        raw_data:       Dict with 'water_df' and 'rain_df' DataFrames
        processed_dir:  Directory to write/read the ARD CSV cache
        verbose:        Print progress messages

    Returns:
        DataFrame with columns: date, rainfall_mm, water_area_km2
    """
    os.makedirs(processed_dir, exist_ok=True)
    safe_name = wetland_name.lower().replace(' ', '_').replace('.', '')
    ard_path = os.path.join(processed_dir, f"{safe_name}_ard.csv")

    # Return cached ARD if available
    if os.path.exists(ard_path):
        if verbose:
            print(f"  [Processing] Loading cached ARD for {wetland_name}...")
        return pd.read_csv(ard_path, parse_dates=['date'])

    if verbose:
        print(f"  [Processing] Generating Analysis-Ready Dataset for {wetland_name}...")

    water_df = raw_data['water_df']
    rain_df = raw_data['rain_df']

    aligned_df = _regularize_timeseries(rain_df, water_df)

    if len(aligned_df) < 20:
        print(f"  [WARN] [{wetland_name}] Only {len(aligned_df)} aligned samples. "
              f"May not be enough for spectral analysis.")
    if 'large_gap_flag' in aligned_df.columns:
        n_large_gaps = int(aligned_df['large_gap_flag'].sum())
        if n_large_gaps and verbose:
            print(f"  [WARN] [{wetland_name}] {n_large_gaps} regular-grid rows "
                  f"were interpolated across >{DEFAULT_LARGE_GAP_DAYS} day SAR gaps.")

    aligned_df.to_csv(ard_path, index=False)

    return aligned_df


# Backward-compatible alias for older imports/tests.
_align_timeseries = _regularize_timeseries
