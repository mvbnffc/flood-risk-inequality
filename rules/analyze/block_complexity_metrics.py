"""
Flood exposure by street-block complexity in urban centres (Million Neighborhoods Africa).

For every urban centre in a country's block file (names starting "Rest of" or "Peri-urban" are skipped),
each GHS-POP cell is given the block complexity (k) of the block its centre falls in. Then, for each
river x coastal model combination (V-EXP risk at RP100), we report:

  * people exposed (sum of pop x risk) and the share flooded in each complexity class
  * CI with people ranked by block complexity (most complex first, ties share their mid-rank);
    negative = exposure concentrated in less accessible, informal-type blocks
  * CI with people ranked by frwi within the city; negative = exposure concentrated among the city's poorer
  * the share of exposed people living in blocks with k >= 5, against their population share

and, independent of flooding:

  * the population-weighted within-city frwi percentile of each complexity class
  * the Spearman correlation between k and frwi across cells

A final row per model pools all urban centres in the country (complexity is absolute; frwi is ranked
within each city before pooling).

Water cells (> 50% permanent water) are masked as in the inequality metric scripts.
"""

import logging

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import rasterio
import rasterio.errors
import shapely
from rasterio.features import rasterize
from rasterio.windows import from_bounds
from scipy.stats import spearmanr

if __name__ == "__main__":

    try:
        blocks_path: str = snakemake.input["blocks"]
        social_path: str = snakemake.input["social_file"]
        pop_path: str = snakemake.input["pop_file"]
        mask_path: str = snakemake.input["mask_file"]
        risk_paths: list = list(snakemake.input["risk_files"])
        models: list = list(snakemake.params["models"])
        output_path: str = snakemake.output["csv"]
        iso3: str = snakemake.wildcards.ISO3
    except NameError:
        raise ValueError("Must be run via snakemake.")

logging.basicConfig(format="%(asctime)s %(process)d %(filename)s %(message)s", level=logging.INFO)

K_BINS = [0, 1, 2, 4, 9, np.inf]
K_LABELS = ["k1", "k2", "k3-4", "k5-9", "k10plus"]


def concentration_index(flood, pop, rank_var):
    """CI of flood across people ordered by rank_var (ascending = 'poorer' first); ties share their mid-rank."""
    g = pd.DataFrame({"x": flood * pop, "p": pop, "r": rank_var}).groupby("r", sort=True).sum()
    total = g["p"].sum()
    mu = g["x"].sum() / total
    if not np.isfinite(mu) or mu == 0:
        return np.nan
    R = (g["p"].cumsum() - g["p"] / 2) / total
    return 2 * (g["x"] * R).sum() / (total * mu) - 1


def within_percentile(values, pop):
    """Population-weighted percentile (0-100) of each cell within its own sample."""
    o = np.argsort(values, kind="stable")
    p = pop[o]
    cw = np.cumsum(p)
    pct = np.empty(len(values))
    pct[o] = 100 * (cw - p / 2) / cw[-1]
    return pct


logging.info(f"Reading blocks for {iso3}.")
blocks = pq.read_table(blocks_path, columns=["urban_center_name", "k_complexity", "geometry"]).to_pandas()
names = blocks["urban_center_name"].fillna("")
blocks = blocks[~names.str.startswith("Rest of") & ~names.str.startswith("Peri-urban") & (names != "")]
logging.info(f"{len(blocks)} blocks in {blocks['urban_center_name'].nunique()} urban centres.")

frames = []
skipped = []
with rasterio.open(pop_path) as pop_src, rasterio.open(social_path) as soc_src, rasterio.open(mask_path) as mask_src:
    risk_srcs = [rasterio.open(p) for p in risk_paths]
    for city, b in blocks.groupby("urban_center_name"):
        geoms = shapely.from_wkb(b["geometry"].values)
        bounds = shapely.total_bounds(geoms)
        win = from_bounds(*bounds, transform=pop_src.transform).round_offsets().round_lengths()
        # Skip urban centres smaller than one grid cell, or outside the raster
        if win.width < 1 or win.height < 1:
            skipped.append(city)
            continue
        try:
            win = win.intersection(rasterio.windows.Window(0, 0, pop_src.width, pop_src.height))
        except rasterio.errors.WindowError:
            skipped.append(city)
            continue
        transform = pop_src.window_transform(win)

        pop = pop_src.read(1, window=win).astype(float)
        social = soc_src.read(1, window=win).astype(float)
        water = mask_src.read(1, window=win)
        block_id = rasterize(((g, i + 1) for i, g in enumerate(geoms)), out_shape=pop.shape,
                             transform=transform, fill=0, dtype="int32")

        keep = (block_id > 0) & (pop > 0) & (social != -999) & np.isfinite(social) & ~(water > 50)
        if keep.sum() == 0:
            continue
        d = pd.DataFrame({"pop": pop[keep], "frwi": social[keep],
                          "k": b["k_complexity"].values[block_id[keep] - 1]})
        for model, src in zip(models, risk_srcs):
            risk = src.read(1, window=win).astype(float)
            d[model] = np.nan_to_num(risk[keep], nan=0.0)
        d["pct"] = within_percentile(d["frwi"].values, d["pop"].values)
        d["city"] = city
        frames.append(d)
    for src in risk_srcs:
        src.close()

if skipped:
    logging.info(f"Skipped {len(skipped)} urban centres smaller than one grid cell or outside the raster: {skipped}")

if not frames:
    raise ValueError(f"No urban centre cells found for {iso3}.")

cells = pd.concat(frames, ignore_index=True)
cells["kc"] = pd.cut(cells["k"], K_BINS, labels=K_LABELS)
logging.info(f"{len(cells)} cells, {cells['pop'].sum() / 1e6:.2f} M people in urban centres.")

rows = []
groups = list(cells.groupby("city")) + [("ALL_URBAN_CENTRES", cells)]
for city, d in groups:
    pop_total = d["pop"].sum()
    hi = (d["k"] >= 5).values
    base = {"ISO3": iso3, "urban_centre": city, "population": pop_total, "cells": len(d),
            "share_pop_k5plus": 100 * d.loc[hi, "pop"].sum() / pop_total,
            "rho_k_frwi": spearmanr(d["k"], d["pct"])[0] if len(d) > 2 else np.nan}
    for lab in K_LABELS:
        s = d[d["kc"] == lab]
        base[f"pop_share_{lab}"] = 100 * s["pop"].sum() / pop_total
        base[f"frwi_pctile_{lab}"] = np.average(s["pct"], weights=s["pop"]) if s["pop"].sum() > 0 else np.nan
    for model in models:
        exposed = (d["pop"] * d[model]).sum()
        row = dict(base, model=model, people_exposed=exposed,
                   CI_complexity=concentration_index(d[model].values, d["pop"].values, -d["k"].values),
                   CI_frwi_within_city=concentration_index(d[model].values, d["pop"].values, d["pct"].values),
                   share_exposed_k5plus=100 * (d["pop"] * d[model])[hi].sum() / exposed if exposed > 0 else np.nan)
        for lab in K_LABELS:
            s = d[d["kc"] == lab]
            row[f"pct_flooded_{lab}"] = 100 * (s["pop"] * s[model]).sum() / s["pop"].sum() if s["pop"].sum() > 0 else np.nan
        rows.append(row)

out = pd.DataFrame(rows)
out.to_csv(output_path, index=False)
logging.info(f"Wrote {len(out)} rows to {output_path}.")
