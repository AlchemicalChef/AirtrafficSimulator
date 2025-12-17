"""
Aircraft maintenance status tracking.

Provides MaintenanceRecord for tracking flight hours, cycles, and
maintenance status, plus MaintenanceTracker for managing fleet-wide tracking.

References:
- 14 CFR 121.367: Maintenance, preventive maintenance, and alteration programs
- 14 CFR 43.43: Content, form, and disposition of maintenance records
- EASA Part-M M.A.305: Aircraft continuing airworthiness record system
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Callable

from atcsim.maintenance.check_types import (
    CheckType,
    CheckInterval,
    get_check_interval,
    get_all_check_intervals,
)


logger = logging.getLogger(__name__)


class DispatchStatus(Enum):
    """
    Aircraft dispatch availability status.

    Per 14 CFR 121.628 and operations specifications.
    """
    AVAILABLE = auto()          # Normal dispatch
    MEL_RESTRICTED = auto()     # Dispatch with MEL restrictions
    AOG = auto()                # Aircraft on Ground - not airworthy
    IN_MAINTENANCE = auto()     # Currently undergoing maintenance
    GROUNDED_AD = auto()        # Grounded due to AD compliance
    GROUNDED_CHECK_DUE = auto() # Grounded - maintenance check overdue
    FERRY_ONLY = auto()         # Ferry flight authorization only


class MaintenanceEvent(Enum):
    """Types of maintenance events."""
    FLIGHT_COMPLETED = auto()   # Flight hours/cycles accumulated
    CHECK_STARTED = auto()      # Maintenance check started
    CHECK_COMPLETED = auto()    # Maintenance check completed
    MEL_ADDED = auto()          # MEL item deferred
    MEL_CLEARED = auto()        # MEL item rectified
    AD_COMPLIED = auto()        # AD compliance action completed
    HARD_LANDING = auto()       # Hard landing event (requires inspection)
    OVERWEIGHT_LANDING = auto() # Overweight landing (requires inspection)


@dataclass
class EngineRecord:
    """
    Engine-specific maintenance tracking.

    Per engine serial number tracking for shop visit planning.
    """
    engine_serial: str
    engine_type: str
    position: int  # 1, 2, 3, 4 for multi-engine
    total_hours: float = 0.0
    total_cycles: int = 0
    hours_since_overhaul: float = 0.0
    cycles_since_overhaul: int = 0
    last_overhaul_date: Optional[datetime] = None
    next_overhaul_due_hours: Optional[float] = None
    total_starts: int = 0


@dataclass
class LandingGearRecord:
    """Landing gear maintenance tracking."""
    position: str  # "NOSE", "LEFT_MAIN", "RIGHT_MAIN", "CENTER_MAIN"
    serial_number: str
    total_cycles: int = 0
    cycles_since_overhaul: int = 0
    last_overhaul_date: Optional[datetime] = None
    next_overhaul_due_cycles: Optional[int] = None


@dataclass
class MaintenanceRecord:
    """
    Complete aircraft maintenance status record.

    Tracks all maintenance-relevant parameters per 14 CFR 43.43:
    - Total time in service
    - Time since last overhaul of all items requiring overhaul
    - Current status of life-limited parts
    - Time since last inspection required by regulations
    - Current inspection status
    - Current status of applicable ADs

    Attributes:
        tail_number: Aircraft registration (e.g., "N12345")
        aircraft_type: ICAO type designator (e.g., "B738")
        manufacturer: "BOEING" or "AIRBUS"
    """
    # Aircraft identification
    tail_number: str
    aircraft_type: str
    manufacturer: str

    # Airframe time tracking (per 14 CFR 43.43(a)(1))
    total_airframe_hours: float = 0.0
    total_cycles: int = 0  # Pressurization cycles

    # Time since last check (per 14 CFR 43.43(a)(2))
    hours_since_a_check: float = 0.0
    cycles_since_a_check: int = 0
    days_since_a_check: int = 0  # Calendar days since A-check
    hours_since_c_check: float = 0.0
    cycles_since_c_check: int = 0
    days_since_c_check: int = 0  # Calendar days since C-check
    hours_since_d_check: float = 0.0
    cycles_since_d_check: int = 0
    days_since_d_check: int = 0  # Calendar days since D-check

    # Check completion dates
    last_a_check_date: Optional[datetime] = None
    last_c_check_date: Optional[datetime] = None
    last_d_check_date: Optional[datetime] = None
    date_of_manufacture: Optional[datetime] = None
    last_flight_date: Optional[datetime] = None

    # Next check due
    next_check_type: CheckType = CheckType.A_CHECK
    next_check_due_date: Optional[datetime] = None
    next_check_due_hours: Optional[float] = None
    next_check_due_cycles: Optional[int] = None

    # Dispatch status
    dispatch_status: DispatchStatus = DispatchStatus.AVAILABLE
    is_airworthy: bool = True

    # Engine tracking
    engines: List[EngineRecord] = field(default_factory=list)

    # Landing gear tracking
    landing_gear: List[LandingGearRecord] = field(default_factory=list)

    # APU tracking
    apu_hours: float = 0.0
    apu_hours_since_overhaul: float = 0.0
    apu_last_overhaul_date: Optional[datetime] = None

    # Special events requiring inspection
    hard_landing_count: int = 0
    last_hard_landing_date: Optional[datetime] = None
    overweight_landing_count: int = 0
    last_overweight_landing_date: Optional[datetime] = None

    # MEL items count (detailed tracking in MELTracker)
    active_mel_count: int = 0
    mel_category_a_count: int = 0  # Must be fixed before dispatch

    # AD compliance status (detailed tracking in ComplianceTracker)
    open_ad_count: int = 0
    ad_grounding_required: bool = False

    # Maintenance history
    maintenance_log: List[Dict] = field(default_factory=list)

    def log_flight(
        self,
        flight_hours: float,
        cycles: int = 1,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """
        Log a completed flight, incrementing hours and cycles.

        Args:
            flight_hours: Block hours for the flight
            cycles: Number of cycles (usually 1 per flight)
            timestamp: Time of flight completion
        """
        self.total_airframe_hours += flight_hours
        self.total_cycles += cycles
        self.hours_since_a_check += flight_hours
        self.cycles_since_a_check += cycles
        self.hours_since_c_check += flight_hours
        self.cycles_since_c_check += cycles
        self.hours_since_d_check += flight_hours
        self.cycles_since_d_check += cycles

        # Update engine hours
        for engine in self.engines:
            engine.total_hours += flight_hours
            engine.total_cycles += cycles
            engine.hours_since_overhaul += flight_hours
            engine.cycles_since_overhaul += cycles

        # Update landing gear cycles
        for gear in self.landing_gear:
            gear.total_cycles += cycles
            gear.cycles_since_overhaul += cycles

        # Update last flight date
        self.last_flight_date = timestamp or datetime.now()

        self.maintenance_log.append({
            "event": MaintenanceEvent.FLIGHT_COMPLETED.name,
            "timestamp": timestamp or datetime.now(),
            "hours": flight_hours,
            "cycles": cycles,
            "total_hours": self.total_airframe_hours,
            "total_cycles": self.total_cycles,
        })

        logger.debug(
            f"{self.tail_number}: Logged flight +{flight_hours:.1f}h, "
            f"total: {self.total_airframe_hours:.1f}h/{self.total_cycles}c"
        )

    def complete_check(
        self,
        check_type: CheckType,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """
        Record completion of a maintenance check.

        Resets the appropriate hours/cycles since check counters.

        Args:
            check_type: Type of check completed
            timestamp: Time of check completion
        """
        ts = timestamp or datetime.now()

        if check_type == CheckType.A_CHECK:
            self.hours_since_a_check = 0.0
            self.cycles_since_a_check = 0
            self.days_since_a_check = 0
            self.last_a_check_date = ts
        elif check_type == CheckType.C_CHECK:
            # C-check resets A-check counters too (per check hierarchy)
            self.hours_since_a_check = 0.0
            self.cycles_since_a_check = 0
            self.days_since_a_check = 0
            self.hours_since_c_check = 0.0
            self.cycles_since_c_check = 0
            self.days_since_c_check = 0
            self.last_a_check_date = ts
            self.last_c_check_date = ts
        elif check_type == CheckType.D_CHECK:
            # D-check resets all counters (per check hierarchy)
            self.hours_since_a_check = 0.0
            self.cycles_since_a_check = 0
            self.days_since_a_check = 0
            self.hours_since_c_check = 0.0
            self.cycles_since_c_check = 0
            self.days_since_c_check = 0
            self.hours_since_d_check = 0.0
            self.cycles_since_d_check = 0
            self.days_since_d_check = 0
            self.last_a_check_date = ts
            self.last_c_check_date = ts
            self.last_d_check_date = ts

        # Update dispatch status if previously grounded for check
        if self.dispatch_status == DispatchStatus.GROUNDED_CHECK_DUE:
            self.dispatch_status = DispatchStatus.AVAILABLE
            self.is_airworthy = True

        self.maintenance_log.append({
            "event": MaintenanceEvent.CHECK_COMPLETED.name,
            "timestamp": ts,
            "check_type": check_type.name,
        })

        logger.info(f"{self.tail_number}: Completed {check_type.name}")

    def advance_day(self, days: int = 1) -> None:
        """
        Advance calendar days since last checks.

        Per TLA+ AdvanceDay action - increments all calendar-based counters.

        Args:
            days: Number of days to advance (default 1)
        """
        self.days_since_a_check += days
        self.days_since_c_check += days
        self.days_since_d_check += days

    def log_hard_landing(self, timestamp: Optional[datetime] = None) -> None:
        """Record a hard landing event requiring inspection."""
        self.hard_landing_count += 1
        self.last_hard_landing_date = timestamp or datetime.now()
        self.maintenance_log.append({
            "event": MaintenanceEvent.HARD_LANDING.name,
            "timestamp": self.last_hard_landing_date,
            "count": self.hard_landing_count,
        })
        logger.warning(f"{self.tail_number}: Hard landing recorded - inspection required")

    def log_overweight_landing(self, timestamp: Optional[datetime] = None) -> None:
        """Record an overweight landing event requiring inspection."""
        self.overweight_landing_count += 1
        self.last_overweight_landing_date = timestamp or datetime.now()
        self.maintenance_log.append({
            "event": MaintenanceEvent.OVERWEIGHT_LANDING.name,
            "timestamp": self.last_overweight_landing_date,
            "count": self.overweight_landing_count,
        })
        logger.warning(f"{self.tail_number}: Overweight landing recorded - inspection required")

    def is_check_due(self, check_type: CheckType) -> bool:
        """
        Check if a specific maintenance check is due.

        Args:
            check_type: Type of check to evaluate

        Returns:
            True if check is due or overdue
        """
        interval = get_check_interval(self.aircraft_type, check_type)
        if not interval:
            return False

        # Get appropriate counters
        if check_type == CheckType.A_CHECK:
            hours = self.hours_since_a_check
            cycles = self.cycles_since_a_check
            last_date = self.last_a_check_date
        elif check_type == CheckType.C_CHECK:
            hours = self.hours_since_c_check
            cycles = self.cycles_since_c_check
            last_date = self.last_c_check_date
        elif check_type == CheckType.D_CHECK:
            hours = self.hours_since_d_check
            cycles = self.cycles_since_d_check
            last_date = self.last_d_check_date
        else:
            return False

        # Calculate days since last check
        days = 0
        if last_date:
            days = (datetime.now() - last_date).days
        elif self.date_of_manufacture:
            days = (datetime.now() - self.date_of_manufacture).days

        return interval.is_due(hours, cycles, days)

    def get_next_due_check(self) -> Optional[CheckType]:
        """
        Determine the next check that will be due.

        Returns:
            CheckType of the next due check, or None
        """
        # Check in order of urgency
        for check_type in [CheckType.A_CHECK, CheckType.C_CHECK, CheckType.D_CHECK]:
            if self.is_check_due(check_type):
                return check_type
        return None

    def get_remaining_to_check(
        self,
        check_type: CheckType,
    ) -> Dict[str, float]:
        """
        Get remaining hours/cycles/days until a check is due.

        Args:
            check_type: Type of check

        Returns:
            Dictionary with remaining hours, cycles, and days
        """
        interval = get_check_interval(self.aircraft_type, check_type)
        if not interval:
            return {}

        if check_type == CheckType.A_CHECK:
            hours = self.hours_since_a_check
            cycles = self.cycles_since_a_check
            last_date = self.last_a_check_date
        elif check_type == CheckType.C_CHECK:
            hours = self.hours_since_c_check
            cycles = self.cycles_since_c_check
            last_date = self.last_c_check_date
        elif check_type == CheckType.D_CHECK:
            hours = self.hours_since_d_check
            cycles = self.cycles_since_d_check
            last_date = self.last_d_check_date
        else:
            return {}

        days = 0
        if last_date:
            days = (datetime.now() - last_date).days
        elif self.date_of_manufacture:
            days = (datetime.now() - self.date_of_manufacture).days

        return interval.get_remaining(hours, cycles, days)

    def can_dispatch(self) -> tuple[bool, str]:
        """
        Determine if aircraft can be dispatched.

        Returns:
            Tuple of (can_dispatch, reason)
        """
        if not self.is_airworthy:
            return False, "Aircraft not airworthy"

        if self.dispatch_status == DispatchStatus.AOG:
            return False, "Aircraft on ground - maintenance required"

        if self.dispatch_status == DispatchStatus.GROUNDED_AD:
            return False, "Aircraft grounded - AD compliance required"

        if self.dispatch_status == DispatchStatus.GROUNDED_CHECK_DUE:
            return False, "Aircraft grounded - maintenance check overdue"

        if self.dispatch_status == DispatchStatus.IN_MAINTENANCE:
            return False, "Aircraft currently in maintenance"

        if self.mel_category_a_count > 0:
            return False, f"Category A MEL items ({self.mel_category_a_count}) must be cleared"

        if self.ad_grounding_required:
            return False, "AD compliance action required before dispatch"

        # Check if any check is overdue
        for check_type in [CheckType.A_CHECK, CheckType.C_CHECK, CheckType.D_CHECK]:
            if self.is_check_due(check_type):
                # Allow some grace period for A-checks
                if check_type == CheckType.A_CHECK:
                    remaining = self.get_remaining_to_check(check_type)
                    if remaining.get("hours", 0) < -50:  # More than 50 hours overdue
                        return False, f"{check_type.name} overdue by more than 50 hours"
                else:
                    return False, f"{check_type.name} is overdue"

        if self.dispatch_status == DispatchStatus.MEL_RESTRICTED:
            return True, "Dispatch authorized with MEL restrictions"

        if self.dispatch_status == DispatchStatus.FERRY_ONLY:
            return False, "Ferry flight authorization only"

        return True, "Aircraft available for dispatch"


class MaintenanceTracker:
    """
    Fleet-wide maintenance tracking manager.

    Manages MaintenanceRecords for multiple aircraft and provides
    fleet status reporting.
    """

    def __init__(self):
        """Initialize the maintenance tracker."""
        self._records: Dict[str, MaintenanceRecord] = {}
        self._event_handlers: List[Callable[[str, MaintenanceEvent, Dict], None]] = []

    def register_aircraft(
        self,
        tail_number: str,
        aircraft_type: str,
        manufacturer: str,
        initial_hours: float = 0.0,
        initial_cycles: int = 0,
        date_of_manufacture: Optional[datetime] = None,
    ) -> MaintenanceRecord:
        """
        Register an aircraft for maintenance tracking.

        Args:
            tail_number: Aircraft registration
            aircraft_type: ICAO type code
            manufacturer: "BOEING" or "AIRBUS"
            initial_hours: Starting airframe hours
            initial_cycles: Starting cycles
            date_of_manufacture: Manufacturing date

        Returns:
            The created MaintenanceRecord
        """
        record = MaintenanceRecord(
            tail_number=tail_number,
            aircraft_type=aircraft_type,
            manufacturer=manufacturer.upper(),
            total_airframe_hours=initial_hours,
            total_cycles=initial_cycles,
            date_of_manufacture=date_of_manufacture,
        )
        self._records[tail_number] = record
        logger.info(f"Registered {tail_number} ({aircraft_type}) for maintenance tracking")
        return record

    def get_record(self, tail_number: str) -> Optional[MaintenanceRecord]:
        """Get the maintenance record for an aircraft."""
        return self._records.get(tail_number)

    def log_flight(
        self,
        tail_number: str,
        flight_hours: float,
        cycles: int = 1,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """
        Log a completed flight for an aircraft.

        Args:
            tail_number: Aircraft registration
            flight_hours: Block hours
            cycles: Number of cycles
            timestamp: Time of completion
        """
        record = self._records.get(tail_number)
        if record:
            record.log_flight(flight_hours, cycles, timestamp)
            self._notify_event(
                tail_number,
                MaintenanceEvent.FLIGHT_COMPLETED,
                {"hours": flight_hours, "cycles": cycles}
            )

    def complete_check(
        self,
        tail_number: str,
        check_type: CheckType,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """
        Record completion of a maintenance check.

        Args:
            tail_number: Aircraft registration
            check_type: Type of check completed
            timestamp: Time of completion
        """
        record = self._records.get(tail_number)
        if record:
            record.complete_check(check_type, timestamp)
            self._notify_event(
                tail_number,
                MaintenanceEvent.CHECK_COMPLETED,
                {"check_type": check_type.name}
            )

    def get_fleet_status(self) -> Dict[str, Dict]:
        """
        Get maintenance status summary for all aircraft.

        Returns:
            Dictionary of tail numbers to status info
        """
        status = {}
        for tail, record in self._records.items():
            can_dispatch, reason = record.can_dispatch()
            next_check = record.get_next_due_check()

            status[tail] = {
                "aircraft_type": record.aircraft_type,
                "total_hours": record.total_airframe_hours,
                "total_cycles": record.total_cycles,
                "dispatch_status": record.dispatch_status.name,
                "can_dispatch": can_dispatch,
                "dispatch_reason": reason,
                "next_check_due": next_check.name if next_check else None,
                "active_mel_count": record.active_mel_count,
                "open_ad_count": record.open_ad_count,
            }
        return status

    def get_aircraft_due_for_check(
        self,
        check_type: CheckType,
        within_hours: float = 100.0,
    ) -> List[str]:
        """
        Get list of aircraft due for a specific check within a threshold.

        Args:
            check_type: Type of check
            within_hours: Hours threshold for "due soon"

        Returns:
            List of tail numbers
        """
        due_aircraft = []
        for tail, record in self._records.items():
            remaining = record.get_remaining_to_check(check_type)
            if remaining:
                hours_remaining = remaining.get("hours", float("inf"))
                if hours_remaining <= within_hours:
                    due_aircraft.append(tail)
        return due_aircraft

    def get_aog_aircraft(self) -> List[str]:
        """Get list of aircraft currently AOG."""
        return [
            tail for tail, record in self._records.items()
            if record.dispatch_status == DispatchStatus.AOG
        ]

    def add_event_handler(
        self,
        handler: Callable[[str, MaintenanceEvent, Dict], None]
    ) -> None:
        """
        Add a handler for maintenance events.

        Handler signature: handler(tail_number, event_type, event_data)
        """
        self._event_handlers.append(handler)

    def _notify_event(
        self,
        tail_number: str,
        event: MaintenanceEvent,
        data: Dict,
    ) -> None:
        """Notify all handlers of a maintenance event."""
        for handler in self._event_handlers:
            try:
                handler(tail_number, event, data)
            except Exception as e:
                logger.error(f"Error in maintenance event handler: {e}")
