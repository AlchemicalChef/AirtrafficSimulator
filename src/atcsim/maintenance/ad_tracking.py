"""
Airworthiness Directive (AD) Tracking Module.

Provides AD compliance tracking per 14 CFR Part 39.

References:
- 14 CFR Part 39: Airworthiness Directives
- FAA AC 39-7D: Airworthiness Directives

ADs are legally mandatory modifications or inspections that must be
completed within specified timeframes to maintain airworthiness.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)


class ADType(Enum):
    """Type of Airworthiness Directive."""

    EMERGENCY = auto()    # Immediate compliance required
    STANDARD = auto()     # Normal compliance timeframe
    OPTIONAL = auto()     # Optional terminating action


class ADComplianceMethod(Enum):
    """Method of AD compliance."""

    INSPECTION = auto()      # Repetitive inspection
    MODIFICATION = auto()    # One-time modification (terminates AD)
    REPLACEMENT = auto()     # Part replacement
    LIMITATION = auto()      # Operating limitation


@dataclass
class AirworthinessDirectiveItem:
    """
    An Airworthiness Directive tracking item.

    Represents a mandatory modification or inspection per 14 CFR Part 39.
    """

    ad_number: str  # e.g., "2024-15-12"
    subject: str    # Description of the issue
    compliance_date: datetime

    # AD details
    ad_type: ADType = ADType.STANDARD
    compliance_method: ADComplianceMethod = ADComplianceMethod.INSPECTION

    # Recurring parameters
    recurring: bool = False
    recurring_interval_hours: float = 0.0
    recurring_interval_cycles: int = 0
    recurring_interval_days: int = 0

    # Status tracking
    is_complied: bool = False
    compliance_completed_date: Optional[datetime] = None
    compliance_work_order: Optional[str] = None
    next_compliance_due: Optional[datetime] = None

    # Aircraft tracking
    applicable_aircraft: List[str] = field(default_factory=list)
    affected_part_numbers: List[str] = field(default_factory=list)

    # Terminating action (if any)
    has_terminating_action: bool = False
    terminating_action_completed: bool = False
    terminating_action_description: str = ""

    # Additional info
    effective_date: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    superseded_by: Optional[str] = None
    remarks: str = ""

    # Hours/cycles at last compliance
    hours_at_compliance: float = 0.0
    cycles_at_compliance: int = 0

    def is_pending(self) -> bool:
        """
        Check if AD compliance is pending.

        Returns:
            True if AD requires compliance action
        """
        if self.is_complied and not self.recurring:
            return False
        if self.terminating_action_completed:
            return False
        return True

    def is_overdue(self, as_of: Optional[datetime] = None) -> bool:
        """
        Check if AD compliance is overdue.

        Args:
            as_of: Date to check against (defaults to now)

        Returns:
            True if compliance date has passed
        """
        check_time = as_of or datetime.now(timezone.utc)

        # Check initial compliance
        if not self.is_complied:
            return check_time > self.compliance_date

        # Check recurring compliance
        if self.recurring and self.next_compliance_due:
            return check_time > self.next_compliance_due

        return False

    def aircraft_dispatchable(self) -> bool:
        """
        Check if aircraft can be dispatched per AD status.

        Returns:
            False if AD is overdue (aircraft must be grounded)
        """
        return not self.is_overdue()

    def days_until_due(self, as_of: Optional[datetime] = None) -> int:
        """Get days until compliance is due."""
        check_time = as_of or datetime.now(timezone.utc)

        if not self.is_complied:
            due_date = self.compliance_date
        elif self.recurring and self.next_compliance_due:
            due_date = self.next_compliance_due
        else:
            return 999  # No pending compliance

        delta = due_date - check_time
        return delta.days

    def comply(
        self,
        work_order: str,
        completed_date: Optional[datetime] = None,
        hours_at_compliance: float = 0.0,
        cycles_at_compliance: int = 0,
    ) -> None:
        """
        Record compliance with the AD.

        Args:
            work_order: Work order number
            completed_date: Date of compliance
            hours_at_compliance: Airframe hours at compliance
            cycles_at_compliance: Airframe cycles at compliance
        """
        self.is_complied = True
        self.compliance_completed_date = completed_date or datetime.now(timezone.utc)
        self.compliance_work_order = work_order
        self.hours_at_compliance = hours_at_compliance
        self.cycles_at_compliance = cycles_at_compliance

        # Calculate next due date for recurring ADs
        if self.recurring:
            if self.recurring_interval_days > 0:
                self.next_compliance_due = (
                    self.compliance_completed_date +
                    timedelta(days=self.recurring_interval_days)
                )
            else:
                # Hours/cycles based - would need current hours to calculate
                # For now, set a placeholder
                self.next_compliance_due = None

        logger.info(f"AD {self.ad_number} compliance recorded: WO {work_order}")

    def complete_terminating_action(self, work_order: str) -> None:
        """
        Complete the terminating action for this AD.

        Terminating action removes the recurring inspection requirement.

        Args:
            work_order: Work order number
        """
        if self.has_terminating_action:
            self.terminating_action_completed = True
            self.is_complied = True
            self.compliance_work_order = work_order
            self.recurring = False  # No more recurring compliance needed
            logger.info(f"AD {self.ad_number} terminating action completed: WO {work_order}")


class ADTracker:
    """
    Fleet-wide Airworthiness Directive tracking.

    Tracks all ADs applicable to the fleet and monitors compliance status.
    """

    def __init__(self):
        """Initialize the AD tracker."""
        self._ads: Dict[str, AirworthinessDirectiveItem] = {}
        self._by_aircraft: Dict[str, List[str]] = {}  # tail -> list of ad_numbers

    def create_ad(
        self,
        ad_number: str,
        subject: str,
        compliance_date: datetime,
        recurring: bool = False,
        recurring_interval_hours: float = 0.0,
        recurring_interval_cycles: int = 0,
        recurring_interval_days: int = 0,
        ad_type: ADType = ADType.STANDARD,
        compliance_method: ADComplianceMethod = ADComplianceMethod.INSPECTION,
        applicable_aircraft: Optional[List[str]] = None,
        has_terminating_action: bool = False,
        terminating_action_description: str = "",
    ) -> AirworthinessDirectiveItem:
        """
        Create and track a new Airworthiness Directive.

        Args:
            ad_number: AD number (e.g., "2024-15-12")
            subject: Description of the issue
            compliance_date: Date by which compliance is required
            recurring: Whether this is a recurring inspection
            recurring_interval_hours: Hours between recurring inspections
            recurring_interval_cycles: Cycles between recurring inspections
            recurring_interval_days: Days between recurring inspections
            ad_type: Type of AD (emergency, standard, optional)
            compliance_method: Method of compliance
            applicable_aircraft: List of affected aircraft
            has_terminating_action: Whether a terminating action exists
            terminating_action_description: Description of terminating action

        Returns:
            The created AirworthinessDirectiveItem
        """
        ad = AirworthinessDirectiveItem(
            ad_number=ad_number,
            subject=subject,
            compliance_date=compliance_date,
            recurring=recurring,
            recurring_interval_hours=recurring_interval_hours,
            recurring_interval_cycles=recurring_interval_cycles,
            recurring_interval_days=recurring_interval_days,
            ad_type=ad_type,
            compliance_method=compliance_method,
            applicable_aircraft=applicable_aircraft or [],
            has_terminating_action=has_terminating_action,
            terminating_action_description=terminating_action_description,
        )

        self._ads[ad_number] = ad

        # Track by aircraft
        for tail in (applicable_aircraft or []):
            if tail not in self._by_aircraft:
                self._by_aircraft[tail] = []
            self._by_aircraft[tail].append(ad_number)

        logger.info(f"Created AD {ad_number}: {subject}")
        return ad

    def get_ad(self, ad_number: str) -> Optional[AirworthinessDirectiveItem]:
        """Get an AD by number."""
        return self._ads.get(ad_number)

    def get_ads_for_aircraft(self, tail_number: str) -> List[AirworthinessDirectiveItem]:
        """Get all ADs applicable to an aircraft."""
        ad_numbers = self._by_aircraft.get(tail_number, [])
        return [self._ads[num] for num in ad_numbers if num in self._ads]

    def get_pending_ads(self, tail_number: Optional[str] = None) -> List[AirworthinessDirectiveItem]:
        """Get all pending ADs (optionally for a specific aircraft)."""
        if tail_number:
            ads = self.get_ads_for_aircraft(tail_number)
        else:
            ads = list(self._ads.values())
        return [ad for ad in ads if ad.is_pending()]

    def get_overdue_ads(self, tail_number: Optional[str] = None) -> List[AirworthinessDirectiveItem]:
        """Get all overdue ADs (optionally for a specific aircraft)."""
        if tail_number:
            ads = self.get_ads_for_aircraft(tail_number)
        else:
            ads = list(self._ads.values())
        return [ad for ad in ads if ad.is_overdue()]

    def can_dispatch(self, tail_number: str) -> tuple[bool, List[str]]:
        """
        Check if aircraft can be dispatched per AD status.

        Args:
            tail_number: Aircraft registration

        Returns:
            Tuple of (can_dispatch, list of blocking AD numbers)
        """
        overdue = self.get_overdue_ads(tail_number)
        if overdue:
            return False, [ad.ad_number for ad in overdue]
        return True, []

    def record_compliance(
        self,
        ad_number: str,
        work_order: str,
        completed_date: Optional[datetime] = None,
        hours: float = 0.0,
        cycles: int = 0,
        is_terminating: bool = False,
    ) -> bool:
        """
        Record compliance with an AD.

        Args:
            ad_number: AD number
            work_order: Work order number
            completed_date: Compliance date
            hours: Airframe hours at compliance
            cycles: Airframe cycles at compliance
            is_terminating: Whether this is the terminating action

        Returns:
            True if successful
        """
        ad = self._ads.get(ad_number)
        if not ad:
            logger.error(f"Unknown AD: {ad_number}")
            return False

        if is_terminating and ad.has_terminating_action:
            ad.complete_terminating_action(work_order)
        else:
            ad.comply(work_order, completed_date, hours, cycles)

        return True

    def get_compliance_summary(self) -> Dict[str, Dict]:
        """Get summary of AD compliance status."""
        total = len(self._ads)
        complied = sum(1 for ad in self._ads.values() if ad.is_complied and not ad.recurring)
        pending = sum(1 for ad in self._ads.values() if ad.is_pending())
        overdue = sum(1 for ad in self._ads.values() if ad.is_overdue())

        return {
            "total_ads": total,
            "complied": complied,
            "pending": pending,
            "overdue": overdue,
            "compliance_rate": (complied / total * 100) if total > 0 else 100.0,
        }


def create_ad_tracker() -> ADTracker:
    """Create an AD tracker."""
    return ADTracker()
