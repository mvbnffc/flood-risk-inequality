"""
Section 4 (revision) - people at risk and protected per district by NATIONAL wealth percentile
(100 bins), for a continuous-rank concentration index and finer distributional summaries
(poorest 10 %, bottom 40 %, deciles).

New rules only; uses the rasters section4_adm2.smk and section4_adm2_from_none.smk already make
(nothing upstream is re-run if those outputs exist). Add to the Snakefile, after both:
    include: "rules/analyze/section4_adm2_pct.smk"

Targets:
    snakemake -c1 section4_pct_test                     # RWA, JRC, frwi
    snakemake -c4 -k --rerun-incomplete section4_pct    # all countries, JRC and GIRI, frwi, both baselines

Files to copy back (4 files, each with a _checks twin):
    data/results/section4_adm2/section4_pct_ADM2_{jrc,giri}-flood_S-frwi.csv
    data/results/section4_adm2/section4_pct_ADM2_{jrc,giri}-flood_S-frwi_from-none.csv

Columns: ISO3, shapeID, pct (1 = poorest), pop, risk_base, risk_fp, avoided.
"""


def s4_pct_files(wildcards, kind, suffix=""):
    out = []
    for iso in config["iso_codes"]:
        level = s4_level(iso, wildcards.ADMIN_SLUG)
        out.append(
            f"data/results/section4_adm2/countries/{iso}/"
            f"{iso}_{level}_{kind}_{wildcards.MODEL}-flood_S-{wildcards.SOCIAL}{suffix}.csv"
        )
    return out


rule section4_adm2_pct_table:
    input:
        admin_areas="data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_{SOCIAL}.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        base_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_protected_AAR_V-JRC.tif",
        fp_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-JRC_fp_rp100_all-{ADMIN_SLUG}.tif",
    output:
        pct="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pct_{MODEL}-flood_S-{SOCIAL}.csv",
        checks="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pctchecks_{MODEL}-flood_S-{SOCIAL}.csv",
    wildcard_constraints:
        ISO3="[A-Z][A-Z][A-Z]",
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_table.py"


rule section4_adm2_pct_table_from_none:
    input:
        admin_areas="data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_{SOCIAL}.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        base_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_from-none_AAR_V-JRC.tif",
        fp_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-JRC_fp_rp100_all-{ADMIN_SLUG}_from-none.tif",
    output:
        pct="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pct_{MODEL}-flood_S-{SOCIAL}_from-none.csv",
        checks="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_pctchecks_{MODEL}-flood_S-{SOCIAL}_from-none.csv",
    wildcard_constraints:
        ISO3="[A-Z][A-Z][A-Z]",
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_table.py"


rule section4_adm2_pct_combine:
    input:
        pct=lambda wc: s4_pct_files(wc, "pct"),
        checks=lambda wc: s4_pct_files(wc, "pctchecks"),
    params:
        iso_codes=lambda wc: config["iso_codes"],
    output:
        pct="data/results/section4_adm2/section4_pct_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}.csv",
        checks="data/results/section4_adm2/section4_pct_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_checks.csv",
    wildcard_constraints:
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_combine.py"


rule section4_adm2_pct_combine_from_none:
    input:
        pct=lambda wc: s4_pct_files(wc, "pct", "_from-none"),
        checks=lambda wc: s4_pct_files(wc, "pctchecks", "_from-none"),
    params:
        iso_codes=lambda wc: config["iso_codes"],
    output:
        pct="data/results/section4_adm2/section4_pct_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_from-none.csv",
        checks="data/results/section4_adm2/section4_pct_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_from-none_checks.csv",
    wildcard_constraints:
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
    script:
        "./section4_adm2_pct_combine.py"


rule section4_pct:
    input:
        expand("data/results/section4_adm2/section4_pct_ADM2_{MODEL}-flood_S-frwi{SUF}.csv",
               MODEL=["jrc", "giri"], SUF=["", "_from-none"]),


rule section4_pct_test:
    input:
        "data/results/section4_adm2/countries/RWA/RWA_ADM2_pct_jrc-flood_S-frwi.csv",
