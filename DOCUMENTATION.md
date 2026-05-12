# WetPulse — Comprehensive Technical Documentation

**Project:** Satellite-Based Wetland Health Assessment Using Hydrological Signal Resonance  
**Study Area:** Seven Indian Ramsar Wetlands  
**Data Sources:** Sentinel-1 SAR · CHIRPS Rainfall · SRTM Elevation (Google Earth Engine)  
**Core Metric:** Wetland Resonance Index (WRI)

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Study Area — Indian Ramsar Wetlands](#2-study-area--indian-ramsar-wetlands)
3. [Datasets and Why Each Was Chosen](#3-datasets-and-why-each-was-chosen)
4. [System Architecture](#4-system-architecture)
5. [Layer 1 — Data Acquisition (Google Earth Engine)](#5-layer-1--data-acquisition-google-earth-engine)
6. [Layer 2 — Data Processing](#6-layer-2--data-processing)
7. [Layer 3 — Signal Analysis Framework](#7-layer-3--signal-analysis-framework)
8. [The Wetland Resonance Index (WRI)](#8-the-wetland-resonance-index-wri)
9. [Health Classification](#9-health-classification)
10. [Dashboard and Visualization](#10-dashboard-and-visualization)
11. [Results Interpretation — Vembanad Lake](#11-results-interpretation--vembanad-lake)
12. [Pipeline Audit and Refinements](#12-pipeline-audit-and-refinements)
13. [Limitations and Future Work](#14-limitations-and-future-work)
14. [Glossary](#15-glossary)

---

## 1. Project Overview

### What is WetPulse?

WetPulse is an automated, end-to-end pipeline that measures the **hydrological health** of wetlands by studying how well a wetland's water extent responds to rainfall over time. The core insight is simple:

> A healthy wetland *breathes* with rainfall — its water level rises after rain and falls in dry periods, with a predictable, stable timing. A degraded wetland loses this rhythmic coupling: it may stop responding to rain at all, or respond erratically.

WetPulse turns this intuition into a quantitative number — the **Wetland Resonance Index (WRI)** — using satellite imagery processed entirely on Google Earth Engine (GEE), requiring no in-situ sensors or fieldwork.

### Why Does This Matter?

Wetlands cover less than 3% of Earth's surface but support 40% of the world's species and provide services worth an estimated USD 47 trillion/year (water purification, flood buffering, carbon storage, fisheries). India's Ramsar-listed wetlands are under severe pressure from drainage for agriculture, urban encroachment, groundwater extraction, and altered river flows. Traditional monitoring relies on periodic field surveys — expensive, slow, and spatially limited. WetPulse provides continuous, satellite-derived health scores for any wetland boundary on Earth, updated whenever new Sentinel-1 data is available.

---

## 2. Study Area — Indian Ramsar Wetlands

The Ramsar Convention (1971) is an international treaty for the conservation of wetlands. India has 75 Ramsar sites. WetPulse currently monitors seven of the most ecologically significant:

| Wetland | State | Area (km²) | Type | Ecological Significance |
|---|---|---|---|---|
| Chilika Lake | Odisha | 1,165 | Lacustrine/Coastal | Asia's largest brackish lagoon; flamingo & migratory bird habitat |
| Keoladeo NP | Rajasthan | 29 | Palustrine/Marsh | UNESCO World Heritage; Siberian crane wintering ground |
| Loktak Lake | Manipur | 287 | Lacustrine | World's only floating phumdis (biomass islands); Sangai deer habitat |
| Sambhar Lake | Rajasthan | 240 | Saline/Lacustrine | India's largest inland salt lake; flamingo breeding ground |
| Vembanad Lake | Kerala | 1,512 | Lacustrine/Coastal | Kerala's largest lake; Kuttanad below-sea-level farming |
| Wular Lake | J&K | 189 | Lacustrine | Largest freshwater lake in South Asia; snow-fed + monsoon-fed |
| Harike Wetland | Punjab | 86 | Riverine | Beas–Sutlej confluence; critical wintering bird habitat |

All seven receive the **Indian Summer Monsoon (ISM)** as their primary hydrological forcing, making them ideal for seasonal resonance analysis. The ISM delivers roughly 70–90% of annual rainfall during June–September, creating a strong, repeatable annual signal that drives water extent changes — exactly what WetPulse is designed to detect.

---

## 3. Datasets and Why Each Was Chosen

### 3.1 Sentinel-1 SAR (Water Extent Signal)

**What it is:** Sentinel-1 is a pair of European Space Agency satellites (1A and 1B) carrying a **C-band Synthetic Aperture Radar (SAR)** sensor operating at 5.4 GHz.

**Why SAR, not optical?** India's monsoon season (Jun–Sep) is completely cloud-covered. Optical sensors (Landsat, Sentinel-2) cannot see through clouds, making them useless during the wettest months — precisely when water extent changes most. SAR uses **microwave pulses** that penetrate clouds and rain and reflect off the surface. Open water returns almost no signal to the satellite (the flat surface scatters energy away), producing very low **backscatter values (dB)**, while land returns strong signals. This makes SAR ideal for mapping water even under heavy monsoon cloud cover.

**Polarisations used:**
- **VV (Vertical-Vertical):** Transmit vertical, receive vertical. Best for distinguishing open water from bare land.
- **VH (Vertical-Horizontal):** Cross-polarised. More sensitive to volume scattering in vegetation; helps detect flooded vegetation (where water exists under a plant canopy but might not appear as open water in VV).

Using `VV < threshold OR VH < threshold` captures both open water and flooded vegetation.

**Thresholds:** Historically, fixed values of VV < −16 dB and VH < −22 dB were used. WetPulse now uses **adaptive Otsu thresholding** (explained in Section 5).

**Revisit time:** Sentinel-1 revisits the same location every 6–12 days (depending on latitude and orbital overlap). This gives approximately 2–4 observations per month — sufficient for tracking seasonal water dynamics.

**Scale used:** 30 metres per pixel (native IW mode resolution is ~10 m but 30 m is used for GEE computational efficiency).

### 3.2 CHIRPS Rainfall (Forcing Signal)

**What it is:** CHIRPS (Climate Hazards Group InfraRed Precipitation with Station data) is a quasi-global (50°S–50°N) rainfall dataset produced by the University of California Santa Barbara.

**How it works:** CHIRPS blends three data sources: (a) Cold Cloud Duration (CCD) from geostationary infrared satellites (a proxy for convective rainfall), (b) TRMM and GPM satellite precipitation estimates, and (c) in-situ rain gauge records. The fusion uses statistical regression to produce a calibrated dataset.

**Resolution:** CHIRPS provides **pentadal** (5-day composite) rainfall in mm at 0.05° spatial resolution (~5 km).

**Why CHIRPS, not station data?** Indian rain gauge networks are sparse, especially in difficult terrain (Manipur, J&K). CHIRPS provides full spatial coverage over every wetland boundary, regardless of whether a gauge is nearby. It has been extensively validated over India and performs well for monsoon conditions.

**Why pentadal, not daily?** Wetland hydrology responds to cumulative rainfall, not individual rainfall events. A single intense storm may not raise a large lake's water level, but sustained monsoon rainfall over 5–10 days will. The pentadal aggregation reduces noise while preserving the seasonal signal that drives water extent changes.

### 3.3 SRTM Elevation (Terrain Context)

**What it is:** The Shuttle Radar Topography Mission (SRTM, 2000) produced near-global elevation data at 30 m resolution.

**Why elevation?** Wetland hydrology depends heavily on topography:
- Flat basins (low slope, small elevation range) fill quickly and hold water longer → expected strong resonance.
- Steep catchments drain rapidly → shorter lags, flashier responses.
- Elevation range and mean slope are reported as context metadata for interpreting WRI values.

SRTM is used for contextual information only, not for signal analysis. It is fetched once per wetland (it does not change over time).

---

## 4. System Architecture

WetPulse follows a strict **three-layer architecture** that separates acquisition, processing, and analysis. Each layer caches its outputs so the pipeline can be resumed without re-fetching data from GEE.

```
┌─────────────────────────────────────────────────────────────────┐
│                    LAYER 1: ACQUISITION                         │
│  src/data_ingestion.py  ←  Google Earth Engine                  │
│                                                                  │
│  Sentinel-1 SAR → water_area_km2 time series (CSV)             │
│  CHIRPS Pentadal → rainfall_mm time series (CSV)                │
│  SRTM → elevation statistics (JSON)                             │
│                           ↓ cached in raw_data/                 │
├─────────────────────────────────────────────────────────────────┤
│                    LAYER 2: PROCESSING                          │
│  src/processing.py                                              │
│                                                                  │
│  Interval rainfall integration (rain summed per SAR window)     │
│  Linear interpolation of minor gaps                             │
│                           ↓ cached in processed_data/ (ARD CSV) │
├─────────────────────────────────────────────────────────────────┤
│                    LAYER 3: ANALYSIS                            │
│  src/resonance_index.py  ←  src/timeseries_analysis.py         │
│                                                                  │
│  Signal preprocessing (detrend, normalize)                      │
│  Welch PSD → Natural Period                                     │
│  Coherence, Phase Lag, Response Attenuation                     │
│  WRI = Cs × Φs × Dh                                            │
│                           ↓ cached in analysis_data/ (JSON)     │
└─────────────────────────────────────────────────────────────────┘
                            ↓
              Dashboard (Plotly + Leaflet) + Matplotlib Plots
```

Each layer is controlled by `src/main_pipeline.py`. The cache system means that if GEE is unreachable, the pipeline still runs on previously downloaded data.

**Refreshing after code changes:** Run `python refresh_pipeline.py` to clear `analysis_data/*.json` and `processed_data/*.csv`, rerun the pipeline (using cached `raw_data/`), and regenerate dashboard JSON. This avoids re-fetching from GEE.

---

## 5. Layer 1 — Data Acquisition (Google Earth Engine)

### 5.1 Active Pulse Zone & Boundary Justification

A common question in wetland boundary demarcation is: **"Why analyze these specific pixels and not the entire administrative wetland area?"** 

A large lake like Vembanad (1,512 km²) has zones that are **permanently flooded** (which never change) and zones that are **never flooded** (dry land within the administrative buffer). Neither provides useful information about seasonal dynamics. The meaningful signal comes exclusively from the **seasonally dynamic fringe** — areas that flood during the monsoon and dry out in the dry season.

To ensure our boundaries are scientifically defensible rather than arbitrary bounding boxes, WetPulse isolates this zone using the **JRC Global Surface Water** dataset (Joint Research Centre, 35-year Landsat record, *Pekel et al., 2016*). Pixels where water occurs between **10% and 90%** of the time are classified as the "Active Pulse Zone." This mask is applied to every SAR image so only the seasonally variable water area is tracked.

**Professor-Ready Boundary Validation Table:**
| Standard Approach | WetPulse (JRC 10-90% Method) | Justification / Advantage |
|-------------------|-----------------------------|---------------------------|
| Administrative Boundaries | Hydrologically active pixels only | Administrative boundaries often include dry land, settlements, and permanent deep water, diluting the seasonal signal. |
| Bounding Box (BBox) | Data-driven pixel mask | BBoxes arbitrarily include non-wetland terrain. The JRC mask ensures *every analyzed pixel* has a history of seasonal inundation. |
| Permanent Water Mask | 10%–90% occurrence filtered | Permanent water (>90% occurrence) acts as a static baseline and does not "pulse" with rainfall. Excluding it isolates the dynamic response. |
| Manual Digitization | Automated, replicable across 75 sites | Removes human bias and allows the pipeline to scale globally using identical rules. |

*Reference: Pekel, J.-F., Cottam, A., Gorelick, N., & Belward, A. S. (2016). High-resolution mapping of global surface water and its long-term changes. Nature, 540(7633), 418-422.*

### 5.2 Speckle Filtering

SAR images have **speckle** — a salt-and-pepper noise pattern caused by random constructive and destructive interference of radar waves scattered from many small targets within a pixel. Speckle can cause individual pixels to appear as water even in dry land, or vice versa.

WetPulse applies a **3×3 focal median filter** (`focal_median(radius=1, kernelType='square', units='pixels')`) to each image before water classification. The median filter replaces each pixel with the median of its 3×3 neighbourhood, eliminating isolated speckle noise while preserving the sharp edges of water bodies.

**Why median, not mean?** The mean is pulled by extreme values. A single speckle pixel at −40 dB surrounded by land pixels at −8 dB would drag the mean down. The median is robust to outliers.

### 5.3 Adaptive Otsu Thresholding

**The problem with fixed thresholds:** The standard VV < −16 dB threshold was calibrated for global average conditions. But SAR backscatter depends on wind speed (rough water surfaces scatter more energy back, making water look less dark), moisture content of land, vegetation type, and incidence angle. In calm conditions, Sambhar Lake (saline, flat, wind-sheltered) might need a threshold of −18 dB; during a monsoon storm when wind ruffles the lake surface, the same lake might need −12 dB. A fixed threshold is wrong for at least one condition.

**Otsu's algorithm:** Developed by Nobuyuki Otsu (1979), this is a classic image segmentation method that automatically finds the optimal threshold to separate two classes (water vs. land) by **maximising the between-class variance**.

For a histogram of backscatter values, define:
- `w_B(t)` = weight (fraction of pixels) below threshold `t` → background class
- `w_F(t)` = weight of pixels above `t` → foreground class
- `μ_B(t)`, `μ_F(t)` = mean backscatter of each class

The Otsu threshold maximises:

```
σ²_between(t) = w_B(t) × w_F(t) × [μ_B(t) − μ_F(t)]²
```

This is iterated over all histogram bins. The threshold at maximum `σ²_between` is the one that best separates the bimodal distribution of water (dark) and land (bright).

**Implementation in WetPulse:** A median composite of all Sentinel-1 images over the study period is computed. This composite is smoothed with a focal median to remove speckle. A histogram (200 bins) is extracted over the Active Pulse Zone geometry. Otsu's algorithm runs client-side in Python on this histogram. The resulting thresholds are applied to **each individual image**.

**VV and VH thresholds are computed separately** because water response in VV and VH has different dynamic ranges. Computing a joint threshold would bias the result toward the more energetic channel.

### 5.4 Temporal Smoothing

After extracting the water area time series, a **3-timestep rolling median** is applied. This removes isolated outlier acquisitions (e.g., a single image contaminated by surface waves giving anomalously low water area) without shifting the seasonal signal.

### 5.5 Data Collection Verification

The data collection pipeline has been audited for correctness. The following checks confirm that data is taken and collected as intended:

**Sentinel-1 SAR:**
- **Collection:** `COPERNICUS/S1_GRD`, filtered to IW mode, VV+VH polarisation, single orbit (default DESCENDING).
- **Band usage:** VV and VH are provided by GEE in **dB** (log scaling applied during preprocessing; typical range −50 to 1 dB). No conversion is needed — Otsu thresholds are applied directly in dB.
- **Output:** Each image yields one row: `date` (acquisition timestamp), `water_area_km2` (sum of water pixel areas within the Active Pulse Mask, in km²).
- **Validation:** `acquisition.py` checks for non-empty data, required columns (`date`, `water_area_km2`), and non-negative area.

**CHIRPS Rainfall:**
- **Collection:** `UCSB-CHG/CHIRPS/PENTAD` — pentadal (5-day) composites.
- **Band usage:** The `precipitation` band is reduced via `ee.Reducer.mean()` over the wetland geometry. The band is in mm; values are stored as `rainfall_mm`.
- **Output:** One row per pentad: `date` (pentad end date), `rainfall_mm` (catchment-averaged rainfall). Negative values are clipped to zero.
- **Validation:** Non-empty data, required columns (`date`, `rainfall_mm`), non-negative rainfall.

**SRTM Elevation:**
- **Collection:** `USGS/SRTMGL1_003`, band `elevation` (metres).
- **Output:** Single JSON with `elevation_mean`, `elevation_min`, `elevation_max`, `elevation_std`, `slope_mean`, `slope_max`.
- **Validation:** All keys present, `elevation_max ≥ elevation_min`.

**Caching and flow:** Raw data is cached in `raw_data/{wetland}_sentinel1.csv`, `{wetland}_chirps.csv`, `{wetland}_srtm.json`. The acquisition layer uses exponential backoff (5 retries) on GEE API failures. Processing reads these CSVs and produces the ARD. No data is dropped between layers except rows with NaN after alignment.

**Potential issues (documented, not bugs):**
- **CHIRPS scale:** `reduceRegion` uses 5000 m scale for CHIRPS (coarser than the 0.05° native resolution) for GEE performance. This slightly smooths the rainfall field but does not alter the temporal structure.
- **Sentinel-1 orbit:** A single orbit (DESCENDING) is used. Using both orbits would double the temporal resolution but introduce viewing-geometry differences between acquisitions; the current choice favours consistency.

### 5.6 Data Collection Correctness — End-to-End Analysis

The following analysis confirms that data is taken and collected correctly from acquisition through to analysis.

| Stage | What Happens | Correctness |
|-------|--------------|-------------|
| **S1 acquisition** | GEE returns VV/VH in dB; Otsu thresholds applied per band; water = VV < thresh OR VH < thresh; Active Pulse Mask (JRC 10–90%) restricts to seasonal fringe; pixel area summed in km² | ✓ Correct. dB units match GEE; OR logic captures open water + flooded vegetation; JRC mask avoids permanent/never-flooded zones. |
| **CHIRPS acquisition** | `UCSB-CHG/CHIRPS/PENTAD`; band `precipitation` (mm); `Reducer.mean()` over wetland geometry; negative values clipped to 0 | ✓ Correct. Pentadal composites match wetland-scale forcing; mm units preserved. |
| **SRTM acquisition** | `USGS/SRTMGL1_003` elevation (m); slope derived; stats over wetland | ✓ Correct. One-time fetch; used for context only. |
| **Regular-grid integration** | Duplicate SAR dates are aggregated, water area is interpolated to a 12-day grid, and CHIRPS rainfall is summed in each 12-day interval | ✓ Correct. Replaces nearest-neighbour and makes the ARD compatible with spectral analysis assumptions. |
| **First observation** | T_0 uses interval (rain_min − 1 day, T_0] | ✓ Correct. Includes all rainfall from record start to first SAR date. |
| **ARD output** | `date`, `rainfall_mm`, `water_area_km2`, `water_observed`, `source_gap_days`, `large_gap_flag` on a regular 12-day grid | ✓ Correct. Clean paired time series for spectral analysis, with interpolation QA retained. |
| **Dashboard prep** | `prepare_dashboard_data.py` reads ARD + analysis JSON; detrends before cross-correlation; bundles `natural_period_days`, `phase_lag_days`, `response_attenuation` | ✓ Correct. Matches pipeline detrending; fallbacks for legacy caches. |

**Summary:** Data collection and processing are hydrologically sound. The interval integration (Section 6.2) is the critical fix — it ensures rainfall forcing is not underestimated. The Otsu + speckle filtering pipeline produces robust water extent estimates across varied wetland conditions.

---

## 6. Layer 2 — Data Processing

### 6.1 The Temporal Alignment Problem

Sentinel-1 acquires images approximately every 12 days. CHIRPS provides pentadal (5-day) rainfall composites. These two time grids do not align — each SAR observation falls between two or more rainfall pentads.

**The old approach (nearest-neighbour merge):** Used `pd.merge_asof(direction='nearest')` to find the closest CHIRPS pentad to each SAR date and assign that single pentad's rainfall to the observation. This silently **drops all rainfall that fell between consecutive SAR acquisitions**. For a 12-day SAR window, this could discard up to 2 full pentads of rainfall.

**Example of the problem:**
```
SAR acquisitions:  Jan 1 ────────────────── Jan 13
CHIRPS pentads:    Jan 1–5  Jan 6–10  Jan 11–15
Rainfall (mm):       30       45          20

Old method: assigns only the "nearest" pentad ≈ 45 mm (Jan 6–10)
Correct:    total rainfall between Jan 1 and Jan 13 = 30 + 45 + 20 = 95 mm
```

The nearest-neighbour method underestimates the rainfall forcing by up to 65% in this example.

### 6.2 Interval Integration (Correct Method)

WetPulse's processing layer now uses a **regular 12-day analysis grid**. Duplicate SAR dates are first collapsed with the median water area. Water area is interpolated onto the 12-day grid, and all CHIRPS pentadal rainfall values in each half-open interval **(T_i - 12 days, T_i]** are summed. This preserves rainfall volume while giving the signal-processing layer a uniform cadence.

```python
# For each regular-grid date T_i:
mask = (rain['date'] > T_i - 12 days) & (rain['date'] <= T_i)
accumulated_rain = rain.loc[mask, 'rainfall_mm'].sum()
```

This preserves total precipitation volumes and correctly represents the forcing for each regular analysis window. Interpolated water rows include QA flags (`water_observed`, `source_gap_days`, `large_gap_flag`) so large source-data gaps remain visible in the results.

---

## 7. Layer 3 — Signal Analysis Framework

All analysis uses the paired time series:
- **x(t)** = accumulated rainfall (mm) — the **input** / forcing signal  
- **y(t)** = active water area (km²) — the **output** / response signal

Both signals are **pre-processed** before any analysis:

### 7.1 Signal Preprocessing

**Step 1 — Linear detrending:** A linear trend is subtracted using least-squares regression (`scipy.signal.detrend`). This removes long-term wetting or drying trends (e.g., a lake losing area over 6 years due to encroachment). Without detrending, the trend dominates the Power Spectral Density at the lowest frequencies, masking the annual seasonal peak.

**Step 2 — Z-score normalisation:**
```
x_norm = (x − mean(x)) / std(x)
```
This centres both signals at zero and scales them to unit variance. Without normalisation, rainfall (in mm) and water area (in km²) cannot be compared or combined because they have completely different units and magnitudes. After normalisation, a value of +1 means "one standard deviation above the seasonal mean" for both signals, making comparison meaningful.

### 7.2 Welch Power Spectral Density

The **Power Spectral Density (PSD)** shows how much variance in a signal exists at each frequency. For a monsoon-driven wetland, the PSD should show a clear peak near 1/365.25 days⁻¹ (the annual frequency), confirming seasonal structure.

**Welch's method** (1967) estimates the PSD by:
1. Dividing the signal into overlapping segments (50% overlap)
2. Applying a Hann window to each segment to suppress spectral leakage
3. Computing the FFT of each windowed segment
4. Averaging the squared magnitudes across segments

Averaging reduces the variance of the estimate compared to a single FFT of the full signal.

**Frequency search constraint:** WetPulse restricts the natural period search to **120–600 days** (f ∈ [1/600, 1/120] cycles/day). A **1-year Welch segment** is used (instead of the default 2-year segment) to give finer frequency resolution around the annual peak. This prevents:
- **Low end (> 600 days):** Multi-year secular trends and edge-of-resolution bins (e.g. 720-day) masquerading as the dominant period
- **High end (< 120 days):** Sub-seasonal noise or sensor artefacts

If the wetland is healthy and driven by the Indian Summer Monsoon, the PSD peak should fall near 365 days. Ephemeral wetlands (e.g. Sambhar salt lake) may show a sub-annual peak (e.g. 120 days) reflecting multiple fill–drain cycles per year.

### 7.3 Cross-Correlation and Phase Lag

**Cross-correlation** measures how similar two signals are when one is shifted in time relative to the other. Formally:

```
C(τ) = (1/N) Σ x_norm(t) × y_norm(t + τ)
```

where τ is the **lag** (time shift). If rainfall and water extent are well-correlated with the water peaking τ days after rainfall, the cross-correlation will be maximised at lag τ.

**Physical constraint — 90-day window:** Wetlands cannot respond *before* rainfall (negative lags are physically impossible). WetPulse constrains the **cross-correlation** peak search to **0 ≤ lag ≤ 90 days** to prevent multi-year harmonic aliasing (e.g. matching July rain to January water at 180 days, or to next-year July at 365 days).

**Spectral fallback for ambiguous cases:** When the cross-correlation peak is weak, dominated by zero lag, or hits the 90-day response-window boundary, the pipeline falls back to the **cross-spectral phase** estimate. The reported lag can exceed 90 days (for example Chilika, Harike, and Loktak), indicating that local rainfall is not the only or dominant timing driver. In snow-fed, coastal, river-regulated, or lagoon systems, this is a diagnostic of more complex hydrology rather than an automatic error.

**Time-unit conversion:** Lag is always expressed in **physical days** (not sample indices). After regularization the cross-correlation signal uses a 12-day cadence, so the conversion is: `lag_days = lag_index x 12`.

**95% Confidence Interval:** Under the null hypothesis H₀: ρ(τ) = 0 (no correlation at this lag), the correlation values follow an approximate normal distribution with standard deviation 1/√N, where N is the number of observations. Any correlation outside ±1.96/√N is statistically significant at the 5% level.

*Note:* This assumes independent observations, which is only approximately true for time series with seasonal structure. The CI is used for visual guidance, not formal hypothesis testing.

### 7.4 Coherence

**Squared coherence** γ²(f) at frequency f measures the fraction of variance in the water extent signal that can be linearly explained by rainfall at that frequency:

```
γ²(f) = |S_xy(f)|² / [S_xx(f) × S_yy(f)]
```

where:
- `S_xy(f)` = Cross-Power Spectral Density (complex-valued)
- `S_xx(f)` = PSD of rainfall (input)
- `S_yy(f)` = PSD of water extent (output)

γ²(f) is always in [0, 1]. A value of 1 at the annual frequency means rainfall *perfectly* explains the seasonal variation in water extent. A value of 0 means the two signals are completely unrelated at that frequency — the wetland is hydrologically disconnected from its rainfall forcing.

### 7.5 Empirical Transfer Function and Response Attenuation

The **transfer function** H(f) describes how the wetland *transforms* the rainfall input into a water extent output at each frequency:

```
H(f) = S_xy(f) / S_xx(f)
```

**Directionality is critical:** Rainfall x is the **input** (cause) and water extent y is the **output** (effect). Computing the transfer function in the reverse direction (H = S_yx/S_yy) would give the inverse: how much rainfall is needed per unit of water change. Only the rainfall→water direction is physically meaningful.

The **magnitude** |H(f)| at the annual frequency is called the **Response Attenuation**:

```
ResponseAttenuation = |H(f_annual)|  where  f_annual = 1/365.25 day⁻¹
```

For **z-score normalised** signals (both signals have unit variance), this value:
- **≈ 1.0:** The wetland faithfully reproduces the seasonal rainfall amplitude as a water area cycle
- **< 1.0:** The wetland attenuates seasonal forcing — either overdamped (very slow drainage, water area doesn't fluctuate much) or structurally disconnected
- **> 1.0:** The wetland amplifies rainfall — possible in basins with convergent topography

### 7.6 Advanced Analysis: Phase 2 Additions

To provide further insights into wetland dynamics and answer "how", "when", and "which year" specific changes occurred, Phase 2 introduces:

**7.6.1 Savitzky-Golay Smoothing**
A Savitzky-Golay filter (window=11, polyorder=2) is applied to both rainfall and water extent time series.
**Why SG?** Unlike rolling averages, a Savitzky-Golay polynomial filter preserves the true height and width of peaks (critical for water extremes) while removing high-frequency noise from SAR scatter or minor rain events. *Note: Smoothing is applied strictly for visualisation in the dashboard to make trends readable by non-experts. The WRI components (resonance, lag, transfer function) exclusively use raw data.*

**7.6.2 Monthly Climatology**
The raw ARD was grouped by month to compute the long-term average rainfall and area. This creates a standard "wetland calendar" showing its typical seasonal arc independently of inter-annual anomalies. This answers the fundamental question: *When does the wetland historically peak?*

**7.6.3 Leave-One-Year-Out WRI Impact Analysis**
This feature identifies which calendar years most influence the full-period WRI. Instead of computing a standalone one-year WRI, which is statistically weak for coherence and phase stability, the pipeline recomputes WRI after removing each year from the 2019-2024 record.
- **Interpretation:** A positive impact means the removed year was helping the full-period WRI. A negative impact means the removed year was depressing the full-period WRI. Larger absolute values indicate stronger influence on the final result.

---

## 8. The Wetland Resonance Index (WRI)

### 8.1 Formula

```
WRI = Cs × Φs × Dh
```

All three components ∈ [0, 1], so WRI ∈ [0, 1]. The multiplicative structure means **all three properties must be satisfied simultaneously** for a high WRI. A wetland that scores 1.0 on two components but 0.0 on the third gets WRI = 0. This is intentional: if any single aspect of the hydrological coupling breaks down, the overall health score falls.

### 8.2 Component 1 — Seasonal Coherence Cs

**What it measures:** The strength of the linear rainfall–water coupling *specifically at the annual frequency*.

```
Cs = γ²(f_annual)  where f_annual = 1/365.25 day⁻¹
```

**Ecological interpretation:**
- **Cs → 1:** At the seasonal timescale, knowing the rainfall almost perfectly predicts the water extent. The wetland is strongly coupled to its climate forcing.
- **Cs → 0:** The water extent varies with no relationship to rainfall at the seasonal scale. This could indicate: groundwater dominance, anthropogenic water control (dams, pumping), strong tidal influence overriding rainfall, or severe degradation making the wetland non-responsive.

**Why specifically at the annual frequency?** This is the natural frequency of the Indian monsoon forcing. We want to know whether the wetland *resonates* with this dominant forcing — not whether it responds to arbitrary weather fluctuations.

### 8.3 Component 2 — Phase Stability Φs

**What it measures:** The year-to-year consistency of the phase lag (timing) between rainfall peak and water extent peak.

**Method — Circular Statistics:**
1. The full time series is split into individual annual windows.
2. For each year, the phase lag is estimated independently as a phase angle φ_yr in radians.
3. These annual phase angles are represented as unit vectors in the complex plane: e^(i φ_yr)
4. The **Mean Resultant Length** is the magnitude of the mean of these vectors:

```
Φs = |mean(e^(i φ_yr) for all years)|
```

**Why circular statistics?** Phase angles are circular: 355° and 5° are only 10° apart, not 350°. Standard statistics (mean, standard deviation) fail for circular data. Circular statistics correctly handle this periodicity.

**Ecological interpretation:**
- **Φs → 1:** The lag between rainfall and water response is identical every year — the wetland has a stable, predictable hydrological rhythm. This indicates intact structure (floodplain connectivity, healthy vegetation, unimpeded drainage).
- **Φs → 0:** The lag varies wildly from year to year — sometimes the water peaks 10 days after rain, sometimes 80 days. This points to interannual disruptions: construction of bunds, varying groundwater extraction, erratic drainage management, or structural degradation.

**Minimum data requirement:** At least 2 years of data are needed to compute inter-annual phase stability. With fewer, Φs defaults to 0.5 (neutral).

### 8.4 Component 3 — Damping Health Dh (Response Attenuation)

**What it measures:** Whether the wetland has a strong, coherent seasonal water response to rainfall.

```
Dh = clip(ResponseAttenuation, 0, 1)
     where ResponseAttenuation = |H(f_annual)|
```

**Why replace the old damping ratio formulation?**  
The previous version modelled the wetland as a **second-order mechanical oscillator** (spring-mass-damper), fitting parameters K, fn, ζ to the empirical transfer function. This was mathematically unstable because:
1. Wetlands are **first-order storage reservoirs**, not second-order oscillators. There is no physical resonance peak in the transfer function of a lake.
2. Unconstrained curve-fitting of the damping frequency fn produced nonsensical results: periods of 36.5 days (1/10th of the annual cycle) and phase lags > 150 days. These were optimizer artefacts, not physical measurements.

The response attenuation approach is **non-parametric**: it directly reads the transfer function magnitude at the frequency of interest without assuming any model structure.

**Ecological interpretation:**
- **Dh → 1:** The water area fluctuates with nearly the same amplitude as the normalised rainfall signal. The wetland's storage capacity is functioning — it fills during monsoon and empties during dry season.
- **Dh → 0:** Very little seasonal water fluctuation despite large rainfall variation. This could mean: the wetland has been converted to permanent storage (dam), it has been drained to permanently dry land, or it has lost connectivity to its floodplain and can no longer fill seasonally.

**Clipping at 1.0:** Values > 1 (amplification by convergent topography) indicate structurally sound, well-connected wetlands and are treated as maximum health (1.0). The clip ensures Dh ∈ [0, 1].

### 8.5 Why Multiplicative (Not Additive)?

Consider two alternatives:
- **Additive:** WRI = (Cs + Φs + Dh) / 3  →  A wetland with Cs=1, Φs=1, Dh=0 would score WRI = 0.67 (Good)
- **Multiplicative:** WRI = Cs × Φs × Dh → Same wetland scores WRI = 0.0 (Critical)

A wetland with *zero* seasonal water response (Dh=0) should score as Critical regardless of how well-coupled its remaining signal is. The multiplicative formulation enforces this — it is a **limiting factor model**, like Liebig's Law of the Minimum in ecology. Any broken link in the chain breaks the whole.

This is consistent with how composite indices are designed in ecology: the Freshwater Living Planet Index, the Wetland Condition Assessment Protocol, and IUCN threat assessments all use multiplicative or minimum-based structures for similar reasons.

---

## 9. Health Classification

WRI scores are translated to five health classes:

| WRI Range | Class | Ecological Meaning |
|---|---|---|
| 0.7 – 1.0 | **Excellent** | Strong, stable, coherent seasonal resonance. Wetland is structurally intact with full hydrological connectivity. |
| 0.5 – 0.7 | **Good** | Moderate coupling. Minor disruptions present but seasonal functioning largely preserved. |
| 0.3 – 0.5 | **Fair** | Weakened coupling. Measurable degradation — reduced connectivity, altered timing, or diminished amplitude. Requires monitoring. |
| 0.1 – 0.3 | **Poor** | Weak hydrological response. Significant structural or functional disruption. Intervention warranted. |
| 0.0 – 0.1 | **Critical** | Near-complete disconnection from rainfall forcing. Potential indicators: permanent enclosure, drainage, or conversion. |

**Threshold rationale:** The thresholds were set using the component structure. To achieve WRI ≥ 0.7, all three components must individually exceed ~0.89 (since 0.89³ ≈ 0.7). This means that for an "Excellent" classification, coherence, phase stability, *and* amplitude response must all be high simultaneously — no single dominant component can carry the score.

---

## 10. Dashboard and Visualization

### 10.1 Interactive Dashboard (localhost:8765)

The web dashboard is built with **Plotly.js** (interactive charts) and **Leaflet.js** (interactive map). It serves static JSON files — no backend server is required.

**Metric cards:**
| Card | Meaning |
|---|---|
| WRI | Overall health score [0–1] |
| Seasonal Coherence (Cs) | γ²(f_annual) — rainfall–water linear coupling strength |
| Phase Stability (Φs) | Year-to-year consistency of response timing |
| Damping Health (Dh) | Response attenuation at annual frequency, clipped to [0,1] |
| Phase Lag | Days from rainfall peak to water peak. Typically 0–90 d for healthy wetlands; can exceed 90 d for degraded sites (spectral fallback indicates anti-phase behaviour) |
| Response Attenuation | |H(f_annual)| — raw (unclipped) transfer function magnitude |
| Natural Period | Dominant spectral period (days) from Welch PSD, search band 120–600 d |

**Time series chart:** Rainfall (blue, inverted — rain falls from the top, a standard hydrology convention) on the left axis, water area (km²) on the right axis. The axes are independent so both signals can be clearly seen regardless of their magnitude difference.

**Cross-correlation chart:** Shows the correlation as a function of lag in the interactive dashboard. The time series are detrended and normalized before computing cross-correlation, matching the analysis pipeline. The highlighted peak is constrained to the physically meaningful positive-lag window used by the WRI diagnostics.

**WRI gauge:** A semicircular gauge with a needle indicating the WRI value and the health class label.

**Wetland map:** Leaflet map showing the wetland boundary polygon as extracted from the study area definitions.

### 10.2 Static Matplotlib Plots

For each wetland, the pipeline also generates:

| Plot | Filename | Purpose |
|---|---|---|
| Time series | `timeseries_{name}.png` | Overview of the full record |
| Monthly climatology | `monthly_climatology_{name}.png` | Average seasonal rainfall and water-area cycle |
| Leave-one-year-out impact | `year_impact_{name}.png` | WRI sensitivity when each calendar year is removed |
| WRI comparison | `wri_comparison.png` | All 7 wetlands ranked by WRI |

The most important static sanity checks are the time-series plots and monthly climatology plots. Together they show whether rainfall and water-area seasonality are visually plausible before relying on the WRI summary score.

---

## 11. Results Interpretation — Vembanad Lake

*Based on the dashboard screenshot showing Vembanad Lake (Kerala) with the GEE-derived SAR time series.*

### 11.1 Observed Metrics

| Metric | Value | Interpretation |
|---|---|---|
| WRI | **0.8143** | **Excellent** — strong, coherent hydrological resonance |
| Seasonal Coherence (Cs) | 0.8959 | 89.6% of seasonal water extent variance explained by rainfall at annual freq |
| Phase Stability (Φs) | 0.9089 | Year-to-year lag consistency is very high — predictable seasonal rhythm |
| Damping Health (Dh) | 1.0000 | Water extent fluctuates at least as strongly as the rainfall signal after clipping |
| Phase Lag | 12 days | Water extent peak arrives ~12 days after rainfall peak |
| Observations | 182 | Regular 12-day ARD samples over 2019–2024 |

### 11.2 Physical Plausibility Check

**Phase lag of 12 days** for Vembanad Lake is physically consistent. Vembanad is a shallow coastal lagoon (mean depth 3–5 m) with a large catchment draining the Western Ghats. The Western Ghats receive extremely intense monsoon rainfall (>3,000 mm/year), and runoff reaches the lake within days through short, steep rivers (Meenachil, Muvattupuzha, Periyar). A 12-day lag is at the short end of the expected range but plausible for a lagoon with rapid catchment drainage.

**Cs = 0.8959** is high but not perfect. The remaining seasonal variance is likely explained by:
- Tidal exchange with the Arabian Sea (non-rainfall forcing)
- Groundwater inflows from Western Ghats aquifers
- Human regulation of the Thanneermukkam bund (a causeway that partially controls water exchange between northern and southern basins)

**Phi_s = 0.9089** confirms that the monsoon timing drives Vembanad with strong year-to-year consistency, which is expected given the regular Kerala monsoon onset window.

### 11.3 Time Series Visual Analysis

The time series (2019–2024) shows:
- **Blue line (rainfall, inverted):** Clear annual peaks during June–September (ISM), with values reaching 400–600 mm per SAR interval during peak monsoon. The line drops to near-zero (bottom of chart) in the dry season (Jan–Mar).
- **Green line (water area):** Clear seasonal oscillation, visually tracking rainfall with a short lag. Water area peaks in Sept–Nov (post-monsoon storage) and dips to a minimum in March–May.
- **Inter-annual variation:** The 2022 season shows a notably different pattern — lower water extents mid-year — which may correspond to the La Niña–influenced weaker 2022 ISM and/or post-flood anthropogenic drainage management.

### 11.4 Cross-Correlation Interpretation

The cross-correlation function shows:
- **Peak at ~0–12 days** with r ≈ 0.854 — a very strong positive correlation at short lag
- **Clear oscillatory structure** with peaks at ~365-day intervals — the annual cycle signature
- **Peaks well above the 95% CI** — the correlation is statistically robust

A peak at ~0 days does not mean the system is acausal. It means the dominant variability is at the annual frequency, and both signals are in phase at that frequency. The actual causal lag (12 days as reported in the metric card) is determined more precisely from the constrained 0–90 day window of the cross-correlation function. The large-lag oscillations in the cross-correlation are simply the annual cycle repeating.

---

## 12. Pipeline Audit and Refinements

Following an internal technical audit, nine specific refinements were made to improve scientific rigour:

| # | Module | Old Behaviour | New Behaviour | Reason |
|---|---|---|---|---|
| 1 | `timeseries_analysis.py` | Parametric fit / 60–730 day band | Welch PSD peak in **120–600 day** band, **1-year segment** | 60–730 band + 2-year segment pushed peak to 720-day bin edge; 1-year segment gives finer resolution; 120–600 isolates monsoon-annual cycle |
| 2 | `timeseries_analysis.py` | Phase lag search 0–180 days | Constrained to **0–90 days** | 180-day window allowed harmonic aliasing: July rain matched to January water |
| 3 | `timeseries_analysis.py` | Second-order damping fit (curve_fit) | Response attenuation |H(f_annual)| | Second-order model is wrong physics for a lake; optimizer produced ζ > 5.0 |
| 4 | `data_ingestion.py` | Fixed VV < −16, VH < −22 dB | Adaptive Otsu thresholds per wetland | Fixed thresholds fail under wind-roughening; Otsu adapts to local SAR distribution |
| 5 | `data_ingestion.py` | No speckle filtering per image | 3×3 focal median per image | SAR speckle creates false water/land pixels |
| 6 | `resonance_index.py` | Gaussian Dh = exp(−(ζ−0.5)²/0.18) | Linear Dh = clip(attenuation, 0, 1) | Gaussian required a ζ estimate that was physically wrong; attenuation is directly observable |
| 7 | `processing.py` | Nearest-neighbour rainfall merge | Interval integration over (T_{i−1}, T_i] | Nearest-neighbour discarded up to 2 CHIRPS pentads per SAR interval |
| 8 | `visualization.py` | Cross-correlation plot only | Added ±1.96/√N CI bands | No way to distinguish significant from noise correlations |
| 9 | *(earmarked)* | — | Bootstrap uncertainty estimation | Planned for future: non-parametric CI for WRI components |
| 10 | `timeseries_analysis.py` | Lag = 0 when xcorr degenerate | Spectral phase fallback when xcorr is weak, zero-lag dominated, or at boundary | Ambiguous cross-correlation cases now expose both xcorr and spectral lag diagnostics |

---

## 13. Limitations and Future Work

### Current Limitations

**1. SAR wind-roughening artefacts (partially mitigated)**  
Strong winds roughen water surfaces, increasing backscatter and causing water pixels to be misclassified as land. The adaptive Otsu threshold helps but does not fully solve this. Coastal wetlands like Vembanad and Chilika are most affected. A future improvement would apply wind-corrected thresholds using co-registered ERA5 wind speed data.

**2. Flooded vegetation detection**  
VH polarisation helps detect flooded vegetation but is imperfect. Dense reed beds (Phragmites, Typha) may have high VH backscatter even when flooded, causing underestimation of true inundated area.

**3. SAR temporal resolution**  
The 12-day revisit interval means fast events (flash floods, rapid drawdown) are not captured. Phase lag estimation has a precision of ±12 days (one sampling interval).

**4. The 90-day phase lag hard cap**  
For wetlands with very sluggish drainage (deep lakes, groundwater-fed systems), the true lag could exceed 90 days. Wular Lake (J&K) is snow-fed with a 3–5 month snowmelt delay; the 90-day cap may underestimate its lag.

**5. Stationarity assumption**  
All spectral methods assume the signal statistics are stationary (constant over time). If a wetland undergoes a step-change (e.g., construction of a bund in 2021), the pre- and post-change periods have different statistics, and averaging across them produces meaningless WRI values.

**6. Bootstrap uncertainty (Refinement 9 — not yet implemented)**  
The WRI and its components are reported as point estimates. A full uncertainty quantification using the circular block bootstrap would provide confidence intervals for all three components.

### Future Directions

- **Dual-season analysis:** Separate monsoon (JJAS) and post-monsoon (OND) WRI estimates to detect seasonal asymmetries in degradation.
- **ALOS-2 L-band SAR integration:** L-band (23 cm wavelength) penetrates vegetation better than C-band (5.6 cm), enabling better flooded vegetation mapping.
- **Hydrological regime change detection:** Apply a sliding-window WRI to detect the year a wetland transitioned from Excellent to Poor — enabling causal attribution to policy changes, land use, or climate.
- **All Indian Ramsar sites:** Scaling from 7 to all 75 Indian Ramsar sites using the GEE batch processing infrastructure already in place.
- **Causal analysis:** Integrate land-use change maps (Global Forest Watch, Dynamic World) to correlate WRI decline with specific anthropogenic pressures.

---

## 14. Glossary

| Term | Definition |
|---|---|
| **Active Pulse Zone** | Pixels with JRC water occurrence between 10% and 90% — the seasonally dynamic fringe of a wetland |
| **ARD (Analysis-Ready Dataset)** | The processed, aligned time series (rainfall + water extent at each SAR date) ready for spectral analysis |
| **Backscatter (dB)** | The fraction of radar energy reflected back to the satellite, expressed in decibels. Low values (< −15 dB) indicate smooth surfaces like open water |
| **C-band SAR** | Synthetic Aperture Radar at ~5.6 cm wavelength — the band used by Sentinel-1 |
| **CHIRPS** | Climate Hazards Group InfraRed Precipitation with Station data — pentadal rainfall at 0.05° |
| **Circular statistics** | Statistical methods for angular data; mean resultant length R measures the concentration of angles around a central direction |
| **Coherence γ²(f)** | Fraction of output variance linearly explained by input at frequency f; ∈ [0, 1] |
| **Cross-Power Spectral Density** | Complex-valued spectral quantity encoding both magnitude and phase of coupling between two signals at each frequency |
| **Detrending** | Removal of long-term polynomial trend from a signal to prevent spectral leakage |
| **Dh (Damping Health)** | WRI component = clip(|H(f_annual)|, 0, 1); measures seasonal water response amplitude |
| **ETFE** | Empirical Transfer Function Estimate: H(f) = S_xy(f)/S_xx(f); describes input-output relationship at each frequency |
| **Focal median** | A spatial filter that replaces each pixel with the median of its neighbourhood; used to suppress SAR speckle |
| **GEE** | Google Earth Engine — cloud-based geospatial analysis platform |
| **Hydroperiod** | The fraction of time a pixel is inundated over a multi-year record |
| **IW mode** | Interferometric Wide Swath mode of Sentinel-1; 250 km swath, ~10 m resolution |
| **JRC** | Joint Research Centre; producers of the Global Surface Water dataset (Landsat 35-year record) |
| **Monsoon (ISM)** | Indian Summer Monsoon — June-to-September southwest monsoon bringing 70–90% of India's annual rainfall |
| **Natural Period** | The dominant period of oscillation in a signal, identified from the PSD peak |
| **Otsu threshold** | Automatic threshold separating two classes by maximising between-class variance in a histogram |
| **Phase lag** | Time delay between cause and effect; for wetlands: days from rainfall peak to water peak |
| **Phase stability (Φs)** | WRI component measuring year-to-year consistency of phase lag via circular mean resultant length |
| **PSD (Power Spectral Density)** | Distribution of signal variance (power) across frequency; computed via Welch's method |
| **Ramsar Convention** | 1971 international treaty for wetland conservation; India has 75 Ramsar-designated sites |
| **Response attenuation** | |H(f_annual)| — transfer function magnitude at annual frequency; how faithfully water tracks rainfall seasonally |
| **SAR** | Synthetic Aperture Radar — active microwave sensor that works day and night, through clouds and rain |
| **Seasonal coherence (Cs)** | WRI component = γ²(f_annual); strength of rainfall–water coupling at annual frequency |
| **Speckle** | SAR noise pattern from random wave interference; appears as salt-and-pepper texture |
| **Transfer function H(f)** | H(f) = S_xy(f)/S_xx(f); describes how a system transforms an input signal at each frequency |
| **Welch PSD** | PSD estimate via averaged periodograms of overlapping windowed segments; reduces variance vs. single FFT |
| **WRI** | Wetland Resonance Index = Cs × Φs × Dh; composite hydrological health score ∈ [0, 1] |
| **Z-score normalisation** | Transform: (x − mean)/std; makes signals unit-variance and mean-zero for cross-signal comparison |

---

*WetPulse — Developed for the Independent Study Programme.*  
*Satellite data: ESA Copernicus (Sentinel-1), UCSB CHIRPS, NASA SRTM, JRC GSW — accessed via Google Earth Engine.*
