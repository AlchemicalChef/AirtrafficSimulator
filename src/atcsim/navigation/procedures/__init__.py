"""Instrument flight procedures package.

This package provides SIDs, STARs, and Approach procedures following ARINC 424 conventions.

Re-exports all symbols for backward compatibility with the original procedure.py module.
"""

# Core classes and enums
from atcsim.navigation.procedures.core import (
    ProcedureType,
    ApproachType,
    ProcedureLeg,
    ProcedureTransition,
    Procedure,
    SID,
    STAR,
    Approach,
)

# Airport-specific factory functions
from atcsim.navigation.procedures.airports import (
    # JFK
    create_jfk_sids,
    create_jfk_stars,
    create_jfk_approaches,
    # EWR
    create_ewr_sids,
    create_ewr_stars,
    create_ewr_approaches,
    # LGA
    create_lga_sids,
    create_lga_stars,
    create_lga_approaches,
    # TEB
    create_teb_sids,
    create_teb_stars,
    create_teb_approaches,
    # HPN
    create_hpn_sids,
    create_hpn_stars,
    create_hpn_approaches,
    # FRG
    create_frg_sids,
    create_frg_stars,
    create_frg_approaches,
    # CDW
    create_cdw_sids,
    create_cdw_stars,
    create_cdw_approaches,
    # PHL
    create_phl_sids,
    create_phl_stars,
    create_phl_approaches,
    # CLE
    create_cle_sids,
    create_cle_stars,
    create_cle_approaches,
    # DTW
    create_dtw_sids,
    create_dtw_stars,
    create_dtw_approaches,
    # PIT
    create_pit_sids,
    create_pit_stars,
    create_pit_approaches,
    # IND
    create_ind_sids,
    create_ind_stars,
    create_ind_approaches,
    # CMH
    create_cmh_sids,
    create_cmh_stars,
    create_cmh_approaches,
    # BUF
    create_buf_sids,
    create_buf_stars,
    create_buf_approaches,
)

__all__ = [
    # Core classes
    "ProcedureType",
    "ApproachType",
    "ProcedureLeg",
    "ProcedureTransition",
    "Procedure",
    "SID",
    "STAR",
    "Approach",
    # JFK
    "create_jfk_sids",
    "create_jfk_stars",
    "create_jfk_approaches",
    # EWR
    "create_ewr_sids",
    "create_ewr_stars",
    "create_ewr_approaches",
    # LGA
    "create_lga_sids",
    "create_lga_stars",
    "create_lga_approaches",
    # TEB
    "create_teb_sids",
    "create_teb_stars",
    "create_teb_approaches",
    # HPN
    "create_hpn_sids",
    "create_hpn_stars",
    "create_hpn_approaches",
    # FRG
    "create_frg_sids",
    "create_frg_stars",
    "create_frg_approaches",
    # CDW
    "create_cdw_sids",
    "create_cdw_stars",
    "create_cdw_approaches",
    # PHL
    "create_phl_sids",
    "create_phl_stars",
    "create_phl_approaches",
    # CLE
    "create_cle_sids",
    "create_cle_stars",
    "create_cle_approaches",
    # DTW
    "create_dtw_sids",
    "create_dtw_stars",
    "create_dtw_approaches",
    # PIT
    "create_pit_sids",
    "create_pit_stars",
    "create_pit_approaches",
    # IND
    "create_ind_sids",
    "create_ind_stars",
    "create_ind_approaches",
    # CMH
    "create_cmh_sids",
    "create_cmh_stars",
    "create_cmh_approaches",
    # BUF
    "create_buf_sids",
    "create_buf_stars",
    "create_buf_approaches",
]
