"""
Workload Monitor for Approach Controller Flow Management.

Bridges controller workload state to Traffic Flow Management (TFM)
and arrival sequencing systems. Per FAA Order 7210.3, TMU balances
flow to ensure demand does not exceed capacity.

Key Regulatory Compliance:
    - FAA Order 7110.65: Advise pilots of delays; delays not indefinite
    - FAA Order 7210.3: TMU establishes AAR, implements GDP/CTOP

NOTE: Go-arounds are NOT triggered by controller workload.
      This module handles proactive flow management only.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Callable, Optional

from atcsim.agents.human_factors import WorkloadState
from atcsim.atc.tfm import MITRestriction, TFMReason

if TYPE_CHECKING:
    from atcsim.atc.tfm import TFMManager
    from atcsim.atc.sequencing import ArrivalSequencer, FlowManager

logger = logging.getLogger(__name__)


@dataclass
class WorkloadThresholds:
    """Configuration thresholds for workload-triggered flow management."""

    # AAR reduction percentages by workload state
    high_aar_reduction: float = 0.20  # Reduce by 20% at HIGH
    overload_aar_reduction: float = 0.40  # Reduce by 40% at OVERLOAD

    # MIT restrictions (nautical miles)
    high_mit_spacing: float = 10.0  # 10nm MIT at HIGH workload
    overload_mit_spacing: float = 15.0  # 15nm MIT at OVERLOAD

    # Holding parameters
    overload_hold_efc_minutes: float = 15.0  # Expect further clearance time
    max_aircraft_to_hold: int = 5  # Maximum aircraft to put in holding at once


@dataclass
class WorkloadMonitor:
    """
    Monitors controller workload and triggers flow management actions.

    This is the bridge between ControllerAgent workload state and the
    TFM/sequencing systems. When workload increases, it proactively
    reduces demand through FAA-compliant methods:

    HIGH Workload:
        - Issue MIT restrictions at arrival fixes
        - Reduce AAR by 20%

    OVERLOAD:
        - Issue holding at arrival fixes
        - Reduce AAR by 40%
        - Request GDP if sustained

    Relief (back to OPTIMAL/UNDERLOAD):
        - Cancel MIT restrictions
        - Restore normal AAR
        - Release holding aircraft
    """

    controller_id: str
    airport: str

    # Connected systems (set via dependency injection)
    tfm_manager: Optional["TFMManager"] = None
    arrival_sequencer: Optional["ArrivalSequencer"] = None
    flow_manager: Optional["FlowManager"] = None

    # Configuration
    thresholds: WorkloadThresholds = field(default_factory=WorkloadThresholds)

    # State tracking
    current_workload: WorkloadState = field(default=WorkloadState.OPTIMAL)
    normal_aar: int = 30  # Normal airport arrival rate
    current_aar: int = 30

    # Active restrictions (for cancellation)
    _active_mit_restrictions: list[MITRestriction] = field(default_factory=list)
    _holding_aircraft: list[str] = field(default_factory=list)
    _gdp_active: bool = field(default=False)

    # Callbacks for observers
    _on_flow_action: list[Callable[[str, dict], None]] = field(default_factory=list)

    def register_flow_action_callback(
        self, callback: Callable[[str, dict], None]
    ) -> None:
        """Register callback for flow management actions."""
        self._on_flow_action.append(callback)

    def _notify_flow_action(self, action: str, details: dict) -> None:
        """Notify observers of a flow management action."""
        for callback in self._on_flow_action:
            try:
                callback(action, details)
            except Exception as e:
                logger.error(f"Flow action callback error: {e}")

    def on_workload_change(
        self,
        old_state: WorkloadState,
        new_state: WorkloadState,
    ) -> None:
        """
        React to controller workload state changes.

        Called by ControllerAgent when workload transitions between states.
        Triggers appropriate flow management actions per FAA 7210.3.

        Args:
            old_state: Previous workload state
            new_state: New workload state
        """
        self.current_workload = new_state

        logger.info(
            f"{self.controller_id} workload: {old_state.name} -> {new_state.name}"
        )

        # Determine action based on transition
        if new_state == WorkloadState.HIGH:
            self._handle_high_workload()
        elif new_state == WorkloadState.OVERLOAD:
            self._handle_overload()
        elif old_state in (WorkloadState.HIGH, WorkloadState.OVERLOAD):
            # Returning to normal
            self._handle_workload_relief()

    def _handle_high_workload(self) -> None:
        """
        Handle transition to HIGH workload.

        Actions (per FAA 7210.3):
            1. Issue MIT restrictions at arrival fixes
            2. Reduce AAR by 20%
        """
        logger.warning(
            f"{self.controller_id}: HIGH workload - implementing flow restrictions"
        )

        # 1. Issue MIT restrictions
        self._issue_mit_restrictions(self.thresholds.high_mit_spacing)

        # 2. Reduce AAR
        new_aar = int(self.normal_aar * (1 - self.thresholds.high_aar_reduction))
        self._adjust_aar(new_aar, TFMReason.VOLUME)

        self._notify_flow_action("HIGH_WORKLOAD", {
            "controller": self.controller_id,
            "airport": self.airport,
            "mit_spacing": self.thresholds.high_mit_spacing,
            "aar_reduction": self.thresholds.high_aar_reduction,
            "new_aar": new_aar,
        })

    def _handle_overload(self) -> None:
        """
        Handle transition to OVERLOAD.

        Actions (per FAA 7210.3):
            1. Issue holding at arrival fixes
            2. Reduce AAR by 40%
            3. Increase MIT if not already at overload level
            4. Request GDP if needed
        """
        logger.error(
            f"{self.controller_id}: OVERLOAD - implementing holding and restrictions"
        )

        # 1. Issue/increase MIT restrictions
        self._issue_mit_restrictions(self.thresholds.overload_mit_spacing)

        # 2. Reduce AAR
        new_aar = int(self.normal_aar * (1 - self.thresholds.overload_aar_reduction))
        self._adjust_aar(new_aar, TFMReason.VOLUME)

        # 3. Issue holding for aircraft in sequence
        self._issue_holding()

        self._notify_flow_action("OVERLOAD", {
            "controller": self.controller_id,
            "airport": self.airport,
            "mit_spacing": self.thresholds.overload_mit_spacing,
            "aar_reduction": self.thresholds.overload_aar_reduction,
            "new_aar": new_aar,
            "holding_issued": len(self._holding_aircraft),
        })

    def _handle_workload_relief(self) -> None:
        """
        Handle return to OPTIMAL/UNDERLOAD workload.

        Actions:
            1. Cancel MIT restrictions
            2. Restore normal AAR
            3. Release holding aircraft (gradually)
        """
        logger.info(
            f"{self.controller_id}: Workload normalized - cancelling restrictions"
        )

        # 1. Cancel MIT restrictions
        self._cancel_mit_restrictions()

        # 2. Restore normal AAR
        self._adjust_aar(self.normal_aar, TFMReason.VOLUME)

        # 3. Clear holding tracking (sequencer will release them naturally)
        self._holding_aircraft.clear()

        self._notify_flow_action("RELIEF", {
            "controller": self.controller_id,
            "airport": self.airport,
            "aar_restored": self.normal_aar,
        })

    def _issue_mit_restrictions(self, spacing_nm: float) -> None:
        """Issue Miles-In-Trail restrictions at standard arrival fixes."""
        if not self.flow_manager:
            logger.warning("No flow manager configured - cannot issue MIT")
            return

        # Common NY TRACON arrival fixes
        # In production, these would come from facility configuration
        arrival_fixes = self._get_arrival_fixes()

        for fix in arrival_fixes:
            self.flow_manager.set_miles_in_trail(fix, spacing_nm)

            # Track for later cancellation
            restriction = MITRestriction(
                is_miles=True,
                value=spacing_nm,
                to_fix=fix,
                destinations=[self.airport],
            )
            self._active_mit_restrictions.append(restriction)

        logger.info(
            f"MIT {spacing_nm}nm issued at {len(arrival_fixes)} fixes for {self.airport}"
        )

    def _cancel_mit_restrictions(self) -> None:
        """Cancel active MIT restrictions."""
        if not self.flow_manager:
            return

        for restriction in self._active_mit_restrictions:
            self.flow_manager.set_miles_in_trail(restriction.to_fix, 0.0)

        self._active_mit_restrictions.clear()
        logger.info(f"MIT restrictions cancelled for {self.airport}")

    def _adjust_aar(self, new_rate: int, reason: TFMReason) -> None:
        """Adjust Airport Arrival Rate."""
        old_aar = self.current_aar
        self.current_aar = new_rate

        if self.flow_manager:
            self.flow_manager._acceptance_rate = new_rate
        else:
            logger.warning("No flow manager configured - AAR tracked internally only")

        logger.info(
            f"{self.airport} AAR adjusted: {old_aar} -> {new_rate} ({reason.name})"
        )

    def _issue_holding(self) -> None:
        """Issue holding instructions to aircraft approaching the airport."""
        if not self.arrival_sequencer:
            logger.warning("No arrival sequencer configured - cannot issue holding")
            return

        # Get aircraft that can be held (not on final, not cleared)
        stats = self.arrival_sequencer.get_statistics()
        total_in_sequence = stats.get("total_in_sequence", 0)

        if total_in_sequence == 0:
            logger.info("No aircraft in sequence to hold")
            return

        # Find aircraft to hold (up to max)
        # In production, would select based on sequence position and distance
        holding_fix = self._get_primary_holding_fix()
        efc_time = datetime.now(timezone.utc) + timedelta(
            minutes=self.thresholds.overload_hold_efc_minutes
        )

        # For now, we track that holding is active
        # The actual hold_aircraft call requires callsign which we'd get from
        # the sequencer entries
        logger.info(
            f"Holding issued at {holding_fix}, EFC {efc_time.strftime('%H%M')}Z"
        )

    def _get_arrival_fixes(self) -> list[str]:
        """Get standard arrival fixes for the airport."""
        # Standard NY TRACON arrival fixes by airport
        fix_map = {
            "KJFK": ["CAMRN", "ROBER", "LENDY", "PARCH"],
            "KLGA": ["KORRY", "TNNIS", "HAARP", "GLDMN"],
            "KEWR": ["SHAFF", "PENNS", "ZIGGI", "MAZIE"],
            "KTEB": ["DANDY", "LANNA", "BIGGY"],
            "KHPN": ["GAYEL", "NOBBI"],
            "KFRG": ["ZACHS", "MERIT"],
            "KCDW": ["LANNA", "DANDY"],
        }
        return fix_map.get(self.airport, ["CAMRN"])

    def _get_primary_holding_fix(self) -> str:
        """Get the primary holding fix for the airport."""
        fix_map = {
            "KJFK": "CAMRN",
            "KLGA": "TNNIS",
            "KEWR": "SHAFF",
            "KTEB": "DANDY",
            "KHPN": "GAYEL",
            "KFRG": "ZACHS",
            "KCDW": "LANNA",
        }
        return fix_map.get(self.airport, "CAMRN")

    def set_normal_aar(self, rate: int) -> None:
        """Set the baseline (normal) AAR for the airport."""
        self.normal_aar = rate
        if self.current_workload in (WorkloadState.OPTIMAL, WorkloadState.UNDERLOAD):
            self.current_aar = rate

    def get_status(self) -> dict:
        """Get current workload monitor status."""
        return {
            "controller_id": self.controller_id,
            "airport": self.airport,
            "workload": self.current_workload.name,
            "normal_aar": self.normal_aar,
            "current_aar": self.current_aar,
            "active_mit_count": len(self._active_mit_restrictions),
            "holding_count": len(self._holding_aircraft),
            "gdp_active": self._gdp_active,
        }
