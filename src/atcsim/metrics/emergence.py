"""
Emergence Metrics for Multi-Agent Air Traffic Simulation.

Tracks and measures emergent system-wide behaviors including:
- Network resilience to disruptions
- Congestion wave detection and propagation
- Delay amplification patterns
- Bottleneck identification
- System recovery dynamics

These metrics capture behaviors that emerge from agent interactions
rather than being explicitly programmed.

References:
- "Emergent Behavior in Complex Systems" (Holland, 1998)
- "Network Analysis of US Air Transportation" (Guimera et al., 2005)
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Dict, List, Optional, Set, Tuple
from collections import defaultdict, deque
from uuid import uuid4

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False
    np = None


logger = logging.getLogger(__name__)


# =============================================================================
# Data Structures
# =============================================================================

@dataclass
class NetworkSnapshot:
    """
    Point-in-time snapshot of network state.

    Used for temporal analysis of emergent behaviors.
    """

    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Delay metrics
    total_delay_minutes: int = 0
    flights_delayed: int = 0
    average_delay_minutes: float = 0.0

    # Capacity metrics
    total_flights_airborne: int = 0
    total_flights_ground: int = 0
    airports_at_capacity: int = 0
    airspace_sectors_congested: int = 0

    # Flow metrics
    departures_last_hour: int = 0
    arrivals_last_hour: int = 0
    ground_stops_active: int = 0
    gdp_programs_active: int = 0

    # Agent metrics
    active_flight_agents: int = 0
    active_controller_agents: int = 0
    active_airport_agents: int = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "timestamp": self.timestamp.isoformat(),
            "total_delay_minutes": self.total_delay_minutes,
            "flights_delayed": self.flights_delayed,
            "average_delay_minutes": self.average_delay_minutes,
            "total_flights_airborne": self.total_flights_airborne,
            "airports_at_capacity": self.airports_at_capacity,
            "ground_stops_active": self.ground_stops_active,
        }


@dataclass
class CongestionWave:
    """
    Detected congestion wave in the network.

    Congestion waves are emergent phenomena where capacity constraints
    at one location cause cascading congestion at connected locations.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    origin_airport: str = ""
    affected_airports: List[str] = field(default_factory=list)
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    peak_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    peak_delay_minutes: int = 0
    total_delay_minutes: int = 0
    wave_speed: float = 0.0  # Airports per hour
    is_active: bool = True

    @property
    def duration_minutes(self) -> int:
        """Get wave duration in minutes."""
        end = self.end_time or datetime.now(timezone.utc)
        return int((end - self.start_time).total_seconds() / 60)

    @property
    def affected_count(self) -> int:
        """Get count of affected airports."""
        return len(self.affected_airports)


@dataclass
class ResilienceMetric:
    """
    Network resilience measurement.

    Measures how well the network absorbs and recovers from disruptions.
    """

    # Time period
    start_time: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    end_time: Optional[datetime] = None

    # Disruption characteristics
    disruption_type: str = ""
    disruption_magnitude: float = 0.0  # Initial delay/capacity reduction

    # Response metrics
    peak_system_delay: int = 0
    time_to_peak_minutes: int = 0
    recovery_time_minutes: int = 0
    total_excess_delay: int = 0

    # Resilience scores (0-1)
    absorption_score: float = 0.0  # How well disruption was absorbed
    recovery_score: float = 0.0    # How quickly system recovered

    @property
    def overall_resilience(self) -> float:
        """Calculate overall resilience score."""
        return (self.absorption_score + self.recovery_score) / 2


# =============================================================================
# Emergence Metrics Tracker
# =============================================================================

