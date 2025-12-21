"""Taxiway network modeling with graph-based routing.

Implements taxiway graph representation and A* pathfinding for ground
movement routing per FAA 7110.65 Chapter 3-7 (Taxi and Ground Movement).

Key features:
- Taxiway graph with nodes (intersections) and edges (segments)
- A* pathfinding with customizable cost functions
- Runway crossing point tracking (7110.65 3-7-2)
- Hot spot identification for complex intersections
- Conflict detection between ground traffic
"""

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional
import heapq
from datetime import datetime


class NodeType(Enum):
    """Type of taxiway network node."""

    GATE = auto()  # Gate/parking position
    SPOT = auto()  # Ramp entry/exit spot
    INTERSECTION = auto()  # Taxiway intersection
    HOLD_SHORT = auto()  # Runway hold-short line
    RUNWAY_CROSSING = auto()  # Runway crossing point
    RUNWAY_ENTRY = auto()  # Runway entry point for departure
    RUNWAY_EXIT = auto()  # Runway exit (high-speed or 90-degree)
    DE_ICE_PAD = auto()  # De-icing pad location
    HOT_SPOT = auto()  # FAA-designated hot spot


class TaxiwayCategory(Enum):
    """Taxiway category per FAA standards."""

    A = auto()  # Wingspan < 15m, outer gear < 4.5m
    B = auto()  # Wingspan < 24m, outer gear < 6m
    C = auto()  # Wingspan < 36m, outer gear < 9m
    D = auto()  # Wingspan < 52m, outer gear < 14m
    E = auto()  # Wingspan < 65m, outer gear < 14m
    F = auto()  # Wingspan < 80m, outer gear < 16m


class MovementDirection(Enum):
    """Allowed movement direction on taxiway segment."""

    BIDIRECTIONAL = auto()
    ONE_WAY = auto()  # Forward only (start to end)
    ONE_WAY_REVERSE = auto()  # Reverse only (end to start)


@dataclass
class TaxiwayNode:
    """A node in the taxiway network graph.

    Represents intersections, gates, hold-short lines, and other
    significant points in the airport ground movement area.
    """

    id: str
    node_type: NodeType
    name: str  # Display name (e.g., "K/M", "Gate A1")
    latitude: float = 0.0
    longitude: float = 0.0

    # Optional associations
    runway: Optional[str] = None  # Associated runway for crossing/entry points
    gate: Optional[str] = None  # Gate designation
    hot_spot_id: Optional[str] = None  # FAA hot spot identifier (e.g., "HS1")

    def __hash__(self) -> int:
        return hash(self.id)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TaxiwayNode):
            return False
        return self.id == other.id


