"""
resonance_index.py
==================
Wetland Resonance Index (WRI) computation.

The WRI is a composite metric quantifying the strength and quality of
the hydrological coupling between rainfall and wetland water extent.

WRI = Cs × Φs × Dh

Components:
    Cs  — Seasonal coherence γ²(fs)
    Φs  — Phase stability (inter-annual consistency of phase lag)
    Dh  — Response attenuation health: np.clip(|H(f_annual)|, 0, 1)

Each component is in [0, 1], so WRI ∈ [0, 1].
A high WRI indicates a healthy wetland with strong, coherent, well-coupled
seasonal resonance with rainfall. A low WRI indicates hydrological
degradation or disconnection.
"""

import numpy as np
from . import timeseries_analysis as tsa


# ===========================================================================
# WRI Components
# ===========================================================================

def compute_seasonal_coherence(rainfall: np.ndarray,
                               water_extent: np.ndarray,
                               fs: float,
                               seasonal_freq: float = None) -> float:
    """
    Compute seasonal coherence Cs = γ²(fs).

    Measures the strength of the linear rainfall–water extent coupling
    at the seasonal (annual) frequency.

    Ecological meaning:
        Cs → 1: Rainfall almost perfectly predicts water extent seasonality
        Cs → 0: Wetland is disconnected from rainfall or dominated by
                 nonlinear/non-rainfall processes

    Args:
        rainfall:      Rainfall time series (normalized)
        water_extent:  Water extent time series (normalized)
        fs:            Sampling frequency (cycles/day)
        seasonal_freq: Seasonal frequency (default: 1/365.25 day⁻¹)

    Returns:
        Cs value ∈ [0, 1]
    """
    if seasonal_freq is None:
        seasonal_freq = 1.0 / 365.25

    f, coh = tsa.compute_coherence(rainfall, water_extent, fs)

    # Find seasonal frequency bin
    idx = np.argmin(np.abs(f - seasonal_freq))
    Cs = float(coh[idx])

    return max(0.0, min(1.0, Cs))


def compute_phase_stability(rainfall: np.ndarray,
                            water_extent: np.ndarray,
                            fs: float,
                            samples_per_year: int = None,
                            seasonal_freq: float = None,
                            dates=None,
                            min_samples_per_year: int = 20,
                            return_info: bool = False):
    """
    Compute phase stability index Φs using circular statistics.

    For each individual year, computes the phase lag at the seasonal
    frequency. The mean resultant length of the annual phase vectors
    quantifies how consistent the timing is from year to year.

    Ecological meaning:
        Φs → 1: Phase lag is identical every year → predictable seasonal rhythm
        Φs → 0: Phase lag varies randomly → chaotic, unpredictable hydrology

    Args:
        rainfall:          Full rainfall time series (must span multiple years)
        water_extent:      Full water extent time series
        fs:                Sampling frequency (cycles/day)
    samples_per_year:  Number of samples per year (auto-computed if None)
    seasonal_freq:     Seasonal frequency
    dates:             Optional date array. If provided, phase stability is
                       computed by calendar year instead of fixed sample blocks.
    min_samples_per_year: Minimum observations required for a year to be used.
    return_info:       If True, return a dict with value and QA fields.

    Returns:
        Φs value ∈ [0, 1]
    """
    if seasonal_freq is None:
        seasonal_freq = 1.0 / 365.25

    annual_phases = []
    years_used = []

    if dates is not None:
        import pandas as pd
        df = pd.DataFrame({
            "date": pd.to_datetime(dates),
            "rainfall": rainfall,
            "water_extent": water_extent,
        }).dropna()
        df["year"] = df["date"].dt.year

        for year, group in df.groupby("year"):
            if len(group) < min_samples_per_year:
                continue
            phase_info = tsa.estimate_phase_lag(
                group["rainfall"].values,
                group["water_extent"].values,
                fs,
                target_freq=seasonal_freq
            )
            annual_phases.append(phase_info["phase_rad"])
            years_used.append(int(year))
    else:
        if samples_per_year is None:
            sampling_interval = 1.0 / fs  # days between samples
            samples_per_year = int(365.25 / sampling_interval)

        n = len(rainfall)
        n_years = n // samples_per_year

        for yr in range(n_years):
            start = yr * samples_per_year
            end = start + samples_per_year
            if end > n:
                break

            rain_yr = rainfall[start:end]
            water_yr = water_extent[start:end]

            phase_info = tsa.estimate_phase_lag(rain_yr, water_yr, fs,
                                                target_freq=seasonal_freq)
            annual_phases.append(phase_info["phase_rad"])
            years_used.append(yr)

    if len(annual_phases) < 2:
        result = {
            "value": 0.5,
            "years_used": years_used,
            "n_years_used": len(years_used),
        }
        return result if return_info else result["value"]

    # Mean resultant length (circular statistics)
    phase_vectors = np.exp(1j * np.array(annual_phases))
    Phi_s = float(np.abs(np.mean(phase_vectors)))

    result = {
        "value": max(0.0, min(1.0, Phi_s)),
        "years_used": years_used,
        "n_years_used": len(years_used),
    }
    return result if return_info else result["value"]


# ===========================================================================
# Composite WRI
# ===========================================================================

