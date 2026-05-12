"""
sar_processing.py
=================
Sentinel-1 SAR image processing for water extent extraction.

Responsibilities:
    - Speckle filtering (Lee / median)
    - VV/VH polarization ratio computation
    - Adaptive water classification (Otsu VV + VH filter)
    - Flooded vegetation recovery
    - Water extent time-series extraction from SAR stacks
"""

import numpy as np
from scipy import ndimage
from scipy.signal import medfilt2d


def apply_lee_filter(image: np.ndarray, window_size: int = 5) -> np.ndarray:
    """
    Apply Lee speckle filter to a SAR image.

    The Lee filter is an adaptive filter that preserves edges while
    reducing speckle noise. It uses local statistics (mean and variance)
    to weight between the pixel value and the local mean.

    Args:
        image:       2D array of backscatter values (linear or dB)
        window_size: Size of the filtering window (must be odd)

    Returns:
        Filtered image of the same shape.
    """
    if window_size % 2 == 0:
        window_size += 1

    # Local mean
    kernel = np.ones((window_size, window_size)) / (window_size ** 2)
    local_mean = ndimage.convolve(image, kernel)

    # Local variance
    local_sq_mean = ndimage.convolve(image ** 2, kernel)
    local_var = local_sq_mean - local_mean ** 2
    local_var = np.maximum(local_var, 0)  # numerical safety

    # Overall noise variance (estimated from image)
    overall_var = np.var(image)

    # Lee filter weight
    weight = local_var / (local_var + overall_var + 1e-10)

    # Filtered output
    filtered = local_mean + weight * (image - local_mean)
    return filtered


def apply_median_filter(image: np.ndarray, kernel_size: int = 3) -> np.ndarray:
    """
    Apply median speckle filter to a SAR image.

    Simple but effective for strong speckle. Replaces each pixel
    with the median of its neighborhood.

    Args:
        image:       2D array of backscatter values
        kernel_size: Size of the median filter kernel (must be odd)

    Returns:
        Filtered image.
    """
    if kernel_size % 2 == 0:
        kernel_size += 1
    return medfilt2d(image.astype(np.float64), kernel_size=kernel_size)


def apply_temporal_median_filter(sar_stack: np.ndarray) -> np.ndarray:
    """
    Apply temporal median filter across a SAR image stack.

    For each pixel, replaces the value at each timestep with the
    median of a ±1 timestep window (3-image moving median).
    Preserves seasonal trends while suppressing single-acquisition speckle.

    Args:
        sar_stack: 3D array of shape (n_times, height, width)

    Returns:
        Filtered stack of the same shape.
    """
    n_times = sar_stack.shape[0]
    filtered = np.copy(sar_stack)

    for t in range(n_times):
        t_start = max(0, t - 1)
        t_end = min(n_times, t + 2)
        filtered[t] = np.median(sar_stack[t_start:t_end], axis=0)

    return filtered


def compute_vv_vh_ratio(vv_db: np.ndarray, vh_db: np.ndarray) -> np.ndarray:
    """
    Compute the VV/VH polarization ratio in dB.

    The ratio helps distinguish water from bare soil and detect
    flooded vegetation via double-bounce scattering.

    Args:
        vv_db: VV backscatter in dB
        vh_db: VH backscatter in dB

    Returns:
        VV/VH ratio in dB (= VV_dB - VH_dB)
    """
    return vv_db - vh_db


def otsu_threshold(data: np.ndarray) -> float:
    """
    Compute Otsu's optimal threshold for bimodal histogram splitting.

    Automatically separates water (low backscatter) from non-water
    (high backscatter) in the VV histogram.

    Args:
        data: 1D or 2D array of VV backscatter values in dB

    Returns:
        Optimal threshold value in dB.
    """
    flat = data.flatten()
    flat = flat[np.isfinite(flat)]

    # Compute histogram
    n_bins = 256
    hist, bin_edges = np.histogram(flat, bins=n_bins)
    bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2

    # Total weight and mean
    total = hist.sum()
    cumsum = np.cumsum(hist)
    cumsum_val = np.cumsum(hist * bin_centers)

    mean_total = cumsum_val[-1] / total

    # Between-class variance for each threshold
    best_threshold = bin_centers[0]
    max_variance = 0

    for i in range(1, n_bins):
        w0 = cumsum[i]
        w1 = total - w0
        if w0 == 0 or w1 == 0:
            continue

        mean0 = cumsum_val[i] / w0
        mean1 = (cumsum_val[-1] - cumsum_val[i]) / w1

        variance = w0 * w1 * (mean0 - mean1) ** 2

        if variance > max_variance:
            max_variance = variance
            best_threshold = bin_centers[i]

    return best_threshold


