"""
Download Million Neighborhoods Africa block-level data (street blocks, block complexity, population)

References
---------
Bettencourt, L.M.A. & Marchio, N. (2025) Infrastructure deficits and informal settlements
in sub-Saharan Africa. Nature.
Data: Harvard Dataverse, doi:10.7910/DVN/DQY54U
Interactive map: https://www.millionneighborhoods.africa
"""

MN_DOI = "doi:10.7910/DVN/DQY54U"
MN_API = "https://dataverse.harvard.edu/api"
MN_DIR = "data/inputs/million_neighborhoods"


checkpoint million_neighborhoods_index:
    """
    List every file in the Dataverse record (name, file id, size, checksum) and save it as JSON.
    The bulk rule in rules/analyze/block_complexity.smk reads this list to work out which of our
    countries have block data, so only those are downloaded.
    """
    output:
        index=f"{MN_DIR}/file_index.json"
    run:
        import json
        import requests
        from pathlib import Path

        r = requests.get(f"{MN_API}/datasets/:persistentId/", params={"persistentId": MN_DOI}, timeout=120)
        r.raise_for_status()
        files = []
        for f in r.json()["data"]["latestVersion"]["files"]:
            df = f["dataFile"]
            files.append({
                "filename": df["filename"],
                "id": df["id"],
                "filesize": df.get("filesize"),
                "checksum": df.get("checksum", {}),
                "directoryLabel": f.get("directoryLabel", ""),
            })
        Path(output.index).parent.mkdir(parents=True, exist_ok=True)
        with open(output.index, "w") as fh:
            json.dump(files, fh, indent=1)
        print(f"{len(files)} files listed in {MN_DOI}")
"""
Test with
snakemake -c1 data/inputs/million_neighborhoods/file_index.json
"""


rule download_million_neighborhoods_country:
    """
    Download one country's block file ({ISO3}_geodata.parquet), check its checksum and move it into place.
    Skips the download if the file is already there.
    """
    input:
        index=f"{MN_DIR}/file_index.json"
    output:
        parquet=f"{MN_DIR}/{{ISO3}}_geodata.parquet"
    run:
        import json
        import hashlib
        import requests
        from pathlib import Path

        files = json.load(open(input.index))
        wanted = f"{wildcards.ISO3}_geodata.parquet".lower()
        match = [f for f in files if f["filename"].lower() == wanted]
        if not match:
            names = sorted(f["filename"] for f in files)
            raise ValueError(f"No file named {wanted} in {MN_DOI}. Files listed: {names[:20]} ...")
        f = match[0]

        tmp = Path(output.parquet + ".tmp")
        with requests.get(f"{MN_API}/access/datafile/{f['id']}", stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    fh.write(chunk)

        algo = f["checksum"].get("type", "").lower().replace("-", "")
        if algo in ("md5", "sha1", "sha256"):
            h = hashlib.new(algo)
            with open(tmp, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != f["checksum"]["value"]:
                tmp.unlink()
                raise ValueError(f"Checksum mismatch for {f['filename']}")
        tmp.rename(output.parquet)
"""
Test with
snakemake -c1 data/inputs/million_neighborhoods/KEN_geodata.parquet
"""
