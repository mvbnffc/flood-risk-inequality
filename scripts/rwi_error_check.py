"""
RWI error check for Reviewer 1, comment 3 (elevation feeds both the wealth and the flood layers).

Asks whether the RWI's predicted error (the `error` field, Chi et al. 2022 SI Table S4) is higher
for people exposed to flooding than for people who are not, and whether the national CI changes
when the least reliable wealth cells are dropped.

Run on the cluster from the repo root, after the process_rwi_error_grid rule has written
data/inputs/rwi/rwi_error.tif:

    python scripts/rwi_error_check.py          # all countries in config/config.yaml
    python scripts/rwi_error_check.py RWA      # one country, as a quick test

Uses the same inputs as the headline CI (rule inequality_metrics): GHS-POP 2020, frwi,
surface-water mask > 50% removed, 1-in-100 exposure (V-EXP) for the four river x coastal
combinations. Writes one CSV per country to data/results/rwi_error_check/ (finished countries
are skipped on a re-run) and combines them into data/results/rwi_error_check/rwi_error_check.csv.

Columns (one row per country x model):
    pop, exposed               people in valid cells, people exposed at 1-in-100
    exposed_no_error_share     share of exposed people in cells with no RWI of their own (frwi-filled)
    err_exposed, err_unexposed population-weighted mean RWI error
    err_ratio                  err_exposed / err_unexposed
    err_exposed_q1..q5         the same within national wealth fifths (q1 = poorest),
    err_unexposed_q1..q5       so the comparison is not just poor vs rich areas
    ci                         national CI, same formula as inequality_metrics.py (sanity check
                               against the published value; ties in frwi may move it slightly)
    ci_error_cells             CI over cells with their own RWI only (the baseline for the two drops)
    ci_drop_err_top25          CI after dropping the 25% of people in the highest-error cells
    ci_drop_err_top50          CI after dropping the 50% of people in the highest-error cells
"""
import os
import sys

import numpy as np
import pandas as pd
import yaml

MODELS = [
    "comb-jrc-deltares-coastal",
    "comb-giri-deltares-coastal",
    "comb-jrc-liscoast-coastal",
    "comb-giri-liscoast-coastal",
]
ERROR_TIF = "data/inputs/rwi/rwi_error.tif"
OUT = "data/results/rwi_error_check"
C = "data/inputs/analysis/countries/{iso}/{iso}"


def rank_by_wealth(pop, wealth):
    """Fractional population rank (0-1) in wealth order, as in inequality_metrics.py."""
    order = np.argsort(wealth, kind="stable")
    cum = np.cumsum(pop[order])
    rank = np.empty_like(pop, dtype="float64")
    rank[order] = (cum - 0.5 * pop[order]) / cum[-1]
    return rank


def concentration_index(pop, wealth, risk):
    """CI = 2 x (exposure-weighted mean wealth rank) - 1, identical to inequality_metrics.py."""
    if pop.sum() == 0:
        return np.nan
    rank = rank_by_wealth(pop, wealth)
    w = pop * risk
    if w.sum() == 0:
        return np.nan
    return 2 * np.sum(w * rank) / w.sum() - 1


def wmean(x, w):
    return np.sum(x * w) / w.sum() if w.sum() > 0 else np.nan


def country_rows(pop, wealth, error, risks):
    """pop, wealth, error: flat arrays over valid cells. risks: {model: flat array or None}."""
    rank = rank_by_wealth(pop, wealth)
    fifth = np.minimum((rank * 5).astype(int), 4)          # 0 = poorest fifth
    has_err = ~np.isnan(error)

    # error cut-offs by people, among cells that have an error value
    cuts = {}
    if has_err.any():
        e, p = error[has_err], pop[has_err]
        o = np.argsort(e, kind="stable")
        share = np.cumsum(p[o]) / p.sum()
        for top in (25, 50):
            cuts[top] = e[o][np.searchsorted(share, 1 - top / 100)]

    rows = []
    for model, risk in risks.items():
        row = {"model": model}
        if risk is None:
            rows.append(row)
            continue
        exp_w = pop * risk
        une_w = pop * (1 - risk)
        row["pop"] = pop.sum()
        row["exposed"] = exp_w.sum()
        row["exposed_no_error_share"] = exp_w[~has_err].sum() / exp_w.sum() if exp_w.sum() > 0 else np.nan
        e = np.where(has_err, error, 0.0)
        row["err_exposed"] = wmean(e[has_err], exp_w[has_err])
        row["err_unexposed"] = wmean(e[has_err], une_w[has_err])
        row["err_ratio"] = row["err_exposed"] / row["err_unexposed"] if row["err_unexposed"] else np.nan
        for q in range(5):
            m = has_err & (fifth == q)
            row[f"err_exposed_q{q + 1}"] = wmean(e[m], exp_w[m])
            row[f"err_unexposed_q{q + 1}"] = wmean(e[m], une_w[m])
        row["ci"] = concentration_index(pop, wealth, risk)
        # same sample as the drop tests (cells with their own RWI), nothing dropped
        row["ci_error_cells"] = concentration_index(pop[has_err], wealth[has_err], risk[has_err])
        for top, cut in cuts.items():
            # keep cells without an error value (frwi-filled) out of this test: they have no error estimate
            keep = has_err & (error < cut)
            row[f"ci_drop_err_top{top}"] = concentration_index(pop[keep], wealth[keep], risk[keep])
        rows.append(row)
    return rows


