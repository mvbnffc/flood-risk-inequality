"""
Section 4 (revision) - per admin unit: people and people-weighted risk by NATIONAL wealth
percentile (100 bins), for the baseline and with the unit protected (RP100 by default).

Companion to section4_adm2_table.py (which gives the same quantities by quintile). Cells,
population grid, water mask, ranking rule and "ranked cell" definition are identical, so
summing the 20 percentiles of a quintile reproduces that quintile's columns in the unit table.

Percentiles use the same cumulative-population rule as the quintiles:
    pct = clip(ceil(100 * cum_pop / total_pop), 1, 100)   over cells sorted by the social indicator
Ties (cells with identical RWI) are not split across bins: a cell goes to the bin its
cumulative population falls in, exactly as for quintiles.

Output (long, one row per unit x percentile with any population; unit "_unassigned" as before):
    shapeID, pct, pop, risk_base, risk_fp, avoided
      pop        population in ranked cells
      risk_*     sum(pop * AAR) in that scenario
      avoided    sum(pop * max(0, AAR_base - AAR_fp)), cell by cell
Plus a one-row checks file with national totals and the CI from percentiles and from exact ranks.
"""

import logging
import time

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize

if __name__ == "__main__":

    try:
        inp = snakemake.input
        admin_path: str = inp["admin_areas"]
        social_path: str = inp["social_file"]
        pop_path: str = inp["pop_file"]
        mask_path: str = inp["mask_file"]
        base_path: str = inp["base_res"]
        fp_path: str = inp["fp_res"]
        out_path: str = snakemake.output["pct"]
        checks_out: str = snakemake.output["checks"]
        admin_level: str = snakemake.wildcards.ADMIN_SLUG
        country: str = snakemake.wildcards.ISO3
        model: str = snakemake.wildcards.MODEL
        social_name: str = snakemake.wildcards.SOCIAL
    except NameError:
        raise ValueError("Must be run via snakemake.")

N_BINS = 100
logging.basicConfig(format="%(asctime)s %(process)d %(filename)s %(message)s", level=logging.INFO)
t0 = time.time()
logging.info(f"Section 4 percentile table: {country} {admin_level} {model} {social_name}")


def read_band(path, ref):
    with rasterio.open(path) as src:
        if src.shape != ref["shape"]:
            raise ValueError(f"{path} has shape {src.shape}, expected {ref['shape']}")
        if not src.transform.almost_equals(ref["transform"]):
            raise ValueError(f"{path} is not on the population grid")
        return src.read(1, out_dtype="float32")


with rasterio.open(pop_path) as src:
    ref = {"shape": src.shape, "transform": src.transform, "crs": src.crs}
    pop = src.read(1, out_dtype="float32")

adm0 = gpd.read_file(admin_path, layer="ADM0")
units = gpd.read_file(admin_path, layer=admin_level)[["shapeID", "geometry"]]
units = units.dropna(subset=["geometry"])
units = units[~units.geometry.is_empty].reset_index(drop=True)
if ref["crs"] is not None and adm0.crs is not None and adm0.crs != ref["crs"]:
    adm0 = adm0.to_crs(ref["crs"])
if ref["crs"] is not None and units.crs is not None and units.crs != ref["crs"]:
    units = units.to_crs(ref["crs"])
n_units = len(units)

in_country = rasterize(
    [(g, 1) for g in adm0.geometry if g is not None and not g.is_empty],
    out_shape=ref["shape"], transform=ref["transform"], fill=0, dtype="uint8",
).astype(bool)
unit_raster = rasterize(
    [(g, i) for i, g in enumerate(units.geometry)],
    out_shape=ref["shape"], transform=ref["transform"], fill=-1, dtype="int32",
)
water = read_band(mask_path, ref)
land = ~(water > 50)  # same threshold as section4_adm2_table.py
del water