class EmergenceMetrics:
    """
    Tracks emergent behaviors in the multi-agent simulation.

    Monitors for:
    1. Congestion waves - cascading capacity constraints
    2. Delay amplification - delays growing through network
    3. Bottlenecks - nodes causing disproportionate delays
    4. Recovery dynamics - how system returns to normal
    """

    # Thresholds
    CONGESTION_THRESHOLD = 0.85      # 85% capacity = congested
    WAVE_DETECTION_THRESHOLD = 3     # Min airports for wave
    DELAY_SPIKE_THRESHOLD = 1.5      # 50% increase = spike
    RECOVERY_THRESHOLD = 0.10        # Within 10% of normal = recovered

    # Time windows
    SNAPSHOT_INTERVAL_SECONDS = 60   # 1-minute snapshots
    WAVE_WINDOW_MINUTES = 30         # Window for wave detection
    HISTORY_LIMIT = 1440             # 24 hours of snapshots

    def __init__(self):
        """Initialize the emergence metrics tracker."""
        # Historical snapshots
        self._snapshots: deque[NetworkSnapshot] = deque(maxlen=self.HISTORY_LIMIT)

        # Active congestion waves
        self._active_waves: Dict[str, CongestionWave] = {}
        self._completed_waves: List[CongestionWave] = []

        # Resilience tracking
        self._resilience_events: List[ResilienceMetric] = []

        # Per-airport metrics
        self._airport_delays: Dict[str, List[int]] = defaultdict(list)
        self._airport_congestion_time: Dict[str, int] = defaultdict(int)

        # Baseline metrics (established during initialization)
        self._baseline_delay: float = 0.0
        self._baseline_established: bool = False

        # Statistics
        self._total_snapshots = 0
        self._waves_detected = 0

    # -------------------------------------------------------------------------
    # Snapshot Recording
    # -------------------------------------------------------------------------

    def record_snapshot(self, snapshot: NetworkSnapshot) -> None:
        """Record a network state snapshot."""
        self._snapshots.append(snapshot)
        self._total_snapshots += 1

        # Update baseline if not established
        if not self._baseline_established and self._total_snapshots >= 60:
            self._establish_baseline()

        # Analyze for emergent behaviors
        self._analyze_snapshot(snapshot)

    def _establish_baseline(self) -> None:
        """Establish baseline metrics from history."""
        if len(self._snapshots) < 60:
            return

        delays = [s.average_delay_minutes for s in self._snapshots]
        self._baseline_delay = sum(delays) / len(delays)
        self._baseline_established = True
        logger.info(f"Baseline delay established: {self._baseline_delay:.1f} minutes")

    def _analyze_snapshot(self, snapshot: NetworkSnapshot) -> None:
        """Analyze snapshot for emergent behaviors."""
        # Check for delay spike
        if self._baseline_established:
            if snapshot.average_delay_minutes > self._baseline_delay * self.DELAY_SPIKE_THRESHOLD:
                self._handle_delay_spike(snapshot)

        # Update airport metrics
        # (Would need airport-level data in snapshot)

    def _handle_delay_spike(self, snapshot: NetworkSnapshot) -> None:
        """Handle detected delay spike."""
        logger.warning(
            f"Delay spike detected: {snapshot.average_delay_minutes:.1f} min "
            f"(baseline: {self._baseline_delay:.1f} min)"
        )

    # -------------------------------------------------------------------------
    # Congestion Wave Detection
    # -------------------------------------------------------------------------

    def detect_congestion_wave(
        self,
        airport_congestion: Dict[str, float],  # airport -> utilization
        connections: Dict[str, List[str]],     # airport -> connected airports
    ) -> Optional[CongestionWave]:
        """
        Detect emergent congestion wave.

        Looks for patterns where congestion spreads from one airport
        to connected airports over time.

        Args:
            airport_congestion: Current utilization by airport
            connections: Airport connection graph

        Returns:
            Detected wave or None
        """
        # Find congested airports
        congested = {
            airport for airport, util in airport_congestion.items()
            if util >= self.CONGESTION_THRESHOLD
        }

        if len(congested) < self.WAVE_DETECTION_THRESHOLD:
            return None

        # Check if this matches an existing wave
        for wave_id, wave in self._active_waves.items():
            if wave.origin_airport in congested:
                # Update existing wave
                new_affected = congested - set(wave.affected_airports)
                wave.affected_airports.extend(new_affected)
                return None

        # Find potential wave origin (most congested connected cluster)
        origin = self._find_wave_origin(congested, connections)
        if not origin:
            return None

        # Create new wave
        wave = CongestionWave(
            origin_airport=origin,
            affected_airports=list(congested),
        )
        self._active_waves[wave.id] = wave
        self._waves_detected += 1

        logger.info(
            f"Congestion wave detected: origin={origin}, "
            f"affected={len(congested)} airports"
        )

        return wave

    def _find_wave_origin(
        self,
        congested: Set[str],
        connections: Dict[str, List[str]],
    ) -> Optional[str]:
        """Find likely origin of congestion wave."""
        # Origin is likely the airport with most connections to other congested airports
        best_origin = None
        best_score = 0

        for airport in congested:
            connected = set(connections.get(airport, []))
            congested_connections = len(connected & congested)
            if congested_connections > best_score:
                best_score = congested_connections
                best_origin = airport

        return best_origin

    def end_congestion_wave(self, wave_id: str) -> None:
        """Mark a congestion wave as ended."""
        if wave_id in self._active_waves:
            wave = self._active_waves.pop(wave_id)
            wave.end_time = datetime.now(timezone.utc)
            wave.is_active = False
            self._completed_waves.append(wave)

            logger.info(
                f"Congestion wave ended: {wave.origin_airport}, "
                f"duration={wave.duration_minutes} min, "
                f"affected={wave.affected_count} airports"
            )

    # -------------------------------------------------------------------------
    # Resilience Calculation
    # -------------------------------------------------------------------------

    def calculate_network_resilience(
        self,
        disruption_type: str = "general",
        disruption_magnitude: float = 0.0,
        recovery_window_hours: int = 4,
    ) -> ResilienceMetric:
        """
        Calculate network resilience based on recent history.

        Measures how well the network absorbed and recovered from disruptions.

        Args:
            disruption_type: Type of disruption being analyzed
            disruption_magnitude: Size of the initial disruption
            recovery_window_hours: How far back to analyze

        Returns:
            Resilience metric
        """
        if len(self._snapshots) < 60:
            return ResilienceMetric(
                disruption_type=disruption_type,
                disruption_magnitude=disruption_magnitude,
            )

        # Get recent history
        window_start = datetime.now(timezone.utc) - timedelta(hours=recovery_window_hours)
        recent = [
            s for s in self._snapshots
            if s.timestamp >= window_start
        ]

        if not recent:
            return ResilienceMetric(
                disruption_type=disruption_type,
                disruption_magnitude=disruption_magnitude,
            )

        delays = [s.average_delay_minutes for s in recent]

        # Find peak
        peak_delay = max(delays)
        peak_idx = delays.index(peak_delay)
        peak_time = recent[peak_idx].timestamp

        # Calculate time to peak
        time_to_peak = int((peak_time - recent[0].timestamp).total_seconds() / 60)

        # Calculate recovery time (time from peak to return to baseline)
        recovery_time = 0
        for i in range(peak_idx, len(delays)):
            if delays[i] <= self._baseline_delay * (1 + self.RECOVERY_THRESHOLD):
                recovery_time = int(
                    (recent[i].timestamp - peak_time).total_seconds() / 60
                )
                break

        # Calculate absorption score (how much delay was absorbed vs propagated)
        if disruption_magnitude > 0:
            absorption = 1 - min(peak_delay / disruption_magnitude, 1.0) * 0.5
        else:
            absorption = 0.5

        # Calculate recovery score (faster recovery = higher score)
        if recovery_time > 0:
            # Score based on recovery within 2 hours being excellent
            recovery_score = max(0, 1 - (recovery_time / 120))
        else:
            recovery_score = 0.0

        # Calculate excess delay
        excess_delay = sum(
            max(0, d - self._baseline_delay) for d in delays
        )

        metric = ResilienceMetric(
            start_time=recent[0].timestamp,
            end_time=recent[-1].timestamp if recent else None,
            disruption_type=disruption_type,
            disruption_magnitude=disruption_magnitude,
            peak_system_delay=int(peak_delay),
            time_to_peak_minutes=time_to_peak,
            recovery_time_minutes=recovery_time,
            total_excess_delay=int(excess_delay),
            absorption_score=absorption,
            recovery_score=recovery_score,
        )

        self._resilience_events.append(metric)
        return metric

    # -------------------------------------------------------------------------
    # Delay Amplification
    # -------------------------------------------------------------------------

    def measure_delay_amplification(
        self,
        initial_delays: int,
        total_delays: int,
    ) -> float:
        """
        Measure delay amplification factor.

        Ratio of total delays to initial (primary) delays.
        Values > 1 indicate delays are amplifying through the network.

        Args:
            initial_delays: Sum of primary delay minutes
            total_delays: Sum of all delay minutes (including propagated)

        Returns:
            Amplification factor
        """
        if initial_delays == 0:
            return 0.0
        return total_delays / initial_delays

    # -------------------------------------------------------------------------
    # Bottleneck Detection
    # -------------------------------------------------------------------------

    def find_bottleneck_airports(
        self,
        airport_delays: Dict[str, int],
        airport_throughput: Dict[str, int],
        top_n: int = 10,
    ) -> List[Tuple[str, float]]:
        """
        Find airports that are network bottlenecks.

        Bottlenecks are identified by high delay-to-throughput ratio
        combined with connectivity impact.

        Args:
            airport_delays: Total delays by airport
            airport_throughput: Operations per hour by airport
            top_n: Number of airports to return

        Returns:
            List of (airport_code, bottleneck_score) tuples
        """
        scores: Dict[str, float] = {}

        for airport in airport_delays:
            delay = airport_delays[airport]
            throughput = airport_throughput.get(airport, 1)

            # Bottleneck score = delay per operation
            score = delay / max(throughput, 1)

            # Weight by throughput (higher throughput = more impact)
            score *= math.log(throughput + 1)

            scores[airport] = score

        # Sort by score
        sorted_airports = sorted(
            scores.items(),
            key=lambda x: -x[1],
        )

        return sorted_airports[:top_n]

    # -------------------------------------------------------------------------
    # Metrics Export
    # -------------------------------------------------------------------------

    def get_current_metrics(self) -> Dict[str, Any]:
        """Get current emergence metrics."""
        recent_snapshots = list(self._snapshots)[-10:]
        avg_delay = (
            sum(s.average_delay_minutes for s in recent_snapshots) / len(recent_snapshots)
            if recent_snapshots else 0
        )

        return {
            "total_snapshots": self._total_snapshots,
            "baseline_delay": self._baseline_delay,
            "current_average_delay": avg_delay,
            "active_congestion_waves": len(self._active_waves),
            "completed_congestion_waves": len(self._completed_waves),
            "waves_detected_total": self._waves_detected,
            "resilience_events_tracked": len(self._resilience_events),
        }

    def get_congestion_wave_summary(self) -> Dict[str, Any]:
        """Get summary of congestion waves."""
        all_waves = list(self._active_waves.values()) + self._completed_waves

        if not all_waves:
            return {
                "total_waves": 0,
                "average_duration_minutes": 0,
                "average_affected_airports": 0,
            }

        return {
            "total_waves": len(all_waves),
            "active_waves": len(self._active_waves),
            "average_duration_minutes": sum(w.duration_minutes for w in all_waves) / len(all_waves),
            "average_affected_airports": sum(w.affected_count for w in all_waves) / len(all_waves),
            "total_delay_from_waves": sum(w.total_delay_minutes for w in all_waves),
        }

    def get_resilience_summary(self) -> Dict[str, Any]:
        """Get summary of network resilience."""
        if not self._resilience_events:
            return {
                "events_tracked": 0,
                "average_resilience": 0.0,
            }

        scores = [e.overall_resilience for e in self._resilience_events]
        recovery_times = [e.recovery_time_minutes for e in self._resilience_events if e.recovery_time_minutes > 0]

        return {
            "events_tracked": len(self._resilience_events),
            "average_resilience_score": sum(scores) / len(scores),
            "average_recovery_minutes": sum(recovery_times) / len(recovery_times) if recovery_times else 0,
            "best_resilience": max(scores),
            "worst_resilience": min(scores),
        }


# =============================================================================
# Factory Functions
# =============================================================================

def create_emergence_tracker() -> EmergenceMetrics:
    """Create an emergence metrics tracker."""
    return EmergenceMetrics()
