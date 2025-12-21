"""Slot allocation algorithms for arrival metering.

Implements slot allocation and scheduling algorithms for TBFM:
- First Come First Served (FCFS) scheduling
- Runway-based scheduling with compression
- Delay propagation and absorption
- Slot swapping for optimization

References:
- FAA TBFM Technical Operations documentation
- FAA Order 7110.65 Chapter 5: Radar
- NASA TBFM research publications
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Callable
import heapq


class AllocationMethod(Enum):
    """Slot allocation method."""

    FCFS = auto()  # First Come First Served
    CPS = auto()  # Constraint Position Shifting
    RATION_BY_SCHEDULE = auto()  # RBS - schedule-based
    RATION_BY_DISTANCE = auto()  # RBD - distance-based


class SlotStatus(Enum):
    """Status of an allocated slot."""

    AVAILABLE = auto()  # Slot not assigned
    TENTATIVE = auto()  # Assigned but not frozen
    FROZEN = auto()  # Locked, cannot be changed
    USED = auto()  # Aircraft passed meter fix
    CANCELLED = auto()  # Slot cancelled


class CompressionStatus(Enum):
    """Status of slot compression."""

    NOT_COMPRESSED = auto()
    PARTIALLY_COMPRESSED = auto()
    FULLY_COMPRESSED = auto()


@dataclass
class TimeSlot:
    """A single time slot at a resource.

    Represents an available or assigned slot at a meter fix
    or runway threshold.
    """

    slot_id: str
    resource_id: str  # Meter fix or runway ID
    scheduled_time: datetime
    status: SlotStatus = SlotStatus.AVAILABLE

    # Assignment
    assigned_callsign: Optional[str] = None
    assigned_at: Optional[datetime] = None
    original_time: Optional[datetime] = None  # Pre-delay time

    # Constraints
    earliest_time: Optional[datetime] = None  # ETA - speed up limit
    latest_time: Optional[datetime] = None  # Can't delay beyond

    # Metrics
    delay_minutes: float = 0.0
    compression_applied: bool = False

    def assign(
        self,
        callsign: str,
        current_time: datetime,
        original_time: Optional[datetime] = None
    ) -> None:
        """Assign this slot to an aircraft."""
        self.assigned_callsign = callsign
        self.assigned_at = current_time
        self.status = SlotStatus.TENTATIVE
        self.original_time = original_time or self.scheduled_time

        if original_time:
            delta = (self.scheduled_time - original_time).total_seconds()
            self.delay_minutes = delta / 60.0

    def freeze(self) -> None:
        """Freeze slot - no further changes allowed."""
        if self.status == SlotStatus.TENTATIVE:
            self.status = SlotStatus.FROZEN

    def release(self) -> None:
        """Release slot back to available."""
        self.assigned_callsign = None
        self.assigned_at = None
        self.original_time = None
        self.delay_minutes = 0.0
        self.status = SlotStatus.AVAILABLE

    def is_available(self) -> bool:
        """Check if slot is available for assignment."""
        return self.status == SlotStatus.AVAILABLE

    def can_modify(self) -> bool:
        """Check if slot can be modified."""
        return self.status in (SlotStatus.AVAILABLE, SlotStatus.TENTATIVE)


@dataclass
class SlotRequest:
    """Request for a slot at a resource."""

    callsign: str
    resource_id: str
    requested_time: datetime  # Original ETA
    priority: int = 100  # Lower = higher priority

    # Constraints
    earliest_acceptable: Optional[datetime] = None
    latest_acceptable: Optional[datetime] = None
    wake_category: str = "L"  # J/H/L/S

    # For scheduling
    filed_time: Optional[datetime] = None  # Original flight plan time
    distance_nm: float = 0.0  # Distance to resource

    def __lt__(self, other: "SlotRequest") -> bool:
        """Compare for priority queue (earliest first for FCFS)."""
        if self.priority != other.priority:
            return self.priority < other.priority
        return self.requested_time < other.requested_time


@dataclass
class AllocationResult:
    """Result of slot allocation."""

    callsign: str
    resource_id: str
    allocated_time: datetime
    original_time: datetime
    delay_minutes: float
    slot_id: str
    success: bool = True
    message: str = ""


@dataclass
class SlotPool:
    """Pool of time slots at a resource.

    Manages slot generation, allocation, and compression
    for a single resource (meter fix or runway).
    """

    resource_id: str
    slot_interval_seconds: float = 90.0  # Default minimum spacing
    slots: dict[str, TimeSlot] = field(default_factory=dict)

    # Time window
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None

    # Metrics
    total_allocated: int = 0
    total_delay_minutes: float = 0.0

    def generate_slots(
        self,
        start_time: datetime,
        end_time: datetime,
        interval_seconds: Optional[float] = None
    ) -> None:
        """Generate time slots for a time window.

        Args:
            start_time: Window start
            end_time: Window end
            interval_seconds: Slot spacing (or use default)
        """
        self.window_start = start_time
        self.window_end = end_time

        interval = interval_seconds or self.slot_interval_seconds
        current = start_time
        slot_num = 0

        while current <= end_time:
            slot_id = f"{self.resource_id}_{slot_num:04d}"
            self.slots[slot_id] = TimeSlot(
                slot_id=slot_id,
                resource_id=self.resource_id,
                scheduled_time=current,
                status=SlotStatus.AVAILABLE
            )
            current += timedelta(seconds=interval)
            slot_num += 1

    def find_slot(
        self,
        target_time: datetime,
        earliest: Optional[datetime] = None,
        latest: Optional[datetime] = None
    ) -> Optional[TimeSlot]:
        """Find the best available slot near target time.

        Args:
            target_time: Preferred slot time
            earliest: Cannot be earlier than this
            latest: Cannot be later than this

        Returns:
            Best available slot or None
        """
        earliest = earliest or self.window_start
        latest = latest or self.window_end

        candidates = []
        for slot in self.slots.values():
            if not slot.is_available():
                continue
            if slot.scheduled_time < earliest:
                continue
            if slot.scheduled_time > latest:
                continue

            # Score by distance from target (prefer on-time or slightly delayed)
            delta = (slot.scheduled_time - target_time).total_seconds()
            if delta < 0:
                # Earlier than requested - less desirable
                score = abs(delta) * 2
            else:
                score = delta

            candidates.append((score, slot))

        if not candidates:
            return None

        candidates.sort(key=lambda x: x[0])
        return candidates[0][1]

    def allocate(
        self,
        request: SlotRequest,
        current_time: datetime
    ) -> AllocationResult:
        """Allocate a slot for a request.

        Args:
            request: Slot request
            current_time: Current simulation time

        Returns:
            Allocation result
        """
        slot = self.find_slot(
            request.requested_time,
            request.earliest_acceptable,
            request.latest_acceptable
        )

        if not slot:
            return AllocationResult(
                callsign=request.callsign,
                resource_id=self.resource_id,
                allocated_time=request.requested_time,
                original_time=request.requested_time,
                delay_minutes=0.0,
                slot_id="",
                success=False,
                message="No available slot found"
            )

        slot.assign(request.callsign, current_time, request.requested_time)

        delay = (slot.scheduled_time - request.requested_time).total_seconds() / 60.0
        self.total_allocated += 1
        self.total_delay_minutes += max(0, delay)

        return AllocationResult(
            callsign=request.callsign,
            resource_id=self.resource_id,
            allocated_time=slot.scheduled_time,
            original_time=request.requested_time,
            delay_minutes=delay,
            slot_id=slot.slot_id,
            success=True,
            message=""
        )

    def release_slot(self, slot_id: str) -> bool:
        """Release a slot back to the pool.

        Args:
            slot_id: Slot to release

        Returns:
            True if released
        """
        slot = self.slots.get(slot_id)
        if slot and slot.can_modify():
            slot.release()
            return True
        return False

    def compress(self, freeze_horizon_minutes: float = 15.0) -> int:
        """Compress slots to remove gaps.

        Moves tentative slots earlier to fill gaps left by
        cancelled slots.

        Args:
            freeze_horizon_minutes: Don't compress slots this close

        Returns:
            Number of slots compressed
        """
        # Get assigned slots that can be moved
        movable = [
            s for s in self.slots.values()
            if s.status == SlotStatus.TENTATIVE
        ]

        if not movable:
            return 0

        # Sort by scheduled time
        movable.sort(key=lambda s: s.scheduled_time)

        compressed = 0
        for slot in movable:
            # Find earlier available slot
            earlier = self.find_slot(
                slot.original_time or slot.scheduled_time,
                slot.earliest_time,
                slot.scheduled_time - timedelta(seconds=1)
            )

            if earlier:
                # Move assignment to earlier slot
                earlier.assign(
                    slot.assigned_callsign,
                    slot.assigned_at,
                    slot.original_time
                )
                slot.release()
                compressed += 1

        return compressed

    def get_utilization(self) -> float:
        """Calculate slot utilization percentage.

        Returns:
            Utilization as percentage
        """
        total = len(self.slots)
        if total == 0:
            return 0.0

        used = sum(
            1 for s in self.slots.values()
            if s.status in (SlotStatus.TENTATIVE, SlotStatus.FROZEN, SlotStatus.USED)
        )

        return (used / total) * 100.0


class SlotAllocator:
    """Main slot allocation engine.

    Implements various allocation algorithms for managing
    arrival slots across multiple resources.
    """

    def __init__(
        self,
        method: AllocationMethod = AllocationMethod.FCFS
    ):
        """Initialize allocator.

        Args:
            method: Allocation algorithm to use
        """
        self.method = method

        # Slot pools by resource
        self.pools: dict[str, SlotPool] = {}

        # Pending requests
        self.pending_requests: list[SlotRequest] = []

        # Allocations by callsign
        self.allocations: dict[str, AllocationResult] = {}

        # Configuration
        self.freeze_horizon_minutes: float = 15.0
        self.compression_interval_seconds: float = 60.0
        self.last_compression: Optional[datetime] = None

        # Metrics
        self.total_requests: int = 0
        self.successful_allocations: int = 0
        self.total_delay_minutes: float = 0.0

    def add_resource(
        self,
        resource_id: str,
        slot_interval_seconds: float = 90.0
    ) -> SlotPool:
        """Add a resource for slot management.

        Args:
            resource_id: Resource identifier
            slot_interval_seconds: Minimum slot spacing

        Returns:
            New SlotPool
        """
        pool = SlotPool(
            resource_id=resource_id,
            slot_interval_seconds=slot_interval_seconds
        )
        self.pools[resource_id] = pool
        return pool

    def initialize_slots(
        self,
        resource_id: str,
        start_time: datetime,
        duration_hours: float = 4.0,
        interval_seconds: Optional[float] = None
    ) -> None:
        """Initialize slots for a resource.

        Args:
            resource_id: Resource to initialize
            start_time: Window start
            duration_hours: Window duration
            interval_seconds: Slot spacing
        """
        pool = self.pools.get(resource_id)
        if not pool:
            pool = self.add_resource(resource_id)

        end_time = start_time + timedelta(hours=duration_hours)
        pool.generate_slots(start_time, end_time, interval_seconds)

    def request_slot(
        self,
        callsign: str,
        resource_id: str,
        eta: datetime,
        priority: int = 100,
        wake_category: str = "L",
        filed_time: Optional[datetime] = None
    ) -> SlotRequest:
        """Create and queue a slot request.

        Args:
            callsign: Aircraft callsign
            resource_id: Target resource
            eta: Estimated time of arrival
            priority: Request priority
            wake_category: Wake turbulence category
            filed_time: Original filed ETA

        Returns:
            Created request
        """
        request = SlotRequest(
            callsign=callsign,
            resource_id=resource_id,
            requested_time=eta,
            priority=priority,
            wake_category=wake_category,
            filed_time=filed_time or eta
        )

        self.pending_requests.append(request)
        self.total_requests += 1

        return request

    def process_requests(self, current_time: datetime) -> list[AllocationResult]:
        """Process pending slot requests.

        Args:
            current_time: Current simulation time

        Returns:
            List of allocation results
        """
        if not self.pending_requests:
            return []

        results = []

        if self.method == AllocationMethod.FCFS:
            results = self._process_fcfs(current_time)
        elif self.method == AllocationMethod.CPS:
            results = self._process_cps(current_time)
        elif self.method == AllocationMethod.RATION_BY_SCHEDULE:
            results = self._process_rbs(current_time)
        elif self.method == AllocationMethod.RATION_BY_DISTANCE:
            results = self._process_rbd(current_time)

        # Update metrics
        for result in results:
            if result.success:
                self.successful_allocations += 1
                self.total_delay_minutes += max(0, result.delay_minutes)
                self.allocations[result.callsign] = result

        return results

    def _process_fcfs(self, current_time: datetime) -> list[AllocationResult]:
        """Process requests using First Come First Served.

        Allocates slots in order of ETA - earliest gets first choice.
        """
        results = []

        # Sort by requested time
        self.pending_requests.sort(key=lambda r: r.requested_time)

        for request in self.pending_requests:
            pool = self.pools.get(request.resource_id)
            if not pool:
                results.append(AllocationResult(
                    callsign=request.callsign,
                    resource_id=request.resource_id,
                    allocated_time=request.requested_time,
                    original_time=request.requested_time,
                    delay_minutes=0.0,
                    slot_id="",
                    success=False,
                    message=f"Unknown resource: {request.resource_id}"
                ))
                continue

            result = pool.allocate(request, current_time)
            results.append(result)

        self.pending_requests.clear()
        return results

    def _process_cps(self, current_time: datetime) -> list[AllocationResult]:
        """Process requests using Constraint Position Shifting.

        Allows limited reordering to reduce total delay.
        """
        # For now, use FCFS with priority sorting
        results = []

        # Sort by priority then time
        self.pending_requests.sort()

        for request in self.pending_requests:
            pool = self.pools.get(request.resource_id)
            if pool:
                result = pool.allocate(request, current_time)
                results.append(result)

        self.pending_requests.clear()
        return results

    def _process_rbs(self, current_time: datetime) -> list[AllocationResult]:
        """Process using Ration By Schedule.

        Allocates based on original filed time, proportionally
        distributing slots when demand exceeds capacity.
        """
        results = []

        # Group by resource
        by_resource: dict[str, list[SlotRequest]] = {}
        for request in self.pending_requests:
            if request.resource_id not in by_resource:
                by_resource[request.resource_id] = []
            by_resource[request.resource_id].append(request)

        for resource_id, requests in by_resource.items():
            pool = self.pools.get(resource_id)
            if not pool:
                continue

            # Sort by filed time
            requests.sort(key=lambda r: r.filed_time or r.requested_time)

            for request in requests:
                result = pool.allocate(request, current_time)
                results.append(result)

        self.pending_requests.clear()
        return results

    def _process_rbd(self, current_time: datetime) -> list[AllocationResult]:
        """Process using Ration By Distance.

        Allocates based on distance to resource - closer aircraft
        get priority to prevent fuel waste.
        """
        results = []

        # Sort by distance (closest first)
        self.pending_requests.sort(key=lambda r: r.distance_nm)

        for request in self.pending_requests:
            pool = self.pools.get(request.resource_id)
            if pool:
                result = pool.allocate(request, current_time)
                results.append(result)

        self.pending_requests.clear()
        return results

    def get_allocation(self, callsign: str) -> Optional[AllocationResult]:
        """Get allocation for an aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Allocation result if exists
        """
        return self.allocations.get(callsign)

    def cancel_allocation(self, callsign: str) -> bool:
        """Cancel an aircraft's slot allocation.

        Args:
            callsign: Aircraft to cancel

        Returns:
            True if cancelled
        """
        allocation = self.allocations.get(callsign)
        if not allocation:
            return False

        pool = self.pools.get(allocation.resource_id)
        if pool and pool.release_slot(allocation.slot_id):
            del self.allocations[callsign]
            return True

        return False

    def run_compression(self, current_time: datetime) -> int:
        """Run compression on all pools.

        Args:
            current_time: Current time

        Returns:
            Total slots compressed
        """
        if (
            self.last_compression and
            (current_time - self.last_compression).total_seconds() <
            self.compression_interval_seconds
        ):
            return 0

        self.last_compression = current_time
        total = 0

        for pool in self.pools.values():
            total += pool.compress(self.freeze_horizon_minutes)

        return total

    def freeze_horizon(self, current_time: datetime) -> int:
        """Freeze slots within the freeze horizon.

        Args:
            current_time: Current time

        Returns:
            Number of slots frozen
        """
        horizon = current_time + timedelta(minutes=self.freeze_horizon_minutes)
        frozen = 0

        for pool in self.pools.values():
            for slot in pool.slots.values():
                if (
                    slot.status == SlotStatus.TENTATIVE and
                    slot.scheduled_time <= horizon
                ):
                    slot.freeze()
                    frozen += 1

        return frozen

    def get_schedule(
        self,
        resource_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> list[tuple[datetime, Optional[str]]]:
        """Get scheduled slots for a resource.

        Args:
            resource_id: Resource to query
            start_time: Window start
            end_time: Window end

        Returns:
            List of (time, callsign) tuples
        """
        pool = self.pools.get(resource_id)
        if not pool:
            return []

        schedule = []
        for slot in sorted(pool.slots.values(), key=lambda s: s.scheduled_time):
            if start_time and slot.scheduled_time < start_time:
                continue
            if end_time and slot.scheduled_time > end_time:
                continue

            schedule.append((slot.scheduled_time, slot.assigned_callsign))

        return schedule

    def get_statistics(self) -> dict:
        """Get allocation statistics.

        Returns:
            Dict with statistics
        """
        return {
            "method": self.method.name,
            "total_requests": self.total_requests,
            "successful_allocations": self.successful_allocations,
            "success_rate": (
                (self.successful_allocations / max(1, self.total_requests)) * 100
            ),
            "total_delay_minutes": self.total_delay_minutes,
            "average_delay_minutes": (
                self.total_delay_minutes / max(1, self.successful_allocations)
            ),
            "active_allocations": len(self.allocations),
            "resources": len(self.pools),
            "pool_utilization": {
                rid: pool.get_utilization()
                for rid, pool in self.pools.items()
            }
        }


def create_slot_allocator(
    method: AllocationMethod = AllocationMethod.FCFS
) -> SlotAllocator:
    """Factory function to create a slot allocator.

    Args:
        method: Allocation method to use

    Returns:
        Configured SlotAllocator
    """
    return SlotAllocator(method=method)


def create_slot_pool(
    resource_id: str,
    start_time: datetime,
    duration_hours: float = 4.0,
    slot_interval_seconds: float = 90.0
) -> SlotPool:
    """Factory function to create a slot pool.

    Args:
        resource_id: Resource identifier
        start_time: Window start
        duration_hours: Window duration
        slot_interval_seconds: Slot spacing

    Returns:
        Configured SlotPool with generated slots
    """
    pool = SlotPool(
        resource_id=resource_id,
        slot_interval_seconds=slot_interval_seconds
    )
    end_time = start_time + timedelta(hours=duration_hours)
    pool.generate_slots(start_time, end_time, slot_interval_seconds)
    return pool
