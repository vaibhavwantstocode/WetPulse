# Phase Lag vs WRI: Corrected Analysis for WetPulse

**Purpose:** Explain how phase lag should be interpreted after the corrected
12-day regular-grid processing, calendar-year phase stability, and explicit
cross-correlation/spectral-fallback lag reporting.

---

## 1. Core Insight

**WRI = Cs x Phi_s x Dh**

| Component | What it measures | In WRI? |
|---|---|---|
| Cs: Seasonal Coherence | Strength of rainfall-water coupling at the annual frequency | Yes |
| Phi_s: Phase Stability | Year-to-year consistency of phase timing | Yes |
| Dh: Damping Health | Clipped seasonal response gain, `clip(|H(f_annual)|, 0, 1)` | Yes |
| Phase Lag | Diagnostic timing estimate in days | No |

Phase lag is useful for interpretation, but it is not directly multiplied into
WRI. WRI uses **phase stability**, not the absolute lag value.

---

## 2. Corrected Results

These values come from `outputs/wetpulse_results.csv` after the corrected
pipeline refresh.

| Wetland | WRI | Health | Phase Lag | Method | Cs | Phi_s | Dh | Interpretation |
|---|---:|---|---:|---|---:|---:|---:|---|
| Vembanad Lake | 0.8143 | Excellent | 12.0 d | Cross-correlation | 0.8959 | 0.9089 | 1.0000 | Strong benchmark case; rainfall and water-area seasonality are coherent and stable. |
| Loktak Lake | 0.4406 | Fair | 146.2 d | Spectral fallback | 0.7014 | 0.7957 | 0.7894 | Moderate coupling, but timing is delayed/complex; large-gap interpolation caution applies. |
| Wular Lake | 0.3076 | Fair | 59.8 d | Spectral fallback | 0.5195 | 0.5921 | 1.0000 | Snow-fed/high-altitude hydrology likely contributes; rainfall-only coupling is incomplete. |
| Harike Wetland | 0.2930 | Poor | 191.9 d | Spectral fallback | 0.5624 | 0.7153 | 0.7284 | River-regulated wetland; water dynamics may be influenced by flows/releases, not only local rainfall. |
| Chilika Lake | 0.2458 | Poor | 307.4 d | Spectral fallback | 0.6140 | 0.6571 | 0.6091 | Coastal lagoon; anti-phase timing suggests tidal/riverine controls beyond local rainfall. |
| Sambhar Lake | 0.1006 | Poor | 5.0 d | Spectral fallback | 0.4722 | 0.6468 | 0.3293 | Ephemeral saline system; weak response amplitude limits WRI. |
| Keoladeo National Park | 0.0020 | Critical | 24.0 d | Cross-correlation | 0.1433 | 0.0512 | 0.2772 | Very weak annual rainfall-water coupling; small wetland and low active water area make estimates noisy. |

---

## 3. Why Phase Lag And WRI Do Not Always Align

A short lag does not automatically mean a healthy wetland, and a long lag does
not automatically mean a degraded wetland.

Examples:

- **Vembanad:** 12-day lag and Excellent WRI. This is the clean case: strong
  coherence, stable timing, and strong response gain.
- **Keoladeo:** 24-day lag but Critical WRI. The lag itself is not the problem;
  the problem is extremely low coherence, very low phase stability, and weak
  response gain.
- **Harike and Chilika:** Long spectral lags with Poor WRI. These systems are
  likely influenced by river regulation, lagoon exchange, or non-local forcing,
  so local rainfall is not the only driver.
- **Wular:** Fair WRI with spectral fallback. This should be interpreted
  cautiously because snowmelt and mountain hydrology can shift the response
  away from simple monsoon rainfall timing.

---

## 4. Phase Lag Method

The corrected pipeline reports both the lag value and the method:

1. **Cross-correlation lag** is used when the positive-lag peak is strong and
   inside the expected 0-90 day hydrological response window.
2. **Spectral fallback lag** is used when cross-correlation is weak, dominated
   by zero lag, or located at the response-window boundary.

This prevents weak or degenerate cross-correlation peaks from being mistaken for
physically meaningful rainfall-response timing.

---

## 5. Data Quality Notes

The corrected ARD has no duplicate dates and a regular 12-day cadence for all
wetlands. Interpolated water points are tracked in the results.

Important caveats:

| Wetland | Large-gap interpolations | Interpretation caution |
|---|---:|---|
| Loktak Lake | 19 | Use extra caution; a long SAR gap affects some interpolated water-area values. |
| Harike Wetland | 7 | Moderate caution; river regulation plus SAR gaps can affect interpretation. |
| Other wetlands | 0 | No large-gap interpolation warning. |

---

## 6. Professor-Ready Summary

| Question | Answer |
|---|---|
| Is phase lag part of the WRI formula? | No. WRI uses phase stability, not the absolute phase-lag value. |
| Why can a short-lag site have poor WRI? | Because coherence, phase stability, or response gain may be low. Keoladeo is the clearest example. |
| Why do some sites use spectral fallback? | Cross-correlation can be weak or ambiguous when rainfall is not the dominant driver. Spectral phase gives a better diagnostic timing estimate. |
| Are the graphs fake? | No. They are generated from corrected processed ARD data. Smoothed curves are visualization-only and are not used in WRI calculation. |
| What should be disclosed? | WRI is a rainfall-water coupling index, not a complete ecological health score. Field validation and non-rainfall hydrological drivers should be discussed. |

---

## 7. One-Slide Version

**Why phase lag and WRI do not always align**

- WRI = Cs x Phi_s x Dh.
- Phase lag is diagnostic only; phase stability is the WRI component.
- Vembanad is the benchmark: high WRI, 12-day lag, strong stable coupling.
- Keoladeo has short lag but Critical WRI because coupling and phase stability are very weak.
- Long/spectral lags in Chilika, Harike, Loktak, and Wular suggest non-local or delayed hydrological controls.
- Smoothed graphs are for visualization only; WRI uses the corrected unsmoothed analysis signals.
