"""
MRO (Maintenance, Repair, Overhaul) facility modeling.

Provides MRO facility capacity management, work package scheduling,
and aircraft induction planning.

References:
- 14 CFR Part 145: Repair Stations
- EASA Part-145: Approved Maintenance Organisations
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Set, Tuple
from heapq import heappush, heappop


logger = logging.getLogger(__name__)


class MROCapability(Enum):
    """MRO facility capability ratings."""
    # Airframe ratings
    AIRFRAME_NARROWBODY = auto()    # A320/B737 class
    AIRFRAME_WIDEBODY = auto()      # A330/B777/B787 class
    AIRFRAME_SUPER = auto()         # A380/B747 class

    # Check levels
    LINE_MAINTENANCE = auto()       # A-checks, transit checks
    BASE_MAINTENANCE = auto()       # C-checks, heavy maintenance
    HEAVY_MAINTENANCE = auto()      # D-checks, major structural

    # Component capabilities
    ENGINE_SHOP = auto()            # Engine overhaul
    LANDING_GEAR_SHOP = auto()      # Landing gear overhaul
    AVIONICS_SHOP = auto()          # Avionics repair
    COMPOSITE_REPAIR = auto()       # Composite structure repair
    NDT_CAPABILITY = auto()         # Non-destructive testing

    # OEM specific
    BOEING_AUTHORIZED = auto()
    AIRBUS_AUTHORIZED = auto()


class WorkPackageStatus(Enum):
    """Status of a maintenance work package."""
    PLANNED = auto()        # Work package created
    SCHEDULED = auto()      # Scheduled for specific dates
    INDUCTED = auto()       # Aircraft arrived at facility
    IN_PROGRESS = auto()    # Work has started
    INSPECTION = auto()     # Final inspection phase
    COMPLETED = auto()      # Work complete, awaiting release
    RELEASED = auto()       # Aircraft released to service
    CANCELLED = auto()      # Work package cancelled


@dataclass
class HangarSlot:
    """A hangar slot for maintenance work."""
    slot_id: str
    hangar_id: str
    capacity_class: str  # "NARROWBODY", "WIDEBODY", "SUPER"

    # Current assignment
    assigned_tail: Optional[str] = None
    assigned_work_package: Optional[str] = None
    occupied_from: Optional[datetime] = None
    occupied_until: Optional[datetime] = None

    def is_available(
        self,
        start: datetime,
        end: datetime,
    ) -> bool:
        """Check if slot is available for a period."""
        if not self.occupied_from or not self.occupied_until:
            return True
        # Check for overlap
        return end <= self.occupied_from or start >= self.occupied_until


@dataclass
class WorkPackage:
    """
    A maintenance work package for an aircraft.

    Represents a complete maintenance visit including all planned
    tasks, parts, and labor requirements.
    """
    work_package_id: str
    tail_number: str
    aircraft_type: str

    # Classification
    check_type: str  # "A-CHECK", "C-CHECK", "D-CHECK", "ENGINE", etc.
    priority: int = 3  # 1=highest, 5=lowest

    # Facility assignment
    facility_id: Optional[str] = None
    hangar_slot_id: Optional[str] = None

    # Timing
    created_date: datetime = field(default_factory=datetime.now)
    planned_start: Optional[datetime] = None
    planned_end: Optional[datetime] = None
    actual_start: Optional[datetime] = None
    actual_end: Optional[datetime] = None

    # Status
    status: WorkPackageStatus = WorkPackageStatus.PLANNED

    # Work content
    task_cards: List[str] = field(default_factory=list)
    engineering_orders: List[str] = field(default_factory=list)
    ad_compliance_items: List[str] = field(default_factory=list)
    sb_incorporations: List[str] = field(default_factory=list)

    # Resources
    estimated_labor_hours: float = 0.0
    actual_labor_hours: float = 0.0
    estimated_parts_cost: float = 0.0
    actual_parts_cost: float = 0.0

    # Duration
    estimated_duration_days: int = 0
    actual_duration_days: Optional[int] = None

    # Findings
    additional_findings: List[Dict] = field(default_factory=list)
    finding_labor_hours: float = 0.0
    finding_parts_cost: float = 0.0

    # Sign-off
    released_by: Optional[str] = None
    release_certificate: Optional[str] = None

    def calculate_duration(self) -> Optional[int]:
        """Calculate actual duration in days."""
        if self.actual_start and self.actual_end:
            delta = self.actual_end - self.actual_start
            return delta.days
        return None


@dataclass
class MROFacility:
    """
    An MRO (Maintenance, Repair, Overhaul) facility.

    Represents a maintenance facility with specific capabilities,
    hangar capacity, and workforce.
    """
    facility_id: str
    name: str
    location: str  # Airport code (e.g., "MIA", "TUL")
    operator: str  # Company name

    # Capabilities
    capabilities: Set[MROCapability] = field(default_factory=set)
    supported_aircraft_types: Set[str] = field(default_factory=set)

    # Capacity
    hangar_slots: List[HangarSlot] = field(default_factory=list)
    line_positions: int = 0  # Apron positions for line maintenance

    # Workforce
    total_mechanics: int = 0
    available_mechanics_per_shift: int = 0
    shifts_per_day: int = 2

    # Operating hours
    operating_24_7: bool = False
    working_days_per_week: int = 5

    # Contact
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None

    # Current load
    current_work_packages: List[str] = field(default_factory=list)

    def can_handle(
        self,
        aircraft_type: str,
        check_type: str,
    ) -> bool:
        """
        Check if facility can handle a specific aircraft and check type.

        Args:
            aircraft_type: ICAO aircraft type code
            check_type: Type of maintenance check

        Returns:
            True if facility can handle the work
        """
        # Check aircraft type support
        if aircraft_type not in self.supported_aircraft_types:
            # Check for wildcard support
            type_family = aircraft_type[:3]  # e.g., "B73" from "B738"
            if not any(t.startswith(type_family) for t in self.supported_aircraft_types):
                return False

        # Check capability for check type
        check_mapping = {
            "A-CHECK": MROCapability.LINE_MAINTENANCE,
            "C-CHECK": MROCapability.BASE_MAINTENANCE,
            "D-CHECK": MROCapability.HEAVY_MAINTENANCE,
        }
        required_cap = check_mapping.get(check_type.upper())
        if required_cap and required_cap not in self.capabilities:
            return False

        return True

    def get_available_slot(
        self,
        aircraft_type: str,
        start: datetime,
        end: datetime,
    ) -> Optional[HangarSlot]:
        """
        Find an available hangar slot for a period.

        Args:
            aircraft_type: ICAO aircraft type code
            start: Required start date
            end: Required end date

        Returns:
            Available HangarSlot or None
        """
        # Determine required capacity class
        widebody_types = {"B747", "B777", "B787", "B767", "A330", "A340", "A350"}
        super_types = {"A380", "B748"}

        type_family = aircraft_type[:4]
        if any(type_family.startswith(t[:3]) for t in super_types):
            required_class = "SUPER"
        elif any(type_family.startswith(t[:3]) for t in widebody_types):
            required_class = "WIDEBODY"
        else:
            required_class = "NARROWBODY"

        # Find available slot
        for slot in self.hangar_slots:
            if slot.capacity_class == required_class and slot.is_available(start, end):
                return slot

            # Widebody slot can handle narrowbody
            if required_class == "NARROWBODY" and slot.capacity_class == "WIDEBODY":
                if slot.is_available(start, end):
                    return slot

        return None


class MROScheduler:
    """
    MRO work scheduling and capacity management.

    Manages work package scheduling across multiple MRO facilities.
    """

    def __init__(self):
        """Initialize the MRO scheduler."""
        self._facilities: Dict[str, MROFacility] = {}
        self._work_packages: Dict[str, WorkPackage] = {}
        self._next_wp_id = 1

    def register_facility(self, facility: MROFacility) -> None:
        """
        Register an MRO facility.

        Args:
            facility: MROFacility to register
        """
        self._facilities[facility.facility_id] = facility
        logger.info(f"Registered MRO facility: {facility.name} ({facility.facility_id})")

    def get_facility(self, facility_id: str) -> Optional[MROFacility]:
        """Get a facility by ID."""
        return self._facilities.get(facility_id)

    def create_work_package(
        self,
        tail_number: str,
        aircraft_type: str,
        check_type: str,
        estimated_duration_days: int,
        estimated_labor_hours: float = 0.0,
        task_cards: Optional[List[str]] = None,
        ad_items: Optional[List[str]] = None,
        sb_items: Optional[List[str]] = None,
    ) -> WorkPackage:
        """
        Create a new work package.

        Args:
            tail_number: Aircraft registration
            aircraft_type: ICAO type code
            check_type: Type of check
            estimated_duration_days: Estimated duration
            estimated_labor_hours: Estimated labor
            task_cards: List of task card references
            ad_items: AD compliance items to include
            sb_items: SB incorporations to include

        Returns:
            The created WorkPackage
        """
        wp_id = f"WP-{self._next_wp_id:06d}"
        self._next_wp_id += 1

        wp = WorkPackage(
            work_package_id=wp_id,
            tail_number=tail_number,
            aircraft_type=aircraft_type,
            check_type=check_type,
            estimated_duration_days=estimated_duration_days,
            estimated_labor_hours=estimated_labor_hours,
            task_cards=task_cards or [],
            ad_compliance_items=ad_items or [],
            sb_incorporations=sb_items or [],
        )

        self._work_packages[wp_id] = wp
        logger.info(f"Created work package {wp_id} for {tail_number} ({check_type})")
        return wp

    def find_capable_facilities(
        self,
        aircraft_type: str,
        check_type: str,
    ) -> List[MROFacility]:
        """
        Find facilities capable of handling specific work.

        Args:
            aircraft_type: ICAO aircraft type code
            check_type: Type of maintenance check

        Returns:
            List of capable MROFacility objects
        """
        capable = []
        for facility in self._facilities.values():
            if facility.can_handle(aircraft_type, check_type):
                capable.append(facility)
        return capable

    def schedule_work_package(
        self,
        work_package_id: str,
        facility_id: str,
        start_date: datetime,
    ) -> bool:
        """
        Schedule a work package at a facility.

        Args:
            work_package_id: Work package ID
            facility_id: Facility ID
            start_date: Planned start date

        Returns:
            True if scheduling successful
        """
        wp = self._work_packages.get(work_package_id)
        if not wp:
            logger.error(f"Unknown work package: {work_package_id}")
            return False

        facility = self._facilities.get(facility_id)
        if not facility:
            logger.error(f"Unknown facility: {facility_id}")
            return False

        if not facility.can_handle(wp.aircraft_type, wp.check_type):
            logger.error(f"Facility {facility_id} cannot handle {wp.aircraft_type} {wp.check_type}")
            return False

        end_date = start_date + timedelta(days=wp.estimated_duration_days)

        # Find available slot
        slot = facility.get_available_slot(wp.aircraft_type, start_date, end_date)
        if not slot:
            logger.warning(f"No available slot at {facility_id} for {start_date} to {end_date}")
            return False

        # Assign slot
        slot.assigned_tail = wp.tail_number
        slot.assigned_work_package = work_package_id
        slot.occupied_from = start_date
        slot.occupied_until = end_date

        # Update work package
        wp.facility_id = facility_id
        wp.hangar_slot_id = slot.slot_id
        wp.planned_start = start_date
        wp.planned_end = end_date
        wp.status = WorkPackageStatus.SCHEDULED

        facility.current_work_packages.append(work_package_id)

        logger.info(
            f"Scheduled {work_package_id} at {facility.name} "
            f"from {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}"
        )
        return True

    def induct_aircraft(
        self,
        work_package_id: str,
        actual_start: Optional[datetime] = None,
    ) -> bool:
        """
        Record aircraft induction at MRO facility.

        Args:
            work_package_id: Work package ID
            actual_start: Actual induction time

        Returns:
            True if successful
        """
        wp = self._work_packages.get(work_package_id)
        if not wp:
            logger.error(f"Unknown work package: {work_package_id}")
            return False

        if wp.status != WorkPackageStatus.SCHEDULED:
            logger.warning(f"Work package {work_package_id} status is {wp.status.name}")

        wp.actual_start = actual_start or datetime.now()
        wp.status = WorkPackageStatus.INDUCTED

        logger.info(f"Aircraft {wp.tail_number} inducted for {work_package_id}")
        return True

    def start_work(self, work_package_id: str) -> bool:
        """Mark work as started."""
        wp = self._work_packages.get(work_package_id)
        if not wp:
            return False

        wp.status = WorkPackageStatus.IN_PROGRESS
        logger.info(f"Work started on {work_package_id}")
        return True

    def add_finding(
        self,
        work_package_id: str,
        finding_description: str,
        labor_hours: float = 0.0,
        parts_cost: float = 0.0,
        requires_approval: bool = False,
    ) -> bool:
        """
        Add an additional finding to a work package.

        Args:
            work_package_id: Work package ID
            finding_description: Description of the finding
            labor_hours: Additional labor required
            parts_cost: Additional parts cost
            requires_approval: Whether customer approval needed

        Returns:
            True if successful
        """
        wp = self._work_packages.get(work_package_id)
        if not wp:
            return False

        wp.additional_findings.append({
            "description": finding_description,
            "labor_hours": labor_hours,
            "parts_cost": parts_cost,
            "requires_approval": requires_approval,
            "approved": not requires_approval,
            "recorded_at": datetime.now(),
        })
        wp.finding_labor_hours += labor_hours
        wp.finding_parts_cost += parts_cost

        logger.info(f"Added finding to {work_package_id}: {finding_description}")
        return True

    def complete_work_package(
        self,
        work_package_id: str,
        actual_labor_hours: float,
        actual_parts_cost: float,
        released_by: str,
        release_certificate: str,
    ) -> bool:
        """
        Complete and release a work package.

        Args:
            work_package_id: Work package ID
            actual_labor_hours: Total labor hours used
            actual_parts_cost: Total parts cost
            released_by: Person releasing aircraft
            release_certificate: Certificate number

        Returns:
            True if successful
        """
        wp = self._work_packages.get(work_package_id)
        if not wp:
            return False

        wp.actual_end = datetime.now()
        wp.actual_labor_hours = actual_labor_hours
        wp.actual_parts_cost = actual_parts_cost
        wp.released_by = released_by
        wp.release_certificate = release_certificate
        wp.status = WorkPackageStatus.RELEASED
        wp.actual_duration_days = wp.calculate_duration()

        # Release hangar slot
        if wp.facility_id and wp.hangar_slot_id:
            facility = self._facilities.get(wp.facility_id)
            if facility:
                for slot in facility.hangar_slots:
                    if slot.slot_id == wp.hangar_slot_id:
                        slot.assigned_tail = None
                        slot.assigned_work_package = None
                        slot.occupied_from = None
                        slot.occupied_until = None
                        break
                if work_package_id in facility.current_work_packages:
                    facility.current_work_packages.remove(work_package_id)

        logger.info(
            f"Released {wp.tail_number} from {work_package_id} "
            f"(duration: {wp.actual_duration_days} days)"
        )
        return True

    def get_facility_schedule(
        self,
        facility_id: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[WorkPackage]:
        """
        Get scheduled work packages for a facility within a date range.

        Args:
            facility_id: Facility ID
            start_date: Start of period
            end_date: End of period

        Returns:
            List of WorkPackage objects
        """
        scheduled = []
        for wp in self._work_packages.values():
            if wp.facility_id != facility_id:
                continue
            if wp.status in (WorkPackageStatus.CANCELLED, WorkPackageStatus.RELEASED):
                continue
            if wp.planned_start and wp.planned_end:
                if wp.planned_end >= start_date and wp.planned_start <= end_date:
                    scheduled.append(wp)

        return sorted(scheduled, key=lambda x: x.planned_start or datetime.max)

    def get_facility_utilization(
        self,
        facility_id: str,
        period_days: int = 30,
    ) -> Dict[str, float]:
        """
        Calculate facility utilization metrics.

        Args:
            facility_id: Facility ID
            period_days: Period to analyze

        Returns:
            Dictionary of utilization metrics
        """
        facility = self._facilities.get(facility_id)
        if not facility:
            return {}

        start = datetime.now()
        end = start + timedelta(days=period_days)

        scheduled = self.get_facility_schedule(facility_id, start, end)

        total_slot_days = len(facility.hangar_slots) * period_days
        occupied_days = sum(
            min(wp.estimated_duration_days, period_days)
            for wp in scheduled
        )

        return {
            "hangar_utilization": occupied_days / total_slot_days if total_slot_days else 0,
            "scheduled_work_packages": len(scheduled),
            "total_hangar_slots": len(facility.hangar_slots),
            "period_days": period_days,
        }
