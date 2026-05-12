"""
visualization.py
================
Phase 2: Added Savitzky-Golay smoothing (visualization only) + month-on-month plots
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import seaborn as sns
from scipy.signal import savgol_filter
from scipy.signal import find_peaks
from statsmodels.tsa.seasonal import STL

from . import timeseries_analysis as tsa

sns.set_theme(style="whitegrid", palette="muted")
plt.rcParams.update({'figure.figsize': (12, 6), 'font.size': 11, 'figure.dpi': 150})

COLORS = {
    'rainfall': '#2196F3', 'water': '#4CAF50', 'correlation': '#FF9800',
    'excellent': '#4CAF50', 'good': '#8BC34A', 'fair': '#FFC107',
    'poor': '#FF5722', 'critical': '#F44336'
}

def apply_smoothing(series, window=7, polyorder=2):
    """Savitzky-Golay smoothing – only for visualization."""
    if len(series) < window:
        return series
    smoothed = savgol_filter(series, window_length=window, polyorder=polyorder)
    return smoothed

# Updated time-series plot with smoothing
def plot_timeseries(dates, rainfall, water_extent, wetland_name: str, output_path: str = None):
    df = pd.DataFrame({'date': dates, 'rainfall': rainfall, 'water': water_extent})
    df = df.set_index('date')
    df['water_smoothed'] = apply_smoothing(df['water'].values)
    df['rain_smoothed'] = apply_smoothing(df['rainfall'].values)

    fig, ax1 = plt.subplots(figsize=(14, 5))
    ax1.plot(df.index, df['rainfall'], color=COLORS['rainfall'], alpha=0.4, label='Rainfall (raw)')
    ax1.plot(df.index, df['rain_smoothed'], color=COLORS['rainfall'], linewidth=2.5, label='Rainfall (smoothed)')
    ax1.set_ylabel('Rainfall (mm)', color=COLORS['rainfall'])
    ax1.invert_yaxis()

    ax2 = ax1.twinx()
    ax2.plot(df.index, df['water'], color=COLORS['water'], alpha=0.4, label='Water Area (raw)')
    ax2.plot(df.index, df['water_smoothed'], color=COLORS['water'], linewidth=2.5, label='Water Area (smoothed)')
    ax2.set_ylabel('Water Area (km2)', color=COLORS['water'])

    plt.title(f'WetPulse Time Series with Smoothing — {wetland_name}')
    ax1.legend(loc='upper left')
    ax2.legend(loc='upper right')
    plt.tight_layout()

    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        fig.savefig(output_path)
        fig.savefig(output_path.replace('.png', '_smoothed.png'))
    plt.close(fig)

# Add new monthly climatology plot
def plot_monthly_climatology(df, wetland_name, output_path):
    df = df.copy()
    df['month'] = pd.to_datetime(df['date']).dt.month
    clim = df.groupby('month').agg({'rainfall': ['mean', 'std'], 'water': ['mean', 'std']})
    clim.columns = ['rain_mean', 'rain_std', 'water_mean', 'water_std']

    fig, ax = plt.subplots(figsize=(12, 5))
    ax.bar(clim.index, clim['rain_mean'], yerr=clim['rain_std'], alpha=0.7,
           label='Rainfall mean +/- SD', color=COLORS['rainfall'])
    ax.set_xlabel('Month')
    ax.set_ylabel('Rainfall (mm)', color=COLORS['rainfall'])
    ax2 = ax.twinx()
    ax2.plot(clim.index, clim['water_mean'], color=COLORS['water'], linewidth=2.5,
             label='Water area mean')
    ax2.fill_between(clim.index, clim['water_mean'] - clim['water_std'], clim['water_mean'] + clim['water_std'], alpha=0.2, color=COLORS['water'])
    ax2.set_ylabel('Water Area (km2)', color=COLORS['water'])
    plt.title(f'Monthly Climatology — {wetland_name}')
    ax.legend(loc='upper left')
    ax2.legend(loc='upper right')
    plt.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)

def plot_year_wise_impact(yearly_df, wetland_name, output_path):
    if yearly_df is None or yearly_df.empty:
        return
    fig, ax = plt.subplots(figsize=(10, 5))
    values = yearly_df['impact_on_wri'] if 'impact_on_wri' in yearly_df else yearly_df['wri']
    colors = [COLORS['water'] if v >= 0 else COLORS['poor'] for v in values]
    ax.bar(yearly_df['year'], values, color=colors)
    ax.axhline(0, color='#444444', linewidth=1)
    ax.set_ylabel('WRI impact if year is included')
    ax.set_title(f'Leave-One-Year-Out WRI Impact - {wetland_name}')
    plt.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)

# Add to generate_all_plots at the end

def generate_all_plots(results_df, timeseries_data, wetlands_gdf, output_dir, fs):
    """
    Phase 2: Generates all visualizations including smoothing, monthly climatology,
    and year-wise WRI impact analysis.
    """
    os.makedirs(output_dir, exist_ok=True)
    print("\n[VIZ] Generating visualizations (Phase 2)...")

    for _, row in results_df.iterrows():
        name = row['wetland_name']
        safe_name = name.lower().replace(' ', '_').replace('.', '')

        if name not in timeseries_data:
            continue

        ts = timeseries_data[name]
        dates = ts['dates']
        rain = ts['rainfall']
        water = ts['water_extent']

        # 1. Time series with smoothing (raw + smoothed lines)
        plot_timeseries(dates, rain, water, name, 
                        os.path.join(output_dir, f'timeseries_{safe_name}.png'))

        # 2. Monthly climatology (month-on-month average behaviour)
        df_month = pd.DataFrame({'date': dates, 'rainfall': rain, 'water': water})
        plot_monthly_climatology(df_month, name, 
                                 os.path.join(output_dir, f'monthly_climatology_{safe_name}.png'))

        # 3. Year-wise WRI impact analysis (answers "which year had most effect on WRI")
        yearly_df = tsa.year_wise_wri_impact(rain, water, fs, dates)
        plot_year_wise_impact(yearly_df, name, 
                              os.path.join(output_dir, f'year_impact_{safe_name}.png'))

    # Global plots (unchanged)
    plot_wri_comparison(results_df, os.path.join(output_dir, 'wri_comparison.png'))
    plot_wetland_map(wetlands_gdf, results_df, os.path.join(output_dir, 'wetland_map.html'))

    print(f"[VIZ] Phase 2 visualizations successfully saved to: {output_dir}/")

def plot_wri_comparison(results_df: pd.DataFrame, output_path: str):
    """Simple WRI bar chart for all wetlands (original function)."""
    fig, ax = plt.subplots(figsize=(10, 6))
    bars = ax.bar(results_df['wetland_name'], results_df['wri'], color=[COLORS.get(h.lower(), '#4CAF50') for h in results_df['health_class']])
    ax.set_ylabel('Wetland Resonance Index (WRI)')
    ax.set_title('WetPulse — Wetland Resonance Index Comparison')
    ax.set_xticks(range(len(results_df['wetland_name'])))
    ax.set_xticklabels(results_df['wetland_name'], rotation=45, ha='right')
    ax.set_ylim(0, 1.05)
    
    for bar in bars:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, height + 0.02, f'{height:.3f}', ha='center', va='bottom')
    
    plt.tight_layout()
    fig.savefig(output_path)
    plt.close(fig)


def plot_wetland_map(wetlands_gdf, results_df: pd.DataFrame, output_path: str):
    """Simple Folium map showing wetlands colored by WRI (original function)."""
    try:
        import folium
        m = folium.Map(location=[20.0, 78.0], zoom_start=5, tiles='CartoDB positron')
        
        for _, row in wetlands_gdf.iterrows():
            wri_row = results_df[results_df['wetland_name'] == row['name']]
            if len(wri_row) == 0:
                continue
            wri = float(wri_row.iloc[0]['wri'])
            color = COLORS.get(wri_row.iloc[0]['health_class'].lower(), '#4CAF50')
            
            folium.GeoJson(
                row['geometry'],
                name=row['name'],
                style_function=lambda x, color=color: {'fillColor': color, 'color': 'black', 'weight': 2, 'fillOpacity': 0.6}
            ).add_to(m)
            
            folium.Marker(
                location=[row['latitude'], row['longitude']],
                popup=f"<b>{row['name']}</b><br>WRI: {wri:.3f}<br>{wri_row.iloc[0]['health_class']}",
                icon=folium.Icon(color='green' if wri > 0.5 else 'red')
            ).add_to(m)
        
        m.save(output_path)
        print(f"[MAP] Interactive wetland map saved: {output_path}")
    except ImportError:
        print("[WARN] Folium not installed. Skipping map generation (pip install folium)")
