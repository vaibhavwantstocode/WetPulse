/* ================================================================
   WetPulse Dashboard — Phase 2 (Monthly Climatology + Year-wise Impact)
   ================================================================ */

const PLOTLY_LAYOUT_BASE = {
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor:  'rgba(0,0,0,0)',
    font: { family: 'Inter, sans-serif', color: '#94a3b8', size: 11 },
    margin: { l: 55, r: 15, t: 40, b: 45 },
    xaxis: { gridcolor: 'rgba(51,65,85,0.4)', linecolor: '#334155' },
    yaxis: { gridcolor: 'rgba(51,65,85,0.4)', linecolor: '#334155' },
    legend: { bgcolor: 'rgba(0,0,0,0)', font: { size: 10 } }
};

const PLOTLY_CONFIG = {
    responsive: true,
    displayModeBar: true,
    modeBarButtonsToRemove: ['lasso2d', 'select2d'],
    displaylogo: false
};

let wetlandsIndex = [];
let currentData = null;
let leafletMap = null;

const COLORS = {
    rain:  '#3b82f6',
    water: '#10b981',
    xcorr: '#f59e0b',
    accent: '#22d3ee'
};

function healthColor(cls) {
    const c = (cls || '').toLowerCase();
    if (c === 'excellent') return '#10b981';
    if (c === 'good') return '#4ade80';
    if (c === 'fair') return '#facc15';
    if (c === 'poor') return '#f97316';
    if (c === 'critical') return '#ef4444';
    return '#94a3b8';
}

document.addEventListener('DOMContentLoaded', async () => {
    initMap();
    await loadIndex();
    const sel = document.getElementById('wetland-select');
    if (sel.options.length > 1) {
        sel.selectedIndex = 1;
        sel.dispatchEvent(new Event('change'));
    }
});

async function loadIndex() {
    const res = await fetch('data/wetlands_index.json');
    wetlandsIndex = await res.json();
    const sel = document.getElementById('wetland-select');
    sel.innerHTML = '<option value="">— Select a wetland —</option>';
    wetlandsIndex.forEach(w => {
        const opt = document.createElement('option');
        opt.value = w.id;
        opt.textContent = `${w.name} (${w.state})`;
        sel.appendChild(opt);
    });
    sel.addEventListener('change', () => {
        if (sel.value) loadWetland(sel.value);
    });
}

async function loadWetland(id) {
    document.body.classList.add('loading');
    try {
        const res = await fetch(`data/${id}.json`);
        currentData = await res.json();
    } catch (e) {
        console.error(e);
        document.body.classList.remove('loading');
        return;
    }

    updateTags();
    updateMetrics();
    updateGauge();
    populateYearDropdown();
    updateMap();
    updateTimeSeries();
    updateXCorr();
    updateMonthlyClimatology();
    updateYearWiseImpact();
    updateSiteInfo();

    document.body.classList.remove('loading');
}

function updateTags() {
    const tagsDiv = document.getElementById('wetland-tags');
    tagsDiv.innerHTML = '';
    
    if (!currentData) return;
    
    const stateTag = document.createElement('span');
    stateTag.className = 'tag';
    stateTag.textContent = currentData.state;
    tagsDiv.appendChild(stateTag);
    
    const typeTag = document.createElement('span');
    typeTag.className = 'tag';
    typeTag.textContent = currentData.type;
    tagsDiv.appendChild(typeTag);
}

function updateMetrics() {
    if (!currentData) return;
    const m = currentData.metrics;
    document.getElementById('mv-wri').textContent = m.wri.toFixed(3);
    document.getElementById('ms-wri').textContent = m.health_class;
    
    document.getElementById('mv-coherence').textContent = m.seasonal_coherence.toFixed(3);
    document.getElementById('mv-phase').textContent = m.phase_stability.toFixed(3);
    document.getElementById('mv-damping').textContent = m.damping_health.toFixed(3);
    
    document.getElementById('mv-lag').textContent = m.phase_lag_days.toFixed(1);
    document.getElementById('mv-zeta').textContent = m.response_attenuation.toFixed(3);
    
    const wriCard = document.getElementById('mc-wri');
    wriCard.style.borderColor = healthColor(m.health_class);
    document.getElementById('mv-wri').style.color = healthColor(m.health_class);
}