idx = np.flatnonzero(in_country & land & np.isfinite(pop) & (pop > 0))
del in_country, land
p = pop.ravel()[idx].astype(np.float64)
del pop
u = unit_raster.ravel()[idx]
del unit_raster
social = read_band(social_path, ref)
social[social == -999] = np.nan
s = social.ravel()[idx]
del social
base = read_band(base_path, ref).ravel()[idx]
fp = read_band(fp_path, ref).ravel()[idx]
del idx

ranked = np.isfinite(s) & np.isfinite(base) & np.isfinite(fp)
p, u, s, base, fp = p[ranked], u[ranked], s[ranked], base[ranked], fp[ranked]
n = p.size
logging.info(f"{n} ranked cells, {n_units} units.")

pct = np.ones(n, dtype=np.int64)
rank = np.full(n, np.nan)
if n > 0:
    order = np.argsort(s, kind="stable")
    ps = p[order]
    cum = np.cumsum(ps)
    total = cum[-1]
    pct[order] = np.clip(np.ceil(N_BINS * cum / total), 1, N_BINS).astype(np.int64)
    # exact fractional rank with ties at the group mid-point, as in section4_adm2_table.py
    ss = s[order]
    new = np.empty(n, dtype=bool)
    new[0] = True
    new[1:] = ss[1:] != ss[:-1]
    starts = np.flatnonzero(new)
    gpop = np.add.reduceat(ps, starts)
    r_group = (cum[starts] - ps[starts] + 0.5 * gpop) / total
    rank[order] = r_group[np.cumsum(new) - 1]
    del order, ps, cum, ss, new, starts, gpop, r_group

ub = np.where(u >= 0, u, n_units).astype(np.int64)
key = ub * N_BINS + (pct - 1)
size = (n_units + 1) * N_BINS
rb = p * base
rf = p * fp
av = p * np.maximum(0.0, base.astype(np.float64) - fp)
tab = pd.DataFrame({
    "pop": np.bincount(key, weights=p, minlength=size),
    "risk_base": np.bincount(key, weights=rb, minlength=size),
    "risk_fp": np.bincount(key, weights=rf, minlength=size),
    "avoided": np.bincount(key, weights=av, minlength=size),
})
ids = np.array(list(units["shapeID"].astype(str)) + ["_unassigned"])
tab["shapeID"] = np.repeat(ids, N_BINS)
tab["pct"] = np.tile(np.arange(1, N_BINS + 1), n_units + 1)
tab = tab[tab["pop"] > 0][["shapeID", "pct", "pop", "risk_base", "risk_fp", "avoided"]]
tab.to_csv(out_path, index=False, float_format="%.6g")

# national checks: CI from percentile mid-points vs exact ranks
mid = (np.arange(1, N_BINS + 1) - 0.5) / N_BINS
nat = tab.groupby("pct")[["risk_base", "risk_fp", "avoided"]].sum().reindex(range(1, N_BINS + 1), fill_value=0)
checks = {"ISO3": country, "admin_level": admin_level, "model": model, "social": social_name,
          "n_units": n_units, "n_rows": len(tab), "pop_ranked": p.sum()}
for col, w in (("risk_base", rb), ("risk_fp", rf), ("avoided", av)):
    tot = nat[col].sum()
    checks[f"{col}_total"] = tot
    checks[f"CI_{col}_pct"] = 2 * (nat[col].values * mid).sum() / tot - 1 if tot > 0 else np.nan
    checks[f"CI_{col}_exact"] = 2 * (w * rank).sum() / w.sum() - 1 if w.sum() > 0 else np.nan
checks["runtime_s"] = round(time.time() - t0, 1)
pd.DataFrame([checks]).to_csv(checks_out, index=False)
logging.info(f"Done: {len(tab)} rows; CI base exact {checks['CI_risk_base_exact']:.4f}, "
             f"from percentiles {checks['CI_risk_base_pct']:.4f}")
