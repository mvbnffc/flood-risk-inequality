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
"""

import logging

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask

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
DEGURBA = {11: "rural", 12: "rural", 13: "rural",
           21: "towns", 22: "towns", 23: "towns",
           30: "cities"}
SETTLEMENTS = ["rural", "towns", "cities"]

logging.info(f"Reading rasters for {iso3}.")
with rasterio.open(pop_path) as src:
    pop = src.read(1).astype(float)
    transform = src.transform
    shape = src.shape
with rasterio.open(social_path) as src:
    social = src.read(1).astype(float)
with rasterio.open(urban_path) as src:
    urban = src.read(1)
with rasterio.open(mask_path) as src:
    water = src.read(1)
flooded = {}
for key, path in risk_paths.items():
    with rasterio.open(path) as src:
        assert src.shape == shape, f"{path} is not on the population grid"
        flooded[key] = np.nan_to_num(src.read(1).astype(float), nan=0.0) > FLOOD_THRESHOLD

admin = gpd.read_file(admin_path, layer="ADM0")
in_country = geometry_mask([g.__geo_interface__ for g in admin.geometry], transform=transform,
                           invert=True, out_shape=shape)

valid = (in_country & (pop > 0) & np.isfinite(social) & (social != -999) & ~(water > 50))
logging.info(f"{valid.sum()} valid cells, {pop[valid].sum() / 1e6:.2f} M people.")

# National population-weighted fractional rank by wealth (poorest = 0)
p = pop[valid]
order = np.argsort(social[valid], kind="stable")
cum = np.cumsum(p[order])
rank_valid = np.empty(len(p))
rank_valid[order] = (cum - p[order] / 2) / cum[-1]
rank = np.full(shape, np.nan)
rank[valid] = rank_valid
fifth = np.full(shape, -1, dtype=int)
fifth[valid] = np.minimum((rank_valid * 5).astype(int), 4)
settlement = np.vectorize(lambda c: DEGURBA.get(int(c), ""), otypes=[object])(urban)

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
    for zone, z in zones.items():
        m = z & valid
        pz = pop[m]
        row = {"ISO3": iso3, "return_period": return_period, "hazard": hazard, "zone": zone, "people": pz.sum(),
               "share_of_country_pop": 100 * pz.sum() / p.sum()}
        if pz.sum() > 0:
            row["CI"] = 2 * np.average(rank[m], weights=pz) - 1
            for q in range(5):
                row[f"fifth{q + 1}_pct"] = 100 * pz[fifth[m] == q].sum() / pz.sum()
            s = settlement[m]
            row["settlement_coded_pct"] = 100 * pz[s != ""].sum() / pz.sum()
            coded = pz[s != ""].sum()
            for c in SETTLEMENTS:
                row[f"{c}_pct"] = 100 * pz[s == c].sum() / coded if coded > 0 else np.nan
        rows.append(row)

out = pd.DataFrame(rows)
out.to_csv(output_path, index=False)
logging.info(f"Wrote {len(out)} rows to {output_path}.")
