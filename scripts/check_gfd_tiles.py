"""
One-off check of the GFD events that Earth Engine exported as several tiles.

Run on a compute node from the repo root, BEFORE re-running prepare_gfd_merge
(it uses the current prep files to work out which tile was kept):

    python scripts/check_gfd_tiles.py

For every zip in data/inputs/gfd/raw/ holding more than one GeoTIFF it reports:
  - which tile the current data/inputs/gfd/prep/DFO_{id}.tif came from (the others were dropped)
  - flooded cells (band 1 > 0) in each tile
  - flooded cells kept and dropped per country, whether the country is one of the
    analysis countries, and whether it is missing from that event's results entirely
  - for analysis countries that lost cells: the share of the country's flooded
    cell-events in gfd_all_combined.tif that the dropped tiles represent

Writes:
  data/results/gfd_checks/gfd_tiles.csv
  data/results/gfd_checks/gfd_tiles_countries.csv
"""

import glob
import os
import zipfile

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import rasterio.features
import rasterio.windows
import yaml
from shapely.geometry import box

RAW = "data/inputs/gfd/raw"
PREP = "data/inputs/gfd/prep"
ADM0 = "data/inputs/boundaries/global/geoBoundariesCGAZ_ADM0.gpkg"
MERGED = "data/inputs/gfd/merged/gfd_all_combined.tif"
OUT = "data/results/gfd_checks"
BLOCK_ROWS = 4096  # read tiles in row blocks to keep memory down

os.makedirs(OUT, exist_ok=True)

with open("config/config.yaml") as f:
    analysis_countries = set(yaml.safe_load(f)["iso_codes"])

event_types = {}
for flood_type in ["rain", "snow", "dam", "storm"]:
    with open(f"config/gfd_{flood_type}.txt") as f:
        for line in f:
            if line.strip():
                event_types[line.strip()] = flood_type
event_years = pd.read_csv("config/gfd_years.csv", encoding="utf-8-sig")
event_years = dict(zip(event_years["DFO_ID"].astype(str), event_years["Year"]))

tile_rows = []
country_rows = []

zipped_files = sorted(glob.glob(os.path.join(RAW, "*.zip")))
print(f"Checking {len(zipped_files)} zips for tiled events...")

for zip_path in zipped_files:
    with zipfile.ZipFile(zip_path) as zf:
        tif_members = sorted(m for m in zf.namelist() if m.lower().endswith(".tif"))
    if len(tif_members) < 2:
        continue

    event = os.path.basename(tif_members[0]).split("_From")[0]  # e.g. DFO_1725
    event_id = event.replace("DFO_", "")
    print(f"{event}: {len(tif_members)} tiles")

    # Which tile does the current prep file match?
    prep_file = os.path.join(PREP, f"{event}.tif")
    prep_bounds = None
    if os.path.exists(prep_file):
        with rasterio.open(prep_file) as prep_src:
            prep_bounds = prep_src.bounds

    for member in tif_members:
        path = f"/vsizip/{os.path.abspath(zip_path)}/{member}"
        with rasterio.open(path) as src:
            if prep_bounds is None:
                kept = None
            else:
                kept = bool(np.allclose(tuple(src.bounds), tuple(prep_bounds), atol=src.res[0] / 2))

            # Countries overlapping this tile
            adm0 = gpd.read_file(ADM0, bbox=tuple(src.bounds))
            if adm0.crs != src.crs:
                adm0 = adm0.to_crs(src.crs)
            adm0 = adm0[adm0.intersects(box(*src.bounds))].reset_index(drop=True)
            shapes = [(geom, i + 1) for i, geom in enumerate(adm0.geometry)]

            # Count flooded cells per country, one block of rows at a time
            counts = np.zeros(len(shapes) + 1, dtype=np.int64)
            for row_off in range(0, src.height, BLOCK_ROWS):
                window = rasterio.windows.Window(0, row_off, src.width, min(BLOCK_ROWS, src.height - row_off))
                flooded = src.read(1, window=window) > 0  # NaN > 0 is False
                if not flooded.any():
                    continue
                if shapes:
                    ids = rasterio.features.rasterize(shapes, out_shape=flooded.shape,
                                                      transform=src.window_transform(window),
                                                      fill=0, dtype="int32")
                else:
                    ids = np.zeros(flooded.shape, dtype="int32")
                counts += np.bincount(ids[flooded], minlength=len(shapes) + 1)

            tile_rows.append({
                "event": event, "type": event_types.get(event_id), "year": event_years.get(event_id),
                "n_tiles": len(tif_members), "tile": os.path.basename(member),
                "kept_in_prep": kept, "rows": src.height, "cols": src.width,
                "flooded_cells": int(counts.sum()),
                "flooded_cells_outside_adm0": int(counts[0]),
            })
            for i, iso3 in enumerate(adm0["shapeGroup"]):
                if counts[i + 1] > 0:
                    country_rows.append({"event": event, "ISO3": iso3, "kept_in_prep": kept,
                                         "flooded_cells": int(counts[i + 1])})

