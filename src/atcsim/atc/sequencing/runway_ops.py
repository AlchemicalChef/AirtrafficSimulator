"""
Runway operations tracking per FAA 7110.65.

Includes runway occupancy tracking (3-10-3), LUAW management (3-9-4),
and immediate takeoff instructions (3-9-5).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional, Callable, TYPE_CHECKING

from atcsim.atc.sequencing.core import (
    OperationType,
    RunwayOccupancy,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import AircraftCategory


logger = logging.getLogger(__name__)


@dataclass
class RunwayOccupancyTracker:
    """
    Track runway occupancy for all runways per FAA 7110.65 3-10-3.

    Provides real-time occupancy status and historical data
    for separation calculations and safety monitoring.
    """

    airport: str

    # Current occupancy by runway
    active_occupancies: dict[str, RunwayOccupancy] = field(default_factory=dict)

    # Historical occupancy records (last N records per runway)
    history: dict[str, list[RunwayOccupancy]] = field(default_factory=dict)
    max_history_per_runway: int = 50

    # Extended occupancy alerts
    extended_alerts: list[tuple[str, str, float]] = field(default_factory=list)

    def start_occupancy(
        self,
        callsign: str,
        runway: str,
        operation_type: OperationType,
        category: Optional["AircraftCategory"] = None,
        entry_time: Optional[datetime] = None,
    ) -> RunwayOccupancy:
        """
        Record aircraft entering runway.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            operation_type: ARRIVAL (landing) or DEPARTURE (takeoff)
            category: Aircraft wake category
            entry_time: Entry time (defaults to now)

        Returns:
            RunwayOccupancy record
        """
        if entry_time is None:
            entry_time = datetime.now(timezone.utc)

        occupancy = RunwayOccupancy(
            callsign=callsign,
            runway=runway,
            operation_type=operation_type,
            entry_time=entry_time,
            category=category,
        )

        self.active_occupancies[runway] = occupancy

        logger.debug(
            f"{callsign} entered runway {runway} "
            f"({operation_type.name}) at {entry_time.strftime('%H:%M:%S')}Z"
        )

        return occupancy

    def end_occupancy(
        self,
        runway: str,
        exit_time: Optional[datetime] = None,
    ) -> Optional[RunwayOccupancy]:
        """
        Record aircraft exiting runway.

        Args:
            runway: Runway identifier
            exit_time: Exit time (defaults to now)

        Returns:
            Completed RunwayOccupancy record or None if no active occupancy
        """
        occupancy = self.active_occupancies.pop(runway, None)
        if not occupancy:
            return None

        if exit_time is None:
            exit_time = datetime.now(timezone.utc)

        occupancy.exit_time = exit_time

        # Add to history
        if runway not in self.history:
            self.history[runway] = []
        self.history[runway].append(occupancy)

        # Trim history
        if len(self.history[runway]) > self.max_history_per_runway:
            self.history[runway] = self.history[runway][-self.max_history_per_runway:]

        # Check for extended occupancy alert
        if occupancy.is_extended:
            self.extended_alerts.append(
                (occupancy.callsign, runway, occupancy.occupancy_seconds)
            )
            logger.warning(
                f"Extended runway occupancy: {occupancy.callsign} on {runway} "
                f"for {occupancy.occupancy_seconds:.1f}s"
            )

        logger.debug(
            f"{occupancy.callsign} cleared runway {runway} after "
            f"{occupancy.occupancy_seconds:.1f}s"
        )

        return occupancy

    def is_runway_occupied(self, runway: str) -> bool:
        """Check if runway is currently occupied."""
        return runway in self.active_occupancies

    def get_current_occupancy(self, runway: str) -> Optional[RunwayOccupancy]:
        """Get current occupancy for a runway."""
        return self.active_occupancies.get(runway)

    def get_occupying_aircraft(self, runway: str) -> Optional[str]:
        """Get callsign of aircraft currently on runway."""
        occupancy = self.active_occupancies.get(runway)
        return occupancy.callsign if occupancy else None

    def check_extended_occupancy(self, runway: str) -> Optional[tuple[str, float]]:
        """
        Check if current occupancy is extended.

        Returns:
            Tuple of (callsign, seconds) if extended, None otherwise
        """
        occupancy = self.active_occupancies.get(runway)
        if not occupancy:
            return None

        if occupancy.is_extended:
            return (occupancy.callsign, occupancy.occupancy_seconds)
        return None

    def get_average_occupancy(
        self,
        runway: str,
        operation_type: Optional[OperationType] = None,
    ) -> Optional[float]:
        """
        Get average occupancy time for a runway.

        Args:
            runway: Runway identifier
            operation_type: Filter by operation type (optional)

        Returns:
            Average occupancy in seconds or None if no data
        """
        records = self.history.get(runway, [])
        if not records:
            return None

        if operation_type:
            records = [r for r in records if r.operation_type == operation_type]

        if not records:
            return None

        total = sum(r.occupancy_seconds for r in records if r.is_complete)
        count = sum(1 for r in records if r.is_complete)

        return total / count if count > 0 else None

    def get_statistics(self) -> dict:
        """Get runway occupancy statistics."""
        stats = {
            "airport": self.airport,
            "active_occupancies": len(self.active_occupancies),
            "occupied_runways": list(self.active_occupancies.keys()),
            "extended_alerts_count": len(self.extended_alerts),
            "by_runway": {},
        }

        for runway in self.active_occupancies:
            occ = self.active_occupancies[runway]
            stats["by_runway"][runway] = {
                "callsign": occ.callsign,
                "operation": occ.operation_type.name,
                "duration_sec": occ.occupancy_seconds,
                "is_extended": occ.is_extended,
            }

        return stats

    def clear_extended_alerts(self) -> list[tuple[str, str, float]]:
        """Clear and return all extended occupancy alerts."""
        alerts = self.extended_alerts
        self.extended_alerts = []
        return alerts


@dataclass
class LUAWStatus:
    """
    Line Up And Wait (LUAW) status per FAA 7110.65 3-9-4.

    Tracks aircraft instructed to line up and wait on the runway,
    enforcing the 90-second time limit for traffic separation.
    """

    callsign: str
    runway: str
    luaw_time: datetime
    traffic_callsign: Optional[str] = None  # Traffic they're waiting for
    traffic_position: Optional[str] = None  # "short final", "rolling", etc.

    # FAA 7110.65 3-9-4 limit
    MAX_LUAW_SECONDS: float = 90.0

    # Warning thresholds
    WARNING_THRESHOLD_SEC: float = 60.0  # Warn at 60 seconds
    CRITICAL_THRESHOLD_SEC: float = 80.0  # Critical at 80 seconds

    @property
    def wait_time_seconds(self) -> float:
        """Calculate current wait time in seconds."""
        return (datetime.now(timezone.utc) - self.luaw_time).total_seconds()

    @property
    def is_expired(self) -> bool:
        """Check if LUAW time limit exceeded per 7110.65 3-9-4."""
        return self.wait_time_seconds > self.MAX_LUAW_SECONDS

    @property
    def time_remaining(self) -> float:
        """Get seconds remaining before limit."""
        return max(0, self.MAX_LUAW_SECONDS - self.wait_time_seconds)

    def get_status(self) -> str:
        """Get current LUAW status level."""
        wait = self.wait_time_seconds
        if wait > self.MAX_LUAW_SECONDS:
            return "EXPIRED"
        elif wait > self.CRITICAL_THRESHOLD_SEC:
            return "CRITICAL"
        elif wait > self.WARNING_THRESHOLD_SEC:
            return "WARNING"
        return "NORMAL"


@dataclass
class LUAWTracker:
    """
    Track Line Up And Wait operations per FAA 7110.65 3-9-4.

    Ensures LUAW instructions comply with the 90-second time limit
    and provides alerts for expiring/expired LUAW situations.
    """

    airport: str

    # Active LUAW by runway
    active_luaw: dict[str, LUAWStatus] = field(default_factory=dict)

    # Historical LUAW records
    history: list[tuple[str, str, float, bool]] = field(default_factory=list)
    # (callsign, runway, wait_seconds, was_expired)

    # Alert callbacks (optional)
    on_warning: Optional[Callable[[LUAWStatus], None]] = None
    on_critical: Optional[Callable[[LUAWStatus], None]] = None
    on_expired: Optional[Callable[[LUAWStatus], None]] = None

    def issue_luaw(
        self,
        callsign: str,
        runway: str,
        traffic_callsign: Optional[str] = None,
        traffic_position: Optional[str] = None,
        luaw_time: Optional[datetime] = None,
    ) -> LUAWStatus:
        """
        Issue Line Up And Wait instruction.

        Per FAA 7110.65 3-9-4, LUAW may be used when:
        - Traffic is cleared to land, touch and go, stop and go, option, or
          has landed and will be clear of runway before departure point
        - Traffic is on short final

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            traffic_callsign: Traffic the aircraft is waiting behind
            traffic_position: Position of traffic ("short final", "landing", etc.)
            luaw_time: Time of LUAW instruction (defaults to now)

        Returns:
            LUAWStatus record
        """
        if luaw_time is None:
            luaw_time = datetime.now(timezone.utc)

        status = LUAWStatus(
            callsign=callsign,
            runway=runway,
            luaw_time=luaw_time,
            traffic_callsign=traffic_callsign,
            traffic_position=traffic_position,
        )

        self.active_luaw[runway] = status

        traffic_info = ""
        if traffic_callsign:
            traffic_info = f", traffic {traffic_callsign}"
            if traffic_position:
                traffic_info += f" {traffic_position}"

        logger.info(
            f"LUAW issued: {callsign} runway {runway}{traffic_info}"
        )

        return status

    def clear_for_takeoff(
        self,
        runway: str,
        callsign: Optional[str] = None,
    ) -> Optional[tuple[str, float, bool]]:
        """
        Clear aircraft for takeoff (ends LUAW).

        Args:
            runway: Runway identifier
            callsign: Aircraft callsign (for verification)

        Returns:
            Tuple of (callsign, wait_seconds, was_expired) or None
        """
        status = self.active_luaw.pop(runway, None)
        if not status:
            return None

        # Verify callsign if provided
        if callsign and status.callsign != callsign:
            logger.warning(
                f"LUAW callsign mismatch: expected {status.callsign}, "
                f"got {callsign}"
            )

        wait_time = status.wait_time_seconds
        was_expired = status.is_expired

        # Record in history
        self.history.append((status.callsign, runway, wait_time, was_expired))

        if was_expired:
            logger.warning(
                f"LUAW EXPIRED: {status.callsign} waited {wait_time:.1f}s "
                f"on runway {runway} (limit: {status.MAX_LUAW_SECONDS}s)"
            )
        else:
            logger.debug(
                f"LUAW cleared: {status.callsign} waited {wait_time:.1f}s "
                f"on runway {runway}"
            )

        return (status.callsign, wait_time, was_expired)

    def cancel_luaw(self, runway: str) -> Optional[LUAWStatus]:
        """
        Cancel LUAW (aircraft exits runway without takeoff).

        Args:
            runway: Runway identifier

        Returns:
            Cancelled LUAWStatus or None
        """
        status = self.active_luaw.pop(runway, None)
        if status:
            logger.info(
                f"LUAW cancelled: {status.callsign} exited runway {runway}"
            )
        return status

    def check_all_luaw(self) -> list[tuple[str, LUAWStatus, str]]:
        """
        Check all active LUAW for warnings/expirations.

        Returns:
            List of (runway, status, alert_level) for any alerts
        """
        alerts = []

        for runway, status in list(self.active_luaw.items()):
            level = status.get_status()

            if level == "EXPIRED":
                alerts.append((runway, status, "EXPIRED"))
                if self.on_expired:
                    self.on_expired(status)
                logger.error(
                    f"LUAW EXPIRED: {status.callsign} runway {runway} "
                    f"({status.wait_time_seconds:.0f}s)"
                )

            elif level == "CRITICAL":
                alerts.append((runway, status, "CRITICAL"))
                if self.on_critical:
                    self.on_critical(status)
                logger.warning(
                    f"LUAW CRITICAL: {status.callsign} runway {runway} "
                    f"({status.time_remaining:.0f}s remaining)"
                )

            elif level == "WARNING":
                alerts.append((runway, status, "WARNING"))
                if self.on_warning:
                    self.on_warning(status)

        return alerts

    def get_luaw_status(self, runway: str) -> Optional[LUAWStatus]:
        """Get LUAW status for a runway."""
        return self.active_luaw.get(runway)

    def is_luaw_active(self, runway: str) -> bool:
        """Check if LUAW is active on a runway."""
        return runway in self.active_luaw

    def get_luaw_aircraft(self, runway: str) -> Optional[str]:
        """Get callsign of aircraft in LUAW on runway."""
        status = self.active_luaw.get(runway)
        return status.callsign if status else None

    def get_compliance_rate(self) -> float:
        """Get LUAW compliance rate (% within time limit)."""
        if not self.history:
            return 100.0

        compliant = sum(1 for _, _, _, expired in self.history if not expired)
        return (compliant / len(self.history)) * 100.0

    def get_statistics(self) -> dict:
        """Get LUAW statistics."""
        active_count = len(self.active_luaw)
        total_ops = len(self.history)
        expired_count = sum(1 for _, _, _, expired in self.history if expired)

        avg_wait = 0.0
        if self.history:
            avg_wait = sum(wait for _, _, wait, _ in self.history) / len(self.history)

        return {
            "airport": self.airport,
            "active_luaw": active_count,
            "total_operations": total_ops,
            "expired_count": expired_count,
            "compliance_rate": self.get_compliance_rate(),
            "average_wait_seconds": avg_wait,
            "active_runways": {
                rwy: {
                    "callsign": s.callsign,
                    "wait_seconds": s.wait_time_seconds,
                    "status": s.get_status(),
                    "time_remaining": s.time_remaining,
                }
                for rwy, s in self.active_luaw.items()
            },
        }


@dataclass
class ImmediateTakeoffStatus:
    """
    Immediate takeoff instruction status per FAA 7110.65 3-9-5.

    Tracks aircraft given immediate takeoff instructions when
    traffic separation requires expedited departure.
    """

    callsign: str
    runway: str
    issued_time: datetime
    reason: str  # "TRAFFIC", "FLOW", "WAKE", etc.
    traffic_callsign: Optional[str] = None  # Traffic requiring immediate
    traffic_distance_nm: Optional[float] = None  # Distance of traffic
    max_delay_sec: float = 15.0  # Must be rolling within 15 seconds

    @property
    def elapsed_seconds(self) -> float:
        """Calculate time since instruction issued."""
        return (datetime.now(timezone.utc) - self.issued_time).total_seconds()

    @property
    def is_compliant(self) -> bool:
        """Check if aircraft responded within time limit."""
        return self.elapsed_seconds <= self.max_delay_sec

    @property
    def time_remaining(self) -> float:
        """Get seconds remaining to comply."""
        return max(0, self.max_delay_sec - self.elapsed_seconds)


@dataclass
class ImmediateTakeoffTracker:
    """
    Track immediate takeoff instructions per FAA 7110.65 3-9-5.

    Per 3-9-5: When intersection or delayed takeoffs will delay other
    traffic, controllers may instruct aircraft to take off immediately.
    Aircraft must begin takeoff roll within the specified time.
    """

    airport: str

    # Active immediate takeoff instructions
    active_instructions: dict[str, ImmediateTakeoffStatus] = field(default_factory=dict)

    # Historical records (callsign, runway, elapsed_sec, complied)
    history: list[tuple[str, str, float, bool]] = field(default_factory=list)

    def issue_immediate_takeoff(
        self,
        callsign: str,
        runway: str,
        reason: str = "TRAFFIC",
        traffic_callsign: Optional[str] = None,
        traffic_distance_nm: Optional[float] = None,
        issued_time: Optional[datetime] = None,
    ) -> ImmediateTakeoffStatus:
        """
        Issue immediate takeoff instruction per 7110.65 3-9-5.

        Args:
            callsign: Aircraft callsign
            runway: Departure runway
            reason: Reason for immediate ("TRAFFIC", "FLOW", "WAKE")
            traffic_callsign: Conflicting traffic callsign
            traffic_distance_nm: Distance of conflicting traffic
            issued_time: Time of instruction (defaults to now)

        Returns:
            ImmediateTakeoffStatus record
        """
        if issued_time is None:
            issued_time = datetime.now(timezone.utc)

        status = ImmediateTakeoffStatus(
            callsign=callsign,
            runway=runway,
            issued_time=issued_time,
            reason=reason,
            traffic_callsign=traffic_callsign,
            traffic_distance_nm=traffic_distance_nm,
        )

        self.active_instructions[callsign] = status

        traffic_info = ""
        if traffic_callsign:
            traffic_info = f" ({traffic_callsign}"
            if traffic_distance_nm:
                traffic_info += f" at {traffic_distance_nm:.1f}nm"
            traffic_info += ")"

        logger.info(
            f"IMMEDIATE TAKEOFF issued: {callsign} runway {runway}{traffic_info}"
        )

        return status

    def confirm_takeoff_roll(
        self,
        callsign: str,
    ) -> Optional[tuple[float, bool]]:
        """
        Confirm aircraft has begun takeoff roll.

        Args:
            callsign: Aircraft callsign

        Returns:
            Tuple of (elapsed_seconds, complied) or None if not tracked
        """
        status = self.active_instructions.pop(callsign, None)
        if not status:
            return None

        elapsed = status.elapsed_seconds
        complied = status.is_compliant

        # Record in history
        self.history.append((callsign, status.runway, elapsed, complied))

        if not complied:
            logger.warning(
                f"IMMEDIATE TAKEOFF non-compliance: {callsign} took "
                f"{elapsed:.1f}s (limit: {status.max_delay_sec}s)"
            )
        else:
            logger.debug(
                f"IMMEDIATE TAKEOFF complied: {callsign} rolling in {elapsed:.1f}s"
            )

        return (elapsed, complied)

    def cancel_immediate(self, callsign: str) -> Optional[ImmediateTakeoffStatus]:
        """
        Cancel immediate takeoff instruction.

        Args:
            callsign: Aircraft callsign

        Returns:
            Cancelled status or None
        """
        status = self.active_instructions.pop(callsign, None)
        if status:
            logger.info(f"IMMEDIATE TAKEOFF cancelled: {callsign}")
        return status

    def check_pending_immediates(self) -> list[tuple[str, ImmediateTakeoffStatus, str]]:
        """
        Check all pending immediate takeoffs for compliance.

        Returns:
            List of (callsign, status, alert_level) for any non-compliant
        """
        alerts = []

        for callsign, status in list(self.active_instructions.items()):
            if not status.is_compliant:
                alerts.append((callsign, status, "NON_COMPLIANT"))
                logger.warning(
                    f"IMMEDIATE TAKEOFF overdue: {callsign} "
                    f"({status.elapsed_seconds:.0f}s elapsed)"
                )
            elif status.time_remaining < 5:
                alerts.append((callsign, status, "URGENT"))

        return alerts

    def get_compliance_rate(self) -> float:
        """Get immediate takeoff compliance rate."""
        if not self.history:
            return 100.0

        complied = sum(1 for _, _, _, c in self.history if c)
        return (complied / len(self.history)) * 100.0

    def get_statistics(self) -> dict:
        """Get immediate takeoff statistics."""
        return {
            "airport": self.airport,
            "active_instructions": len(self.active_instructions),
            "total_issued": len(self.history),
            "compliance_rate": self.get_compliance_rate(),
            "average_response_sec": (
                sum(e for _, _, e, _ in self.history) / len(self.history)
                if self.history else 0.0
            ),
            "active": {
                cs: {
                    "runway": s.runway,
                    "reason": s.reason,
                    "elapsed_sec": s.elapsed_seconds,
                    "compliant": s.is_compliant,
                }
                for cs, s in self.active_instructions.items()
            },
        }

    def generate_phraseology(
        self,
        callsign: str,
        runway: str,
        traffic_callsign: Optional[str] = None,
        traffic_position: Optional[str] = None,
    ) -> str:
        """
        Generate immediate takeoff phraseology per FAA 7110.65.

        Args:
            callsign: Aircraft callsign
            runway: Departure runway
            traffic_callsign: Conflicting traffic (optional)
            traffic_position: Traffic position description

        Returns:
            Phraseology string
        """
        phraseology = f"{callsign}, runway {runway}, cleared for immediate takeoff"

        if traffic_callsign:
            traffic_info = traffic_callsign
            if traffic_position:
                traffic_info += f" {traffic_position}"
            phraseology += f", traffic {traffic_info}"

        return phraseology
