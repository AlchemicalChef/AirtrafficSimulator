"""
Maintenance check type definitions and intervals.

Defines check types (A, B, C, D) and aircraft-specific intervals
per MSG-3 maintenance program standards.

References:
- FAA AC 121-22C: Air Carrier Maintenance Programs
- FAA AC 43-218: Parts Manufacturer Approvals
- MSG-3: Maintenance Program Development Document
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, Dict


class CheckType(Enum):
    """
    Aircraft maintenance check types per MSG-3 maintenance program.

    A-Check: Light maintenance, systems inspections
    B-Check: Intermediate check (largely phased into A-checks at most carriers)
    C-Check: Heavy maintenance, detailed structural inspection
    D-Check: Major overhaul, complete structural inspection and systems overhaul
    """
    A_CHECK = auto()
    B_CHECK = auto()
    C_CHECK = auto()
    D_CHECK = auto()

    # Line maintenance (between checks)
    DAILY = auto()
    WEEKLY = auto()

    # Component-specific
    ENGINE_OVERHAUL = auto()
    LANDING_GEAR_OVERHAUL = auto()
    APU_OVERHAUL = auto()


@dataclass
class CheckInterval:
    """
    Maintenance check interval thresholds.

    An aircraft is due for a check when ANY threshold is reached:
    - flight_hours: Total flight hours since last check
    - flight_cycles: Total cycles (takeoff/landing pairs) since last check
    - calendar_days: Calendar days since last check

    Attributes:
        check_type: Type of maintenance check
        flight_hours: Flight hours limit (or None if not applicable)
        flight_cycles: Flight cycles limit (or None if not applicable)
        calendar_days: Calendar days limit (or None if not applicable)
        typical_duration_hours: Expected duration of the check in hours
        requires_hangar: Whether the check requires hangar facilities
        description: Human-readable description of check scope
    """
    check_type: CheckType
    flight_hours: Optional[float] = None
    flight_cycles: Optional[int] = None
    calendar_days: Optional[int] = None
    typical_duration_hours: float = 8.0
    requires_hangar: bool = False
    description: str = ""

    def is_due(
        self,
        hours_since_check: float,
        cycles_since_check: int,
        days_since_check: int,
    ) -> bool:
        """Check if maintenance is due based on any threshold being exceeded."""
        if self.flight_hours and hours_since_check >= self.flight_hours:
            return True
        if self.flight_cycles and cycles_since_check >= self.flight_cycles:
            return True
        if self.calendar_days and days_since_check >= self.calendar_days:
            return True
        return False

    def get_remaining(
        self,
        hours_since_check: float,
        cycles_since_check: int,
        days_since_check: int,
    ) -> Dict[str, float]:
        """Get remaining time/cycles until check is due."""
        remaining = {}
        if self.flight_hours:
            remaining["hours"] = max(0, self.flight_hours - hours_since_check)
        if self.flight_cycles:
            remaining["cycles"] = max(0, self.flight_cycles - cycles_since_check)
        if self.calendar_days:
            remaining["days"] = max(0, self.calendar_days - days_since_check)
        return remaining


# Standard check intervals by aircraft type
# Based on typical airline maintenance programs and OEM MPD recommendations

BOEING_CHECK_INTERVALS = {
    # Boeing 737 family (737-700/800/900, 737 MAX)
    "B737": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=500,
            flight_cycles=300,
            calendar_days=60,
            typical_duration_hours=12,
            requires_hangar=False,
            description="Systems inspection, lubrication, operational checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=5000,
            flight_cycles=2500,
            calendar_days=600,  # ~20 months
            typical_duration_hours=168,  # 1 week
            requires_hangar=True,
            description="Detailed structural inspection, systems overhaul",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=25000,
            flight_cycles=6000,
            calendar_days=2190,  # ~6 years
            typical_duration_hours=1344,  # 8 weeks
            requires_hangar=True,
            description="Complete structural inspection, major overhaul",
        ),
    },
    # Boeing 737 MAX specific (slightly extended intervals)
    "B38M": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=600,
            flight_cycles=350,
            calendar_days=75,
            typical_duration_hours=10,
            requires_hangar=False,
            description="Systems inspection, MCAS system check",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=6000,
            flight_cycles=3000,
            calendar_days=720,  # 24 months
            typical_duration_hours=168,
            requires_hangar=True,
            description="Detailed structural inspection, FCC verification",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=30000,
            flight_cycles=7500,
            calendar_days=2555,  # ~7 years
            typical_duration_hours=1344,
            requires_hangar=True,
            description="Complete structural inspection, major overhaul",
        ),
    },
    # Boeing 777
    "B777": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=600,
            flight_cycles=300,
            calendar_days=90,
            typical_duration_hours=16,
            requires_hangar=False,
            description="Systems inspection, widebody checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=6000,
            flight_cycles=2000,
            calendar_days=730,  # 24 months
            typical_duration_hours=336,  # 2 weeks
            requires_hangar=True,
            description="Heavy structural inspection",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=30000,
            flight_cycles=5000,
            calendar_days=2920,  # 8 years
            typical_duration_hours=1680,  # 10 weeks
            requires_hangar=True,
            description="Major overhaul, composite inspection",
        ),
    },
    # Boeing 787 Dreamliner (extended intervals due to composite structure)
    "B787": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=1000,
            flight_cycles=500,
            calendar_days=120,
            typical_duration_hours=14,
            requires_hangar=False,
            description="Systems inspection, battery monitoring verification",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=6000,
            flight_cycles=2000,
            calendar_days=730,  # 24 months
            typical_duration_hours=336,
            requires_hangar=True,
            description="Composite structure NDT, systems overhaul",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=36000,
            flight_cycles=6000,
            calendar_days=4380,  # 12 years
            typical_duration_hours=1344,
            requires_hangar=True,
            description="Major structural inspection, battery system overhaul",
        ),
    },
    # Boeing 747
    "B747": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=600,
            flight_cycles=200,
            calendar_days=90,
            typical_duration_hours=20,
            requires_hangar=False,
            description="Systems inspection, 4-engine checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=6000,
            flight_cycles=1500,
            calendar_days=730,
            typical_duration_hours=504,  # 3 weeks
            requires_hangar=True,
            description="Heavy structural inspection",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=30000,
            flight_cycles=4000,
            calendar_days=3650,  # 10 years
            typical_duration_hours=2016,  # 12 weeks
            requires_hangar=True,
            description="Major overhaul, fatigue-critical structure",
        ),
    },
    # Boeing 757
    "B757": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=500,
            flight_cycles=300,
            calendar_days=60,
            typical_duration_hours=14,
            requires_hangar=False,
            description="Systems inspection, RB211/PW2000 checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=5000,
            flight_cycles=2500,
            calendar_days=600,
            typical_duration_hours=240,  # 10 days
            requires_hangar=True,
            description="Structural inspection, aging aircraft program",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=25000,
            flight_cycles=6000,
            calendar_days=2190,  # 6 years
            typical_duration_hours=1512,  # 9 weeks
            requires_hangar=True,
            description="Major overhaul, CPCP corrosion inspection",
        ),
    },
    # Boeing 767
    "B767": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=600,
            flight_cycles=300,
            calendar_days=75,
            typical_duration_hours=16,
            requires_hangar=False,
            description="Widebody systems inspection",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=6000,
            flight_cycles=2000,
            calendar_days=730,
            typical_duration_hours=336,  # 2 weeks
            requires_hangar=True,
            description="Structural inspection, CF6/PW4000 checks",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=30000,
            flight_cycles=5000,
            calendar_days=2920,  # 8 years
            typical_duration_hours=1680,  # 10 weeks
            requires_hangar=True,
            description="Major overhaul, aging aircraft inspection",
        ),
    },
}

AIRBUS_CHECK_INTERVALS = {
    # Airbus A220 (formerly Bombardier C-Series)
    "A220": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=750,
            flight_cycles=600,
            calendar_days=90,
            typical_duration_hours=8,
            requires_hangar=False,
            description="Systems inspection, PW1500G checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=7500,
            flight_cycles=5000,
            calendar_days=1095,
            typical_duration_hours=144,  # 6 days
            requires_hangar=True,
            description="Composite/aluminum hybrid structure inspection",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=36000,
            flight_cycles=24000,
            calendar_days=4380,  # 12 years
            typical_duration_hours=1008,
            requires_hangar=True,
            description="Major overhaul, composite structure inspection",
        ),
    },
    # Airbus A320 family (A318/A319/A320/A321)
    "A320": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=750,
            flight_cycles=500,
            calendar_days=90,
            typical_duration_hours=10,
            requires_hangar=False,
            description="ECAM-guided systems inspection",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=7500,
            flight_cycles=5000,
            calendar_days=1095,  # 36 months
            typical_duration_hours=168,
            requires_hangar=True,
            description="Detailed structural, FBW system checks",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=30000,
            flight_cycles=20000,
            calendar_days=4380,  # 12 years
            typical_duration_hours=1344,
            requires_hangar=True,
            description="Major overhaul, wing box inspection",
        ),
    },
    # Airbus A320neo family (A20N/A21N)
    "A20N": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=850,
            flight_cycles=600,
            calendar_days=100,
            typical_duration_hours=10,
            requires_hangar=False,
            description="ECAM-guided systems, LEAP/PW1100G checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=8000,
            flight_cycles=5500,
            calendar_days=1095,
            typical_duration_hours=168,
            requires_hangar=True,
            description="Enhanced structural inspection",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=36000,
            flight_cycles=24000,
            calendar_days=4380,
            typical_duration_hours=1176,  # Slightly less due to enhanced design
            requires_hangar=True,
            description="Major overhaul, sharklet inspection",
        ),
    },
    # Airbus A330
    "A330": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=800,
            flight_cycles=400,
            calendar_days=120,
            typical_duration_hours=14,
            requires_hangar=False,
            description="Widebody systems inspection",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=10000,
            flight_cycles=3000,
            calendar_days=730,
            typical_duration_hours=336,
            requires_hangar=True,
            description="Heavy structural, CF6/Trent inspection",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=36000,
            flight_cycles=9000,
            calendar_days=4380,
            typical_duration_hours=1680,
            requires_hangar=True,
            description="Major overhaul, wing/fuselage join inspection",
        ),
    },
    # Airbus A340
    "A340": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=700,
            flight_cycles=350,
            calendar_days=100,
            typical_duration_hours=18,
            requires_hangar=False,
            description="4-engine systems inspection, CFM56/Trent 500 checks",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=8000,
            flight_cycles=2500,
            calendar_days=730,
            typical_duration_hours=420,  # 2.5 weeks
            requires_hangar=True,
            description="Heavy structural, 4-engine overhaul planning",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=32000,
            flight_cycles=8000,
            calendar_days=3650,  # 10 years
            typical_duration_hours=1848,  # 11 weeks
            requires_hangar=True,
            description="Major overhaul, center wing box inspection",
        ),
    },
    # Airbus A350 XWB (extended intervals - composite structure)
    "A350": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=1000,
            flight_cycles=500,
            calendar_days=150,
            typical_duration_hours=12,
            requires_hangar=False,
            description="Composite airframe inspection",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=12000,
            flight_cycles=4000,
            calendar_days=1095,
            typical_duration_hours=280,
            requires_hangar=True,
            description="NDT composite inspection, Trent XWB checks",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=72000,
            flight_cycles=18000,
            calendar_days=4380,
            typical_duration_hours=1008,  # Reduced due to composite
            requires_hangar=True,
            description="Major structural, composite repair assessment",
        ),
    },
    # Airbus A380
    "A380": {
        CheckType.A_CHECK: CheckInterval(
            check_type=CheckType.A_CHECK,
            flight_hours=800,
            flight_cycles=400,
            calendar_days=120,
            typical_duration_hours=24,
            requires_hangar=False,  # Line maintenance
            description="Super systems inspection",
        ),
        CheckType.C_CHECK: CheckInterval(
            check_type=CheckType.C_CHECK,
            flight_hours=10000,
            flight_cycles=2500,
            calendar_days=730,
            typical_duration_hours=504,  # 3 weeks
            requires_hangar=True,
            description="Heavy structural, 4-engine GP7200/Trent 900 checks",
        ),
        CheckType.D_CHECK: CheckInterval(
            check_type=CheckType.D_CHECK,
            flight_hours=36000,
            flight_cycles=9000,
            calendar_days=4380,
            typical_duration_hours=2352,  # 14 weeks
            requires_hangar=True,
            description="Major overhaul, wing root inspection",
        ),
    },
}

# Combined intervals for all aircraft
AIRCRAFT_CHECK_INTERVALS: Dict[str, Dict[CheckType, CheckInterval]] = {
    **BOEING_CHECK_INTERVALS,
    **AIRBUS_CHECK_INTERVALS,
}

# Type aliases for commonly used aircraft (ICAO type designators)

# Boeing 737 family
AIRCRAFT_CHECK_INTERVALS["B731"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-100
AIRCRAFT_CHECK_INTERVALS["B732"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-200
AIRCRAFT_CHECK_INTERVALS["B733"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-300
AIRCRAFT_CHECK_INTERVALS["B734"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-400
AIRCRAFT_CHECK_INTERVALS["B735"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-500
AIRCRAFT_CHECK_INTERVALS["B736"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-600
AIRCRAFT_CHECK_INTERVALS["B737"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-700
AIRCRAFT_CHECK_INTERVALS["B738"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-800
AIRCRAFT_CHECK_INTERVALS["B739"] = AIRCRAFT_CHECK_INTERVALS["B737"]  # 737-900

# Boeing 737 MAX family
AIRCRAFT_CHECK_INTERVALS["B37M"] = AIRCRAFT_CHECK_INTERVALS["B38M"]  # MAX 7
AIRCRAFT_CHECK_INTERVALS["B39M"] = AIRCRAFT_CHECK_INTERVALS["B38M"]  # MAX 9
AIRCRAFT_CHECK_INTERVALS["B3XM"] = AIRCRAFT_CHECK_INTERVALS["B38M"]  # MAX 10

# Boeing 757
AIRCRAFT_CHECK_INTERVALS["B752"] = AIRCRAFT_CHECK_INTERVALS["B757"]  # 757-200
AIRCRAFT_CHECK_INTERVALS["B753"] = AIRCRAFT_CHECK_INTERVALS["B757"]  # 757-300

# Boeing 767
AIRCRAFT_CHECK_INTERVALS["B762"] = AIRCRAFT_CHECK_INTERVALS["B767"]  # 767-200
AIRCRAFT_CHECK_INTERVALS["B763"] = AIRCRAFT_CHECK_INTERVALS["B767"]  # 767-300
AIRCRAFT_CHECK_INTERVALS["B764"] = AIRCRAFT_CHECK_INTERVALS["B767"]  # 767-400

# Boeing 777
AIRCRAFT_CHECK_INTERVALS["B772"] = AIRCRAFT_CHECK_INTERVALS["B777"]  # 777-200
AIRCRAFT_CHECK_INTERVALS["B773"] = AIRCRAFT_CHECK_INTERVALS["B777"]  # 777-300
AIRCRAFT_CHECK_INTERVALS["B77W"] = AIRCRAFT_CHECK_INTERVALS["B777"]  # 777-300ER
AIRCRAFT_CHECK_INTERVALS["B77L"] = AIRCRAFT_CHECK_INTERVALS["B777"]  # 777-200LR
AIRCRAFT_CHECK_INTERVALS["B778"] = AIRCRAFT_CHECK_INTERVALS["B777"]  # 777-8
AIRCRAFT_CHECK_INTERVALS["B779"] = AIRCRAFT_CHECK_INTERVALS["B777"]  # 777-9

# Boeing 787
AIRCRAFT_CHECK_INTERVALS["B788"] = AIRCRAFT_CHECK_INTERVALS["B787"]  # 787-8
AIRCRAFT_CHECK_INTERVALS["B789"] = AIRCRAFT_CHECK_INTERVALS["B787"]  # 787-9
AIRCRAFT_CHECK_INTERVALS["B78X"] = AIRCRAFT_CHECK_INTERVALS["B787"]  # 787-10

# Boeing 747
AIRCRAFT_CHECK_INTERVALS["B741"] = AIRCRAFT_CHECK_INTERVALS["B747"]  # 747-100
AIRCRAFT_CHECK_INTERVALS["B742"] = AIRCRAFT_CHECK_INTERVALS["B747"]  # 747-200
AIRCRAFT_CHECK_INTERVALS["B743"] = AIRCRAFT_CHECK_INTERVALS["B747"]  # 747-300
AIRCRAFT_CHECK_INTERVALS["B744"] = AIRCRAFT_CHECK_INTERVALS["B747"]  # 747-400
AIRCRAFT_CHECK_INTERVALS["B748"] = AIRCRAFT_CHECK_INTERVALS["B747"]  # 747-8

# Airbus A220 (Bombardier C-Series)
AIRCRAFT_CHECK_INTERVALS["BCS1"] = AIRCRAFT_CHECK_INTERVALS["A220"]  # A220-100
AIRCRAFT_CHECK_INTERVALS["BCS3"] = AIRCRAFT_CHECK_INTERVALS["A220"]  # A220-300
AIRCRAFT_CHECK_INTERVALS["A223"] = AIRCRAFT_CHECK_INTERVALS["A220"]  # A220-300 alt

# Airbus A320 family
AIRCRAFT_CHECK_INTERVALS["A318"] = AIRCRAFT_CHECK_INTERVALS["A320"]
AIRCRAFT_CHECK_INTERVALS["A319"] = AIRCRAFT_CHECK_INTERVALS["A320"]
AIRCRAFT_CHECK_INTERVALS["A321"] = AIRCRAFT_CHECK_INTERVALS["A320"]

# Airbus A320neo family
AIRCRAFT_CHECK_INTERVALS["A19N"] = AIRCRAFT_CHECK_INTERVALS["A20N"]  # A319neo
AIRCRAFT_CHECK_INTERVALS["A21N"] = AIRCRAFT_CHECK_INTERVALS["A20N"]  # A321neo

# Airbus A330
AIRCRAFT_CHECK_INTERVALS["A332"] = AIRCRAFT_CHECK_INTERVALS["A330"]  # A330-200
AIRCRAFT_CHECK_INTERVALS["A333"] = AIRCRAFT_CHECK_INTERVALS["A330"]  # A330-300
AIRCRAFT_CHECK_INTERVALS["A338"] = AIRCRAFT_CHECK_INTERVALS["A330"]  # A330-800neo
AIRCRAFT_CHECK_INTERVALS["A339"] = AIRCRAFT_CHECK_INTERVALS["A330"]  # A330-900neo

# Airbus A340
AIRCRAFT_CHECK_INTERVALS["A342"] = AIRCRAFT_CHECK_INTERVALS["A340"]  # A340-200
AIRCRAFT_CHECK_INTERVALS["A343"] = AIRCRAFT_CHECK_INTERVALS["A340"]  # A340-300
AIRCRAFT_CHECK_INTERVALS["A345"] = AIRCRAFT_CHECK_INTERVALS["A340"]  # A340-500
AIRCRAFT_CHECK_INTERVALS["A346"] = AIRCRAFT_CHECK_INTERVALS["A340"]  # A340-600

# Airbus A350
AIRCRAFT_CHECK_INTERVALS["A359"] = AIRCRAFT_CHECK_INTERVALS["A350"]  # A350-900
AIRCRAFT_CHECK_INTERVALS["A35K"] = AIRCRAFT_CHECK_INTERVALS["A350"]  # A350-1000

# Airbus A380
AIRCRAFT_CHECK_INTERVALS["A388"] = AIRCRAFT_CHECK_INTERVALS["A380"]  # A380-800


def get_check_interval(
    aircraft_type: str,
    check_type: CheckType,
) -> Optional[CheckInterval]:
    """
    Get the check interval for a specific aircraft type and check type.

    Args:
        aircraft_type: ICAO aircraft type code (e.g., "B738", "A320")
        check_type: Type of maintenance check

    Returns:
        CheckInterval if found, None otherwise
    """
    type_intervals = AIRCRAFT_CHECK_INTERVALS.get(aircraft_type.upper())
    if type_intervals:
        return type_intervals.get(check_type)
    return None


def get_all_check_intervals(aircraft_type: str) -> Dict[CheckType, CheckInterval]:
    """
    Get all check intervals for a specific aircraft type.

    Args:
        aircraft_type: ICAO aircraft type code

    Returns:
        Dictionary of CheckType to CheckInterval
    """
    return AIRCRAFT_CHECK_INTERVALS.get(aircraft_type.upper(), {})


# Engine-specific overhaul intervals (shop visits)
ENGINE_OVERHAUL_INTERVALS = {
    # Boeing engines
    "CFM56-7B": {"hours": 20000, "cycles": 20000},  # B737
    "LEAP-1B": {"hours": 25000, "cycles": 25000},  # B737 MAX
    "GE90": {"hours": 15000, "cycles": 6000},  # B777
    "GEnx": {"hours": 20000, "cycles": 6000},  # B787
    "PW4000-112": {"hours": 15000, "cycles": 5000},  # B777 (enhanced monitoring per AD)

    # Airbus engines
    "CFM56-5B": {"hours": 20000, "cycles": 20000},  # A320
    "LEAP-1A": {"hours": 25000, "cycles": 25000},  # A320neo
    "PW1100G": {"hours": 25000, "cycles": 25000},  # A320neo
    "CF6-80": {"hours": 18000, "cycles": 6000},  # A330
    "Trent700": {"hours": 18000, "cycles": 6000},  # A330
    "TrentXWB": {"hours": 25000, "cycles": 8000},  # A350
    "GP7200": {"hours": 15000, "cycles": 4000},  # A380
    "Trent900": {"hours": 15000, "cycles": 4000},  # A380
}

# Landing gear overhaul intervals
LANDING_GEAR_OVERHAUL = {
    "narrowbody": {"cycles": 20000, "years": 10},
    "widebody": {"cycles": 15000, "years": 12},
    "super": {"cycles": 12000, "years": 12},  # A380
}
