"""
Make the average annual exposure (V-EXP) rasters that section4_aae still needs, in strips, so large
countries (e.g. Brazil) run in a few GB instead of ~200 GB.

Run from the repo folder, on a compute node, with snakemake NOT running:
    python rules/analyze/aae_lowmem.py            # every country in config.yaml, missing rasters only
    python rules/analyze/aae_lowmem.py BRA IND    # only these countries
Then finish with snakemake (section4_aae), which picks the files up and makes the tables.

Uses the same integration function as the existing *_average_annual_risk_protected.py scripts and
writes the same file names. Existing files are never overwritten. Each raster is written to a .tmp
file and renamed when complete.
"""

import os
import sqlite3
import sys

import numpy as np
import rasterio
import yaml
from rasterio.windows import Window

import giri_average_annual_risk_protected as giri
import jrc_average_annual_risk_protected as jrc

STRIP = 1024  # rows per strip
MODELS = {
    "jrc": (jrc.protected_risk, [500, 200, 100, 75, 50, 20, 10]),
    "giri": (giri.protected_risk, [1000, 500, 200, 100, 50, 25, 10, 5]),
}
# (model, baseline) pairs in the section4_aae target
RUNS = [("jrc", "from-none"), ("giri", "from-none"), ("jrc", "flopros")]


def admin_level(iso):
    """Same fallback as s4_level: ADM2 if the country has it, else ADM1."""
    con = sqlite3.connect(f"file:data/inputs/boundaries/{iso}/geobounds_{iso}.gpkg?mode=ro", uri=True)
    layers = {r[0] for r in con.execute("SELECT table_name FROM gpkg_contents")}
    con.close()
    return "ADM2" if "ADM2" in layers else "ADM1"


def jobs(iso):
    risk = f"data/results/flood_risk/countries/{iso}/{iso}"
    prot = f"data/inputs/analysis/countries/{iso}/{iso}"
    level = admin_level(iso)
    for model, base in RUNS:
        if base == "from-none":
            yield model, f"{prot}_flopros-none.tif", f"{risk}_{model}-flood-risk_from-none_AAR_V-EXP.tif"
            yield (model, f"{prot}_adaptation_fp_rp100_all-{level}_from-none.tif",
                   f"{risk}_{model}-flood-risk_adapted_AAR_V-EXP_fp_rp100_all-{level}_from-none.tif")
        else:
            yield model, f"{prot}_flopros.tif", f"{risk}_{model}-flood-risk_protected_AAR_V-EXP.tif"
            yield (model, f"{prot}_adaptation_fp_rp100_all-{level}.tif",
                   f"{risk}_{model}-flood-risk_adapted_AAR_V-EXP_fp_rp100_all-{level}.tif")


def make(iso, model, protection, out):
    func, rps = MODELS[model]
    paths = [f"data/results/flood_risk/countries/{iso}/{iso}_{model}-flood-risk_RP{r}_V-EXP.tif" for r in rps]
    missing = [p for p in paths + [protection] if not os.path.exists(p)]
    if missing:
        print(f"  SKIPPED, input missing: {missing[0]} ({len(missing)} missing)", flush=True)
        return False
    rp_array = np.array(rps + [2], dtype="float32")
    srcs = [rasterio.open(p) for p in paths]
    prot = rasterio.open(protection)
    if any(s.shape != prot.shape for s in srcs):
        raise ValueError(f"{iso} {model}: rasters are not on the same grid")
    meta = srcs[-1].meta.copy()
    meta.update(compress="lzw", tiled=True, count=1, dtype="float32", BIGTIFF="YES")
    tmp = out + ".tmp"
    with rasterio.open(tmp, "w", **meta) as dst:
        for row in range(0, prot.height, STRIP):
            win = Window(0, row, prot.width, min(STRIP, prot.height - row))
            shape = (int(win.height), int(win.width))
            curve = np.zeros((len(rp_array), shape[0] * shape[1]), dtype="float32")  # last row = RP2 = 0
            for i, s in enumerate(srcs):
                curve[i] = s.read(1, window=win).ravel()
            p = prot.read(1, window=win).astype("float32").ravel()
            res = np.empty(p.shape, dtype="float32")
            func(curve, p, rp_array, res)
            dst.write(res.reshape(shape), 1, window=win)
    for s in srcs + [prot]:
        s.close()
    os.replace(tmp, out)
    return True


if __name__ == "__main__":
    isos = sys.argv[1:] or yaml.safe_load(open("config/config.yaml"))["iso_codes"]
    made = failed = 0
    for iso in isos:
        for model, protection, out in jobs(iso):
            if os.path.exists(out):
                continue
            print(f"{iso}: {os.path.basename(out)}", flush=True)
            if make(iso, model, protection, out):
                made += 1
            else:
                failed += 1
    print(f"Done: {made} rasters made, {failed} skipped for missing inputs.")
