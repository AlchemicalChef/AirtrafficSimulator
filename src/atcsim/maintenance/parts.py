"""
Life-Limited Parts and Hard-Time Components Tracking.

Provides tracking for parts with defined life limits per 14 CFR and OEM requirements.

References:
- 14 CFR 43.10: Disposition of life-limited parts
- 14 CFR 121.380: Maintenance recording requirements
- EASA Part 145.A.55: Maintenance records

Life-limited parts (LLP) have a fixed number of cycles or hours after which
they must be replaced regardless of condition.
Hard-time components have calendar-based replacement intervals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)


class PartCategory(Enum):
    """Category of tracked part."""

    LLP = auto()           # Life-Limited Part (cycles-based)
    HARD_TIME = auto()     # Hard-time component (calendar-based)
    ON_CONDITION = auto()  # Condition-monitored part
    SOFT_TIME = auto()     # Soft-time overhaul interval


class PartStatus(Enum):
    """Status of a tracked part."""

    SERVICEABLE = auto()     # In service, within limits
    APPROACHING_LIMIT = auto()  # Within alert threshold
    AT_LIMIT = auto()        # At life limit, needs replacement
    EXCEEDED = auto()        # Exceeded limit - GROUND AIRCRAFT
    REMOVED = auto()         # Removed from aircraft


@dataclass
class LifeLimitedPart:
    """
    A Life-Limited Part (LLP) tracking record.

    Per 14 CFR 43.10, LLPs have defined service life limits expressed
    in cycles, hours, or calendar time. Parts must be replaced before
    exceeding these limits.

    Common LLPs: turbine disks, life-limited rotating components,
    landing gear components, flight control actuators.
    """

    part_number: str
    serial_number: str
    description: str

    # Life limit configuration
    life_limit_cycles: int = 0         # Max cycles allowed
    life_limit_hours: float = 0.0      # Max hours allowed (if applicable)
    life_limit_months: int = 0         # Max calendar months (if applicable)

    # Current usage
    current_cycles: int = 0
    current_hours: float = 0.0
    install_date: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Alert thresholds
    alert_threshold_percent: float = 5.0  # Alert when within X% of limit

    # Status
    status: PartStatus = PartStatus.SERVICEABLE
    removed_date: Optional[datetime] = None
    removal_reason: str = ""

    # Installation info
    aircraft_tail: Optional[str] = None
    position: str = ""  # Where installed (e.g., "Engine 1, Stage 1 Disk")

    # Documentation
    birth_certificate_number: str = ""
    back_to_birth_records: bool = True

    def remaining_life_cycles(self) -> int:
        """
        Get remaining life in cycles.

        Returns:
            Number of cycles remaining until life limit
        """
        if self.life_limit_cycles <= 0:
            return 999999  # No cycle limit
        return max(0, self.life_limit_cycles - self.current_cycles)

    def remaining_life_hours(self) -> float:
        """
        Get remaining life in hours.

        Returns:
            Hours remaining until life limit
        """
        if self.life_limit_hours <= 0:
            return float("inf")  # No hours limit
        return max(0.0, self.life_limit_hours - self.current_hours)

    def remaining_life_percent(self) -> float:
        """
        Get remaining life as percentage.

        Returns:
            Percentage of life remaining (based on most limiting factor)
        """
        remaining_percent = 100.0

        if self.life_limit_cycles > 0:
            cycle_percent = (self.remaining_life_cycles() / self.life_limit_cycles) * 100
            remaining_percent = min(remaining_percent, cycle_percent)

        if self.life_limit_hours > 0:
            hours_percent = (self.remaining_life_hours() / self.life_limit_hours) * 100
            remaining_percent = min(remaining_percent, hours_percent)

        return remaining_percent

    def needs_alert(self) -> bool:
        """
        Check if part is approaching life limit.

        Returns:
            True if within alert threshold of limit
        """
        return self.remaining_life_percent() <= self.alert_threshold_percent

    def is_at_limit(self) -> bool:
        """
        Check if part has reached life limit.

        Returns:
            True if at or exceeded limit
        """
        if self.life_limit_cycles > 0 and self.current_cycles >= self.life_limit_cycles:
            return True
        if self.life_limit_hours > 0 and self.current_hours >= self.life_limit_hours:
            return True
        return False

    def is_exceeded(self) -> bool:
        """
        Check if part has exceeded life limit.

        Returns:
            True if exceeded limit (aircraft should be grounded)
        """
        if self.life_limit_cycles > 0 and self.current_cycles > self.life_limit_cycles:
            return True
        if self.life_limit_hours > 0 and self.current_hours > self.life_limit_hours:
            return True
        return False

    def update_status(self) -> PartStatus:
        """Update and return the current status."""
        if self.removed_date:
            self.status = PartStatus.REMOVED
        elif self.is_exceeded():
            self.status = PartStatus.EXCEEDED
        elif self.is_at_limit():
            self.status = PartStatus.AT_LIMIT
        elif self.needs_alert():
            self.status = PartStatus.APPROACHING_LIMIT
        else:
            self.status = PartStatus.SERVICEABLE
        return self.status

    def add_cycles(self, cycles: int) -> None:
        """Add cycles to the part."""
        self.current_cycles += cycles
        self.update_status()

    def add_hours(self, hours: float) -> None:
        """Add hours to the part."""
        self.current_hours += hours
        self.update_status()

    def can_dispatch(self) -> bool:
        """Check if aircraft can dispatch with this part."""
        self.update_status()
        return self.status not in (PartStatus.AT_LIMIT, PartStatus.EXCEEDED)


@dataclass
class HardTimeComponent:
    """
    A hard-time component with calendar-based replacement.

    Per OEM maintenance manual, certain components must be overhauled
    or replaced at fixed calendar intervals regardless of condition.

    Common hard-time items: fire bottles, oxygen bottles, life vests,
    escape slides, ELT batteries.
    """

    part_number: str
    description: str
    time_limit_months: int

    # Installation info
    serial_number: str = ""
    install_date: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expiration_date: Optional[datetime] = None

    # Status
    status: PartStatus = PartStatus.SERVICEABLE
    removed_date: Optional[datetime] = None

    # Aircraft info
    aircraft_tail: Optional[str] = None
    position: str = ""

    # Alert threshold
    alert_threshold_days: int = 30  # Alert X days before expiration

    def __post_init__(self):
        """Calculate expiration date from install date and limit."""
        if self.expiration_date is None and self.time_limit_months > 0:
            # Approximate: add months as days
            days = self.time_limit_months * 30
            self.expiration_date = self.install_date + timedelta(days=days)

    def is_expired(self, as_of: Optional[datetime] = None) -> bool:
        """
        Check if component has expired.

        Args:
            as_of: Date to check (defaults to now)

        Returns:
            True if past expiration date
        """
        if not self.expiration_date:
            return False
        check_time = as_of or datetime.now(timezone.utc)
        return check_time > self.expiration_date

    def days_until_expiration(self, as_of: Optional[datetime] = None) -> int:
        """Get days until expiration."""
        if not self.expiration_date:
            return 999
        check_time = as_of or datetime.now(timezone.utc)
        delta = self.expiration_date - check_time
        return max(0, delta.days)

    def needs_alert(self) -> bool:
        """Check if approaching expiration."""
        return 0 < self.days_until_expiration() <= self.alert_threshold_days

    def update_status(self) -> PartStatus:
        """Update and return current status."""
        if self.removed_date:
            self.status = PartStatus.REMOVED
        elif self.is_expired():
            self.status = PartStatus.EXCEEDED
        elif self.needs_alert():
            self.status = PartStatus.APPROACHING_LIMIT
        else:
            self.status = PartStatus.SERVICEABLE
        return self.status

    def can_dispatch(self) -> bool:
        """Check if aircraft can dispatch with this component."""
        return not self.is_expired()


class PartsTracker:
    """
    Fleet-wide life-limited parts and hard-time component tracking.

    Monitors all tracked parts across the fleet and provides
    dispatch validation and planning support.
    """

    def __init__(self):
        """Initialize the parts tracker."""
        self._llps: Dict[str, LifeLimitedPart] = {}  # serial_number -> part
        self._hard_time: Dict[str, HardTimeComponent] = {}
        self._by_aircraft: Dict[str, List[str]] = {}  # tail -> list of serial numbers

    def add_llp(self, part: LifeLimitedPart) -> None:
        """Add a life-limited part to tracking."""
        self._llps[part.serial_number] = part
        if part.aircraft_tail:
            if part.aircraft_tail not in self._by_aircraft:
                self._by_aircraft[part.aircraft_tail] = []
            self._by_aircraft[part.aircraft_tail].append(part.serial_number)
        logger.info(
            f"Tracking LLP {part.part_number} S/N {part.serial_number}: "
            f"{part.remaining_life_cycles()} cycles remaining"
        )

    def add_hard_time(self, component: HardTimeComponent) -> None:
        """Add a hard-time component to tracking."""
        key = f"{component.part_number}_{component.serial_number}"
        self._hard_time[key] = component
        if component.aircraft_tail:
            if component.aircraft_tail not in self._by_aircraft:
                self._by_aircraft[component.aircraft_tail] = []
            self._by_aircraft[component.aircraft_tail].append(key)
        logger.info(
            f"Tracking hard-time {component.part_number}: "
            f"expires {component.expiration_date}"
        )

    def get_llp(self, serial_number: str) -> Optional[LifeLimitedPart]:
        """Get an LLP by serial number."""
        return self._llps.get(serial_number)

    def get_aircraft_llps(self, tail_number: str) -> List[LifeLimitedPart]:
        """Get all LLPs installed on an aircraft."""
        return [
            part for part in self._llps.values()
            if part.aircraft_tail == tail_number
        ]

    def get_aircraft_hard_time(self, tail_number: str) -> List[HardTimeComponent]:
        """Get all hard-time components on an aircraft."""
        return [
            comp for comp in self._hard_time.values()
            if comp.aircraft_tail == tail_number
        ]

    def get_parts_needing_attention(
        self,
        tail_number: Optional[str] = None,
    ) -> Dict[str, List]:
        """
        Get parts approaching or exceeding limits.

        Args:
            tail_number: Optional aircraft filter

        Returns:
            Dict with 'at_limit', 'approaching', 'expired' lists
        """
        result = {
            "at_limit": [],
            "approaching": [],
            "expired": [],
        }

        # Check LLPs
        llps = self.get_aircraft_llps(tail_number) if tail_number else list(self._llps.values())
        for part in llps:
            part.update_status()
            if part.status == PartStatus.EXCEEDED:
                result["expired"].append(part)
            elif part.status == PartStatus.AT_LIMIT:
                result["at_limit"].append(part)
            elif part.status == PartStatus.APPROACHING_LIMIT:
                result["approaching"].append(part)

        # Check hard-time
        hard_time = (
            self.get_aircraft_hard_time(tail_number) if tail_number
            else list(self._hard_time.values())
        )
        for comp in hard_time:
            comp.update_status()
            if comp.status == PartStatus.EXCEEDED:
                result["expired"].append(comp)
            elif comp.status == PartStatus.APPROACHING_LIMIT:
                result["approaching"].append(comp)

        return result

    def can_dispatch(self, tail_number: str) -> tuple[bool, List[str]]:
        """
        Check if aircraft can dispatch based on parts status.

        Args:
            tail_number: Aircraft registration

        Returns:
            Tuple of (can_dispatch, list of blocking issues)
        """
        issues = []

        # Check LLPs
        for part in self.get_aircraft_llps(tail_number):
            if not part.can_dispatch():
                issues.append(
                    f"LLP {part.part_number} S/N {part.serial_number}: "
                    f"{part.remaining_life_cycles()} cycles remaining"
                )

        # Check hard-time
        for comp in self.get_aircraft_hard_time(tail_number):
            if not comp.can_dispatch():
                issues.append(
                    f"Hard-time {comp.part_number}: expired"
                )

        return len(issues) == 0, issues

    def update_aircraft_usage(
        self,
        tail_number: str,
        cycles: int = 0,
        hours: float = 0.0,
    ) -> None:
        """
        Update all parts on an aircraft with new usage.

        Args:
            tail_number: Aircraft registration
            cycles: Cycles to add
            hours: Hours to add
        """
        for part in self.get_aircraft_llps(tail_number):
            if cycles > 0:
                part.add_cycles(cycles)
            if hours > 0:
                part.add_hours(hours)


def create_parts_tracker() -> PartsTracker:
    """Create a parts tracker."""
    return PartsTracker()
