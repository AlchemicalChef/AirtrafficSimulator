"""
Conflict handling for controller agent.

Handles safety alerts and conflict resolution
with geometric conflict detection integration.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional, TYPE_CHECKING

from atcsim.core.probabilistic import ProbabilisticSampler
from atcsim.agents.human_factors import (
    ExperienceLevel,
    FatigueLevel,
    WorkloadState,
    ControllerResponseTime,
    sample_response_time,
)
from atcsim.entities.clearance import Clearance, ClearanceType

if TYPE_CHECKING:
    from atcsim.atc.safety_alerts import SafetyAlert


logger = logging.getLogger(__name__)


class ConflictHandler:
    """
    Handles conflict alert processing and resolution.

    Uses geometric CD data (CPA, tau) when available to:
    - Select maneuver type based on CPA geometry
    - Determine urgency based on tau/RA status
    """

    def __init__(
        self,
        position_id: str,
        sampler: ProbabilisticSampler,
        experience: ExperienceLevel = ExperienceLevel.STANDARD,
        fatigue: FatigueLevel = FatigueLevel.NORMAL,
        on_conflict_alert: Optional[Callable[[str, str], None]] = None,
    ):
        """
        Initialize the conflict handler.

        Args:
            position_id: Controller position identifier
            sampler: Probabilistic sampler for decisions
            experience: Controller experience level
            fatigue: Current fatigue level
            on_conflict_alert: Callback when conflict alert occurs
        """
        self.position_id = position_id
        self.sampler = sampler
        self.experience = experience
        self.fatigue = fatigue
        self.workload = WorkloadState.OPTIMAL
        self.on_conflict_alert = on_conflict_alert

    def handle_alert(
        self,
        alert: "SafetyAlert",
    ) -> Optional[Clearance]:
        """
        Handle a safety/conflict alert.

        Uses geometric CD data (CPA, tau) when available.

        Args:
            alert: The safety alert to handle

        Returns:
            Resolution clearance if issued, None if still assessing
        """
        # Determine urgency and maneuver type from geometric CD if available
        conflict_result = getattr(alert, "conflict_result", None)
        urgency = "NORMAL"
        resolution_type = "TURN"  # Default

        if conflict_result:
            # Use tau for urgency assessment
            tau_ra_triggered = getattr(alert, "tau_ra_triggered", False)
            if tau_ra_triggered:
                urgency = "IMMEDIATE"
            elif conflict_result.cpa.time_to_cpa_sec < 60:
                urgency = "EXPEDITE"

            # Use CPA geometry to select maneuver type
            # If horizontal miss is more critical than vertical, use altitude change
            # Normalize vertical to nm (1nm ≈ 6076ft)
            horiz_miss = conflict_result.cpa.horizontal_miss_nm
            vert_miss_nm = conflict_result.cpa.vertical_miss_ft / 6076.0

            if horiz_miss < vert_miss_nm:
                # Horizontal more critical - use altitude to gain vertical separation
                resolution_type = "ALTITUDE"
            else:
                # Vertical OK - use turn to gain lateral separation
                resolution_type = "TURN"
        else:
            # Fallback to original logic
            if alert.horizontal_distance_nm and alert.horizontal_distance_nm < 3.0:
                resolution_type = "TURN"
            else:
                resolution_type = "ALTITUDE"

        # Adjust response time for urgency
        if urgency == "IMMEDIATE":
            base_time = ControllerResponseTime.CONFLICT_RESPONSE_MEAN.value * 0.5
        elif urgency == "EXPEDITE":
            base_time = ControllerResponseTime.CONFLICT_RESPONSE_MEAN.value * 0.75
        else:
            base_time = ControllerResponseTime.CONFLICT_RESPONSE_MEAN.value
        response_time = sample_response_time(
            base_time, self.sampler, self.experience, self.fatigue, self.workload
        )

        # Log the response
        logger.info(
            f"{self.position_id}: Handling {alert.alert_type.name} for "
            f"{alert.callsign} ({resolution_type}, {urgency}, response: {response_time:.1f}s)"
        )

        if self.on_conflict_alert:
            self.on_conflict_alert(
                alert.callsign,
                alert.conflict_callsign or ""
            )

        # Generate resolution clearance based on geometry-informed decision
        if resolution_type == "TURN":
            clearance = Clearance(
                clearance_type=ClearanceType.TURN,
                aircraft_callsign=alert.callsign,
                heading=(alert.position.track_degrees + 30) % 360
                if alert.position else 0,
                issued_by=self.position_id,
            )
        else:  # ALTITUDE
            clearance = Clearance(
                clearance_type=ClearanceType.CLIMB_MAINTAIN,
                aircraft_callsign=alert.callsign,
                altitude=(alert.position.altitude_ft + 1000)
                if alert.position else 10000,
                issued_by=self.position_id,
            )

        return clearance
