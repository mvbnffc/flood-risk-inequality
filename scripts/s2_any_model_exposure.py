"""
Section 2 (revision): how many people are flooded by at least one of the four hazard models (1-in-100).

For every valid populated cell (ADM0 boundary, GHS-POP 2020 > 0, frwi data, < 50% permanent water; the same
cells and inputs as model_agreement_metrics.py and the Section 2 inequality metrics), a cell counts as flooded
in a model when its V-EXP risk is above 1e-6. The script then reports people in these areas:

  any model          flooded by at least one of JRC, GIRI, Deltares, LISCoAsT
  any river          JRC or GIRI
  any coastal        Deltares or LISCoAsT
  all four           flooded in every model
  jrc+deltares ...   each river + coastal combination (river or coastal), as a check against the Section 2 totals

For each: people, CI (2 x population-weighted mean national frwi rank - 1), share by national wealth fifth and
by settlement type (rural / towns / cities, GHS-SMOD to DEGURBA level 1).

Run from the repository root on the cluster:
    python scripts/s2_any_model_exposure.py              # all countries in config/config.yaml, skips finished ones
    python scripts/s2_any_model_exposure.py LKA GMB      # only these countries

Output: data/results/social_flood/any_model/{ISO3}_any_model_RP100_V-EXP_S-frwi.csv, and all countries found
stacked into data/results/social_flood/any_model_summary_RP100_V-EXP_S-frwi.csv.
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
OUT_DIR = ROOT / "data" / "results" / "social_flood" / "any_model"
SUMMARY = ROOT / "data" / "results" / "social_flood" / "any_model_summary_RP100_V-EXP_S-frwi.csv"

FLOOD_THRESHOLD = 1e-6
STRIP_ROWS = 1024
MODELS = ["jrc", "giri", "deltares-coastal", "liscoast-coastal"]
DEGURBA = {11: 0, 12: 0, 13: 0, 21: 1, 22: 1, 23: 1, 30: 2}   # 0 rural, 1 towns, 2 cities
SETTLEMENTS = ["rural", "towns", "cities"]


def inputs(iso):
    files = {
        "pop": INPUTS / iso / f"{iso}_ghs-pop_2020.tif",
        "social": INPUTS / iso / f"{iso}_frwi.tif",
        "urban": INPUTS / iso / f"{iso}_ghs-mod_fixed.tif",
        "water": INPUTS / iso / f"{iso}_surface_water.tif",
    }
    files.update({m: RISK / iso / f"{iso}_{m}-flood-risk_RP100_V-EXP.tif" for m in MODELS})
    return files


def run_country(iso):
    files = inputs(iso)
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

    keep = {k: [] for k in ["pop", "social", "urban"] + MODELS}
    for row0 in range(0, shape[0], STRIP_ROWS):
        window = Window(0, row0, shape[1], min(STRIP_ROWS, shape[0] - row0))
        pop = srcs["pop"].read(1, window=window)
        valid = pop > 0
        if not valid.any():
            continue
        social = srcs["social"].read(1, window=window)
        water = srcs["water"].read(1, window=window)
        valid &= np.isfinite(social) & (social != -999) & ~(water > 50)
        if not valid.any():
            continue
        valid &= geometry_mask(geoms, transform=window_transform(window, transform), invert=True,
                               out_shape=pop.shape)
        if not valid.any():
            continue
        keep["pop"].append(pop[valid].astype(np.float64))
        keep["social"].append(social[valid])
        keep["urban"].append(srcs["urban"].read(1, window=window)[valid])
        for m in MODELS:
            keep[m].append(srcs[m].read(1, window=window)[valid] > FLOOD_THRESHOLD)   # NaN counts as dry
    for s in srcs.values():
        s.close()
    if not keep["pop"]:
        print(f"{iso}: no valid populated cells")
        return None

    pop = np.concatenate(keep.pop("pop"))
    social = np.concatenate(keep.pop("social"))
    urban = np.concatenate(keep.pop("urban"))
    fl = {m: np.concatenate(v) for m, v in keep.items()}

    order = np.argsort(social, kind="stable")
    cum = np.cumsum(pop[order])
    rank = np.empty(len(pop))
    rank[order] = (cum - pop[order] / 2) / cum[-1]
    fifth = np.minimum((rank * 5).astype(np.int8), 4)
    settlement = np.full(len(pop), -1, dtype=np.int8)
    for code, i in DEGURBA.items():
        settlement[urban == code] = i

    j, g, d, l = (fl[m] for m in MODELS)
    zones = {
        "any model": j | g | d | l,
        "any river": j | g,
        "any coastal": d | l,
        "all four": j & g & d & l,
        "jrc+deltares": j | d, "jrc+liscoast": j | l, "giri+deltares": g | d, "giri+liscoast": g | l,
    }
    total = pop.sum()
    rows = []
    for zone, m in zones.items():
        pz = pop[m]
        row = {"ISO3": iso, "zone": zone, "people": pz.sum(), "population": total,
               "share_of_country_pop": 100 * pz.sum() / total}
        if pz.sum() > 0:
            row["CI"] = 2 * np.average(rank[m], weights=pz) - 1
            fz, s = fifth[m], settlement[m]
            for q in range(5):
                row[f"fifth{q + 1}_pct"] = 100 * pz[fz == q].sum() / pz.sum()
            coded = pz[s >= 0].sum()
            row["settlement_coded_pct"] = 100 * coded / pz.sum()
            for i, c in enumerate(SETTLEMENTS):
                row[f"{c}_pct"] = 100 * pz[s == i].sum() / coded if coded > 0 else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    isos = sys.argv[1:] or yaml.safe_load(open(ROOT / "config" / "config.yaml"))["iso_codes"]
    for iso in isos:
        out = OUT_DIR / f"{iso}_any_model_RP100_V-EXP_S-frwi.csv"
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
    done = sorted(OUT_DIR.glob("*_any_model_RP100_V-EXP_S-frwi.csv"))
    pd.concat([pd.read_csv(f) for f in done], ignore_index=True).to_csv(SUMMARY, index=False)
    print(f"{len(done)} countries stacked into {SUMMARY}")