tiles = pd.DataFrame(tile_rows)
tiles.to_csv(os.path.join(OUT, "gfd_tiles.csv"), index=False)
print(f"{tiles['event'].nunique() if len(tiles) else 0} tiled events, {len(tiles)} tiles.")

if not country_rows:
    print("No flooded cells found in tiled events.")
    raise SystemExit

# Kept vs dropped flooded cells per event and country
by_tile = pd.DataFrame(country_rows)
by_tile["status"] = by_tile["kept_in_prep"].map({True: "kept", False: "dropped"}).fillna("unknown")
countries = (by_tile.pivot_table(index=["event", "ISO3"], columns="status", values="flooded_cells",
                                 aggfunc="sum", fill_value=0)
             .reset_index())
for col in ["kept", "dropped", "unknown"]:
    if col not in countries.columns:
        countries[col] = 0
countries = countries.rename(columns={"kept": "flooded_cells_kept", "dropped": "flooded_cells_dropped",
                                      "unknown": "flooded_cells_unknown"})
countries["in_analysis"] = countries["ISO3"].isin(analysis_countries)
countries["missing_from_event_results"] = (countries["in_analysis"]
                                           & (countries["flooded_cells_kept"] == 0)
                                           & (countries["flooded_cells_dropped"] > 0))

# How big are the dropped cells relative to everything GFD records for that country?
countries["country_flooded_cell_events_in_merged"] = np.nan
affected = sorted(countries.loc[countries["in_analysis"] & (countries["flooded_cells_dropped"] > 0), "ISO3"].unique())
if affected and os.path.exists(MERGED):
    adm0_all = gpd.read_file(ADM0)
    with rasterio.open(MERGED) as merged:
        for iso3 in affected:
            geoms = adm0_all.loc[adm0_all["shapeGroup"] == iso3].to_crs(merged.crs).geometry
            window = rasterio.windows.from_bounds(*geoms.total_bounds, transform=merged.transform)
            window = window.round_offsets().round_lengths()
            window = window.intersection(rasterio.windows.Window(0, 0, merged.width, merged.height))
            values = merged.read(1, window=window)
            inside = rasterio.features.geometry_mask(list(geoms), out_shape=values.shape,
                                                     transform=merged.window_transform(window), invert=True)
            total = float(values[inside & (values > 0)].sum())
            countries.loc[countries["ISO3"] == iso3, "country_flooded_cell_events_in_merged"] = total
            print(f"  {iso3}: {total:,.0f} flooded cell-events in {os.path.basename(MERGED)}")
elif affected:
    print(f"{MERGED} not found, skipping the share calculation.")

dropped_by_country = countries.groupby("ISO3")["flooded_cells_dropped"].transform("sum")
countries["country_share_dropped_all_events"] = (
    dropped_by_country / (countries["country_flooded_cell_events_in_merged"] + dropped_by_country))

countries = countries.sort_values(["in_analysis", "flooded_cells_dropped"], ascending=[False, False])
countries.to_csv(os.path.join(OUT, "gfd_tiles_countries.csv"), index=False)

print("\nAnalysis countries with dropped flooded cells:")
print(countries.loc[countries["in_analysis"] & (countries["flooded_cells_dropped"] > 0),
                    ["event", "ISO3", "flooded_cells_kept", "flooded_cells_dropped",
                     "missing_from_event_results", "country_share_dropped_all_events"]].to_string(index=False))
print(f"\nWritten to {OUT}/")
