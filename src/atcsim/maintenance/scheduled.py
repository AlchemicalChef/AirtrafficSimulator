"""
Scheduled Maintenance Module.

Provides simplified interface for maintenance check intervals
per MSG-3 maintenance program standards.

References:
- FAA AC 121-22C: Air Carrier Maintenance Programs
- MSG-3: Maintenance Program Development Document
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class CheckIntervalInfo:
    """
    Maintenance check interval information.

    Provides interval data in multiple units for convenience.
    """
    check_type: str
    flight_hours: float = 0.0
    flight_cycles: int = 0
    calendar_days: int = 0

    # Convenience properties for different time units
    @property
    def months(self) -> float:
        """Get interval in months (approximate)."""
        return self.calendar_days / 30.0

    @property
    def years(self) -> float:
        """Get interval in years (approximate)."""
        return self.calendar_days / 365.0

    # Duration
    typical_duration_hours: float = 8.0
    requires_hangar: bool = False
    description: str = ""


# Standard check intervals (industry averages)
# Based on typical airline MSG-3 programs

STANDARD_CHECK_INTERVALS = {
    "A": CheckIntervalInfo(
        check_type="A",
        flight_hours=500,          # 400-600 hours typical
        flight_cycles=300,
        calendar_days=60,          # ~2 months
        typical_duration_hours=12,
        requires_hangar=False,
        description="Light maintenance: systems inspection, lubrication, operational checks",
    ),
    "B": CheckIntervalInfo(
        check_type="B",
        flight_hours=1500,
        flight_cycles=750,
        calendar_days=120,         # ~4 months
        typical_duration_hours=48,
        requires_hangar=False,
        description="Intermediate check (often phased into A-checks at modern carriers)",
    ),
    "C": CheckIntervalInfo(
        check_type="C",
        flight_hours=5000,
        flight_cycles=2500,
        calendar_days=600,         # ~20 months (18-24 typical)
        typical_duration_hours=168,  # ~1 week
        requires_hangar=True,
        description="Heavy maintenance: detailed structural inspection, systems overhaul",
    ),
    "D": CheckIntervalInfo(
        check_type="D",
        flight_hours=25000,
        flight_cycles=6000,
        calendar_days=2555,        # ~7 years (6-10 typical)
        typical_duration_hours=1344,  # ~8 weeks
        requires_hangar=True,
        description="Major overhaul: complete structural inspection, major systems overhaul",
    ),
}


class MaintenanceScheduler:
    """
    Simplified maintenance scheduler for check intervals.

    Provides easy access to standard check intervals per MSG-3 programs.
    For full scheduling capabilities, use the MaintenanceScheduler in
    atcsim.maintenance.scheduler.
    """

    def __init__(self, aircraft_type: str = "generic"):
        """
        Initialize the maintenance scheduler.

        Args:
            aircraft_type: Aircraft type for type-specific intervals
        """
        self.aircraft_type = aircraft_type
        self._intervals = STANDARD_CHECK_INTERVALS.copy()

    def get_check_interval(self, check_type: str) -> CheckIntervalInfo:
        """
        Get the interval for a specific check type.

        Args:
            check_type: Check type letter (A, B, C, or D)

        Returns:
            CheckIntervalInfo with interval data

        Raises:
            ValueError: If check type is not valid
        """
        check_upper = check_type.upper()
        if check_upper not in self._intervals:
            raise ValueError(f"Unknown check type: {check_type}. Valid types: A, B, C, D")

        return self._intervals[check_upper]

    def get_all_intervals(self) -> dict[str, CheckIntervalInfo]:
        """Get all check intervals."""
        return self._intervals.copy()

    def is_check_due(
        self,
        check_type: str,
        hours_since_last: float,
        cycles_since_last: int,
        days_since_last: int,
    ) -> bool:
        """
        Check if a maintenance check is due.

        A check is due when ANY threshold is exceeded.

        Args:
            check_type: Check type letter
            hours_since_last: Flight hours since last check
            cycles_since_last: Flight cycles since last check
            days_since_last: Calendar days since last check

        Returns:
            True if check is due
        """
        interval = self.get_check_interval(check_type)

        if hours_since_last >= interval.flight_hours:
            return True
        if cycles_since_last >= interval.flight_cycles:
            return True
        if days_since_last >= interval.calendar_days:
            return True

        return False

    def get_next_due(
        self,
        check_type: str,
        hours_since_last: float,
        cycles_since_last: int,
        days_since_last: int,
        daily_hours: float = 8.0,
        daily_cycles: float = 4.0,
    ) -> dict:
        """
        Estimate when next check will be due.

        Args:
            check_type: Check type letter
            hours_since_last: Flight hours since last check
            cycles_since_last: Flight cycles since last check
            days_since_last: Calendar days since last check
            daily_hours: Estimated daily flight hours
            daily_cycles: Estimated daily cycles

        Returns:
            Dict with remaining hours, cycles, days, and estimated days until due
        """
        interval = self.get_check_interval(check_type)

        hours_remaining = max(0, interval.flight_hours - hours_since_last)
        cycles_remaining = max(0, interval.flight_cycles - cycles_since_last)
        days_remaining = max(0, interval.calendar_days - days_since_last)

        # Estimate days until each limit is reached
        days_until_hours = hours_remaining / daily_hours if daily_hours > 0 else float('inf')
        days_until_cycles = cycles_remaining / daily_cycles if daily_cycles > 0 else float('inf')

        # Due when first limit is reached
        days_until_due = min(days_until_hours, days_until_cycles, days_remaining)

        return {
            "hours_remaining": hours_remaining,
            "cycles_remaining": cycles_remaining,
            "days_remaining": days_remaining,
            "estimated_days_until_due": days_until_due,
        }


def create_maintenance_scheduler(aircraft_type: str = "generic") -> MaintenanceScheduler:
    """Create a maintenance scheduler."""
    return MaintenanceScheduler(aircraft_type)