def run_country(iso):
    import rasterio
    from rasterio.warp import reproject, Resampling

    pop_path = C.format(iso=iso) + "_ghs-pop_2020.tif"
    with rasterio.open(pop_path) as src:
        pop = src.read(1).astype("float64")
        transform, crs, shape = src.transform, src.crs, src.shape
    valid = np.isfinite(pop) & (pop > 0)

    with rasterio.open(C.format(iso=iso) + "_frwi.tif") as src:
        wealth = src.read(1).astype("float64")
    wealth[wealth == -999] = np.nan
    valid &= np.isfinite(wealth)

    with rasterio.open(C.format(iso=iso) + "_surface_water.tif") as src:
        valid &= ~(src.read(1) > 50)

    risk_full = {}
    for model in MODELS:
        path = f"data/results/flood_risk/countries/{iso}/{iso}_{model}-flood-risk_RP100_V-EXP.tif"
        if not os.path.exists(path):
            print(f"  {iso}: missing {path}")
            risk_full[model] = None
            continue
        with rasterio.open(path) as src:
            r = src.read(1).astype("float64")
        valid &= np.isfinite(r)          # same rule as inequality_metrics.py: drop NaN flood cells
        risk_full[model] = r

    # RWI error onto the population grid (nearest, as for the RWI itself)
    err = np.full(shape, np.nan, dtype="float64")
    with rasterio.open(ERROR_TIF) as src:
        reproject(
            source=rasterio.band(src, 1), destination=err,
            src_transform=src.transform, src_crs=src.crs, src_nodata=-999,
            dst_transform=transform, dst_crs=crs, dst_nodata=np.nan,
            resampling=Resampling.nearest,
        )
    err[err == -999] = np.nan

    pop, wealth, err = pop[valid], wealth[valid], err[valid]
    risks = {m: (None if r is None else np.clip(r[valid], 0, 1)) for m, r in risk_full.items()}
    del risk_full

    rows = country_rows(pop, wealth, err, risks)
    for r in rows:
        r["iso3"] = iso
    return pd.DataFrame(rows)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 1:
        isos = sys.argv[1:]
    else:
        isos = yaml.safe_load(open("config/config.yaml"))["iso_codes"]

    for i, iso in enumerate(isos, 1):
        part = f"{OUT}/{iso}.csv"
        if os.path.exists(part):
            continue
        print(f"[{i}/{len(isos)}] {iso}", flush=True)
        try:
            df = run_country(iso)
            df.to_csv(part + ".tmp", index=False)
            os.replace(part + ".tmp", part)
        except Exception as ex:          # keep going; the failed country is listed at the end
            print(f"  {iso} failed: {ex}", flush=True)

    parts = [f"{OUT}/{iso}.csv" for iso in isos if os.path.exists(f"{OUT}/{iso}.csv")]
    allrows = pd.concat([pd.read_csv(p) for p in parts], ignore_index=True)
    cols = ["iso3", "model"] + [c for c in allrows.columns if c not in ("iso3", "model")]
    allrows[cols].to_csv(f"{OUT}/rwi_error_check.csv", index=False)
    missing = sorted(set(isos) - {os.path.basename(p)[:-4] for p in parts})
    print(f"Done: {len(parts)} countries written to {OUT}/rwi_error_check.csv")
    if missing:
        print("Not done:", " ".join(missing))
