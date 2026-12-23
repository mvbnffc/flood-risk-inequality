"""
Section 4 (revision) - people exposed and protected per district, using average annual EXPOSURE
(AAE) instead of average annual relative risk (AAR), by NATIONAL wealth percentile.

For the distributional check only. AAE uses the V-EXP curve (any flooding = 1), so
    risk_base, risk_fp = sum(pop * expected flooded years per year) = people exposed per year
rather than people weighted by the residential damage curve (V-JRC). Economic losses and costs
are unchanged and still come from the existing section4_adm2_ADM2_*.csv tables.

No new scripts: the V-EXP rasters come from existing rules (relative_flood_risk and the
*_average_annual_risk_* rules accept VULN_CURVE=EXP), and the tables from
section4_adm2_pct_table.py / section4_adm2_pct_combine.py.

New rules only. Add to the Snakefile, after section4_adm2_pct.smk (it uses s4_pct_files from there):
    include: "rules/analyze/section4_adm2_aae.smk"

Targets:
    section4_aae_test    # RWA, JRC, frwi, no-protection baseline
    section4_aae         # all countries: main run plus the three rows of the sensitivity table that need new rasters

Files to copy back (4 files, each with a _checks twin), from data/results/section4_adm2/:
    section4_pctaae_ADM2_jrc-flood_S-frwi_from-none.csv     main run
    section4_pctaae_ADM2_giri-flood_S-frwi_from-none.csv    GIRI
    section4_pctaae_ADM2_jrc-flood_S-rwi_from-none.csv      original RWI
    section4_pctaae_ADM2_jrc-flood_S-frwi.csv               FLOPROS baseline

Columns: ISO3, shapeID, pct (1 = poorest), pop, risk_base, risk_fp, avoided (all people per year
except pop). Quintile k = the sum of percentiles 20(k-1)+1 to 20k.
"""


rule section4_adm2_pctaae_table:
    """FLOPROS baseline."""
    input:
        admin_areas="data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_{SOCIAL}.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        base_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_protected_AAR_V-EXP.tif",
        fp_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-EXP_fp_rp100_all-{ADMIN_SLUG}.tif",
    output:
        pct="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pctaae_{MODEL}-flood_S-{SOCIAL}.csv",
        checks="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pctaaechecks_{MODEL}-flood_S-{SOCIAL}.csv",
    wildcard_constraints:
        ISO3="[A-Z][A-Z][A-Z]",
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_table.py"


rule section4_adm2_pctaae_table_from_none:
    """No-protection baseline."""
    input:
        admin_areas="data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_{SOCIAL}.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        base_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_from-none_AAR_V-EXP.tif",
        fp_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-EXP_fp_rp100_all-{ADMIN_SLUG}_from-none.tif",
    output:
        pct="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pctaae_{MODEL}-flood_S-{SOCIAL}_from-none.csv",
        checks="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pctaaechecks_{MODEL}-flood_S-{SOCIAL}_from-none.csv",
    wildcard_constraints:
        ISO3="[A-Z][A-Z][A-Z]",
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_table.py"


rule section4_adm2_pctaae_combine:
    input:
        pct=lambda wc: s4_pct_files(wc, "pctaae"),
        checks=lambda wc: s4_pct_files(wc, "pctaaechecks"),
    params:
        iso_codes=lambda wc: config["iso_codes"],
    output:
        pct="data/results/section4_adm2/section4_pctaae_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}.csv",
        checks="data/results/section4_adm2/section4_pctaae_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_checks.csv",
    wildcard_constraints:
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_combine.py"


rule section4_adm2_pctaae_combine_from_none:
    input:
        pct=lambda wc: s4_pct_files(wc, "pctaae", "_from-none"),
        checks=lambda wc: s4_pct_files(wc, "pctaaechecks", "_from-none"),
    params:
        iso_codes=lambda wc: config["iso_codes"],
    output:
        pct="data/results/section4_adm2/section4_pctaae_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_from-none.csv",
        checks="data/results/section4_adm2/section4_pctaae_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_from-none_checks.csv",
    wildcard_constraints:
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_combine.py"


rule section4_aae:
    input:
        "data/results/section4_adm2/section4_pctaae_ADM2_jrc-flood_S-frwi_from-none.csv",
        "data/results/section4_adm2/section4_pctaae_ADM2_giri-flood_S-frwi_from-none.csv",
        "data/results/section4_adm2/section4_pctaae_ADM2_jrc-flood_S-rwi_from-none.csv",
        "data/results/section4_adm2/section4_pctaae_ADM2_jrc-flood_S-frwi.csv",


rule section4_aae_test:
    input:
        "data/results/section4_adm2/countries/RWA/RWA_ADM2_pctaae_jrc-flood_S-frwi_from-none.csv",
