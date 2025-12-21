"""
Traffic Flow Management (TFM) programs.

Implements GDP, Ground Stop, EDCT, and MIT/MINIT restrictions
for managing traffic flow to constrained airports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Optional
from uuid import uuid4


class TFMProgramType(Enum):
    """Types of Traffic Flow Management programs."""

    GDP = auto()  # Ground Delay Program
    GS = auto()  # Ground Stop
    AFP = auto()  # Airspace Flow Program
    MIT = auto()  # Miles-In-Trail
    MINIT = auto()  # Minutes-In-Trail
    DSP = auto()  # Departure Sequencing Program
    CTOP = auto()  # Collaborative Trajectory Options Program


class TFMProgramStatus(Enum):
    """Status of a TFM program."""

    PLANNED = auto()  # Program planned, not yet active
    ACTIVE = auto()  # Program is active
    EXTENDED = auto()  # Program extended beyond original end
    CANCELLED = auto()  # Program cancelled early
    EXPIRED = auto()  # Program ended as scheduled


class TFMReason(Enum):
    """Reason for TFM program implementation."""

    WEATHER = auto()  # Weather impacts
    VOLUME = auto()  # High traffic volume
    RUNWAY_CLOSURE = auto()  # Runway out of service
    EQUIPMENT = auto()  # Equipment outage
    STAFFING = auto()  # ATC staffing
    SECURITY = auto()  # Security event
    EMERGENCY = auto()  # Emergency/incident
    OTHER = auto()  # Other reason


class EDCTComplianceStatus:
    """EDCT compliance status constants."""

    PENDING = "PENDING"  # Not yet departed
    EARLY = "EARLY"  # Departed before window
    ON_TIME = "ON_TIME"  # Departed within window
    LATE = "LATE"  # Departed after window
    MISSED = "MISSED"  # Missed the slot entirely


@dataclass
class EDCTSlot:
    """
    Expected Departure Clearance Time (EDCT) slot.

    Represents a specific departure slot assigned to a flight.
    Enhanced for Phase 6: FAA 7110.65 5-7 compliance with EDT,
    pushback coordination, and slot reversion.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Flight identification
    callsign: str = ""
    flight_id: str = ""
    origin: str = ""  # Departure airport
    destination: str = ""  # Arrival airport

    # Original schedule
    original_departure_time: Optional[datetime] = None
    original_arrival_time: Optional[datetime] = None

    # Assigned slot
    edct: Optional[datetime] = None  # Expected departure clearance time
    cta: Optional[datetime] = None  # Controlled time of arrival
    slot_time: Optional[datetime] = None  # Actual slot time

    # Phase 6: EDT and Pushback Coordination
    edt: Optional[datetime] = None  # Estimated Departure Time (actual pushback time)
    pushback_time: Optional[datetime] = None  # Calculated pushback time
    startup_time: Optional[datetime] = None  # Engine start time

    # Phase 6: Timing configuration
    taxi_time_minutes: float = 20.0  # Estimated taxi time
    startup_time_minutes: float = 10.0  # Engine startup time (airline captain review)
    pushback_window_minutes: float = 10.0  # Window for pushback (before EDCT)

    # Delay information
    delay_minutes: float = 0.0
    delay_assignment_time: Optional[datetime] = None

    # Status
    is_exempted: bool = False  # Exempted from program
    exemption_reason: str = ""
    is_substituted: bool = False  # Slot was substituted
    substituted_with: Optional[str] = None  # Flight that took the slot

    # Phase 6: Slot Reversion (per 7110.65 5-7)
    reversion_time: Optional[datetime] = None  # When slot will be forfeited
    reverted: bool = False  # Slot has been reverted/forfeited
    reversion_window_minutes: float = 25.0  # Minutes after EDCT before reversion

    # Compliance
    departed: bool = False
    actual_departure_time: Optional[datetime] = None
    compliance_window_minutes: float = 5.0  # +/- 5 minutes
    compliance_status: str = EDCTComplianceStatus.PENDING

    @property
    def is_compliant(self) -> bool:
        """Check if flight departed within compliance window."""
        if not self.departed or not self.edct or not self.actual_departure_time:
            return False
        diff = abs((self.actual_departure_time - self.edct).total_seconds() / 60.0)
        return diff <= self.compliance_window_minutes

    @property
    def early_minutes(self) -> float:
        """Get how early the EDCT is available."""
        if not self.edct or not self.original_departure_time:
            return 0.0
        diff = (self.edct - self.original_departure_time).total_seconds() / 60.0
        return max(0.0, -diff)  # Negative diff means early

    def calculate_edt(
        self,
        taxi_time_minutes: Optional[float] = None,
    ) -> Optional[datetime]:
        """
        Calculate Estimated Departure Time (actual takeoff time).

        EDT is the EDCT since EDCT is the "wheels-up" time.
        This method clarifies the relationship.

        Args:
            taxi_time_minutes: Override taxi time estimate.

        Returns:
            EDT (same as EDCT for reference).
        """
        if not self.edct:
            return None

        # EDCT is already the expected wheels-up time
        self.edt = self.edct

        # Store taxi time if provided
        if taxi_time_minutes is not None:
            self.taxi_time_minutes = taxi_time_minutes

        return self.edt

    def calculate_pushback_time(
        self,
        taxi_time_minutes: Optional[float] = None,
        startup_time_minutes: Optional[float] = None,
    ) -> Optional[datetime]:
        """
        Calculate recommended pushback time to meet EDCT.

        Per FAA guidance, pushback should occur early enough
        to allow taxi and departure within the EDCT window.

        Args:
            taxi_time_minutes: Taxi time estimate (uses default if None).
            startup_time_minutes: Engine start time (uses default if None).

        Returns:
            Recommended pushback time.
        """
        if not self.edct:
            return None

        # Use provided values or defaults
        taxi = taxi_time_minutes if taxi_time_minutes is not None else self.taxi_time_minutes
        startup = startup_time_minutes if startup_time_minutes is not None else self.startup_time_minutes

        # Update stored values
        if taxi_time_minutes is not None:
            self.taxi_time_minutes = taxi_time_minutes
        if startup_time_minutes is not None:
            self.startup_time_minutes = startup_time_minutes

        # Calculate pushback time: EDCT - taxi - startup
        total_pre_departure = taxi + startup
        self.pushback_time = self.edct - timedelta(minutes=total_pre_departure)
        self.startup_time = self.edct - timedelta(minutes=taxi)

        return self.pushback_time

    def calculate_reversion_time(self) -> Optional[datetime]:
        """
        Calculate slot reversion time.

        Per FAA 7110.65 5-7, if a flight doesn't depart within
        a reasonable window after EDCT, the slot may be forfeited.

        Returns:
            Time when slot will be reverted.
        """
        if not self.edct:
            return None

        self.reversion_time = self.edct + timedelta(minutes=self.reversion_window_minutes)
        return self.reversion_time

    def check_reversion(
        self,
        now: Optional[datetime] = None,
    ) -> bool:
        """
        Check if slot should be reverted (forfeited).

        Args:
            now: Current time (uses current time if None).

        Returns:
            True if slot should be reverted.
        """
        if self.reverted or self.departed:
            return False

        if now is None:
            now = datetime.now(timezone.utc)

        # Calculate reversion time if not set
        if self.reversion_time is None:
            self.calculate_reversion_time()

        if self.reversion_time and now > self.reversion_time:
            self.reverted = True
            self.compliance_status = EDCTComplianceStatus.MISSED
            return True

        return False

    def get_time_to_pushback(
        self,
        now: Optional[datetime] = None,
    ) -> Optional[timedelta]:
        """
        Get time remaining until recommended pushback.

        Args:
            now: Current time.

        Returns:
            Time remaining to pushback, or None if past pushback time.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if self.pushback_time is None:
            self.calculate_pushback_time()

        if self.pushback_time is None:
            return None

        remaining = self.pushback_time - now
        return remaining if remaining.total_seconds() > 0 else None

    def is_in_pushback_window(
        self,
        now: Optional[datetime] = None,
    ) -> bool:
        """
        Check if current time is within pushback window.

        Args:
            now: Current time.

        Returns:
            True if within pushback window.
        """
        if now is None:
            now = datetime.now(timezone.utc)

        if self.pushback_time is None:
            self.calculate_pushback_time()

        if self.pushback_time is None:
            return False

        window_start = self.pushback_time - timedelta(minutes=self.pushback_window_minutes)
        window_end = self.pushback_time + timedelta(minutes=self.pushback_window_minutes)

        return window_start <= now <= window_end

    def update_compliance_status(
        self,
        now: Optional[datetime] = None,
    ) -> str:
        """
        Update and return compliance status.

        Args:
            now: Current time.

        Returns:
            Updated compliance status.
        """
        if self.reverted:
            self.compliance_status = EDCTComplianceStatus.MISSED
            return self.compliance_status

        if not self.departed:
            self.compliance_status = EDCTComplianceStatus.PENDING
            return self.compliance_status

        if not self.edct or not self.actual_departure_time:
            return self.compliance_status

        diff_minutes = (
            self.actual_departure_time - self.edct
        ).total_seconds() / 60.0

        if abs(diff_minutes) <= self.compliance_window_minutes:
            self.compliance_status = EDCTComplianceStatus.ON_TIME
        elif diff_minutes < -self.compliance_window_minutes:
            self.compliance_status = EDCTComplianceStatus.EARLY
        else:
            self.compliance_status = EDCTComplianceStatus.LATE

        return self.compliance_status

    def mark_departed(self, departure_time: Optional[datetime] = None) -> None:
        """Mark the flight as departed."""
        self.departed = True
        self.actual_departure_time = departure_time or datetime.now(timezone.utc)
        self.update_compliance_status()

    def request_exemption(self, reason: str) -> None:
        """Request exemption from the program."""
        self.exemption_reason = reason

    def grant_exemption(self) -> None:
        """Grant exemption from the program."""
        self.is_exempted = True

    def to_pilot_briefing(self) -> str:
        """
        Generate pilot-friendly EDCT briefing.

        Returns:
            Formatted briefing string.
        """
        lines = []

        if self.edct:
            lines.append(f"EDCT: {self.edct.strftime('%H%MZ')}")

        if self.pushback_time:
            lines.append(f"Recommended Pushback: {self.pushback_time.strftime('%H%MZ')}")

        if self.delay_minutes > 0:
            lines.append(f"Delay: {int(self.delay_minutes)} minutes")

        if self.compliance_window_minutes > 0:
            lines.append(
                f"Compliance Window: +/- {int(self.compliance_window_minutes)} min"
            )

        if self.reversion_time:
            lines.append(f"Slot Reversion: {self.reversion_time.strftime('%H%MZ')}")

        return " | ".join(lines) if lines else "No EDCT assigned"


@dataclass
class MITRestriction:
    """
    Miles-In-Trail (MIT) or Minutes-In-Trail (MINIT) restriction.

    Specifies required spacing between aircraft.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Restriction type
    is_miles: bool = True  # True for MIT, False for MINIT
    value: float = 0.0  # Miles or minutes

    # Scope
    from_fix: str = ""  # Starting fix/point
    to_fix: str = ""  # Ending fix/point
    via_route: str = ""  # Route or airway

    # Aircraft filtering
    aircraft_types: list[str] = field(default_factory=list)  # Empty = all
    altitude_min: Optional[int] = None
    altitude_max: Optional[int] = None

    # Destination filtering
    destinations: list[str] = field(default_factory=list)  # Airports

    # Timing
    effective_time: Optional[datetime] = None
    end_time: Optional[datetime] = None

    # Status
    is_active: bool = True

    @property
    def restriction_text(self) -> str:
        """Generate restriction description text."""
        unit = "MIT" if self.is_miles else "MINIT"
        text = f"{self.value:.0f} {unit}"

        if self.from_fix:
            text += f" from {self.from_fix}"
        if self.to_fix:
            text += f" to {self.to_fix}"
        if self.destinations:
            text += f" for {', '.join(self.destinations)}"

        return text