function updateGauge() {
    if (!currentData) return;
    const m = currentData.metrics;
    
    document.getElementById('gauge-text').textContent = m.wri.toFixed(3);
    document.getElementById('gauge-class').textContent = m.health_class;
    document.getElementById('gauge-class').style.fill = healthColor(m.health_class);
    
    const needle = document.getElementById('gauge-needle');
    // Rotate needle based on WRI: 0 = -90deg, 1 = +90deg
    const angle = -90 + (Math.max(0, Math.min(1, m.wri)) * 180);
    needle.setAttribute('transform', `rotate(${angle}, 100, 110)`);
    
    const gaugeValuePath = document.getElementById('gauge-value');
    const pathLength = 251.2; // approx length of the gauge arc (pi * r = 3.14 * 80)
    const dashLength = pathLength * Math.max(0, Math.min(1, m.wri));
    gaugeValuePath.setAttribute('stroke-dasharray', `${dashLength} 999`);
}

function initMap() {
    leafletMap = L.map('leaflet-map').setView([22.0, 79.0], 5);
    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        attribution: '&copy; CartoDB'
    }).addTo(leafletMap);
}

// ── NEW: Detailed Map Boundary Rendering ───────────────────────────
let geoLayer = null;

function updateMap() {
    if (geoLayer) {
        leafletMap.removeLayer(geoLayer);
        geoLayer = null;
    }

    const boundary = currentData.boundary;   // ← now the final detailed boundary
    if (!boundary) return;

    geoLayer = L.geoJSON(boundary, {
        style: {
            color: '#22d3ee',
            weight: 3,
            fillColor: '#22d3ee',
            fillOpacity: 0.18,
        },
    }).addTo(leafletMap);

    leafletMap.fitBounds(geoLayer.getBounds().pad(0.2));

    const info = document.getElementById('map-info');
    if (currentData.metrics && currentData.metrics.area_km2 !== undefined && currentData.metrics.area_km2 !== null) {
        info.textContent = `${currentData.metrics.area_km2.toLocaleString()} km² (Functional Boundary)`;
    } else {
        info.textContent = 'Functional Boundary Area unknown';
    }
}

function updateTimeSeries() {
    if (!currentData || !currentData.timeseries) return;
    
    const ts = currentData.timeseries;
    
    const traceRain = {
        x: ts.dates,
        y: ts.rainfall_mm,
        type: 'bar',
        name: 'Rainfall (Raw)',
        marker: { color: 'rgba(59, 130, 246, 0.4)' },
        yaxis: 'y2'
    };
    
    const traceRainSmooth = {
        x: ts.dates,
        y: ts.rain_smoothed,
        type: 'line',
        name: 'Rainfall (Smoothed)',
        line: { color: COLORS.rain, width: 2 },
        yaxis: 'y2'
    };
    
    const traceWater = {
        x: ts.dates,
        y: ts.water_extent,
        type: 'scatter',
        mode: 'markers',
        name: 'Water Area (Raw)',
        marker: { color: 'rgba(16, 185, 129, 0.4)', size: 4 }
    };
    
    const traceWaterSmooth = {
        x: ts.dates,
        y: ts.water_smoothed,
        type: 'line',
        name: 'Water Area (Smoothed)',
        line: { color: COLORS.water, width: 3 }
    };

    const layout = {
        ...PLOTLY_LAYOUT_BASE,
        title: 'Rainfall vs Water Extent',
        xaxis: { title: 'Date' },
        yaxis: { title: 'Water Extent (km²)', side: 'left', color: COLORS.water },
        yaxis2: { title: 'Rainfall (mm)', side: 'right', overlaying: 'y', autorange: 'reversed', color: COLORS.rain },
        legend: { x: 0, y: 1.1, orientation: 'h' }
    };

    Plotly.react('chart-timeseries', [traceRain, traceRainSmooth, traceWater, traceWaterSmooth], layout, PLOTLY_CONFIG);
}

function updateXCorr() {
    if (!currentData || !currentData.cross_correlation) {
        document.getElementById('chart-xcorr').innerHTML = '<p style="text-align:center;color:#64748b;padding-top:40px;">No cross-correlation data available.</p>';
        return;
    }

    const { lags_days, correlation } = currentData.cross_correlation;

    let peakLag = Number(currentData.cross_correlation.peak_lag_days ?? 0);
    let maxCorr = Number(currentData.cross_correlation.peak_correlation ?? NaN);
    if (!Number.isFinite(maxCorr)) {
        maxCorr = -1;
        for (let i = 0; i < correlation.length; i++) {
            if (lags_days[i] >= 0 && lags_days[i] <= 90 && correlation[i] > maxCorr) {
                maxCorr = correlation[i];
                peakLag = lags_days[i];
            }
        }
    }

    const trace = {
        x: lags_days,
        y: correlation,
        type: 'scatter',
        mode: 'lines',
        name: 'Cross-Correlation',
        line: { color: COLORS.rain, width: 2 }
    };
    
    const peakMarker = {
        x: [peakLag],
        y: [maxCorr],
        type: 'scatter',
        mode: 'markers',
        name: `Positive-lag peak (${peakLag.toFixed(1)} days)`,
        marker: { color: '#ef4444', size: 10, symbol: 'star' }
    };

    const layout = {
        ...PLOTLY_LAYOUT_BASE,
        title: 'Cross-Correlation',
        xaxis: { title: 'Lag (Days)', range: [-180, 180] },
        yaxis: { title: 'Correlation Coefficient', range: [-1, 1] },
        legend: { x: 0, y: 1.1, orientation: 'h' }
    };

    Plotly.react('chart-xcorr', [trace, peakMarker], layout, PLOTLY_CONFIG);
}

