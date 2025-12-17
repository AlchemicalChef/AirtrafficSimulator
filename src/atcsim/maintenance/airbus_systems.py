"""
Airbus aircraft-specific system monitoring and compliance.

Provides monitoring for Airbus-specific systems including ECAM status,
flight control law modes, and engine variant parameters.

References:
- Airbus FCOM (Flight Crew Operating Manual)
- EASA CS-25 Certification Specifications
- Airbus Service Information
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Dict, List, Optional


logger = logging.getLogger(__name__)


# =============================================================================
# Flight Control Laws (Fly-by-Wire)
# =============================================================================

class FlightControlLaw(Enum):
    """
    Airbus flight control law modes.

    The fly-by-wire system operates in different laws based on
    system health and flight conditions.
    """
    NORMAL_LAW = auto()      # Full envelope protection
    ALTERNATE_LAW_1 = auto() # Reduced protections (no AOA protection)
    ALTERNATE_LAW_2 = auto() # Load factor limiting only
    DIRECT_LAW = auto()      # No protections, direct stick-to-surface
    ABNORMAL_LAW = auto()    # Transitional state

    def has_full_protection(self) -> bool:
        """Check if law provides full envelope protection."""
        return self == FlightControlLaw.NORMAL_LAW

    def get_protections(self) -> List[str]:
        """Get list of active protections for this law."""
        protections = {
            FlightControlLaw.NORMAL_LAW: [
                "Alpha floor", "Alpha max", "Load factor limiting",
                "Pitch attitude limiting", "Bank angle limiting",
                "Overspeed protection", "High AOA protection",
            ],
            FlightControlLaw.ALTERNATE_LAW_1: [
                "Load factor limiting", "Low speed stability",
            ],
            FlightControlLaw.ALTERNATE_LAW_2: [
                "Load factor limiting",
            ],
            FlightControlLaw.DIRECT_LAW: [],
            FlightControlLaw.ABNORMAL_LAW: [],
        }
        return protections.get(self, [])


class HydraulicSystem(Enum):
    """Airbus hydraulic systems (A320 family uses Blue, Green, Yellow)."""
    BLUE = auto()
    GREEN = auto()
    YELLOW = auto()


class HydraulicStatus(Enum):
    """Hydraulic system status."""
    NORMAL = auto()
    LOW_PRESSURE = auto()
    LOW_QUANTITY = auto()
    OVERHEAT = auto()
    FAILED = auto()


# =============================================================================
# ECAM System Status
# =============================================================================

class ECAMWarningLevel(Enum):
    """ECAM warning levels."""
    NORMAL = auto()
    ADVISORY = auto()      # Blue/Green - status information
    CAUTION = auto()       # Amber - awareness required
    WARNING = auto()       # Red - immediate action required


@dataclass
class ECAMMessage:
    """An ECAM (Electronic Centralised Aircraft Monitor) message."""
    message_code: str
    title: str
    level: ECAMWarningLevel
    ata_chapter: int
    triggered_at: Optional[datetime] = None
    acknowledged: bool = False
    procedure_complete: bool = False


@dataclass
class ECAMSystemStatus:
    """
    ECAM system status monitoring for Airbus aircraft.

    Tracks system health across all ECAM-monitored systems.
    """
    tail_number: str
    aircraft_type: str  # "A320", "A330", "A350", "A380"

    # Active messages
    active_warnings: List[ECAMMessage] = field(default_factory=list)
    active_cautions: List[ECAMMessage] = field(default_factory=list)
    active_advisories: List[ECAMMessage] = field(default_factory=list)

    # Flight control status
    current_flight_law: FlightControlLaw = FlightControlLaw.NORMAL_LAW
    sidestick_priority: str = "NORMAL"  # "CAPT", "FO", "NORMAL"

    # Hydraulic systems (A320 family)
    blue_system: HydraulicStatus = HydraulicStatus.NORMAL
    green_system: HydraulicStatus = HydraulicStatus.NORMAL
    yellow_system: HydraulicStatus = HydraulicStatus.NORMAL

    # Electrical
    ac_bus_1: str = "NORMAL"
    ac_bus_2: str = "NORMAL"
    dc_bus_1: str = "NORMAL"
    dc_bus_2: str = "NORMAL"
    emergency_generator: str = "AVAILABLE"

    # Pneumatics/Air conditioning
    pack_1_status: str = "NORMAL"
    pack_2_status: str = "NORMAL"
    bleed_1: str = "ON"
    bleed_2: str = "ON"
    apu_bleed: str = "OFF"

    # Fuel
    fuel_quantity_kg: float = 0.0
    fuel_imbalance: bool = False
    fuel_temp_low: bool = False

    def add_warning(
        self,
        code: str,
        title: str,
        ata_chapter: int,
    ) -> None:
        """Add a WARNING level ECAM message."""
        msg = ECAMMessage(
            message_code=code,
            title=title,
            level=ECAMWarningLevel.WARNING,
            ata_chapter=ata_chapter,
            triggered_at=datetime.now(),
        )
        self.active_warnings.append(msg)
        logger.warning(f"ECAM WARNING on {self.tail_number}: {code} - {title}")

    def add_caution(
        self,
        code: str,
        title: str,
        ata_chapter: int,
    ) -> None:
        """Add a CAUTION level ECAM message."""
        msg = ECAMMessage(
            message_code=code,
            title=title,
            level=ECAMWarningLevel.CAUTION,
            ata_chapter=ata_chapter,
            triggered_at=datetime.now(),
        )
        self.active_cautions.append(msg)
        logger.info(f"ECAM CAUTION on {self.tail_number}: {code} - {title}")

    def get_dispatch_restrictions(self) -> List[str]:
        """Get dispatch restrictions based on ECAM status."""
        restrictions = []

        # Flight control law restrictions
        if self.current_flight_law != FlightControlLaw.NORMAL_LAW:
            restrictions.append(
                f"Flight control: {self.current_flight_law.name} - "
                f"reduced protections"
            )

        # Hydraulic restrictions
        failed_hyd = []
        if self.blue_system == HydraulicStatus.FAILED:
            failed_hyd.append("BLUE")
        if self.green_system == HydraulicStatus.FAILED:
            failed_hyd.append("GREEN")
        if self.yellow_system == HydraulicStatus.FAILED:
            failed_hyd.append("YELLOW")

        if len(failed_hyd) >= 2:
            restrictions.append(f"Multiple hydraulic failures: {failed_hyd}")
        elif len(failed_hyd) == 1:
            restrictions.append(f"Hydraulic {failed_hyd[0]} failed - MEL restrictions apply")

        # Active warnings block dispatch
        if self.active_warnings:
            for warn in self.active_warnings:
                restrictions.append(f"ECAM WARNING: {warn.title}")

        return restrictions

    def can_dispatch(self) -> tuple[bool, List[str]]:
        """Check if aircraft can dispatch based on ECAM status."""
        restrictions = self.get_dispatch_restrictions()
        # Warnings block dispatch
        has_warnings = len(self.active_warnings) > 0
        return not has_warnings, restrictions


# =============================================================================
# Engine Variants
# =============================================================================

class AirbusEngineType(Enum):
    """Airbus engine variants."""
    # A320 family
    CFM56_5B = auto()      # A320ceo
    V2500 = auto()         # A320ceo
    LEAP_1A = auto()       # A320neo
    PW1100G = auto()       # A320neo

    # A330
    CF6_80E = auto()
    TRENT_700 = auto()
    PW4000 = auto()

    # A350
    TRENT_XWB = auto()

    # A380
    GP7200 = auto()
    TRENT_900 = auto()


@dataclass
class AirbusEngineMonitor:
    """
    Airbus engine monitoring.

    Tracks engine parameters for maintenance planning.
    """
    tail_number: str
    engine_position: int  # 1, 2, 3, 4
    engine_type: AirbusEngineType
    engine_serial: str

    # Time tracking
    total_hours: float = 0.0
    total_cycles: int = 0
    hours_since_overhaul: float = 0.0
    cycles_since_overhaul: int = 0

    # Current parameters
    n1_vibration: float = 0.0
    n2_vibration: float = 0.0
    oil_quantity_percent: float = 100.0
    oil_temp_c: float = 80.0
    egt_margin_c: float = 50.0  # Margin from redline

    # Trend monitoring
    egt_trend: str = "STABLE"  # "STABLE", "INCREASING", "DECREASING"
    oil_consumption_trend: str = "NORMAL"

    # Maintenance status
    last_borescope_date: Optional[datetime] = None
    next_shop_visit_hours: Optional[float] = None

    # Engine limits by type
    OVERHAUL_INTERVALS = {
        AirbusEngineType.CFM56_5B: 20000,
        AirbusEngineType.LEAP_1A: 25000,
        AirbusEngineType.PW1100G: 25000,
        AirbusEngineType.TRENT_700: 18000,
        AirbusEngineType.TRENT_XWB: 25000,
        AirbusEngineType.GP7200: 15000,
        AirbusEngineType.TRENT_900: 15000,
    }

    def hours_until_overhaul(self) -> float:
        """Calculate hours remaining until overhaul."""
        interval = self.OVERHAUL_INTERVALS.get(self.engine_type, 20000)
        return max(0, interval - self.hours_since_overhaul)

    def check_status(self) -> tuple[bool, List[str]]:
        """Check engine status for dispatch."""
        issues = []

        if self.oil_quantity_percent < 70:
            issues.append(f"Engine {self.engine_position}: Low oil quantity")

        if self.n1_vibration > 3.0 or self.n2_vibration > 3.0:
            issues.append(f"Engine {self.engine_position}: High vibration")

        if self.egt_margin_c < 10:
            issues.append(f"Engine {self.engine_position}: Low EGT margin")

        return len(issues) == 0, issues


# =============================================================================
# A350/A380 Composite Structure Monitoring
# =============================================================================

@dataclass
class CompositeStructureStatus:
    """
    Composite structure monitoring for A350/A380.

    These aircraft have significant composite content requiring
    specialized inspection and repair tracking.
    """
    tail_number: str
    aircraft_type: str  # "A350" or "A380"

    # Structural zones inspected
    last_visual_inspection: Optional[datetime] = None
    last_ndt_inspection: Optional[datetime] = None

    # Damage and repair history
    known_repairs: List[Dict] = field(default_factory=list)
    impact_events: List[Dict] = field(default_factory=list)

    # A350 specific (53% composite by weight)
    fuselage_panels_status: str = "NORMAL"
    wing_skin_status: str = "NORMAL"
    empennage_status: str = "NORMAL"

    # Moisture ingress tracking (critical for composite)
    moisture_readings: Dict[str, float] = field(default_factory=dict)

    def add_impact_event(
        self,
        location: str,
        energy_level: str,
        date: Optional[datetime] = None,
    ) -> None:
        """Record an impact event for investigation."""
        self.impact_events.append({
            "location": location,
            "energy_level": energy_level,  # "LOW", "MEDIUM", "HIGH"
            "date": date or datetime.now(),
            "inspected": False,
            "disposition": "PENDING",
        })
        logger.info(f"Impact event recorded on {self.tail_number} at {location}")


# =============================================================================
# Airbus Fleet Status Aggregator
# =============================================================================

@dataclass
class AirbusFleetStatus:
    """
    Aggregate Airbus fleet status monitoring.

    Tracks ECAM status, engine health, and composite structures
    across the Airbus fleet.
    """
    # ECAM monitoring by aircraft
    ecam_status: Dict[str, ECAMSystemStatus] = field(default_factory=dict)

    # Engine monitoring
    engines: Dict[str, List[AirbusEngineMonitor]] = field(default_factory=dict)

    # Composite structure (A350/A380)
    composite_status: Dict[str, CompositeStructureStatus] = field(default_factory=dict)

    def register_aircraft(
        self,
        tail_number: str,
        aircraft_type: str,
    ) -> ECAMSystemStatus:
        """Register an Airbus aircraft for ECAM monitoring."""
        status = ECAMSystemStatus(
            tail_number=tail_number,
            aircraft_type=aircraft_type,
        )
        self.ecam_status[tail_number] = status
        return status

    def register_engines(
        self,
        tail_number: str,
        engine_type: AirbusEngineType,
        engine_serials: List[str],
    ) -> List[AirbusEngineMonitor]:
        """Register engines for an aircraft."""
        monitors = []
        for i, serial in enumerate(engine_serials, 1):
            monitor = AirbusEngineMonitor(
                tail_number=tail_number,
                engine_position=i,
                engine_type=engine_type,
                engine_serial=serial,
            )
            monitors.append(monitor)
        self.engines[tail_number] = monitors
        return monitors

    def register_composite_aircraft(
        self,
        tail_number: str,
        aircraft_type: str,
    ) -> CompositeStructureStatus:
        """Register A350/A380 for composite monitoring."""
        status = CompositeStructureStatus(
            tail_number=tail_number,
            aircraft_type=aircraft_type,
        )
        self.composite_status[tail_number] = status
        return status

    def get_fleet_summary(self) -> Dict[str, Dict]:
        """Get fleet-wide Airbus status summary."""
        summary = {
            "total_aircraft": len(self.ecam_status),
            "by_type": {},
            "ecam_status": {
                "warnings": sum(
                    len(s.active_warnings) for s in self.ecam_status.values()
                ),
                "cautions": sum(
                    len(s.active_cautions) for s in self.ecam_status.values()
                ),
                "degraded_flight_law": sum(
                    1 for s in self.ecam_status.values()
                    if s.current_flight_law != FlightControlLaw.NORMAL_LAW
                ),
            },
            "engines": {
                "total_monitored": sum(len(e) for e in self.engines.values()),
                "requiring_attention": sum(
                    1 for engines in self.engines.values()
                    for e in engines if not e.check_status()[0]
                ),
            },
        }

        # Count by type
        for status in self.ecam_status.values():
            ac_type = status.aircraft_type
            if ac_type not in summary["by_type"]:
                summary["by_type"][ac_type] = 0
            summary["by_type"][ac_type] += 1

        return summary
