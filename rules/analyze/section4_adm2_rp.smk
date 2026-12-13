"""
Section 4 (revision) - sensitivity to the design protection standard.

Same chain as section4_adm2.smk (FLOPROS baseline), but districts are raised to RP50 or RP200
instead of RP100. Reuses the existing rules for the protection raster, the per-unit costs and the
protected-risk rasters (they already take any {RP}); only the table and combine steps are new,
because those two hard-code rp100. Scripts are unchanged: section4_adm2_table.py and
section4_adm2_combine.py.

New rules only. Add to the Snakefile, after section4_adm2.smk:
    include: "rules/analyze/section4_adm2_rp.smk"

Targets:
    snakemake -c1 section4_rp_test            # RWA, JRC, frwi, RP50 and RP200
    snakemake -c4 -k --rerun-incomplete section4_rp   # all countries, JRC and GIRI, frwi, RP50 and RP200

Files to copy back (8 files, each with a _checks twin):
    data/results/section4_adm2/section4_adm2_ADM2_{jrc,giri}-flood_S-frwi_rp{50,200}.csv
    data/results/section4_adm2/section4_adm2_ADM2_{jrc,giri}-flood_S-frwi_rp{50,200}_checks.csv

Column names are the same as the RP100 tables: the "_fp" columns are now protection to the RP in
the file name, and the fp_* cost columns come from the matching
{ISO3}_adaptation-cost_fp_rp{RP}_all-{ADMIN_SLUG}.gpkg.
Countries without an ADM2 layer fall back to ADM1, as in section4_adm2.smk (s4_level is defined there).
"""


def s4_country_files_rp(wildcards, kind):
    out = []
    for iso in config["iso_codes"]:
        level = s4_level(iso, wildcards.ADMIN_SLUG)
        if kind in ("units", "checks"):
            out.append(
                f"data/results/section4_adm2/countries/{iso}/"
                f"{iso}_{level}_{kind}_{wildcards.MODEL}-flood_S-{wildcards.SOCIAL}_rp{wildcards.RP}.csv"
            )
        elif kind == "fp":
            out.append(
                f"data/results/adaptation/costs/countries/{iso}/"
                f"{iso}_adaptation-cost_fp_rp{wildcards.RP}_all-{level}.gpkg"
            )
    return out


rule section4_adm2_table_rp:
    """Per-unit table as in section4_adm2_table, with protection to RP{RP} in the fp scenario."""
    input:
        admin_areas="data/inputs/boundaries/{ISO3}/geobounds_{ISO3}.gpkg",
        social_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_{SOCIAL}.tif",
        pop_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_ghs-pop_2020.tif",
        mask_file="data/inputs/analysis/countries/{ISO3}/{ISO3}_surface_water.tif",
        res_capstock="data/inputs/analysis/countries/{ISO3}/{ISO3}_res_capstock.tif",
        nres_capstock="data/inputs/analysis/countries/{ISO3}/{ISO3}_nres_capstock.tif",
        infr_capstock="data/inputs/analysis/countries/{ISO3}/{ISO3}_inf_capstock.tif",
        base_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_protected_AAR_V-JRC.tif",
        base_nres="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_protected_AAR_V-NRES.tif",
        base_infr="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_protected_AAR_V-INFR.tif",
        fp_res="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-JRC_fp_rp{RP}_all-{ADMIN_SLUG}.tif",
        fp_nres="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-NRES_fp_rp{RP}_all-{ADMIN_SLUG}.tif",
        fp_infr="data/results/flood_risk/countries/{ISO3}/{ISO3}_{MODEL}-flood-risk_adapted_AAR_V-INFR_fp_rp{RP}_all-{ADMIN_SLUG}.tif",
    output:
        units="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_units_{MODEL}-flood_S-{SOCIAL}_rp{RP}.csv",
        checks="data/results/section4_adm2/countries/{ISO3}/{ISO3}_{ADMIN_SLUG}_checks_{MODEL}-flood_S-{SOCIAL}_rp{RP}.csv",
    wildcard_constraints:
        ISO3="[A-Z][A-Z][A-Z]",
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
        RP="50|200",
    script:
        "./section4_adm2_table.py"


rule section4_adm2_combine_rp:
    """One wide table for all countries, costs at RP{RP} joined on shapeID."""
    input:
        units=lambda wc: s4_country_files_rp(wc, "units"),
        checks=lambda wc: s4_country_files_rp(wc, "checks"),
        fp_costs=lambda wc: s4_country_files_rp(wc, "fp"),
    params:
        iso_codes=lambda wc: config["iso_codes"],
    output:
        units="data/results/section4_adm2/section4_adm2_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_rp{RP}.csv",
        checks="data/results/section4_adm2/section4_adm2_{ADMIN_SLUG}_{MODEL}-flood_S-{SOCIAL}_rp{RP}_checks.csv",
    wildcard_constraints:
        MODEL="giri|jrc",
        SOCIAL="rwi|frwi",
        ADMIN_SLUG="ADM1|ADM2",
        RP="50|200",
    script:
        "./section4_adm2_combine.py"


rule section4_rp:
    input:
        expand("data/results/section4_adm2/section4_adm2_ADM2_{MODEL}-flood_S-frwi_rp{RP}.csv",
               MODEL=["jrc", "giri"], RP=["50", "200"]),


rule section4_rp_test:
    input:
        expand("data/results/section4_adm2/countries/RWA/RWA_ADM2_units_jrc-flood_S-frwi_rp{RP}.csv", RP=["50", "200"]),