@dataclass
class TaxiwaySegment:
    """An edge in the taxiway network graph.

    Represents a section of taxiway between two nodes with
    physical and operational properties.
    """

    id: str
    name: str  # Taxiway designator (e.g., "A", "K", "M")
    start_node_id: str
    end_node_id: str

    # Physical properties
    length_ft: float = 0.0
    width_ft: float = 75.0  # Standard taxiway width
    category: TaxiwayCategory = TaxiwayCategory.D

    # Operational properties
    direction: MovementDirection = MovementDirection.BIDIRECTIONAL
    max_wingspan_ft: Optional[float] = None
    max_weight_lbs: Optional[float] = None

    # Runway crossing
    crosses_runway: Optional[str] = None  # Runway designator if crossing

    # Cost modifiers for pathfinding
    congestion_factor: float = 1.0  # 1.0 = normal, >1.0 = congested

    # Fuel-related properties
    typical_speed_kt: float = 15.0  # Typical taxi speed on this segment
    incline_factor: float = 1.0  # 1.0 = level, >1.0 = uphill (more fuel)
    surface_factor: float = 1.0  # 1.0 = concrete, 1.1 = asphalt (slightly more fuel)

    def get_cost(self, wingspan_ft: float = 0.0) -> float:
        """Calculate traversal cost for pathfinding.

        Cost considers length, congestion, and wingspan restrictions.
        """
        if self.max_wingspan_ft and wingspan_ft > self.max_wingspan_ft:
            return float('inf')  # Cannot use this segment

        base_cost = self.length_ft

        # Runway crossings add significant cost (require explicit authorization)
        if self.crosses_runway:
            base_cost += 500.0  # Penalty for runway crossing

        return base_cost * self.congestion_factor

    def get_fuel_cost(self, aircraft_type: str, wingspan_ft: float = 0.0) -> float:
        """Calculate fuel cost for traversing this segment.

        Args:
            aircraft_type: ICAO aircraft type code
            wingspan_ft: Aircraft wingspan for restriction check

        Returns:
            Estimated fuel burn in lbs
        """
        if self.max_wingspan_ft and wingspan_ft > self.max_wingspan_ft:
            return float('inf')  # Cannot use this segment

        # Base fuel rate (lbs/hr) by aircraft category - simplified
        fuel_rates = {
            "CRJ2": 400, "CRJ7": 450, "CRJ9": 500,
            "E170": 450, "E175": 480, "E190": 550, "E195": 580,
            "A319": 650, "A320": 700, "A321": 800,
            "A20N": 650, "A21N": 750,
            "B737": 650, "B738": 700, "B739": 750,
            "B37M": 650, "B39M": 700,
            "B763": 1200, "B764": 1300,
            "B772": 1600, "B773": 1800, "B77W": 1800,
            "B788": 1400, "B789": 1500, "B78X": 1600,
            "A332": 1400, "A333": 1500, "A339": 1400,
            "A350": 1300, "A359": 1400, "A35K": 1500,
            "A388": 2500,
        }
        fuel_rate = fuel_rates.get(aircraft_type, 800.0)

        # Calculate time to traverse (hours)
        speed_fps = self.typical_speed_kt * 1.68781  # kt to ft/s
        time_sec = self.length_ft / speed_fps
        time_hours = time_sec / 3600

        # Apply incline and surface factors
        fuel_cost = fuel_rate * time_hours * self.incline_factor * self.surface_factor

        # Add penalty for runway crossings (increased idle while waiting)
        if self.crosses_runway:
            fuel_cost += fuel_rate * (30 / 3600)  # ~30 sec wait

        # Apply congestion factor (more stop-and-go = more fuel)
        fuel_cost *= (1.0 + (self.congestion_factor - 1.0) * 0.5)

        return fuel_cost


@dataclass
class TaxiConflict:
    """Represents a conflict between two aircraft on the ground.

    Per 7110.65 3-7-4, controllers must ensure aircraft do not
    enter occupied movement areas.
    """

    callsign_1: str
    callsign_2: str
    location_node_id: str
    conflict_type: str  # "head_on", "intersection", "following"
    estimated_time: datetime
    severity: str = "warning"  # "warning", "urgent", "critical"

    def __str__(self) -> str:
        return f"CONFLICT: {self.callsign_1} vs {self.callsign_2} at {self.location_node_id}"


@dataclass
class TaxiRoute:
    """A computed taxi route from origin to destination."""

    origin_node_id: str
    destination_node_id: str
    node_ids: list[str] = field(default_factory=list)
    segment_names: list[str] = field(default_factory=list)
    total_distance_ft: float = 0.0

    # Runway crossings along route
    runway_crossings: list[str] = field(default_factory=list)

    # Hold-short points
    hold_short_points: list[tuple[str, str]] = field(default_factory=list)  # (node_id, runway)

    def to_clearance_text(self) -> str:
        """Generate taxi route for clearance phraseology.

        Returns route string like "A, K, M" for taxi clearance.
        """
        # Deduplicate consecutive segment names
        unique_segments: list[str] = []
        for name in self.segment_names:
            if not unique_segments or unique_segments[-1] != name:
                unique_segments.append(name)
        return ", ".join(unique_segments)


