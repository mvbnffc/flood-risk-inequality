"""
Rerun every observed (GFD) result used in the revision after the GFD tile fix (Dec 2026).

Add to the Snakefile, after the other analyze includes:
    include: "rules/analyze/rerun_observed.smk"

Targets:
    rerun_observed_national   national CIs (all causes, each cause, population years, binary)
                              and the settlement decompositions
    rerun_observed_annual     national CI for each flood year 2000-2018 (population 2010).
                              National CIs for any period are the exposure-weighted mean of
                              these annual CIs, so the five-year periods need no new config.
"""

OBS_ISO = config["iso_codes"]
OBS = "data/results/social_flood/countries/{ISO3}/inequality_metrics/{ISO3}_ADM0_"
OBS_TYPES = ["combined", "rain", "snow", "dam", "storm"]
OBS_POP_YEARS = ["2000", "2005", "2015", "2020"]
OBS_FLOOD_YEARS = [str(y) for y in range(2000, 2019)]

rule rerun_observed_national:
    input:
        # All causes and each cause separately, population 2010
        expand(OBS + "metrics_gfd_all_{TYPE}-flood_S-frwi_P-2010.gpkg", ISO3=OBS_ISO, TYPE=OBS_TYPES),
        # Population-year sensitivity (all causes)
        expand(OBS + "metrics_gfd_all_combined-flood_S-frwi_P-{POP}.gpkg", ISO3=OBS_ISO, POP=OBS_POP_YEARS),
        # Ever flooded (binary layer, now A>0)
        expand(OBS + "metrics_gfd_binary_all_combined-flood_S-frwi_P-2010.gpkg", ISO3=OBS_ISO),
        # Settlement decompositions used in Section 1 and Section 3
        expand(OBS + "decomposed_metrics_gfd_all_combined-flood_S-frwi_P-2010.gpkg", ISO3=OBS_ISO),
        expand(OBS + "degurba_metrics_gfd_all_combined-flood_S-frwi_P-2010.gpkg", ISO3=OBS_ISO),
        expand(OBS + "urban-rural_metrics_gfd_all_combined-flood_S-frwi_P-2010.gpkg", ISO3=OBS_ISO),

rule rerun_observed_annual:
    input:
        expand(OBS + "metrics_gfd_{YEAR}_combined-flood_S-frwi_P-2010.gpkg", ISO3=OBS_ISO, YEAR=OBS_FLOOD_YEARS),
