"""ATC fuel emergency handling procedures.

Implements ATC response to fuel emergencies per:
- AIM 5-5-15: Fuel State Awareness
- 7110.65 10-2-5: Fuel Dumping
- 7110.65 10-1-1: Emergency Determinations

MINIMUM FUEL: Advisory only - aircraft can accept little/no delay
MAYDAY FUEL: Emergency - requires priority handling
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional


class FuelEmergencyType(Enum):
    """Type of fuel emergency."""

    MINIMUM_FUEL = auto()  # Advisory - cannot accept delay
    EMERGENCY_FUEL = auto()  # MAYDAY - priority landing required


class FuelEmergencyStatus(Enum):
    """Status of fuel emergency handling."""

    DECLARED = auto()  # Just declared
    ACKNOWLEDGED = auto()  # ATC acknowledged
    PRIORITY_ASSIGNED = auto()  # Priority handling in effect
    VECTORS_ISSUED = auto()  # Expedited vectors issued
    ON_APPROACH = auto()  # Aircraft on approach
    LANDED = auto()  # Emergency resolved
    DIVERTED = auto()  # Diverted to alternate


@dataclass
class FuelStatusEvaluation:
    """Result of fuel status evaluation.

    Used for tactical fuel decisions per 14 CFR 91.167.
    """

    current_fuel_lbs: float
    fuel_at_destination: float
    reserve_required: float
    time_to_destination_min: float
    advisory_type: str = ""  # "normal", "minimum_fuel", "emergency"
    emergency_declared: bool = False
    recommendation: str = ""


@dataclass
class FuelEmergencyDeclaration:
    """Result of declaring a fuel emergency.

    Per AIM 5-5-15 and 7110.65 10-5-1.
    """

    callsign: str
    squawk: str = "7700"
    emergency_declared: bool = True
    immediate_priority: bool = True
    message: str = ""


@dataclass
class FuelEmergencyRecord:
    """Record of a fuel emergency.

    Per AIM 5-5-15, MINIMUM FUEL is advisory, MAYDAY FUEL is emergency.
    """

    callsign: str
    emergency_type: FuelEmergencyType
    status: FuelEmergencyStatus = FuelEmergencyStatus.DECLARED

    # Declaration details
    declared_at: datetime = field(default_factory=datetime.now)
    fuel_remaining_minutes: float = 0.0
    souls_on_board: Optional[int] = None

    # ATC response
    acknowledged_at: Optional[datetime] = None
    priority_assigned_at: Optional[datetime] = None
    assigned_runway: Optional[str] = None
    expected_approach_time: Optional[datetime] = None

    # Resolution
    resolved_at: Optional[datetime] = None
    resolution_notes: str = ""

    # Tracking
    position_updates: list[tuple[datetime, float, float]] = field(default_factory=list)

    def time_since_declaration(self, current_time: datetime) -> timedelta:
        """Get time since emergency was declared."""
        return current_time - self.declared_at

    @property
    def is_active(self) -> bool:
        """Check if emergency is still active."""
        return self.status not in (
            FuelEmergencyStatus.LANDED,
            FuelEmergencyStatus.DIVERTED
        )


@dataclass
class FuelEmergencyResponse:
    """ATC response to fuel emergency."""

    callsign: str
    acknowledged: bool = True
    priority_assigned: bool = False
    vector_heading: Optional[int] = None
    vector_altitude: Optional[int] = None
    assigned_runway: Optional[str] = None
    expect_approach: Optional[str] = None
    hold_cancelled: bool = False
    message: str = ""


class FuelEmergencyHandler:
    """Handles ATC response to fuel emergencies.

    Per 7110.65 10-1-1, controller shall:
    - Obtain pertinent information
    - Provide priority handling as necessary
    - Clear traffic and expedite approach

    For MINIMUM FUEL (advisory):
    - Note on flight strip
    - Avoid delays if possible
    - Not an emergency

    For MAYDAY FUEL (emergency):
    - Declare emergency if pilot hasn't
    - Priority over all other traffic
    - Clear runway, expedite approach
    - Alert ARFF
    """

    def __init__(self):
        """Initialize fuel emergency handler."""
        # Active emergencies by callsign
        self.active_emergencies: dict[str, FuelEmergencyRecord] = {}

        # History of resolved emergencies
        self.emergency_history: list[FuelEmergencyRecord] = []

        # Statistics
        self.total_minimum_fuel: int = 0
        self.total_fuel_emergencies: int = 0

    def receive_minimum_fuel(
        self,
        callsign: str,
        fuel_minutes: float,
        current_time: datetime
    ) -> FuelEmergencyResponse:
        """Handle MINIMUM FUEL advisory.

        Per AIM 5-5-15: "Advises ATC that an emergency situation
        is possible should any undue delay occur."

        This is NOT an emergency - advisory only.

        Args:
            callsign: Aircraft callsign
            fuel_minutes: Reported fuel remaining (minutes)
            current_time: Current simulation time

        Returns:
            ATC response
        """
        record = FuelEmergencyRecord(
            callsign=callsign,
            emergency_type=FuelEmergencyType.MINIMUM_FUEL,
            status=FuelEmergencyStatus.ACKNOWLEDGED,
            declared_at=current_time,
            fuel_remaining_minutes=fuel_minutes,
            acknowledged_at=current_time
        )

        self.active_emergencies[callsign] = record
        self.total_minimum_fuel += 1

        return FuelEmergencyResponse(
            callsign=callsign,
            acknowledged=True,
            priority_assigned=False,  # Not automatic for MINIMUM FUEL
            hold_cancelled=True,  # Cancel any assigned holding
            message=f"{callsign}, roger MINIMUM FUEL, no delay expected"
        )

    def receive_fuel_emergency(
        self,
        callsign: str,
        fuel_minutes: float,
        souls_on_board: Optional[int],
        current_time: datetime
    ) -> FuelEmergencyResponse:
        """Handle MAYDAY FUEL emergency.

        Per 7110.65 10-1-1: Provide priority handling.

        Args:
            callsign: Aircraft callsign
            fuel_minutes: Reported fuel remaining (minutes)
            souls_on_board: Number of persons on board
            current_time: Current simulation time

        Returns:
            ATC response with priority vectors
        """
        record = FuelEmergencyRecord(
            callsign=callsign,
            emergency_type=FuelEmergencyType.EMERGENCY_FUEL,
            status=FuelEmergencyStatus.PRIORITY_ASSIGNED,
            declared_at=current_time,
            fuel_remaining_minutes=fuel_minutes,
            souls_on_board=souls_on_board,
            acknowledged_at=current_time,
            priority_assigned_at=current_time
        )

        self.active_emergencies[callsign] = record
        self.total_fuel_emergencies += 1

        # Generate priority response
        return FuelEmergencyResponse(
            callsign=callsign,
            acknowledged=True,
            priority_assigned=True,
            hold_cancelled=True,
            message=(
                f"{callsign}, roger MAYDAY, fuel emergency, "
                f"emergency equipment standing by, "
                f"expect vectors for immediate approach"
            )
        )

    def assign_approach(
        self,
        callsign: str,
        runway: str,
        approach_type: str,
        current_time: datetime
    ) -> Optional[str]:
        """Assign approach to emergency aircraft.

        Args:
            callsign: Aircraft callsign
            runway: Assigned runway
            approach_type: Approach procedure name
            current_time: Current time

        Returns:
            Clearance message
        """
        record = self.active_emergencies.get(callsign)
        if not record:
            return None

        record.status = FuelEmergencyStatus.ON_APPROACH
        record.assigned_runway = runway

        if record.emergency_type == FuelEmergencyType.EMERGENCY_FUEL:
            return (
                f"{callsign}, cleared {approach_type} runway {runway}, "
                f"emergency equipment standing by"
            )
        else:
            return (
                f"{callsign}, cleared {approach_type} runway {runway}"
            )

    def report_landed(
        self,
        callsign: str,
        current_time: datetime
    ) -> None:
        """Report emergency aircraft has landed safely.

        Args:
            callsign: Aircraft callsign
            current_time: Current time
        """
        record = self.active_emergencies.get(callsign)
        if record:
            record.status = FuelEmergencyStatus.LANDED
            record.resolved_at = current_time
            record.resolution_notes = "Landed safely"

            # Move to history
            self.emergency_history.append(record)
            del self.active_emergencies[callsign]

    def report_diverted(
        self,
        callsign: str,
        divert_airport: str,
        current_time: datetime
    ) -> None:
        """Report emergency aircraft diverted to alternate.

        Args:
            callsign: Aircraft callsign
            divert_airport: Airport diverted to
            current_time: Current time
        """
        record = self.active_emergencies.get(callsign)
        if record:
            record.status = FuelEmergencyStatus.DIVERTED
            record.resolved_at = current_time
            record.resolution_notes = f"Diverted to {divert_airport}"

            # Move to history
            self.emergency_history.append(record)
            del self.active_emergencies[callsign]

    def upgrade_to_emergency(
        self,
        callsign: str,
        current_time: datetime
    ) -> Optional[FuelEmergencyResponse]:
        """Upgrade MINIMUM FUEL to emergency.

        If situation deteriorates, controller can declare emergency
        on behalf of pilot per 7110.65 10-1-1.

        Args:
            callsign: Aircraft callsign
            current_time: Current time

        Returns:
            Updated response if upgraded
        """
        record = self.active_emergencies.get(callsign)
        if not record:
            return None

        if record.emergency_type == FuelEmergencyType.MINIMUM_FUEL:
            record.emergency_type = FuelEmergencyType.EMERGENCY_FUEL
            record.status = FuelEmergencyStatus.PRIORITY_ASSIGNED
            record.priority_assigned_at = current_time

            self.total_fuel_emergencies += 1

            return FuelEmergencyResponse(
                callsign=callsign,
                acknowledged=True,
                priority_assigned=True,
                message=(
                    f"{callsign}, I am declaring an emergency on your behalf, "
                    f"expect priority handling"
                )
            )

        return None

    def get_active_emergencies(self) -> list[FuelEmergencyRecord]:
        """Get all active fuel emergencies.

        Returns:
            List of active emergency records
        """
        return list(self.active_emergencies.values())

    def get_emergency_status(self, callsign: str) -> Optional[FuelEmergencyRecord]:
        """Get status of specific emergency.

        Args:
            callsign: Aircraft callsign

        Returns:
            Emergency record if exists
        """
        return self.active_emergencies.get(callsign)

    def has_active_emergency(self, callsign: str) -> bool:
        """Check if aircraft has active fuel emergency.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if emergency is active
        """
        return callsign in self.active_emergencies

    def should_expedite(self, callsign: str) -> bool:
        """Determine if aircraft should be expedited.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if expedited handling needed
        """
        record = self.active_emergencies.get(callsign)
        if not record:
            return False

        # Always expedite MAYDAY
        if record.emergency_type == FuelEmergencyType.EMERGENCY_FUEL:
            return True

        # Expedite MINIMUM FUEL if fuel low
        if record.fuel_remaining_minutes < 30:
            return True

        return False

    def get_sequence_priority(self, callsign: str) -> int:
        """Get sequencing priority for aircraft.

        Lower number = higher priority.

        Args:
            callsign: Aircraft callsign

        Returns:
            Priority level (0 = highest)
        """
        record = self.active_emergencies.get(callsign)
        if not record:
            return 100  # Normal priority

        if record.emergency_type == FuelEmergencyType.EMERGENCY_FUEL:
            return 0  # Highest priority

        if record.emergency_type == FuelEmergencyType.MINIMUM_FUEL:
            return 10  # Elevated priority

        return 100

    def generate_report(self) -> dict:
        """Generate fuel emergency statistics report.

        Returns:
            Dict with emergency statistics
        """
        return {
            "active_minimum_fuel": sum(
                1 for r in self.active_emergencies.values()
                if r.emergency_type == FuelEmergencyType.MINIMUM_FUEL
            ),
            "active_emergencies": sum(
                1 for r in self.active_emergencies.values()
                if r.emergency_type == FuelEmergencyType.EMERGENCY_FUEL
            ),
            "total_minimum_fuel": self.total_minimum_fuel,
            "total_emergencies": self.total_fuel_emergencies,
            "resolution_rate": (
                len(self.emergency_history) / max(1, self.total_fuel_emergencies)
            ) * 100
        }

    def evaluate_fuel_status(
        self,
        current_fuel_lbs: float,
        destination_fuel_lbs: float,
        reserve_required_lbs: float,
        time_to_destination_min: float,
    ) -> FuelStatusEvaluation:
        """Evaluate fuel status for potential minimum fuel or emergency.

        Per 14 CFR 91.167 and AIM 5-5-15, evaluates whether aircraft should
        declare minimum fuel (advisory) or fuel emergency (MAYDAY).

        Args:
            current_fuel_lbs: Current fuel on board
            destination_fuel_lbs: Fuel required to reach destination
            reserve_required_lbs: Required reserve fuel (45 min for IFR)
            time_to_destination_min: Time to destination in minutes

        Returns:
            FuelStatusEvaluation with advisory type and recommendation
        """
        # Calculate expected fuel at destination
        fuel_at_destination = current_fuel_lbs - destination_fuel_lbs

        # Determine advisory type
        if fuel_at_destination < 2000:
            # Critical - below minimum safe landing fuel
            advisory_type = "emergency"
            emergency_declared = True
            recommendation = "Declare MAYDAY FUEL immediately"
        elif fuel_at_destination < reserve_required_lbs:
            # Below required reserves - declare minimum fuel
            advisory_type = "minimum_fuel"
            emergency_declared = False
            recommendation = "Declare MINIMUM FUEL to ATC"
        else:
            # Normal fuel state
            advisory_type = "normal"
            emergency_declared = False
            recommendation = "Fuel normal, continue as planned"

        return FuelStatusEvaluation(
            current_fuel_lbs=current_fuel_lbs,
            fuel_at_destination=fuel_at_destination,
            reserve_required=reserve_required_lbs,
            time_to_destination_min=time_to_destination_min,
            advisory_type=advisory_type,
            emergency_declared=emergency_declared,
            recommendation=recommendation,
        )

    def generate_minimum_fuel_call(self, callsign: str) -> str:
        """Generate minimum fuel advisory call per AIM 5-5-15.

        MINIMUM FUEL indicates an emergency situation is possible
        should any undue delay occur. It is NOT an emergency declaration.

        Args:
            callsign: Aircraft callsign

        Returns:
            Phraseology for minimum fuel declaration
        """
        return f"{callsign}, minimum fuel"

    def declare_fuel_emergency(self, callsign: str) -> FuelEmergencyDeclaration:
        """Declare fuel emergency per 7110.65 10-5-1.

        Fuel emergency (MAYDAY FUEL) requires:
        - Squawk 7700
        - Priority handling
        - ARFF standby

        Args:
            callsign: Aircraft callsign

        Returns:
            FuelEmergencyDeclaration with squawk 7700
        """
        return FuelEmergencyDeclaration(
            callsign=callsign,
            squawk="7700",
            emergency_declared=True,
            immediate_priority=True,
            message=f"{callsign}, MAYDAY MAYDAY MAYDAY, fuel emergency, "
                    f"request immediate priority handling"
        )


def create_fuel_emergency_handler() -> FuelEmergencyHandler:
    """Factory function to create fuel emergency handler.

    Returns:
        New FuelEmergencyHandler instance
    """
    return FuelEmergencyHandler()
