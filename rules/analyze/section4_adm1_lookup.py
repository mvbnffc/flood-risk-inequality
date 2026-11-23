"""
ADM2 -> ADM1 lookup and simplified ADM1 outlines, for drawing Section 4 results at ADM1.

Run from the repo root (same environment as Snakemake):
    python rules/analyze/section4_adm1_lookup.py

Reads   data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg   (layers ADM1, ADM2)
Writes  data/results/section4_adm2/section4_adm2_to_adm1.csv  ISO3, shapeID (ADM2), adm1_id, adm1_name, how
        data/results/section4_adm2/section4_adm1_outlines.gpkg ISO3, adm1_id, adm1_name, geometry (EPSG:4326, simplified)

Each ADM2 goes to the ADM1 that contains a point inside it (representative point); points on a border or in a gap
go to the nearest ADM1. Countries whose Section 4 units are ADM1 (no ADM2 layer) map each unit to itself.
"""
import os
import warnings

import geopandas as gpd
import pandas as pd
import yaml

SIMPLIFY_DEG = 0.01
OUT = "data/results/section4_adm2"
warnings.filterwarnings("ignore", message=".*geographic CRS.*")


def layers_of(path):
    try:
        return set(gpd.list_layers(path)["name"])
    except AttributeError:                      # geopandas < 1.0
        import fiona
        return set(fiona.listlayers(path))


iso_codes = yaml.safe_load(open("config/config.yaml"))["iso_codes"]
links, outlines = [], []
for iso in iso_codes:
    path = f"data/inputs/boundaries/{iso}/geobounds_{iso}.gpkg"
    if not os.path.exists(path):
        print(f"{iso}: no boundaries file, skipped")
        continue
    layers = layers_of(path)
    if "ADM1" not in layers:
        print(f"{iso}: no ADM1 layer, skipped")
        continue
    a1 = gpd.read_file(path, layer="ADM1")[["shapeID", "shapeName", "geometry"]]
    a1 = a1.rename(columns={"shapeID": "adm1_id", "shapeName": "adm1_name"})
    o = a1.to_crs("EPSG:4326")
    o["geometry"] = o.simplify(SIMPLIFY_DEG, preserve_topology=True)
    outlines.append(o.assign(ISO3=iso))

    if "ADM2" in layers:
        a2 = gpd.read_file(path, layer="ADM2")[["shapeID", "geometry"]].to_crs(a1.crs)
        pts = a2.copy()
        pts["geometry"] = a2.representative_point()
        j = gpd.sjoin(pts, a1, how="left", predicate="within").drop_duplicates("shapeID")
        j["how"] = "within"
        miss = j.adm1_id.isna()
        if miss.any():
            near = gpd.sjoin_nearest(pts[pts.shapeID.isin(j.shapeID[miss])], a1, how="left").drop_duplicates("shapeID")
            j = pd.concat([j[~miss], near.assign(how="nearest")])
        j = j[["shapeID", "adm1_id", "adm1_name", "how"]]
    else:                                        # Section 4 used ADM1 units for this country
        j = a1[["adm1_id", "adm1_name"]].assign(shapeID=a1.adm1_id, how="same unit")
    links.append(j.assign(ISO3=iso))
    print(f"{iso}: {len(j)} units -> {j.adm1_id.nunique()} ADM1 ({(j.how == 'nearest').sum()} by nearest)")

lk = pd.concat(links)[["ISO3", "shapeID", "adm1_id", "adm1_name", "how"]]
lk.to_csv(os.path.join(OUT, "section4_adm2_to_adm1.csv"), index=False)
gpd.GeoDataFrame(pd.concat(outlines, ignore_index=True), crs="EPSG:4326")[["ISO3", "adm1_id", "adm1_name", "geometry"]].to_file(
    os.path.join(OUT, "section4_adm1_outlines.gpkg"), driver="GPKG")
print(f"Done: {len(lk)} units, {lk.adm1_id.nunique()} ADM1 -> {OUT}/section4_adm2_to_adm1.csv, section4_adm1_outlines.gpkg")
