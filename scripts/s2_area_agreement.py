"""
Section 2 (revision): agreement between flood models on flood extent (area), as opposed to people.

For each country, within the ADM0 boundary and excluding cells that are > 50% permanent water (the same water
mask as the inequality metrics), a cell counts as flooded in a model when its V-EXP risk at the 1-in-100-year
flood is above 1e-6. For each pair of models (river: JRC vs GIRI; coastal: Deltares vs LISCoAsT) it reports:

  area_both_km2, area_a_only_km2, area_b_only_km2   flooded area in km2 (cell area from latitude)
  area_agreement                                     area flooded by both / area flooded by either
  cells_* and cell_agreement                         the same with every cell counted equally
  pop_agreement                                      people flooded by both / people flooded by either
                                                     (GHS-POP 2020 cells with population > 0, as a check
                                                     against model_agreement_metrics.py; no wealth filter)

Run from the repository root on the cluster:
    python scripts/s2_area_agreement.py              # all countries in config/config.yaml, skips finished ones
    python scripts/s2_area_agreement.py RWA DJI      # only these countries

Output: data/results/social_flood/area_agreement/{ISO3}_area_agreement_RP100_V-EXP.csv, and all countries found
stacked into data/results/social_flood/area_agreement_summary_RP100_V-EXP.csv.
Reads existing inputs only. Does not touch the Snakemake rules or any existing results.
"""

import sys
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import yaml
from rasterio.features import geometry_mask
from rasterio.windows import Window
from rasterio.windows import transform as window_transform

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "inputs" / "analysis" / "countries"
RISK = ROOT / "data" / "results" / "flood_risk" / "countries"
BOUNDS = ROOT / "data" / "inputs" / "boundaries"
OUT_DIR = ROOT / "data" / "results" / "social_flood" / "area_agreement"
SUMMARY = ROOT / "data" / "results" / "social_flood" / "area_agreement_summary_RP100_V-EXP.csv"

FLOOD_THRESHOLD = 1e-6
STRIP_ROWS = 1024
KM_PER_DEG = 111.32
PAIRS = {"river": ("jrc", "giri"), "coastal": ("deltares-coastal", "liscoast-coastal")}


def run_country(iso):
    files = {"pop": INPUTS / iso / f"{iso}_ghs-pop_2020.tif", "water": INPUTS / iso / f"{iso}_surface_water.tif"}
    for a, b in PAIRS.values():
        files[a] = RISK / iso / f"{iso}_{a}-flood-risk_RP100_V-EXP.tif"
        files[b] = RISK / iso / f"{iso}_{b}-flood-risk_RP100_V-EXP.tif"
    admin_path = BOUNDS / iso / f"geobounds_{iso}.gpkg"
    missing = [str(p) for p in list(files.values()) + [admin_path] if not p.exists()]
    if missing:
        print(f"{iso}: skipped, missing {len(missing)} input(s), e.g. {missing[0]}")
        return None
    geoms = [g.__geo_interface__ for g in gpd.read_file(admin_path, layer="ADM0").geometry]

    srcs = {k: rasterio.open(p) for k, p in files.items()}
    shape, transform = srcs["pop"].shape, srcs["pop"].transform
    bad = {k: s.shape for k, s in srcs.items() if s.shape != shape}
    if bad:
        print(f"{iso}: skipped, rasters are not on the population grid: {bad}")
        for s in srcs.values():
            s.close()
        return None

    # running totals per pair: area, cells and people in both / a only / b only
    tot = {h: {k: 0.0 for k in ("area_both", "area_a", "area_b", "cells_both", "cells_a", "cells_b",
                                "pop_both", "pop_a", "pop_b")} for h in PAIRS}
    land_area = 0.0
    for row0 in range(0, shape[0], STRIP_ROWS):
        window = Window(0, row0, shape[1], min(STRIP_ROWS, shape[0] - row0))
        wt = window_transform(window, transform)
        inside = geometry_mask(geoms, transform=wt, invert=True, out_shape=(window.height, window.width))
        if not inside.any():
            continue
        water = srcs["water"].read(1, window=window)
        valid = inside & ~(water > 50)
        if not valid.any():
            continue
        lat = wt.f + wt.e * (np.arange(window.height) + 0.5)                      # cell-centre latitude per row
        cell_km2 = (abs(wt.a) * KM_PER_DEG) * (abs(wt.e) * KM_PER_DEG) * np.cos(np.radians(lat))
        area = np.broadcast_to(cell_km2[:, None], valid.shape)
        pop = srcs["pop"].read(1, window=window).astype(np.float64)
        pop = np.where(valid & (pop > 0), pop, 0.0)
        land_area += area[valid].sum()
        for h, (a, b) in PAIRS.items():
            fa = valid & (srcs[a].read(1, window=window) > FLOOD_THRESHOLD)     # NaN counts as dry
            fb = valid & (srcs[b].read(1, window=window) > FLOOD_THRESHOLD)
            for key, m in (("both", fa & fb), ("a", fa & ~fb), ("b", fb & ~fa)):
                tot[h][f"area_{key}"] += area[m].sum()
                tot[h][f"cells_{key}"] += m.sum()
                tot[h][f"pop_{key}"] += pop[m].sum()
    for s in srcs.values():
        s.close()

    rows = []
    for h, (a, b) in PAIRS.items():
        t = tot[h]
        row = {"ISO3": iso, "hazard": h, "model_a": a, "model_b": b, "land_area_km2": land_area,
               "area_both_km2": t["area_both"], "area_a_only_km2": t["area_a"], "area_b_only_km2": t["area_b"],
               "cells_both": t["cells_both"], "cells_a_only": t["cells_a"], "cells_b_only": t["cells_b"],
               "people_both": t["pop_both"], "people_a_only": t["pop_a"], "people_b_only": t["pop_b"]}
        for name, p in (("area_agreement", "area"), ("cell_agreement", "cells"), ("pop_agreement", "pop")):
            union = t[f"{p}_both"] + t[f"{p}_a"] + t[f"{p}_b"]
            row[name] = t[f"{p}_both"] / union if union > 0 else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    isos = sys.argv[1:] or yaml.safe_load(open(ROOT / "config" / "config.yaml"))["iso_codes"]
    for iso in isos:
        out = OUT_DIR / f"{iso}_area_agreement_RP100_V-EXP.csv"
        if out.exists():
            print(f"{iso}: already done")
            continue
        t0 = time.time()
        res = run_country(iso)
        if res is not None:
            tmp = out.with_suffix(".tmp")
            res.to_csv(tmp, index=False)
            tmp.replace(out)
            print(f"{iso}: done in {time.time() - t0:.0f} s")
    done = sorted(OUT_DIR.glob("*_area_agreement_RP100_V-EXP.csv"))
    pd.concat([pd.read_csv(f) for f in done], ignore_index=True).to_csv(SUMMARY, index=False)
    print(f"{len(done)} countries stacked into {SUMMARY}")
