"""
Unified Congestion Monitoring System.

Aggregates congestion metrics from multiple sources:
- Runway occupancy and capacity
- Airport arrival/departure rates
- Gate availability
- Queue depths
- Network-wide delay propagation

Provides real-time congestion assessment for:
- Dispatch decisions
- Flow control triggers
- TUI display
- Ground stop recommendations

References:
- FAA 7110.65 Chapter 5-4: Traffic Management
- AC 90-115A: Traffic Flow Management
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Optional, Dict, List, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.atc.sequencing import DepartureSequencer, ArrivalSequencer
    from atcsim.entities.airport import Airport
    from atcsim.entities.aircraft import Aircraft

logger = logging.getLogger(__name__)


class CongestionLevel(Enum):
    """Congestion severity levels."""

    GREEN = auto()      # Normal operations (< 50%)
    YELLOW = auto()     # Moderate congestion (50-75%)
    ORANGE = auto()     # Heavy congestion (75-90%)
    RED = auto()        # Severe congestion (> 90%)
    GROUND_STOP = auto()  # Ground stop in effect


@dataclass
class RunwayCongestion:
    """Congestion metrics for a single runway."""

    runway: str

    # Current state
    is_occupied: bool = False
    occupant_callsign: Optional[str] = None
    occupancy_seconds: float = 0.0

    # Queue metrics
    departure_queue_depth: int = 0
    arrival_queue_depth: int = 0

    # Rate metrics (operations per hour)
    current_departure_rate: float = 0.0
    current_arrival_rate: float = 0.0
    max_departure_rate: int = 30
    max_arrival_rate: int = 30

    # Delays
    avg_departure_delay_sec: float = 0.0
    avg_arrival_delay_sec: float = 0.0

    # Timing
    last_departure_time: Optional[datetime] = None
    last_arrival_time: Optional[datetime] = None

    @property
    def departure_utilization(self) -> float:
        """Departure rate utilization (0.0 to 1.0)."""
        if self.max_departure_rate == 0:
            return 0.0
        return min(1.0, self.current_departure_rate / self.max_departure_rate)

    @property
    def arrival_utilization(self) -> float:
        """Arrival rate utilization (0.0 to 1.0)."""
        if self.max_arrival_rate == 0:
            return 0.0
        return min(1.0, self.current_arrival_rate / self.max_arrival_rate)

    @property
    def total_queue_depth(self) -> int:
        """Total aircraft in queue."""
        return self.departure_queue_depth + self.arrival_queue_depth

    @property
    def estimated_wait_minutes(self) -> float:
        """Estimated wait time for new departure."""
        # Rough estimate: 2 minutes per aircraft in queue
        return self.departure_queue_depth * 2.0

    @property
    def congestion_level(self) -> CongestionLevel:
        """Get congestion level for this runway."""
        util = max(self.departure_utilization, self.arrival_utilization)
        if util >= 0.98:
            return CongestionLevel.RED
        elif util >= 0.85:
            return CongestionLevel.ORANGE
        elif util >= 0.70:
            return CongestionLevel.YELLOW
        return CongestionLevel.GREEN


@dataclass
class AirportCongestion:
    """Congestion metrics for an airport."""

    icao: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Runway metrics
    runways: Dict[str, RunwayCongestion] = field(default_factory=dict)
    active_runways: int = 0
    total_runways: int = 0

    # Gate metrics
    gates_available: int = 0
    gates_total: int = 0
    gates_in_use: int = 0

    # Queue metrics (aggregate)
    total_departure_queue: int = 0
    total_arrival_queue: int = 0
    holding_pattern_count: int = 0

    # Rate metrics (aggregate, operations per hour)
    current_arrival_rate: float = 0.0
    current_departure_rate: float = 0.0
    max_arrival_rate: int = 60
    max_departure_rate: int = 60

    # Delay metrics
    avg_departure_delay_min: float = 0.0
    avg_arrival_delay_min: float = 0.0
    max_departure_delay_min: float = 0.0
    max_arrival_delay_min: float = 0.0

    # Flow control status
    ground_stop_active: bool = False
    ground_stop_reason: Optional[str] = None
    ground_delay_program_active: bool = False
    gdp_delay_minutes: int = 0
    miles_in_trail: Optional[int] = None
    minutes_in_trail: Optional[int] = None

    @property
    def arrival_utilization(self) -> float:
        """Airport-wide arrival utilization."""
        if self.max_arrival_rate == 0:
            return 0.0
        return min(1.0, self.current_arrival_rate / self.max_arrival_rate)

    @property
    def departure_utilization(self) -> float:
        """Airport-wide departure utilization."""
        if self.max_departure_rate == 0:
            return 0.0
        return min(1.0, self.current_departure_rate / self.max_departure_rate)

    @property
    def gate_utilization(self) -> float:
        """Gate utilization (0.0 to 1.0)."""
        if self.gates_total == 0:
            return 0.0
        return self.gates_in_use / self.gates_total

    @property
    def overall_utilization(self) -> float:
        """Overall airport utilization (weighted average)."""
        # Weight: arrivals 40%, departures 40%, gates 20%
        return (
            self.arrival_utilization * 0.4 +
            self.departure_utilization * 0.4 +
            self.gate_utilization * 0.2
        )

    @property
    def congestion_level(self) -> CongestionLevel:
        """Get overall congestion level."""
        if self.ground_stop_active:
            return CongestionLevel.GROUND_STOP

        util = self.overall_utilization
        if util >= 0.95:
            return CongestionLevel.RED
        elif util >= 0.85:
            return CongestionLevel.ORANGE
        elif util >= 0.70:
            return CongestionLevel.YELLOW
        return CongestionLevel.GREEN

    @property
    def total_queue_depth(self) -> int:
        """Total aircraft in all queues."""
        return self.total_departure_queue + self.total_arrival_queue + self.holding_pattern_count

    def can_accept_arrival(self) -> tuple[bool, str]:
        """Check if airport can accept new arrival."""
        if self.ground_stop_active:
            return False, f"Ground stop: {self.ground_stop_reason}"
        if self.gates_available == 0:
            return False, "No gates available"
        if self.arrival_utilization >= 0.98:
            return False, "Arrival capacity exceeded"
        return True, "OK"

    def can_accept_departure(self) -> tuple[bool, str]:
        """Check if airport can release departure."""
        if self.departure_utilization >= 0.98:
            return False, "Departure capacity exceeded"
        return True, "OK"


@dataclass
class NetworkCongestion:
    """Network-wide congestion metrics."""

    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Airport congestion
    airports: Dict[str, AirportCongestion] = field(default_factory=dict)

    # Network metrics
    total_aircraft_airborne: int = 0
    total_aircraft_ground: int = 0
    total_holding: int = 0

    # Congestion wave tracking
    congestion_wave_active: bool = False
    wave_origin: Optional[str] = None
    wave_affected_airports: List[str] = field(default_factory=list)

    # System-wide delays
    system_avg_delay_min: float = 0.0
    airports_at_capacity: int = 0
    airports_ground_stopped: int = 0

    @property
    def most_congested_airport(self) -> Optional[str]:
        """Get ICAO of most congested airport."""
        if not self.airports:
            return None
        return max(
            self.airports.keys(),
            key=lambda icao: self.airports[icao].overall_utilization
        )

    def get_route_congestion(
        self,
        origin: str,
        destination: str,
    ) -> tuple[float, str]:
        """
        Get congestion assessment for a route.

        Returns:
            Tuple of (delay_factor, reason)
            delay_factor: 1.0 = normal, 2.0 = double delays, etc.
        """
        dest_cong = self.airports.get(destination)
        if not dest_cong:
            return 1.0, "No data for destination"

        if dest_cong.ground_stop_active:
            return float('inf'), f"Ground stop at {destination}"

        if dest_cong.congestion_level == CongestionLevel.RED:
            return 3.0, f"Severe congestion at {destination}"
        elif dest_cong.congestion_level == CongestionLevel.ORANGE:
            return 2.0, f"Heavy congestion at {destination}"
        elif dest_cong.congestion_level == CongestionLevel.YELLOW:
            return 1.5, f"Moderate congestion at {destination}"

        return 1.0, "Normal operations"


class CongestionMonitor:
    """
    Unified congestion monitoring service.

    Aggregates data from multiple sources to provide
    real-time congestion assessment.
    """

    # Thresholds for flow control
    GDP_THRESHOLD = 0.85      # 85% utilization triggers GDP
    GROUND_STOP_THRESHOLD = 0.95  # 95% triggers ground stop recommendation
    MIT_THRESHOLD = 0.75      # 75% triggers miles-in-trail

    # Update intervals
    RATE_CALCULATION_WINDOW_SEC = 3600  # 1 hour for rate calculations

    def __init__(self):
        """Initialize congestion monitor."""
        self._airport_data: Dict[str, AirportCongestion] = {}
        self._network_data = NetworkCongestion()

        # Historical data for rate calculations
        self._departure_history: Dict[str, List[datetime]] = {}
        self._arrival_history: Dict[str, List[datetime]] = {}

        # Connected sequencers
        self._departure_sequencers: Dict[str, "DepartureSequencer"] = {}
        self._arrival_sequencers: Dict[str, "ArrivalSequencer"] = {}

        # Statistics
        self._updates = 0
        self._ground_stops_triggered = 0
        self._gdp_triggered = 0

    def register_departure_sequencer(
        self,
        icao: str,
        sequencer: "DepartureSequencer",
    ) -> None:
        """Register a departure sequencer for an airport."""
        self._departure_sequencers[icao] = sequencer
        logger.info(f"CongestionMonitor: Registered departure sequencer for {icao}")

    def register_arrival_sequencer(
        self,
        icao: str,
        sequencer: "ArrivalSequencer",
    ) -> None:
        """Register an arrival sequencer for an airport."""
        self._arrival_sequencers[icao] = sequencer
        logger.info(f"CongestionMonitor: Registered arrival sequencer for {icao}")

    def update(
        self,
        airports: Optional[Dict[str, "Airport"]] = None,
        aircraft_list: Optional[List["Aircraft"]] = None,
    ) -> NetworkCongestion:
        """
        Update congestion metrics from current state.

        Args:
            airports: Dict of airport ICAO -> Airport objects
            aircraft_list: List of all aircraft in simulation

        Returns:
            Updated NetworkCongestion snapshot
        """
        self._updates += 1
        now = datetime.now(timezone.utc)

        # Update network-level metrics
        self._network_data.timestamp = now

        if aircraft_list:
            self._update_aircraft_counts(aircraft_list)

        # Update per-airport metrics
        if airports:
            for icao, airport in airports.items():
                self._update_airport_metrics(icao, airport, aircraft_list or [])

        # Update from sequencers
        self._update_from_sequencers()

        # Calculate rates from history
        self._calculate_rates(now)

        # Update network summary
        self._update_network_summary()

        return self._network_data

    def _update_aircraft_counts(self, aircraft_list: List["Aircraft"]) -> None:
        """Update aircraft counts from list."""
        from atcsim.entities.aircraft import FlightPhase

        airborne = 0
        ground = 0
        holding = 0

        for ac in aircraft_list:
            if ac.phase == FlightPhase.HOLDING:
                holding += 1
                airborne += 1
            elif ac.phase.is_on_ground:
                ground += 1
            else:
                airborne += 1

        self._network_data.total_aircraft_airborne = airborne
        self._network_data.total_aircraft_ground = ground
        self._network_data.total_holding = holding

    def _update_airport_metrics(
        self,
        icao: str,
        airport: "Airport",
        aircraft_list: List["Aircraft"],
    ) -> None:
        """Update metrics for a single airport."""
        if icao not in self._airport_data:
            self._airport_data[icao] = AirportCongestion(icao=icao)

        cong = self._airport_data[icao]
        cong.timestamp = datetime.now(timezone.utc)

        # Update gate metrics if available
        if hasattr(airport, 'gates'):
            cong.gates_total = len(airport.gates)
            cong.gates_in_use = sum(1 for g in airport.gates.values() if g.occupied)
            cong.gates_available = cong.gates_total - cong.gates_in_use

        # Update runway metrics if available
        if hasattr(airport, 'runways'):
            cong.total_runways = len(airport.runways)
            # Count active runways (those with recent operations)
            cong.active_runways = len([
                r for r in cong.runways.values()
                if r.last_departure_time or r.last_arrival_time
            ])

        # Count aircraft at this airport
        dep_queue = 0
        arr_queue = 0
        holding = 0

        from atcsim.entities.aircraft import FlightPhase

        for ac in aircraft_list:
            # Check if aircraft is at this airport
            if hasattr(ac, 'destination') and ac.destination == icao:
                if ac.phase == FlightPhase.HOLDING:
                    holding += 1
                elif ac.phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
                    arr_queue += 1

            if hasattr(ac, 'origin') and ac.origin == icao:
                if ac.phase in (FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK,
                               FlightPhase.TAXI_OUT, FlightPhase.HOLDING_SHORT):
                    dep_queue += 1

        cong.total_departure_queue = dep_queue
        cong.total_arrival_queue = arr_queue
        cong.holding_pattern_count = holding

        # Store in network data
        self._network_data.airports[icao] = cong

    def _update_from_sequencers(self) -> None:
        """Update metrics from registered sequencers."""
        for icao, seq in self._departure_sequencers.items():
            if icao not in self._airport_data:
                self._airport_data[icao] = AirportCongestion(icao=icao)

            cong = self._airport_data[icao]

            # Get queue from sequencer
            if hasattr(seq, 'get_queue'):
                queue = seq.get_queue()
                cong.total_departure_queue = len(queue)

            # Get per-runway data if available
            if hasattr(seq, '_runway_capacity'):
                for rwy, cap in seq._runway_capacity.items():
                    if rwy not in cong.runways:
                        cong.runways[rwy] = RunwayCongestion(runway=rwy)

                    rwy_cong = cong.runways[rwy]
                    rwy_cong.max_departure_rate = cap.departure_rate
                    rwy_cong.max_arrival_rate = cap.arrival_rate
                    rwy_cong.last_departure_time = cap.last_departure_time
                    rwy_cong.last_arrival_time = cap.last_arrival_time

            # Get runway queue depths
            if hasattr(seq, '_sequences'):
                for rwy, entries in seq._sequences.items():
                    if rwy not in cong.runways:
                        cong.runways[rwy] = RunwayCongestion(runway=rwy)
                    cong.runways[rwy].departure_queue_depth = len(entries)

    def _calculate_rates(self, now: datetime) -> None:
        """Calculate operation rates from history."""
        cutoff = now - timedelta(seconds=self.RATE_CALCULATION_WINDOW_SEC)

        for icao, cong in self._airport_data.items():
            # Clean old history
            if icao in self._departure_history:
                self._departure_history[icao] = [
                    t for t in self._departure_history[icao] if t > cutoff
                ]
                # Rate = count / hours
                count = len(self._departure_history[icao])
                cong.current_departure_rate = count  # Already per hour

            if icao in self._arrival_history:
                self._arrival_history[icao] = [
                    t for t in self._arrival_history[icao] if t > cutoff
                ]
                count = len(self._arrival_history[icao])
                cong.current_arrival_rate = count

    def _update_network_summary(self) -> None:
        """Update network-level summary metrics."""
        if not self._airport_data:
            return

        # Count airports at capacity / ground stopped
        at_capacity = 0
        ground_stopped = 0
        total_delay = 0.0

        for cong in self._airport_data.values():
            if cong.ground_stop_active:
                ground_stopped += 1
            elif cong.overall_utilization >= 0.90:
                at_capacity += 1
            total_delay += cong.avg_departure_delay_min

        self._network_data.airports_at_capacity = at_capacity
        self._network_data.airports_ground_stopped = ground_stopped

        if self._airport_data:
            self._network_data.system_avg_delay_min = (
                total_delay / len(self._airport_data)
            )

    def record_departure(self, icao: str, runway: str) -> None:
        """Record a departure for rate tracking."""
        now = datetime.now(timezone.utc)

        if icao not in self._departure_history:
            self._departure_history[icao] = []
        self._departure_history[icao].append(now)

        # Update runway-specific data
        if icao in self._airport_data:
            cong = self._airport_data[icao]
            if runway in cong.runways:
                cong.runways[runway].last_departure_time = now

    def record_arrival(self, icao: str, runway: str) -> None:
        """Record an arrival for rate tracking."""
        now = datetime.now(timezone.utc)

        if icao not in self._arrival_history:
            self._arrival_history[icao] = []
        self._arrival_history[icao].append(now)

        if icao in self._airport_data:
            cong = self._airport_data[icao]
            if runway in cong.runways:
                cong.runways[runway].last_arrival_time = now

    def get_airport_congestion(self, icao: str) -> Optional[AirportCongestion]:
        """Get congestion data for an airport."""
        return self._airport_data.get(icao)

    def get_network_congestion(self) -> NetworkCongestion:
        """Get network-wide congestion data."""
        return self._network_data

    def get_all_airports(self) -> Dict[str, AirportCongestion]:
        """Get congestion data for all airports."""
        return self._airport_data.copy()

    def should_ground_stop(self, icao: str) -> tuple[bool, str]:
        """
        Check if ground stop should be initiated.

        Returns:
            Tuple of (should_stop, reason)
        """
        cong = self._airport_data.get(icao)
        if not cong:
            return False, "No data"

        if cong.overall_utilization >= self.GROUND_STOP_THRESHOLD:
            return True, f"Utilization at {cong.overall_utilization:.0%}"

        if cong.gates_available == 0 and cong.total_arrival_queue > 5:
            return True, "No gates available with arrivals holding"

        if cong.holding_pattern_count >= 10:
            return True, f"{cong.holding_pattern_count} aircraft holding"

        return False, "Normal operations"

    def should_gdp(self, icao: str) -> tuple[bool, int]:
        """
        Check if Ground Delay Program should be initiated.

        Returns:
            Tuple of (should_gdp, recommended_delay_minutes)
        """
        cong = self._airport_data.get(icao)
        if not cong:
            return False, 0

        if cong.overall_utilization >= self.GDP_THRESHOLD:
            # Recommend delay based on congestion level
            excess = cong.overall_utilization - self.GDP_THRESHOLD
            delay_min = int(excess * 100)  # 1% over = 1 minute delay
            return True, max(15, min(delay_min, 120))  # 15-120 min range

        return False, 0

    def get_dispatch_delay(
        self,
        origin: str,
        destination: str,
    ) -> tuple[int, str]:
        """
        Get recommended dispatch delay for a flight.

        Args:
            origin: Origin airport ICAO
            destination: Destination airport ICAO

        Returns:
            Tuple of (delay_minutes, reason)
        """
        dest_cong = self._airport_data.get(destination)
        if not dest_cong:
            return 0, "No congestion data"

        if dest_cong.ground_stop_active:
            return -1, f"Ground stop at {destination}: {dest_cong.ground_stop_reason}"

        if dest_cong.gdp_delay_minutes > 0:
            return dest_cong.gdp_delay_minutes, f"GDP in effect at {destination}"

        # Calculate delay based on queue depth and arrival rate
        if dest_cong.arrival_utilization >= 0.90:
            queue_delay = dest_cong.holding_pattern_count * 3  # 3 min per holding aircraft
            return queue_delay, f"High arrival demand at {destination}"

        return 0, "Normal operations"

    def get_statistics(self) -> dict:
        """Get monitor statistics."""
        return {
            "updates": self._updates,
            "airports_monitored": len(self._airport_data),
            "ground_stops_triggered": self._ground_stops_triggered,
            "gdp_triggered": self._gdp_triggered,
            "current_holding": self._network_data.total_holding,
            "airports_at_capacity": self._network_data.airports_at_capacity,
        }


def create_congestion_monitor() -> CongestionMonitor:
    """Factory function to create congestion monitor."""
    return CongestionMonitor()