def compute_wri(rainfall: np.ndarray,
                water_extent: np.ndarray,
                fs: float,
                seasonal_freq: float = None,
                dates=None,
                **kwargs) -> dict:
    """
    Compute the Wetland Resonance Index and all diagnostic components.

    WRI = Cs × Φs × Dh

    This is the primary diagnostic metric of WetPulse. A single number
    in [0, 1] summarizing the hydrological health of the wetland based
    on its resonance characteristics with rainfall.

    Components:
        Cs  — Seasonal coherence γ²(f_annual)
        Φs  — Phase stability (inter-annual circular mean resultant length)
        Dh  — Response attenuation: np.clip(|H(f_annual)|, 0, 1)
              For z-score normalized signals this reflects how faithfully
              the wetland reproduces the seasonal rainfall amplitude.
              Values near 1 indicate strong coherent gain; values near 0
              indicate attenuation or structural disconnection.

    Args:
        rainfall:      Rainfall time series (raw or normalized)
        water_extent:  Water extent time series (raw or normalized)
        fs:            Sampling frequency (cycles/day, e.g., 1/12)
        seasonal_freq: Seasonal frequency (default: 1/365.25)
        **kwargs:      Accepted but ignored for backward-compatibility
                       (removes zeta_opt, sigma_zeta without breaking callers)

    Returns:
        Dictionary with:
            wri:                  Composite WRI score
            seasonal_coherence:   Cs component
            phase_stability:      Φs component
            damping_health:       Dh component (response attenuation, clipped)
            response_attenuation: |H(f_annual)| raw value
            phase_lag_days:       Estimated phase lag in days (0–90)
            natural_period_days:  Dominant spectral period in days
            amplitude_ratio:      Transfer function gain at seasonal freq
            health_class:         String classification
    """
    if seasonal_freq is None:
        seasonal_freq = 1.0 / 365.25

    # Normalize and detrend both signals
    rain_proc = tsa.normalize_signal(tsa.detrend_signal(rainfall))
    water_proc = tsa.normalize_signal(tsa.detrend_signal(water_extent))

    # Component 1: Seasonal coherence
    Cs = compute_seasonal_coherence(rain_proc, water_proc, fs, seasonal_freq)

    # Component 2: Phase stability
    phase_stability_info = compute_phase_stability(
        rain_proc,
        water_proc,
        fs,
        seasonal_freq=seasonal_freq,
        dates=dates,
        return_info=True
    )
    Phi_s = phase_stability_info["value"]

    # Component 3: Response attenuation health
    # |H(f_annual)| measures the wetland's coherent seasonal gain.
    # Clipping to [0, 1] converts raw transfer function magnitude into a
    # health score: gains > 1 (amplifying basins) are treated as healthy (=1).
    response_attenuation = tsa.compute_response_attenuation(
        rain_proc, water_proc, fs, seasonal_freq=seasonal_freq
    )
    Dh = float(np.clip(response_attenuation, 0.0, 1.0))

    # Composite WRI
    wri = Cs * Phi_s * Dh

    # Additional diagnostics
    phase_info = tsa.estimate_phase_lag(rain_proc, water_proc, fs,
                                        target_freq=seasonal_freq)

    # Natural period from Welch PSD peak (non-parametric)
    natural_period_days = tsa.estimate_natural_period(water_proc, fs)

    # Amplitude ratio at seasonal frequency (same as response_attenuation here,
    # retained as a named field for backward-compatibility with downstream code)
    f_tf, H_mag, _ = tsa.compute_amplitude_response(rain_proc, water_proc, fs)
    idx_s = np.argmin(np.abs(f_tf - seasonal_freq))
    amplitude_ratio = float(H_mag[idx_s]) if len(H_mag) > idx_s else 1.0

    health_class = classify_health(wri)

    return {
        "wri": round(float(wri), 4),
        "seasonal_coherence": round(float(Cs), 4),
        "phase_stability": round(float(Phi_s), 4),
        "phase_stability_years": int(phase_stability_info["n_years_used"]),
        "phase_stability_year_list": phase_stability_info["years_used"],
        "damping_health": round(float(Dh), 4),
        "response_attenuation": round(float(response_attenuation), 4),
        "phase_lag_days": round(float(phase_info["lag_days"]), 1),
        "phase_lag_method": phase_info["lag_method"],
        "xcorr_lag_days": round(float(phase_info["xcorr_lag_days"]), 1),
        "xcorr_peak_corr": round(float(phase_info["xcorr_peak_corr"]), 4),
        "spectral_lag_days": round(float(phase_info["spectral_lag_days"]), 1),
        "natural_period_days": round(float(natural_period_days), 1),
        "amplitude_ratio": round(float(amplitude_ratio), 4),
        "health_class": health_class,
    }


def classify_health(wri: float) -> str:
    """
    Classify wetland health based on WRI value.

    Classification scheme:
        0.7–1.0  →  Excellent  — strong resonance, intact wetland
        0.5–0.7  →  Good       — moderate resonance, largely functional
        0.3–0.5  →  Fair       — weakened coupling, measurable degradation
        0.1–0.3  →  Poor       — weak response, significant disruption
        0.0–0.1  →  Critical   — near-complete hydrological disconnection

    Args:
        wri: Wetland Resonance Index value

    Returns:
        Health classification string
    """
    if wri >= 0.7:
        return "Excellent"
    elif wri >= 0.5:
        return "Good"
    elif wri >= 0.3:
        return "Fair"
    elif wri >= 0.1:
        return "Poor"
    else:
        return "Critical"


if __name__ == "__main__":
    np.random.seed(42)
    fs = 1.0 / 12
    t = np.arange(0, 6 * 365, 12)
    omega = 2 * np.pi / 365.25

    # Healthy wetland: strong correlation, small phase lag
    rain = np.sin(omega * t) + 0.15 * np.random.randn(len(t))
    water = 0.8 * np.sin(omega * t - 0.5) + 0.1 * np.random.randn(len(t))

    result = compute_wri(rain, water, fs)
    print("=== WRI Test (Healthy Wetland) ===")
    for k, v in result.items():
        print(f"  {k}: {v}")
