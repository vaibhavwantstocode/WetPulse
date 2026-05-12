#!/usr/bin/env python3
"""
run_wetpulse_demo.py
====================
Entry point script for WetPulse.

Runs the full WetPulse pipeline using Google Earth Engine data:
    1. Authenticate and initialize GEE
    2. Load 7 Indian Ramsar wetlands
    3. Fetch Sentinel-1 water extent + CHIRPS rainfall from GEE
    4. Perform signal analysis (spectral, cross-correlation, phase lag)
    5. Compute Wetland Resonance Index (WRI) for each wetland
    6. Generate all visualizations
    7. Save results to CSV

Usage:
    python run_wetpulse_demo.py
    python run_wetpulse_demo.py --config configs/wetpulse_config.json
    python run_wetpulse_demo.py --mode synthetic   (no GEE needed)

Output:
    All results saved to the outputs/ directory.
"""

import os
import sys
import argparse

# Add project root to path
project_root = os.path.dirname(os.path.abspath(__file__))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.main_pipeline import run_pipeline, load_config


def main():
    """Main entry point for WetPulse."""

    parser = argparse.ArgumentParser(
        description="WetPulse: Hydro-Resonance Tool for Wetland Health Assessment",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_wetpulse_demo.py                         # GEE mode (default)
  python run_wetpulse_demo.py --mode synthetic         # Synthetic demo
  python run_wetpulse_demo.py --config configs/custom.json
        """
    )
    parser.add_argument('--config', type=str, default=None,
                        help='Path to configuration JSON file')
    parser.add_argument('--mode', type=str, choices=['gee', 'synthetic'],
                        default=None,
                        help='Data mode: gee (real data) or synthetic (demo)')
    parser.add_argument('--project-id', type=str, default=None,
                        help='GEE project ID (overrides config)')
    parser.add_argument('--quiet', action='store_true',
                        help='Suppress progress messages')

    args = parser.parse_args()

    # Load configuration
    config = load_config(args.config) if args.config else load_config()

    # Override config with CLI arguments
    if args.mode:
        config['data_mode'] = args.mode
    if args.project_id:
        config['gee_project_id'] = args.project_id

    # Run pipeline
    try:
        results_df = run_pipeline(config=config, verbose=not args.quiet)

        if not args.quiet and len(results_df) > 0:
            print("\n  Final WRI Results:")
            print("  " + "-" * 60)
            for _, row in results_df.iterrows():
                print(f"    {row['wetland_name']:<25} "
                      f"WRI={row['wri']:.3f}  "
                      f"({row['health_class']})  "
                      f"n={row.get('n_observations', '?')}")
            print("  " + "-" * 60)

        return 0

    except Exception as e:
        print(f"\n[ERROR] Pipeline failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
