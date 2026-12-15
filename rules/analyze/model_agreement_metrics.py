"""
Who is exposed where flood models agree and where they disagree (exact grid cells).

For each pair of alternative hazard models given (river: JRC vs GIRI; coastal: Deltares vs LISCoAsT, which
exists only at 1-in-100), every valid populated cell in the country (ADM0 boundary,
population > 0, wealth data, < 50% permanent water) that either model floods goes in one zone:

  both      flooded in both models
  A only    flooded in the first model only
  B only    flooded in the second model only

A cell counts as flooded when its V-EXP risk is above 1e-6 (risk is 1 at any depth of 0.1 mm or more).
This threshold also drops the 5e-324 values left in place of zeros in some coastal clips.

For each zone, and for each model's full flooded area for reference, we report:

  * people in the zone
  * CI = 2 x (population-weighted mean national frwi rank) - 1, the same national ranking as the main
    analysis; negative = the zone's people are concentrated among the nationally poorer
  * the share of the zone's people in each national wealth fifth
  * the share of the zone's people in rural areas, towns & semi-dense areas, and cities (GHS-SMOD to
    DEGURBA level 1, as in inequality_metrics_degurba.py), with the share of people whose cell has a
    valid settlement code

Memory: the rasters are read in strips of rows and only the valid populated cells are kept, as 1-D
arrays. A country the size of Brazil has about 2 billion grid cells, too many to hold several full
float64 copies in memory.
"""

import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import Window
from rasterio.windows import transform as window_transform

if __name__ == "__main__":

    try:
        admin_path: str = snakemake.input["admin_areas"]
        social_path: str = snakemake.input["social_file"]
        pop_path: str = snakemake.input["pop_file"]
        urban_path: str = snakemake.input["urban_file"]
        mask_path: str = snakemake.input["mask_file"]
        risk_paths: dict = {k: getattr(snakemake.input, k) for k in ("river_a", "river_b", "coast_a", "coast_b")
                            if hasattr(snakemake.input, k)}
        pairs: dict = snakemake.params["pairs"]
        return_period: int = int(snakemake.params["return_period"])
        output_path: str = snakemake.output["csv"]
        iso3: str = snakemake.wildcards.ISO3
    except NameError:
        raise ValueError("Must be run via snakemake.")

logging.basicConfig(format="%(asctime)s %(process)d %(filename)s %(message)s", level=logging.INFO)

FLOOD_THRESHOLD = 1e-6
STRIP_ROWS = 1024
DEGURBA = {11: "rural", 12: "rural", 13: "rural",
           21: "towns", 22: "towns", 23: "towns",
           30: "cities"}
SETTLEMENTS = ["rural", "towns", "cities"]

admin = gpd.read_file(admin_path, layer="ADM0")
geoms = [g.__geo_interface__ for g in admin.geometry]

srcs = {"pop": rasterio.open(pop_path), "social": rasterio.open(social_path),
        "urban": rasterio.open(urban_path), "water": rasterio.open(mask_path)}
srcs.update({k: rasterio.open(p) for k, p in risk_paths.items()})
shape = srcs["pop"].shape
transform = srcs["pop"].transform
for name, src in srcs.items():
    assert src.shape == shape, f"{name} ({src.name}) is not on the population grid"

logging.info(f"Reading {iso3} ({shape[0]} x {shape[1]} cells) in strips of {STRIP_ROWS} rows.")
keep = {k: [] for k in ["pop", "social", "urban"] + list(risk_paths)}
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
    in_country = geometry_mask(geoms, transform=window_transform(window, transform),
                               invert=True, out_shape=pop.shape)
    valid &= in_country
    if not valid.any():
        continue
    keep["pop"].append(pop[valid].astype(np.float64))
    keep["social"].append(social[valid])
    keep["urban"].append(srcs["urban"].read(1, window=window)[valid])
    for k in risk_paths:
        keep[k].append(srcs[k].read(1, window=window)[valid] > FLOOD_THRESHOLD)  # NaN counts as dry
for src in srcs.values():
    src.close()

pop = np.concatenate(keep.pop("pop"))
social = np.concatenate(keep.pop("social"))
urban = np.concatenate(keep.pop("urban"))
flooded = {k: np.concatenate(v) for k, v in keep.items()}
del keep
logging.info(f"{len(pop)} valid cells, {pop.sum() / 1e6:.2f} M people.")

# National population-weighted fractional rank by wealth (poorest = 0)
order = np.argsort(social, kind="stable")
cum = np.cumsum(pop[order])
rank = np.empty(len(pop))
rank[order] = (cum - pop[order] / 2) / cum[-1]
del order, cum, social
fifth = np.minimum((rank * 5).astype(np.int8), 4)

# Settlement class: 0 rural, 1 towns, 2 cities, -1 no valid code
settlement = np.full(len(pop), -1, dtype=np.int8)
for code, name in DEGURBA.items():
    settlement[urban == code] = SETTLEMENTS.index(name)
del urban

total_pop = pop.sum()
rows = []
for hazard, (name_a, name_b) in pairs.items():
    key_a, key_b = ("river_a", "river_b") if hazard == "river" else ("coast_a", "coast_b")
    if key_a not in flooded or key_b not in flooded:
        logging.info(f"No {hazard} maps given; skipping the {hazard} pair.")
        continue
    a = flooded[key_a]
    b = flooded[key_b]
    zones = {
        "both": a & b,
        f"{name_a} only": a & ~b,
        f"{name_b} only": b & ~a,
        f"{name_a} (all)": a,
        f"{name_b} (all)": b,
    }
    for zone, m in zones.items():
        pz = pop[m]
        row = {"ISO3": iso3, "return_period": return_period, "hazard": hazard, "zone": zone, "people": pz.sum(),
               "share_of_country_pop": 100 * pz.sum() / total_pop}
        if pz.sum() > 0:
            row["CI"] = 2 * np.average(rank[m], weights=pz) - 1
            fz = fifth[m]
            for q in range(5):
                row[f"fifth{q + 1}_pct"] = 100 * pz[fz == q].sum() / pz.sum()
            s = settlement[m]
            coded = pz[s >= 0].sum()
            row["settlement_coded_pct"] = 100 * coded / pz.sum()
            for i, c in enumerate(SETTLEMENTS):
                row[f"{c}_pct"] = 100 * pz[s == i].sum() / coded if coded > 0 else np.nan
        rows.append(row)

out = pd.DataFrame(rows)
out.to_csv(output_path, index=False)
logging.info(f"Wrote {len(out)} rows to {output_path}.")
