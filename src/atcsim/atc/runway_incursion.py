"""Runway Incursion Monitoring and Conflict Alert System (RIMCAS).

Implements runway incursion detection per:
- FAA Order 7110.65 Chapter 3-1: General
- FAA Order 7210.3 Chapter 14: Airport Operations
- AC 120-57A: Surface Movement Guidance and Control System

Runway Incursion: Any occurrence at an aerodrome involving the incorrect
presence of an aircraft, vehicle, or person on the protected area of a
surface designated for the landing and takeoff of aircraft.

ICAO Categories:
- A: Separation was not maintained and collision avoidance was required
- B: Separation was not maintained, but collision avoidance was not required
- C: Separation was maintained, but adequate separation was in doubt
- D: Meets definition but with no immediate safety consequences

References:
- FAA Order 7110.65 3-7-2: Runway Crossing
- FAA Order 7110.65 3-9: Runway Separation
- FAA Order 7110.65 3-10-3: Anticipating Separation
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Optional, Callable
from uuid import uuid4
import logging
import math

logger = logging.getLogger(__name__)


class IncursionCategory(Enum):
    """ICAO runway incursion severity categories."""

    A = auto()  # Separation lost, collision avoidance required
    B = auto()  # Separation lost, collision avoidance not required
    C = auto()  # Separation maintained but in doubt
    D = auto()  # Incursion with no safety consequences


class IncursionType(Enum):
    """Type of runway incursion."""

    VEHICLE = auto()  # Vehicle entered runway
    AIRCRAFT = auto()  # Aircraft entered runway without clearance
    PEDESTRIAN = auto()  # Person on runway
    CROSSING = auto()  # Unauthorized runway crossing
    LUAW_VIOLATION = auto()  # LUAW exceeded time limit
    DEPARTURE_CONFLICT = auto()  # Conflict with departing aircraft
    ARRIVAL_CONFLICT = auto()  # Conflict with arriving aircraft


class AlertLevel(Enum):
    """RIMCAS alert levels."""

    NONE = auto()
    CAUTION = auto()  # Potential conflict, monitor
    WARNING = auto()  # Conflict predicted, action needed
    ALERT = auto()  # Immediate action required


class EntityType(Enum):
    """Type of entity on the surface."""

    AIRCRAFT = auto()
    VEHICLE = auto()
    PEDESTRIAN = auto()
    UNKNOWN = auto()


class RunwayStatus(Enum):
    """Runway operational status."""

    CLEAR = auto()  # Runway is clear
    OCCUPIED = auto()  # Aircraft/vehicle on runway
    CROSSING = auto()  # Active runway crossing
    DEPARTURE_ROLL = auto()  # Departure in progress
    LANDING_ROLL = auto()  # Arrival landing/rollout
    LUAW = auto()  # Line Up and Wait in progress
    CLOSED = auto()  # Runway closed


@dataclass
class RunwayZone:
    """Defines a runway and its protected areas.

    Per FAA Order 7110.65 3-1-5, the runway environment includes
    the runway surface and associated safety areas.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    runway_id: str = ""
    airport: str = ""

    # Physical dimensions
    length_ft: float = 0.0
    width_ft: float = 0.0

    # Position (threshold coordinates)
    threshold_lat: float = 0.0
    threshold_lon: float = 0.0
    heading_deg: float = 0.0  # Runway heading

    # Protected areas
    runway_safety_area_ft: float = 500.0  # RSA width extension
    object_free_area_ft: float = 800.0  # OFA extension
    protected_zone_ft: float = 200.0  # Zone before threshold

    # Hold-short positions (node IDs)
    hold_short_points: list[str] = field(default_factory=list)

    # Hotspots on or near this runway
    hotspot_ids: list[str] = field(default_factory=list)

    def contains_point(
        self,
        lat: float,
        lon: float,
        include_protected: bool = True
    ) -> bool:
        """Check if a point is on/near the runway.

        Simplified check - real implementation would use proper
        coordinate transformation.
        """
        # Convert to feet from threshold
        # This is a simplified approximation
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(self.threshold_lat))

        delta_lat = (lat - self.threshold_lat) * nm_per_deg_lat * 6076.12
        delta_lon = (lon - self.threshold_lon) * nm_per_deg_lon * 6076.12

        # Rotate to runway coordinate system
        heading_rad = math.radians(self.heading_deg)
        along = delta_lon * math.sin(heading_rad) + delta_lat * math.cos(heading_rad)
        across = delta_lon * math.cos(heading_rad) - delta_lat * math.sin(heading_rad)

        # Check bounds
        length_check = self.length_ft
        width_check = self.width_ft / 2

        if include_protected:
            length_check += self.protected_zone_ft
            width_check += self.runway_safety_area_ft

        return (
            -self.protected_zone_ft <= along <= length_check and
            abs(across) <= width_check
        )