def classify_water(vv_db: np.ndarray, vh_db: np.ndarray,
                   vh_threshold_db: float = -19.0,
                   flooded_veg_ratio_db: float = 8.0,
                   mean_elevation: float = None,
                   elevation: np.ndarray = None) -> np.ndarray:
    """
    Classify water pixels from Sentinel-1 dual-pol SAR data.

    Uses adaptive Otsu threshold on VV, refined with VH auxiliary filter
    and flooded vegetation recovery via VV/VH ratio.

    Method:
        1. Otsu threshold on VV histogram → water candidates
        2. VH < vh_threshold → confirms water (rejects smooth non-water)
        3. VV/VH ratio > flooded_veg_ratio AND elevation < mean →
           recovers inundated vegetation pixels

    Args:
        vv_db:               VV backscatter image in dB
        vh_db:               VH backscatter image in dB
        vh_threshold_db:     VH threshold for water confirmation
        flooded_veg_ratio_db: VV/VH ratio threshold for flooded vegetation
        mean_elevation:      Mean wetland elevation (for flooded veg rule)
        elevation:           Elevation raster (same shape as VV)

    Returns:
        Binary water mask (1 = water, 0 = non-water)
    """
    # Step 1: Adaptive VV threshold
    vv_threshold = otsu_threshold(vv_db)

    # Step 2: Open water (VV < Otsu threshold AND VH < VH threshold)
    open_water = (vv_db < vv_threshold) & (vh_db < vh_threshold_db)

    # Step 3: Flooded vegetation recovery
    vv_vh_ratio = compute_vv_vh_ratio(vv_db, vh_db)
    flooded_veg = np.zeros_like(vv_db, dtype=bool)

    if elevation is not None and mean_elevation is not None:
        flooded_veg = ((vv_db >= vv_threshold) &
                       (vv_vh_ratio > flooded_veg_ratio_db) &
                       (elevation < mean_elevation))

    # Combine
    water_mask = (open_water | flooded_veg).astype(np.uint8)
    return water_mask


def compute_water_extent(water_mask: np.ndarray, pixel_area_m2: float = 100.0) -> dict:
    """
    Compute water extent statistics from a binary water mask.

    Args:
        water_mask:     Binary mask (1 = water, 0 = non-water)
        pixel_area_m2:  Area of each pixel in square meters (default 10m × 10m)

    Returns:
        Dictionary with water_pixels, total_pixels, fraction, area_km2.
    """
    water_pixels = int(np.sum(water_mask))
    total_pixels = water_mask.size

    fraction = water_pixels / total_pixels if total_pixels > 0 else 0.0
    area_km2 = (water_pixels * pixel_area_m2) / 1e6

    return {
        "water_pixels": water_pixels,
        "total_pixels": total_pixels,
        "fraction": round(fraction, 4),
        "area_km2": round(area_km2, 2),
    }


def extract_water_timeseries(sar_stack_vv: np.ndarray,
                             sar_stack_vh: np.ndarray,
                             dates: list,
                             **kwargs) -> list:
    """
    Extract water extent time series from a multi-temporal SAR stack.

    Processes each timestep independently: classifies water and
    computes fractional inundation.

    Args:
        sar_stack_vv: 3D array (n_times, height, width) of VV backscatter in dB
        sar_stack_vh: 3D array (n_times, height, width) of VH backscatter in dB
        dates:        List of datetime objects for each timestep
        **kwargs:     Additional arguments passed to classify_water()

    Returns:
        List of dicts with date, fraction, area_km2 for each timestep.
    """
    n_times = sar_stack_vv.shape[0]
    results = []

    for t in range(n_times):
        water_mask = classify_water(sar_stack_vv[t], sar_stack_vh[t], **kwargs)
        extent = compute_water_extent(water_mask)
        extent["date"] = dates[t]
        results.append(extent)

    return results


if __name__ == "__main__":
    # Test with synthetic SAR data
    print("Testing SAR processing functions...")

    # Create synthetic SAR image
    np.random.seed(42)
    h, w = 100, 100
    vv = np.random.normal(-12, 3, (h, w))  # dB
    vh = np.random.normal(-20, 3, (h, w))  # dB
    # Simulate water region (low backscatter)
    vv[30:70, 30:70] = np.random.normal(-22, 1, (40, 40))
    vh[30:70, 30:70] = np.random.normal(-28, 1, (40, 40))

    water_mask = classify_water(vv, vh)
    extent = compute_water_extent(water_mask)
    print(f"Water fraction: {extent['fraction']:.2%}")
    print(f"Water area: {extent['area_km2']} km²")

    # Test Lee filter
    filtered_vv = apply_lee_filter(vv)
    print(f"Lee filter applied. Variance reduction: "
          f"{np.var(vv):.2f} → {np.var(filtered_vv):.2f}")
