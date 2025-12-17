"""
Maintenance check scheduling.

Provides scheduling logic for maintenance checks based on flight hours,
cycles, and calendar time. Integrates with MRO facility capacity.

References:
- 14 CFR 121.367: Maintenance, preventive maintenance, and alteration programs
- FAA AC 120-16G: Air Carrier Maintenance Programs
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple
from heapq import heappush, heappop

from atcsim.maintenance.check_types import (
    CheckType,
    CheckInterval,
    get_check_interval,
    get_all_check_intervals,
)
from atcsim.maintenance.tracker import (
    MaintenanceRecord,
    MaintenanceTracker,
    DispatchStatus,
)


logger = logging.getLogger(__name__)


class CheckDueStatus(Enum):
    """Status of a maintenance check relative to its due date."""
    NOT_DUE = auto()          # Check not yet due
    DUE_SOON = auto()         # Check due within planning horizon
    DUE_NOW = auto()          # Check is due
    OVERDUE = auto()          # Check is overdue
    CRITICAL_OVERDUE = auto() # Check critically overdue - ground aircraft


class CheckPriority(Enum):
    """Priority level for scheduling maintenance checks."""
    ROUTINE = 1       # Normal scheduling
    ELEVATED = 2      # Due soon, needs scheduling attention
    HIGH = 3          # Due now, schedule ASAP
    CRITICAL = 4      # Overdue, must ground if not scheduled immediately
    EMERGENCY = 5     # AD-driven, immediate action required


@dataclass
class ScheduledCheck:
    """
    A scheduled maintenance check.

    Represents a planned maintenance event with timing and resource allocation.
    """
    check_id: str
    tail_number: str
    aircraft_type: str
    check_type: CheckType
    scheduled_start: datetime
    scheduled_end: datetime
    facility_id: Optional[str] = None
    priority: CheckPriority = CheckPriority.ROUTINE
    status: str = "SCHEDULED"  # SCHEDULED, IN_PROGRESS, COMPLETED, CANCELLED

    # Metrics at time of scheduling
    hours_at_check: float = 0.0
    cycles_at_check: int = 0
    days_since_last_check: int = 0

    # Estimated vs actual
    estimated_duration_hours: float = 0.0
    actual_duration_hours: Optional[float] = None

    # Work scope
    work_packages: List[str] = field(default_factory=list)
    additional_findings: List[str] = field(default_factory=list)

    def __lt__(self, other: ScheduledCheck) -> bool:
        """Compare by scheduled start time for priority queue."""
        return self.scheduled_start < other.scheduled_start


@dataclass
class CheckDueInfo:
    """Information about an upcoming maintenance check."""
    tail_number: str
    aircraft_type: str
    check_type: CheckType
    status: CheckDueStatus
    priority: CheckPriority
    hours_remaining: float
    cycles_remaining: int
    days_remaining: int
    due_date_estimated: Optional[datetime] = None
    hours_until_overdue: float = 0.0


class MaintenanceScheduler:
    """
    Maintenance check scheduling engine.

    Plans and schedules maintenance checks based on aircraft status,
    MRO capacity, and operational requirements.
    """

    # Planning horizon thresholds (hours before check due)
    DUE_SOON_THRESHOLD_HOURS = 200  # Start planning
    DUE_NOW_THRESHOLD_HOURS = 50    # Must schedule
    OVERDUE_THRESHOLD_HOURS = 0     # Overdue
    CRITICAL_OVERDUE_HOURS = -100   # Ground aircraft

    def __init__(
        self,
        maintenance_tracker: MaintenanceTracker,
        average_daily_utilization: float = 10.0,  # Hours per day
    ):
        """
        Initialize the maintenance scheduler.

        Args:
            maintenance_tracker: The fleet maintenance tracker
            average_daily_utilization: Average flight hours per day per aircraft
        """
        self.tracker = maintenance_tracker
        self.avg_utilization = average_daily_utilization
        self._scheduled_checks: Dict[str, ScheduledCheck] = {}  # check_id -> check
        self._aircraft_schedule: Dict[str, List[str]] = {}  # tail -> [check_ids]
        self._next_check_id = 1

    def evaluate_check_status(
        self,
        record: MaintenanceRecord,
        check_type: CheckType,
    ) -> CheckDueInfo:
        """
        Evaluate the status of a specific check for an aircraft.

        Args:
            record: Aircraft maintenance record
            check_type: Type of check to evaluate

        Returns:
            CheckDueInfo with status and timing information
        """
        remaining = record.get_remaining_to_check(check_type)

        hours_remaining = remaining.get("hours", float("inf"))
        cycles_remaining = remaining.get("cycles", float("inf"))
        days_remaining = remaining.get("days", float("inf"))

        # Determine status based on hours (primary metric)
        if hours_remaining > self.DUE_SOON_THRESHOLD_HOURS:
            status = CheckDueStatus.NOT_DUE
            priority = CheckPriority.ROUTINE
        elif hours_remaining > self.DUE_NOW_THRESHOLD_HOURS:
            status = CheckDueStatus.DUE_SOON
            priority = CheckPriority.ELEVATED
        elif hours_remaining > self.OVERDUE_THRESHOLD_HOURS:
            status = CheckDueStatus.DUE_NOW
            priority = CheckPriority.HIGH
        elif hours_remaining > self.CRITICAL_OVERDUE_HOURS:
            status = CheckDueStatus.OVERDUE
            priority = CheckPriority.CRITICAL
        else:
            status = CheckDueStatus.CRITICAL_OVERDUE
            priority = CheckPriority.CRITICAL

        # Estimate due date based on average utilization
        due_date = None
        if hours_remaining != float("inf") and hours_remaining > 0:
            days_to_due = hours_remaining / self.avg_utilization
            due_date = datetime.now() + timedelta(days=days_to_due)

        return CheckDueInfo(
            tail_number=record.tail_number,
            aircraft_type=record.aircraft_type,
            check_type=check_type,
            status=status,
            priority=priority,
            hours_remaining=hours_remaining if hours_remaining != float("inf") else 0,
            cycles_remaining=int(cycles_remaining) if cycles_remaining != float("inf") else 0,
            days_remaining=int(days_remaining) if days_remaining != float("inf") else 0,
            due_date_estimated=due_date,
            hours_until_overdue=max(0, hours_remaining),
        )

    def get_fleet_check_status(self) -> List[CheckDueInfo]:
        """
        Get check status for all aircraft in the fleet.

        Returns:
            List of CheckDueInfo sorted by priority (most urgent first)
        """
        all_checks = []
        fleet_status = self.tracker.get_fleet_status()

        for tail_number, status in fleet_status.items():
            record = self.tracker.get_record(tail_number)
            if not record:
                continue

            # Check each check type
            for check_type in [CheckType.A_CHECK, CheckType.C_CHECK, CheckType.D_CHECK]:
                info = self.evaluate_check_status(record, check_type)
                if info.status != CheckDueStatus.NOT_DUE:
                    all_checks.append(info)

        # Sort by priority (highest first) then by hours remaining (lowest first)
        all_checks.sort(
            key=lambda x: (-x.priority.value, x.hours_remaining)
        )
        return all_checks

    def schedule_check(
        self,
        tail_number: str,
        check_type: CheckType,
        start_date: datetime,
        facility_id: Optional[str] = None,
        work_packages: Optional[List[str]] = None,
    ) -> Optional[ScheduledCheck]:
        """
        Schedule a maintenance check for an aircraft.

        Args:
            tail_number: Aircraft registration
            check_type: Type of check
            start_date: Scheduled start date
            facility_id: MRO facility ID
            work_packages: Additional work packages to include

        Returns:
            ScheduledCheck if successful, None otherwise
        """
        record = self.tracker.get_record(tail_number)
        if not record:
            logger.error(f"Unknown aircraft: {tail_number}")
            return None

        # Get check interval for duration estimate
        interval = get_check_interval(record.aircraft_type, check_type)
        if not interval:
            logger.error(f"No interval defined for {record.aircraft_type} {check_type.name}")
            return None

        duration_hours = interval.typical_duration_hours
        end_date = start_date + timedelta(hours=duration_hours)

        # Evaluate current status
        info = self.evaluate_check_status(record, check_type)

        check_id = f"CHK-{self._next_check_id:06d}"
        self._next_check_id += 1

        scheduled = ScheduledCheck(
            check_id=check_id,
            tail_number=tail_number,
            aircraft_type=record.aircraft_type,
            check_type=check_type,
            scheduled_start=start_date,
            scheduled_end=end_date,
            facility_id=facility_id,
            priority=info.priority,
            status="SCHEDULED",
            hours_at_check=record.total_airframe_hours + info.hours_remaining,
            cycles_at_check=record.total_cycles + info.cycles_remaining,
            days_since_last_check=info.days_remaining,
            estimated_duration_hours=duration_hours,
            work_packages=work_packages or [],
        )

        self._scheduled_checks[check_id] = scheduled
        if tail_number not in self._aircraft_schedule:
            self._aircraft_schedule[tail_number] = []
        self._aircraft_schedule[tail_number].append(check_id)

        logger.info(
            f"Scheduled {check_type.name} for {tail_number}: "
            f"{start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}"
        )

        return scheduled

    def start_check(self, check_id: str) -> bool:
        """
        Mark a scheduled check as started.

        Args:
            check_id: Check ID to start

        Returns:
            True if successful
        """
        check = self._scheduled_checks.get(check_id)
        if not check:
            logger.error(f"Unknown check: {check_id}")
            return False

        if check.status != "SCHEDULED":
            logger.warning(f"Check {check_id} status is {check.status}, cannot start")
            return False

        check.status = "IN_PROGRESS"

        # Update aircraft dispatch status
        record = self.tracker.get_record(check.tail_number)
        if record:
            record.dispatch_status = DispatchStatus.IN_MAINTENANCE
            record.is_airworthy = False

        logger.info(f"Started {check.check_type.name} for {check.tail_number}")
        return True

    def complete_check(
        self,
        check_id: str,
        actual_end: Optional[datetime] = None,
        findings: Optional[List[str]] = None,
    ) -> bool:
        """
        Mark a check as completed.

        Args:
            check_id: Check ID to complete
            actual_end: Actual completion time (defaults to now)
            findings: Any additional findings during the check

        Returns:
            True if successful
        """
        check = self._scheduled_checks.get(check_id)
        if not check:
            logger.error(f"Unknown check: {check_id}")
            return False

        if check.status != "IN_PROGRESS":
            logger.warning(f"Check {check_id} status is {check.status}, cannot complete")
            return False

        end_time = actual_end or datetime.now()
        check.status = "COMPLETED"
        check.actual_duration_hours = (end_time - check.scheduled_start).total_seconds() / 3600
        if findings:
            check.additional_findings = findings

        # Update maintenance record
        self.tracker.complete_check(check.tail_number, check.check_type, end_time)

        # Update dispatch status
        record = self.tracker.get_record(check.tail_number)
        if record:
            record.dispatch_status = DispatchStatus.AVAILABLE
            record.is_airworthy = True

        logger.info(
            f"Completed {check.check_type.name} for {check.tail_number} "
            f"(duration: {check.actual_duration_hours:.1f}h)"
        )
        return True

    def cancel_check(self, check_id: str, reason: str = "") -> bool:
        """
        Cancel a scheduled check.

        Args:
            check_id: Check ID to cancel
            reason: Reason for cancellation

        Returns:
            True if successful
        """
        check = self._scheduled_checks.get(check_id)
        if not check:
            logger.error(f"Unknown check: {check_id}")
            return False

        if check.status not in ("SCHEDULED", "IN_PROGRESS"):
            logger.warning(f"Check {check_id} status is {check.status}, cannot cancel")
            return False

        check.status = "CANCELLED"
        logger.info(f"Cancelled {check.check_type.name} for {check.tail_number}: {reason}")
        return True

    def get_scheduled_checks(
        self,
        tail_number: Optional[str] = None,
        facility_id: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[ScheduledCheck]:
        """
        Get scheduled checks with optional filters.

        Args:
            tail_number: Filter by aircraft
            facility_id: Filter by facility
            start_date: Filter by start date (on or after)
            end_date: Filter by end date (on or before)

        Returns:
            List of matching ScheduledCheck objects
        """
        results = []
        for check in self._scheduled_checks.values():
            if check.status in ("COMPLETED", "CANCELLED"):
                continue
            if tail_number and check.tail_number != tail_number:
                continue
            if facility_id and check.facility_id != facility_id:
                continue
            if start_date and check.scheduled_start < start_date:
                continue
            if end_date and check.scheduled_end > end_date:
                continue
            results.append(check)

        return sorted(results, key=lambda x: x.scheduled_start)

    def recommend_schedule(
        self,
        planning_horizon_days: int = 90,
    ) -> List[Tuple[str, CheckType, datetime, CheckPriority]]:
        """
        Generate scheduling recommendations for checks coming due.

        Args:
            planning_horizon_days: How far ahead to plan

        Returns:
            List of (tail_number, check_type, recommended_date, priority)
        """
        recommendations = []
        check_statuses = self.get_fleet_check_status()

        for info in check_statuses:
            if info.status == CheckDueStatus.NOT_DUE:
                continue

            # Skip if already scheduled
            existing = self.get_scheduled_checks(tail_number=info.tail_number)
            already_scheduled = any(
                c.check_type == info.check_type and c.status == "SCHEDULED"
                for c in existing
            )
            if already_scheduled:
                continue

            # Calculate recommended date
            if info.status == CheckDueStatus.CRITICAL_OVERDUE:
                # Schedule immediately
                recommended_date = datetime.now()
            elif info.status == CheckDueStatus.OVERDUE:
                # Schedule within a week
                recommended_date = datetime.now() + timedelta(days=3)
            elif info.status == CheckDueStatus.DUE_NOW:
                # Schedule within planning window
                days_until_due = info.hours_remaining / self.avg_utilization
                recommended_date = datetime.now() + timedelta(days=max(7, days_until_due - 10))
            else:
                # DUE_SOON - schedule with buffer
                days_until_due = info.hours_remaining / self.avg_utilization
                recommended_date = datetime.now() + timedelta(days=days_until_due - 20)

            # Only include if within planning horizon
            if (recommended_date - datetime.now()).days <= planning_horizon_days:
                recommendations.append((
                    info.tail_number,
                    info.check_type,
                    recommended_date,
                    info.priority,
                ))

        # Sort by priority and date
        recommendations.sort(key=lambda x: (-x[3].value, x[2]))
        return recommendations

    def get_aircraft_unavailability(
        self,
        tail_number: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Tuple[datetime, datetime, str]]:
        """
        Get periods when an aircraft is unavailable due to maintenance.

        Args:
            tail_number: Aircraft registration
            start_date: Start of period to check
            end_date: End of period to check

        Returns:
            List of (start, end, reason) tuples
        """
        unavailable = []
        checks = self.get_scheduled_checks(
            tail_number=tail_number,
            start_date=start_date,
            end_date=end_date,
        )
        for check in checks:
            unavailable.append((
                check.scheduled_start,
                check.scheduled_end,
                f"{check.check_type.name} at {check.facility_id or 'TBD'}"
            ))
        return unavailable