class TaxiwayNetwork:
    """Graph-based taxiway network with A* routing.

    Provides pathfinding and conflict detection for ground movement
    per FAA 7110.65 Chapter 3-7.
    """

    def __init__(self, airport_icao: str):
        """Initialize empty taxiway network for an airport.

        Args:
            airport_icao: 4-letter ICAO airport code
        """
        self.airport_icao = airport_icao
        self.nodes: dict[str, TaxiwayNode] = {}
        self.segments: dict[str, TaxiwaySegment] = {}

        # Adjacency list: node_id -> list of (neighbor_id, segment_id)
        self._adjacency: dict[str, list[tuple[str, str]]] = {}

        # Reverse adjacency for bidirectional lookup
        self._reverse_adjacency: dict[str, list[tuple[str, str]]] = {}

        # Active aircraft positions for conflict detection
        self._aircraft_positions: dict[str, str] = {}  # callsign -> node_id

    def add_node(self, node: TaxiwayNode) -> None:
        """Add a node to the network."""
        self.nodes[node.id] = node
        if node.id not in self._adjacency:
            self._adjacency[node.id] = []
            self._reverse_adjacency[node.id] = []

    def add_segment(self, segment: TaxiwaySegment) -> None:
        """Add a segment (edge) to the network."""
        # Ensure nodes exist
        if segment.start_node_id not in self.nodes:
            raise ValueError(f"Start node {segment.start_node_id} not found")
        if segment.end_node_id not in self.nodes:
            raise ValueError(f"End node {segment.end_node_id} not found")

        self.segments[segment.id] = segment

        # Add to adjacency based on direction
        if segment.direction in (MovementDirection.BIDIRECTIONAL, MovementDirection.ONE_WAY):
            self._adjacency[segment.start_node_id].append(
                (segment.end_node_id, segment.id)
            )

        if segment.direction in (MovementDirection.BIDIRECTIONAL, MovementDirection.ONE_WAY_REVERSE):
            self._reverse_adjacency[segment.end_node_id].append(
                (segment.start_node_id, segment.id)
            )
            # For bidirectional, add reverse to forward adjacency too
            if segment.direction == MovementDirection.BIDIRECTIONAL:
                self._adjacency[segment.end_node_id].append(
                    (segment.start_node_id, segment.id)
                )

    def get_neighbors(self, node_id: str) -> list[tuple[str, TaxiwaySegment]]:
        """Get all reachable neighbors from a node.

        Returns:
            List of (neighbor_node_id, segment) tuples
        """
        neighbors = []
        for neighbor_id, segment_id in self._adjacency.get(node_id, []):
            segment = self.segments.get(segment_id)
            if segment:
                neighbors.append((neighbor_id, segment))
        return neighbors

    def find_route(
        self,
        origin_id: str,
        destination_id: str,
        wingspan_ft: float = 0.0,
        avoid_runways: Optional[list[str]] = None
    ) -> Optional[TaxiRoute]:
        """Find optimal taxi route using A* algorithm.

        Args:
            origin_id: Starting node ID (gate, spot, or intersection)
            destination_id: Destination node ID
            wingspan_ft: Aircraft wingspan for restriction checking
            avoid_runways: List of runway designators to avoid crossing

        Returns:
            TaxiRoute if path found, None otherwise
        """
        if origin_id not in self.nodes or destination_id not in self.nodes:
            return None

        avoid_runways = avoid_runways or []

        # A* implementation
        # Priority queue: (f_score, counter, node_id)
        counter = 0
        open_set: list[tuple[float, int, str]] = [(0.0, counter, origin_id)]

        came_from: dict[str, tuple[str, str]] = {}  # node_id -> (prev_node_id, segment_id)
        g_score: dict[str, float] = {origin_id: 0.0}

        while open_set:
            _, _, current = heapq.heappop(open_set)

            if current == destination_id:
                # Reconstruct path
                return self._reconstruct_route(origin_id, destination_id, came_from)

            for neighbor_id, segment in self.get_neighbors(current):
                # Skip if crosses avoided runway
                if segment.crosses_runway and segment.crosses_runway in avoid_runways:
                    continue

                cost = segment.get_cost(wingspan_ft)
                if cost == float('inf'):
                    continue

                tentative_g = g_score[current] + cost

                if neighbor_id not in g_score or tentative_g < g_score[neighbor_id]:
                    came_from[neighbor_id] = (current, segment.id)
                    g_score[neighbor_id] = tentative_g

                    # Heuristic: straight-line distance (simplified)
                    h_score = self._heuristic(neighbor_id, destination_id)
                    f_score = tentative_g + h_score

                    counter += 1
                    heapq.heappush(open_set, (f_score, counter, neighbor_id))

        return None  # No path found

    def _heuristic(self, node_id: str, goal_id: str) -> float:
        """Heuristic function for A* (estimates remaining distance)."""
        node = self.nodes.get(node_id)
        goal = self.nodes.get(goal_id)

        if not node or not goal:
            return 0.0

        # Simple Euclidean distance in degrees (rough approximation)
        # For proper implementation, convert to feet using local projection
        lat_diff = abs(node.latitude - goal.latitude)
        lon_diff = abs(node.longitude - goal.longitude)

        # Approximate conversion: 1 degree ~ 364,000 ft at equator
        # This is a rough heuristic - actual implementation should use proper projection
        return (lat_diff + lon_diff) * 364000.0

    def _reconstruct_route(
        self,
        origin_id: str,
        destination_id: str,
        came_from: dict[str, tuple[str, str]]
    ) -> TaxiRoute:
        """Reconstruct route from A* search results."""
        route = TaxiRoute(
            origin_node_id=origin_id,
            destination_node_id=destination_id
        )

        # Build path in reverse
        current = destination_id
        path_nodes = [current]
        path_segments = []

        while current in came_from:
            prev_node, segment_id = came_from[current]
            path_nodes.append(prev_node)
            path_segments.append(segment_id)
            current = prev_node

        # Reverse to get origin -> destination order
        path_nodes.reverse()
        path_segments.reverse()

        route.node_ids = path_nodes

        # Extract segment names and calculate distance
        for segment_id in path_segments:
            segment = self.segments.get(segment_id)
            if segment:
                route.segment_names.append(segment.name)
                route.total_distance_ft += segment.length_ft

                # Track runway crossings
                if segment.crosses_runway:
                    route.runway_crossings.append(segment.crosses_runway)

        # Identify hold-short points
        for node_id in path_nodes:
            node = self.nodes.get(node_id)
            if node and node.node_type == NodeType.HOLD_SHORT and node.runway:
                route.hold_short_points.append((node_id, node.runway))

        return route

    def update_aircraft_position(self, callsign: str, node_id: str) -> None:
        """Update tracked position of an aircraft.

        Used for conflict detection.
        """
        self._aircraft_positions[callsign] = node_id

    def remove_aircraft(self, callsign: str) -> None:
        """Remove aircraft from tracking (departed or at gate)."""
        self._aircraft_positions.pop(callsign, None)

    def check_route_conflicts(
        self,
        callsign: str,
        route: TaxiRoute,
        current_time: datetime
    ) -> list[TaxiConflict]:
        """Check for potential conflicts along a proposed route.

        Per 7110.65 3-7-4, ensure aircraft don't enter occupied areas.
        """
        conflicts = []

        for node_id in route.node_ids:
            for other_callsign, other_node in self._aircraft_positions.items():
                if other_callsign == callsign:
                    continue

                if other_node == node_id:
                    conflicts.append(TaxiConflict(
                        callsign_1=callsign,
                        callsign_2=other_callsign,
                        location_node_id=node_id,
                        conflict_type="intersection",
                        estimated_time=current_time,
                        severity="warning"
                    ))

        return conflicts

    def get_hot_spots(self) -> list[TaxiwayNode]:
        """Get all designated hot spots in the network."""
        return [
            node for node in self.nodes.values()
            if node.node_type == NodeType.HOT_SPOT or node.hot_spot_id
        ]

    def get_runway_crossing_points(self, runway: str) -> list[TaxiwayNode]:
        """Get all crossing points for a specific runway."""
        return [
            node for node in self.nodes.values()
            if node.node_type == NodeType.RUNWAY_CROSSING and node.runway == runway
        ]

    def find_fuel_optimal_route(
        self,
        origin_id: str,
        destination_id: str,
        aircraft_type: str,
        wingspan_ft: float = 0.0,
        avoid_runways: Optional[list[str]] = None
    ) -> Optional[TaxiRoute]:
        """Find fuel-optimal taxi route using A* with fuel cost.

        Similar to find_route but optimizes for minimum fuel burn
        rather than distance.

        Args:
            origin_id: Starting node ID
            destination_id: Destination node ID
            aircraft_type: ICAO aircraft type for fuel calculation
            wingspan_ft: Aircraft wingspan for restriction checking
            avoid_runways: List of runway designators to avoid crossing

        Returns:
            TaxiRoute if path found, None otherwise
        """
        if origin_id not in self.nodes or destination_id not in self.nodes:
            return None

        avoid_runways = avoid_runways or []

        # A* with fuel cost instead of distance
        counter = 0
        open_set: list[tuple[float, int, str]] = [(0.0, counter, origin_id)]

        came_from: dict[str, tuple[str, str]] = {}
        g_score: dict[str, float] = {origin_id: 0.0}

        while open_set:
            _, _, current = heapq.heappop(open_set)

            if current == destination_id:
                return self._reconstruct_fuel_route(
                    origin_id, destination_id, came_from, aircraft_type, wingspan_ft
                )

            for neighbor_id, segment in self.get_neighbors(current):
                if segment.crosses_runway and segment.crosses_runway in avoid_runways:
                    continue

                # Use fuel cost instead of distance
                fuel_cost = segment.get_fuel_cost(aircraft_type, wingspan_ft)
                if fuel_cost == float('inf'):
                    continue

                tentative_g = g_score[current] + fuel_cost

                if neighbor_id not in g_score or tentative_g < g_score[neighbor_id]:
                    came_from[neighbor_id] = (current, segment.id)
                    g_score[neighbor_id] = tentative_g

                    # Heuristic based on straight-line distance fuel estimate
                    h_score = self._fuel_heuristic(
                        neighbor_id, destination_id, aircraft_type
                    )
                    f_score = tentative_g + h_score

                    counter += 1
                    heapq.heappush(open_set, (f_score, counter, neighbor_id))

        return None

    def _fuel_heuristic(
        self,
        node_id: str,
        goal_id: str,
        aircraft_type: str
    ) -> float:
        """Fuel-based heuristic for A*.

        Estimates fuel to reach goal based on straight-line distance.
        """
        node = self.nodes.get(node_id)
        goal = self.nodes.get(goal_id)

        if not node or not goal:
            return 0.0

        # Simple Euclidean distance in degrees
        lat_diff = abs(node.latitude - goal.latitude)
        lon_diff = abs(node.longitude - goal.longitude)

        # Convert to approximate feet
        distance_ft = (lat_diff + lon_diff) * 364000.0

        # Estimate fuel at typical taxi speed and rate
        fuel_rates = {
            "CRJ2": 400, "E175": 480, "A320": 700, "B738": 700,
            "B772": 1600, "A388": 2500
        }
        fuel_rate = fuel_rates.get(aircraft_type, 800.0)

        speed_fps = 15.0 * 1.68781
        time_hours = (distance_ft / speed_fps) / 3600

        return fuel_rate * time_hours

    def _reconstruct_fuel_route(
        self,
        origin_id: str,
        destination_id: str,
        came_from: dict[str, tuple[str, str]],
        aircraft_type: str,
        wingspan_ft: float
    ) -> TaxiRoute:
        """Reconstruct route and include fuel cost."""
        route = TaxiRoute(
            origin_node_id=origin_id,
            destination_node_id=destination_id
        )

        current = destination_id
        path_nodes = [current]
        path_segments = []

        while current in came_from:
            prev_node, segment_id = came_from[current]
            path_nodes.append(prev_node)
            path_segments.append(segment_id)
            current = prev_node

        path_nodes.reverse()
        path_segments.reverse()

        route.node_ids = path_nodes

        total_fuel = 0.0
        for segment_id in path_segments:
            segment = self.segments.get(segment_id)
            if segment:
                route.segment_names.append(segment.name)
                route.total_distance_ft += segment.length_ft
                total_fuel += segment.get_fuel_cost(aircraft_type, wingspan_ft)

                if segment.crosses_runway:
                    route.runway_crossings.append(segment.crosses_runway)

        for node_id in path_nodes:
            node = self.nodes.get(node_id)
            if node and node.node_type == NodeType.HOLD_SHORT and node.runway:
                route.hold_short_points.append((node_id, node.runway))

        return route


