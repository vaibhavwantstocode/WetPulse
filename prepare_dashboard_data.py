import os
import json
import pandas as pd
import numpy as np
from src.visualization import apply_smoothing
from src.wetland_processing import get_coarse_aoi
import ee

def prepare_dashboard_data():
    ee_available = True
    try:
        ee.Initialize(project='solid-century-434316-j9')
    except Exception as e:
        ee_available = False
        print(f'Earth Engine initialization failed; dashboard metrics will still be prepared. Boundary refresh skipped: {e}')

    base_dir = os.path.dirname(os.path.abspath(__file__))
    outputs_dir = os.path.join(base_dir, 'outputs')
    dashboard_data_dir = os.path.join(base_dir, 'dashboard', 'data')
    os.makedirs(dashboard_data_dir, exist_ok=True)

    csv_path = os.path.join(outputs_dir, 'wetpulse_results.csv')
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f'wetpulse_results.csv not found. Run python run_wetpulse_demo.py first!')

    results_df = pd.read_csv(csv_path)

    wetlands_index = []
    for _, row in results_df.iterrows():
        name = row['wetland_name']
        safe_name = name.lower().replace(' ', '_').replace('.', '')

        ard_path = os.path.join(base_dir, 'processed_data', f'{safe_name}_ard.csv')
        if not os.path.exists(ard_path):
            print(f'Skipping {name} (no ARD file)')
            continue

        df = pd.read_csv(ard_path, parse_dates=['date'])

        clim = df.copy()
        clim['month'] = clim['date'].dt.month
        clim['year'] = clim['date'].dt.year

        monthly = clim.groupby('month').agg({
            'rainfall_mm': ['mean', 'std'],
            'water_area_km2': ['mean', 'std']
        }).round(3)
        monthly.columns = ['rain_mean', 'rain_std', 'water_mean', 'water_std']
        monthly = monthly.reset_index().fillna(value=np.nan).replace({np.nan: None}).to_dict(orient='records')

        yearly_monthly = clim.groupby(['year', 'month']).agg({
            'rainfall_mm': ['mean', 'std'],
            'water_area_km2': ['mean', 'std']
        }).round(3)
        yearly_monthly.columns = ['rain_mean', 'rain_std', 'water_mean', 'water_std']
        yearly_monthly = yearly_monthly.reset_index().fillna(value=np.nan).replace({np.nan: None})

        yearly_monthly_dict = {}
        for y, group in yearly_monthly.groupby('year'):
            yearly_monthly_dict[str(y)] = group.drop('year', axis=1).to_dict(orient='records')

        from src.timeseries_analysis import (
            year_wise_wri_impact,
            compute_cross_correlation,
            estimate_phase_lag,
            normalize_signal,
            detrend_signal,
        )
        fs = 1.0 / 12
        yearly_df = year_wise_wri_impact(df['rainfall_mm'].values, df['water_area_km2'].values, fs, df['date'].values)
        if yearly_df is not None:
            yearly_df = yearly_df.replace({np.nan: None})
        else:
            yearly_df = pd.DataFrame()

        # Compute full-period cross-correlation using the same preprocessing
        # convention as WRI.
        rain_proc = normalize_signal(detrend_signal(df['rainfall_mm'].values))
        water_proc = normalize_signal(detrend_signal(df['water_area_km2'].values))
        phase_info = estimate_phase_lag(rain_proc, water_proc, fs)
        lags, corr = compute_cross_correlation(rain_proc, water_proc)
        sampling_days = 1.0 / fs
        lag_days = lags * sampling_days
        
        # We only want to plot a reasonable subset of lags (e.g., -180 to +180 days)
        valid_mask = (lag_days >= -365) & (lag_days <= 365)
        xcorr_data = {
            'lags_days': lag_days[valid_mask].tolist(),
            'correlation': corr[valid_mask].tolist(),
            'peak_lag_days': float(phase_info.get('xcorr_lag_days', 0)),
            'peak_correlation': float(phase_info.get('xcorr_peak_corr', 0)),
            'phase_lag_days': float(phase_info.get('lag_days', 0)),
            'phase_lag_method': phase_info.get('lag_method', 'cross_correlation'),
        }

        import math
        def replace_nan(val):
            if isinstance(val, float) and math.isnan(val):
                return None
            return val

        data = {
            'id': safe_name,
            'name': name,
            'state': row.get('state', ''),
            'type': row.get('type', ''),
            'area_km2': replace_nan(float(row.get('area_km2', 0))) if getattr(row, 'area_km2', None) is not None else None,
            'metrics': {
                'wri': replace_nan(float(row['wri'])),
                'health_class': row['health_class'],
                'seasonal_coherence': replace_nan(float(row['seasonal_coherence'])),
                'phase_stability': replace_nan(float(row['phase_stability'])),
                'damping_health': replace_nan(float(row['damping_health'])),
                'phase_lag_days': replace_nan(float(row.get('phase_lag_days', 0))),
                'phase_lag_method': row.get('phase_lag_method', ''),
                'xcorr_lag_days': replace_nan(float(row.get('xcorr_lag_days', 0))),
                'xcorr_peak_corr': replace_nan(float(row.get('xcorr_peak_corr', 0))),
                'spectral_lag_days': replace_nan(float(row.get('spectral_lag_days', 0))),
                'response_attenuation': replace_nan(float(row.get('response_attenuation', 0))),
                'amplitude_ratio': replace_nan(float(row.get('amplitude_ratio', 0))),
                'natural_period_days': replace_nan(float(row.get('natural_period_days', 365))),
                'elevation_mean': replace_nan(float(row.get('elevation_mean', 0))),
                'elevation_range': replace_nan(float(row.get('elevation_range', 0))),
                'n_observations': int(row.get('n_observations', len(df))),
                'sampling_interval_days': replace_nan(float(row.get('sampling_interval_days', 12))),
                'interpolated_water_points': int(row.get('interpolated_water_points', 0)),
                'large_gap_interpolations': int(row.get('large_gap_interpolations', 0)),
            },
            'timeseries': {
                'dates': df['date'].dt.strftime('%Y-%m-%d').tolist(),
                'rainfall_mm': [replace_nan(x) for x in df['rainfall_mm'].tolist()],
                'water_extent': [replace_nan(x) for x in df['water_area_km2'].tolist()],
                'water_smoothed': [replace_nan(float(x)) for x in apply_smoothing(df['water_area_km2'].values).tolist()],
                'rain_smoothed': [replace_nan(float(x)) for x in apply_smoothing(df['rainfall_mm'].values).tolist()]
            },
            'cross_correlation': xcorr_data,
            'monthly_climatology': monthly,
            'yearly_monthly': yearly_monthly_dict,
            'year_wise_impact': yearly_df.to_dict(orient='records')
        }

        try:
            if not ee_available:
                raise RuntimeError('Earth Engine unavailable')
            print(f'Fetching final detailed boundary for {name} from GEE...')
            aoi_coarse = get_coarse_aoi(name)
            jrc = ee.Image('JRC/GSW1_4/GlobalSurfaceWater').select('occurrence')
            functional = jrc.gt(10).clip(aoi_coarse)
            vectors = functional.reduceToVectors(
                geometry=aoi_coarse,
                scale=30,
                geometryType='polygon',
                maxPixels=1e13,
                tileScale=4
            )
            final_boundary = ee.FeatureCollection(vectors).geometry().getInfo()
            
            data['boundary'] = final_boundary
        except Exception as e:
            print(f'Could not fetch boundary for {name}: {e}')
            existing_path = os.path.join(dashboard_data_dir, f'{safe_name}.json')
            if os.path.exists(existing_path):
                try:
                    with open(existing_path, 'r') as old_f:
                        data['boundary'] = json.load(old_f).get('boundary')
                except Exception:
                    data['boundary'] = None
            else:
                data['boundary'] = None

        with open(os.path.join(dashboard_data_dir, f'{safe_name}.json'), 'w') as f:
            json.dump(data, f, indent=2)

        wetlands_index.append({
            'id': safe_name,
            'name': name,
            'state': row.get('state', '')
        })

    with open(os.path.join(dashboard_data_dir, 'wetlands_index.json'), 'w') as f:
        json.dump(wetlands_index, f, indent=2)

    print(f'Dashboard data prepared successfully!')

if __name__ == '__main__':
    prepare_dashboard_data()
