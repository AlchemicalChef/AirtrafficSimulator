"""Airport hotspot definitions and alerts.

Hotspots are locations on an airport surface where runway incursions
or taxiway confusion have historically occurred, or where complex
geometry creates potential for error.

References:
    - FAA Chart Supplement Airport Diagrams
    - FAA AC 150/5340-1 - Standards for Airport Markings
    - ICAO Annex 14 - Aerodrome Design and Operations
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class HotspotType(Enum):
    """Classification of airport hotspot types."""

    RUNWAY_RUNWAY = "runway_runway"  # Runway/runway intersection
    RUNWAY_TAXIWAY = "runway_taxiway"  # Runway/taxiway intersection
    COMPLEX_INTERSECTION = "complex"  # Multiple taxiway convergence
    HOLD_SHORT_CONFUSION = "hold_short"  # Unclear hold short point
    SIGNAGE_ISSUE = "signage"  # Poor or confusing signage
    GEOMETRY_ISSUE = "geometry"  # Non-standard angles
    LOW_VISIBILITY = "low_vis"  # Problem area in low vis


class RiskLevel(Enum):
    """Risk level for hotspot areas."""

    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"


class MovementAreaType(Enum):
    """Type of movement area."""

    RUNWAY = "runway"
    TAXIWAY = "taxiway"
    APRON = "apron"
    RAMP = "ramp"
    DEICING_PAD = "deicing"
    HOLDING_BAY = "holding_bay"


@dataclass
class HotspotLocation:
    """Geographic location of a hotspot."""

    latitude: float
    longitude: float
    radius_ft: float = 500.0  # Alert radius in feet


@dataclass
class HotspotDefinition:
    """Definition of an airport hotspot area.

    Attributes:
        hotspot_id: FAA-style ID (e.g., "HS1", "HS2")
        airport_icao: Airport identifier
        name: Descriptive name
        location: Geographic coordinates
        hotspot_type: Classification of the hotspot
        risk_level: Assessed risk level
        description: Detailed description of the issue
        mitigation: Recommended pilot/controller actions
        affected_runways: List of affected runway IDs
        affected_taxiways: List of affected taxiway IDs
        active: Whether hotspot alerting is active
    """

    hotspot_id: str
    airport_icao: str
    name: str
    location: HotspotLocation
    hotspot_type: HotspotType
    risk_level: RiskLevel
    description: str
    mitigation: str = ""
    affected_runways: list[str] = field(default_factory=list)
    affected_taxiways: list[str] = field(default_factory=list)
    active: bool = True

    def contains_position(self, lat: float, lon: float) -> bool:
        """Check if a position is within the hotspot area.

        Uses simple distance calculation for simulation.
        """
        # Approximate feet per degree at mid-latitudes
        ft_per_deg_lat = 364_000.0
        ft_per_deg_lon = 288_000.0

        delta_lat = abs(lat - self.location.latitude) * ft_per_deg_lat
        delta_lon = abs(lon - self.location.longitude) * ft_per_deg_lon

        distance_ft = (delta_lat**2 + delta_lon**2) ** 0.5
        return distance_ft <= self.location.radius_ft


@dataclass
class HotspotAlert:
    """Alert generated when target enters hotspot area."""

    hotspot: HotspotDefinition
    callsign: str
    timestamp: datetime
    position_lat: float
    position_lon: float
    ground_speed_kts: float
    heading: float
    acknowledged: bool = False

    @property
    def alert_message(self) -> str:
        """Generate alert message for display."""
        return (
            f"HOTSPOT {self.hotspot.hotspot_id}: {self.callsign} "
            f"entering {self.hotspot.name} ({self.hotspot.risk_level.value.upper()} RISK)"
        )


@dataclass
class MovementArea:
    """Definition of a movement area segment.

    Attributes:
        area_id: Identifier (runway or taxiway name)
        area_type: Type of movement area
        start_lat: Start point latitude
        start_lon: Start point longitude
        end_lat: End point latitude
        end_lon: End point longitude
        width_ft: Width of the area in feet
        heading: Magnetic heading of the segment
    """

    area_id: str
    area_type: MovementAreaType
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    width_ft: float
    heading: float

    def contains_position(self, lat: float, lon: float) -> bool:
        """Check if position is within the movement area."""
        # Simplified rectangular check
        # In production, would use proper geographic calculations
        ft_per_deg_lat = 364_000.0
        ft_per_deg_lon = 288_000.0

        # Check if within lateral bounds (perpendicular distance)
        # Simplified: check if within bounding box expanded by width
        min_lat = min(self.start_lat, self.end_lat)
        max_lat = max(self.start_lat, self.end_lat)
        min_lon = min(self.start_lon, self.end_lon)
        max_lon = max(self.start_lon, self.end_lon)

        # Expand by width
        lat_expand = (self.width_ft / 2) / ft_per_deg_lat
        lon_expand = (self.width_ft / 2) / ft_per_deg_lon

        return (
            min_lat - lat_expand <= lat <= max_lat + lat_expand and
            min_lon - lon_expand <= lon <= max_lon + lon_expand
        )


class HotspotManager:
    """Manages airport hotspots and generates alerts.

    Tracks aircraft positions and generates alerts when they
    enter designated hotspot areas.
    """

    def __init__(self, airport_icao: str):
        """Initialize hotspot manager for an airport.

        Args:
            airport_icao: ICAO airport identifier
        """
        self.airport_icao = airport_icao
        self._hotspots: dict[str, HotspotDefinition] = {}
        self._movement_areas: dict[str, MovementArea] = {}
        self._active_alerts: dict[str, HotspotAlert] = {}  # callsign -> alert
        self._alert_history: list[HotspotAlert] = []

    def add_hotspot(self, hotspot: HotspotDefinition) -> None:
        """Add a hotspot definition.

        Args:
            hotspot: Hotspot definition to add
        """
        if hotspot.airport_icao != self.airport_icao:
            raise ValueError(
                f"Hotspot airport {hotspot.airport_icao} doesn't match "
                f"manager airport {self.airport_icao}"
            )
        self._hotspots[hotspot.hotspot_id] = hotspot

    def remove_hotspot(self, hotspot_id: str) -> bool:
        """Remove a hotspot definition.

        Args:
            hotspot_id: ID of hotspot to remove

        Returns:
            True if removed, False if not found
        """
        if hotspot_id in self._hotspots:
            del self._hotspots[hotspot_id]
            return True
        return False

    def add_movement_area(self, area: MovementArea) -> None:
        """Add a movement area definition.

        Args:
            area: Movement area to add
        """
        self._movement_areas[area.area_id] = area

    def get_hotspot(self, hotspot_id: str) -> Optional[HotspotDefinition]:
        """Get a hotspot by ID.

        Args:
            hotspot_id: Hotspot identifier

        Returns:
            Hotspot definition if found
        """
        return self._hotspots.get(hotspot_id)

    def get_all_hotspots(self) -> list[HotspotDefinition]:
        """Get all hotspot definitions.

        Returns:
            List of all hotspots
        """
        return list(self._hotspots.values())

    def get_hotspots_by_risk(self, min_risk: RiskLevel) -> list[HotspotDefinition]:
        """Get hotspots at or above a risk level.

        Args:
            min_risk: Minimum risk level

        Returns:
            List of hotspots meeting criteria
        """
        risk_order = [RiskLevel.LOW, RiskLevel.MODERATE, RiskLevel.HIGH, RiskLevel.CRITICAL]
        min_index = risk_order.index(min_risk)

        return [
            hs for hs in self._hotspots.values()
            if risk_order.index(hs.risk_level) >= min_index and hs.active
        ]

    def check_position(
        self,
        callsign: str,
        lat: float,
        lon: float,
        ground_speed_kts: float,
        heading: float,
        timestamp: Optional[datetime] = None
    ) -> list[HotspotAlert]:
        """Check if position is in any hotspot areas.

        Args:
            callsign: Aircraft callsign
            lat: Current latitude
            lon: Current longitude
            ground_speed_kts: Current ground speed
            heading: Current heading
            timestamp: Time of position (default: now)

        Returns:
            List of new alerts generated
        """
        if timestamp is None:
            timestamp = datetime.now()

        new_alerts: list[HotspotAlert] = []
        current_hotspots: set[str] = set()

        for hotspot in self._hotspots.values():
            if not hotspot.active:
                continue

            if hotspot.contains_position(lat, lon):
                current_hotspots.add(hotspot.hotspot_id)

                # Check if this is a new entry
                existing = self._active_alerts.get(callsign)
                if existing is None or existing.hotspot.hotspot_id != hotspot.hotspot_id:
                    alert = HotspotAlert(
                        hotspot=hotspot,
                        callsign=callsign,
                        timestamp=timestamp,
                        position_lat=lat,
                        position_lon=lon,
                        ground_speed_kts=ground_speed_kts,
                        heading=heading
                    )
                    self._active_alerts[callsign] = alert
                    self._alert_history.append(alert)
                    new_alerts.append(alert)

        # Clear alert if aircraft left all hotspots
        if callsign in self._active_alerts:
            current_hs_id = self._active_alerts[callsign].hotspot.hotspot_id
            if current_hs_id not in current_hotspots:
                del self._active_alerts[callsign]

        return new_alerts

    def get_active_alerts(self) -> list[HotspotAlert]:
        """Get all currently active alerts.

        Returns:
            List of active alerts
        """
        return list(self._active_alerts.values())

    def acknowledge_alert(self, callsign: str) -> bool:
        """Acknowledge an alert for a callsign.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if alert was acknowledged
        """
        if callsign in self._active_alerts:
            self._active_alerts[callsign].acknowledged = True
            return True
        return False

    def clear_alert(self, callsign: str) -> bool:
        """Clear an alert for a callsign.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if alert was cleared
        """
        if callsign in self._active_alerts:
            del self._active_alerts[callsign]
            return True
        return False

    def get_movement_area(self, lat: float, lon: float) -> Optional[MovementArea]:
        """Determine which movement area contains a position.

        Args:
            lat: Position latitude
            lon: Position longitude

        Returns:
            Movement area if found, None otherwise
        """
        for area in self._movement_areas.values():
            if area.contains_position(lat, lon):
                return area
        return None

    def get_alert_statistics(self) -> dict:
        """Get statistics about hotspot alerts.

        Returns:
            Dictionary with alert statistics
        """
        total = len(self._alert_history)
        by_risk: dict[str, int] = {}
        by_hotspot: dict[str, int] = {}

        for alert in self._alert_history:
            risk = alert.hotspot.risk_level.value
            by_risk[risk] = by_risk.get(risk, 0) + 1

            hs_id = alert.hotspot.hotspot_id
            by_hotspot[hs_id] = by_hotspot.get(hs_id, 0) + 1

        return {
            "total_alerts": total,
            "active_alerts": len(self._active_alerts),
            "alerts_by_risk": by_risk,
            "alerts_by_hotspot": by_hotspot
        }


# Factory functions

def create_hotspot(
    hotspot_id: str,
    airport_icao: str,
    name: str,
    lat: float,
    lon: float,
    hotspot_type: HotspotType,
    risk_level: RiskLevel,
    description: str,
    radius_ft: float = 500.0,
    mitigation: str = "",
    runways: Optional[list[str]] = None,
    taxiways: Optional[list[str]] = None
) -> HotspotDefinition:
    """Create a hotspot definition.

    Args:
        hotspot_id: Hotspot identifier (e.g., "HS1")
        airport_icao: Airport ICAO code
        name: Descriptive name
        lat: Center latitude
        lon: Center longitude
        hotspot_type: Type of hotspot
        risk_level: Risk assessment
        description: Description of the issue
        radius_ft: Alert radius in feet
        mitigation: Recommended actions
        runways: Affected runway IDs
        taxiways: Affected taxiway IDs

    Returns:
        New hotspot definition
    """
    return HotspotDefinition(
        hotspot_id=hotspot_id,
        airport_icao=airport_icao,
        name=name,
        location=HotspotLocation(lat, lon, radius_ft),
        hotspot_type=hotspot_type,
        risk_level=risk_level,
        description=description,
        mitigation=mitigation,
        affected_runways=runways or [],
        affected_taxiways=taxiways or []
    )


def create_hotspot_manager(airport_icao: str) -> HotspotManager:
    """Create a hotspot manager for an airport.

    Args:
        airport_icao: Airport ICAO identifier

    Returns:
        New hotspot manager
    """
    return HotspotManager(airport_icao)


def create_movement_area(
    area_id: str,
    area_type: MovementAreaType,
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    width_ft: float,
    heading: float
) -> MovementArea:
    """Create a movement area definition.

    Args:
        area_id: Area identifier (runway/taxiway name)
        area_type: Type of area
        start_lat: Start point latitude
        start_lon: Start point longitude
        end_lat: End point latitude
        end_lon: End point longitude
        width_ft: Width in feet
        heading: Magnetic heading

    Returns:
        New movement area
    """
    return MovementArea(
        area_id=area_id,
        area_type=area_type,
        start_lat=start_lat,
        start_lon=start_lon,
        end_lat=end_lat,
        end_lon=end_lon,
        width_ft=width_ft,
        heading=heading
    )


# Example hotspot configurations for common airports

def get_sample_jfk_hotspots() -> list[HotspotDefinition]:
    """Get sample hotspot definitions for KJFK.

    These are illustrative examples based on typical
    hotspot configurations.

    Returns:
        List of hotspot definitions
    """
    return [
        create_hotspot(
            hotspot_id="HS1",
            airport_icao="KJFK",
            name="Runway 4L/22R at Taxiway B",
            lat=40.6413,
            lon=-73.7781,
            hotspot_type=HotspotType.RUNWAY_TAXIWAY,
            risk_level=RiskLevel.HIGH,
            description=(
                "Complex intersection with multiple crossing points. "
                "Hold short line may be obscured during low visibility."
            ),
            mitigation="Positive stop required. Confirm clearance before crossing.",
            runways=["04L", "22R"],
            taxiways=["B"]
        ),
        create_hotspot(
            hotspot_id="HS2",
            airport_icao="KJFK",
            name="Runway 13R/31L at Taxiway K",
            lat=40.6398,
            lon=-73.7665,
            hotspot_type=HotspotType.HOLD_SHORT_CONFUSION,
            risk_level=RiskLevel.MODERATE,
            description=(
                "Multiple hold short lines in close proximity. "
                "Pilots may confuse runway 13R hold with 13L."
            ),
            mitigation="Verify runway assignment before proceeding.",
            runways=["13R", "31L"],
            taxiways=["K"]
        ),
        create_hotspot(
            hotspot_id="HS3",
            airport_icao="KJFK",
            name="Taxiway A/B/J Intersection",
            lat=40.6425,
            lon=-73.7752,
            hotspot_type=HotspotType.COMPLEX_INTERSECTION,
            risk_level=RiskLevel.MODERATE,
            description=(
                "Three taxiways converge at acute angles. "
                "Easy to take wrong taxiway especially at night."
            ),
            mitigation="Confirm taxi route at intersection.",
            taxiways=["A", "B", "J"]
        )
    ]


def get_sample_lax_hotspots() -> list[HotspotDefinition]:
    """Get sample hotspot definitions for KLAX.

    Returns:
        List of hotspot definitions
    """
    return [
        create_hotspot(
            hotspot_id="HS1",
            airport_icao="KLAX",
            name="Runway 25L at Taxiway E",
            lat=33.9425,
            lon=-118.4081,
            hotspot_type=HotspotType.RUNWAY_TAXIWAY,
            risk_level=RiskLevel.HIGH,
            description=(
                "High traffic crossing point. Aircraft frequently "
                "cross active runway to reach terminals."
            ),
            mitigation="Full stop and positive clearance required.",
            runways=["25L", "07R"],
            taxiways=["E"]
        ),
        create_hotspot(
            hotspot_id="HS2",
            airport_icao="KLAX",
            name="Runway 24L/24R Intersection",
            lat=33.9468,
            lon=-118.4295,
            hotspot_type=HotspotType.RUNWAY_RUNWAY,
            risk_level=RiskLevel.CRITICAL,
            description=(
                "Intersecting runways with simultaneous operations. "
                "Highest risk location at the airport."
            ),
            mitigation="LAHSO procedures in effect. Full stop before intersection.",
            runways=["24L", "24R", "06L", "06R"],
            taxiways=[]
        )
    ]