@dataclass
class TFMProgram:
    """
    A Traffic Flow Management program.

    Represents GDP, Ground Stop, or other flow control programs.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Program type
    program_type: TFMProgramType = TFMProgramType.GDP
    status: TFMProgramStatus = TFMProgramStatus.PLANNED
    reason: TFMReason = TFMReason.WEATHER

    # Affected airports
    impacted_airport: str = ""  # Primary airport affected
    scope_airports: list[str] = field(default_factory=list)  # Departure airports

    # Timing
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    original_end_time: Optional[datetime] = None

    # Capacity
    normal_rate: int = 0  # Normal acceptance rate
    program_rate: int = 0  # Reduced acceptance rate during program
    rate_reduction_percent: float = 0.0

    # EDCT slots
    slots: dict[str, EDCTSlot] = field(default_factory=dict)
    average_delay_minutes: float = 0.0
    max_delay_minutes: float = 0.0

    # MIT/MINIT restrictions
    mit_restrictions: list[MITRestriction] = field(default_factory=list)

    # Ground Stop specific
    is_ground_stop: bool = False
    departures_stopped: bool = False

    # Advisory
    advisory_id: str = ""
    advisory_text: str = ""

    # Statistics
    flights_affected: int = 0
    total_delay_minutes: float = 0.0

    @property
    def is_active(self) -> bool:
        """Check if program is currently active."""
        return self.status == TFMProgramStatus.ACTIVE

    @property
    def is_gdp(self) -> bool:
        """Check if this is a GDP."""
        return self.program_type == TFMProgramType.GDP

    @property
    def is_ground_stopped(self) -> bool:
        """Check if this is a ground stop."""
        return self.program_type == TFMProgramType.GS

    @property
    def duration_minutes(self) -> float:
        """Get program duration in minutes."""
        if not self.start_time or not self.end_time:
            return 0.0
        return (self.end_time - self.start_time).total_seconds() / 60.0

    def activate(self) -> None:
        """Activate the program."""
        self.status = TFMProgramStatus.ACTIVE
        if not self.start_time:
            self.start_time = datetime.now(timezone.utc)

    def extend(self, new_end_time: datetime) -> None:
        """Extend the program end time."""
        if not self.original_end_time:
            self.original_end_time = self.end_time
        self.end_time = new_end_time
        self.status = TFMProgramStatus.EXTENDED

    def cancel(self) -> None:
        """Cancel the program early."""
        self.status = TFMProgramStatus.CANCELLED

    def expire(self) -> None:
        """Mark program as expired."""
        self.status = TFMProgramStatus.EXPIRED

    def assign_edct(
        self,
        callsign: str,
        origin: str,
        original_departure: datetime,
        edct: datetime,
    ) -> EDCTSlot:
        """
        Assign an EDCT to a flight.

        Args:
            callsign: Flight callsign
            origin: Origin airport
            original_departure: Original scheduled departure
            edct: Assigned EDCT

        Returns:
            Created EDCTSlot
        """
        slot = EDCTSlot(
            callsign=callsign,
            origin=origin,
            destination=self.impacted_airport,
            original_departure_time=original_departure,
            edct=edct,
            delay_minutes=(edct - original_departure).total_seconds() / 60.0,
            delay_assignment_time=datetime.now(timezone.utc),
        )

        self.slots[callsign] = slot
        self.flights_affected += 1
        self.total_delay_minutes += slot.delay_minutes

        # Update statistics
        if slot.delay_minutes > self.max_delay_minutes:
            self.max_delay_minutes = slot.delay_minutes
        self.average_delay_minutes = self.total_delay_minutes / self.flights_affected

        return slot

    def get_slot(self, callsign: str) -> Optional[EDCTSlot]:
        """Get EDCT slot for a flight."""
        return self.slots.get(callsign)

    def add_mit_restriction(self, restriction: MITRestriction) -> None:
        """Add a MIT/MINIT restriction to the program."""
        self.mit_restrictions.append(restriction)

    def get_advisory_text(self) -> str:
        """Generate advisory text for the program."""
        lines = []

        if self.is_gdp:
            lines.append(f"GDP {self.impacted_airport}")
        elif self.is_ground_stopped:
            lines.append(f"GROUND STOP {self.impacted_airport}")
        else:
            lines.append(f"{self.program_type.name} {self.impacted_airport}")

        lines.append(f"REASON: {self.reason.name}")

        if self.start_time:
            lines.append(f"START: {self.start_time.strftime('%H%MZ')}")
        if self.end_time:
            lines.append(f"END: {self.end_time.strftime('%H%MZ')}")

        if self.program_rate > 0:
            lines.append(f"RATE: {self.program_rate}/HR (NORMAL {self.normal_rate}/HR)")

        if self.scope_airports:
            lines.append(f"SCOPE: {', '.join(self.scope_airports)}")

        for mit in self.mit_restrictions:
            lines.append(f"MIT: {mit.restriction_text}")

        return " / ".join(lines)


@dataclass
class TFMManager:
    """
    Manages Traffic Flow Management programs.

    Coordinates GDP, Ground Stops, and restrictions.
    """

    facility_id: str = ""

    # Active programs by impacted airport
    active_programs: dict[str, TFMProgram] = field(default_factory=dict)

    # Program history
    program_history: list[TFMProgram] = field(default_factory=list)

    # Callbacks
    _on_program_issued: list[Callable[[TFMProgram], None]] = field(
        default_factory=list
    )
    _on_program_modified: list[Callable[[TFMProgram], None]] = field(
        default_factory=list
    )
    _on_edct_assigned: list[Callable[[EDCTSlot], None]] = field(
        default_factory=list
    )

    def on_program_issued(
        self, callback: Callable[[TFMProgram], None]
    ) -> None:
        """Register callback for program issuance."""
        self._on_program_issued.append(callback)

    def on_program_modified(
        self, callback: Callable[[TFMProgram], None]
    ) -> None:
        """Register callback for program modifications."""
        self._on_program_modified.append(callback)

    def on_edct_assigned(
        self, callback: Callable[[EDCTSlot], None]
    ) -> None:
        """Register callback for EDCT assignments."""
        self._on_edct_assigned.append(callback)

    def issue_gdp(
        self,
        airport: str,
        start_time: datetime,
        end_time: datetime,
        reason: TFMReason,
        normal_rate: int,
        program_rate: int,
        scope_airports: Optional[list[str]] = None,
    ) -> TFMProgram:
        """
        Issue a Ground Delay Program.

        Args:
            airport: Impacted airport
            start_time: Program start time
            end_time: Program end time
            reason: Reason for program
            normal_rate: Normal airport acceptance rate
            program_rate: Reduced rate during program
            scope_airports: List of departure airports (None = all)

        Returns:
            Created TFMProgram
        """
        program = TFMProgram(
            program_type=TFMProgramType.GDP,
            status=TFMProgramStatus.ACTIVE,
            reason=reason,
            impacted_airport=airport,
            start_time=start_time,
            end_time=end_time,
            normal_rate=normal_rate,
            program_rate=program_rate,
            rate_reduction_percent=(
                (normal_rate - program_rate) / normal_rate * 100
                if normal_rate > 0
                else 0
            ),
            scope_airports=scope_airports or [],
        )

        self.active_programs[airport] = program
        self.program_history.append(program)

        program.advisory_text = program.get_advisory_text()

        for callback in self._on_program_issued:
            callback(program)

        return program

    def issue_ground_stop(
        self,
        airport: str,
        start_time: datetime,
        reason: TFMReason,
        end_time: Optional[datetime] = None,
        scope_airports: Optional[list[str]] = None,
    ) -> TFMProgram:
        """
        Issue a Ground Stop.

        Args:
            airport: Impacted airport
            start_time: Program start time
            reason: Reason for ground stop
            end_time: Expected end time (None = until further notice)
            scope_airports: List of departure airports (None = all)

        Returns:
            Created TFMProgram
        """
        program = TFMProgram(
            program_type=TFMProgramType.GS,
            status=TFMProgramStatus.ACTIVE,
            reason=reason,
            impacted_airport=airport,
            start_time=start_time,
            end_time=end_time,
            scope_airports=scope_airports or [],
            is_ground_stop=True,
            departures_stopped=True,
            program_rate=0,  # No departures
        )

        self.active_programs[airport] = program
        self.program_history.append(program)

        program.advisory_text = program.get_advisory_text()

        for callback in self._on_program_issued:
            callback(program)

        return program

    def issue_mit(
        self,
        airport: str,
        miles: float,
        from_fix: str = "",
        destinations: Optional[list[str]] = None,
        reason: TFMReason = TFMReason.VOLUME,
    ) -> MITRestriction:
        """
        Issue a Miles-In-Trail restriction.

        Args:
            airport: Associated airport (for tracking)
            miles: Miles of spacing required
            from_fix: Starting fix for restriction
            destinations: Destination airports affected
            reason: Reason for restriction

        Returns:
            Created MITRestriction
        """
        restriction = MITRestriction(
            is_miles=True,
            value=miles,
            from_fix=from_fix,
            destinations=destinations or [],
            effective_time=datetime.now(timezone.utc),
            is_active=True,
        )

        # Add to existing program or create new
        if airport in self.active_programs:
            self.active_programs[airport].add_mit_restriction(restriction)
        else:
            # Create a minimal AFP for the restriction
            program = TFMProgram(
                program_type=TFMProgramType.AFP,
                status=TFMProgramStatus.ACTIVE,
                reason=reason,
                impacted_airport=airport,
                start_time=datetime.now(timezone.utc),
            )
            program.add_mit_restriction(restriction)
            self.active_programs[airport] = program
            self.program_history.append(program)

        return restriction

    def assign_edct(
        self,
        airport: str,
        callsign: str,
        origin: str,
        original_departure: datetime,
        edct: datetime,
    ) -> Optional[EDCTSlot]:
        """
        Assign an EDCT to a flight under a program.

        Args:
            airport: Destination airport (program key)
            callsign: Flight callsign
            origin: Origin airport
            original_departure: Original scheduled departure
            edct: Assigned EDCT

        Returns:
            Created EDCTSlot or None if no program
        """
        program = self.active_programs.get(airport)
        if not program:
            return None

        slot = program.assign_edct(
            callsign=callsign,
            origin=origin,
            original_departure=original_departure,
            edct=edct,
        )

        for callback in self._on_edct_assigned:
            callback(slot)

        return slot

    def get_edct(self, callsign: str) -> Optional[EDCTSlot]:
        """
        Get EDCT for a flight across all programs.

        Args:
            callsign: Flight callsign

        Returns:
            EDCTSlot if found, None otherwise
        """
        for program in self.active_programs.values():
            slot = program.get_slot(callsign)
            if slot:
                return slot
        return None

    def cancel_program(self, airport: str) -> Optional[TFMProgram]:
        """
        Cancel an active program.

        Args:
            airport: Impacted airport

        Returns:
            Cancelled program or None
        """
        program = self.active_programs.get(airport)
        if not program:
            return None

        program.cancel()
        del self.active_programs[airport]

        for callback in self._on_program_modified:
            callback(program)

        return program

    def extend_program(
        self,
        airport: str,
        new_end_time: datetime,
    ) -> Optional[TFMProgram]:
        """
        Extend a program's end time.

        Args:
            airport: Impacted airport
            new_end_time: New end time

        Returns:
            Modified program or None
        """
        program = self.active_programs.get(airport)
        if not program:
            return None

        program.extend(new_end_time)

        for callback in self._on_program_modified:
            callback(program)

        return program

    def check_program_expirations(self) -> list[TFMProgram]:
        """
        Check for and expire ended programs.

        Returns:
            List of expired programs
        """
        now = datetime.now(timezone.utc)
        expired = []

        for airport, program in list(self.active_programs.items()):
            if program.end_time and now > program.end_time:
                program.expire()
                del self.active_programs[airport]
                expired.append(program)

        return expired

    def get_programs_for_destination(self, destination: str) -> list[TFMProgram]:
        """Get all active programs affecting a destination."""
        return [
            p
            for p in self.active_programs.values()
            if p.impacted_airport == destination and p.is_active
        ]

    def is_ground_stopped(self, destination: str) -> bool:
        """Check if a destination is under ground stop."""
        program = self.active_programs.get(destination)
        return program is not None and program.is_ground_stopped

    def get_delay_for_flight(
        self,
        callsign: str,
        destination: str,
        scheduled_departure: datetime,
    ) -> float:
        """
        Calculate expected delay for a flight.

        Args:
            callsign: Flight callsign
            destination: Destination airport
            scheduled_departure: Scheduled departure time

        Returns:
            Expected delay in minutes
        """
        # Check for existing EDCT
        slot = self.get_edct(callsign)
        if slot:
            return slot.delay_minutes

        # Check for active program
        program = self.active_programs.get(destination)
        if not program or not program.is_active:
            return 0.0

        # Estimate delay based on program average
        return program.average_delay_minutes

    def get_statistics(self) -> dict[str, Any]:
        """Get TFM statistics."""
        total_programs = len(self.program_history)
        if total_programs == 0:
            return {"total_programs": 0}

        gdp_count = sum(
            1 for p in self.program_history if p.is_gdp
        )
        gs_count = sum(
            1 for p in self.program_history if p.is_ground_stopped
        )

        total_delays = sum(p.total_delay_minutes for p in self.program_history)
        total_flights = sum(p.flights_affected for p in self.program_history)

        return {
            "total_programs": total_programs,
            "active_programs": len(self.active_programs),
            "gdp_count": gdp_count,
            "ground_stop_count": gs_count,
            "total_flights_affected": total_flights,
            "total_delay_minutes": total_delays,
            "average_delay_per_flight": total_delays / total_flights
            if total_flights > 0
            else 0.0,
        }


def create_tfm_manager(facility_id: str = "") -> TFMManager:
    """
    Create a TFM manager.

    Args:
        facility_id: Facility identifier (e.g., "ATCSCC")

    Returns:
        Configured TFMManager
    """
    return TFMManager(facility_id=facility_id)


def calculate_edct(
    original_departure: datetime,
    delay_minutes: float,
) -> datetime:
    """
    Calculate EDCT from original departure and delay.

    Args:
        original_departure: Original scheduled departure
        delay_minutes: Delay in minutes

    Returns:
        Calculated EDCT
    """
    return original_departure + timedelta(minutes=delay_minutes)


def calculate_delay_from_rate_reduction(
    normal_rate: int,
    program_rate: int,
    queue_position: int,
) -> float:
    """
    Calculate delay based on rate reduction and queue position.

    Args:
        normal_rate: Normal hourly rate
        program_rate: Reduced hourly rate
        queue_position: Position in departure queue

    Returns:
        Estimated delay in minutes
    """
    if program_rate <= 0:
        return float("inf")  # Ground stop

    normal_interval = 60.0 / normal_rate if normal_rate > 0 else 0
    reduced_interval = 60.0 / program_rate

    additional_minutes_per_flight = reduced_interval - normal_interval
    return queue_position * additional_minutes_per_flight


# =============================================================================
# FAA 7110.65 5-7 EDCT & GROUND STOP ENFORCEMENT
# =============================================================================

import logging

logger = logging.getLogger(__name__)


class EDCTViolationType(Enum):
    """Types of EDCT compliance violations per FAA 7110.65 5-7."""

    EARLY_DEPARTURE = auto()  # Departed before EDCT window
    LATE_DEPARTURE = auto()  # Departed after EDCT window
    MISSED_SLOT = auto()  # Did not depart, slot reverted
    GROUND_STOP_VIOLATION = auto()  # Departed during ground stop
    NO_EDCT_ASSIGNED = auto()  # Departed without EDCT under GDP


@dataclass
class EDCTViolation:
    """Record of an EDCT compliance violation per FAA 7110.65 5-7."""

    callsign: str
    violation_type: EDCTViolationType
    timestamp: datetime
    edct: Optional[datetime] = None
    actual_departure: Optional[datetime] = None
    deviation_minutes: float = 0.0
    destination: str = ""
    program_id: str = ""
    notes: str = ""

    def get_severity(self) -> str:
        """Get violation severity level."""
        if self.violation_type == EDCTViolationType.GROUND_STOP_VIOLATION:
            return "CRITICAL"
        elif self.violation_type in (EDCTViolationType.EARLY_DEPARTURE, EDCTViolationType.NO_EDCT_ASSIGNED):
            return "HIGH"
        elif self.violation_type == EDCTViolationType.LATE_DEPARTURE:
            return "MEDIUM" if abs(self.deviation_minutes) > 15 else "LOW"
        else:
            return "LOW"


@dataclass
class EDCTEnforcer:
    """
    Enforces EDCT and Ground Stop compliance per FAA 7110.65 5-7.

    Per 7110.65 5-7 (Traffic Flow Management):
    - Aircraft must depart within assigned EDCT window (+/- 5 min)
    - Early departures are NOT permitted (takes someone else's slot)
    - Ground stops must be strictly enforced
    - EDCT times are mandatory, not advisory

    This enforcer validates departure requests and records violations.
    """

    tfm_manager: TFMManager = field(default_factory=TFMManager)

    # Compliance windows per 7110.65 5-7
    EARLY_WINDOW_MINUTES: float = 5.0  # Cannot depart more than 5 min early
    LATE_WINDOW_MINUTES: float = 5.0  # Cannot depart more than 5 min late

    # Violation tracking
    violations: list[EDCTViolation] = field(default_factory=list)
    blocked_departures: int = 0
    compliant_departures: int = 0

    def validate_departure(
        self,
        callsign: str,
        destination: str,
        proposed_departure_time: datetime,
    ) -> tuple[bool, Optional[str], Optional[EDCTViolation]]:
        """
        Validate if an aircraft can depart per FAA 7110.65 5-7.

        Per 7110.65 5-7:
        - If under Ground Stop: Departure is BLOCKED
        - If under GDP with EDCT: Must depart within window
        - If under GDP without EDCT: Request EDCT first

        Args:
            callsign: Aircraft callsign
            destination: Destination airport
            proposed_departure_time: When aircraft wants to depart

        Returns:
            (can_depart, reason_if_blocked, violation_if_any)
        """
        # Check for ground stop first
        if self.tfm_manager.is_ground_stopped(destination):
            violation = EDCTViolation(
                callsign=callsign,
                violation_type=EDCTViolationType.GROUND_STOP_VIOLATION,
                timestamp=proposed_departure_time,
                destination=destination,
                notes=f"Ground stop in effect for {destination}",
            )
            logger.error(
                f"7110.65 5-7: {callsign} departure to {destination} BLOCKED - Ground Stop in effect"
            )
            self.violations.append(violation)
            self.blocked_departures += 1
            return False, f"Ground stop in effect for {destination}", violation

        # Check for active GDP
        programs = self.tfm_manager.get_programs_for_destination(destination)
        if not programs:
            # No TFM program - free to depart
            self.compliant_departures += 1
            return True, None, None

        # Find EDCT for this flight
        slot = self.tfm_manager.get_edct(callsign)

        if not slot:
            # Under GDP but no EDCT assigned
            violation = EDCTViolation(
                callsign=callsign,
                violation_type=EDCTViolationType.NO_EDCT_ASSIGNED,
                timestamp=proposed_departure_time,
                destination=destination,
                notes="GDP in effect but no EDCT assigned",
            )
            logger.warning(
                f"7110.65 5-7: {callsign} has no EDCT under active GDP to {destination}"
            )
            self.violations.append(violation)
            self.blocked_departures += 1
            return False, "GDP in effect - EDCT required", violation

        # Check EDCT compliance
        if not slot.edct:
            return True, None, None

        deviation_minutes = (proposed_departure_time - slot.edct).total_seconds() / 60.0

        # Check early departure
        if deviation_minutes < -self.EARLY_WINDOW_MINUTES:
            violation = EDCTViolation(
                callsign=callsign,
                violation_type=EDCTViolationType.EARLY_DEPARTURE,
                timestamp=proposed_departure_time,
                edct=slot.edct,
                actual_departure=proposed_departure_time,
                deviation_minutes=deviation_minutes,
                destination=destination,
                notes=f"Departed {abs(deviation_minutes):.0f} min early (limit: {self.EARLY_WINDOW_MINUTES} min)",
            )
            logger.error(
                f"7110.65 5-7 VIOLATION: {callsign} early departure "
                f"({abs(deviation_minutes):.0f} min before EDCT)"
            )
            self.violations.append(violation)
            self.blocked_departures += 1
            return False, f"Too early - wait until {slot.edct.strftime('%H%MZ')} (EDCT -5 min)", violation

        # Check late departure
        if deviation_minutes > self.LATE_WINDOW_MINUTES:
            # Late but may still be allowed - check if slot reverted
            if slot.check_reversion(proposed_departure_time):
                violation = EDCTViolation(
                    callsign=callsign,
                    violation_type=EDCTViolationType.MISSED_SLOT,
                    timestamp=proposed_departure_time,
                    edct=slot.edct,
                    deviation_minutes=deviation_minutes,
                    destination=destination,
                    notes="Slot reverted - new EDCT required",
                )
                logger.error(
                    f"7110.65 5-7: {callsign} missed EDCT slot (reverted)"
                )
                self.violations.append(violation)
                self.blocked_departures += 1
                return False, "EDCT slot missed - request new slot", violation

            # Late but within reversion window - log warning but allow
            violation = EDCTViolation(
                callsign=callsign,
                violation_type=EDCTViolationType.LATE_DEPARTURE,
                timestamp=proposed_departure_time,
                edct=slot.edct,
                actual_departure=proposed_departure_time,
                deviation_minutes=deviation_minutes,
                destination=destination,
                notes=f"Departed {deviation_minutes:.0f} min late",
            )
            logger.warning(
                f"7110.65 5-7: {callsign} late departure "
                f"({deviation_minutes:.0f} min after EDCT)"
            )
            self.violations.append(violation)
            # Allow but log violation
            self.compliant_departures += 1  # Counts as departed
            return True, f"Warning: {deviation_minutes:.0f} min late", violation

        # Within compliance window
        logger.info(
            f"7110.65 5-7: {callsign} EDCT compliant "
            f"(deviation: {deviation_minutes:+.0f} min)"
        )
        self.compliant_departures += 1
        return True, None, None

    def record_departure(
        self,
        callsign: str,
        actual_departure_time: datetime,
    ) -> Optional[str]:
        """
        Record actual departure for EDCT compliance per 7110.65 5-7.

        Args:
            callsign: Aircraft callsign
            actual_departure_time: Actual departure time

        Returns:
            Compliance status string
        """
        slot = self.tfm_manager.get_edct(callsign)
        if not slot:
            return "No EDCT assigned"

        slot.mark_departed(actual_departure_time)
        return slot.compliance_status

    def check_slot_reversions(
        self,
        current_time: Optional[datetime] = None,
    ) -> list[EDCTSlot]:
        """
        Check for and process slot reversions per 7110.65 5-7.

        Slots that are not used within the reversion window
        are forfeited and may be reassigned.

        Args:
            current_time: Current time for checking

        Returns:
            List of reverted slots
        """
        if current_time is None:
            current_time = datetime.now(timezone.utc)

        reverted_slots = []

        for program in self.tfm_manager.active_programs.values():
            for slot in program.slots.values():
                if slot.check_reversion(current_time):
                    reverted_slots.append(slot)
                    logger.info(
                        f"7110.65 5-7: {slot.callsign} EDCT slot reverted "
                        f"(unused by {slot.reversion_time.strftime('%H%MZ')})"
                    )

        return reverted_slots

    def enforce_ground_stop(
        self,
        destination: str,
        pending_departures: list[str],
    ) -> list[str]:
        """
        Enforce ground stop for pending departures per 7110.65 5-7.

        Args:
            destination: Ground-stopped destination
            pending_departures: List of callsigns trying to depart

        Returns:
            List of blocked callsigns
        """
        if not self.tfm_manager.is_ground_stopped(destination):
            return []

        blocked = []
        for callsign in pending_departures:
            logger.warning(
                f"7110.65 5-7: {callsign} ground-stopped (destination: {destination})"
            )
            blocked.append(callsign)
            self.blocked_departures += 1

        return blocked

    def get_statistics(self) -> dict:
        """Get EDCT enforcement statistics."""
        total = self.compliant_departures + self.blocked_departures
        compliance_rate = (self.compliant_departures / total * 100) if total > 0 else 100.0

        violation_counts = {}
        for v in self.violations:
            vtype = v.violation_type.name
            violation_counts[vtype] = violation_counts.get(vtype, 0) + 1

        return {
            "total_departures_checked": total,
            "compliant_departures": self.compliant_departures,
            "blocked_departures": self.blocked_departures,
            "compliance_rate_percent": compliance_rate,
            "violation_counts": violation_counts,
            "recent_violations": [
                {
                    "callsign": v.callsign,
                    "type": v.violation_type.name,
                    "severity": v.get_severity(),
                    "notes": v.notes,
                }
                for v in self.violations[-5:]
            ],
        }

    def get_violations_by_severity(self, severity: str) -> list[EDCTViolation]:
        """Get violations filtered by severity level."""
        return [v for v in self.violations if v.get_severity() == severity]


@dataclass
class GroundStopEnforcer:
    """
    Enforces Ground Stop compliance per FAA 7110.65 5-7.

    When a ground stop is in effect:
    - NO departures to the affected destination are permitted
    - Aircraft must hold at gate or designated area
    - Ground stop may be partial (specific origins) or national
    """

    tfm_manager: TFMManager = field(default_factory=TFMManager)

    # Tracking
    ground_stop_events: list[dict] = field(default_factory=list)
    departures_blocked: int = 0
    ground_stop_lifts: int = 0

    def is_departure_blocked(
        self,
        origin: str,
        destination: str,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if a departure is blocked by ground stop per 7110.65 5-7.

        Args:
            origin: Origin airport
            destination: Destination airport

        Returns:
            (is_blocked, reason_if_blocked)
        """
        program = self.tfm_manager.active_programs.get(destination)

        if not program or not program.is_ground_stopped:
            return False, None

        # Check if origin is in scope
        if program.scope_airports and origin not in program.scope_airports:
            # Ground stop doesn't apply to this origin
            return False, None

        reason = (
            f"Ground Stop {destination} in effect "
            f"({program.reason.name})"
        )

        if program.end_time:
            reason += f" until {program.end_time.strftime('%H%MZ')}"
        else:
            reason += " until further notice"

        self.departures_blocked += 1

        logger.warning(
            f"7110.65 5-7: Ground Stop blocking {origin} -> {destination}"
        )

        self.ground_stop_events.append({
            "timestamp": datetime.now(timezone.utc),
            "origin": origin,
            "destination": destination,
            "reason": program.reason.name,
            "action": "BLOCKED",
        })

        return True, reason

    def notify_ground_stop_lift(
        self,
        destination: str,
    ) -> None:
        """
        Notify that a ground stop has been lifted.

        Args:
            destination: Destination airport
        """
        self.ground_stop_lifts += 1

        logger.info(
            f"7110.65 5-7: Ground Stop {destination} LIFTED"
        )

        self.ground_stop_events.append({
            "timestamp": datetime.now(timezone.utc),
            "destination": destination,
            "action": "LIFTED",
        })

    def get_active_ground_stops(self) -> list[str]:
        """Get list of destinations currently under ground stop."""
        return [
            airport
            for airport, program in self.tfm_manager.active_programs.items()
            if program.is_ground_stopped
        ]

    def get_statistics(self) -> dict:
        """Get ground stop enforcement statistics."""
        return {
            "active_ground_stops": self.get_active_ground_stops(),
            "departures_blocked": self.departures_blocked,
            "ground_stops_lifted": self.ground_stop_lifts,
            "recent_events": self.ground_stop_events[-10:],
        }


# =============================================================================
# AIRSPACE FLOW PROGRAM (AFP) IMPLEMENTATION
# =============================================================================


@dataclass
class FlowConstrainedArea:
    """Flow Constrained Area (FCA) for AFP.

    An FCA defines a geographic area where flow control is applied.
    Aircraft entering the FCA receive CTAs (Controlled Times of Arrival).
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""

    # Geographic definition
    center_lat: float = 0.0
    center_lon: float = 0.0
    radius_nm: float = 0.0
    boundary_fixes: list[str] = field(default_factory=list)

    # Altitude range
    altitude_min_fl: int = 0  # Flight level (e.g., 240 = FL240)
    altitude_max_fl: int = 600

    # Flow parameters
    entry_rate: int = 0  # Aircraft per hour
    current_demand: int = 0  # Current demand
    delay_minutes: float = 0.0  # Average delay being assigned

    # Status
    is_active: bool = False
    reason: TFMReason = TFMReason.WEATHER

    # Entry points
    entry_fixes: list[str] = field(default_factory=list)


@dataclass
class AFPSlot:
    """AFP slot assignment for an aircraft.

    Similar to EDCT but for en-route flow control.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    fca_id: str = ""

    # Times
    original_entry_time: Optional[datetime] = None  # Original ETA to FCA
    controlled_entry_time: Optional[datetime] = None  # CTA assigned
    actual_entry_time: Optional[datetime] = None

    # Entry point
    entry_fix: str = ""

    # Delay
    delay_minutes: float = 0.0

    # Options
    reroute_available: bool = False
    reroute_distance_nm: float = 0.0

    # Status
    is_compliant: bool = False
    departed: bool = False


@dataclass
class AirspaceFlowProgram:
    """Airspace Flow Program (AFP).

    AFP controls flow into congested en-route airspace by
    assigning Controlled Times of Arrival (CTAs) to aircraft
    entering Flow Constrained Areas (FCAs).

    Per FAA ATCSCC operations:
    - AFP applies to flights entering defined airspace
    - Airlines can substitute, swap, or reroute flights
    - CTAs are assigned based on capacity and demand
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    name: str = ""
    status: TFMProgramStatus = TFMProgramStatus.PLANNED

    # Flow constrained areas
    fcas: dict[str, FlowConstrainedArea] = field(default_factory=dict)

    # Timing
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    reason: TFMReason = TFMReason.WEATHER

    # Scope
    affected_routes: list[str] = field(default_factory=list)
    affected_destinations: list[str] = field(default_factory=list)

    # Slots
    slots: dict[str, AFPSlot] = field(default_factory=dict)

    # Statistics
    total_flights_affected: int = 0
    total_delay_minutes: float = 0.0
    reroutes_offered: int = 0
    reroutes_accepted: int = 0

    def add_fca(
        self,
        name: str,
        entry_fixes: list[str],
        entry_rate: int,
        altitude_min_fl: int = 0,
        altitude_max_fl: int = 600,
    ) -> FlowConstrainedArea:
        """Add a Flow Constrained Area to the AFP.

        Args:
            name: FCA name
            entry_fixes: Entry fix identifiers
            entry_rate: Aircraft per hour capacity
            altitude_min_fl: Minimum altitude (flight level)
            altitude_max_fl: Maximum altitude (flight level)

        Returns:
            Created FCA
        """
        fca = FlowConstrainedArea(
            name=name,
            entry_fixes=entry_fixes,
            entry_rate=entry_rate,
            altitude_min_fl=altitude_min_fl,
            altitude_max_fl=altitude_max_fl,
            is_active=True,
            reason=self.reason,
        )
        self.fcas[fca.id] = fca
        return fca

    def assign_cta(
        self,
        callsign: str,
        fca_id: str,
        entry_fix: str,
        original_eta: datetime,
        cta: datetime,
    ) -> AFPSlot:
        """Assign Controlled Time of Arrival to a flight.

        Args:
            callsign: Aircraft callsign
            fca_id: FCA identifier
            entry_fix: Entry fix for the CTA
            original_eta: Original ETA to entry fix
            cta: Assigned CTA

        Returns:
            Created slot
        """
        slot = AFPSlot(
            callsign=callsign,
            fca_id=fca_id,
            entry_fix=entry_fix,
            original_entry_time=original_eta,
            controlled_entry_time=cta,
            delay_minutes=(cta - original_eta).total_seconds() / 60.0,
        )

        self.slots[callsign] = slot
        self.total_flights_affected += 1
        self.total_delay_minutes += max(0, slot.delay_minutes)

        return slot

    def offer_reroute(
        self,
        callsign: str,
        additional_distance_nm: float,
    ) -> bool:
        """Offer reroute option to avoid FCA.

        Args:
            callsign: Aircraft callsign
            additional_distance_nm: Additional distance for reroute

        Returns:
            True if reroute offered
        """
        slot = self.slots.get(callsign)
        if not slot:
            return False

        slot.reroute_available = True
        slot.reroute_distance_nm = additional_distance_nm
        self.reroutes_offered += 1
        return True

    def accept_reroute(self, callsign: str) -> bool:
        """Accept reroute option.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if accepted
        """
        slot = self.slots.get(callsign)
        if not slot or not slot.reroute_available:
            return False

        # Clear delay, flight takes reroute
        slot.delay_minutes = 0.0
        slot.controlled_entry_time = None
        self.reroutes_accepted += 1
        return True

    def get_slot(self, callsign: str) -> Optional[AFPSlot]:
        """Get slot for a flight."""
        return self.slots.get(callsign)

    @property
    def is_active(self) -> bool:
        """Check if AFP is active."""
        return self.status == TFMProgramStatus.ACTIVE

    def get_statistics(self) -> dict:
        """Get AFP statistics."""
        return {
            "program_id": self.id,
            "name": self.name,
            "status": self.status.name,
            "fcas_count": len(self.fcas),
            "total_flights": self.total_flights_affected,
            "total_delay_minutes": self.total_delay_minutes,
            "average_delay": (
                self.total_delay_minutes / max(1, self.total_flights_affected)
            ),
            "reroutes_offered": self.reroutes_offered,
            "reroutes_accepted": self.reroutes_accepted,
            "reroute_acceptance_rate": (
                self.reroutes_accepted / max(1, self.reroutes_offered) * 100
            ),
        }


# =============================================================================
# DEPARTURE SEQUENCING PROGRAM (DSP) IMPLEMENTATION
# =============================================================================


class DepartureSequenceStatus(Enum):
    """Status of departure in sequence."""

    UNSEQUENCED = auto()  # Not yet sequenced
    QUEUED = auto()  # In departure queue
    CALL_FOR_RELEASE = auto()  # Ready for release
    RELEASED = auto()  # Release issued
    DEPARTED = auto()  # Has departed
    CANCELLED = auto()  # Cancelled


@dataclass
class DepartureSequenceEntry:
    """Entry in the departure sequence.

    Represents a flight's position in the departure sequence
    for a specific departure fix or route.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    origin: str = ""
    destination: str = ""

    # Sequencing
    departure_fix: str = ""  # SID exit fix
    route: str = ""
    sequence_number: int = 0

    # Times
    proposed_departure_time: Optional[datetime] = None  # PODT
    target_movement_time: Optional[datetime] = None  # TMAT - taxi from gate
    target_takeoff_time: Optional[datetime] = None  # TTOT - wheels up
    actual_departure_time: Optional[datetime] = None

    # Release
    status: DepartureSequenceStatus = DepartureSequenceStatus.UNSEQUENCED
    release_time: Optional[datetime] = None
    release_valid_until: Optional[datetime] = None

    # Delay
    delay_minutes: float = 0.0

    # Coordination
    mit_restriction: Optional[float] = None  # MIT to preceding aircraft
    metering_delay: float = 0.0  # Delay from arrival metering


@dataclass
class DepartureSequencer:
    """Departure Sequencing Program (DSP).

    Manages departure sequences to meet flow constraints and
    optimize runway utilization. Coordinates with arrival
    metering to balance airport capacity.

    Per FAA TBFM DSP:
    - Sequences departures by departure fix
    - Coordinates release times with TMU
    - Manages MIT restrictions between departures
    """

    airport_id: str = ""

    # Sequences by departure fix
    sequences: dict[str, list[DepartureSequenceEntry]] = field(default_factory=dict)

    # All entries by callsign
    entries: dict[str, DepartureSequenceEntry] = field(default_factory=dict)

    # Configuration
    default_mit_nm: float = 10.0  # Default miles-in-trail
    release_window_minutes: float = 3.0  # Release valid for this long
    taxi_time_minutes: float = 15.0  # Average taxi time

    # Active restrictions by departure fix
    mit_restrictions: dict[str, float] = field(default_factory=dict)

    # Statistics
    total_sequenced: int = 0
    total_released: int = 0
    total_delay_minutes: float = 0.0

    def add_mit_restriction(self, departure_fix: str, mit_nm: float) -> None:
        """Add MIT restriction for a departure fix.

        Args:
            departure_fix: Departure fix identifier
            mit_nm: Miles-in-trail required
        """
        self.mit_restrictions[departure_fix] = mit_nm

    def sequence_departure(
        self,
        callsign: str,
        origin: str,
        destination: str,
        departure_fix: str,
        proposed_departure_time: datetime,
        route: str = "",
    ) -> DepartureSequenceEntry:
        """Add a departure to the sequence.

        Args:
            callsign: Aircraft callsign
            origin: Origin airport
            destination: Destination airport
            departure_fix: SID exit fix
            proposed_departure_time: Proposed departure time
            route: Route string

        Returns:
            Created sequence entry
        """
        # Initialize sequence for this fix if needed
        if departure_fix not in self.sequences:
            self.sequences[departure_fix] = []

        sequence = self.sequences[departure_fix]

        # Determine sequence number
        sequence_number = len(sequence) + 1

        # Calculate target times
        ttot = proposed_departure_time
        tmat = ttot - timedelta(minutes=self.taxi_time_minutes)

        # Apply MIT restriction if exists
        mit = self.mit_restrictions.get(departure_fix, self.default_mit_nm)
        if sequence:
            last_entry = sequence[-1]
            if last_entry.target_takeoff_time:
                # Calculate minimum time based on MIT (assume 480 kts = 8 nm/min)
                min_spacing_minutes = mit / 8.0
                min_ttot = last_entry.target_takeoff_time + timedelta(
                    minutes=min_spacing_minutes
                )
                if ttot < min_ttot:
                    delay = (min_ttot - ttot).total_seconds() / 60.0
                    ttot = min_ttot
                    tmat = ttot - timedelta(minutes=self.taxi_time_minutes)

        entry = DepartureSequenceEntry(
            callsign=callsign,
            origin=origin,
            destination=destination,
            departure_fix=departure_fix,
            route=route,
            sequence_number=sequence_number,
            proposed_departure_time=proposed_departure_time,
            target_movement_time=tmat,
            target_takeoff_time=ttot,
            status=DepartureSequenceStatus.QUEUED,
            mit_restriction=mit,
            delay_minutes=(ttot - proposed_departure_time).total_seconds() / 60.0,
        )

        sequence.append(entry)
        self.entries[callsign] = entry
        self.total_sequenced += 1

        if entry.delay_minutes > 0:
            self.total_delay_minutes += entry.delay_minutes

        return entry

    def request_release(
        self,
        callsign: str,
        current_time: datetime,
    ) -> Optional[datetime]:
        """Request release for a departure.

        Args:
            callsign: Aircraft callsign
            current_time: Current time

        Returns:
            Release time if approved, None if denied
        """
        entry = self.entries.get(callsign)
        if not entry:
            return None

        if entry.status != DepartureSequenceStatus.QUEUED:
            return None

        # Check if ready for release
        if entry.target_takeoff_time and current_time < entry.target_takeoff_time - timedelta(
            minutes=self.taxi_time_minutes + self.release_window_minutes
        ):
            # Too early
            return None

        # Issue release
        entry.status = DepartureSequenceStatus.CALL_FOR_RELEASE
        entry.release_time = current_time
        entry.release_valid_until = current_time + timedelta(
            minutes=self.release_window_minutes
        )

        return entry.target_takeoff_time

    def issue_release(
        self,
        callsign: str,
        current_time: datetime,
    ) -> bool:
        """Issue departure release.

        Args:
            callsign: Aircraft callsign
            current_time: Current time

        Returns:
            True if release issued
        """
        entry = self.entries.get(callsign)
        if not entry:
            return False

        if entry.status not in (
            DepartureSequenceStatus.QUEUED,
            DepartureSequenceStatus.CALL_FOR_RELEASE,
        ):
            return False

        entry.status = DepartureSequenceStatus.RELEASED
        entry.release_time = current_time
        entry.release_valid_until = current_time + timedelta(
            minutes=self.release_window_minutes
        )
        self.total_released += 1

        logger.info(
            f"DSP: {callsign} released, valid until "
            f"{entry.release_valid_until.strftime('%H%M:%SZ')}"
        )

        return True

    def record_departure(
        self,
        callsign: str,
        departure_time: datetime,
    ) -> bool:
        """Record actual departure.

        Args:
            callsign: Aircraft callsign
            departure_time: Actual departure time

        Returns:
            True if recorded
        """
        entry = self.entries.get(callsign)
        if not entry:
            return False

        entry.status = DepartureSequenceStatus.DEPARTED
        entry.actual_departure_time = departure_time

        return True

    def cancel_departure(self, callsign: str) -> bool:
        """Cancel a departure from sequence.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if cancelled
        """
        entry = self.entries.get(callsign)
        if not entry:
            return False

        entry.status = DepartureSequenceStatus.CANCELLED

        # Remove from sequence
        sequence = self.sequences.get(entry.departure_fix)
        if sequence and entry in sequence:
            sequence.remove(entry)
            # Renumber remaining
            for i, e in enumerate(sequence):
                e.sequence_number = i + 1

        return True

    def get_sequence(
        self,
        departure_fix: str,
    ) -> list[DepartureSequenceEntry]:
        """Get departure sequence for a fix.

        Args:
            departure_fix: Departure fix

        Returns:
            List of sequence entries
        """
        return self.sequences.get(departure_fix, [])

    def get_entry(self, callsign: str) -> Optional[DepartureSequenceEntry]:
        """Get sequence entry for a flight.

        Args:
            callsign: Aircraft callsign

        Returns:
            Sequence entry if exists
        """
        return self.entries.get(callsign)

    def get_statistics(self) -> dict:
        """Get DSP statistics."""
        return {
            "airport": self.airport_id,
            "departure_fixes": list(self.sequences.keys()),
            "total_sequenced": self.total_sequenced,
            "total_released": self.total_released,
            "total_delay_minutes": self.total_delay_minutes,
            "average_delay": (
                self.total_delay_minutes / max(1, self.total_sequenced)
            ),
            "active_restrictions": self.mit_restrictions,
            "queued_by_fix": {
                fix: len([
                    e for e in entries
                    if e.status == DepartureSequenceStatus.QUEUED
                ])
                for fix, entries in self.sequences.items()
            },
        }


def create_afp(
    name: str,
    reason: TFMReason = TFMReason.WEATHER,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
) -> AirspaceFlowProgram:
    """Factory function to create an Airspace Flow Program.

    Args:
        name: AFP name
        reason: Reason for AFP
        start_time: Start time
        end_time: End time

    Returns:
        Configured AirspaceFlowProgram
    """
    return AirspaceFlowProgram(
        name=name,
        status=TFMProgramStatus.ACTIVE if start_time else TFMProgramStatus.PLANNED,
        start_time=start_time,
        end_time=end_time,
        reason=reason,
    )


def create_departure_sequencer(
    airport_id: str,
    default_mit_nm: float = 10.0,
    taxi_time_minutes: float = 15.0,
) -> DepartureSequencer:
    """Factory function to create a Departure Sequencer.

    Args:
        airport_id: Airport identifier
        default_mit_nm: Default miles-in-trail
        taxi_time_minutes: Average taxi time

    Returns:
        Configured DepartureSequencer
    """
    return DepartureSequencer(
        airport_id=airport_id,
        default_mit_nm=default_mit_nm,
        taxi_time_minutes=taxi_time_minutes,
    )
