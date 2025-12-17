r"""
Maintenance compliance checker implementing TLA+ safety invariants.

This module provides runtime enforcement of the safety properties
defined in MaintenanceScheduling.tla:
- NoFlightWithOverdueCheck
- MELExpirationEnforced
- ADComplianceRequired
- CheckIntervalCompliance

References:
- 14 CFR 121.367: Maintenance, preventive maintenance, and alteration programs
- 14 CFR 121.628: Inoperable instruments and equipment (MEL)
- 14 CFR Part 39: Airworthiness Directives
r"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Set, Tuple

from atcsim.maintenance.check_types import CheckType, get_check_interval
from atcsim.maintenance.tracker import MaintenanceRecord, DispatchStatus
from atcsim.maintenance.mel import MELItem, MELCategory
from atcsim.maintenance.airworthiness import AirworthinessDirective, ADPriority


logger = logging.getLogger(__name__)


# =============================================================================
# Safety Violation Types
# =============================================================================

class SafetyViolationType(Enum):
    """Types of safety violations per TLA+ invariants.r"""
    CHECK_OVERDUE = auto()              # NoFlightWithOverdueCheck violated
    MEL_EXPIRED = auto()                # MELExpirationEnforced violated
    AD_NON_COMPLIANT = auto()           # ADComplianceRequired violated
    CHECK_INTERVAL_EXCEEDED = auto()    # CheckIntervalCompliance violated
    GROUNDING_AD_ACTIVE = auto()        # Emergency/grounding AD present


@dataclass
class SafetyViolation:
    """A detected safety violation.r"""
    violation_type: SafetyViolationType
    aircraft_tail: str
    description: str
    severity: str  # "CRITICAL", "WARNING", "CAUTION"
    regulatory_reference: str
    detected_at: datetime = field(default_factory=datetime.now)

    def __str__(self) -> str:
        return f"[{self.severity}] {self.aircraft_tail}: {self.description}"


# =============================================================================
# Check Status Helper
# =============================================================================

class CheckDueStatus(Enum):
    """Status of maintenance check due date.r"""
    NOT_DUE = auto()
    DUE_SOON = auto()      # Within 10% of limit
    DUE_NOW = auto()       # At or past limit
    OVERDUE = auto()       # Past limit by grace period
    CRITICAL_OVERDUE = auto()  # Past limit by >10%


@dataclass
class CheckStatus:
    """Status of a specific check type for an aircraft.r"""
    check_type: CheckType
    status: CheckDueStatus
    hours_remaining: Optional[float] = None
    cycles_remaining: Optional[int] = None
    days_remaining: Optional[int] = None
    limiting_factor: str = ""  # "hours", "cycles", or "days"


# =============================================================================
# Compliance Checker (Implements TLA+ Safety Invariants)
# =============================================================================

class ComplianceChecker:
    r"""
    Runtime compliance checker implementing TLA+ safety invariants.

    This class provides methods to verify that aircraft operations
    comply with the safety properties defined in MaintenanceScheduling.tla.
    r"""

    # Grace periods per TLA+ CheckIntervalCompliance
    A_CHECK_GRACE_HOURS = 50
    C_CHECK_GRACE_HOURS = 100
    D_CHECK_GRACE_HOURS = 200

    def __init__(self):
        self.violations: List[SafetyViolation] = []
        self.grounding_ads: Set[str] = set()  # AD numbers requiring grounding

    def register_grounding_ad(self, ad_number: str) -> None:
        """Register an AD that requires grounding if non-compliant.r"""
        self.grounding_ads.add(ad_number)
        logger.info(f"Registered grounding AD: {ad_number}")

    # -------------------------------------------------------------------------
    # TLA+ Helper Predicates
    # -------------------------------------------------------------------------

    def a_check_due(self, record: MaintenanceRecord) -> bool:
        r"""
        ACheckDue(ac) == hoursSinceACheck[ac] >= A_CHECK_HOURS
                      \/ daysSinceACheck[ac] >= A_CHECK_DAYS
        r"""
        interval = get_check_interval(record.aircraft_type, CheckType.A_CHECK)
        if not interval:
            return False

        if interval.flight_hours and record.hours_since_a_check >= interval.flight_hours:
            return True
        if interval.calendar_days and record.days_since_a_check >= interval.calendar_days:
            return True
        return False

    def c_check_due(self, record: MaintenanceRecord) -> bool:
        r"""
        CCheckDue(ac) == hoursSinceCCheck[ac] >= C_CHECK_HOURS
                      \/ daysSinceCCheck[ac] >= C_CHECK_DAYS
        r"""
        interval = get_check_interval(record.aircraft_type, CheckType.C_CHECK)
        if not interval:
            return False

        if interval.flight_hours and record.hours_since_c_check >= interval.flight_hours:
            return True
        if interval.calendar_days and record.days_since_c_check >= interval.calendar_days:
            return True
        return False

    def d_check_due(self, record: MaintenanceRecord) -> bool:
        r"""
        DCheckDue(ac) == hoursSinceDCheck[ac] >= D_CHECK_HOURS
                      \/ daysSinceDCheck[ac] >= D_CHECK_DAYS
        r"""
        interval = get_check_interval(record.aircraft_type, CheckType.D_CHECK)
        if not interval:
            return False

        if interval.flight_hours and record.hours_since_d_check >= interval.flight_hours:
            return True
        if interval.calendar_days and record.days_since_d_check >= interval.calendar_days:
            return True
        return False

    def check_overdue(self, record: MaintenanceRecord) -> bool:
        r"""
        CheckOverdue(ac) == ACheckDue(ac) \/ CCheckDue(ac) \/ DCheckDue(ac)
        r"""
        return self.a_check_due(record) or self.c_check_due(record) or self.d_check_due(record)

    def mel_expired(
        self,
        record: MaintenanceRecord,
        mel_items: List[MELItem],
    ) -> bool:
        r"""
        MELExpired(ac) == \E item \in melItems[ac]: item.daysRemaining <= 0
        r"""
        for item in mel_items:
            if item.aircraft_tail == record.tail_number and item.is_active:
                if item.is_expired():
                    return True
        return False

    def has_grounding_ad(
        self,
        record: MaintenanceRecord,
        open_ads: List[AirworthinessDirective],
    ) -> bool:
        r"""
        HasGroundingAD(ac) == openADs[ac] \cap groundingADs /= {}
        r"""
        for ad in open_ads:
            if ad.ad_number in self.grounding_ads:
                return True
            if ad.requires_grounding:
                return True
            if ad.is_emergency:
                return True
        return False

    def can_dispatch(
        self,
        record: MaintenanceRecord,
        mel_items: List[MELItem],
        open_ads: List[AirworthinessDirective],
    ) -> Tuple[bool, List[str]]:
        r"""
        CanDispatch(ac) ==
            /\ dispatchStatus[ac] = "AVAILABLE"
            /\ ~CheckOverdue(ac)
            /\ ~MELExpired(ac)
            /\ ~HasGroundingAD(ac)

        Returns:
            Tuple of (can_dispatch, list of reasons if cannot dispatch)
        r"""
        reasons = []

        # Check dispatch status
        if record.dispatch_status != DispatchStatus.AVAILABLE:
            reasons.append(f"Aircraft status is {record.dispatch_status.name}")

        # Check maintenance overdue
        if self.check_overdue(record):
            if self.a_check_due(record):
                reasons.append("A-check is overdue")
            if self.c_check_due(record):
                reasons.append("C-check is overdue")
            if self.d_check_due(record):
                reasons.append("D-check is overdue")

        # Check MEL expiration
        if self.mel_expired(record, mel_items):
            reasons.append("MEL item(s) expired")

        # Check grounding ADs
        if self.has_grounding_ad(record, open_ads):
            reasons.append("Grounding AD non-compliant")

        return len(reasons) == 0, reasons

    # -------------------------------------------------------------------------
    # TLA+ Safety Invariant Checks
    # -------------------------------------------------------------------------

    def check_no_flight_with_overdue_check(
        self,
        record: MaintenanceRecord,
    ) -> Optional[SafetyViolation]:
        r"""
        NoFlightWithOverdueCheck ==
            \A ac \in Aircraft:
                CheckOverdue(ac) =>
                    dispatchStatus[ac] \in {"AOG", "IN_MAINTENANCE", "GROUNDED"}
        r"""
        if self.check_overdue(record):
            if record.dispatch_status == DispatchStatus.AVAILABLE:
                return SafetyViolation(
                    violation_type=SafetyViolationType.CHECK_OVERDUE,
                    aircraft_tail=record.tail_number,
                    description="Aircraft available for dispatch with overdue check",
                    severity="CRITICAL",
                    regulatory_reference="14 CFR 121.367",
                )
        return None

    def check_mel_expiration_enforced(
        self,
        record: MaintenanceRecord,
        mel_items: List[MELItem],
    ) -> Optional[SafetyViolation]:
        r"""
        MELExpirationEnforced ==
            \A ac \in Aircraft:
                MELExpired(ac) =>
                    dispatchStatus[ac] \in {"AOG", "GROUNDED"}
        r"""
        if self.mel_expired(record, mel_items):
            if record.dispatch_status not in {DispatchStatus.AOG, DispatchStatus.GROUNDED_AD}:
                expired_items = [
                    item for item in mel_items
                    if item.aircraft_tail == record.tail_number
                    and item.is_active and item.is_expired()
                ]
                return SafetyViolation(
                    violation_type=SafetyViolationType.MEL_EXPIRED,
                    aircraft_tail=record.tail_number,
                    description=f"Aircraft dispatchable with {len(expired_items)} expired MEL item(s)",
                    severity="CRITICAL",
                    regulatory_reference="14 CFR 121.628",
                )
        return None

    def check_ad_compliance_required(
        self,
        record: MaintenanceRecord,
        open_ads: List[AirworthinessDirective],
    ) -> Optional[SafetyViolation]:
        r"""
        ADComplianceRequired ==
            \A ac \in Aircraft:
                HasGroundingAD(ac) =>
                    dispatchStatus[ac] = "GROUNDED"
        r"""
        if self.has_grounding_ad(record, open_ads):
            if record.dispatch_status != DispatchStatus.GROUNDED_AD:
                grounding = [ad for ad in open_ads if ad.requires_grounding or ad.is_emergency]
                return SafetyViolation(
                    violation_type=SafetyViolationType.GROUNDING_AD_ACTIVE,
                    aircraft_tail=record.tail_number,
                    description=f"Aircraft not grounded with {len(grounding)} grounding AD(s)",
                    severity="CRITICAL",
                    regulatory_reference="14 CFR Part 39",
                )
        return None

    def check_interval_compliance(
        self,
        record: MaintenanceRecord,
    ) -> Optional[SafetyViolation]:
        r"""
        CheckIntervalCompliance ==
            \A ac \in Aircraft:
                /\ hoursSinceACheck[ac] <= A_CHECK_HOURS + 50
                /\ hoursSinceCCheck[ac] <= C_CHECK_HOURS + 100
                /\ hoursSinceDCheck[ac] <= D_CHECK_HOURS + 200
        r"""
        a_interval = get_check_interval(record.aircraft_type, CheckType.A_CHECK)
        c_interval = get_check_interval(record.aircraft_type, CheckType.C_CHECK)
        d_interval = get_check_interval(record.aircraft_type, CheckType.D_CHECK)

        violations = []

        if a_interval and a_interval.flight_hours:
            max_hours = a_interval.flight_hours + self.A_CHECK_GRACE_HOURS
            if record.hours_since_a_check > max_hours:
                violations.append(f"A-check: {record.hours_since_a_check:.0f}h > {max_hours:.0f}h limit")

        if c_interval and c_interval.flight_hours:
            max_hours = c_interval.flight_hours + self.C_CHECK_GRACE_HOURS
            if record.hours_since_c_check > max_hours:
                violations.append(f"C-check: {record.hours_since_c_check:.0f}h > {max_hours:.0f}h limit")

        if d_interval and d_interval.flight_hours:
            max_hours = d_interval.flight_hours + self.D_CHECK_GRACE_HOURS
            if record.hours_since_d_check > max_hours:
                violations.append(f"D-check: {record.hours_since_d_check:.0f}h > {max_hours:.0f}h limit")

        if violations:
            return SafetyViolation(
                violation_type=SafetyViolationType.CHECK_INTERVAL_EXCEEDED,
                aircraft_tail=record.tail_number,
                description=f"Check intervals exceeded: {'; '.join(violations)}",
                severity="CRITICAL",
                regulatory_reference="14 CFR 121.367",
            )
        return None

    def verify_safety_invariant(
        self,
        record: MaintenanceRecord,
        mel_items: List[MELItem],
        open_ads: List[AirworthinessDirective],
    ) -> List[SafetyViolation]:
        r"""
        SafetyInvariant ==
            /\ NoFlightWithOverdueCheck
            /\ MELExpirationEnforced
            /\ ADComplianceRequired

        Verify all safety invariants for an aircraft.

        Returns:
            List of safety violations (empty if compliant)
        r"""
        violations = []

        violation = self.check_no_flight_with_overdue_check(record)
        if violation:
            violations.append(violation)

        violation = self.check_mel_expiration_enforced(record, mel_items)
        if violation:
            violations.append(violation)

        violation = self.check_ad_compliance_required(record, open_ads)
        if violation:
            violations.append(violation)

        violation = self.check_interval_compliance(record)
        if violation:
            violations.append(violation)

        return violations

    # -------------------------------------------------------------------------
    # Check Status Computation
    # -------------------------------------------------------------------------

    def get_check_status(
        self,
        record: MaintenanceRecord,
        check_type: CheckType,
    ) -> CheckStatus:
        """Get detailed status of a specific check type.r"""
        interval = get_check_interval(record.aircraft_type, check_type)
        if not interval:
            return CheckStatus(
                check_type=check_type,
                status=CheckDueStatus.NOT_DUE,
            )

        # Get hours since check based on type
        if check_type == CheckType.A_CHECK:
            hours_since = record.hours_since_a_check
            days_since = record.days_since_a_check
        elif check_type == CheckType.C_CHECK:
            hours_since = record.hours_since_c_check
            days_since = record.days_since_c_check
        elif check_type == CheckType.D_CHECK:
            hours_since = record.hours_since_d_check
            days_since = record.days_since_d_check
        else:
            return CheckStatus(check_type=check_type, status=CheckDueStatus.NOT_DUE)

        # Calculate remaining
        hours_remaining = None
        days_remaining = None
        limiting_factor = ""

        if interval.flight_hours:
            hours_remaining = interval.flight_hours - hours_since
        if interval.calendar_days:
            days_remaining = interval.calendar_days - days_since

        # Determine limiting factor
        hours_pct = (hours_since / interval.flight_hours * 100) if interval.flight_hours else 0
        days_pct = (days_since / interval.calendar_days * 100) if interval.calendar_days else 0

        if hours_pct >= days_pct:
            limiting_factor = "hours"
        else:
            limiting_factor = "days"

        # Determine status
        max_pct = max(hours_pct, days_pct)

        if max_pct >= 110:
            status = CheckDueStatus.CRITICAL_OVERDUE
        elif max_pct >= 100:
            status = CheckDueStatus.OVERDUE
        elif max_pct >= 100:
            status = CheckDueStatus.DUE_NOW
        elif max_pct >= 90:
            status = CheckDueStatus.DUE_SOON
        else:
            status = CheckDueStatus.NOT_DUE

        return CheckStatus(
            check_type=check_type,
            status=status,
            hours_remaining=hours_remaining,
            days_remaining=days_remaining,
            limiting_factor=limiting_factor,
        )

    def get_all_check_statuses(
        self,
        record: MaintenanceRecord,
    ) -> Dict[CheckType, CheckStatus]:
        """Get status of all check types for an aircraft.r"""
        return {
            CheckType.A_CHECK: self.get_check_status(record, CheckType.A_CHECK),
            CheckType.C_CHECK: self.get_check_status(record, CheckType.C_CHECK),
            CheckType.D_CHECK: self.get_check_status(record, CheckType.D_CHECK),
        }
