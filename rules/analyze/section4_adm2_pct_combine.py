"""
Section 4 (revision) - stack the per-country percentile tables into one long CSV (ISO3 first),
and the per-country checks into one table.
"""

import logging

import pandas as pd

if __name__ == "__main__":

    try:
        pct_paths = list(snakemake.input["pct"])
        check_paths = list(snakemake.input["checks"])
        iso_codes = list(snakemake.params["iso_codes"])
        out_path = snakemake.output["pct"]
        checks_out = snakemake.output["checks"]
    except NameError:
        raise ValueError("Must be run via snakemake.")

logging.basicConfig(format="%(asctime)s %(process)d %(filename)s %(message)s", level=logging.INFO)

frames = []
for iso, path in zip(iso_codes, pct_paths):
    df = pd.read_csv(path, dtype={"shapeID": str})
    df.insert(0, "ISO3", iso)
    frames.append(df)
out = pd.concat(frames, ignore_index=True)
out.to_csv(out_path, index=False, float_format="%.6g")
logging.info(f"Wrote {len(out)} rows for {len(frames)} countries.")

pd.concat([pd.read_csv(p) for p in check_paths], ignore_index=True).to_csv(checks_out, index=False)
