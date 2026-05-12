"""
timeseries_analysis.py
======================
Phase 2: Full version with all original functions + monthly climatology + year-wise WRI impact analysis
"""

import numpy as np
import pandas as pd
from scipy import signal as scipy_signal
from statsmodels.tsa.seasonal import STL

# ===========================================================================
# ORIGINAL CORE FUNCTIONS (required by resonance_index.py)
# ===========================================================================

def normalize_signal(x: np.ndarray) -> np.ndarray:
    """Z-score normalization"""
    std = np.std(x)
    if std < 1e-10:
        return x - np.mean(x)
    return (x - np.mean(x)) / std


def detrend_signal(x: np.ndarray, order: int = 1) -> np.ndarray:
    """Remove polynomial trend"""
    if order == 1:
        return scipy_signal.detrend(x, type='linear')
    else:
        t = np.arange(len(x))
        coeffs = np.polyfit(t, x, order)
        trend = np.polyval(coeffs, t)
        return x - trend


def compute_psd(x: np.ndarray, fs: float, nperseg: int = None) -> tuple:
    if nperseg is None:
        nperseg = min(len(x), int(2 * 365 / (1.0 / fs)))
    noverlap = nperseg // 2
    f, psd = scipy_signal.welch(x, fs=fs, nperseg=nperseg, noverlap=noverlap, window='hann', return_onesided=True)
    return f, psd


def compute_coherence(x: np.ndarray, y: np.ndarray, fs: float, nperseg: int = None) -> tuple:
    """Compute squared coherence spectrum"""
    if nperseg is None:
        nperseg = min(len(x), int(2 * 365 / (1.0 / fs)))
    noverlap = nperseg // 2
    f, coh = scipy_signal.coherence(x, y, fs=fs, nperseg=nperseg, noverlap=noverlap, window='hann')
    return f, coh


def compute_cross_correlation(x: np.ndarray, y: np.ndarray, max_lag: int = None) -> tuple:
    x_norm = normalize_signal(x)
    y_norm = normalize_signal(y)
    n = len(x_norm)
    if max_lag is None:
        max_lag = n // 2
    corr = np.correlate(x_norm, y_norm, mode='full') / n
    mid = len(corr) // 2
    lags = np.arange(-max_lag, max_lag + 1)
    correlation = corr[mid - max_lag: mid + max_lag + 1]
    return lags, correlation


