"""
Airworthiness Directive (AD) and Service Bulletin (SB) tracking.

Provides compliance tracking for mandatory and recommended airworthiness actions.

References:
- 14 CFR Part 39: Airworthiness Directives
- 14 CFR 91.403: General maintenance requirements
- 14 CFR 121.1109: Continued airworthiness
- EASA Part 21.A.3B: AD compliance
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Set, Callable


logger = logging.getLogger(__name__)


class ADComplianceStatus(Enum):
    """Status of AD compliance for an aircraft."""
    NOT_APPLICABLE = auto()    # AD doesn't apply to this aircraft
    OPEN = auto()              # AD applies, not yet complied
    IN_PROGRESS = auto()       # Compliance action started
    COMPLIED = auto()          # AD has been complied with
    SUPERSEDED = auto()        # AD superseded by newer AD
    TERMINATED = auto()        # Terminating action completed


class ADPriority(Enum):
    """Priority level for AD compliance."""
    ROUTINE = auto()           # Normal compliance timeline
    PRIORITY = auto()          # Accelerated compliance recommended
    EMERGENCY = auto()         # Immediate compliance required (ground aircraft)


class SBCategory(Enum):
    """Service Bulletin categories."""
    ALERT = auto()             # Safety-related, often becomes AD
    MANDATORY = auto()         # Required by operator/regulator
    RECOMMENDED = auto()       # Manufacturer recommended
    OPTIONAL = auto()          # Operator discretion


class SBStatus(Enum):
    """Service Bulletin compliance status."""
    OPEN = auto()              # Not incorporated
    SCHEDULED = auto()         # Scheduled for incorporation
    INCORPORATED = auto()      # SB has been incorporated
    NOT_APPLICABLE = auto()    # SB doesn't apply


@dataclass
class ComplianceMethod:
    """
    A method for complying with an AD or SB.

    May be one-time (terminating) or repetitive.
    """
    method_id: str
    description: str
    is_terminating: bool = False  # True if this terminates repetitive requirements
    compliance_hours: Optional[float] = None  # FH threshold
    compliance_cycles: Optional[int] = None   # FC threshold
    compliance_calendar_days: Optional[int] = None  # Calendar threshold
    estimated_labor_hours: float = 0.0
    parts_required: List[str] = field(default_factory=list)


@dataclass
class AirworthinessDirective:
    """
    An Airworthiness Directive (AD) requiring compliance.

    ADs are legally binding regulations issued by the FAA/EASA to address
    unsafe conditions in aircraft, engines, propellers, or appliances.

    Attributes:
        ad_number: AD number (e.g., "2020-24-02" for MCAS)
        title: Title/subject of the AD
        authority: Issuing authority ("FAA", "EASA", etc.)
        effective_date: Date AD becomes effective
    """
    ad_number: str
    title: str
    authority: str  # "FAA", "EASA", "Transport Canada", etc.
    effective_date: datetime

    # Applicability
    applicability_text: str = ""  # Free-text applicability statement
    applicable_aircraft_types: List[str] = field(default_factory=list)
    applicable_serial_numbers: Optional[str] = None  # e.g., "1-500", "ALL"
    applicable_engine_types: List[str] = field(default_factory=list)

    # Priority and compliance
    priority: ADPriority = ADPriority.ROUTINE
    is_emergency: bool = False
    requires_grounding: bool = False  # Ground aircraft immediately if non-compliant

    # Compliance requirements
    compliance_methods: List[ComplianceMethod] = field(default_factory=list)
    initial_compliance_hours: Optional[float] = None
    initial_compliance_cycles: Optional[int] = None
    initial_compliance_date: Optional[datetime] = None
    repetitive_interval_hours: Optional[float] = None
    repetitive_interval_cycles: Optional[int] = None
    repetitive_interval_days: Optional[int] = None

    # Documentation
    docket_number: str = ""
    amendment_number: str = ""
    supersedes: Optional[str] = None  # AD number this supersedes
    superseded_by: Optional[str] = None  # AD number that superseded this

    # Costs
    estimated_cost_labor: float = 0.0
    estimated_cost_parts: float = 0.0

    def is_applicable(
        self,
        aircraft_type: str,
        serial_number: Optional[str] = None,
        engine_type: Optional[str] = None,
    ) -> bool:
        """
        Check if this AD is applicable to a specific aircraft.

        Args:
            aircraft_type: ICAO aircraft type code
            serial_number: Aircraft serial number (optional)
            engine_type: Engine type designator (optional)

        Returns:
            True if AD is applicable
        """
        # Check aircraft type
        if self.applicable_aircraft_types:
            # Handle wildcards like "B737" matching "B738", "B739", etc.
            type_match = any(
                aircraft_type.upper().startswith(t.upper().rstrip("*"))
                for t in self.applicable_aircraft_types
            )
            if not type_match:
                return False

        # Check engine type if specified
        if self.applicable_engine_types and engine_type:
            if engine_type.upper() not in [e.upper() for e in self.applicable_engine_types]:
                return False

        return True


@dataclass
class ADComplianceRecord:
    """
    Record of AD compliance for a specific aircraft.

    Tracks compliance status, dates, and related work orders.
    """
    ad_number: str
    tail_number: str
    status: ADComplianceStatus = ADComplianceStatus.OPEN

    # Initial compliance
    initial_compliance_date: Optional[datetime] = None
    initial_compliance_work_order: Optional[str] = None
    method_used: Optional[str] = None

    # Repetitive compliance
    last_compliance_date: Optional[datetime] = None
    last_compliance_hours: Optional[float] = None
    last_compliance_cycles: Optional[int] = None
    next_due_date: Optional[datetime] = None
    next_due_hours: Optional[float] = None
    next_due_cycles: Optional[int] = None

    # Terminating action
    terminating_action_complete: bool = False
    terminating_action_date: Optional[datetime] = None

    # Notes
    remarks: str = ""
    compliance_history: List[Dict] = field(default_factory=list)


@dataclass
class ServiceBulletin:
    """
    A Service Bulletin (SB) from the manufacturer.

    SBs are manufacturer recommendations for modifications or inspections.
    Unlike ADs, they are not legally mandated unless adopted by the operator
    or made mandatory by regulation.
    """
    sb_number: str  # e.g., "737-53-1318" for Boeing, "A320-71A2069" for Airbus
    title: str
    manufacturer: str  # "BOEING", "AIRBUS", etc.
    issue_date: datetime
    revision: str = "Original"
    revision_date: Optional[datetime] = None

    # Category
    category: SBCategory = SBCategory.OPTIONAL

    # Applicability
    effectivity: str = ""  # Line/variable numbers
    applicable_aircraft_types: List[str] = field(default_factory=list)

    # Compliance
    compliance_deadline: Optional[datetime] = None
    recommended_incorporation: str = ""  # "During next C-check", etc.

    # Estimated resources
    estimated_labor_hours: float = 0.0
    estimated_parts_cost: float = 0.0
    estimated_downtime_hours: float = 0.0

    # Related documents
    related_ads: List[str] = field(default_factory=list)
    engineering_order: Optional[str] = None


@dataclass
class SBComplianceRecord:
    """Record of SB compliance for a specific aircraft."""
    sb_number: str
    tail_number: str
    status: SBStatus = SBStatus.OPEN

    incorporated_date: Optional[datetime] = None
    incorporated_work_order: Optional[str] = None
    remarks: str = ""


class ComplianceTracker:
    """
    Tracks AD and SB compliance across a fleet.

    Manages compliance status, calculates due dates, and provides
    fleet-wide compliance reporting.
    """

    def __init__(self):
        """Initialize the compliance tracker."""
        self._ads: Dict[str, AirworthinessDirective] = {}  # ad_number -> AD
        self._sbs: Dict[str, ServiceBulletin] = {}  # sb_number -> SB
        self._ad_compliance: Dict[str, Dict[str, ADComplianceRecord]] = {}  # tail -> {ad -> record}
        self._sb_compliance: Dict[str, Dict[str, SBComplianceRecord]] = {}  # tail -> {sb -> record}
        self._grounding_handlers: List[Callable[[str, str], None]] = []

    def register_ad(self, ad: AirworthinessDirective) -> None:
        """
        Register an Airworthiness Directive in the system.

        Args:
            ad: The AirworthinessDirective to register
        """
        self._ads[ad.ad_number] = ad
        logger.info(f"Registered AD {ad.ad_number}: {ad.title}")

    def register_sb(self, sb: ServiceBulletin) -> None:
        """
        Register a Service Bulletin in the system.

        Args:
            sb: The ServiceBulletin to register
        """
        self._sbs[sb.sb_number] = sb
        logger.info(f"Registered SB {sb.sb_number}: {sb.title}")

    def evaluate_applicability(
        self,
        tail_number: str,
        aircraft_type: str,
        serial_number: Optional[str] = None,
        engine_type: Optional[str] = None,
    ) -> List[AirworthinessDirective]:
        """
        Evaluate which ADs are applicable to an aircraft.

        Args:
            tail_number: Aircraft registration
            aircraft_type: ICAO type code
            serial_number: Serial number
            engine_type: Engine type

        Returns:
            List of applicable AirworthinessDirectives
        """
        applicable = []
        for ad in self._ads.values():
            if ad.is_applicable(aircraft_type, serial_number, engine_type):
                applicable.append(ad)

                # Create compliance record if doesn't exist
                if tail_number not in self._ad_compliance:
                    self._ad_compliance[tail_number] = {}
                if ad.ad_number not in self._ad_compliance[tail_number]:
                    self._ad_compliance[tail_number][ad.ad_number] = ADComplianceRecord(
                        ad_number=ad.ad_number,
                        tail_number=tail_number,
                    )

        return applicable

    def record_ad_compliance(
        self,
        tail_number: str,
        ad_number: str,
        compliance_date: datetime,
        work_order: str,
        method_id: Optional[str] = None,
        is_terminating: bool = False,
        current_hours: Optional[float] = None,
        current_cycles: Optional[int] = None,
    ) -> bool:
        """
        Record compliance with an AD.

        Args:
            tail_number: Aircraft registration
            ad_number: AD number
            compliance_date: Date of compliance
            work_order: Work order number
            method_id: Compliance method used
            is_terminating: Whether this is a terminating action
            current_hours: Aircraft hours at compliance
            current_cycles: Aircraft cycles at compliance

        Returns:
            True if successful
        """
        ad = self._ads.get(ad_number)
        if not ad:
            logger.error(f"Unknown AD: {ad_number}")
            return False

        if tail_number not in self._ad_compliance:
            self._ad_compliance[tail_number] = {}

        record = self._ad_compliance[tail_number].get(ad_number)
        if not record:
            record = ADComplianceRecord(ad_number=ad_number, tail_number=tail_number)
            self._ad_compliance[tail_number][ad_number] = record

        # Update record
        record.last_compliance_date = compliance_date
        record.last_compliance_hours = current_hours
        record.last_compliance_cycles = current_cycles
        record.method_used = method_id

        if record.initial_compliance_date is None:
            record.initial_compliance_date = compliance_date
            record.initial_compliance_work_order = work_order

        if is_terminating:
            record.terminating_action_complete = True
            record.terminating_action_date = compliance_date
            record.status = ADComplianceStatus.TERMINATED
        else:
            record.status = ADComplianceStatus.COMPLIED
            # Calculate next due if repetitive
            if ad.repetitive_interval_hours:
                record.next_due_hours = current_hours + ad.repetitive_interval_hours if current_hours else None
            if ad.repetitive_interval_cycles:
                record.next_due_cycles = current_cycles + ad.repetitive_interval_cycles if current_cycles else None
            if ad.repetitive_interval_days:
                record.next_due_date = compliance_date + timedelta(days=ad.repetitive_interval_days)

        record.compliance_history.append({
            "date": compliance_date,
            "work_order": work_order,
            "method": method_id,
            "hours": current_hours,
            "cycles": current_cycles,
            "is_terminating": is_terminating,
        })

        logger.info(
            f"Recorded AD {ad_number} compliance for {tail_number} via WO {work_order}"
        )
        return True

    def get_open_ads(self, tail_number: str) -> List[Tuple[AirworthinessDirective, ADComplianceRecord]]:
        """
        Get all open (non-complied) ADs for an aircraft.

        Args:
            tail_number: Aircraft registration

        Returns:
            List of (AD, compliance record) tuples
        """
        open_ads = []
        records = self._ad_compliance.get(tail_number, {})

        for ad_number, record in records.items():
            if record.status == ADComplianceStatus.OPEN:
                ad = self._ads.get(ad_number)
                if ad:
                    open_ads.append((ad, record))

        return open_ads

    def get_due_ads(
        self,
        tail_number: str,
        current_hours: float,
        current_cycles: int,
    ) -> List[Tuple[AirworthinessDirective, ADComplianceRecord]]:
        """
        Get ADs that are due for compliance action.

        Includes both initial compliance due and repetitive compliance due.

        Args:
            tail_number: Aircraft registration
            current_hours: Current aircraft hours
            current_cycles: Current aircraft cycles

        Returns:
            List of (AD, compliance record) tuples for due items
        """
        due_ads = []
        records = self._ad_compliance.get(tail_number, {})
        now = datetime.now()

        for ad_number, record in records.items():
            ad = self._ads.get(ad_number)
            if not ad:
                continue

            # Skip terminated ADs
            if record.status == ADComplianceStatus.TERMINATED:
                continue

            # Check if initial compliance is due
            if record.status == ADComplianceStatus.OPEN:
                is_due = False
                if ad.initial_compliance_hours and current_hours >= ad.initial_compliance_hours:
                    is_due = True
                if ad.initial_compliance_cycles and current_cycles >= ad.initial_compliance_cycles:
                    is_due = True
                if ad.initial_compliance_date and now >= ad.initial_compliance_date:
                    is_due = True
                if is_due:
                    due_ads.append((ad, record))

            # Check if repetitive compliance is due
            elif record.status == ADComplianceStatus.COMPLIED:
                is_due = False
                if record.next_due_hours and current_hours >= record.next_due_hours:
                    is_due = True
                if record.next_due_cycles and current_cycles >= record.next_due_cycles:
                    is_due = True
                if record.next_due_date and now >= record.next_due_date:
                    is_due = True
                if is_due:
                    due_ads.append((ad, record))

        return due_ads

    def check_dispatch_compliance(
        self,
        tail_number: str,
        current_hours: float,
        current_cycles: int,
    ) -> tuple[bool, List[str]]:
        """
        Check if aircraft can dispatch based on AD compliance.

        Args:
            tail_number: Aircraft registration
            current_hours: Current aircraft hours
            current_cycles: Current aircraft cycles

        Returns:
            Tuple of (can_dispatch, list of blocking issues)
        """
        issues = []

        # Check for grounding ADs
        records = self._ad_compliance.get(tail_number, {})
        for ad_number, record in records.items():
            ad = self._ads.get(ad_number)
            if not ad:
                continue

            if ad.requires_grounding and record.status == ADComplianceStatus.OPEN:
                issues.append(f"AD {ad_number} requires grounding - {ad.title}")

            # Check if emergency AD is overdue
            if ad.is_emergency and record.status == ADComplianceStatus.OPEN:
                issues.append(f"Emergency AD {ad_number} non-compliant")

        # Check for overdue repetitive ADs
        due_ads = self.get_due_ads(tail_number, current_hours, current_cycles)
        for ad, record in due_ads:
            if ad.requires_grounding:
                issues.append(f"AD {ad.ad_number} overdue - aircraft must be grounded")

        can_dispatch = len(issues) == 0
        return can_dispatch, issues

    def get_fleet_compliance_status(self) -> Dict[str, Dict]:
        """
        Get compliance status summary for all aircraft.

        Returns:
            Dictionary of tail numbers to compliance status
        """
        status = {}
        for tail_number, records in self._ad_compliance.items():
            open_count = sum(1 for r in records.values() if r.status == ADComplianceStatus.OPEN)
            complied_count = sum(1 for r in records.values() if r.status == ADComplianceStatus.COMPLIED)
            terminated_count = sum(1 for r in records.values() if r.status == ADComplianceStatus.TERMINATED)

            status[tail_number] = {
                "total_ads": len(records),
                "open": open_count,
                "complied": complied_count,
                "terminated": terminated_count,
                "requires_attention": open_count > 0,
            }

        return status


# Example critical ADs for reference
CRITICAL_ADS = {
    # Boeing 737 MAX MCAS
    "2020-24-02": {
        "title": "Flight Control Computer Software Update",
        "aircraft": ["B38M", "B39M"],
        "authority": "FAA",
        "is_emergency": False,
        "requires_grounding": True,
    },
    # Boeing 787 Battery
    "2014-22-10": {
        "title": "Main and APU Battery Monitoring",
        "aircraft": ["B787", "B788", "B789", "B78X"],
        "authority": "FAA",
        "is_emergency": False,
    },
    # Boeing 777 PW4000 Fan Blade
    "2021-04-02": {
        "title": "PW4000-112 Fan Blade TAI",
        "aircraft": ["B772", "B77L"],
        "engine": ["PW4000-112"],
        "authority": "FAA",
        "is_emergency": True,
    },
    # Boeing 737 Pickle Fork
    "2019-20-07": {
        "title": "Pickle Fork Inspection",
        "aircraft": ["B737", "B738", "B739"],
        "authority": "FAA",
        "initial_cycles": 22600,
    },
}
