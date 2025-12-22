"""
Anticipated separation clearances per FAA 7110.65 5-8-3.

Controllers may issue clearances in anticipation of separation
being achieved, improving efficiency while maintaining safety.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional


logger = logging.getLogger(__name__)


class AnticipatedSeparationType(Enum):
    """Type of anticipated separation clearance per FAA 7110.65 5-8-3."""

    CLIMB = auto()  # Anticipated climb clearance
    DESCEND = auto()  # Anticipated descent clearance
    TURN = auto()  # Anticipated turn clearance
    SPEED = auto()  # Anticipated speed change
    DIRECT = auto()  # Anticipated direct routing


@dataclass
class AnticipatedSeparationClearance:
    """
    Anticipated separation clearance per FAA 7110.65 5-8-3.

    Controllers may issue clearances in anticipation of separation
    being achieved, which improves efficiency while maintaining safety.
    """

    callsign: str
    clearance_type: AnticipatedSeparationType
    issued_time: datetime

    # Clearance details
    target_altitude: Optional[int] = None  # For climb/descend
    target_heading: Optional[float] = None  # For turns
    target_speed: Optional[int] = None  # For speed changes
    target_fix: Optional[str] = None  # For direct routing

    # Separation conditions
    separation_aircraft: Optional[str] = None  # Aircraft providing separation
    separation_method: str = "VERTICAL"  # "VERTICAL", "LATERAL", "DIVERGING"
    expected_separation_time_sec: float = 0.0  # When separation expected

    # Status tracking
    clearance_activated: bool = False
    activation_time: Optional[datetime] = None

    # Traffic advisory
    traffic_position: Optional[str] = None  # "10 o'clock, 15 miles"
    traffic_altitude: Optional[str] = None  # "descending through FL350"

    def get_phraseology(self) -> str:
        """Generate clearance phraseology per 7110.65."""
        parts = [self.callsign]

        if self.clearance_type == AnticipatedSeparationType.CLIMB:
            parts.append(f"climb and maintain {self.target_altitude}")
        elif self.clearance_type == AnticipatedSeparationType.DESCEND:
            parts.append(f"descend and maintain {self.target_altitude}")
        elif self.clearance_type == AnticipatedSeparationType.TURN:
            direction = "left" if self.target_heading < 180 else "right"
            parts.append(f"turn {direction} heading {self.target_heading:.0f}")
        elif self.clearance_type == AnticipatedSeparationType.SPEED:
            parts.append(f"maintain {self.target_speed} knots")
        elif self.clearance_type == AnticipatedSeparationType.DIRECT:
            parts.append(f"proceed direct {self.target_fix}")

        # Add traffic advisory if provided
        if self.traffic_position:
            traffic_info = f"traffic {self.traffic_position}"
            if self.traffic_altitude:
                traffic_info += f", {self.traffic_altitude}"
            parts.append(traffic_info)

        return ", ".join(parts)


@dataclass
class AnticipatedSeparationTracker:
    """
    Track anticipated separation clearances per FAA 7110.65 5-8-3.

    Monitors clearances issued in anticipation of separation and
    ensures separation is achieved as expected.
    """

    # Active anticipated clearances
    active_clearances: dict[str, AnticipatedSeparationClearance] = field(default_factory=dict)

    # Completed clearances (for statistics)
    completed_clearances: list[AnticipatedSeparationClearance] = field(default_factory=list)

    # Failed clearances (separation not achieved)
    failed_clearances: list[tuple[AnticipatedSeparationClearance, str]] = field(default_factory=list)

    def issue_anticipated_clearance(
        self,
        callsign: str,
        clearance_type: AnticipatedSeparationType,
        target_altitude: Optional[int] = None,
        target_heading: Optional[float] = None,
        target_speed: Optional[int] = None,
        target_fix: Optional[str] = None,
        separation_aircraft: Optional[str] = None,
        separation_method: str = "VERTICAL",
        expected_separation_sec: float = 60.0,
        traffic_position: Optional[str] = None,
        traffic_altitude: Optional[str] = None,
    ) -> AnticipatedSeparationClearance:
        """
        Issue anticipated separation clearance per 7110.65 5-8-3.

        Args:
            callsign: Aircraft callsign
            clearance_type: Type of clearance
            target_altitude: Target altitude for climb/descend
            target_heading: Target heading for turns
            target_speed: Target speed
            target_fix: Target fix for direct routing
            separation_aircraft: Aircraft providing separation
            separation_method: How separation will be achieved
            expected_separation_sec: When separation is expected
            traffic_position: Traffic position for advisory
            traffic_altitude: Traffic altitude for advisory

        Returns:
            AnticipatedSeparationClearance record
        """
        clearance = AnticipatedSeparationClearance(
            callsign=callsign,
            clearance_type=clearance_type,
            issued_time=datetime.now(timezone.utc),
            target_altitude=target_altitude,
            target_heading=target_heading,
            target_speed=target_speed,
            target_fix=target_fix,
            separation_aircraft=separation_aircraft,
            separation_method=separation_method,
            expected_separation_time_sec=expected_separation_sec,
            traffic_position=traffic_position,
            traffic_altitude=traffic_altitude,
        )

        self.active_clearances[callsign] = clearance

        logger.info(
            f"Anticipated separation clearance issued: {clearance.get_phraseology()}"
        )

        return clearance

    def confirm_separation_achieved(
        self,
        callsign: str,
    ) -> Optional[AnticipatedSeparationClearance]:
        """
        Confirm separation has been achieved for an anticipated clearance.

        Args:
            callsign: Aircraft callsign

        Returns:
            Completed clearance or None if not found
        """
        clearance = self.active_clearances.pop(callsign, None)
        if not clearance:
            return None

        clearance.clearance_activated = True
        clearance.activation_time = datetime.now(timezone.utc)

        self.completed_clearances.append(clearance)

        elapsed = (clearance.activation_time - clearance.issued_time).total_seconds()
        logger.info(
            f"Anticipated separation achieved: {callsign} "
            f"({clearance.separation_method}) in {elapsed:.0f}s"
        )

        return clearance

    def report_separation_failure(
        self,
        callsign: str,
        reason: str,
    ) -> Optional[AnticipatedSeparationClearance]:
        """
        Report that anticipated separation was not achieved.

        Args:
            callsign: Aircraft callsign
            reason: Reason separation failed

        Returns:
            Failed clearance or None if not found
        """
        clearance = self.active_clearances.pop(callsign, None)
        if not clearance:
            return None

        self.failed_clearances.append((clearance, reason))

        logger.warning(
            f"Anticipated separation FAILED: {callsign} - {reason}"
        )

        return clearance

    def cancel_clearance(self, callsign: str) -> Optional[AnticipatedSeparationClearance]:
        """
        Cancel an anticipated clearance.

        Args:
            callsign: Aircraft callsign

        Returns:
            Cancelled clearance or None
        """
        clearance = self.active_clearances.pop(callsign, None)
        if clearance:
            logger.info(f"Anticipated clearance cancelled: {callsign}")
        return clearance

    def get_pending_clearances(self) -> list[AnticipatedSeparationClearance]:
        """Get all pending anticipated clearances."""
        return list(self.active_clearances.values())

    def get_overdue_clearances(
        self,
        threshold_sec: float = 120.0,
    ) -> list[AnticipatedSeparationClearance]:
        """
        Get clearances where separation is overdue.

        Args:
            threshold_sec: Seconds past expected time to consider overdue

        Returns:
            List of overdue clearances
        """
        now = datetime.now(timezone.utc)
        overdue = []

        for clearance in self.active_clearances.values():
            elapsed = (now - clearance.issued_time).total_seconds()
            expected = clearance.expected_separation_time_sec

            if elapsed > expected + threshold_sec:
                overdue.append(clearance)
                logger.warning(
                    f"Anticipated separation overdue: {clearance.callsign} "
                    f"(expected at {expected}s, now at {elapsed:.0f}s)"
                )

        return overdue

    def get_statistics(self) -> dict:
        """Get anticipated separation statistics."""
        total_completed = len(self.completed_clearances)
        total_failed = len(self.failed_clearances)
        total = total_completed + total_failed

        success_rate = (total_completed / total * 100.0) if total > 0 else 100.0

        avg_time = 0.0
        if self.completed_clearances:
            times = [
                (c.activation_time - c.issued_time).total_seconds()
                for c in self.completed_clearances
                if c.activation_time
            ]
            if times:
                avg_time = sum(times) / len(times)

        return {
            "active_clearances": len(self.active_clearances),
            "completed_clearances": total_completed,
            "failed_clearances": total_failed,
            "success_rate": success_rate,
            "average_separation_time_sec": avg_time,
            "by_type": {
                t.name: sum(
                    1 for c in self.completed_clearances
                    if c.clearance_type == t
                )
                for t in AnticipatedSeparationType
            },
        }