def estimate_phase_lag(x: np.ndarray, y: np.ndarray, fs: float,
                       target_freq: float = None,
                       nperseg: int = None,
                       max_response_days: float = 90.0,
                       weak_corr_threshold: float = 0.3) -> dict:
    if target_freq is None:
        target_freq = 1.0 / 365.25

    # Cross-correlation peak (primary)
    lags, corr = compute_cross_correlation(x, y)
    sampling_days = 1.0 / fs
    max_response_samples = max(1, int(max_response_days / sampling_days))
    valid_mask = (lags >= 0) & (lags <= max_response_samples)
    valid_lags = lags[valid_mask]
    valid_corr = corr[valid_mask]

    if len(valid_lags) > 0:
        peak_idx = int(np.argmax(valid_corr))
        peak_lag_samples = int(valid_lags[peak_idx])
        xcorr_lag_days = float(peak_lag_samples * sampling_days)
        xcorr_peak_corr = float(valid_corr[peak_idx])
    else:
        peak_lag_samples = 0
        xcorr_lag_days = 0.0
        xcorr_peak_corr = 0.0

    # Cross-spectral phase
    f, cpsd = scipy_signal.csd(x, y, fs=fs, nperseg=nperseg or min(len(x), int(2 * 365 / (1.0 / fs))), noverlap=(nperseg or min(len(x), int(2 * 365 / (1.0 / fs)))) // 2, window='hann', return_onesided=True)
    idx = np.argmin(np.abs(f - target_freq))
    raw_phase = np.angle(cpsd[idx])
    phase_rad = raw_phase % (2 * np.pi)
    spectral_lag_days = phase_rad / (2 * np.pi * f[idx]) if f[idx] > 0 else 0.0

    use_spectral_fallback = (
        len(valid_lags) == 0 or
        (peak_lag_samples == 0 and xcorr_peak_corr < weak_corr_threshold) or
        peak_lag_samples >= max_response_samples
    )
    if use_spectral_fallback:
        lag_days = float(spectral_lag_days)
        method = "spectral_fallback"
    else:
        lag_days = float(xcorr_lag_days)
        method = "cross_correlation"

    return {
        "phase_rad": float(phase_rad),
        "phase_deg": float(np.degrees(phase_rad)),
        "lag_days": float(lag_days),
        "lag_method": method,
        "xcorr_lag_days": float(xcorr_lag_days),
        "xcorr_peak_corr": float(xcorr_peak_corr),
        "spectral_lag_days": float(spectral_lag_days),
        "frequency": float(f[idx]),
    }


def compute_amplitude_response(x: np.ndarray, y: np.ndarray, fs: float, nperseg: int = None) -> tuple:
    f, cpsd = scipy_signal.csd(x, y, fs=fs, nperseg=nperseg or min(len(x), int(2 * 365 / (1.0 / fs))), noverlap=(nperseg or min(len(x), int(2 * 365 / (1.0 / fs)))) // 2, window='hann', return_onesided=True)
    _, psd_x = compute_psd(x, fs, nperseg)
    psd_x_safe = np.maximum(psd_x, 1e-20)
    H = cpsd / psd_x_safe
    return f, np.abs(H), np.angle(H)


def compute_response_attenuation(x: np.ndarray, y: np.ndarray, fs: float, seasonal_freq: float = None, nperseg: int = None) -> float:
    if seasonal_freq is None:
        seasonal_freq = 1.0 / 365.25
    f, magnitude, _ = compute_amplitude_response(x, y, fs, nperseg)
    idx = np.argmin(np.abs(f - seasonal_freq))
    return float(magnitude[idx]) if len(magnitude) > idx else 1.0


def estimate_natural_period(y: np.ndarray, fs: float, nperseg: int = None) -> float:
    y_detrended = detrend_signal(y)
    if nperseg is None:
        nperseg = min(len(y_detrended), int(365.25 * fs))
    f, psd = compute_psd(y_detrended, fs, nperseg)
    f_min = 1.0 / 600.0
    f_max = 1.0 / 120.0
    valid_mask = (f >= f_min) & (f <= f_max)
    if not np.any(valid_mask):
        return 365.25
    f_valid = f[valid_mask]
    psd_valid = psd[valid_mask]
    f_peak = f_valid[np.argmax(psd_valid)]
    return float(1.0 / f_peak) if f_peak > 0 else 365.25


# ===========================================================================
# NEW PHASE 2 FUNCTIONS
# ===========================================================================

def monthly_climatology(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df['month'] = pd.to_datetime(df['date']).dt.month
    clim = df.groupby('month').agg({
        'rainfall_mm': ['mean', 'std'],
        'water_area_km2': ['mean', 'std']
    }).round(3)
    clim.columns = ['rain_mean', 'rain_std', 'water_mean', 'water_std']
    return clim


def year_wise_wri_impact(rainfall, water_extent, fs, dates=None, verbose=False):
    """Leave-one-year-out sensitivity analysis for the full-period WRI.

    A one-year standalone WRI is not statistically robust because Welch
    coherence and phase stability need multiple seasonal cycles. Instead, this
    function recomputes the full WRI after removing each calendar year. Positive
    impact means that year supports the final WRI; negative impact means that
    year depresses it.
    """
    if dates is None:
        return pd.DataFrame()

    try:
        from .resonance_index import compute_wri
    except ImportError:
        from src.resonance_index import compute_wri

    df = pd.DataFrame({'date': dates, 'rainfall': rainfall, 'water': water_extent})
    df['date'] = pd.to_datetime(df['date'])
    df['year'] = df['date'].dt.year
    df = df.dropna().sort_values('date')

    if df['year'].nunique() < 3:
        return pd.DataFrame()

    baseline = compute_wri(
        df['rainfall'].values,
        df['water'].values,
        fs,
        dates=df['date'].values,
    )
    baseline_wri = float(baseline['wri'])

    yearly_results = []
    for year, group in df.groupby('year'):
        remaining = df[df['year'] != year]
        if remaining['year'].nunique() < 2 or len(remaining) < 60:
            continue

        without_year = compute_wri(
            remaining['rainfall'].values,
            remaining['water'].values,
            fs,
            dates=remaining['date'].values,
        )
        wri_without_year = float(without_year['wri'])
        impact = baseline_wri - wri_without_year

        yearly_results.append({
            'year': year,
            'wri': impact,
            'impact_on_wri': impact,
            'wri_without_year': wri_without_year,
            'baseline_wri': baseline_wri,
            'n_observations_removed': int(len(group)),
        })
        
    yearly_df = pd.DataFrame(yearly_results)
    if not yearly_df.empty:
        yearly_df['impact_rank'] = yearly_df['impact_on_wri'].abs().rank(ascending=False)
        if verbose:
            print("\n=== LEAVE-ONE-YEAR-OUT WRI IMPACT ANALYSIS ===")
            print(yearly_df.sort_values('impact_rank').to_string(index=False))
    return yearly_df


# Keep all other original functions if they exist in your file (they are now included above)
