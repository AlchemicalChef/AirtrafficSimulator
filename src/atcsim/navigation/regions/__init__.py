"""
Regional navigation data packages.

Each region contains fixes, navaids, and coordination fixes
for its TRACON and surrounding airspace.
"""

from atcsim.navigation.regions.cle import (
    CLE_FIXES,
    CLE_NAVAIDS,
    CLE_COORDINATION_FIXES,
    create_cle_fixes,
    create_cle_navaids,
    create_cle_coordination_fixes,
)
from atcsim.navigation.regions.dtw import (
    DTW_FIXES,
    DTW_NAVAIDS,
    DTW_COORDINATION_FIXES,
    create_dtw_fixes,
    create_dtw_navaids,
    create_dtw_coordination_fixes,
)
from atcsim.navigation.regions.pit import (
    PIT_FIXES,
    PIT_NAVAIDS,
    PIT_COORDINATION_FIXES,
    create_pit_fixes,
    create_pit_navaids,
    create_pit_coordination_fixes,
)
from atcsim.navigation.regions.ind import (
    IND_FIXES,
    IND_NAVAIDS,
    IND_COORDINATION_FIXES,
    create_ind_fixes,
    create_ind_navaids,
    create_ind_coordination_fixes,
)
from atcsim.navigation.regions.cmh import (
    CMH_FIXES,
    CMH_NAVAIDS,
    CMH_COORDINATION_FIXES,
    create_cmh_fixes,
    create_cmh_navaids,
    create_cmh_coordination_fixes,
)
from atcsim.navigation.regions.buf import (
    BUF_FIXES,
    BUF_NAVAIDS,
    BUF_COORDINATION_FIXES,
    create_buf_fixes,
    create_buf_navaids,
    create_buf_coordination_fixes,
)

__all__ = [
    # Cleveland
    "CLE_FIXES",
    "CLE_NAVAIDS",
    "CLE_COORDINATION_FIXES",
    "create_cle_fixes",
    "create_cle_navaids",
    "create_cle_coordination_fixes",
    # Detroit
    "DTW_FIXES",
    "DTW_NAVAIDS",
    "DTW_COORDINATION_FIXES",
    "create_dtw_fixes",
    "create_dtw_navaids",
    "create_dtw_coordination_fixes",
    # Pittsburgh
    "PIT_FIXES",
    "PIT_NAVAIDS",
    "PIT_COORDINATION_FIXES",
    "create_pit_fixes",
    "create_pit_navaids",
    "create_pit_coordination_fixes",
    # Indianapolis
    "IND_FIXES",
    "IND_NAVAIDS",
    "IND_COORDINATION_FIXES",
    "create_ind_fixes",
    "create_ind_navaids",
    "create_ind_coordination_fixes",
    # Columbus
    "CMH_FIXES",
    "CMH_NAVAIDS",
    "CMH_COORDINATION_FIXES",
    "create_cmh_fixes",
    "create_cmh_navaids",
    "create_cmh_coordination_fixes",
    # Buffalo
    "BUF_FIXES",
    "BUF_NAVAIDS",
    "BUF_COORDINATION_FIXES",
    "create_buf_fixes",
    "create_buf_navaids",
    "create_buf_coordination_fixes",
]
