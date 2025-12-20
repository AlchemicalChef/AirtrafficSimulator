"""Airport-specific instrument flight procedures.

Each module contains SID, STAR, and Approach factory functions for a specific airport.
"""

from atcsim.navigation.procedures.airports.jfk import (
    create_jfk_sids,
    create_jfk_stars,
    create_jfk_approaches,
)
from atcsim.navigation.procedures.airports.ewr import (
    create_ewr_sids,
    create_ewr_stars,
    create_ewr_approaches,
)
from atcsim.navigation.procedures.airports.lga import (
    create_lga_sids,
    create_lga_stars,
    create_lga_approaches,
)
from atcsim.navigation.procedures.airports.teb import (
    create_teb_sids,
    create_teb_stars,
    create_teb_approaches,
)
from atcsim.navigation.procedures.airports.hpn import (
    create_hpn_sids,
    create_hpn_stars,
    create_hpn_approaches,
)
from atcsim.navigation.procedures.airports.frg import (
    create_frg_sids,
    create_frg_stars,
    create_frg_approaches,
)
from atcsim.navigation.procedures.airports.cdw import (
    create_cdw_sids,
    create_cdw_stars,
    create_cdw_approaches,
)
from atcsim.navigation.procedures.airports.phl import (
    create_phl_sids,
    create_phl_stars,
    create_phl_approaches,
)
from atcsim.navigation.procedures.airports.cle import (
    create_cle_sids,
    create_cle_stars,
    create_cle_approaches,
)
from atcsim.navigation.procedures.airports.dtw import (
    create_dtw_sids,
    create_dtw_stars,
    create_dtw_approaches,
)
from atcsim.navigation.procedures.airports.pit import (
    create_pit_sids,
    create_pit_stars,
    create_pit_approaches,
)
from atcsim.navigation.procedures.airports.ind import (
    create_ind_sids,
    create_ind_stars,
    create_ind_approaches,
)
from atcsim.navigation.procedures.airports.cmh import (
    create_cmh_sids,
    create_cmh_stars,
    create_cmh_approaches,
)
from atcsim.navigation.procedures.airports.buf import (
    create_buf_sids,
    create_buf_stars,
    create_buf_approaches,
)

__all__ = [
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