function updateSiteInfo() {
    if (!currentData) return;
    const m = currentData.metrics;
    
    document.getElementById('si-state').textContent = currentData.state;
    document.getElementById('si-type').textContent = currentData.type;
    document.getElementById('si-area').textContent = `${currentData.area_km2.toFixed(1)} km²`;
    document.getElementById('si-obs').textContent = m.n_observations;
    document.getElementById('si-elev').textContent = `${m.elevation_mean.toFixed(1)} m`;
    document.getElementById('si-elevr').textContent = `${m.elevation_range.toFixed(1)} m`;
    document.getElementById('si-amp').textContent = m.amplitude_ratio.toFixed(3);
    document.getElementById('si-period').textContent = `${m.natural_period_days.toFixed(0)} days`;
}

function populateYearDropdown() {
    const sel = document.getElementById('year-select');
    sel.innerHTML = '<option value="all">All Years (Average)</option>';
    
    if (currentData && currentData.yearly_monthly) {
        const years = Object.keys(currentData.yearly_monthly).sort();
        years.forEach(y => {
            const opt = document.createElement('option');
            opt.value = y;
            opt.textContent = y;
            sel.appendChild(opt);
        });
    }
    
    sel.onchange = updateMonthlyClimatology;
}

// ── NEW: Monthly Climatology Chart ─────────────────────────────
function updateMonthlyClimatology() {
    const yearSel = document.getElementById('year-select').value;
    let data;
    let titleTxt;
    
    if (yearSel === 'all') {
        data = currentData.monthly_climatology || [];
        titleTxt = 'Monthly Climatology (All Years)';
    } else {
        data = (currentData.yearly_monthly && currentData.yearly_monthly[yearSel]) || [];
        titleTxt = `Month-wise Analysis (${yearSel})`;
    }

    const titleEl = document.getElementById('monthly-title');
    if (titleEl) {
        titleEl.textContent = titleTxt;
    }

    if (!data.length) return;

    const months = data.map(d => d.month);
    const rainMean = data.map(d => d.rain_mean);
    const waterMean = data.map(d => d.water_mean);

    const traceRain = { x: months, y: rainMean, type: 'bar', name: 'Rainfall (mm)', marker: {color: COLORS.rain} };
    const traceWater = { x: months, y: waterMean, type: 'scatter', mode: 'lines+markers', name: 'Water Extent (km²)', yaxis: 'y2', line: {color: COLORS.water, width: 3} };

    const layout = {
        ...PLOTLY_LAYOUT_BASE,
        xaxis: { title: 'Month', tickmode: 'array', tickvals: months },
        yaxis: { title: 'Rainfall (mm)', side: 'left' },
        yaxis2: { title: 'Water Extent (km²)', overlaying: 'y', side: 'right' },
        title: titleTxt
    };

    Plotly.react('chart-monthly', [traceRain, traceWater], layout, PLOTLY_CONFIG);
}

// ── NEW: Year-wise WRI Impact Chart ───────────────────────────
function updateYearWiseImpact() {
    const data = currentData.year_wise_impact || [];
    if (!data.length) return;

    const years = data.map(d => d.year);
    const wriVals = data.map(d => d.impact_on_wri ?? d.wri);

    const trace = {
        x: years,
        y: wriVals,
        type: 'bar',
        marker: { color: wriVals.map(v => v >= 0 ? COLORS.water : '#f97316') }
    };

    const layout = {
        ...PLOTLY_LAYOUT_BASE,
        xaxis: { title: 'Year' },
        yaxis: { title: 'WRI Impact' },
        title: 'Leave-One-Year-Out WRI Impact',
        shapes: [{
            type: 'line',
            xref: 'paper',
            x0: 0,
            x1: 1,
            y0: 0,
            y1: 0,
            line: { color: '#64748b', width: 1 }
        }]
    };

    Plotly.react('chart-year-impact', [trace], layout, PLOTLY_CONFIG);
}
