"""
Section 2 SI: who is exposed where flood models agree and where they disagree.

For each pair of alternative hazard models (river: JRC vs GIRI; coastal: Deltares vs LISCoAsT),
every populated grid cell is put in one zone: flooded in both models, in the first only, or in the
second only (exact grid cells, 1-in-100, V-EXP). For each zone we report the people in it, their CI by
national frwi rank, their split by national wealth fifth and by settlement type.
"""

rule model_agreement_metrics:
    """
    Model agreement zones for one country (river and coastal pairs).
    """
    input:
        admin_areas="data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_frwi.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        urban_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-mod_fixed.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        river_a="data/results/flood_risk/countries/{ISO3}/{ISO3}_jrc-flood-risk_RP100_V-EXP.tif",
        river_b="data/results/flood_risk/countries/{ISO3}/{ISO3}_giri-flood-risk_RP100_V-EXP.tif",
        coast_a="data/results/flood_risk/countries/{ISO3}/{ISO3}_deltares-coastal-flood-risk_RP100_V-EXP.tif",
        coast_b="data/results/flood_risk/countries/{ISO3}/{ISO3}_liscoast-coastal-flood-risk_RP100_V-EXP.tif",
    output:
        csv="data/results/social_flood/countries/{ISO3}/model_agreement/{ISO3}_model_agreement_RP100_V-EXP_S-frwi.csv"
    params:
        pairs={"river": ("JRC", "GIRI"), "coastal": ("Deltares", "LISCoAsT")},
        return_period=100
    script:
        "./model_agreement_metrics.py"
"""
Test with
snakemake -c1 data/results/social_flood/countries/GHA/model_agreement/GHA_model_agreement_RP100_V-EXP_S-frwi.csv
"""


rule model_agreement_all_countries:
    """
    Run every country in config['iso_codes'] and stack the results into one table.
    """
    input:
        expand("data/results/social_flood/countries/{ISO3}/model_agreement/{ISO3}_model_agreement_RP100_V-EXP_S-frwi.csv",
               ISO3=config['iso_codes'])
    output:
        csv="data/results/social_flood/model_agreement_summary_RP100_V-EXP_S-frwi.csv"
    run:
        import pandas as pd
        pd.concat([pd.read_csv(f) for f in input], ignore_index=True).to_csv(output.csv, index=False)
        print(f"{len(input)} countries combined")
"""
Test with
snakemake -c8 data/results/social_flood/model_agreement_summary_RP100_V-EXP_S-frwi.csv
"""

