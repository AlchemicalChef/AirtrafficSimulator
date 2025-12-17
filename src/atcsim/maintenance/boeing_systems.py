"""
Boeing aircraft-specific system monitoring and compliance.

Provides monitoring for Boeing-specific systems including MCAS, battery systems,
and engine health monitoring per applicable ADs and service requirements.

References:
- AD 2020-24-02: B737 MAX MCAS Flight Control Computer Software
- AD 2014-22-10: B787 Main and APU Battery Monitoring
- AD 2021-04-02: B777 PW4000-112 Fan Blade Thermal Acoustic Imaging
- Boeing Fleet Team Digest and Multi-Operator Messages
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional


logger = logging.getLogger(__name__)


# =============================================================================
# B737 MAX MCAS System (AD 2020-24-02)
# =============================================================================

class MCASStatus(Enum):
    """MCAS system operational status."""
    OPERATIVE = auto()
    INOPERATIVE = auto()
    DISABLED = auto()
    UNKNOWN = auto()


class AOASensorStatus(Enum):
    """Angle of Attack sensor status."""
    OPERATIVE = auto()
    DISAGREE = auto()
    FAILED = auto()
    UNKNOWN = auto()


@dataclass
class B737MAXSystemStatus:
    """
    B737 MAX specific system status monitoring.

    Tracks MCAS-related systems per AD 2020-24-02 requirements.
    The AD mandates:
    - Updated FCC software with MCAS 2.0
    - AOA Disagree alert operational
    - Speed trim fail light operational
    - Max Angle of Attack Indicator (optional but recommended)
    """
    tail_number: str

    # Flight Control Computer status
    fcc_a_software_version: str = "MCAS_2.0"
    fcc_b_software_version: str = "MCAS_2.0"
    fcc_a_status: str = "OPERATIVE"
    fcc_b_status: str = "OPERATIVE"

    # AOA sensors
    aoa_sensor_1_status: AOASensorStatus = AOASensorStatus.OPERATIVE
    aoa_sensor_2_status: AOASensorStatus = AOASensorStatus.OPERATIVE
    aoa_disagree_alert_status: str = "ARMED"
    last_aoa_disagree_event: Optional[datetime] = None

    # MCAS status
    mcas_status: MCASStatus = MCASStatus.OPERATIVE
    mcas_activations_this_flight: int = 0
    last_mcas_activation: Optional[datetime] = None

    # Speed trim
    speed_trim_fail_status: str = "NORMAL"
    stab_trim_cutout_switches: str = "NORMAL"

    # Compliance
    ad_2020_24_02_complied: bool = False
    compliance_date: Optional[datetime] = None
    compliance_work_order: Optional[str] = None

    def check_dispatch_status(self) -> tuple[bool, List[str]]:
        """
        Check if B737 MAX can dispatch per AD 2020-24-02.

        Returns:
            Tuple of (can_dispatch, list of issues)
        """
        issues = []

        if not self.ad_2020_24_02_complied:
            issues.append("AD 2020-24-02 (MCAS software update) not complied")

        if self.fcc_a_status != "OPERATIVE" and self.fcc_b_status != "OPERATIVE":
            issues.append("Both FCCs inoperative - dispatch prohibited")

        if self.aoa_disagree_alert_status != "ARMED":
            issues.append("AOA Disagree alert not armed - MEL item required")

        if self.aoa_sensor_1_status == AOASensorStatus.FAILED:
            if self.aoa_sensor_2_status == AOASensorStatus.FAILED:
                issues.append("Both AOA sensors failed - dispatch prohibited")
            else:
                issues.append("AOA sensor 1 failed - dispatch with restrictions")

        return len(issues) == 0, issues


# =============================================================================
# B787 Battery System (AD 2014-22-10)
# =============================================================================

class BatteryStatus(Enum):
    """B787 lithium-ion battery status."""
    NORMAL = auto()
    CAUTION = auto()
    WARNING = auto()
    FAULT = auto()
    ISOLATED = auto()


@dataclass
class B787BatteryMonitor:
    """
    B787 lithium-ion battery monitoring per AD 2014-22-10.

    The AD requires enhanced monitoring following 2013 battery incidents:
    - Thermal monitoring with automatic isolation
    - Cell voltage imbalance detection
    - Improved containment system
    """
    tail_number: str

    # Main battery
    main_battery_status: BatteryStatus = BatteryStatus.NORMAL
    main_battery_voltage: float = 28.5  # Nominal 28V
    main_battery_temp_c: float = 25.0
    main_battery_cell_imbalance: float = 0.0
    main_battery_containment_armed: bool = True

    # APU battery
    apu_battery_status: BatteryStatus = BatteryStatus.NORMAL
    apu_battery_voltage: float = 28.5
    apu_battery_temp_c: float = 25.0
    apu_battery_cell_imbalance: float = 0.0
    apu_battery_containment_armed: bool = True

    # Monitoring thresholds per Boeing CMM
    TEMP_CAUTION_C: float = 60.0
    TEMP_WARNING_C: float = 80.0
    TEMP_FAULT_C: float = 100.0
    VOLTAGE_LOW: float = 24.0
    VOLTAGE_HIGH: float = 32.0
    CELL_IMBALANCE_LIMIT: float = 0.3  # Volts

    # Compliance
    ad_2014_22_10_complied: bool = False
    battery_mod_installed: bool = False
    containment_mod_installed: bool = False

    def evaluate_main_battery(self) -> BatteryStatus:
        """Evaluate main battery status based on current readings."""
        if self.main_battery_temp_c >= self.TEMP_FAULT_C:
            return BatteryStatus.FAULT
        if self.main_battery_temp_c >= self.TEMP_WARNING_C:
            return BatteryStatus.WARNING
        if self.main_battery_temp_c >= self.TEMP_CAUTION_C:
            return BatteryStatus.CAUTION
        if self.main_battery_cell_imbalance > self.CELL_IMBALANCE_LIMIT:
            return BatteryStatus.CAUTION
        if not (self.VOLTAGE_LOW <= self.main_battery_voltage <= self.VOLTAGE_HIGH):
            return BatteryStatus.CAUTION
        return BatteryStatus.NORMAL

    def check_dispatch_status(self) -> tuple[bool, List[str]]:
        """Check if B787 can dispatch based on battery status."""
        issues = []

        if not self.ad_2014_22_10_complied:
            issues.append("AD 2014-22-10 (battery modification) not complied")

        if self.main_battery_status == BatteryStatus.FAULT:
            issues.append("Main battery FAULT - dispatch prohibited")
        elif self.main_battery_status == BatteryStatus.WARNING:
            issues.append("Main battery WARNING - maintenance required")

        if self.apu_battery_status == BatteryStatus.FAULT:
            issues.append("APU battery FAULT - MEL restriction applies")

        if not self.main_battery_containment_armed:
            issues.append("Main battery containment not armed")

        return len([i for i in issues if "prohibited" in i]) == 0, issues


# =============================================================================
# B777 PW4000-112 Engine Monitoring (AD 2021-04-02)
# =============================================================================

@dataclass
class PW4000EngineMonitor:
    """
    B777 PW4000-112 engine monitoring per AD 2021-04-02.

    Following the UA328 fan blade failure incident, the AD requires:
    - Thermal Acoustic Imaging (TAI) inspection of fan blades
    - Enhanced inspection intervals
    - Operational restrictions until complied
    """
    tail_number: str
    engine_position: int  # 1 or 2
    engine_serial: str

    # Fan blade status
    fan_blade_count: int = 22
    total_cycles_since_new: int = 0
    cycles_since_last_tai: int = 0
    last_tai_date: Optional[datetime] = None

    # TAI compliance per AD 2021-04-02
    TAI_INTERVAL_CYCLES: int = 1000  # Required TAI every 1000 cycles
    INITIAL_INSPECTION_CYCLES: int = 500  # First inspection by 500 cycles after AD

    # Blade records
    blade_condition: str = "SERVICEABLE"
    last_blade_replacement: Optional[datetime] = None

    # Inlet/cowl integrity
    inlet_condition: str = "NORMAL"
    cowl_condition: str = "NORMAL"

    # Compliance
    ad_2021_04_02_complied: bool = False
    initial_inspection_complete: bool = False

    def is_tai_due(self) -> bool:
        """Check if TAI inspection is due."""
        if not self.initial_inspection_complete:
            return self.cycles_since_last_tai >= self.INITIAL_INSPECTION_CYCLES
        return self.cycles_since_last_tai >= self.TAI_INTERVAL_CYCLES

    def cycles_until_tai_due(self) -> int:
        """Get cycles remaining until TAI is due."""
        if not self.initial_inspection_complete:
            return max(0, self.INITIAL_INSPECTION_CYCLES - self.cycles_since_last_tai)
        return max(0, self.TAI_INTERVAL_CYCLES - self.cycles_since_last_tai)

    def check_dispatch_status(self) -> tuple[bool, List[str]]:
        """Check if engine allows dispatch."""
        issues = []

        if self.is_tai_due():
            issues.append(
                f"Engine {self.engine_position} ({self.engine_serial}): "
                f"TAI inspection overdue - dispatch prohibited"
            )

        if self.blade_condition != "SERVICEABLE":
            issues.append(
                f"Engine {self.engine_position}: Fan blade {self.blade_condition}"
            )

        if self.inlet_condition != "NORMAL":
            issues.append(f"Engine {self.engine_position}: Inlet {self.inlet_condition}")

        return len([i for i in issues if "prohibited" in i]) == 0, issues


# =============================================================================
# Boeing Fleet Status Aggregator
# =============================================================================

@dataclass
class BoeingFleetStatus:
    """
    Aggregate Boeing fleet compliance status.

    Tracks compliance across all Boeing-specific systems and ADs.
    """
    # B737 MAX fleet
    max_aircraft: Dict[str, B737MAXSystemStatus] = field(default_factory=dict)

    # B787 fleet
    b787_aircraft: Dict[str, B787BatteryMonitor] = field(default_factory=dict)

    # B777 with PW4000-112
    b777_pw4000_engines: Dict[str, List[PW4000EngineMonitor]] = field(default_factory=dict)

    def register_max_aircraft(
        self,
        tail_number: str,
        ad_complied: bool = False,
    ) -> B737MAXSystemStatus:
        """Register a B737 MAX aircraft for monitoring."""
        status = B737MAXSystemStatus(
            tail_number=tail_number,
            ad_2020_24_02_complied=ad_complied,
        )
        self.max_aircraft[tail_number] = status
        return status

    def register_b787_aircraft(
        self,
        tail_number: str,
        ad_complied: bool = False,
    ) -> B787BatteryMonitor:
        """Register a B787 aircraft for battery monitoring."""
        monitor = B787BatteryMonitor(
            tail_number=tail_number,
            ad_2014_22_10_complied=ad_complied,
        )
        self.b787_aircraft[tail_number] = monitor
        return monitor

    def register_b777_pw4000(
        self,
        tail_number: str,
        engine1_serial: str,
        engine2_serial: str,
    ) -> List[PW4000EngineMonitor]:
        """Register B777 with PW4000-112 engines."""
        engine1 = PW4000EngineMonitor(
            tail_number=tail_number,
            engine_position=1,
            engine_serial=engine1_serial,
        )
        engine2 = PW4000EngineMonitor(
            tail_number=tail_number,
            engine_position=2,
            engine_serial=engine2_serial,
        )
        self.b777_pw4000_engines[tail_number] = [engine1, engine2]
        return [engine1, engine2]

    def get_fleet_compliance_summary(self) -> Dict[str, Dict]:
        """Get compliance summary across all Boeing aircraft."""
        summary = {
            "b737_max": {
                "total": len(self.max_aircraft),
                "ad_complied": sum(1 for s in self.max_aircraft.values() if s.ad_2020_24_02_complied),
                "dispatchable": sum(1 for s in self.max_aircraft.values() if s.check_dispatch_status()[0]),
            },
            "b787": {
                "total": len(self.b787_aircraft),
                "ad_complied": sum(1 for m in self.b787_aircraft.values() if m.ad_2014_22_10_complied),
                "battery_issues": sum(
                    1 for m in self.b787_aircraft.values()
                    if m.main_battery_status != BatteryStatus.NORMAL
                ),
            },
            "b777_pw4000": {
                "total_aircraft": len(self.b777_pw4000_engines),
                "engines_monitored": sum(len(e) for e in self.b777_pw4000_engines.values()),
                "tai_due": sum(
                    1 for engines in self.b777_pw4000_engines.values()
                    for e in engines if e.is_tai_due()
                ),
            },
        }
        return summary
