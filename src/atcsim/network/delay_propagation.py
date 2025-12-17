"""
Delay Propagation Network.

Models how flight delays cascade through the air traffic network.
Based on empirical research showing delays propagate with:
- ~60% probability to next flight leg (same aircraft)
- ~30% probability to connecting flights
- Amplification during peak hours
- Damping overnight

References:
- "Propagation of Airspace Congestion" (Beatty et al., 1999)
- "Delay Propagation in the US Air Transportation Network" (Fleurquin et al., 2013)
- "Network Analysis of Delay Propagation" (Wong & Tsai, 2012)

TLA+ Correspondence:
    specs/tla/DelayPropagation.tla - DelayBoundedness property
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from collections import defaultdict
from uuid import uuid4

try:
    import networkx as nx
    NETWORKX_AVAILABLE = True
except ImportError:
    NETWORKX_AVAILABLE = False
    nx = None


logger = logging.getLogger(__name__)


# =============================================================================
# Delay Types
# =============================================================================

class DelayType(Enum):
    """Types of flight delays."""

    # Primary causes
    WEATHER = auto()            # Weather-related
    MECHANICAL = auto()         # Aircraft mechanical issue
    CREW = auto()               # Crew availability/duty time
    ATC = auto()                # Air traffic control restrictions
    SECURITY = auto()           # Security-related
    PASSENGER = auto()          # Late passengers/connections

    # Propagation types
    AIRCRAFT_ROTATION = auto()  # Late inbound aircraft
    CREW_CONNECTION = auto()    # Crew from delayed flight
    PASSENGER_CONNECTION = auto()  # Connecting passengers
    GATE_CONFLICT = auto()      # Gate not available
    SLOT_MISS = auto()          # Missed departure slot

    # System-level
    GROUND_STOP = auto()        # Airport ground stop
    GDP = auto()                # Ground delay program
    AIRSPACE = auto()           # Airspace congestion


# =============================================================================
# Delay Data Structures
# =============================================================================

@dataclass
class Delay:
    """
    A delay event in the network.

    Represents an initial delay that may propagate to other flights.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    flight_id: str = ""
    callsign: str = ""
    origin: str = ""
    destination: str = ""
    delay_type: DelayType = DelayType.WEATHER
    delay_minutes: int = 0
    scheduled_departure: Optional[datetime] = None
    actual_departure: Optional[datetime] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_primary: bool = True  # True if this is the root cause

    @property
    def severity(self) -> str:
        """Categorize delay severity."""
        if self.delay_minutes < 15:
            return "MINOR"
        elif self.delay_minutes < 30:
            return "MODERATE"
        elif self.delay_minutes < 60:
            return "SIGNIFICANT"
        else:
            return "SEVERE"


