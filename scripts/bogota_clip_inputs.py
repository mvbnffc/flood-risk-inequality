"""
Clip the COL national inputs to a Bogota window for the city case study (SI).

Run once on the cluster from the repo root:
    python scripts/bogota_clip_inputs.py

Writes small GeoTIFFs to data/inputs/analysis/cities/BOG/ (a few MB in total),
which can be copied to the Windows checkout and read by notebooks/S_bogota_case_study.ipynb.
Reads only existing pipeline outputs; nothing in the workflow is changed.
"""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/inputs/analysis/cities/BOG"
OUT.mkdir(parents=True, exist_ok=True)

# Bogota urban perimeter (strata blocks span lon -74.224 to -74.006, lat 4.466 to 4.837) plus a ~2 km buffer
BOUNDS_LONLAT = (-74.25, 4.44, -73.98, 4.86)

C = ROOT / "data/inputs/analysis/countries/COL"
R = ROOT / "data/results/flood_risk/countries/COL"
FILES = {
    "ghs-pop_2020": C / "COL_ghs-pop_2020.tif",
    "frwi": C / "COL_frwi.tif",
    "rwi": C / "COL_rwi.tif",
    "surface_water": C / "COL_surface_water.tif",
    "ghs-mod_fixed": C / "COL_ghs-mod_fixed.tif",
    "jrc-flood_RP100": C / "COL_jrc-flood_RP100.tif",      # depth (m)
    "giri-flood_RP100": C / "COL_giri-flood_RP100.tif",    # depth (cm, as downloaded)
    "jrc-flood-risk_RP100_V-EXP": R / "COL_jrc-flood-risk_RP100_V-EXP.tif",
    "giri-flood-risk_RP100_V-EXP": R / "COL_giri-flood-risk_RP100_V-EXP.tif",
}

ref = None
for name, path in FILES.items():
    if not path.exists():
        print(f"MISSING  {path.relative_to(ROOT)}")
        continue
    with rasterio.open(path) as src:
        b = transform_bounds("EPSG:4326", src.crs, *BOUNDS_LONLAT)
        win = from_bounds(*b, transform=src.transform).round_offsets().round_lengths()
        data = src.read(1, window=win)
        transform = src.window_transform(win)
        profile = src.profile.copy()
    profile.update(height=data.shape[0], width=data.shape[1], transform=transform,
                   compress="deflate", tiled=False)
    profile.pop("blockxsize", None)
    profile.pop("blockysize", None)
    out = OUT / f"BOG_{name}.tif"
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(data, 1)
    if ref is None:
        ref = (transform, data.shape, src.crs)
    same = (transform == ref[0]) and (data.shape == ref[1]) and (src.crs == ref[2])
    print(f"wrote    {out.relative_to(ROOT)}  shape={data.shape}  crs={src.crs}  "
          f"same grid as first file: {same}  min={np.nanmin(data):.3g} max={np.nanmax(data):.3g}")
