"""
main_pipeline.py
================
WetPulse pipeline orchestrator using 3-Layer Architecture.

Responsibilities:
    - Layer 1: Data Acquisition (fetch/cache raw S1, CHIRPS, SRTM)
    - Layer 2: Data Processing (align forcing & response into ARD)
    - Layer 3: Analysis (derive WRI metrics from ARD)
    - Aggregation & Visualization
"""

import os
import json
import pandas as pd

from src.wetland_processing import load_wetlands
from src.data_ingestion import initialize_gee
from src.acquisition import acquire_data
from src.processing import process_data
from src.analysis import run_analysis
from src.visualization import generate_all_plots

def load_config(config_path: str = None) -> dict:
    if config_path is None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        config_path = os.path.join(base_dir, "configs", "wetpulse_config.json")
    with open(config_path, 'r') as f:
        return json.load(f)

def run_pipeline(config: dict = None, verbose: bool = True) -> pd.DataFrame:
    if config is None:
        config = load_config()

    data_mode = config.get("data_mode", "gee")
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # 3-Layer Storage Directories
    raw_dir = os.path.join(base_dir, "raw_data")
    processed_dir = os.path.join(base_dir, "processed_data")
    analysis_dir = os.path.join(base_dir, "analysis_data")
    output_dir = os.path.join(base_dir, config.get("output_directory", "outputs"))

    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(processed_dir, exist_ok=True)
    os.makedirs(analysis_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    if verbose:
        print("=" * 65)
        print("  WetPulse: Hydro-Resonance Tool (3-Layer Architecture)")
        print("=" * 65)
        print(f"  Data mode:          {data_mode}")
        print(f"  Raw Cache:          {raw_dir}")
        print(f"  Processed Cache:    {processed_dir}")
        print(f"  Analysis Output:    {analysis_dir}")
        print("=" * 65)

    wetlands_gdf = load_wetlands()
    if verbose: print(f"\n[2/4] Loaded {len(wetlands_gdf)} Ramsar wetlands for processing.")

    if data_mode == "gee":
        missing_cache = []
        for _, wetland in wetlands_gdf.iterrows():
            safe_name = wetland['name'].lower().replace(' ', '_').replace('.', '')
            required = [
                os.path.join(raw_dir, f"{safe_name}_sentinel1.csv"),
                os.path.join(raw_dir, f"{safe_name}_chirps.csv"),
                os.path.join(raw_dir, f"{safe_name}_srtm.json"),
            ]
            if not all(os.path.exists(path) for path in required):
                missing_cache.append(wetland['name'])

        if missing_cache:
            project_id = config.get("gee_project_id", "solid-century-434316-j9")
            if verbose:
                print(f"\n[1/4] Initializing GEE (project: {project_id})...")
                print(f"      Missing raw cache for: {', '.join(missing_cache)}")
            initialize_gee(project_id)
        elif verbose:
            print("\n[1/4] Raw cache complete; skipping GEE initialization.")

    timeseries_data = {}
    results = []

    if verbose: print(f"\n[3/4] Running Pipeline Layers (Acquisition -> Processing -> Analysis)...")
    for _, wetland in wetlands_gdf.iterrows():
        name = wetland['name']
        
        try:
            # --- Layer 1: Data Acquisition ---
            raw_data = acquire_data(name, wetland['geometry'], config, raw_dir, verbose)
            
            # --- Layer 2: Data Processing ---
            ard_df = process_data(name, raw_data, processed_dir, verbose)
            
            # Populate timeseries for visualization
            timeseries_data[name] = {
                'dates': ard_df['date'].values,
                'rainfall': ard_df['rainfall_mm'].values,
                'water_extent': ard_df['water_area_km2'].values
            }
            
            # --- Layer 3: Analysis ---
            wri_result = run_analysis(
                name, wetland.to_dict(), ard_df, raw_data['srtm'], 
                config, analysis_dir, verbose
            )
            
            results.append(wri_result)
            
            if verbose:
                print(f"      [OK] {name}: WRI = {wri_result['wri']:.3f} ({wri_result['health_class']})")
                
        except Exception as e:
            print(f"  [ERROR] Pipeline failed for {name}: {e}")
            import traceback
            traceback.print_exc()

    if not results:
        print("[ERROR] No valid results generated.")
        return pd.DataFrame()

    results_df = pd.DataFrame(results)

    if verbose: print(f"\n[4/4] Generating Dashboards and Maps...")
    fs = config.get("analysis_parameters", {}).get("sampling_frequency_per_day", 1.0 / 12)
    generate_all_plots(results_df, timeseries_data, wetlands_gdf, output_dir, fs)

    csv_path = os.path.join(output_dir, "wetpulse_results.csv")
    results_df.to_csv(csv_path, index=False)
    
    if verbose:
        print("\n" + "=" * 65)
        print("  WetPulse Pipeline Complete")
        print("=" * 65)
        print(f"  Mean WRI: {results_df['wri'].mean():.3f}")
        print(f"  Outputs correctly sorted into Layers. Visualizations in {output_dir}/")
        print("=" * 65)

    return results_df

if __name__ == "__main__":
    run_pipeline()
