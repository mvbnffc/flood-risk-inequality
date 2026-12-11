"""
Section 2 SI: flood exposure by street-block complexity (Million Neighborhoods Africa) in urban centres,
compared with the within-city frwi ranking. 1-in-100-year flood, exposure only (V-EXP),
the four river x coastal combinations used in the main text.
"""

BC_COMB = ['comb-jrc-deltares-coastal', 'comb-jrc-liscoast-coastal',
           'comb-giri-deltares-coastal', 'comb-giri-liscoast-coastal']


rule block_complexity_metrics:
    """
    For each urban centre in a country: exposure by block complexity class, the CI with people ranked
    by block complexity, the CI with people ranked by within-city frwi, and the within-city frwi
    percentile of each complexity class. One row per urban centre x model combination.
    """
    input:
        blocks="data/inputs/million_neighborhoods/{ISO3}_geodata.parquet",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_frwi.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        risk_files=expand("data/results/flood_risk/countries/{{ISO3}}/{{ISO3}}_{MODEL}-flood-risk_RP100_V-EXP.tif", MODEL=BC_COMB),
    output:
        csv="data/results/social_flood/countries/{ISO3}/block_complexity/{ISO3}_block_complexity_RP100_V-EXP_S-frwi.csv"
    params:
        models=BC_COMB
    script:
        "./block_complexity_metrics.py"
"""
Test with
snakemake -c1 data/results/social_flood/countries/KEN/block_complexity/KEN_block_complexity_RP100_V-EXP_S-frwi.csv
"""


def block_complexity_countries(wildcards):
    """Countries in config['iso_codes'] that have a block file in the Million Neighborhoods record."""
    import json
    index = checkpoints.million_neighborhoods_index.get().output.index
    available = {f["filename"].lower() for f in json.load(open(index))}
    isos = [iso for iso in config['iso_codes'] if f"{iso}_geodata.parquet".lower() in available]
    return expand("data/results/social_flood/countries/{ISO3}/block_complexity/{ISO3}_block_complexity_RP100_V-EXP_S-frwi.csv", ISO3=isos)


rule block_complexity_all_countries:
    """
    Run every available country and stack the results into one table.
    """
    input:
        block_complexity_countries
    output:
        csv="data/results/social_flood/block_complexity_summary_RP100_V-EXP_S-frwi.csv"
    run:
        import pandas as pd
        pd.concat([pd.read_csv(f) for f in input], ignore_index=True).to_csv(output.csv, index=False)
        print(f"{len(input)} countries combined")
"""
Test with
snakemake -c4 data/results/social_flood/block_complexity_summary_RP100_V-EXP_S-frwi.csv
"""
