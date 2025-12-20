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
