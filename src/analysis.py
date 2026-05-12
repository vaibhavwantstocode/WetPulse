"""
analysis.py
===========
Analysis Layer for WetPulse.

Responsibilities:
    - Ingests strictly Analysis-Ready Datasets (ARD).
    - Detrends and normalizes forcing (rainfall) and response (water) signals.
    - Computes Cross-Spectral Density, Coherence, Phase Lags, and Damping Ratio.
    - Calculates the overall Wetland Resonance Index (WRI).
    - Caches analysis metrics.

This layer handles the core hydrological and signal processing logic, isolated from
the complexities of data acquisition and preprocessing.
"""

import os
import json
import pandas as pd
from src.resonance_index import compute_wri

def run_analysis(wetland_name: str, wetland_metadata: dict, ard_df: pd.DataFrame, 
                 srtm_stats: dict, config: dict, analysis_dir: str, 
                 verbose: bool = True) -> dict:
    """
    Layer 3: Analysis
    Computes WRI and all signal metrics from the ARD.
    """
    os.makedirs(analysis_dir, exist_ok=True)
    safe_name = wetland_name.lower().replace(' ', '_').replace('.', '')
    analysis_path = os.path.join(analysis_dir, f"{safe_name}_results.json")
    
    # Check cache for analysis results
    if os.path.exists(analysis_path):
        if verbose:
            print(f"  [Analysis] Loading cached results for {wetland_name}...")
        with open(analysis_path, 'r') as f:
            wri_result = json.load(f)
        return wri_result
        
    if verbose:
        print(f"  [Analysis] Computing Hydrological Resonance for {wetland_name}...")
        
    analysis_params = config.get("analysis_parameters", {})

    dates = pd.to_datetime(ard_df['date'])
    date_diffs = dates.sort_values().diff().dt.days.dropna()
    if len(date_diffs) > 0 and date_diffs.median() > 0:
        sampling_interval_days = float(date_diffs.median())
        fs = 1.0 / sampling_interval_days
    else:
        fs = analysis_params.get("sampling_frequency_per_day", 1.0 / 12)
        sampling_interval_days = float(1.0 / fs)

    rainfall = ard_df['rainfall_mm'].values
    water_extent = ard_df['water_area_km2'].values
    
    if len(rainfall) < 20 or len(water_extent) < 20:
        raise ValueError(f"[{wetland_name}] Insufficient data for analysis ({len(rainfall)} samples).")
        
    # Perform core WRI computation
    wri_result = compute_wri(
        rainfall=rainfall,
        water_extent=water_extent,
        fs=fs,
        dates=dates.values,
    )
    
    # Enrich with metadata
    wri_result['wetland_name'] = wetland_name
    wri_result['state'] = wetland_metadata['state']
    wri_result['type'] = wetland_metadata['type']
    wri_result['area_km2'] = float(wetland_metadata['area_km2'])
    wri_result['n_observations'] = int(len(rainfall))
    wri_result['sampling_interval_days'] = round(float(sampling_interval_days), 2)
    wri_result['duplicate_dates_after_processing'] = int(dates.duplicated().sum())
    wri_result['max_processed_gap_days'] = int(date_diffs.max()) if len(date_diffs) else 0

    if 'water_observed' in ard_df.columns:
        wri_result['interpolated_water_points'] = int((~ard_df['water_observed'].astype(bool)).sum())
    if 'large_gap_flag' in ard_df.columns:
        wri_result['large_gap_interpolations'] = int(ard_df['large_gap_flag'].astype(bool).sum())
    if 'source_gap_days' in ard_df.columns:
        wri_result['max_source_gap_days'] = float(ard_df['source_gap_days'].max())
    
    # Include elevation context
    if srtm_stats:
        wri_result['elevation_mean'] = float(srtm_stats.get('elevation_mean', 0))
        h_max = float(srtm_stats.get('elevation_max') or 0)
        h_min = float(srtm_stats.get('elevation_min') or 0)
        wri_result['elevation_range'] = h_max - h_min
        
    # Save the analysis result cache
    with open(analysis_path, 'w') as f:
        json.dump(wri_result, f, indent=4)
        
    return wri_result