def create_sample_network(airport_icao: str = "KJFK") -> TaxiwayNetwork:
    """Create a sample taxiway network for testing.

    This is a simplified representation - production would load from
    airport data files (e.g., FAA 28-day cycle or OpenStreetMap).
    """
    network = TaxiwayNetwork(airport_icao)

    # Sample nodes for JFK-like layout
    nodes = [
        # Gates (Terminal 4 area)
        TaxiwayNode("GATE_B20", NodeType.GATE, "Gate B20", gate="B20"),
        TaxiwayNode("GATE_B22", NodeType.GATE, "Gate B22", gate="B22"),

        # Ramp spots
        TaxiwayNode("SPOT_B", NodeType.SPOT, "Spot B"),

        # Taxiway intersections
        TaxiwayNode("TWY_K_B", NodeType.INTERSECTION, "K/B"),
        TaxiwayNode("TWY_K_M", NodeType.INTERSECTION, "K/M"),
        TaxiwayNode("TWY_M_A", NodeType.INTERSECTION, "M/A"),

        # Hold-short lines
        TaxiwayNode("HS_4R_K", NodeType.HOLD_SHORT, "Hold Short 4R at K", runway="4R"),
        TaxiwayNode("HS_13L_M", NodeType.HOLD_SHORT, "Hold Short 13L at M", runway="13L"),

        # Runway entries
        TaxiwayNode("RWY_13L_M", NodeType.RUNWAY_ENTRY, "Runway 13L via M", runway="13L"),
        TaxiwayNode("RWY_4R_K", NodeType.RUNWAY_ENTRY, "Runway 4R via K", runway="4R"),

        # Runway crossing
        TaxiwayNode("CROSS_4R_A", NodeType.RUNWAY_CROSSING, "Cross 4R at A", runway="4R"),

        # Hot spot
        TaxiwayNode("HS1_KM", NodeType.HOT_SPOT, "Hot Spot 1 K/M", hot_spot_id="HS1"),
    ]

    for node in nodes:
        network.add_node(node)

    # Sample segments
    segments = [
        # Gate to spot
        TaxiwaySegment("SEG_B20_SPOT", "RAMP", "GATE_B20", "SPOT_B", length_ft=200),
        TaxiwaySegment("SEG_B22_SPOT", "RAMP", "GATE_B22", "SPOT_B", length_ft=180),

        # Spot to taxiway
        TaxiwaySegment("SEG_SPOT_K", "K", "SPOT_B", "TWY_K_B", length_ft=300),

        # Taxiway K
        TaxiwaySegment("SEG_K_KM", "K", "TWY_K_B", "TWY_K_M", length_ft=1500),
        TaxiwaySegment("SEG_K_HS4R", "K", "TWY_K_M", "HS_4R_K", length_ft=800),
        TaxiwaySegment("SEG_K_4R", "K", "HS_4R_K", "RWY_4R_K", length_ft=100),

        # Taxiway M
        TaxiwaySegment("SEG_M_KM", "M", "TWY_K_M", "TWY_M_A", length_ft=2000),
        TaxiwaySegment("SEG_M_HS13L", "M", "TWY_M_A", "HS_13L_M", length_ft=500),
        TaxiwaySegment("SEG_M_13L", "M", "HS_13L_M", "RWY_13L_M", length_ft=100),

        # Taxiway A with runway crossing
        TaxiwaySegment(
            "SEG_A_CROSS", "A", "TWY_M_A", "CROSS_4R_A",
            length_ft=1200, crosses_runway="4R"
        ),
    ]

    for segment in segments:
        network.add_segment(segment)

    return network