@dataclass
class SurfaceTarget:
    """A target tracked on the airport surface.

    Represents an aircraft, vehicle, or other entity
    tracked by ASDE-X or similar system.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    callsign: str = ""
    entity_type: EntityType = EntityType.AIRCRAFT

    # Position
    latitude: float = 0.0
    longitude: float = 0.0
    altitude_ft: float = 0.0  # AGL

    # Movement
    ground_speed_kt: float = 0.0
    heading_deg: float = 0.0

    # Track data
    last_update: Optional[datetime] = None
    track_quality: float = 1.0  # 0-1, reliability

    # Status
    on_runway: bool = False
    current_runway: Optional[str] = None
    has_clearance: bool = False
    cleared_runway: Optional[str] = None

    # Aircraft-specific
    is_departing: bool = False
    is_arriving: bool = False
    is_luaw: bool = False  # Line Up and Wait
    luaw_time: Optional[datetime] = None


@dataclass
class IncursionEvent:
    """A detected runway incursion event."""

    id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = field(default_factory=datetime.now)
    airport: str = ""
    runway: str = ""

    # Classification
    category: IncursionCategory = IncursionCategory.D
    incursion_type: IncursionType = IncursionType.AIRCRAFT

    # Involved entities
    primary_target: Optional[str] = None  # Callsign/ID of incurring entity
    secondary_target: Optional[str] = None  # Other involved entity

    # Position at detection
    latitude: float = 0.0
    longitude: float = 0.0

    # Separation data
    separation_ft: float = 0.0
    closure_rate_kt: float = 0.0
    time_to_conflict_sec: float = 0.0

    # Alert issued
    alert_level: AlertLevel = AlertLevel.NONE
    alert_time: Optional[datetime] = None

    # Resolution
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    resolution_action: str = ""

    # Notes
    notes: str = ""


@dataclass
class RIMCASAlert:
    """A RIMCAS alert generated by the system."""

    id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = field(default_factory=datetime.now)
    level: AlertLevel = AlertLevel.CAUTION

    # Context
    airport: str = ""
    runway: str = ""
    message: str = ""

    # Targets involved
    targets: list[str] = field(default_factory=list)

    # Predictions
    predicted_conflict_time: Optional[datetime] = None
    minimum_separation_ft: float = 0.0

    # Status
    acknowledged: bool = False
    acknowledged_at: Optional[datetime] = None
    acknowledged_by: str = ""


class RunwayIncursionMonitor:
    """Runway Incursion Monitoring and Conflict Alert System.

    Monitors the airport surface for runway incursions and
    generates alerts per FAA Order 7110.65 and ICAO standards.

    Per 7110.65 3-1-6, controllers must:
    - Maintain awareness of runway status
    - Issue traffic advisories and safety alerts
    - Take immediate action when incursion detected
    """

    # LUAW time limit (FAA 7110.65 3-9-4)
    LUAW_MAX_SECONDS: float = 90.0

    # Alert thresholds
    CAUTION_TIME_SEC: float = 60.0  # Time to conflict for caution
    WARNING_TIME_SEC: float = 30.0  # Time to conflict for warning
    ALERT_TIME_SEC: float = 15.0  # Time to conflict for alert

    # Separation requirements (feet)
    MIN_SEPARATION_DEPARTING: float = 6000.0
    MIN_SEPARATION_LANDING: float = 3000.0

    def __init__(self, airport: str):
        """Initialize the runway incursion monitor.

        Args:
            airport: ICAO airport code
        """
        self.airport = airport

        # Runway definitions
        self.runways: dict[str, RunwayZone] = {}

        # Active targets
        self.targets: dict[str, SurfaceTarget] = {}

        # Runway status
        self.runway_status: dict[str, RunwayStatus] = {}
        self.runway_occupants: dict[str, list[str]] = {}  # runway -> [callsigns]

        # Events and alerts
        self.active_alerts: dict[str, RIMCASAlert] = {}
        self.incursion_events: list[IncursionEvent] = []

        # Statistics
        self.total_incursions: int = 0
        self.category_counts: dict[str, int] = {
            "A": 0, "B": 0, "C": 0, "D": 0
        }

        # Callbacks
        self._on_alert: list[Callable[[RIMCASAlert], None]] = []
        self._on_incursion: list[Callable[[IncursionEvent], None]] = []

    def add_runway(self, runway: RunwayZone) -> None:
        """Add a runway to monitor.

        Args:
            runway: Runway zone definition
        """
        self.runways[runway.runway_id] = runway
        self.runway_status[runway.runway_id] = RunwayStatus.CLEAR
        self.runway_occupants[runway.runway_id] = []

    def on_alert(self, callback: Callable[[RIMCASAlert], None]) -> None:
        """Register callback for alerts."""
        self._on_alert.append(callback)

    def on_incursion(self, callback: Callable[[IncursionEvent], None]) -> None:
        """Register callback for incursion events."""
        self._on_incursion.append(callback)

    def update_target(self, target: SurfaceTarget) -> None:
        """Update a surface target's position.

        Args:
            target: Updated target data
        """
        target.last_update = datetime.now()
        self.targets[target.callsign] = target

        # Check runway occupancy
        self._check_runway_occupancy(target)

    def remove_target(self, callsign: str) -> None:
        """Remove a target from tracking.

        Args:
            callsign: Target callsign
        """
        if callsign in self.targets:
            # Clear from any runway occupancy
            for rwy_id, occupants in self.runway_occupants.items():
                if callsign in occupants:
                    occupants.remove(callsign)
                    self._update_runway_status(rwy_id)
            del self.targets[callsign]

    def grant_runway_clearance(
        self,
        callsign: str,
        runway: str,
        clearance_type: str = "takeoff"
    ) -> bool:
        """Grant runway clearance to a target.

        Args:
            callsign: Target callsign
            runway: Runway ID
            clearance_type: Type of clearance (takeoff, land, cross, luaw)

        Returns:
            True if clearance granted
        """
        target = self.targets.get(callsign)
        if not target:
            return False

        target.has_clearance = True
        target.cleared_runway = runway

        if clearance_type == "luaw":
            target.is_luaw = True
            target.luaw_time = datetime.now()
        elif clearance_type == "takeoff":
            target.is_departing = True
            target.is_luaw = False
        elif clearance_type == "land":
            target.is_arriving = True

        logger.info(
            f"RIMCAS: {callsign} cleared for {clearance_type} runway {runway}"
        )
        return True

    def revoke_runway_clearance(self, callsign: str) -> None:
        """Revoke runway clearance from a target.

        Args:
            callsign: Target callsign
        """
        target = self.targets.get(callsign)
        if target:
            target.has_clearance = False
            target.cleared_runway = None
            target.is_luaw = False
            target.luaw_time = None

    def tick(self, current_time: datetime) -> list[RIMCASAlert]:
        """Process one monitoring cycle.

        Args:
            current_time: Current simulation time

        Returns:
            List of new alerts generated
        """
        new_alerts = []

        # Check LUAW time limits
        luaw_alerts = self._check_luaw_limits(current_time)
        new_alerts.extend(luaw_alerts)

        # Check for unauthorized runway occupancy
        occupancy_alerts = self._check_unauthorized_occupancy()
        new_alerts.extend(occupancy_alerts)

        # Check for conflicts
        conflict_alerts = self._check_conflicts(current_time)
        new_alerts.extend(conflict_alerts)

        # Check for imminent conflicts with traffic
        traffic_alerts = self._check_traffic_conflicts(current_time)
        new_alerts.extend(traffic_alerts)

        return new_alerts

    def _check_runway_occupancy(self, target: SurfaceTarget) -> None:
        """Check if target is on a runway."""
        was_on_runway = target.on_runway
        previous_runway = target.current_runway

        target.on_runway = False
        target.current_runway = None

        for rwy_id, runway in self.runways.items():
            if runway.contains_point(target.latitude, target.longitude):
                target.on_runway = True
                target.current_runway = rwy_id

                # Update occupancy list
                if target.callsign not in self.runway_occupants[rwy_id]:
                    self.runway_occupants[rwy_id].append(target.callsign)

                break

        # Clear from previous runway if moved
        if previous_runway and previous_runway != target.current_runway:
            if target.callsign in self.runway_occupants.get(previous_runway, []):
                self.runway_occupants[previous_runway].remove(target.callsign)

        # Update runway status if occupancy changed
        if was_on_runway != target.on_runway or previous_runway != target.current_runway:
            if previous_runway:
                self._update_runway_status(previous_runway)
            if target.current_runway:
                self._update_runway_status(target.current_runway)

    def _update_runway_status(self, runway_id: str) -> None:
        """Update runway status based on occupants."""
        occupants = self.runway_occupants.get(runway_id, [])

        if not occupants:
            self.runway_status[runway_id] = RunwayStatus.CLEAR
            return

        # Check what's on the runway
        for callsign in occupants:
            target = self.targets.get(callsign)
            if not target:
                continue

            if target.is_luaw:
                self.runway_status[runway_id] = RunwayStatus.LUAW
                return
            elif target.is_departing and target.ground_speed_kt > 40:
                self.runway_status[runway_id] = RunwayStatus.DEPARTURE_ROLL
                return
            elif target.is_arriving and target.ground_speed_kt > 20:
                self.runway_status[runway_id] = RunwayStatus.LANDING_ROLL
                return

        # Default to occupied if someone is there
        self.runway_status[runway_id] = RunwayStatus.OCCUPIED

    def _check_luaw_limits(self, current_time: datetime) -> list[RIMCASAlert]:
        """Check for LUAW time limit violations.

        Per 7110.65 3-9-4, LUAW should not exceed 90 seconds.
        """
        alerts = []

        for target in self.targets.values():
            if not target.is_luaw or not target.luaw_time:
                continue

            elapsed = (current_time - target.luaw_time).total_seconds()

            if elapsed > self.LUAW_MAX_SECONDS:
                # LUAW exceeded - create incursion event
                event = IncursionEvent(
                    airport=self.airport,
                    runway=target.current_runway or target.cleared_runway or "",
                    category=IncursionCategory.D,
                    incursion_type=IncursionType.LUAW_VIOLATION,
                    primary_target=target.callsign,
                    latitude=target.latitude,
                    longitude=target.longitude,
                    notes=f"LUAW exceeded {elapsed:.0f}s (max {self.LUAW_MAX_SECONDS}s)",
                )

                self._record_incursion(event)

                alert = RIMCASAlert(
                    level=AlertLevel.WARNING,
                    airport=self.airport,
                    runway=target.current_runway or "",
                    message=f"LUAW TIME EXCEEDED: {target.callsign} {elapsed:.0f}s",
                    targets=[target.callsign],
                )
                alerts.append(alert)
                self._emit_alert(alert)

        return alerts

    def _check_unauthorized_occupancy(self) -> list[RIMCASAlert]:
        """Check for unauthorized runway occupancy."""
        alerts = []

        for rwy_id, occupants in self.runway_occupants.items():
            for callsign in occupants:
                target = self.targets.get(callsign)
                if not target:
                    continue

                # Check if target has clearance for this runway
                if not target.has_clearance or target.cleared_runway != rwy_id:
                    # Unauthorized occupancy
                    event = IncursionEvent(
                        airport=self.airport,
                        runway=rwy_id,
                        category=IncursionCategory.C,
                        incursion_type=IncursionType.AIRCRAFT,
                        primary_target=callsign,
                        latitude=target.latitude,
                        longitude=target.longitude,
                        notes=f"Unauthorized runway occupancy - no clearance for {rwy_id}",
                    )

                    self._record_incursion(event)

                    alert = RIMCASAlert(
                        level=AlertLevel.ALERT,
                        airport=self.airport,
                        runway=rwy_id,
                        message=f"RUNWAY INCURSION: {callsign} on {rwy_id} WITHOUT CLEARANCE",
                        targets=[callsign],
                    )
                    alerts.append(alert)
                    self._emit_alert(alert)

        return alerts

    def _check_conflicts(self, current_time: datetime) -> list[RIMCASAlert]:
        """Check for conflicts between runway occupants."""
        alerts = []

        for rwy_id, occupants in self.runway_occupants.items():
            if len(occupants) < 2:
                continue

            # Multiple entities on same runway - check separation
            for i, callsign1 in enumerate(occupants):
                for callsign2 in occupants[i+1:]:
                    target1 = self.targets.get(callsign1)
                    target2 = self.targets.get(callsign2)

                    if not target1 or not target2:
                        continue

                    # Calculate separation
                    sep_ft = self._calculate_separation(target1, target2)
                    closure_rate = self._calculate_closure_rate(target1, target2)
                    time_to_conflict = (
                        sep_ft / (closure_rate * 1.6878) if closure_rate > 0 else float('inf')
                    )

                    # Determine alert level
                    level = AlertLevel.NONE
                    if time_to_conflict < self.ALERT_TIME_SEC:
                        level = AlertLevel.ALERT
                        category = IncursionCategory.A
                    elif time_to_conflict < self.WARNING_TIME_SEC:
                        level = AlertLevel.WARNING
                        category = IncursionCategory.B
                    elif time_to_conflict < self.CAUTION_TIME_SEC:
                        level = AlertLevel.CAUTION
                        category = IncursionCategory.C

                    if level != AlertLevel.NONE:
                        event = IncursionEvent(
                            airport=self.airport,
                            runway=rwy_id,
                            category=category,
                            incursion_type=IncursionType.DEPARTURE_CONFLICT,
                            primary_target=callsign1,
                            secondary_target=callsign2,
                            separation_ft=sep_ft,
                            closure_rate_kt=closure_rate,
                            time_to_conflict_sec=time_to_conflict,
                            alert_level=level,
                            alert_time=current_time,
                        )

                        self._record_incursion(event)

                        alert = RIMCASAlert(
                            level=level,
                            airport=self.airport,
                            runway=rwy_id,
                            message=(
                                f"CONFLICT: {callsign1} and {callsign2} "
                                f"sep {sep_ft:.0f}ft, closing {closure_rate:.0f}kt"
                            ),
                            targets=[callsign1, callsign2],
                            minimum_separation_ft=sep_ft,
                            predicted_conflict_time=(
                                current_time + timedelta(seconds=time_to_conflict)
                            ),
                        )
                        alerts.append(alert)
                        self._emit_alert(alert)

        return alerts

    def _check_traffic_conflicts(self, current_time: datetime) -> list[RIMCASAlert]:
        """Check for conflicts between runway and approaching/departing traffic."""
        alerts = []

        for rwy_id, runway in self.runways.items():
            status = self.runway_status.get(rwy_id, RunwayStatus.CLEAR)
            occupants = self.runway_occupants.get(rwy_id, [])

            # Skip if runway is clear
            if status == RunwayStatus.CLEAR or not occupants:
                continue

            # Check for arriving traffic on final
            for target in self.targets.values():
                if target.current_runway == rwy_id:
                    continue  # Already on runway

                if not target.is_arriving:
                    continue

                # Check if target is on approach to this runway
                # Simplified: check if heading toward runway and within range
                # Real implementation would check approach path

                if target.ground_speed_kt > 50 and target.altitude_ft < 1000:
                    # Potential conflict with arriving traffic
                    distance_nm = self._estimate_distance_to_runway(target, runway)

                    if distance_nm < 3.0:  # Within 3nm
                        time_to_threshold = (
                            distance_nm / target.ground_speed_kt * 3600
                            if target.ground_speed_kt > 0 else float('inf')
                        )

                        if time_to_threshold < self.WARNING_TIME_SEC:
                            for occupant in occupants:
                                alert = RIMCASAlert(
                                    level=AlertLevel.WARNING,
                                    airport=self.airport,
                                    runway=rwy_id,
                                    message=(
                                        f"ARRIVAL CONFLICT: {target.callsign} on final, "
                                        f"{occupant} on runway {rwy_id}"
                                    ),
                                    targets=[target.callsign, occupant],
                                    predicted_conflict_time=(
                                        current_time + timedelta(seconds=time_to_threshold)
                                    ),
                                )
                                alerts.append(alert)
                                self._emit_alert(alert)

        return alerts

    def _calculate_separation(
        self,
        target1: SurfaceTarget,
        target2: SurfaceTarget
    ) -> float:
        """Calculate separation between two targets in feet."""
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(target1.latitude))

        delta_lat_nm = (target2.latitude - target1.latitude) * nm_per_deg_lat
        delta_lon_nm = (target2.longitude - target1.longitude) * nm_per_deg_lon

        distance_nm = math.sqrt(delta_lat_nm**2 + delta_lon_nm**2)
        return distance_nm * 6076.12  # Convert to feet

    def _calculate_closure_rate(
        self,
        target1: SurfaceTarget,
        target2: SurfaceTarget
    ) -> float:
        """Calculate closure rate between two targets in knots."""
        # Simplified: use vector math based on speeds and headings
        hdg1_rad = math.radians(target1.heading_deg)
        hdg2_rad = math.radians(target2.heading_deg)

        v1_x = target1.ground_speed_kt * math.sin(hdg1_rad)
        v1_y = target1.ground_speed_kt * math.cos(hdg1_rad)

        v2_x = target2.ground_speed_kt * math.sin(hdg2_rad)
        v2_y = target2.ground_speed_kt * math.cos(hdg2_rad)

        # Relative velocity
        rel_x = v2_x - v1_x
        rel_y = v2_y - v1_y

        # Component along the line between them
        nm_per_deg_lat = 60.0
        delta_lat = target2.latitude - target1.latitude
        delta_lon = target2.longitude - target1.longitude

        dist = math.sqrt(delta_lat**2 + delta_lon**2)
        if dist < 0.0001:
            return 0.0

        unit_x = delta_lon / dist
        unit_y = delta_lat / dist

        closure = -(rel_x * unit_x + rel_y * unit_y)
        return max(0, closure)

    def _estimate_distance_to_runway(
        self,
        target: SurfaceTarget,
        runway: RunwayZone
    ) -> float:
        """Estimate distance from target to runway threshold in nm."""
        nm_per_deg_lat = 60.0
        nm_per_deg_lon = 60.0 * math.cos(math.radians(target.latitude))

        delta_lat = target.latitude - runway.threshold_lat
        delta_lon = target.longitude - runway.threshold_lon

        return math.sqrt(
            (delta_lat * nm_per_deg_lat)**2 +
            (delta_lon * nm_per_deg_lon)**2
        )

    def _record_incursion(self, event: IncursionEvent) -> None:
        """Record an incursion event."""
        # Avoid duplicate events for same targets
        for existing in self.incursion_events[-10:]:
            if (
                existing.primary_target == event.primary_target and
                existing.runway == event.runway and
                (datetime.now() - existing.timestamp).total_seconds() < 30
            ):
                return

        self.incursion_events.append(event)
        self.total_incursions += 1
        self.category_counts[event.category.name] += 1

        logger.warning(
            f"RIMCAS INCURSION: Cat {event.category.name} - {event.primary_target} "
            f"on {event.runway} at {self.airport}"
        )

        for callback in self._on_incursion:
            callback(event)

    def _emit_alert(self, alert: RIMCASAlert) -> None:
        """Emit an alert to registered callbacks."""
        self.active_alerts[alert.id] = alert

        logger.warning(
            f"RIMCAS ALERT [{alert.level.name}]: {alert.message}"
        )

        for callback in self._on_alert:
            callback(alert)

    def acknowledge_alert(self, alert_id: str, controller: str) -> bool:
        """Acknowledge an alert.

        Args:
            alert_id: Alert ID
            controller: Controller acknowledging

        Returns:
            True if acknowledged
        """
        alert = self.active_alerts.get(alert_id)
        if alert:
            alert.acknowledged = True
            alert.acknowledged_at = datetime.now()
            alert.acknowledged_by = controller
            return True
        return False

    def get_runway_status(self, runway_id: str) -> RunwayStatus:
        """Get current status of a runway.

        Args:
            runway_id: Runway identifier

        Returns:
            Current runway status
        """
        return self.runway_status.get(runway_id, RunwayStatus.CLEAR)

    def get_runway_occupants(self, runway_id: str) -> list[str]:
        """Get list of callsigns on a runway.

        Args:
            runway_id: Runway identifier

        Returns:
            List of callsigns
        """
        return self.runway_occupants.get(runway_id, []).copy()

    def get_active_alerts(self) -> list[RIMCASAlert]:
        """Get all active (unacknowledged) alerts.

        Returns:
            List of active alerts
        """
        return [
            a for a in self.active_alerts.values()
            if not a.acknowledged
        ]

    def get_statistics(self) -> dict:
        """Get RIMCAS statistics.

        Returns:
            Statistics dictionary
        """
        return {
            "airport": self.airport,
            "runways_monitored": len(self.runways),
            "active_targets": len(self.targets),
            "total_incursions": self.total_incursions,
            "category_counts": self.category_counts.copy(),
            "active_alerts": len([a for a in self.active_alerts.values() if not a.acknowledged]),
            "runway_status": {
                rwy: status.name for rwy, status in self.runway_status.items()
            },
        }


def create_runway_incursion_monitor(airport: str) -> RunwayIncursionMonitor:
    """Factory function to create a RIMCAS monitor.

    Args:
        airport: ICAO airport code

    Returns:
        Configured RunwayIncursionMonitor
    """
    return RunwayIncursionMonitor(airport=airport)


def create_runway_zone(
    runway_id: str,
    airport: str,
    threshold_lat: float,
    threshold_lon: float,
    heading_deg: float,
    length_ft: float = 10000.0,
    width_ft: float = 150.0
) -> RunwayZone:
    """Factory function to create a runway zone.

    Args:
        runway_id: Runway identifier (e.g., "04R")
        airport: ICAO airport code
        threshold_lat: Threshold latitude
        threshold_lon: Threshold longitude
        heading_deg: Runway heading
        length_ft: Runway length
        width_ft: Runway width

    Returns:
        Configured RunwayZone
    """
    return RunwayZone(
        runway_id=runway_id,
        airport=airport,
        threshold_lat=threshold_lat,
        threshold_lon=threshold_lon,
        heading_deg=heading_deg,
        length_ft=length_ft,
        width_ft=width_ft,
    )
