"""
Arrival and departure sequencing.

Manages the sequence of aircraft for runway operations,
including arrival metering, departure release, and flow control.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Optional, Callable
from collections import deque
import heapq

from atcsim.entities.aircraft import Aircraft, Position3D, FlightPhase, AircraftCategory
from atcsim.atc.separation import (
    SeparationManager,
    WAKE_SEPARATION_MATRIX,
    WAKE_DEPARTURE_INTERVALS,
)
from atcsim.atc.fuel_priority import (
    FuelAwarePriorityManager,
    FuelPriorityLevel,
    FuelPriorityState,
    create_fuel_priority_manager,
)
from atcsim.navigation.procedures.core import SID, ProcedureTransition


logger = logging.getLogger(__name__)


class SequenceStatus(Enum):
    """Status of an aircraft in the sequence."""

    PENDING = auto()  # Not yet in sequence
    SEQUENCED = auto()  # Assigned a sequence position
    CLEARED = auto()  # Cleared for approach/departure
    EXECUTING = auto()  # On approach/departure roll
    COMPLETED = auto()  # Landed/airborne
    CANCELLED = auto()  # Removed from sequence
    HOLDING = auto()  # Holding in sequence


class SequencePriority(Enum):
    """Priority levels for sequencing."""

    EMERGENCY = 1
    MEDEVAC = 2
    MILITARY_PRIORITY = 3
    FUEL_CRITICAL = 4
    SCHEDULED = 5
    GENERAL_AVIATION = 6
    VFR = 7


@dataclass
class SequenceEntry:
    """An entry in the arrival or departure sequence."""

    callsign: str
    aircraft: Aircraft
    status: SequenceStatus = SequenceStatus.PENDING

    # Sequence position
    sequence_number: int = 0

    # Timing
    estimated_time: Optional[datetime] = None  # ETA/ETD
    scheduled_time: Optional[datetime] = None  # STA/STD
    actual_time: Optional[datetime] = None  # ATA/ATD
    slot_time: Optional[datetime] = None  # Assigned slot

    # Phase 6: EDCT (Expected Departure Clearance Time) per FAA 7110.65 5-7
    edct: Optional[datetime] = None  # Explicit EDCT for compliance tracking

    # Runway assignment
    runway: Optional[str] = None

    # Spacing
    spacing_nm: float = 0.0  # Required spacing behind preceding
    spacing_sec: float = 0.0  # Required time spacing

    # Priority
    priority: SequencePriority = SequencePriority.SCHEDULED
    delay_minutes: float = 0.0

    # Preceding aircraft (for spacing)
    preceding_callsign: Optional[str] = None

    # Fix for holding
    holding_fix: Optional[str] = None
    holding_pattern_entries: int = 0

    # SID assignment (Phase 1: FAA 7110.65 3-3 compliance)
    sid_identifier: Optional[str] = None
    sid_transition: Optional[str] = None  # Runway or enroute transition
    initial_altitude: Optional[int] = None  # Climb-to altitude from SID
    departure_heading: Optional[float] = None  # Initial heading from SID

    def __lt__(self, other: "SequenceEntry") -> bool:
        """Compare for priority queue (lower = higher priority)."""
        if self.priority.value != other.priority.value:
            return self.priority.value < other.priority.value
        if self.estimated_time and other.estimated_time:
            return self.estimated_time < other.estimated_time
        return self.sequence_number < other.sequence_number


@dataclass
class RunwayCapacity:
    """Runway capacity configuration."""

    runway: str

    # Capacity rates (operations per hour)
    arrival_rate: int = 30
    departure_rate: int = 30
    combined_rate: int = 45  # Mixed operations

    # Spacing requirements (seconds)
    min_arrival_spacing_sec: float = 90.0
    min_departure_spacing_sec: float = 60.0
    arrival_departure_spacing_sec: float = 60.0  # Departure after arrival
    departure_arrival_spacing_sec: float = 90.0  # Arrival after departure

    # Current state
    last_arrival_time: Optional[datetime] = None
    last_departure_time: Optional[datetime] = None


@dataclass
class MeteringPoint:
    """A metering point for traffic flow management."""

    fix: str
    position: Position3D

    # Flow rate
    rate_per_hour: int = 20
    interval_seconds: float = 180.0  # 3 minutes

    # Current state
    sequence: list[str] = field(default_factory=list)
    last_crossing_time: Optional[datetime] = None


@dataclass
class SIDValidationResult:
    """Result of SID validation for departure."""

    valid: bool
    message: Optional[str] = None
    initial_altitude: Optional[int] = None
    departure_heading: Optional[float] = None
    transition_name: Optional[str] = None


class OperationType(Enum):
    """Type of runway operation."""
    ARRIVAL = auto()
    DEPARTURE = auto()


@dataclass
class RunwayOccupancy:
    """
    Track runway occupancy per FAA 7110.65 3-10-3.

    Monitors when aircraft enter and exit the runway to ensure
    safe separation and detect extended occupancy situations.
    """

    callsign: str
    runway: str
    operation_type: OperationType
    entry_time: datetime
    exit_time: Optional[datetime] = None
    category: Optional[AircraftCategory] = None

    # Expected occupancy times (seconds)
    EXPECTED_LANDING_ROLL_SEC: float = 45.0  # Average landing roll
    EXPECTED_TAKEOFF_ROLL_SEC: float = 30.0  # Average takeoff roll
    EXTENDED_OCCUPANCY_THRESHOLD: float = 90.0  # Alert if > 90 seconds

    @property
    def occupancy_seconds(self) -> float:
        """Calculate occupancy duration in seconds."""
        if self.exit_time:
            return (self.exit_time - self.entry_time).total_seconds()
        # If still on runway, calculate current occupancy
        return (datetime.now(timezone.utc) - self.entry_time).total_seconds()

    @property
    def is_extended(self) -> bool:
        """Check if occupancy exceeds threshold."""
        return self.occupancy_seconds > self.EXTENDED_OCCUPANCY_THRESHOLD

    @property
    def is_complete(self) -> bool:
        """Check if aircraft has exited runway."""
        return self.exit_time is not None

    def get_expected_occupancy(self) -> float:
        """Get expected occupancy time based on operation type."""
        if self.operation_type == OperationType.ARRIVAL:
            return self.EXPECTED_LANDING_ROLL_SEC
        return self.EXPECTED_TAKEOFF_ROLL_SEC


@dataclass
class RunwayClosure:
    """
    Runway closure record per FAA 7110.65 3-3-1.

    Tracks when a runway is closed and ensures NOTAMs are issued.
    """

    runway: str
    closed_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    notam_issued: bool = True
    reason: str = ""
    closed_by: str = ""
    expected_reopen: Optional[datetime] = None


@dataclass
class LAHSOResult:
    """
    Land And Hold Short Operations result per FAA 7110.65 3-11.

    LAHSO requires pilot acceptance and adequate landing distance.
    """

    callsign: str
    landing_runway: str
    hold_short_of: str
    requires_acceptance: bool = True
    available_distance_ft: float = 0.0
    pilot_accepted: bool = False
    clearance_issued: str = ""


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
        category: Optional[AircraftCategory] = None,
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


@dataclass
class RunwayOperation:
    """
    Record of a runway operation for departure-arrival coordination.

    Per FAA 7110.65 3-8-8, tracks operations for proper separation.
    """

    callsign: str
    operation_type: OperationType
    runway: str
    time: datetime
    category: AircraftCategory


@dataclass
class MixedModeCoordinator:
    """
    Coordinates departures and arrivals on same/intersecting runways.

    Per FAA 7110.65 3-8-8, ensures proper separation between
    departure releases and arrivals:
    - Departure after arrival: minimum 60 seconds
    - Arrival after departure: minimum 90 seconds
    - Wake turbulence intervals apply additionally
    """

    # Runway capacity configurations
    runway_capacity: dict[str, RunwayCapacity] = field(default_factory=dict)

    # Intersecting runway relationships (e.g., "13L": {"31L", "31R"})
    intersecting_runways: dict[str, set[str]] = field(default_factory=dict)

    # Recent operations for spacing calculation
    recent_operations: list[RunwayOperation] = field(default_factory=list)

    # Maximum operations to keep in history
    max_history: int = 50

    # Separation intervals (seconds)
    DEP_AFTER_ARR_INTERVAL: float = 60.0  # Departure after arrival
    ARR_AFTER_DEP_INTERVAL: float = 90.0  # Arrival after departure
    INTERSECTING_INTERVAL: float = 75.0   # Operations on intersecting runways

    def configure_intersecting_runways(
        self, relationships: dict[str, set[str]]
    ) -> None:
        """
        Configure intersecting runway relationships.

        Args:
            relationships: Dict mapping runway to set of intersecting runways
        """
        self.intersecting_runways = relationships
        logger.info(f"Configured intersecting runways: {relationships}")

    def record_operation(
        self,
        callsign: str,
        operation_type: OperationType,
        runway: str,
        category: AircraftCategory,
        time: Optional[datetime] = None,
    ) -> RunwayOperation:
        """
        Record a runway operation.

        Args:
            callsign: Aircraft callsign
            operation_type: ARRIVAL or DEPARTURE
            runway: Runway identifier
            category: Aircraft wake category
            time: Operation time (defaults to now)

        Returns:
            RunwayOperation record
        """
        op_time = time or datetime.now(timezone.utc)
        operation = RunwayOperation(
            callsign=callsign,
            operation_type=operation_type,
            runway=runway,
            time=op_time,
            category=category,
        )

        self.recent_operations.append(operation)

        # Trim history if needed
        if len(self.recent_operations) > self.max_history:
            self.recent_operations = self.recent_operations[-self.max_history:]

        logger.debug(
            f"Recorded {operation_type.name} {callsign} runway {runway}"
        )
        return operation

    def can_release_departure(
        self,
        runway: str,
        category: AircraftCategory,
        now: Optional[datetime] = None,
        pending_arrivals: Optional[list[tuple[str, datetime, AircraftCategory]]] = None,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check if a departure can be released per 7110.65 3-8-8.

        Args:
            runway: Departure runway
            category: Departing aircraft category
            now: Current time (defaults to utcnow)
            pending_arrivals: List of (callsign, eta, category) for pending arrivals

        Returns:
            Tuple of (can_release, reason_if_blocked, delay_required)
        """
        current_time = now or datetime.now(timezone.utc)

        # Check same runway operations
        last_same_runway = self._get_last_operation(runway)
        if last_same_runway:
            if last_same_runway.operation_type == OperationType.ARRIVAL:
                elapsed = (current_time - last_same_runway.time).total_seconds()
                if elapsed < self.DEP_AFTER_ARR_INTERVAL:
                    delay = timedelta(seconds=self.DEP_AFTER_ARR_INTERVAL - elapsed)
                    return False, f"Spacing after arrival {last_same_runway.callsign}", delay

        # Check intersecting runway operations
        intersecting = self.intersecting_runways.get(runway, set())
        for int_rwy in intersecting:
            last_int_op = self._get_last_operation(int_rwy)
            if last_int_op:
                elapsed = (current_time - last_int_op.time).total_seconds()
                if elapsed < self.INTERSECTING_INTERVAL:
                    delay = timedelta(seconds=self.INTERSECTING_INTERVAL - elapsed)
                    return (
                        False,
                        f"Intersecting runway {int_rwy} operation",
                        delay,
                    )

        # Check pending arrivals
        if pending_arrivals:
            for arr_callsign, arr_eta, arr_category in pending_arrivals:
                time_to_arrival = (arr_eta - current_time).total_seconds()
                # If arrival is imminent (within 90 seconds), block departure
                if 0 < time_to_arrival < self.ARR_AFTER_DEP_INTERVAL:
                    return (
                        False,
                        f"Pending arrival {arr_callsign} at {arr_eta}",
                        timedelta(seconds=time_to_arrival + 30),
                    )

        return True, None, None

    def can_clear_arrival(
        self,
        runway: str,
        category: AircraftCategory,
        now: Optional[datetime] = None,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check if an arrival can proceed per 7110.65 3-8-8.

        Args:
            runway: Arrival runway
            category: Arriving aircraft category
            now: Current time

        Returns:
            Tuple of (can_clear, reason_if_blocked, delay_required)
        """
        current_time = now or datetime.now(timezone.utc)

        # Check same runway operations
        last_same_runway = self._get_last_operation(runway)
        if last_same_runway:
            if last_same_runway.operation_type == OperationType.DEPARTURE:
                elapsed = (current_time - last_same_runway.time).total_seconds()
                if elapsed < self.ARR_AFTER_DEP_INTERVAL:
                    delay = timedelta(seconds=self.ARR_AFTER_DEP_INTERVAL - elapsed)
                    return (
                        False,
                        f"Spacing after departure {last_same_runway.callsign}",
                        delay,
                    )

        # Check intersecting runways
        intersecting = self.intersecting_runways.get(runway, set())
        for int_rwy in intersecting:
            last_int_op = self._get_last_operation(int_rwy)
            if last_int_op:
                elapsed = (current_time - last_int_op.time).total_seconds()
                if elapsed < self.INTERSECTING_INTERVAL:
                    delay = timedelta(seconds=self.INTERSECTING_INTERVAL - elapsed)
                    return (
                        False,
                        f"Intersecting runway {int_rwy} operation",
                        delay,
                    )

        return True, None, None

    def _get_last_operation(
        self, runway: str, op_type: Optional[OperationType] = None
    ) -> Optional[RunwayOperation]:
        """Get the most recent operation on a runway."""
        for op in reversed(self.recent_operations):
            if op.runway == runway:
                if op_type is None or op.operation_type == op_type:
                    return op
        return None

    def get_statistics(self) -> dict:
        """Get mixed-mode coordinator statistics."""
        arrivals = sum(
            1 for op in self.recent_operations
            if op.operation_type == OperationType.ARRIVAL
        )
        departures = sum(
            1 for op in self.recent_operations
            if op.operation_type == OperationType.DEPARTURE
        )
        return {
            "total_operations": len(self.recent_operations),
            "arrivals": arrivals,
            "departures": departures,
            "intersecting_runway_pairs": len(self.intersecting_runways),
        }


# Common intersecting runway configurations per airport
INTERSECTING_RUNWAYS_KJFK = {
    "13L": {"31L", "31R"},
    "13R": {"31L", "31R"},
    "31L": {"13L", "13R", "04L"},
    "31R": {"13L", "13R"},
    "22L": {"04L", "04R"},
    "22R": {"04L", "04R"},
    "04L": {"22L", "22R", "31L"},
    "04R": {"22L", "22R"},
}

INTERSECTING_RUNWAYS_KEWR = {
    "04L": {"22L", "22R", "11", "29"},
    "04R": {"22L", "22R", "11", "29"},
    "22L": {"04L", "04R", "11", "29"},
    "22R": {"04L", "04R", "11", "29"},
    "11": {"04L", "04R", "22L", "22R"},
    "29": {"04L", "04R", "22L", "22R"},
}

INTERSECTING_RUNWAYS_KLGA = {
    "04": {"31", "13", "22"},
    "22": {"04", "31", "13"},
    "13": {"04", "22", "31"},
    "31": {"04", "22", "13"},
}


# =============================================================================
# SIMULTANEOUS OPERATIONS LOGGING (FAA 7110.65 3-10-4)
# =============================================================================


class SimultaneousOperationType(Enum):
    """Type of simultaneous runway operation per 7110.65 3-10-4."""

    PARALLEL_APPROACH = auto()  # Simultaneous approaches to parallel runways
    PARALLEL_DEPARTURE = auto()  # Simultaneous departures from parallel runways
    CONVERGING_APPROACH = auto()  # Approaches to converging runways
    INTERSECTING_OPS = auto()  # Operations on intersecting runways
    MIXED_MODE = auto()  # Arrivals and departures on same runway


@dataclass
class SimultaneousOperation:
    """
    Record of a simultaneous runway operation per FAA 7110.65 3-10-4.

    Logs details of simultaneous operations for compliance tracking
    and safety analysis.
    """

    operation_id: str
    operation_type: SimultaneousOperationType
    timestamp: datetime

    # Runway information
    runway1: str
    runway2: Optional[str] = None  # Second runway for parallel ops

    # Aircraft information
    aircraft1_callsign: str = ""
    aircraft2_callsign: str = ""
    aircraft1_type: Optional[OperationType] = None  # ARRIVAL/DEPARTURE
    aircraft2_type: Optional[OperationType] = None

    # Separation at initiation
    lateral_separation_nm: float = 0.0
    vertical_separation_ft: float = 0.0
    diagonal_separation_nm: float = 0.0  # For parallel approaches

    # Conditions
    runway_spacing_ft: float = 0.0  # For parallel runways
    weather_conditions: str = ""  # VMC/IMC
    rvr_ft: int = 6000

    # Outcome
    completed_safely: bool = True
    notes: list[str] = field(default_factory=list)


@dataclass
class SimultaneousOperationsLogger:
    """
    Log and track simultaneous runway operations per FAA 7110.65 3-10-4.

    Provides compliance tracking for:
    - Simultaneous parallel approaches (dependent and independent)
    - Simultaneous parallel departures
    - Converging runway operations
    - Mixed-mode operations
    """

    airport: str

    # Operation logs
    operations: list[SimultaneousOperation] = field(default_factory=list)
    max_history: int = 500

    # Configuration
    parallel_runway_pairs: dict[str, str] = field(default_factory=dict)
    # Maps runway to its parallel (e.g., "04L": "04R")

    # Alert callbacks
    on_simultaneous_start: Optional[Callable[[SimultaneousOperation], None]] = None
    on_simultaneous_end: Optional[Callable[[SimultaneousOperation], None]] = None

    # Operation counter for IDs
    _operation_counter: int = 0

    def log_parallel_approach(
        self,
        runway1: str,
        runway2: str,
        aircraft1_callsign: str,
        aircraft2_callsign: str,
        runway_spacing_ft: float,
        diagonal_separation_nm: float,
        weather: str = "VMC",
    ) -> SimultaneousOperation:
        """
        Log simultaneous parallel approach per 7110.65 3-10-4.

        Args:
            runway1: First runway
            runway2: Second parallel runway
            aircraft1_callsign: Aircraft on runway1
            aircraft2_callsign: Aircraft on runway2
            runway_spacing_ft: Runway centerline spacing
            diagonal_separation_nm: Current diagonal separation
            weather: Weather conditions (VMC/IMC)

        Returns:
            SimultaneousOperation record
        """
        self._operation_counter += 1

        op = SimultaneousOperation(
            operation_id=f"PAR-{self._operation_counter:05d}",
            operation_type=SimultaneousOperationType.PARALLEL_APPROACH,
            timestamp=datetime.now(timezone.utc),
            runway1=runway1,
            runway2=runway2,
            aircraft1_callsign=aircraft1_callsign,
            aircraft2_callsign=aircraft2_callsign,
            aircraft1_type=OperationType.ARRIVAL,
            aircraft2_type=OperationType.ARRIVAL,
            runway_spacing_ft=runway_spacing_ft,
            diagonal_separation_nm=diagonal_separation_nm,
            weather_conditions=weather,
        )

        # Determine if independent or dependent based on spacing
        if runway_spacing_ft >= 4300:
            op.notes.append("Independent parallel approaches authorized")
        elif runway_spacing_ft >= 2500:
            op.notes.append("Dependent parallel approaches - stagger required")
        else:
            op.notes.append("Close parallels - single runway separation applies")

        self._record_operation(op)
        return op

    def log_parallel_departure(
        self,
        runway1: str,
        runway2: str,
        aircraft1_callsign: str,
        aircraft2_callsign: str,
        runway_spacing_ft: float,
        divergence_angle: float = 15.0,
    ) -> SimultaneousOperation:
        """
        Log simultaneous parallel departure per 7110.65 3-10-4.

        Args:
            runway1: First runway
            runway2: Second parallel runway
            aircraft1_callsign: Aircraft on runway1
            aircraft2_callsign: Aircraft on runway2
            runway_spacing_ft: Runway centerline spacing
            divergence_angle: Departure divergence angle

        Returns:
            SimultaneousOperation record
        """
        self._operation_counter += 1

        op = SimultaneousOperation(
            operation_id=f"PDEP-{self._operation_counter:05d}",
            operation_type=SimultaneousOperationType.PARALLEL_DEPARTURE,
            timestamp=datetime.now(timezone.utc),
            runway1=runway1,
            runway2=runway2,
            aircraft1_callsign=aircraft1_callsign,
            aircraft2_callsign=aircraft2_callsign,
            aircraft1_type=OperationType.DEPARTURE,
            aircraft2_type=OperationType.DEPARTURE,
            runway_spacing_ft=runway_spacing_ft,
        )

        if divergence_angle >= 15:
            op.notes.append(f"Diverging departures ({divergence_angle:.0f}°)")
        else:
            op.notes.append("Parallel departures - monitor for NMAC")

        self._record_operation(op)
        return op

    def log_mixed_mode_operation(
        self,
        runway: str,
        arrival_callsign: str,
        departure_callsign: str,
        interval_sec: float,
    ) -> SimultaneousOperation:
        """
        Log mixed-mode (arrival + departure) operation per 7110.65 3-10-4.

        Args:
            runway: Runway identifier
            arrival_callsign: Arriving aircraft
            departure_callsign: Departing aircraft
            interval_sec: Interval between operations

        Returns:
            SimultaneousOperation record
        """
        self._operation_counter += 1

        op = SimultaneousOperation(
            operation_id=f"MIX-{self._operation_counter:05d}",
            operation_type=SimultaneousOperationType.MIXED_MODE,
            timestamp=datetime.now(timezone.utc),
            runway1=runway,
            aircraft1_callsign=arrival_callsign,
            aircraft2_callsign=departure_callsign,
            aircraft1_type=OperationType.ARRIVAL,
            aircraft2_type=OperationType.DEPARTURE,
        )

        op.notes.append(f"Mixed mode interval: {interval_sec:.0f}s")

        self._record_operation(op)
        return op

    def log_intersecting_operation(
        self,
        runway1: str,
        runway2: str,
        aircraft1_callsign: str,
        aircraft2_callsign: str,
        op1_type: OperationType,
        op2_type: OperationType,
    ) -> SimultaneousOperation:
        """
        Log operation on intersecting runways per 7110.65 3-10-4.

        Args:
            runway1: First runway
            runway2: Intersecting runway
            aircraft1_callsign: Aircraft on runway1
            aircraft2_callsign: Aircraft on runway2
            op1_type: Operation type on runway1
            op2_type: Operation type on runway2

        Returns:
            SimultaneousOperation record
        """
        self._operation_counter += 1

        op = SimultaneousOperation(
            operation_id=f"INT-{self._operation_counter:05d}",
            operation_type=SimultaneousOperationType.INTERSECTING_OPS,
            timestamp=datetime.now(timezone.utc),
            runway1=runway1,
            runway2=runway2,
            aircraft1_callsign=aircraft1_callsign,
            aircraft2_callsign=aircraft2_callsign,
            aircraft1_type=op1_type,
            aircraft2_type=op2_type,
        )

        op.notes.append(f"{runway1}/{runway2} intersection")

        self._record_operation(op)
        return op

    def complete_operation(
        self,
        operation_id: str,
        completed_safely: bool = True,
        notes: Optional[list[str]] = None,
    ) -> Optional[SimultaneousOperation]:
        """
        Mark a simultaneous operation as complete.

        Args:
            operation_id: Operation ID to complete
            completed_safely: Whether operation completed safely
            notes: Additional notes

        Returns:
            Updated operation or None if not found
        """
        for op in reversed(self.operations):
            if op.operation_id == operation_id:
                op.completed_safely = completed_safely
                if notes:
                    op.notes.extend(notes)

                if self.on_simultaneous_end:
                    self.on_simultaneous_end(op)

                if not completed_safely:
                    logger.warning(
                        f"Simultaneous operation {operation_id} completed "
                        f"with safety concern"
                    )

                return op
        return None

    def _record_operation(self, op: SimultaneousOperation) -> None:
        """Record operation and maintain history."""
        self.operations.append(op)

        if len(self.operations) > self.max_history:
            self.operations = self.operations[-self.max_history:]

        if self.on_simultaneous_start:
            self.on_simultaneous_start(op)

        logger.info(
            f"Simultaneous operation logged: {op.operation_id} "
            f"({op.operation_type.name})"
        )

    def get_operations_by_type(
        self,
        op_type: SimultaneousOperationType,
    ) -> list[SimultaneousOperation]:
        """Get operations of a specific type."""
        return [op for op in self.operations if op.operation_type == op_type]

    def get_recent_operations(
        self,
        count: int = 10,
    ) -> list[SimultaneousOperation]:
        """Get most recent operations."""
        return self.operations[-count:]

    def get_statistics(self) -> dict:
        """Get simultaneous operations statistics."""
        by_type = {}
        for op_type in SimultaneousOperationType:
            ops = self.get_operations_by_type(op_type)
            safe_count = sum(1 for op in ops if op.completed_safely)
            by_type[op_type.name] = {
                "count": len(ops),
                "safe": safe_count,
                "safety_rate": (safe_count / len(ops) * 100) if ops else 100.0,
            }

        total = len(self.operations)
        safe_total = sum(1 for op in self.operations if op.completed_safely)

        return {
            "airport": self.airport,
            "total_operations": total,
            "safe_operations": safe_total,
            "overall_safety_rate": (safe_total / total * 100) if total else 100.0,
            "by_type": by_type,
        }


# =============================================================================
# REDUCED RUNWAY SEPARATION (FAA 7110.65 3-10-6)
# =============================================================================


@dataclass
class ReducedRunwaySeparationCriteria:
    """
    Reduced runway separation (RRS) criteria per FAA 7110.65 3-10-6.

    RRS allows reduced separation between arriving aircraft when
    specific criteria are met (e.g., dry runway, certain aircraft types).
    """

    # Runway conditions
    runway_dry: bool = True
    runway_length_ft: int = 10000
    braking_action: str = "GOOD"  # GOOD, FAIR, POOR, NIL

    # Aircraft criteria
    leading_category: Optional[AircraftCategory] = None
    trailing_category: Optional[AircraftCategory] = None
    leading_type: str = ""  # Specific type if needed (e.g., B737)
    trailing_type: str = ""

    # Spacing
    standard_separation_nm: float = 6.0  # Normal same-runway separation
    reduced_separation_nm: float = 4.0  # RRS separation

    @property
    def can_apply_rrs(self) -> bool:
        """Check if RRS can be applied based on criteria."""
        # Must have dry runway with good braking
        if not self.runway_dry or self.braking_action not in ("GOOD", "FAIR"):
            return False

        # Super/Heavy leading cannot use RRS
        if self.leading_category in (AircraftCategory.SUPER, AircraftCategory.HEAVY):
            return False

        return True


@dataclass
class ReducedRunwaySeparationTracker:
    """
    Track reduced runway separation (RRS) applications per FAA 7110.65 3-10-6.
    """

    airport: str

    # RRS applications (callsign -> criteria applied)
    active_rrs: dict[str, ReducedRunwaySeparationCriteria] = field(default_factory=dict)

    # History (callsign, runway, applied_separation, was_safe)
    history: list[tuple[str, str, float, bool]] = field(default_factory=list)

    def check_rrs_eligible(
        self,
        runway: str,
        leading_aircraft: Aircraft,
        trailing_aircraft: Aircraft,
        runway_dry: bool = True,
        braking_action: str = "GOOD",
    ) -> tuple[bool, float, list[str]]:
        """
        Check if reduced runway separation can be applied.

        Args:
            runway: Runway identifier
            leading_aircraft: Aircraft in front
            trailing_aircraft: Aircraft following
            runway_dry: Whether runway is dry
            braking_action: Current braking action report

        Returns:
            Tuple of (can_apply, recommended_separation, notes)
        """
        notes = []

        # Standard separation
        standard_sep = 6.0  # 6000ft = ~1nm for same runway

        # Check basic criteria
        if not runway_dry:
            notes.append("RRS not available - wet runway")
            return False, standard_sep, notes

        if braking_action in ("POOR", "NIL"):
            notes.append(f"RRS not available - braking action {braking_action}")
            return False, standard_sep, notes

        # Check aircraft categories
        if leading_aircraft.category in (AircraftCategory.SUPER, AircraftCategory.HEAVY):
            notes.append(f"RRS not available - {leading_aircraft.category.name} leading")
            return False, standard_sep, notes

        # RRS can be applied
        reduced_sep = 4.0  # Reduced separation
        notes.append(f"RRS eligible: {reduced_sep:.1f}nm separation")

        return True, reduced_sep, notes

    def apply_rrs(
        self,
        callsign: str,
        runway: str,
        separation_nm: float,
        criteria: ReducedRunwaySeparationCriteria,
    ) -> None:
        """
        Record application of reduced runway separation.

        Args:
            callsign: Trailing aircraft callsign
            runway: Runway identifier
            separation_nm: Applied separation
            criteria: RRS criteria used
        """
        self.active_rrs[callsign] = criteria

        logger.info(
            f"RRS applied: {callsign} on {runway} with {separation_nm:.1f}nm separation"
        )

    def complete_rrs(
        self,
        callsign: str,
        runway: str,
        was_safe: bool = True,
    ) -> Optional[ReducedRunwaySeparationCriteria]:
        """
        Complete RRS tracking for an aircraft.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            was_safe: Whether operation completed safely

        Returns:
            Criteria that were applied or None
        """
        criteria = self.active_rrs.pop(callsign, None)
        if criteria:
            self.history.append((
                callsign,
                runway,
                criteria.reduced_separation_nm,
                was_safe,
            ))

            if not was_safe:
                logger.warning(f"RRS safety concern: {callsign} on {runway}")

        return criteria

    def get_statistics(self) -> dict:
        """Get RRS statistics."""
        total = len(self.history)
        safe = sum(1 for _, _, _, s in self.history if s)

        return {
            "airport": self.airport,
            "active_rrs": len(self.active_rrs),
            "total_applications": total,
            "safe_operations": safe,
            "safety_rate": (safe / total * 100) if total else 100.0,
        }


# =============================================================================
# ENHANCED RRS WITH VISUAL REFERENCE (FAA 7110.65 3-10-6)
# =============================================================================


@dataclass
class VisualReferencePoint:
    """
    Visual reference point for Enhanced RRS per FAA 7110.65 3-10-6.

    Tower must have visual reference to specific points on the runway
    to ensure safe application of reduced runway separation.
    """

    name: str  # e.g., "Threshold", "Midpoint", "Intersection A"
    position: Position3D
    runway: str
    distance_from_threshold_ft: int

    # Visibility requirements
    min_visibility_required_sm: float = 1.0


@dataclass
class EnhancedRRSCriteria:
    """
    Enhanced Reduced Runway Separation criteria per FAA 7110.65 3-10-6.

    Extends basic RRS with visual reference point validation
    to ensure tower can observe the runway position.
    """

    # Visual reference requirements
    tower_can_see_reference: bool
    reference_point: Optional[VisualReferencePoint] = None

    # RVR requirements for enhanced RRS
    min_rvr_ft: int = 4000  # Minimum RVR for enhanced RRS
    current_rvr_ft: Optional[int] = None

    def can_apply_enhanced_rrs(self) -> bool:
        """
        Check if enhanced RRS can be applied.

        Per FAA 7110.65 3-10-6, tower must be able to visually
        observe the reference point on the runway.

        Returns:
            True if enhanced RRS is available
        """
        # Must have visual reference
        if not self.tower_can_see_reference:
            return False

        # Must meet RVR requirements
        if self.current_rvr_ft is not None:
            if self.current_rvr_ft < self.min_rvr_ft:
                return False

        return True


# =============================================================================
# TOUCH-AND-GO / STOP-AND-GO HANDLING (FAA 7110.65 3-10-8)
# =============================================================================


class PatternOperationType(Enum):
    """Type of pattern work per FAA 7110.65 3-10-8."""

    TOUCH_AND_GO = auto()  # Landing and immediate takeoff
    STOP_AND_GO = auto()  # Full stop then takeoff on same runway
    LOW_APPROACH = auto()  # Low approach without landing
    OPTION = auto()  # Pilot's choice of above


@dataclass
class PatternOperation:
    """
    Pattern work operation per FAA 7110.65 3-10-8.
    """

    callsign: str
    runway: str
    operation_type: PatternOperationType
    entry_time: datetime
    exit_time: Optional[datetime] = None

    # Runway occupancy tracking
    touch_time: Optional[datetime] = None  # When wheels touched
    go_time: Optional[datetime] = None  # When takeoff roll started

    # Separation
    preceding_callsign: Optional[str] = None
    following_callsign: Optional[str] = None

    @property
    def runway_time_seconds(self) -> Optional[float]:
        """Calculate runway occupancy time."""
        if self.touch_time and self.go_time:
            return (self.go_time - self.touch_time).total_seconds()
        return None


@dataclass
class PatternWorkTracker:
    """
    Track touch-and-go, stop-and-go, and option operations per FAA 7110.65 3-10-8.

    These operations require special separation considerations as the
    aircraft will remain on or near the runway for an extended period.
    """

    airport: str

    # Active pattern operations by runway
    active_operations: dict[str, list[PatternOperation]] = field(default_factory=dict)

    # Completed operations
    completed_operations: list[PatternOperation] = field(default_factory=list)

    # Expected runway times by operation type (seconds)
    EXPECTED_TOUCH_GO_SEC: float = 20.0  # Touch and go runway time
    EXPECTED_STOP_GO_SEC: float = 45.0  # Stop and go runway time
    EXPECTED_OPTION_SEC: float = 30.0  # Average for option

    def start_pattern_operation(
        self,
        callsign: str,
        runway: str,
        operation_type: PatternOperationType,
        preceding_callsign: Optional[str] = None,
    ) -> PatternOperation:
        """
        Start tracking a pattern operation.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier
            operation_type: Type of pattern work
            preceding_callsign: Aircraft ahead in pattern

        Returns:
            PatternOperation record
        """
        op = PatternOperation(
            callsign=callsign,
            runway=runway,
            operation_type=operation_type,
            entry_time=datetime.now(timezone.utc),
            preceding_callsign=preceding_callsign,
        )

        if runway not in self.active_operations:
            self.active_operations[runway] = []
        self.active_operations[runway].append(op)

        logger.info(
            f"Pattern operation started: {callsign} {operation_type.name} "
            f"runway {runway}"
        )

        return op

    def record_touch(
        self,
        callsign: str,
        runway: str,
    ) -> Optional[PatternOperation]:
        """
        Record aircraft touching down.

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier

        Returns:
            Updated operation or None
        """
        op = self._find_active_operation(callsign, runway)
        if op:
            op.touch_time = datetime.now(timezone.utc)
            logger.debug(f"{callsign} touched down on {runway}")
        return op

    def record_go(
        self,
        callsign: str,
        runway: str,
    ) -> Optional[PatternOperation]:
        """
        Record aircraft beginning takeoff roll (go).

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier

        Returns:
            Updated operation or None
        """
        op = self._find_active_operation(callsign, runway)
        if op:
            op.go_time = datetime.now(timezone.utc)
            logger.debug(f"{callsign} beginning go on {runway}")
        return op

    def complete_pattern_operation(
        self,
        callsign: str,
        runway: str,
    ) -> Optional[PatternOperation]:
        """
        Complete a pattern operation (aircraft airborne).

        Args:
            callsign: Aircraft callsign
            runway: Runway identifier

        Returns:
            Completed operation or None
        """
        op = self._find_active_operation(callsign, runway)
        if not op:
            return None

        op.exit_time = datetime.now(timezone.utc)

        # Remove from active
        if runway in self.active_operations:
            self.active_operations[runway] = [
                o for o in self.active_operations[runway]
                if o.callsign != callsign
            ]

        self.completed_operations.append(op)

        runway_time = op.runway_time_seconds
        logger.info(
            f"Pattern operation complete: {callsign} {op.operation_type.name} "
            f"runway {runway}"
            + (f" ({runway_time:.1f}s on runway)" if runway_time else "")
        )

        return op

    def _find_active_operation(
        self,
        callsign: str,
        runway: str,
    ) -> Optional[PatternOperation]:
        """Find an active pattern operation."""
        ops = self.active_operations.get(runway, [])
        for op in ops:
            if op.callsign == callsign:
                return op
        return None

    def get_expected_runway_time(
        self,
        operation_type: PatternOperationType,
    ) -> float:
        """Get expected runway time for an operation type."""
        if operation_type == PatternOperationType.TOUCH_AND_GO:
            return self.EXPECTED_TOUCH_GO_SEC
        elif operation_type == PatternOperationType.STOP_AND_GO:
            return self.EXPECTED_STOP_GO_SEC
        else:
            return self.EXPECTED_OPTION_SEC

    def get_active_on_runway(self, runway: str) -> list[PatternOperation]:
        """Get all active pattern operations on a runway."""
        return self.active_operations.get(runway, [])

    def get_statistics(self) -> dict:
        """Get pattern work statistics."""
        total = len(self.completed_operations)
        by_type = {}

        for op_type in PatternOperationType:
            ops = [
                op for op in self.completed_operations
                if op.operation_type == op_type
            ]
            times = [
                op.runway_time_seconds for op in ops
                if op.runway_time_seconds is not None
            ]
            by_type[op_type.name] = {
                "count": len(ops),
                "avg_runway_time": (sum(times) / len(times)) if times else 0.0,
            }

        return {
            "airport": self.airport,
            "total_operations": total,
            "active_operations": sum(
                len(ops) for ops in self.active_operations.values()
            ),
            "by_type": by_type,
        }


@dataclass
class DepartureMeteringPoint:
    """
    Departure metering point for MIT/MINIT restrictions.

    Per FAA 7110.65 5-4, implements miles-in-trail and minutes-in-trail
    restrictions at departure fixes to manage traffic flow.
    """

    fix: str  # Departure fix identifier (e.g., "MERIT", "GAYEL")

    # Rate restriction
    rate_per_hour: int = 30  # Maximum departures per hour through this fix

    # Spacing restrictions (MIT/MINIT)
    miles_in_trail: Optional[float] = None  # Required MIT spacing in nm
    minutes_in_trail: Optional[float] = None  # Required MINIT spacing

    # Applicable destinations (empty = all destinations)
    destinations: set[str] = field(default_factory=set)

    # SIDs that use this fix (for filtering)
    applicable_sids: set[str] = field(default_factory=set)

    # Last release tracking
    last_release_time: Optional[datetime] = None
    last_release_callsign: Optional[str] = None

    # Restriction status
    active: bool = True

    def get_interval_seconds(self) -> float:
        """Calculate required interval between departures."""
        if self.minutes_in_trail:
            return self.minutes_in_trail * 60

        # Calculate from rate
        if self.rate_per_hour > 0:
            return 3600 / self.rate_per_hour

        return 0.0

    def can_release(self, now: datetime) -> tuple[bool, Optional[timedelta]]:
        """
        Check if a departure can be released through this metering point.

        Args:
            now: Current time

        Returns:
            Tuple of (can_release, delay_required if not)
        """
        if not self.active:
            return True, None

        if not self.last_release_time:
            return True, None

        interval = self.get_interval_seconds()
        if interval <= 0:
            return True, None

        elapsed = (now - self.last_release_time).total_seconds()
        if elapsed >= interval:
            return True, None

        delay = timedelta(seconds=interval - elapsed)
        return False, delay

    def record_release(self, callsign: str, release_time: datetime) -> None:
        """Record a departure release through this metering point."""
        self.last_release_time = release_time
        self.last_release_callsign = callsign

    def __repr__(self) -> str:
        restriction = ""
        if self.minutes_in_trail:
            restriction = f" MINIT {self.minutes_in_trail}"
        elif self.miles_in_trail:
            restriction = f" MIT {self.miles_in_trail}"
        else:
            restriction = f" {self.rate_per_hour}/hr"
        return f"DepartureMeteringPoint({self.fix}{restriction})"


@dataclass
class SIDValidator:
    """
    Validates SID assignments for departures per FAA 7110.65 3-3.

    Ensures departures have valid SID assignments before release,
    validates runway transitions, and provides initial climb parameters.
    """

    available_sids: dict[str, SID] = field(default_factory=dict)

    def validate_sid_for_departure(
        self,
        aircraft: Aircraft,
        runway: str,
        sid_identifier: str,
        airport_icao: Optional[str] = None,
    ) -> SIDValidationResult:
        """
        Validate a SID assignment for a departure.

        Per FAA 7110.65 3-3, departures must have valid procedure assignments.

        Args:
            aircraft: The departing aircraft
            runway: Assigned departure runway
            sid_identifier: Requested SID identifier
            airport_icao: Departure airport ICAO (optional, for validation)

        Returns:
            SIDValidationResult with validation status and parameters
        """
        # Check if SID exists
        sid = self.available_sids.get(sid_identifier)
        if not sid:
            return SIDValidationResult(
                valid=False,
                message=f"SID {sid_identifier} not found in procedure database",
            )

        # Check if SID is for the correct airport (if airport provided)
        if airport_icao and sid.airport_icao != airport_icao:
            return SIDValidationResult(
                valid=False,
                message=f"SID {sid_identifier} is for {sid.airport_icao}, "
                f"not {airport_icao}",
            )

        # Check if runway transition exists
        runway_trans = sid.get_transition(runway)
        if not runway_trans:
            available_runways = [t.name for t in sid.get_runway_transitions()]
            return SIDValidationResult(
                valid=False,
                message=f"SID {sid_identifier} has no transition for runway {runway}. "
                f"Available: {available_runways}",
            )

        # Get initial altitude and heading from runway transition
        initial_alt = self.get_initial_altitude(sid, runway)
        dep_heading = self.get_departure_heading(sid, runway)

        return SIDValidationResult(
            valid=True,
            message=None,
            initial_altitude=initial_alt,
            departure_heading=dep_heading,
            transition_name=runway,
        )

    def get_initial_altitude(self, sid: SID, runway: str) -> Optional[int]:
        """
        Get the initial climb altitude from a SID runway transition.

        Args:
            sid: The SID procedure
            runway: The runway transition name

        Returns:
            Initial altitude constraint in feet, or None
        """
        trans = sid.get_transition(runway)
        if not trans:
            return None

        # Check runway transition legs for altitude constraint
        for leg in trans.legs:
            if leg.altitude_constraint:
                return leg.altitude_constraint.altitude1

        # Check common route for first altitude constraint
        for leg in sid.common_route:
            if leg.altitude_constraint:
                return leg.altitude_constraint.altitude1

        return None

    def get_departure_heading(self, sid: SID, runway: str) -> Optional[float]:
        """
        Get the initial departure heading from a SID runway transition.

        Args:
            sid: The SID procedure
            runway: The runway transition name

        Returns:
            Initial heading in degrees magnetic, or None
        """
        trans = sid.get_transition(runway)
        if not trans:
            return None

        # Check runway transition legs for course (VI, VA, CF legs)
        for leg in trans.legs:
            if leg.course is not None:
                return leg.course

        return None

    def get_available_sids_for_runway(
        self, airport: str, runway: str
    ) -> list[str]:
        """
        Get list of SIDs available for a specific runway.

        Args:
            airport: Airport ICAO code
            runway: Runway identifier

        Returns:
            List of SID identifiers with valid runway transitions
        """
        available = []
        for sid_id, sid in self.available_sids.items():
            if sid.airport_icao != airport:
                continue
            if sid.get_transition(runway):
                available.append(sid_id)
        return available

    def suggest_sid_for_destination(
        self,
        airport: str,
        runway: str,
        destination: Optional[str] = None,
        route_fixes: Optional[list[str]] = None,
    ) -> Optional[str]:
        """
        Suggest an appropriate SID based on destination/route.

        Args:
            airport: Departure airport ICAO
            runway: Departure runway
            destination: Destination airport (optional)
            route_fixes: List of route fixes (optional)

        Returns:
            Suggested SID identifier or None
        """
        available = self.get_available_sids_for_runway(airport, runway)
        if not available:
            return None

        if not route_fixes:
            # Return first available if no route context
            return available[0]

        # Try to match SID departure end to route
        for sid_id in available:
            sid = self.available_sids[sid_id]
            dep_end = sid.departure_end
            if dep_end and dep_end in route_fixes:
                return sid_id

        # Return first available as fallback
        return available[0]


class ArrivalSequencer:
    """
    Manages arrival sequencing for an airport.

    Handles:
    - Final approach sequencing (FCFS with priority)
    - Wake turbulence spacing
    - Runway assignment
    - Holding pattern management
    - Delay absorption
    """

    def __init__(
        self,
        airport_icao: str,
        runways: list[str],
        separation_manager: Optional[SeparationManager] = None,
        fuel_priority_manager: Optional[FuelAwarePriorityManager] = None,
    ):
        """
        Initialize arrival sequencer.

        Args:
            airport_icao: Airport ICAO code
            runways: List of available arrival runways
            separation_manager: Separation manager for wake turbulence
            fuel_priority_manager: Manager for fuel-based priority handling
        """
        self.airport = airport_icao
        self.runways = runways
        self.separation_manager = separation_manager or SeparationManager()
        self.fuel_priority_manager = fuel_priority_manager or create_fuel_priority_manager()

        # Sequence by runway
        self._sequences: dict[str, list[SequenceEntry]] = {
            rwy: [] for rwy in runways
        }

        # Aircraft lookup
        self._entries: dict[str, SequenceEntry] = {}

        # Runway capacities
        self._runway_capacity: dict[str, RunwayCapacity] = {
            rwy: RunwayCapacity(runway=rwy) for rwy in runways
        }

        # Metering points
        self._metering_points: dict[str, MeteringPoint] = {}

        # Global sequence counter
        self._sequence_counter = 0

    def _get_fuel_priority(
        self,
        aircraft: Aircraft,
        time_to_dest_min: float = 30.0,
    ) -> tuple[SequencePriority, Optional[FuelPriorityState]]:
        """
        Determine sequence priority based on fuel state.

        Integrates fuel monitoring with arrival sequencing to ensure
        aircraft with critical fuel situations receive appropriate priority.

        Args:
            aircraft: Aircraft to evaluate
            time_to_dest_min: Estimated time to destination in minutes

        Returns:
            Tuple of (SequencePriority, FuelPriorityState or None)
        """
        # Check if aircraft has tactical fuel monitor
        if not aircraft.tactical_fuel_monitor:
            return SequencePriority.SCHEDULED, None

        # Get fuel flow rate (estimate if not available)
        fuel_flow = 5000.0  # Default for narrow-body
        if hasattr(aircraft.state, 'fuel_flow_lbs_hr') and aircraft.state.fuel_flow_lbs_hr:
            fuel_flow = aircraft.state.fuel_flow_lbs_hr

        # Calculate priority using fuel priority manager
        reserve_fuel = aircraft.tactical_fuel_monitor.thresholds.bingo_fuel_lbs
        fuel_state = self.fuel_priority_manager.calculate_priority(
            callsign=aircraft.callsign,
            fuel_remaining_lbs=aircraft.state.fuel_remaining,
            fuel_flow_lbs_hr=fuel_flow,
            reserve_fuel_lbs=reserve_fuel,
            time_to_dest_min=time_to_dest_min,
        )

        # Map fuel priority to sequence priority
        priority_map = {
            FuelPriorityLevel.FUEL_EMERGENCY: SequencePriority.EMERGENCY,
            FuelPriorityLevel.MINIMUM_FUEL: SequencePriority.FUEL_CRITICAL,
            FuelPriorityLevel.MONITOR: SequencePriority.SCHEDULED,
            FuelPriorityLevel.NORMAL: SequencePriority.SCHEDULED,
        }

        return priority_map.get(fuel_state.priority_level, SequencePriority.SCHEDULED), fuel_state

    def add_arrival(
        self,
        aircraft: Aircraft,
        runway: Optional[str] = None,
        estimated_arrival: Optional[datetime] = None,
        priority: SequencePriority = SequencePriority.SCHEDULED,
    ) -> SequenceEntry:
        """
        Add an aircraft to the arrival sequence.

        Args:
            aircraft: Aircraft to sequence
            runway: Preferred runway (or auto-assign)
            estimated_arrival: Estimated arrival time
            priority: Sequence priority

        Returns:
            SequenceEntry for the aircraft
        """
        # Auto-assign runway if not specified
        if runway is None:
            runway = self._assign_runway(aircraft)

        # Check fuel-based priority (may override provided priority)
        fuel_priority, fuel_state = self._get_fuel_priority(aircraft)
        if fuel_priority.value < priority.value:
            # Fuel priority is higher (lower value = higher priority)
            logger.info(
                f"{aircraft.callsign} priority elevated to {fuel_priority.name} "
                f"due to fuel state: {fuel_state.reason if fuel_state else 'unknown'}"
            )
            priority = fuel_priority

        # Create entry
        self._sequence_counter += 1
        entry = SequenceEntry(
            callsign=aircraft.callsign,
            aircraft=aircraft,
            sequence_number=self._sequence_counter,
            runway=runway,
            estimated_time=estimated_arrival,
            priority=priority,
            status=SequenceStatus.PENDING,
        )

        # Calculate spacing requirement
        preceding = self._get_preceding(runway)
        if preceding:
            entry.preceding_callsign = preceding.callsign
            entry.spacing_nm = self._calculate_spacing(preceding.aircraft, aircraft)
            entry.spacing_sec = entry.spacing_nm * 3600 / 150  # Assume 150kt final

        # Add to sequence
        self._sequences[runway].append(entry)
        self._entries[aircraft.callsign] = entry
        entry.status = SequenceStatus.SEQUENCED

        # Re-sort by priority and ETA
        self._sort_sequence(runway)

        logger.info(
            f"Added {aircraft.callsign} to {self.airport} arrival sequence "
            f"runway {runway}, position {self._get_position(entry)}"
        )

        return entry

    def _assign_runway(self, aircraft: Aircraft) -> str:
        """Assign optimal runway for an aircraft."""
        if len(self.runways) == 1:
            return self.runways[0]

        # Find runway with least delay
        best_runway = self.runways[0]
        min_delay = float('inf')

        for rwy in self.runways:
            queue_length = len(self._sequences[rwy])
            # Estimate delay based on queue
            delay = queue_length * 90  # ~90 sec per aircraft

            if delay < min_delay:
                min_delay = delay
                best_runway = rwy

        return best_runway

    def _get_preceding(self, runway: str) -> Optional[SequenceEntry]:
        """Get the preceding aircraft in sequence."""
        seq = self._sequences.get(runway, [])
        if seq:
            return seq[-1]
        return None

    def _calculate_spacing(
        self,
        leading: Aircraft,
        trailing: Aircraft,
    ) -> float:
        """Calculate required spacing between aircraft."""
        # Base radar separation
        base_spacing = 3.0  # Terminal radar minimum

        # Wake turbulence
        wake_spacing = WAKE_SEPARATION_MATRIX.get(
            (leading.category, trailing.category), 0.0
        )

        return max(base_spacing, wake_spacing)

    def _sort_sequence(self, runway: str) -> None:
        """Sort the sequence by priority and ETA."""
        seq = self._sequences.get(runway, [])

        # Sort by priority (emergency first), then ETA
        seq.sort(key=lambda e: (
            e.priority.value,
            e.estimated_time or datetime.max,
        ))

        # Reassign sequence numbers
        for i, entry in enumerate(seq):
            entry.sequence_number = i + 1

    def _get_position(self, entry: SequenceEntry) -> int:
        """Get position in sequence for an entry."""
        runway = entry.runway
        if runway:
            seq = self._sequences.get(runway, [])
            try:
                return seq.index(entry) + 1
            except ValueError:
                pass
        return 0

    def update_position(
        self,
        callsign: str,
        position: Position3D,
        groundspeed: float,
    ) -> Optional[SequenceEntry]:
        """
        Update aircraft position and recalculate sequence.

        Args:
            callsign: Aircraft callsign
            position: Current position
            groundspeed: Current groundspeed in knots

        Returns:
            Updated SequenceEntry or None
        """
        entry = self._entries.get(callsign)
        if not entry:
            return None

        # Update ETA if we have distance info
        # This would normally use runway threshold position
        # Simplified here

        return entry

    def get_sequence(self, runway: Optional[str] = None) -> list[SequenceEntry]:
        """Get the current sequence for a runway or all runways."""
        if runway:
            return list(self._sequences.get(runway, []))

        # Combine all sequences
        all_entries = []
        for seq in self._sequences.values():
            all_entries.extend(seq)

        all_entries.sort(key=lambda e: (
            e.priority.value,
            e.estimated_time or datetime.max,
        ))

        return all_entries

    def get_entry(self, callsign: str) -> Optional[SequenceEntry]:
        """Get sequence entry for an aircraft."""
        return self._entries.get(callsign)

    def clear_for_approach(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as cleared for approach."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.CLEARED
            logger.info(f"{callsign} cleared for approach runway {entry.runway}")
        return entry

    def mark_landed(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as landed."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.COMPLETED
            entry.actual_time = datetime.now(timezone.utc)

            # Update runway capacity
            if entry.runway:
                cap = self._runway_capacity.get(entry.runway)
                if cap:
                    cap.last_arrival_time = entry.actual_time

            # Remove from active sequence
            if entry.runway and entry in self._sequences.get(entry.runway, []):
                self._sequences[entry.runway].remove(entry)

            logger.info(f"{callsign} landed runway {entry.runway}")

        return entry

    def hold_aircraft(
        self,
        callsign: str,
        holding_fix: str,
        expect_approach_time: Optional[datetime] = None,
        reason: str = "",
        efc_minutes: Optional[float] = None,
    ) -> Optional[SequenceEntry]:
        """
        Put aircraft in holding pattern.

        Per FAA Order 7110.65:
            - Advise pilots of delay reason when known
            - Provide expect approach/further clearance time when possible

        Args:
            callsign: Aircraft callsign
            holding_fix: Fix/waypoint for holding
            expect_approach_time: Expected approach time (datetime)
            reason: Reason for hold (traffic, flow control, weather, etc.)
            efc_minutes: Expect further clearance in N minutes (alternative to EAT)

        Returns:
            SequenceEntry if aircraft found, None otherwise
        """
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.HOLDING
            entry.holding_fix = holding_fix
            entry.holding_pattern_entries = 0

            # Set expect time from EAT or EFC
            if expect_approach_time:
                entry.estimated_time = expect_approach_time
            elif efc_minutes is not None:
                entry.estimated_time = datetime.now(timezone.utc) + timedelta(
                    minutes=efc_minutes
                )

            # Log with FAA-compliant detail
            efc_str = ""
            if entry.estimated_time:
                efc_str = f", EFC {entry.estimated_time.strftime('%H%M')}Z"

            reason_str = f" ({reason})" if reason else ""
            logger.info(f"{callsign} holding at {holding_fix}{reason_str}{efc_str}")

        return entry

    def remove_from_sequence(self, callsign: str) -> Optional[SequenceEntry]:
        """Remove aircraft from sequence (go-around, divert, etc)."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.CANCELLED
            if entry.runway and entry in self._sequences.get(entry.runway, []):
                self._sequences[entry.runway].remove(entry)
            del self._entries[callsign]
            logger.info(f"{callsign} removed from sequence")
        return entry

    def get_delay(self, callsign: str) -> float:
        """Get estimated delay in minutes for an aircraft."""
        entry = self._entries.get(callsign)
        if not entry:
            return 0.0

        if not entry.estimated_time or not entry.scheduled_time:
            return 0.0

        delta = entry.estimated_time - entry.scheduled_time
        return delta.total_seconds() / 60

    def get_statistics(self) -> dict:
        """Get sequencing statistics."""
        total_arrivals = sum(len(s) for s in self._sequences.values())
        by_runway = {rwy: len(seq) for rwy, seq in self._sequences.items()}
        holding = sum(
            1 for e in self._entries.values()
            if e.status == SequenceStatus.HOLDING
        )

        return {
            "airport": self.airport,
            "total_in_sequence": total_arrivals,
            "by_runway": by_runway,
            "holding": holding,
        }


class DepartureSequencer:
    """
    Manages departure sequencing for an airport.

    Handles:
    - Departure release coordination
    - Wake turbulence intervals
    - EDCT/slot compliance
    - Runway assignment
    - Taxi sequencing
    """

    def __init__(
        self,
        airport_icao: str,
        runways: list[str],
        separation_manager: Optional[SeparationManager] = None,
        sid_validator: Optional[SIDValidator] = None,
        fuel_priority_manager: Optional[FuelAwarePriorityManager] = None,
    ):
        """
        Initialize departure sequencer.

        Args:
            airport_icao: Airport ICAO code
            runways: List of available departure runways
            separation_manager: Separation manager for wake turbulence
            sid_validator: SID validator for procedure validation (Phase 1)
            fuel_priority_manager: Manager for fuel-based priority handling
        """
        self.airport = airport_icao
        self.runways = runways
        self.separation_manager = separation_manager or SeparationManager()
        self._sid_validator = sid_validator
        self.fuel_priority_manager = fuel_priority_manager or create_fuel_priority_manager()

        # Departure queue by runway
        self._queues: dict[str, deque[SequenceEntry]] = {
            rwy: deque() for rwy in runways
        }

        # Aircraft lookup
        self._entries: dict[str, SequenceEntry] = {}

        # Runway state
        self._runway_capacity: dict[str, RunwayCapacity] = {
            rwy: RunwayCapacity(runway=rwy) for rwy in runways
        }

        # Sequence counter
        self._sequence_counter = 0

        # Release hold (ground stop)
        self._ground_stop = False
        self._ground_stop_destinations: set[str] = set()

        # Departure metering points (Phase 2: MIT/MINIT per 7110.65 5-4)
        self._departure_metering_points: dict[str, DepartureMeteringPoint] = {}

        # Mixed-mode coordinator (Phase 3: 7110.65 3-8-8 departure-arrival coordination)
        self._mixed_mode_coordinator: Optional[MixedModeCoordinator] = None

        # LUAW tracker (7110.65 3-9-4)
        self._luaw_tracker = LUAWTracker(airport=airport_icao)

        # Closed runways (7110.65 3-3-1)
        self._closed_runways: set[str] = set()

    def set_mixed_mode_coordinator(
        self,
        coordinator: MixedModeCoordinator,
    ) -> None:
        """
        Set up mixed-mode coordination for departure-arrival separation.

        Per FAA 7110.65 3-8-8.

        Args:
            coordinator: MixedModeCoordinator instance
        """
        self._mixed_mode_coordinator = coordinator
        logger.info(
            f"{self.airport} mixed-mode coordinator configured "
            f"with {len(coordinator.intersecting_runways)} intersecting runway pairs"
        )

    def check_departure_arrival_separation(
        self,
        entry: SequenceEntry,
        now: datetime,
        pending_arrivals: Optional[list[tuple[str, datetime, AircraftCategory]]] = None,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check departure-arrival separation per 7110.65 3-8-8.

        Args:
            entry: Departure sequence entry
            now: Current time
            pending_arrivals: List of (callsign, eta, category) for pending arrivals

        Returns:
            Tuple of (can_release, reason, delay)
        """
        if not self._mixed_mode_coordinator or not entry.runway:
            return True, None, None

        return self._mixed_mode_coordinator.can_release_departure(
            runway=entry.runway,
            category=entry.aircraft.category,
            now=now,
            pending_arrivals=pending_arrivals,
        )

    def set_sid_validator(self, validator: SIDValidator) -> None:
        """Set the SID validator for departure procedures."""
        self._sid_validator = validator
        logger.info(f"{self.airport} SID validator configured with {len(validator.available_sids)} SIDs")

    def set_departure_metering(
        self,
        fix: str,
        rate_per_hour: Optional[int] = None,
        miles_in_trail: Optional[float] = None,
        minutes_in_trail: Optional[float] = None,
        destinations: Optional[set[str]] = None,
        applicable_sids: Optional[set[str]] = None,
    ) -> DepartureMeteringPoint:
        """
        Set departure metering restriction at a fix.

        Per FAA 7110.65 5-4, implements MIT/MINIT restrictions.

        Args:
            fix: Departure fix identifier
            rate_per_hour: Maximum departures per hour
            miles_in_trail: MIT spacing in nautical miles
            minutes_in_trail: MINIT spacing in minutes
            destinations: Affected destinations (None = all)
            applicable_sids: SIDs that use this fix (None = all)

        Returns:
            DepartureMeteringPoint created
        """
        point = DepartureMeteringPoint(
            fix=fix,
            rate_per_hour=rate_per_hour or 30,
            miles_in_trail=miles_in_trail,
            minutes_in_trail=minutes_in_trail,
            destinations=destinations or set(),
            applicable_sids=applicable_sids or set(),
        )
        self._departure_metering_points[fix] = point

        restriction_str = ""
        if minutes_in_trail:
            restriction_str = f"MINIT {minutes_in_trail}"
        elif miles_in_trail:
            restriction_str = f"MIT {miles_in_trail}nm"
        else:
            restriction_str = f"{rate_per_hour or 30}/hr"

        logger.info(f"{self.airport} departure metering at {fix}: {restriction_str}")
        return point

    def remove_departure_metering(self, fix: str) -> bool:
        """
        Remove departure metering restriction at a fix.

        Args:
            fix: Departure fix identifier

        Returns:
            True if removed, False if not found
        """
        if fix in self._departure_metering_points:
            del self._departure_metering_points[fix]
            logger.info(f"{self.airport} departure metering lifted at {fix}")
            return True
        return False

    def check_departure_metering(
        self,
        entry: SequenceEntry,
        now: datetime,
    ) -> tuple[bool, Optional[str], Optional[timedelta]]:
        """
        Check if departure can proceed per metering constraints.

        Args:
            entry: Departure sequence entry
            now: Current time

        Returns:
            Tuple of (can_release, blocking_fix, delay_required)
        """
        if not self._departure_metering_points:
            return True, None, None

        # Get SID departure end (the fix to check)
        sid_fix = None
        if entry.sid_identifier and self._sid_validator:
            sid = self._sid_validator.available_sids.get(entry.sid_identifier)
            if sid:
                sid_fix = sid.departure_end

        # Check each metering point
        for fix, point in self._departure_metering_points.items():
            # Skip if point specifies SIDs and this SID doesn't match
            if point.applicable_sids and entry.sid_identifier:
                if entry.sid_identifier not in point.applicable_sids:
                    continue

            # Skip if SID fix doesn't match this metering point
            if sid_fix and sid_fix != fix:
                continue

            # Check destination restriction
            if point.destinations:
                dest = None
                if entry.aircraft.flight_plan_id:
                    # Would need to look up destination from flight plan
                    pass
                # If we can't determine destination, apply restriction
                # to be safe

            # Check if can release
            can_release, delay = point.can_release(now)
            if not can_release:
                return False, fix, delay

        return True, None, None

    def get_departure_metering_status(self) -> dict[str, dict]:
        """Get status of all departure metering points."""
        return {
            fix: {
                "fix": point.fix,
                "rate_per_hour": point.rate_per_hour,
                "miles_in_trail": point.miles_in_trail,
                "minutes_in_trail": point.minutes_in_trail,
                "active": point.active,
                "last_release": point.last_release_callsign,
                "last_release_time": point.last_release_time,
            }
            for fix, point in self._departure_metering_points.items()
        }

    def add_departure(
        self,
        aircraft: Aircraft,
        runway: Optional[str] = None,
        scheduled_departure: Optional[datetime] = None,
        edct: Optional[datetime] = None,  # Expected Departure Clearance Time
        priority: SequencePriority = SequencePriority.SCHEDULED,
        sid_identifier: Optional[str] = None,
    ) -> tuple[SequenceEntry, Optional[str]]:
        """
        Add an aircraft to the departure queue with SID validation.

        Per FAA 7110.65 3-3, validates SID assignment before adding to queue.

        Args:
            aircraft: Aircraft to add
            runway: Assigned departure runway
            scheduled_departure: Scheduled departure time
            edct: Flow control slot time
            priority: Priority level
            sid_identifier: SID procedure to assign (validated if validator configured)

        Returns:
            Tuple of (SequenceEntry, error_message or None)
        """
        if runway is None:
            runway = self._assign_runway(aircraft)

        # SID validation (Phase 1: FAA 7110.65 3-3 compliance)
        sid_transition: Optional[str] = None
        initial_altitude: Optional[int] = None
        departure_heading: Optional[float] = None
        sid_error: Optional[str] = None

        if sid_identifier and self._sid_validator:
            validation = self._sid_validator.validate_sid_for_departure(
                aircraft, runway, sid_identifier, airport_icao=self.airport
            )
            if not validation.valid:
                sid_error = validation.message
                logger.warning(
                    f"{aircraft.callsign} SID validation failed: {validation.message}"
                )
            else:
                sid_transition = validation.transition_name
                initial_altitude = validation.initial_altitude
                departure_heading = validation.departure_heading
                logger.debug(
                    f"{aircraft.callsign} SID {sid_identifier} validated: "
                    f"alt={initial_altitude}, hdg={departure_heading}"
                )
        elif sid_identifier and not self._sid_validator:
            # No validator configured, accept SID without validation
            logger.debug(
                f"{aircraft.callsign} SID {sid_identifier} accepted (no validator)"
            )

        self._sequence_counter += 1
        entry = SequenceEntry(
            callsign=aircraft.callsign,
            aircraft=aircraft,
            sequence_number=self._sequence_counter,
            runway=runway,
            scheduled_time=scheduled_departure,
            slot_time=edct,
            edct=edct,  # Phase 6: Explicit EDCT for compliance tracking
            priority=priority,
            status=SequenceStatus.PENDING,
            # SID fields
            sid_identifier=sid_identifier if not sid_error else None,
            sid_transition=sid_transition,
            initial_altitude=initial_altitude,
            departure_heading=departure_heading,
        )

        # Calculate spacing
        preceding = self._get_preceding(runway)
        if preceding:
            entry.preceding_callsign = preceding.callsign
            entry.spacing_sec = self._calculate_interval(
                preceding.aircraft, aircraft
            )

        # Add to queue
        self._queues[runway].append(entry)
        self._entries[aircraft.callsign] = entry
        entry.status = SequenceStatus.SEQUENCED

        sid_info = f" SID {sid_identifier}" if sid_identifier and not sid_error else ""
        logger.info(
            f"Added {aircraft.callsign} to {self.airport} departure queue "
            f"runway {runway}{sid_info}"
        )

        return entry, sid_error

    def get_departure_clearance(self, callsign: str) -> Optional[dict]:
        """
        Get departure clearance information for an aircraft.

        Returns clearance data including SID, initial altitude, and heading
        per FAA 7110.65 3-3.

        Args:
            callsign: Aircraft callsign

        Returns:
            Dictionary with clearance information or None if not found
        """
        entry = self._entries.get(callsign)
        if not entry:
            return None

        return {
            "callsign": callsign,
            "runway": entry.runway,
            "sid": entry.sid_identifier,
            "sid_transition": entry.sid_transition,
            "initial_altitude": entry.initial_altitude,
            "departure_heading": entry.departure_heading,
            "squawk": None,  # To be assigned by clearance delivery
            "departure_frequency": None,  # To be assigned by clearance delivery
        }

    def _assign_runway(self, aircraft: Aircraft) -> str:
        """Assign optimal departure runway."""
        if len(self.runways) == 1:
            return self.runways[0]

        # Find runway with shortest queue
        best = self.runways[0]
        min_queue = len(self._queues.get(best, []))

        for rwy in self.runways[1:]:
            queue_len = len(self._queues.get(rwy, []))
            if queue_len < min_queue:
                min_queue = queue_len
                best = rwy

        return best

    def _get_preceding(self, runway: str) -> Optional[SequenceEntry]:
        """Get preceding aircraft in queue."""
        queue = self._queues.get(runway)
        if queue:
            return queue[-1]
        return None

    def _calculate_interval(
        self,
        leading: Aircraft,
        trailing: Aircraft,
    ) -> float:
        """Calculate required departure interval in seconds."""
        # Get wake turbulence interval
        wake_interval = WAKE_DEPARTURE_INTERVALS.get(
            (leading.category, trailing.category), 0
        )

        # Minimum departure interval
        min_interval = 60  # 1 minute minimum

        return max(min_interval, wake_interval)

    def get_next_release(self, runway: str) -> Optional[SequenceEntry]:
        """
        Get the next aircraft cleared for release.

        Considers wake turbulence intervals, slot times, and departure metering.
        Per FAA 7110.65 5-4 (MIT/MINIT).
        """
        queue = self._queues.get(runway)
        if not queue:
            return None

        now = datetime.now(timezone.utc)
        capacity = self._runway_capacity.get(runway)

        for entry in queue:
            # Check ground stop
            if self._ground_stop:
                # If no specific destinations, block all
                if not self._ground_stop_destinations:
                    continue
                # If specific destinations set, block conservatively
                # (would need flight plan lookup for proper destination check)
                # For now, block all departures when destination-specific ground stop
                # is active - this is conservative but safe
                continue

            # Check EDCT
            if entry.slot_time and now < entry.slot_time:
                continue

            # Check wake interval
            if capacity and capacity.last_departure_time:
                interval = (now - capacity.last_departure_time).total_seconds()
                if interval < entry.spacing_sec:
                    continue

            # Check departure metering (Phase 2: 7110.65 5-4)
            can_release, blocking_fix, delay = self.check_departure_metering(entry, now)
            if not can_release:
                logger.debug(
                    f"{entry.callsign} held for metering at {blocking_fix}, "
                    f"delay {delay}"
                )
                continue

            # Check departure-arrival separation (Phase 3: 7110.65 3-8-8)
            can_release, reason, delay = self.check_departure_arrival_separation(
                entry, now
            )
            if not can_release:
                logger.debug(
                    f"{entry.callsign} held for dep-arr separation: {reason}, "
                    f"delay {delay}"
                )
                continue

            return entry

        return None

    def release_departure(self, callsign: str) -> Optional[SequenceEntry]:
        """Release aircraft for departure."""
        entry = self._entries.get(callsign)
        if not entry:
            return None

        entry.status = SequenceStatus.CLEARED
        entry.estimated_time = datetime.now(timezone.utc)

        logger.info(f"{callsign} released for departure runway {entry.runway}")
        return entry

    def mark_airborne(self, callsign: str) -> Optional[SequenceEntry]:
        """Mark aircraft as airborne and update metering points."""
        entry = self._entries.get(callsign)
        if not entry:
            return None

        entry.status = SequenceStatus.COMPLETED
        entry.actual_time = datetime.now(timezone.utc)

        # Update runway state
        if entry.runway:
            cap = self._runway_capacity.get(entry.runway)
            if cap:
                cap.last_departure_time = entry.actual_time

            # Remove from queue
            queue = self._queues.get(entry.runway)
            if queue and entry in queue:
                queue.remove(entry)

        # Update departure metering points (Phase 2: record releases)
        if entry.sid_identifier and self._sid_validator:
            sid = self._sid_validator.available_sids.get(entry.sid_identifier)
            if sid and sid.departure_end:
                metering_point = self._departure_metering_points.get(sid.departure_end)
                if metering_point:
                    metering_point.record_release(callsign, entry.actual_time)
                    logger.debug(
                        f"{callsign} release recorded at metering point {sid.departure_end}"
                    )

        # Record in mixed-mode coordinator (Phase 3: 7110.65 3-8-8)
        if self._mixed_mode_coordinator and entry.runway:
            self._mixed_mode_coordinator.record_operation(
                callsign=callsign,
                operation_type=OperationType.DEPARTURE,
                runway=entry.runway,
                category=entry.aircraft.category,
                time=entry.actual_time,
            )

        logger.info(f"{callsign} airborne from runway {entry.runway}")
        return entry

    def cancel_departure(self, callsign: str) -> Optional[SequenceEntry]:
        """Cancel a departure."""
        entry = self._entries.get(callsign)
        if entry:
            entry.status = SequenceStatus.CANCELLED
            if entry.runway:
                queue = self._queues.get(entry.runway)
                if queue and entry in queue:
                    queue.remove(entry)
            del self._entries[callsign]
            logger.info(f"{callsign} departure cancelled")
        return entry

    def set_ground_stop(
        self,
        active: bool,
        destinations: Optional[set[str]] = None,
    ) -> None:
        """
        Set ground stop status.

        Args:
            active: Whether ground stop is active
            destinations: Affected destinations (None = all)
        """
        self._ground_stop = active
        self._ground_stop_destinations = destinations or set()

        if active:
            logger.warning(
                f"Ground stop active for {self.airport}"
                + (f" to {destinations}" if destinations else "")
            )
        else:
            logger.info(f"Ground stop lifted for {self.airport}")

    def get_queue(self, runway: Optional[str] = None) -> list[SequenceEntry]:
        """Get departure queue for a runway or all runways."""
        if runway:
            return list(self._queues.get(runway, []))

        # Combine all queues
        all_entries = []
        for queue in self._queues.values():
            all_entries.extend(queue)

        return sorted(all_entries, key=lambda e: e.sequence_number)

    def get_entry(self, callsign: str) -> Optional[SequenceEntry]:
        """Get sequence entry for an aircraft."""
        return self._entries.get(callsign)

    # =========================================================================
    # Phase 6: Enhanced EDCT Compliance (FAA 7110.65 5-7)
    # =========================================================================

    def check_edct_compliance(
        self,
        callsign: str,
        now: Optional[datetime] = None,
    ) -> tuple[str, Optional[timedelta]]:
        """
        Check EDCT compliance status for a departure.

        Per FAA 7110.65 5-7, departures must occur within +/- 5 minutes
        of the assigned EDCT.

        Args:
            callsign: Aircraft callsign.
            now: Current time (uses current if None).

        Returns:
            Tuple of (status, time_delta).
            - status: "PENDING", "IN_WINDOW", "EARLY", "LATE", "MISSED"
            - time_delta: Time remaining/past relative to window.
        """
        if now is None:
            now = datetime.now()

        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return "NO_EDCT", None

        # Check if already completed (departed)
        if entry.status == SequenceStatus.COMPLETED:
            return "DEPARTED", None

        edct = entry.edct

        # Calculate window boundaries (+/- 5 minutes per 7110.65)
        window_start = edct - timedelta(minutes=5)
        window_end = edct + timedelta(minutes=5)

        if now < window_start:
            # Before window
            time_to_window = window_start - now
            return "EARLY", time_to_window
        elif now <= window_end:
            # In window
            time_remaining = window_end - now
            return "IN_WINDOW", time_remaining
        else:
            # Past window
            time_past = now - window_end
            # Check for slot reversion (typically 25 mins after EDCT)
            reversion_time = edct + timedelta(minutes=25)
            if now > reversion_time:
                return "MISSED", time_past
            return "LATE", time_past

    def get_pushback_recommendation(
        self,
        callsign: str,
        taxi_time_minutes: float = 20.0,
        startup_time_minutes: float = 10.0,
    ) -> Optional[datetime]:
        """
        Calculate recommended pushback time to meet EDCT.

        Args:
            callsign: Aircraft callsign.
            taxi_time_minutes: Expected taxi time.
            startup_time_minutes: Engine start time.

        Returns:
            Recommended pushback time, or None if no EDCT.
        """
        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return None

        # Pushback time = EDCT - taxi time - startup time
        total_pre_departure = taxi_time_minutes + startup_time_minutes
        pushback_time = entry.edct - timedelta(minutes=total_pre_departure)

        return pushback_time

    def get_edct_briefing(
        self,
        callsign: str,
        taxi_time_minutes: float = 20.0,
    ) -> Optional[dict]:
        """
        Get complete EDCT briefing for a departure.

        Args:
            callsign: Aircraft callsign.
            taxi_time_minutes: Expected taxi time.

        Returns:
            Dict with EDCT briefing info, or None if no EDCT.
        """
        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return None

        now = datetime.now()
        pushback = self.get_pushback_recommendation(callsign, taxi_time_minutes)
        status, time_delta = self.check_edct_compliance(callsign, now)

        return {
            "callsign": callsign,
            "edct": entry.edct,
            "pushback_recommendation": pushback,
            "compliance_window": {
                "start": entry.edct - timedelta(minutes=5),
                "end": entry.edct + timedelta(minutes=5),
            },
            "current_status": status,
            "time_delta_minutes": time_delta.total_seconds() / 60 if time_delta else None,
            "taxi_time_minutes": taxi_time_minutes,
            "reversion_time": entry.edct + timedelta(minutes=25),
        }

    def handle_slot_reversion(
        self,
        callsign: str,
        now: Optional[datetime] = None,
    ) -> Optional[str]:
        """
        Handle EDCT slot reversion (forfeiture).

        Per FAA 7110.65 5-7, if a flight fails to depart within
        a reasonable time after EDCT, the slot may be reverted
        and assigned to another flight.

        Args:
            callsign: Aircraft callsign.
            now: Current time.

        Returns:
            Message describing the reversion action, or None.
        """
        if now is None:
            now = datetime.now()

        entry = self._entries.get(callsign)
        if not entry or not entry.edct:
            return None

        # Check if already completed (departed)
        if entry.status == SequenceStatus.COMPLETED:
            return None

        # Calculate reversion time (25 minutes after EDCT per typical policy)
        reversion_time = entry.edct + timedelta(minutes=25)

        if now > reversion_time:
            # Mark the slot as reverted
            original_edct = entry.edct
            entry.edct = None

            # Log the reversion
            logger.warning(
                f"EDCT slot reverted for {callsign}: "
                f"original EDCT was {original_edct.strftime('%H%MZ')}"
            )

            return (
                f"EDCT slot for {callsign} has been reverted. "
                f"Original EDCT: {original_edct.strftime('%H%MZ')}. "
                f"Flight must request new slot."
            )

        return None

    def check_all_slot_reversions(
        self,
        now: Optional[datetime] = None,
    ) -> list[str]:
        """
        Check and process all potential slot reversions.

        Args:
            now: Current time.

        Returns:
            List of messages for reverted slots.
        """
        if now is None:
            now = datetime.now()

        messages = []
        for callsign in list(self._entries.keys()):
            msg = self.handle_slot_reversion(callsign, now)
            if msg:
                messages.append(msg)

        return messages

    def get_edct_queue_status(self) -> dict:
        """
        Get EDCT status for all departures in queue.

        Returns:
            Dict with EDCT queue statistics.
        """
        now = datetime.now()
        stats = {
            "total_with_edct": 0,
            "pending": 0,
            "in_window": 0,
            "early": 0,
            "late": 0,
            "missed": 0,
            "no_edct": 0,
        }

        for callsign, entry in self._entries.items():
            if entry.status == SequenceStatus.COMPLETED:
                continue

            if not entry.edct:
                stats["no_edct"] += 1
                continue

            stats["total_with_edct"] += 1
            status, _ = self.check_edct_compliance(callsign, now)

            if status == "IN_WINDOW":
                stats["in_window"] += 1
            elif status == "EARLY":
                stats["early"] += 1
            elif status == "PENDING":
                stats["pending"] += 1
            elif status == "LATE":
                stats["late"] += 1
            elif status == "MISSED":
                stats["missed"] += 1

        return stats

    def get_statistics(self) -> dict:
        """Get departure queue statistics."""
        total = sum(len(q) for q in self._queues.values())
        by_runway = {rwy: len(q) for rwy, q in self._queues.items()}

        return {
            "airport": self.airport,
            "total_in_queue": total,
            "by_runway": by_runway,
            "ground_stop": self._ground_stop,
        }

    # =========================================================================
    # Hold Short Escalation per FAA 7110.65 3-7-2
    # =========================================================================

    def issue_hold_short(
        self,
        callsign: str,
        runway: str,
        repeat: bool = False,
    ) -> str:
        """
        Issue hold short instruction per FAA 7110.65 3-7-2.

        Per 7110.65 3-7-2:
        - Initial instruction: Standard hold short phraseology
        - Repeat instruction: Emphasized with additional verification

        Args:
            callsign: Aircraft callsign
            runway: Runway to hold short of
            repeat: Whether this is a repeat instruction

        Returns:
            Hold short phraseology
        """
        # Track hold short instructions for escalation
        if not hasattr(self, '_hold_short_counts'):
            self._hold_short_counts: dict[str, int] = {}

        if callsign not in self._hold_short_counts:
            self._hold_short_counts[callsign] = 0

        self._hold_short_counts[callsign] += 1
        count = self._hold_short_counts[callsign]

        if count == 1 and not repeat:
            # First instruction - standard phraseology
            phraseology = f"{callsign}, HOLD SHORT OF RUNWAY {runway}"
        elif count == 2 or repeat:
            # Second instruction - emphasized
            phraseology = (
                f"{callsign}, HOLD SHORT OF RUNWAY {runway}, "
                f"READ BACK HOLD SHORT INSTRUCTIONS"
            )
        else:
            # Third or more - progressive taxi offered
            phraseology = (
                f"{callsign}, ATTENTION, HOLD SHORT OF RUNWAY {runway}, "
                f"ACKNOWLEDGE"
            )

        logger.info(f"7110.65 3-7-2: {phraseology}")
        return phraseology

    def escalate_hold_short(self, callsign: str) -> "HoldShortEscalationAction":
        """
        Escalate hold short situation per FAA 7110.65 3-7-2.

        After repeated hold short instructions without proper compliance,
        escalate to offer progressive taxi and notify supervisor.

        Args:
            callsign: Aircraft callsign

        Returns:
            HoldShortEscalationAction with escalation details
        """
        if not hasattr(self, '_hold_short_counts'):
            self._hold_short_counts = {}

        count = self._hold_short_counts.get(callsign, 0)

        # After 2 issued hold shorts, escalating means we're at level 3
        # Level 1: Initial instruction (count=1)
        # Level 2: Emphasized instruction (count=2)
        # Level 3: Progressive/supervisor (escalating after 2)
        action = HoldShortEscalationAction(
            callsign=callsign,
            level=min(count + 1, 3),  # Escalating adds a level
            offer_progressive=count >= 2,
            notify_supervisor=count >= 2,
        )

        if action.notify_supervisor:
            logger.warning(
                f"7110.65 3-7-2: Hold short escalation for {callsign} - "
                f"supervisor notification"
            )

        return action

    def clear_hold_short_escalation(self, callsign: str) -> None:
        """Clear hold short escalation tracking for an aircraft."""
        if hasattr(self, '_hold_short_counts') and callsign in self._hold_short_counts:
            del self._hold_short_counts[callsign]

    # =========================================================================
    # LUAW (Line Up And Wait) per FAA 7110.65 3-9-4
    # =========================================================================

    def get_luaw_time_limit(self) -> int:
        """
        Get LUAW time limit per FAA 7110.65 3-9-4.

        Returns:
            Maximum LUAW time in seconds (90)
        """
        return int(LUAWStatus.MAX_LUAW_SECONDS)

    def issue_luaw(
        self,
        callsign: str,
        runway: str,
        traffic_on_final: Optional[str] = None,
    ) -> str:
        """
        Issue Line Up And Wait instruction per FAA 7110.65 3-9-4.

        Args:
            callsign: Aircraft callsign
            runway: Runway to line up on
            traffic_on_final: Optional traffic on final to advise

        Returns:
            LUAW phraseology string
        """
        # Track in LUAW tracker
        self._luaw_tracker.issue_luaw(
            callsign=callsign,
            runway=runway,
            traffic_callsign=traffic_on_final,
            traffic_position="final" if traffic_on_final else None,
        )

        # Build phraseology
        if traffic_on_final:
            return (
                f"{callsign}, runway {runway}, line up and wait, "
                f"traffic {traffic_on_final} on final"
            )
        else:
            return f"{callsign}, runway {runway}, line up and wait"

    def check_luaw_allowed(
        self,
        runway: str,
        time_of_day: str = "day",
        runway_lights_operational: bool = True,
    ) -> bool:
        """
        Check if LUAW is allowed per FAA 7110.65 3-9-4.

        Args:
            runway: Runway identifier
            time_of_day: "day" or "night"
            runway_lights_operational: Whether runway lights are working

        Returns:
            True if LUAW is allowed
        """
        # Per 7110.65 3-9-4(c)(3): At night, runway lights must be operational
        if time_of_day == "night" and not runway_lights_operational:
            return False

        return True

    def get_luaw_elapsed_time(self, callsign: str) -> float:
        """
        Get elapsed time for an aircraft in LUAW.

        Args:
            callsign: Aircraft callsign

        Returns:
            Elapsed time in seconds, or 0 if not in LUAW
        """
        for runway, status in self._luaw_tracker.active_luaw.items():
            if status.callsign == callsign:
                return status.wait_time_seconds
        return 0.0

    def check_luaw_timeout(self, callsign: str) -> Optional[str]:
        """
        Check if LUAW timeout action is needed per 7110.65 3-9-4.

        Args:
            callsign: Aircraft callsign

        Returns:
            "cancel" if should cancel, "takeoff" if should clear for takeoff,
            None if no action needed yet
        """
        elapsed = self.get_luaw_elapsed_time(callsign)
        if elapsed > LUAWStatus.MAX_LUAW_SECONDS:
            # Timeout - must take action
            return "cancel"  # Conservative - cancel LUAW
        elif elapsed > LUAWStatus.MAX_LUAW_SECONDS - 10:
            # Critical - should clear soon
            return "takeoff"
        return None

    def clear_luaw_for_takeoff(self, callsign: str, runway: str) -> Optional[float]:
        """
        Clear aircraft for takeoff (ends LUAW).

        Args:
            callsign: Aircraft callsign
            runway: Runway

        Returns:
            Wait time in seconds, or None if not in LUAW
        """
        return self._luaw_tracker.clear_for_takeoff(runway, callsign)

    def cancel_luaw(self, runway: str) -> Optional[LUAWStatus]:
        """
        Cancel LUAW for a runway.

        Args:
            runway: Runway identifier

        Returns:
            Cancelled LUAWStatus or None
        """
        return self._luaw_tracker.cancel_luaw(runway)

    def get_luaw_status(self, runway: str) -> Optional[LUAWStatus]:
        """Get LUAW status for a runway."""
        return self._luaw_tracker.get_luaw_status(runway)

    # =========================================================================
    # Takeoff Clearance per FAA 7110.65 3-9-1
    # =========================================================================

    def issue_takeoff_clearance(
        self,
        callsign: str,
        runway: str,
    ) -> str:
        """
        Issue takeoff clearance per FAA 7110.65 3-9-1.

        Args:
            callsign: Aircraft callsign
            runway: Departure runway

        Returns:
            Takeoff clearance phraseology

        Raises:
            ValueError: If runway is closed
        """
        if runway in self._closed_runways:
            raise ValueError(f"Runway {runway} is closed")

        # Clear any LUAW status
        self.clear_luaw_for_takeoff(callsign, runway)

        return f"{callsign}, runway {runway}, cleared for takeoff"

    def issue_conditional_takeoff(
        self,
        callsign: str,
        runway: str,
        condition_traffic: str,
        condition_type: str = "behind_landing",
    ) -> str:
        """
        Issue conditional takeoff clearance per FAA 7110.65 3-9-3.

        Args:
            callsign: Aircraft callsign
            runway: Departure runway
            condition_traffic: Traffic that condition applies to
            condition_type: Type of condition (behind_landing, after_departure)

        Returns:
            Conditional takeoff clearance phraseology
        """
        if runway in self._closed_runways:
            raise ValueError(f"Runway {runway} is closed")

        if condition_type == "behind_landing":
            return (
                f"{callsign}, behind {condition_traffic}, "
                f"runway {runway}, cleared for takeoff"
            )
        else:  # after_departure
            return (
                f"{callsign}, after {condition_traffic} departs, "
                f"runway {runway}, cleared for takeoff"
            )

    # =========================================================================
    # Runway Crossing per FAA 7110.65 3-7-2
    # =========================================================================

    def issue_runway_crossing(
        self,
        callsign: str,
        runway: str,
        additional_runways: Optional[list[str]] = None,
    ) -> str:
        """
        Issue runway crossing clearance per FAA 7110.65 3-7-2.

        Args:
            callsign: Aircraft callsign
            runway: Primary runway to cross
            additional_runways: Additional runways to cross (if any)

        Returns:
            Runway crossing clearance phraseology
        """
        if additional_runways:
            all_runways = [runway] + additional_runways
            runway_str = " and ".join(all_runways)
            return f"{callsign}, cross runway {runway_str}"
        return f"{callsign}, cross runway {runway}"

    def issue_taxi_clearance(
        self,
        callsign: str,
        runway: str,
        route: str,
    ) -> str:
        """
        Issue taxi clearance per FAA 7110.65 3-7-2.

        Default is hold short of all runways unless crossing is explicitly issued.

        Args:
            callsign: Aircraft callsign
            runway: Destination runway
            route: Taxi route (taxiways)

        Returns:
            Taxi clearance phraseology
        """
        return f"{callsign}, taxi to runway {runway} via {route}"

    # =========================================================================
    # Closed Runway Handling per FAA 7110.65 3-3-1
    # =========================================================================

    def close_runway(
        self,
        runway: str,
        reason: str = "",
        closed_by: str = "",
    ) -> RunwayClosure:
        """
        Close a runway per FAA 7110.65 3-3-1.

        Args:
            runway: Runway to close
            reason: Reason for closure
            closed_by: Authority closing the runway

        Returns:
            RunwayClosure record with NOTAM issued
        """
        self._closed_runways.add(runway)

        closure = RunwayClosure(
            runway=runway,
            reason=reason,
            closed_by=closed_by,
            notam_issued=True,  # NOTAM is always issued per 7110.65 3-3-1
        )

        logger.info(f"Runway {runway} closed: {reason}")
        return closure

    def open_runway(self, runway: str) -> bool:
        """
        Reopen a closed runway.

        Args:
            runway: Runway to reopen

        Returns:
            True if runway was closed and is now open
        """
        if runway in self._closed_runways:
            self._closed_runways.remove(runway)
            logger.info(f"Runway {runway} reopened")
            return True
        return False

    def is_runway_closed(self, runway: str) -> bool:
        """Check if runway is closed."""
        return runway in self._closed_runways

    # =========================================================================
    # Reduced Separation per FAA 7110.65 3-10-3
    # =========================================================================

    def check_reduced_separation_eligible(
        self,
        leader_type: str,
        follower_type: str,
        same_runway: bool,
        visibility_statute_miles: float,
    ) -> bool:
        """
        Check eligibility for reduced runway separation per FAA 7110.65 3-10-3.

        Reduced separation requires:
        - VMC conditions (visibility >= 3 SM)
        - Similar aircraft types
        - Same runway

        Args:
            leader_type: Leader aircraft type
            follower_type: Follower aircraft type
            same_runway: Whether same runway is used
            visibility_statute_miles: Current visibility in statute miles

        Returns:
            True if eligible for reduced separation
        """
        # Must have VMC - minimum 3 SM visibility
        if visibility_statute_miles < 3.0:
            return False

        # Must be same runway
        if not same_runway:
            return False

        # Similar aircraft types eligible
        # (simplified check - production would check wake categories)
        return True

    # =========================================================================
    # LAHSO per FAA 7110.65 3-11
    # =========================================================================

    # Minimum landing distances for common aircraft types (feet)
    LAHSO_MIN_DISTANCES: dict[str, int] = {
        "B738": 5500,
        "B737": 5500,
        "A320": 5200,
        "A319": 4900,
        "A321": 5800,
        "B752": 5000,
        "B763": 6000,
        "B77W": 6500,
        "B788": 6200,
        "E170": 4200,
        "E175": 4300,
        "CRJ2": 4000,
        "CRJ7": 4100,
        "DEFAULT": 5000,
    }

    def issue_lahso(
        self,
        callsign: str,
        landing_runway: str,
        hold_short_of: str,
        available_landing_distance_ft: float,
    ) -> LAHSOResult:
        """
        Issue LAHSO clearance per FAA 7110.65 3-11-1.

        LAHSO requires pilot acceptance before execution.

        Args:
            callsign: Aircraft callsign
            landing_runway: Landing runway
            hold_short_of: Hold short point (runway, taxiway, etc.)
            available_landing_distance_ft: Available landing distance

        Returns:
            LAHSOResult with requires_acceptance=True
        """
        return LAHSOResult(
            callsign=callsign,
            landing_runway=landing_runway,
            hold_short_of=hold_short_of,
            requires_acceptance=True,
            available_distance_ft=available_landing_distance_ft,
            clearance_issued=(
                f"{callsign}, runway {landing_runway}, "
                f"cleared to land, hold short of {hold_short_of}"
            ),
        )

    def validate_lahso(
        self,
        landing_runway: str,
        hold_short_of: str,
        available_landing_distance_ft: float,
        aircraft_type: str,
    ) -> bool:
        """
        Validate LAHSO is safe for aircraft type per FAA 7110.65 3-11-1.

        Args:
            landing_runway: Landing runway
            hold_short_of: Hold short point
            available_landing_distance_ft: Available landing distance
            aircraft_type: Aircraft type code

        Returns:
            True if LAHSO is valid (adequate distance)
        """
        min_distance = self.LAHSO_MIN_DISTANCES.get(
            aircraft_type.upper(),
            self.LAHSO_MIN_DISTANCES["DEFAULT"],
        )

        return available_landing_distance_ft >= min_distance

    def check_lahso_allowed(
        self,
        runway: str,
        runway_condition: str = "dry",
    ) -> bool:
        """
        Check if LAHSO is allowed per FAA 7110.65 3-11-1.

        LAHSO is not allowed on contaminated runways.

        Args:
            runway: Runway identifier
            runway_condition: Runway condition (dry, wet, contaminated)

        Returns:
            True if LAHSO is allowed
        """
        # LAHSO not allowed on contaminated runway
        if runway_condition.lower() == "contaminated":
            return False

        # LAHSO not allowed if runway is closed
        if runway in self._closed_runways:
            return False

        return True


@dataclass
class HoldShortEscalationAction:
    """Result of hold short escalation per FAA 7110.65 3-7-2."""

    callsign: str
    level: int = 1  # 1=first, 2=emphasized, 3=progressive/supervisor
    offer_progressive: bool = False
    notify_supervisor: bool = False


class FlowManager:
    """
    Traffic Flow Management for a facility.

    Coordinates arrivals and departures across multiple runways
    and implements miles-in-trail, minutes-in-trail, and metering.
    """

    def __init__(
        self,
        facility: str,
        arrival_sequencer: ArrivalSequencer,
        departure_sequencer: DepartureSequencer,
    ):
        """
        Initialize flow manager.

        Args:
            facility: Facility identifier
            arrival_sequencer: Arrival sequencer for the facility
            departure_sequencer: Departure sequencer for the facility
        """
        self.facility = facility
        self.arrivals = arrival_sequencer
        self.departures = departure_sequencer

        # Metering points
        self._metering_points: dict[str, MeteringPoint] = {}

        # Flow restrictions
        self._miles_in_trail: dict[str, float] = {}  # fix -> miles
        self._minutes_in_trail: dict[str, float] = {}  # fix -> minutes

        # Acceptance rate
        self._acceptance_rate: Optional[int] = None  # Aircraft per hour

        # Mixed-mode coordinator (Phase 3: 7110.65 3-8-8)
        self._mixed_mode_coordinator: Optional[MixedModeCoordinator] = None

    def configure_mixed_mode(
        self,
        intersecting_runways: Optional[dict[str, set[str]]] = None,
    ) -> MixedModeCoordinator:
        """
        Configure mixed-mode runway operations for departure-arrival coordination.

        Per FAA 7110.65 3-8-8.

        Args:
            intersecting_runways: Dict of runway to set of intersecting runways

        Returns:
            MixedModeCoordinator instance
        """
        coordinator = MixedModeCoordinator()
        if intersecting_runways:
            coordinator.configure_intersecting_runways(intersecting_runways)

        self._mixed_mode_coordinator = coordinator
        self.departures.set_mixed_mode_coordinator(coordinator)

        logger.info(
            f"{self.facility} mixed-mode coordination configured"
        )
        return coordinator

    def record_arrival(
        self,
        callsign: str,
        runway: str,
        category: AircraftCategory,
    ) -> None:
        """
        Record an arrival for mixed-mode coordination.

        Args:
            callsign: Aircraft callsign
            runway: Arrival runway
            category: Aircraft wake category
        """
        if self._mixed_mode_coordinator:
            self._mixed_mode_coordinator.record_operation(
                callsign=callsign,
                operation_type=OperationType.ARRIVAL,
                runway=runway,
                category=category,
            )

    def set_metering_point(
        self,
        fix: str,
        position: Position3D,
        rate_per_hour: int = 20,
    ) -> MeteringPoint:
        """Set up a metering point."""
        point = MeteringPoint(
            fix=fix,
            position=position,
            rate_per_hour=rate_per_hour,
            interval_seconds=3600 / rate_per_hour,
        )
        self._metering_points[fix] = point
        logger.info(f"Metering point {fix} set to {rate_per_hour}/hr")
        return point

    def set_miles_in_trail(self, fix: str, miles: float) -> None:
        """Set miles-in-trail restriction at a fix."""
        self._miles_in_trail[fix] = miles
        logger.info(f"MIT {miles}nm at {fix}")

    def set_minutes_in_trail(self, fix: str, minutes: float) -> None:
        """Set minutes-in-trail restriction at a fix."""
        self._minutes_in_trail[fix] = minutes
        logger.info(f"MINIT {minutes}min at {fix}")

    def set_acceptance_rate(self, rate: Optional[int]) -> None:
        """Set facility acceptance rate (arrivals per hour)."""
        self._acceptance_rate = rate
        if rate:
            logger.info(f"{self.facility} acceptance rate: {rate}/hr")
        else:
            logger.info(f"{self.facility} acceptance rate: unrestricted")

    def get_metering_delay(
        self,
        callsign: str,
        metering_fix: str,
        current_eta: datetime,
    ) -> timedelta:
        """
        Calculate delay needed to meet metering.

        Args:
            callsign: Aircraft callsign
            metering_fix: Metering fix identifier
            current_eta: Current estimated time at fix

        Returns:
            Required delay as timedelta
        """
        point = self._metering_points.get(metering_fix)
        if not point:
            return timedelta()

        if not point.last_crossing_time:
            return timedelta()

        # Calculate next available slot
        next_slot = point.last_crossing_time + timedelta(
            seconds=point.interval_seconds
        )

        if current_eta >= next_slot:
            return timedelta()

        return next_slot - current_eta

    def check_mit_restriction(
        self,
        callsign: str,
        fix: str,
        preceding_distance: float,
    ) -> bool:
        """
        Check if miles-in-trail restriction is met.

        Args:
            callsign: Aircraft callsign
            fix: Fix identifier
            preceding_distance: Distance behind preceding aircraft

        Returns:
            True if restriction is met
        """
        required = self._miles_in_trail.get(fix, 0)
        return preceding_distance >= required

    def get_flow_restrictions(self) -> dict:
        """Get all active flow restrictions."""
        return {
            "facility": self.facility,
            "acceptance_rate": self._acceptance_rate,
            "miles_in_trail": dict(self._miles_in_trail),
            "minutes_in_trail": dict(self._minutes_in_trail),
            "metering_points": list(self._metering_points.keys()),
            "departure_metering": self.departures.get_departure_metering_status(),
        }

    # Phase 2: Departure MIT/MINIT methods

    def set_departure_mit(
        self,
        fix: str,
        miles: float,
        destinations: Optional[set[str]] = None,
        applicable_sids: Optional[set[str]] = None,
    ) -> DepartureMeteringPoint:
        """
        Set departure miles-in-trail restriction.

        Per FAA 7110.65 5-4, implements MIT for departures.

        Args:
            fix: Departure fix identifier
            miles: Required MIT spacing in nautical miles
            destinations: Affected destinations
            applicable_sids: SIDs using this fix

        Returns:
            DepartureMeteringPoint created
        """
        return self.departures.set_departure_metering(
            fix=fix,
            miles_in_trail=miles,
            destinations=destinations,
            applicable_sids=applicable_sids,
        )

    def set_departure_minit(
        self,
        fix: str,
        minutes: float,
        destinations: Optional[set[str]] = None,
        applicable_sids: Optional[set[str]] = None,
    ) -> DepartureMeteringPoint:
        """
        Set departure minutes-in-trail restriction.

        Per FAA 7110.65 5-4, implements MINIT for departures.

        Args:
            fix: Departure fix identifier
            minutes: Required MINIT spacing
            destinations: Affected destinations
            applicable_sids: SIDs using this fix

        Returns:
            DepartureMeteringPoint created
        """
        return self.departures.set_departure_metering(
            fix=fix,
            minutes_in_trail=minutes,
            destinations=destinations,
            applicable_sids=applicable_sids,
        )

    def lift_departure_restriction(self, fix: str) -> bool:
        """
        Remove departure metering restriction at a fix.

        Args:
            fix: Departure fix identifier

        Returns:
            True if removed, False if not found
        """
        return self.departures.remove_departure_metering(fix)

    def get_departure_spacing_delay(
        self,
        callsign: str,
    ) -> tuple[Optional[str], Optional[timedelta]]:
        """
        Get any departure spacing delay for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Tuple of (blocking_fix, delay) or (None, None) if no delay
        """
        entry = self.departures.get_entry(callsign)
        if not entry:
            return None, None

        now = datetime.now(timezone.utc)
        can_release, blocking_fix, delay = self.departures.check_departure_metering(
            entry, now
        )

        if can_release:
            return None, None

        return blocking_fix, delay
