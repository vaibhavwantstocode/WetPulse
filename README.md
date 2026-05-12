# WetPulse: Hydro-Resonance Tool for Wetland Health Assessment

WetPulse is an open-source Python tool that assesses the hydrological health of wetlands using periodic signal processing principles. By leveraging freely available Google Earth Engine datasets (Sentinel-1 SAR, CHIRPS rainfall, and SRTM elevation), the tool calculates how strongly a wetland's water extent resonates with seasonal rainfall pulses.

Healthy ecosystems exhibit strong **resonance**—they expand and contract predictably with the natural hydrological cycle. Degraded wetlands (e.g., disconnected floodplains, artificially drained lakes) exhibit **damped** or erratic responses. 

## Features
- **Automated Data Fetching**: Retrieves years of Sentinel-1 radar imagery, CHIRPS rainfall rates, and SRTM topographic data directly via the Google Earth Engine API.
- **Advanced Signal Processing**: Extracts the fundamental frequency components of rainfall and water extent using Welch's power spectral density and cross-correlation analysis.
- **Response Attenuation & Phase Extraction**: Calculates the physical/spectral phase lag (in days) between rainfall forcing and inundation response, plus the annual transfer-function gain used as damping health.
- **Wetland Resonance Index (WRI)**: Computes a comprehensive [0-1] index stringing together seasonal coherence, phase stability, and damping health.
- **Dashboard Visualization**: Produces dual-axis time-series charts, monthly climatology, leave-one-year-out WRI impact analysis, cross-correlation diagnostics, and geographic maps.

---

## 🚀 Getting Started

### 1. Prerequisites
To run this project, you need:
- Python 3.9+ 
- A valid Google Earth Engine (GEE) Account (free for research/non-commercial use)
- A GEE Cloud Project configured

### 2. Installation
Clone this repository (or navigate to the folder), then set up your environment:

```bash
# Optional: create a virtual environment
python -m venv env
# Activate it (Windows)
env\Scripts\activate
# Activate it (Mac/Linux)
source env/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configuration Setup
WetPulse uses `configs/wetpulse_config.json` to store run parameters.
Ensure your active Google Earth Engine **Project ID** is inside `wetpulse_config.json` like so:
```json
{
  "gee_project_id": "your-google-cloud-project-id",
  "data_mode": "gee",
  "analysis_period": {
    "start_year": 2019,
    "end_year": 2024
  }
}
```

---

## 🏃 How to Run the Project

There are two primary ways to run WetPulse depending on your preference for an interactive or automated workflow.

### Option A: The Automated Command-Line Pipeline (Recommended)
This script processes the 7 hard-coded Indian Ramsar Wetlands, fetches all data, runs the math, and automatically generates all plots in an `outputs/` folder.

```bash
python run_wetpulse_demo.py
```
*Note: On your very first run, a browser window will open asking you to authenticate with Google Earth Engine. Sign in, confirm access, and the script will proceed automatically.*

**CLI Flags:**
- `python run_wetpulse_demo.py --quiet` (Run silently without printing progress)
- `python run_wetpulse_demo.py --project-id my-custom-id` (Override config project ID)

### Option B: The Interactive Jupyter Notebook 
If you want to view the data generation and charting step-by-step:

```bash
jupyter notebook notebooks/wetpulse_demo.ipynb
```
Execute each cell sequentially to see the spatial plots, dataframes, and specific formula applications broken down logically.

---

## 📂 Project Structure

```text
wetpulse/
├── configs/
│   └── wetpulse_config.json         # Master configuration
├── notebooks/
│   └── wetpulse_demo.ipynb          # Step-by-step tutorial 
├── outputs/                         # Folder automatically created for plots/CSVs
├── src/
│   ├── wetland_processing.py        # Ramsar site bounding definitions
│   ├── data_ingestion.py            # GEE API ingestion methods
│   ├── sar_processing.py            # SAR smoothing & Otsu thresholds
│   ├── rainfall_processing.py       # Rainfall temporal alignment
│   ├── timeseries_analysis.py       # Core DSP algorithms (PSD, Coeffs)
│   ├── resonance_index.py           # WRI calculation formulas
│   └── visualization.py             # Matplotlib / Folium generation
├── DOCUMENTATION.md                 # Mathematical and architectural rationale 
├── run_wetpulse_demo.py             # CLI Entry Point
└── requirements.txt                 # Required pip libraries
```

## 📖 Further Reading
For a deep dive into **why** specific datasets (Sentinal-1 vs Optical), boundary approximations, or specific signal constraints (cross-correlation max windowing) were chosen, please read the included `DOCUMENTATION.md` file!
