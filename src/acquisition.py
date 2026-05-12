"""
acquisition.py
==============
Data Acquisition Layer for WetPulse.

Responsibilities:
    - Fetches raw datasets (Sentinel-1, CHIRPS, SRTM) from Google Earth Engine.
    - Caches raw data locally in `raw_data/` to avoid redundant downloads.
    - Validates downloaded datasets for scientific correctness.

This ensures the pipeline is efficient, reproducible, and robust against network failures.
"""

import os
import json
import numpy as np
import pandas as pd
from datetime import datetime

# Import GEE fetching logic from existing data_ingestion module
from src.data_ingestion import (
    initialize_gee,
    fetch_sentinel1_water_extent,
    fetch_chirps_rainfall,
    fetch_srtm_stats,
    generate_synthetic_data
)

def validate_sentinel1_data(df: pd.DataFrame, wetland_name: str):
    """
    Validate Sentinel-1 raw data for correctness.
    Ensures that real satellite data was fetched and physics boundaries are respected.
    """
    if len(df) == 0:
        raise ValueError(f"[{wetland_name}] Sentinel-1 validation failed: Empty dataset.")
    
    # Check for expected columns
    required_cols = ['date', 'water_area_km2']
    for col in required_cols:
         if col not in df.columns:
             raise ValueError(f"[{wetland_name}] Sentinel-1 validation failed: Missing column {col}.")
             
    # Physics checks: area cannot be negative
    if (df['water_area_km2'] < 0).any():
        raise ValueError(f"[{wetland_name}] Sentinel-1 validation failed: Negative water area detected.")

def validate_chirps_data(df: pd.DataFrame, wetland_name: str):
    """
    Validate CHIRPS rainfall data for correctness.
    """
    if len(df) == 0:
        raise ValueError(f"[{wetland_name}] CHIRPS validation failed: Empty dataset.")
        
    required_cols = ['date', 'rainfall_mm']
    for col in required_cols:
         if col not in df.columns:
             raise ValueError(f"[{wetland_name}] CHIRPS validation failed: Missing column {col}.")
             
    # Physics check: Rainfall cannot be negative
    if (df['rainfall_mm'] < 0).any():
        raise ValueError(f"[{wetland_name}] CHIRPS validation failed: Negative rainfall detected.")

def validate_srtm_data(srtm: dict, wetland_name: str):
    """
    Validate SRTM elevation data.
    """
    required_keys = ['elevation_mean', 'elevation_min', 'elevation_max', 'elevation_std']
    for key in required_keys:
        if key not in srtm or srtm[key] is None:
            raise ValueError(f"[{wetland_name}] SRTM validation failed: Missing key {key}.")
            
    # Physics check: max >= min
    if srtm['elevation_max'] < srtm['elevation_min']:
        raise ValueError(f"[{wetland_name}] SRTM validation failed: Max elevation < Min elevation.")

def acquire_data(wetland_name: str, wetland_polygon, config: dict, raw_dir: str, verbose: bool = True) -> dict:
    """
    Layer 1: Data Acquisition
    Orchestrates fetching, caching, and validating raw data.
    """
    os.makedirs(raw_dir, exist_ok=True)
    safe_name = wetland_name.lower().replace(' ', '_').replace('.', '')
    
    s1_path = os.path.join(raw_dir, f"{safe_name}_sentinel1.csv")
    chirps_path = os.path.join(raw_dir, f"{safe_name}_chirps.csv")
    srtm_path = os.path.join(raw_dir, f"{safe_name}_srtm.json")
    
    data_mode = config.get("data_mode", "gee")
    study_period = config.get("study_period", {})
    start_date = study_period.get("start", "2019-01-01")
    end_date = study_period.get("end", "2024-12-31")
    
    if data_mode == "synthetic":
        # Fallback to existing synthetic generator for demo mode without GEE
        if verbose:
            print(f"  [Acquisition] Generating synthetic data for {wetland_name}...")
        synth_df = generate_synthetic_data(wetland_name)
        water_df = synth_df[['date', 'water_area_km2']].copy()
        water_df['vv_mean'] = -15.0  # mock values
        water_df['vh_mean'] = -22.0
        rain_df = synth_df[['date', 'rainfall_mm']].copy()
        srtm_stats = {'elevation_mean': 100, 'elevation_min': 90, 'elevation_max': 110, 'elevation_std': 5, 'slope_mean': 1, 'slope_max': 5}
        
    else:
        # GEE Mode
        s1_config = config.get("sentinel1", {})
        chirps_config = config.get("chirps", {})
        
        # Check cache
        if os.path.exists(s1_path) and os.path.exists(chirps_path) and os.path.exists(srtm_path):
            if verbose:
                print(f"  [Acquisition] Loading cached raw data for {wetland_name}...")
            
            water_df = pd.read_csv(s1_path, parse_dates=['date'])
            rain_df = pd.read_csv(chirps_path, parse_dates=['date'])
            with open(srtm_path, 'r') as f:
                srtm_stats = json.load(f)
        else:
            if verbose:
                print(f"  [Acquisition] Downloading data from GEE for {wetland_name}...")
                
            max_retries = 5
            base_delay = 10
            attempt = 0
            
            while attempt < max_retries:
                try:
                    water_df = fetch_sentinel1_water_extent(
                        wetland_polygon, start_date, end_date,
                        vv_threshold=s1_config.get("vv_threshold_db", -16.0),
                        vh_threshold=s1_config.get("vh_threshold_db", -22.0),
                        orbit=s1_config.get("orbit", "DESCENDING"),
                        scale=s1_config.get("scale_meters", 30),
                        wetland_name=wetland_name,
                        export_dir=raw_dir
                    )
                    
                    rain_df = fetch_chirps_rainfall(
                        wetland_polygon, start_date, end_date,
                        scale=chirps_config.get("scale_meters", 5000)
                    )
                    
                    srtm_stats = fetch_srtm_stats(wetland_polygon, scale=s1_config.get("scale_meters", 30))
                    
                    # If we succeed, exit the retry loop
                    break
                    
                except Exception as e:
                    import time
                    attempt += 1
                    if attempt >= max_retries:
                        raise RuntimeError(f"Failed to fetch data from GEE after {max_retries} attempts: {e}")
                    
                    delay = base_delay * (2 ** (attempt - 1))
                    if verbose:
                        print(f"  [Acquisition] GEE API Error: '{e}'. Retrying in {delay} seconds (Attempt {attempt}/{max_retries})...")
                    time.sleep(delay)
            
            # Save to cache
            water_df.to_csv(s1_path, index=False)
            rain_df.to_csv(chirps_path, index=False)
            with open(srtm_path, 'w') as f:
                json.dump(srtm_stats, f, indent=4)
                
    # Validate raw datasets
    if verbose:
        print(f"  [Acquisition] Validating data for {wetland_name}...")
    validate_sentinel1_data(water_df, wetland_name)
    validate_chirps_data(rain_df, wetland_name)
    validate_srtm_data(srtm_stats, wetland_name)
    
    return {
        'water_df': water_df,
        'rain_df': rain_df,
        'srtm': srtm_stats
    }