@dataclass
class PropagatedDelay:
    """
    A delay that propagated from another flight.

    Tracks the source of the delay and propagation path.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    flight_id: str = ""
    callsign: str = ""
    origin: str = ""
    destination: str = ""
    delay_minutes: int = 0
    probability: float = 1.0    # Probability this delay occurs
    source_delay_id: str = ""   # ID of the causing delay
    propagation_type: DelayType = DelayType.AIRCRAFT_ROTATION
    depth: int = 1              # Propagation depth (hops from source)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class PropagationPath:
    """
    Path of delay propagation through the network.

    Tracks how a delay cascaded from source to affected flight.
    """

    source_delay_id: str
    delays: List[str] = field(default_factory=list)  # Delay IDs in path
    total_delay_minutes: int = 0
    affected_flights: int = 0
    affected_passengers: int = 0


@dataclass
class FlightConnection:
    """
    Connection between two flights for delay propagation.

    Types:
    - Aircraft rotation (same aircraft, next leg)
    - Crew connection (crew moving between flights)
    - Passenger connection (passengers connecting)
    """

    from_flight_id: str
    to_flight_id: str
    connection_type: str  # "aircraft", "crew", "passenger"
    minimum_connect_time: int = 0  # Minutes
    passenger_count: int = 0  # For passenger connections
    is_crew_critical: bool = False  # Crew required for departure


# =============================================================================
# Delay Propagation Network
# =============================================================================

class DelayPropagationNetwork:
    """
    Models delay cascades across the air traffic network.

    Uses a graph structure to track flight connections and simulate
    how delays propagate through aircraft rotations, crew connections,
    and passenger connections.

    Features:
    - Probabilistic propagation modeling
    - Time-of-day amplification factors
    - Hub airport multiplier effects
    - Recovery time modeling
    """

    # Propagation probabilities (from research)
    AIRCRAFT_ROTATION_PROB = 0.60    # 60% to next leg
    CREW_CONNECTION_PROB = 0.40      # 40% if crew from delayed flight
    PASSENGER_CONNECTION_PROB = 0.30  # 30% to connecting flights
    GATE_CONFLICT_PROB = 0.20        # 20% if gate conflict

    # Delay decay factors
    DELAY_DECAY_RATE = 0.15  # 15% delay reduction per hop
    MIN_PROPAGATED_DELAY = 5  # Minimum delay to propagate (minutes)

    # Time-of-day factors
    PEAK_HOURS = {6, 7, 8, 9, 17, 18, 19, 20}  # Peak traffic hours
    PEAK_AMPLIFICATION = 1.3   # 30% more propagation during peaks
    NIGHT_DAMPING = 0.5        # 50% less propagation at night (22-05)
    NIGHT_HOURS = {22, 23, 0, 1, 2, 3, 4, 5}

    def __init__(self):
        """Initialize the delay propagation network."""
        # Graph structure (if networkx available)
        if NETWORKX_AVAILABLE:
            self._graph: nx.DiGraph = nx.DiGraph()
        else:
            self._graph = None

        # Alternative adjacency list if no networkx
        self._connections: Dict[str, List[FlightConnection]] = defaultdict(list)

        # Tracking
        self._delays: Dict[str, Delay] = {}
        self._propagated_delays: Dict[str, PropagatedDelay] = {}
        self._propagation_paths: Dict[str, PropagationPath] = {}

        # Metrics
        self._total_delay_minutes = 0
        self._total_propagated_minutes = 0
        self._cascade_count = 0

        # Hub airports (higher propagation multiplier)
        self._hub_airports: Set[str] = {
            "KATL", "KLAX", "KORD", "KDFW", "KDEN",
            "KJFK", "KSFO", "KMSP", "KDTW", "KBOS",
        }

    # -------------------------------------------------------------------------
    # Graph Construction
    # -------------------------------------------------------------------------

    def add_flight_connection(self, connection: FlightConnection) -> None:
        """Add a connection between flights."""
        self._connections[connection.from_flight_id].append(connection)

        if NETWORKX_AVAILABLE and self._graph is not None:
            self._graph.add_edge(
                connection.from_flight_id,
                connection.to_flight_id,
                connection_type=connection.connection_type,
                min_connect_time=connection.minimum_connect_time,
                passenger_count=connection.passenger_count,
            )

    def add_aircraft_rotation(
        self,
        from_flight_id: str,
        to_flight_id: str,
        turnaround_time: int = 45,
    ) -> None:
        """Add aircraft rotation connection (same aircraft, next leg)."""
        self.add_flight_connection(FlightConnection(
            from_flight_id=from_flight_id,
            to_flight_id=to_flight_id,
            connection_type="aircraft",
            minimum_connect_time=turnaround_time,
        ))

    def add_crew_connection(
        self,
        from_flight_id: str,
        to_flight_id: str,
        min_connect_time: int = 30,
        is_critical: bool = True,
    ) -> None:
        """Add crew connection (crew needed for next flight)."""
        self.add_flight_connection(FlightConnection(
            from_flight_id=from_flight_id,
            to_flight_id=to_flight_id,
            connection_type="crew",
            minimum_connect_time=min_connect_time,
            is_crew_critical=is_critical,
        ))

    def add_passenger_connection(
        self,
        from_flight_id: str,
        to_flight_id: str,
        passenger_count: int,
        min_connect_time: int = 60,
    ) -> None:
        """Add passenger connection."""
        self.add_flight_connection(FlightConnection(
            from_flight_id=from_flight_id,
            to_flight_id=to_flight_id,
            connection_type="passenger",
            minimum_connect_time=min_connect_time,
            passenger_count=passenger_count,
        ))

    # -------------------------------------------------------------------------
    # Delay Recording
    # -------------------------------------------------------------------------

    def record_delay(self, delay: Delay) -> None:
        """Record a primary delay in the network."""
        self._delays[delay.id] = delay
        self._total_delay_minutes += delay.delay_minutes
        logger.info(
            f"Recorded delay: {delay.callsign} {delay.delay_minutes}min "
            f"({delay.delay_type.name}) at {delay.origin}"
        )

    # -------------------------------------------------------------------------
    # Cascade Simulation
    # -------------------------------------------------------------------------

    def simulate_cascade(
        self,
        initial_delay: Delay,
        time_horizon: timedelta = timedelta(hours=24),
        probability_threshold: float = 0.05,
    ) -> List[PropagatedDelay]:
        """
        Simulate delay cascade through the network.

        Uses breadth-first propagation with probabilistic modeling.

        Args:
            initial_delay: The primary delay event
            time_horizon: How far into the future to simulate
            probability_threshold: Stop propagating below this probability

        Returns:
            List of propagated delays
        """
        self.record_delay(initial_delay)
        cascaded: List[PropagatedDelay] = []
        queue: List[Tuple[str, Delay, float, int]] = [
            (initial_delay.flight_id, initial_delay, 1.0, 0)
        ]
        visited: Set[str] = {initial_delay.flight_id}

        while queue:
            flight_id, source_delay, prob, depth = queue.pop(0)

            # Get downstream connections
            downstream = self._connections.get(flight_id, [])

            for connection in downstream:
                if connection.to_flight_id in visited:
                    continue

                # Calculate propagation probability
                prop_prob = self._calculate_propagation_probability(
                    connection=connection,
                    source_delay=source_delay,
                    current_prob=prob,
                )

                if prop_prob < probability_threshold:
                    continue

                # Calculate propagated delay amount
                propagated_minutes = self._calculate_propagated_delay(
                    source_delay=source_delay,
                    connection=connection,
                    depth=depth + 1,
                )

                if propagated_minutes < self.MIN_PROPAGATED_DELAY:
                    continue

                # Create propagated delay
                prop_delay = PropagatedDelay(
                    flight_id=connection.to_flight_id,
                    callsign=f"PROP_{connection.to_flight_id[:6]}",
                    delay_minutes=propagated_minutes,
                    probability=prop_prob,
                    source_delay_id=source_delay.id,
                    propagation_type=self._get_propagation_type(connection),
                    depth=depth + 1,
                )

                cascaded.append(prop_delay)
                self._propagated_delays[prop_delay.id] = prop_delay
                self._total_propagated_minutes += propagated_minutes

                # Continue propagation
                visited.add(connection.to_flight_id)

                # Create synthetic delay for further propagation
                synthetic_delay = Delay(
                    flight_id=connection.to_flight_id,
                    delay_minutes=propagated_minutes,
                    delay_type=prop_delay.propagation_type,
                    is_primary=False,
                )

                queue.append((
                    connection.to_flight_id,
                    synthetic_delay,
                    prop_prob,
                    depth + 1,
                ))

        self._cascade_count += 1
        logger.info(
            f"Cascade simulation complete: {len(cascaded)} propagated delays, "
            f"{sum(d.delay_minutes for d in cascaded)} total minutes"
        )

        return cascaded

    def _calculate_propagation_probability(
        self,
        connection: FlightConnection,
        source_delay: Delay,
        current_prob: float,
    ) -> float:
        """Calculate probability of delay propagating through connection."""
        # Base probability by connection type
        if connection.connection_type == "aircraft":
            base_prob = self.AIRCRAFT_ROTATION_PROB
        elif connection.connection_type == "crew":
            base_prob = self.CREW_CONNECTION_PROB
            if connection.is_crew_critical:
                base_prob = min(base_prob * 1.5, 0.9)  # Higher if critical
        elif connection.connection_type == "passenger":
            base_prob = self.PASSENGER_CONNECTION_PROB
            # Scale by passenger count
            if connection.passenger_count > 50:
                base_prob *= 1.2
            elif connection.passenger_count < 10:
                base_prob *= 0.5
        else:
            base_prob = 0.2

        # Apply time-of-day factor
        hour = source_delay.timestamp.hour
        if hour in self.PEAK_HOURS:
            base_prob *= self.PEAK_AMPLIFICATION
        elif hour in self.NIGHT_HOURS:
            base_prob *= self.NIGHT_DAMPING

        # Combine with current chain probability
        return min(current_prob * base_prob, 1.0)

    def _calculate_propagated_delay(
        self,
        source_delay: Delay,
        connection: FlightConnection,
        depth: int,
    ) -> int:
        """Calculate delay amount that propagates."""
        base_delay = source_delay.delay_minutes

        # Apply decay based on depth
        decay_factor = (1 - self.DELAY_DECAY_RATE) ** depth
        propagated = base_delay * decay_factor

        # Subtract minimum connection time buffer
        buffer = max(0, connection.minimum_connect_time - 30)  # 30 min is typical
        propagated = max(0, propagated - buffer)

        # For aircraft rotations, less delay is absorbed
        if connection.connection_type == "aircraft":
            propagated *= 1.2  # Aircraft delays propagate more fully

        return int(propagated)

    def _get_propagation_type(self, connection: FlightConnection) -> DelayType:
        """Map connection type to delay type."""
        mapping = {
            "aircraft": DelayType.AIRCRAFT_ROTATION,
            "crew": DelayType.CREW_CONNECTION,
            "passenger": DelayType.PASSENGER_CONNECTION,
        }
        return mapping.get(connection.connection_type, DelayType.AIRCRAFT_ROTATION)

    # -------------------------------------------------------------------------
    # Analysis
    # -------------------------------------------------------------------------

    def get_downstream_flights(self, flight_id: str) -> List[str]:
        """Get all flights downstream of a given flight."""
        downstream = []
        connections = self._connections.get(flight_id, [])
        for conn in connections:
            downstream.append(conn.to_flight_id)
        return downstream

    def get_propagation_path(
        self,
        source_flight_id: str,
        target_flight_id: str,
    ) -> Optional[List[str]]:
        """Find propagation path between two flights."""
        if not NETWORKX_AVAILABLE or self._graph is None:
            return None

        try:
            path = nx.shortest_path(
                self._graph,
                source_flight_id,
                target_flight_id,
            )
            return path
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None

    def calculate_delay_amplification(self) -> float:
        """
        Calculate delay amplification factor.

        Ratio of total delays (propagated) to primary delays.
        """
        if self._total_delay_minutes == 0:
            return 0.0

        total = self._total_delay_minutes + self._total_propagated_minutes
        return total / self._total_delay_minutes

    def find_bottleneck_airports(
        self,
        top_n: int = 10,
    ) -> List[Tuple[str, int]]:
        """
        Find airports that cause the most delay propagation.

        Args:
            top_n: Number of airports to return

        Returns:
            List of (airport_code, total_propagated_delay) tuples
        """
        airport_delays: Dict[str, int] = defaultdict(int)

        for delay in self._delays.values():
            airport_delays[delay.origin] += delay.delay_minutes

        for prop in self._propagated_delays.values():
            airport_delays[prop.origin] += prop.delay_minutes

        sorted_airports = sorted(
            airport_delays.items(),
            key=lambda x: -x[1],
        )

        return sorted_airports[:top_n]

    def get_metrics(self) -> Dict[str, Any]:
        """Get network metrics."""
        return {
            "total_primary_delays": len(self._delays),
            "total_propagated_delays": len(self._propagated_delays),
            "total_primary_minutes": self._total_delay_minutes,
            "total_propagated_minutes": self._total_propagated_minutes,
            "amplification_factor": self.calculate_delay_amplification(),
            "cascade_simulations": self._cascade_count,
            "connection_count": sum(len(c) for c in self._connections.values()),
        }


# =============================================================================
# Cascade Simulator (Standalone)
# =============================================================================

class CascadeSimulator:
    """
    Standalone cascade simulator for what-if analysis.

    Allows simulating the impact of delays without modifying
    the main network state.
    """

    def __init__(self, network: DelayPropagationNetwork):
        """
        Initialize with a reference network.

        Args:
            network: The delay propagation network to simulate on
        """
        self.network = network

    def simulate_what_if(
        self,
        flight_id: str,
        delay_minutes: int,
        delay_type: DelayType = DelayType.WEATHER,
    ) -> Dict[str, Any]:
        """
        Simulate what-if scenario for a delay.

        Args:
            flight_id: Flight to delay
            delay_minutes: Delay amount in minutes
            delay_type: Type of delay

        Returns:
            Simulation results including cascaded delays and metrics
        """
        # Create hypothetical delay
        delay = Delay(
            flight_id=flight_id,
            callsign=f"HYPO_{flight_id[:6]}",
            delay_minutes=delay_minutes,
            delay_type=delay_type,
        )

        # Create isolated network for simulation
        sim_network = DelayPropagationNetwork()
        sim_network._connections = self.network._connections.copy()

        # Run simulation
        cascaded = sim_network.simulate_cascade(delay)

        return {
            "initial_delay_minutes": delay_minutes,
            "cascaded_flights": len(cascaded),
            "total_propagated_minutes": sum(d.delay_minutes for d in cascaded),
            "max_depth": max((d.depth for d in cascaded), default=0),
            "cascaded_delays": cascaded,
            "amplification": (
                (delay_minutes + sum(d.delay_minutes for d in cascaded)) / delay_minutes
                if delay_minutes > 0 else 0
            ),
        }

    def simulate_multiple_delays(
        self,
        delays: List[Tuple[str, int, DelayType]],
    ) -> Dict[str, Any]:
        """
        Simulate multiple simultaneous delays.

        Args:
            delays: List of (flight_id, delay_minutes, delay_type) tuples

        Returns:
            Combined simulation results
        """
        all_cascaded: List[PropagatedDelay] = []
        total_initial = 0

        sim_network = DelayPropagationNetwork()
        sim_network._connections = self.network._connections.copy()

        for flight_id, minutes, dtype in delays:
            delay = Delay(
                flight_id=flight_id,
                delay_minutes=minutes,
                delay_type=dtype,
            )
            total_initial += minutes
            cascaded = sim_network.simulate_cascade(delay)
            all_cascaded.extend(cascaded)

        return {
            "initial_delays_count": len(delays),
            "initial_delay_minutes": total_initial,
            "cascaded_flights": len(all_cascaded),
            "total_propagated_minutes": sum(d.delay_minutes for d in all_cascaded),
            "amplification": (
                (total_initial + sum(d.delay_minutes for d in all_cascaded)) / total_initial
                if total_initial > 0 else 0
            ),
        }


# =============================================================================
# Factory Functions
# =============================================================================

def create_delay_network() -> DelayPropagationNetwork:
    """Create a new delay propagation network."""
    return DelayPropagationNetwork()


def create_sample_network() -> DelayPropagationNetwork:
    """
    Create a sample network for testing.

    Models a simple hub-and-spoke with connections.
    """
    network = DelayPropagationNetwork()

    # Create sample aircraft rotations (hub: ORD)
    # DL100: ATL -> ORD -> LAX
    network.add_aircraft_rotation("DL100_ATL_ORD", "DL101_ORD_LAX", 45)
    # DL102: ORD -> ATL (return)
    network.add_aircraft_rotation("DL101_ORD_LAX", "DL102_LAX_ORD", 45)

    # AA flights
    network.add_aircraft_rotation("AA200_DFW_ORD", "AA201_ORD_JFK", 50)
    network.add_aircraft_rotation("AA201_ORD_JFK", "AA202_JFK_DFW", 50)

    # Passenger connections at ORD
    network.add_passenger_connection("DL100_ATL_ORD", "AA201_ORD_JFK", 25, 90)
    network.add_passenger_connection("AA200_DFW_ORD", "DL101_ORD_LAX", 15, 75)

    # Crew connection
    network.add_crew_connection("DL100_ATL_ORD", "DL101_ORD_LAX", 30, True)

    return network
