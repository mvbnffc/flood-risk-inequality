"""
Snakemake file for flood-wealth
"""

import os.path

import numpy as np
import requests
import geopandas as gpd


configfile: "config/config.yaml"

##### load rules #####
include: "rules/download/admin_boundaries.smk"
include: "rules/download/jrc_flood.smk"
include: "rules/download/giri_flood.smk"
include: "rules/download/wri_flood.smk"
include: "rules/download/relative_wealth_index.smk"
include: "rules/download/ghs_pop.smk"
include: "rules/download/gfd.smk"
include: "rules/download/perm_water.smk"
include: "rules/download/flopros.smk"
include: "rules/download/gdp.smk"
include: "rules/download/river_network.smk"
include: "rules/download/urbanisation.smk"
include: "rules/download/ghs_built.smk"
include: "rules/download/giri-bem.smk"
include: "rules/download/openstreetmap.smk"
include: "rules/download/coastal.smk"
include: "rules/download/million_neighborhoods.smk"

include: "rules/prepare/ghs_pop.smk"
include: "rules/prepare/jrc_flood.smk"
include: "rules/prepare/giri_flood.smk"
include: "rules/prepare/wri_flood.smk"
include: "rules/prepare/relative_wealth_index.smk"
include: "rules/prepare/gfd.smk"
include: "rules/prepare/perm_water.smk"
include: "rules/prepare/flopros.smk"
include: "rules/prepare/gdp.smk"
include: "rules/prepare/urbanisation.smk"
include: "rules/prepare/prepare_river_network.smk"
include: "rules/prepare/prepare_adaptation_measures.smk"
include: "rules/prepare/ghs_built.smk"
include: "rules/prepare/infrastructure.smk"
include: "rules/prepare/built_capital.smk"
include: "rules/prepare/coastal.smk"
include: "rules/prepare/flopros_fix.smk"
include: "rules/prepare/flopros_switch.smk"

include: "rules/analyze/flood_risk.smk"
include: "rules/analyze/social_flood_analysis.smk"
include: "rules/analyze/adaptation_costs.smk"
include: "rules/analyze/paper_bulk_analysis.smk"
include: "rules/analyze/section4_adm2.smk"
include: "rules/analyze/section4_adm2_from_none.smk"
include: "rules/analyze/section4_adm2_rp.smk"
include: "rules/analyze/section4_adm2_pct.smk"
include: "rules/analyze/rerun_observed.smk"
include: "rules/analyze/block_complexity.smk"
include: "rules/analyze/model_agreement.smk"
include: "rules/analyze/section4_adm2_aae.smk"