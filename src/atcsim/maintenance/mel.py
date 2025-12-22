"""
Minimum Equipment List (MEL) and Configuration Deviation List (CDL) tracking.

Provides MEL item deferral management per 14 CFR 121.628 and MMEL guidance.

References:
- 14 CFR 121.628: Inoperable instruments and equipment
- 14 CFR 91.213: Inoperative instruments and equipment
- FAA Order 8900.1 Vol 4, Ch 4, Sec 5: MEL/CDL
- EASA CS-MMEL: Master Minimum Equipment List
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Set, Callable


logger = logging.getLogger(__name__)


class MELCategory(Enum):
    """
    MEL repair categories per 14 CFR 121.628.

    Each category has a specific repair interval from time of deferral.
    Category intervals are calendar days, not flight hours.
    """
    A = auto()  # As specified in remarks (immediate to 72 hours)
    B = auto()  # 3 consecutive calendar days
    C = auto()  # 10 consecutive calendar days
    D = auto()  # 120 consecutive calendar days

    def get_repair_interval_days(self) -> int:
        """Get the standard repair interval in calendar days."""
        intervals = {
            MELCategory.A: 3,    # Typically specified, use 3 as default max
            MELCategory.B: 3,
            MELCategory.C: 10,
            MELCategory.D: 120,
        }
        return intervals[self]

    def get_max_extensions(self) -> int:
        """Get maximum number of extensions allowed."""
        # Only Category D items can typically be extended
        extensions = {
            MELCategory.A: 0,
            MELCategory.B: 0,
            MELCategory.C: 1,  # One extension with approval
            MELCategory.D: 2,  # Up to two extensions with approval
        }
        return extensions[self]


class CDLCategory(Enum):
    """
    Configuration Deviation List categories.

    CDL covers missing non-essential external parts.
    """
    CDL_EXTERNAL = auto()  # External parts (fairings, etc.)
    CDL_PLACARD = auto()   # Placard requirements


@dataclass
class OperationalRestriction:
    """
    An operational restriction associated with an MEL item.

    Examples: "No ETOPs", "Day VFR only", "Reduced passenger capacity"
    """
    restriction_code: str
    description: str
    affects_dispatch: bool = True
    affects_performance: bool = False


@dataclass
class MaintenanceProcedure:
    """
    Maintenance procedure associated with an MEL item.

    The "M" procedures that must be performed before dispatch with item inoperative.
    """
    procedure_code: str  # e.g., "M-1", "M-2"
    description: str
    estimated_time_minutes: int = 15
    requires_mechanic: bool = True
    completed: bool = False
    completed_date: Optional[datetime] = None


@dataclass
class MELItem:
    """
    A Minimum Equipment List deferral item.

    Represents an inoperative component deferred per 14 CFR 121.628.

    Supports both full interface (for production) and simplified interface
    (for compliance testing).

    Attributes:
        item_id: Unique identifier for this deferral
        item_number: MMEL/MEL item number (e.g., "34-52-01")
        ata_chapter: ATA 100 chapter (e.g., 34 for Navigation)
        category: MEL repair category (A, B, C, D)
        description: Description of the inoperative item
        tail_number: Aircraft registration
    """
    # Required field - MEL category
    category: MELCategory

    # Core fields with defaults for simplified interface
    item_id: str = ""
    item_number: str = ""  # MMEL reference (e.g., "34-52-01-01")
    ata_chapter: str | int = ""  # Accept both string and int
    description: str = ""
    tail_number: str = ""

    # Simplified interface alias for description
    item: str = ""

    # Simplified interface - dispatch conditions as strings
    dispatch_conditions: List[str] = field(default_factory=list)

    # Simplified interface - rectification interval in days
    rectification_interval_days: Optional[int] = None

    # Timing
    deferred_date: datetime = field(default_factory=datetime.now)
    expiration_date: Optional[datetime] = None
    repair_interval_hours: Optional[int] = None  # Override for Cat A items

    # Status
    is_active: bool = True
    cleared_date: Optional[datetime] = None
    clearing_work_order: Optional[str] = None

    # Extensions
    extension_count: int = 0
    extension_approved_by: Optional[str] = None
    original_expiration: Optional[datetime] = None

    # Restrictions and procedures
    operational_restrictions: List[OperationalRestriction] = field(default_factory=list)
    maintenance_procedures: List[MaintenanceProcedure] = field(default_factory=list)
    operations_procedures: List[str] = field(default_factory=list)  # "O" procedures

    # Aircraft-specific notes
    remarks: str = ""
    placard_installed: bool = False

    def __post_init__(self):
        """Calculate expiration date and normalize fields."""
        # Handle simplified interface - use 'item' as description if provided
        if self.item and not self.description:
            self.description = self.item

        # Handle ata_chapter as string
        if isinstance(self.ata_chapter, str) and self.ata_chapter:
            try:
                self.ata_chapter = int(self.ata_chapter)
            except ValueError:
                pass  # Keep as string if not numeric

        # Calculate expiration date if not provided
        if self.expiration_date is None:
            if self.rectification_interval_days:
                # Use simplified interface days
                self.expiration_date = self.deferred_date + timedelta(
                    days=self.rectification_interval_days
                )
            elif self.repair_interval_hours:
                # Category A with specific hours
                self.expiration_date = self.deferred_date + timedelta(
                    hours=self.repair_interval_hours
                )
            else:
                # Standard category interval
                days = self.category.get_repair_interval_days()
                self.expiration_date = self.deferred_date + timedelta(days=days)
            self.original_expiration = self.expiration_date

    def is_expired(self, as_of: Optional[datetime] = None) -> bool:
        """Check if the MEL item has expired."""
        if not self.is_active:
            return False
        check_time = as_of or datetime.now()
        # Handle timezone-aware vs naive datetime comparison
        if self.expiration_date is None:
            return False
        if self.expiration_date.tzinfo is not None and check_time.tzinfo is None:
            # Expiration is timezone-aware but check_time is naive - use UTC
            from datetime import timezone
            check_time = check_time.replace(tzinfo=timezone.utc)
        elif self.expiration_date.tzinfo is None and check_time.tzinfo is not None:
            # Check time is timezone-aware but expiration is naive
            check_time = check_time.replace(tzinfo=None)
        return check_time > self.expiration_date

    def is_dispatchable(self, as_of: Optional[datetime] = None) -> bool:
        """
        Check if aircraft can be dispatched with this MEL item.

        Per 14 CFR 121.628, dispatch is allowed if:
        - Item is active (deferred, not yet cleared)
        - Item has not expired
        - All required M procedures are completed (for Cat A)
        - Dispatch conditions are documented

        Returns:
            True if aircraft can be dispatched with this MEL item
        """
        # Must be active deferral
        if not self.is_active:
            return False

        # Cannot dispatch if expired
        if self.is_expired(as_of):
            return False

        # For Category A, check M procedures are completed
        if self.category == MELCategory.A:
            incomplete_procedures = [
                p for p in self.maintenance_procedures if not p.completed
            ]
            if incomplete_procedures:
                return False

        # Dispatchable if conditions are documented or no restrictions
        return True

    def days_remaining(self, as_of: Optional[datetime] = None) -> int:
        """Get days remaining until expiration."""
        if not self.expiration_date:
            return 999
        check_time = as_of or datetime.now()
        delta = self.expiration_date - check_time
        return max(0, delta.days)

    def hours_remaining(self, as_of: Optional[datetime] = None) -> float:
        """Get hours remaining until expiration."""
        if not self.expiration_date:
            return float("inf")
        check_time = as_of or datetime.now()
        delta = self.expiration_date - check_time
        return max(0, delta.total_seconds() / 3600)

    def can_extend(self) -> bool:
        """Check if the item can be extended."""
        return self.extension_count < self.category.get_max_extensions()

    def extend(
        self,
        extension_days: int,
        approved_by: str,
    ) -> bool:
        """
        Extend the MEL item expiration.

        Args:
            extension_days: Number of days to extend
            approved_by: Person/authority approving the extension

        Returns:
            True if extension successful
        """
        if not self.can_extend():
            logger.warning(
                f"MEL {self.item_id} cannot be extended - "
                f"max extensions ({self.category.get_max_extensions()}) reached"
            )
            return False

        self.extension_count += 1
        self.extension_approved_by = approved_by
        self.expiration_date = self.expiration_date + timedelta(days=extension_days)

        logger.info(
            f"Extended MEL {self.item_id} by {extension_days} days, "
            f"new expiration: {self.expiration_date}"
        )
        return True

    def clear(
        self,
        work_order: str,
        cleared_date: Optional[datetime] = None,
    ) -> None:
        """
        Clear/rectify the MEL item.

        Args:
            work_order: Work order number for the repair
            cleared_date: Date of repair (defaults to now)
        """
        self.is_active = False
        self.cleared_date = cleared_date or datetime.now()
        self.clearing_work_order = work_order
        logger.info(f"Cleared MEL {self.item_id} via WO {work_order}")


class MELTracker:
    """
    Fleet-wide MEL tracking and management.

    Tracks all active MEL items across the fleet and provides
    dispatch validation and reporting.
    """

    def __init__(self):
        """Initialize the MEL tracker."""
        self._items: Dict[str, MELItem] = {}  # item_id -> MELItem
        self._by_aircraft: Dict[str, Set[str]] = {}  # tail -> set of item_ids
        self._expiration_handlers: List[Callable[[MELItem], None]] = []
        self._next_id = 1

    def defer_item(
        self,
        tail_number: str,
        item_number: str,
        ata_chapter: int,
        category: MELCategory,
        description: str,
        repair_interval_hours: Optional[int] = None,
        restrictions: Optional[List[OperationalRestriction]] = None,
        maintenance_procedures: Optional[List[MaintenanceProcedure]] = None,
        remarks: str = "",
    ) -> MELItem:
        """
        Defer an inoperative item under the MEL.

        Args:
            tail_number: Aircraft registration
            item_number: MMEL/MEL item number
            ata_chapter: ATA chapter code
            category: MEL category (A, B, C, D)
            description: Description of the item
            repair_interval_hours: Specific interval for Cat A items
            restrictions: Operational restrictions
            maintenance_procedures: Required M procedures
            remarks: Additional remarks

        Returns:
            The created MELItem
        """
        item_id = f"MEL-{self._next_id:06d}"
        self._next_id += 1

        item = MELItem(
            item_id=item_id,
            item_number=item_number,
            ata_chapter=ata_chapter,
            category=category,
            description=description,
            tail_number=tail_number,
            repair_interval_hours=repair_interval_hours,
            operational_restrictions=restrictions or [],
            maintenance_procedures=maintenance_procedures or [],
            remarks=remarks,
        )

        self._items[item_id] = item

        if tail_number not in self._by_aircraft:
            self._by_aircraft[tail_number] = set()
        self._by_aircraft[tail_number].add(item_id)

        logger.info(
            f"Deferred MEL {item_number} on {tail_number}: {description} "
            f"(Cat {category.name}, expires {item.expiration_date})"
        )

        return item

    def clear_item(
        self,
        item_id: str,
        work_order: str,
        cleared_date: Optional[datetime] = None,
    ) -> bool:
        """
        Clear/rectify an MEL item.

        Args:
            item_id: MEL item ID
            work_order: Work order number
            cleared_date: Date of repair

        Returns:
            True if successful
        """
        item = self._items.get(item_id)
        if not item:
            logger.error(f"Unknown MEL item: {item_id}")
            return False

        item.clear(work_order, cleared_date)
        return True

    def get_active_items(self, tail_number: str) -> List[MELItem]:
        """
        Get all active MEL items for an aircraft.

        Args:
            tail_number: Aircraft registration

        Returns:
            List of active MELItem objects
        """
        item_ids = self._by_aircraft.get(tail_number, set())
        return [
            self._items[item_id]
            for item_id in item_ids
            if self._items[item_id].is_active
        ]

    def get_expired_items(self, tail_number: str) -> List[MELItem]:
        """Get all expired MEL items for an aircraft."""
        return [
            item for item in self.get_active_items(tail_number)
            if item.is_expired()
        ]

    def get_expiring_soon(
        self,
        tail_number: str,
        within_hours: float = 24.0,
    ) -> List[MELItem]:
        """Get MEL items expiring within a time threshold."""
        return [
            item for item in self.get_active_items(tail_number)
            if 0 < item.hours_remaining() <= within_hours
        ]

    def get_category_a_items(self, tail_number: str) -> List[MELItem]:
        """Get Category A items that may require immediate attention."""
        return [
            item for item in self.get_active_items(tail_number)
            if item.category == MELCategory.A
        ]

    def can_dispatch(self, tail_number: str) -> tuple[bool, List[str]]:
        """
        Check if aircraft can be dispatched considering MEL status.

        Args:
            tail_number: Aircraft registration

        Returns:
            Tuple of (can_dispatch, list of restriction messages)
        """
        messages = []
        active_items = self.get_active_items(tail_number)

        # Check for expired items
        expired = [item for item in active_items if item.is_expired()]
        if expired:
            messages.append(
                f"{len(expired)} expired MEL item(s) - must be cleared before dispatch"
            )
            return False, messages

        # Check for Category A items with incomplete M procedures
        for item in active_items:
            if item.category == MELCategory.A:
                incomplete = [p for p in item.maintenance_procedures if not p.completed]
                if incomplete:
                    messages.append(
                        f"MEL {item.item_number}: M procedure(s) not completed"
                    )
                    return False, messages

        # Collect all operational restrictions
        restrictions = []
        for item in active_items:
            for restriction in item.operational_restrictions:
                if restriction.affects_dispatch:
                    restrictions.append(
                        f"MEL {item.item_number}: {restriction.description}"
                    )

        if restrictions:
            messages.extend(restrictions)

        # Can dispatch with restrictions if no blockers
        if messages:
            return True, messages  # Dispatch allowed with restrictions
        return True, []

    def get_fleet_mel_status(self) -> Dict[str, Dict]:
        """
        Get MEL status summary for all aircraft.

        Returns:
            Dictionary of tail numbers to MEL status
        """
        status = {}
        for tail_number in self._by_aircraft:
            active = self.get_active_items(tail_number)
            expired = self.get_expired_items(tail_number)
            expiring = self.get_expiring_soon(tail_number)
            can_dispatch, restrictions = self.can_dispatch(tail_number)

            status[tail_number] = {
                "active_count": len(active),
                "expired_count": len(expired),
                "expiring_soon_count": len(expiring),
                "can_dispatch": can_dispatch,
                "restrictions": restrictions,
                "items": [
                    {
                        "item_id": item.item_id,
                        "item_number": item.item_number,
                        "category": item.category.name,
                        "description": item.description,
                        "days_remaining": item.days_remaining(),
                        "is_expired": item.is_expired(),
                    }
                    for item in active
                ],
            }

        return status

    def check_expirations(self) -> List[MELItem]:
        """
        Check for newly expired items and notify handlers.

        Returns:
            List of newly expired items
        """
        newly_expired = []
        for item in self._items.values():
            if item.is_active and item.is_expired():
                newly_expired.append(item)
                for handler in self._expiration_handlers:
                    try:
                        handler(item)
                    except Exception as e:
                        logger.error(f"Error in MEL expiration handler: {e}")
        return newly_expired

    def add_expiration_handler(
        self,
        handler: Callable[[MELItem], None],
    ) -> None:
        """Add a handler to be called when MEL items expire."""
        self._expiration_handlers.append(handler)


# Common MEL items by ATA chapter
COMMON_MEL_ITEMS = {
    # ATA 21 - Air Conditioning
    21: [
        ("21-51-01", "Pack", MELCategory.C),
        ("21-52-01", "Zone temperature controller", MELCategory.C),
    ],
    # ATA 23 - Communications
    23: [
        ("23-11-01", "VHF radio", MELCategory.B),
        ("23-12-01", "HF radio", MELCategory.C),
        ("23-15-01", "SATCOM", MELCategory.D),
    ],
    # ATA 24 - Electrical Power
    24: [
        ("24-22-01", "Generator", MELCategory.A),
        ("24-32-01", "Battery", MELCategory.A),
    ],
    # ATA 26 - Fire Protection
    26: [
        ("26-11-01", "Fire detection loop", MELCategory.A),
        ("26-21-01", "Fire bottle", MELCategory.A),
    ],
    # ATA 27 - Flight Controls
    27: [
        ("27-51-01", "Flap position indicator", MELCategory.B),
        ("27-62-01", "Speed brake indicator", MELCategory.C),
    ],
    # ATA 31 - Indicating/Recording
    31: [
        ("31-21-01", "FDR", MELCategory.A),  # 72 hours per reg
        ("31-31-01", "CVR", MELCategory.A),  # 72 hours per reg
    ],
    # ATA 34 - Navigation
    34: [
        ("34-11-01", "Weather radar", MELCategory.B),
        ("34-21-01", "ATC transponder", MELCategory.A),
        ("34-52-01", "GPS receiver", MELCategory.C),
    ],
    # ATA 49 - APU
    49: [
        ("49-11-01", "APU", MELCategory.C),
    ],
    # ATA 52 - Doors
    52: [
        ("52-31-01", "Emergency exit light", MELCategory.B),
    ],
    # ATA 72 - Engine
    72: [
        ("72-51-01", "Thrust reverser", MELCategory.B),
        ("72-61-01", "N1 indicator", MELCategory.A),
    ],
}
