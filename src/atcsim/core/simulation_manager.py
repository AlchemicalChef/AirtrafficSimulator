"""
Simulation Manager - Unified coordination of simulation components.

Integrates:
- Flight phase progression
- Proactive pilot behavior
- Conflict detection
- Controller-pilot communication

This makes the simulation actually work as a cohesive system.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional, Callable, Any
from datetime import datetime, timezone

from atcsim.core.flight_progression import (
    FlightProgressionManager,
    ProgressionConfig,
)
from atcsim.agents.proactive_behavior import (
    ProactivePilotManager,
    ProactiveBehaviorConfig,
    PendingRequest,
    create_pilot_request_from_pending,
)
from atcsim.atc.geometric_cd import (
    GeometricConflictDetector,
    ConflictResult,
    ConflictState,
)
from atcsim.atc.safety_alerts import SafetyAlert, AlertType, AlertSeverity
from atcsim.entities.aircraft import Aircraft, FlightPhase, Position3D
from atcsim.entities.clearance import ClearanceDelivery, Clearance, ClearanceType
from atcsim.core.dispatch_checker import (
    DispatchChecker,
    DispatchCheckResult,
    create_dispatch_checker,
)
import math

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine
    from atcsim.agents.integration import FacilityController
    from atcsim.agents.crew_scheduling import CrewScheduler
    from atcsim.demo.arrival_scheduler import ArrivalScheduler
    from atcsim.maintenance.ad_tracking import ADTracker
    from atcsim.maintenance.parts import PartsTracker
    from atcsim.atc.tfm import TFMManager

logger = logging.getLogger(__name__)

# Airport positions for controller routing (lat, lon)
AIRPORT_POSITIONS = {
    "JFK": (40.6398, -73.7789),
    "EWR": (40.6895, -74.1745),
    "LGA": (40.7769, -73.8740),
    "TEB": (40.8501, -74.0608),
    "HPN": (41.0670, -73.7076),
    "FRG": (40.7288, -73.4134),
    "CDW": (40.8752, -74.2814),
}


@dataclass
class SimulationEvent:
    """An event that occurred in the simulation."""
    timestamp: float
    event_type: str
    callsign: Optional[str]
    description: str
    severity: str = "INFO"  # INFO, WARNING, CRITICAL


class SimulationManager:
    """
    Coordinates all simulation components for realistic operation.

    This manager should be updated each simulation tick to:
    1. Progress aircraft through flight phases
    2. Generate proactive pilot requests
    3. Detect conflicts and alert controllers
    4. Route communications between agents
    """

    def __init__(
        self,
        engine: "SimulationEngine",
        facility_controllers: Optional[list["FacilityController"]] = None,
        crew_scheduler: Optional["CrewScheduler"] = None,
        arrival_scheduler: Optional["ArrivalScheduler"] = None,
        progression_config: Optional[ProgressionConfig] = None,
        behavior_config: Optional[ProactiveBehaviorConfig] = None,
        dispatch_checker: Optional[DispatchChecker] = None,
    ):
        """
        Initialize the simulation manager.

        Args:
            engine: The simulation engine
            facility_controllers: List of facility controllers
            crew_scheduler: Optional crew scheduler for crew status updates
            arrival_scheduler: Optional arrival scheduler for staggered arrivals
            progression_config: Flight progression configuration
            behavior_config: Proactive behavior configuration
            dispatch_checker: Optional dispatch checker for maintenance compliance
        """
        self.engine = engine
        self.facility_controllers = facility_controllers or []
        self.crew_scheduler = crew_scheduler
        self.arrival_scheduler = arrival_scheduler

        # Initialize sub-managers
        self.progression = FlightProgressionManager(config=progression_config)
        self.proactive = ProactivePilotManager(config=behavior_config)
        self.conflict_detector = GeometricConflictDetector(is_terminal=True)

        # Dispatch checker for maintenance compliance (per 14 CFR 121.363)
        self.dispatch_checker = dispatch_checker or create_dispatch_checker()

        # Create clearance delivery system and connect to flight progression
        self.clearance_delivery = ClearanceDelivery(facility="N90")
        self.progression.set_clearance_manager(self.clearance_delivery)

        # Event log
        self._events: list[SimulationEvent] = []
        self._max_events = 1000

        # Statistics
        self._phase_transitions = 0
        self._requests_generated = 0
        self._conflicts_detected = 0
        self._clearances_issued = 0
        self._dispatch_blocks = 0  # Aircraft blocked from dispatch due to maintenance

        # Callbacks
        self.on_event: Optional[Callable[[SimulationEvent], None]] = None
        self.on_conflict: Optional[Callable[[ConflictResult], None]] = None
        self.on_phase_change: Optional[Callable[[Aircraft, FlightPhase, FlightPhase], None]] = None

        # Register phase change callback
        self.progression.register_phase_change_callback(self._on_phase_change)

        # Last update tracking
        self._last_conflict_check = 0.0
        self._conflict_check_interval = 5.0  # Check every 5 sim seconds

        # Build controller lookup for request routing
        self._controller_lookup: dict[str, dict[str, "FacilityController"]] = {}
        self._tracon_approach: Optional["FacilityController"] = None
        self._tracon_departure: Optional["FacilityController"] = None
        self._build_controller_lookup()

    def _build_controller_lookup(self) -> None:
        """Build lookup dictionary for routing requests to controllers by facility."""
        self._controller_lookup.clear()

        for fc in self.facility_controllers:
            facility = fc.controller.facility
            pos_id = fc.position_id

            # Categorize by position type
            if "APP" in pos_id:
                if self._tracon_approach is None:
                    self._tracon_approach = fc
            elif "DEP" in pos_id:
                if self._tracon_departure is None:
                    self._tracon_departure = fc
            else:
                # Tower controller - categorize by LC/GC/TWR
                if facility not in self._controller_lookup:
                    self._controller_lookup[facility] = {}
                if "_LC" in pos_id:
                    self._controller_lookup[facility]["LC"] = fc
                elif "_GC" in pos_id:
                    self._controller_lookup[facility]["GC"] = fc
                elif "_TWR" in pos_id:
                    self._controller_lookup[facility]["TWR"] = fc

    def configure_maintenance_tracking(
        self,
        ad_tracker: Optional["ADTracker"] = None,
        parts_tracker: Optional["PartsTracker"] = None,
    ) -> None:
        """
        Configure maintenance tracking for dispatch checks.

        Per 14 CFR 121.363: The certificate holder is responsible for
        airworthiness of each aircraft it operates.

        Args:
            ad_tracker: Airworthiness Directive tracker
            parts_tracker: Life-limited parts tracker
        """
        if ad_tracker:
            self.dispatch_checker.set_ad_tracker(ad_tracker)
            self._log_event(
                "MAINTENANCE",
                None,
                "AD tracking enabled for dispatch checks",
            )
        if parts_tracker:
            self.dispatch_checker.set_parts_tracker(parts_tracker)
            self._log_event(
                "MAINTENANCE",
                None,
                "Parts tracking enabled for dispatch checks",
            )

    def configure_tfm_manager(self, tfm_manager: "TFMManager") -> None:
        """
        Configure TFM manager for ground stop enforcement.

        Per FAA 7110.65 5-7: Aircraft destined for airports under ground stop
        shall not be released for departure until the ground stop is lifted.

        Args:
            tfm_manager: TFM manager instance
        """
        self.progression.set_tfm_manager(tfm_manager)
        logger.info("TFM manager configured - ground stop enforcement enabled")

    def check_dispatch_status(
        self,
        aircraft: Aircraft,
    ) -> DispatchCheckResult:
        """
        Check if an aircraft can be dispatched.

        Args:
            aircraft: Aircraft to check

        Returns:
            DispatchCheckResult with detailed status
        """
        return self.dispatch_checker.check_dispatch(aircraft)

    def _determine_nearest_airport(self, aircraft: Aircraft) -> str:
        """Determine the nearest airport for an aircraft based on its position."""
        pos = aircraft.state.position
        ac_lat, ac_lon = pos.latitude, pos.longitude

        min_dist = float('inf')
        nearest = "JFK"  # Default

        for airport, (apt_lat, apt_lon) in AIRPORT_POSITIONS.items():
            dist = math.sqrt((ac_lat - apt_lat) ** 2 + (ac_lon - apt_lon) ** 2)
            if dist < min_dist:
                min_dist = dist
                nearest = airport

        return nearest

    def _add_event(
        self,
        event_type: str,
        description: str,
        callsign: Optional[str] = None,
        severity: str = "INFO",
    ) -> None:
        """Add an event to the log."""
        event = SimulationEvent(
            timestamp=self.engine.sim_time.epoch_seconds,
            event_type=event_type,
            callsign=callsign,
            description=description,
            severity=severity,
        )
        self._events.append(event)

        # Trim if needed
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events:]

        # Notify callback
        if self.on_event:
            self.on_event(event)

    def _on_phase_change(
        self,
        aircraft: Aircraft,
        old_phase: FlightPhase,
        new_phase: FlightPhase,
    ) -> None:
        """Handle phase change event."""
        self._phase_transitions += 1
        self._add_event(
            "PHASE_CHANGE",
            f"{aircraft.callsign}: {old_phase.name} → {new_phase.name}",
            aircraft.callsign,
            "INFO",
        )

        if self.on_phase_change:
            self.on_phase_change(aircraft, old_phase, new_phase)

    def update(self, sim_time: float) -> dict[str, Any]:
        """
        Update all simulation components.

        Should be called each simulation tick.

        Args:
            sim_time: Current simulation time in seconds

        Returns:
            Dict with update results
        """
        aircraft_list = self.engine.get_all_aircraft()

        results = {
            "phase_transitions": {},
            "pilot_requests": [],
            "conflicts": [],
            "arrivals_spawned": [],
        }

        # 0. Spawn new arrivals if scheduler is configured
        if self.arrival_scheduler:
            spawned = self.arrival_scheduler.update(sim_time, aircraft_list)
            for aircraft in spawned:
                self.engine.add_aircraft(aircraft)
                self._add_event(
                    "ARRIVAL",
                    f"New arrival: {aircraft.callsign} ({aircraft.aircraft_type}) "
                    f"at FL{aircraft.state.position.altitude_msl / 100:.0f}",
                    aircraft.callsign,
                    "INFO",
                )
            results["arrivals_spawned"] = spawned
            # Refresh aircraft list after spawning
            if spawned:
                aircraft_list = self.engine.get_all_aircraft()

        # 1. Update flight phase progression
        transitions = self.progression.update_all(aircraft_list, sim_time)
        results["phase_transitions"] = transitions

        # 2. Generate proactive pilot requests
        requests = self.proactive.update(aircraft_list, sim_time)
        results["pilot_requests"] = requests

        for request in requests:
            self._requests_generated += 1
            self._add_event(
                "PILOT_REQUEST",
                f"{request.callsign} requests {request.request_type.name}",
                request.callsign,
                "INFO",
            )

            # Route request to appropriate controller
            self._route_request_to_controller(request)

        # 3. Check for conflicts (at interval)
        if sim_time - self._last_conflict_check >= self._conflict_check_interval:
            self._last_conflict_check = sim_time

            # Only check airborne aircraft
            airborne = [
                ac for ac in aircraft_list
                if not ac.phase.is_on_ground and ac.phase != FlightPhase.PARKED
            ]

            if len(airborne) >= 2:
                conflicts = self.conflict_detector.check_all_pairs(airborne)
                results["conflicts"] = conflicts

                for conflict in conflicts:
                    self._handle_conflict(conflict)

        # 4. Update crew status based on aircraft phases
        self._update_crew_status()

        return results

    def _route_request_to_controller(self, request: PendingRequest) -> None:
        """Route a pilot request to the appropriate controller based on aircraft location."""
        if not self.facility_controllers:
            return

        from atcsim.agents.proactive_behavior import RequestType

        # Find the aircraft to determine its airport
        aircraft = self.engine.get_aircraft(request.callsign)
        if not aircraft:
            return

        airport = self._determine_nearest_airport(aircraft)
        fc: Optional["FacilityController"] = None

        # Route to appropriate controller based on request type and airport
        if request.request_type in (RequestType.PUSHBACK, RequestType.TAXI):
            # Ground controller at this airport
            fc = self._controller_lookup.get(airport, {}).get("GC")
            if not fc:
                fc = self._controller_lookup.get(airport, {}).get("TWR")
        elif request.request_type in (RequestType.TAKEOFF, RequestType.LANDING):
            # Local/Tower controller at this airport
            fc = self._controller_lookup.get(airport, {}).get("LC")
            if not fc:
                fc = self._controller_lookup.get(airport, {}).get("TWR")
        elif request.request_type == RequestType.ALTITUDE:
            # Departure controller (TRACON)
            fc = self._tracon_departure
        elif request.request_type in (RequestType.DESCENT, RequestType.APPROACH):
            # Approach controller (TRACON)
            fc = self._tracon_approach

        if not fc:
            # Fallback to first available controller
            if self.facility_controllers:
                fc = self.facility_controllers[0]
            else:
                return

        # Convert to PilotRequest and add to controller's queue
        pilot_request = create_pilot_request_from_pending(request)

        # Queue the request for the controller
        fc.controller.receive_request(pilot_request)

        logger.debug(
            f"Routed {request.request_type.name} request from "
            f"{request.callsign} to {fc.position_id}"
        )

    def _handle_conflict(self, conflict: ConflictResult) -> None:
        """Handle a detected conflict."""
        self._conflicts_detected += 1

        severity = "INFO"
        if conflict.state == ConflictState.CRITICAL:
            severity = "CRITICAL"
        elif conflict.state in (ConflictState.ACTIVE, ConflictState.IMMINENT):
            severity = "WARNING"

        self._add_event(
            "CONFLICT",
            f"Conflict: {conflict.aircraft1} / {conflict.aircraft2} "
            f"({conflict.state.name}, CPA: {conflict.cpa.time_to_cpa_sec:.0f}s, "
            f"{conflict.cpa.horizontal_miss_nm:.1f}nm)",
            conflict.aircraft1,
            severity,
        )

        if self.on_conflict:
            self.on_conflict(conflict)

        # Generate alert for controller
        if conflict.state in (ConflictState.IMMINENT, ConflictState.ACTIVE, ConflictState.CRITICAL):
            self._alert_controller(conflict)

    def _alert_controller(self, conflict: ConflictResult) -> None:
        """Alert the appropriate controller about a conflict."""
        if not self.facility_controllers:
            return

        # Create safety alert
        alert = SafetyAlert(
            alert_type=AlertType.CA,  # Conflict Alert
            severity=AlertSeverity.WARNING if conflict.state == ConflictState.IMMINENT
                     else AlertSeverity.CRITICAL,
            callsign=conflict.aircraft1,
            conflict_callsign=conflict.aircraft2,
            horizontal_distance_nm=conflict.cpa.horizontal_miss_nm,
            vertical_distance_ft=conflict.cpa.vertical_miss_ft,
            time_to_conflict_seconds=conflict.cpa.time_to_cpa_sec,
            position=None,  # Would need to get from aircraft
        )

        # Attach the conflict result for geometric CD data
        alert.conflict_result = conflict

        # Route to approach controller (typically handles conflicts)
        if len(self.facility_controllers) > 2:
            fc = self.facility_controllers[2]  # Approach

            # Queue the alert
            fc.controller._conflict_handler.handle_alert(alert)

            self._add_event(
                "ALERT",
                f"Alert sent to {fc.position_id}: {conflict.aircraft1}/{conflict.aircraft2}",
                conflict.aircraft1,
                "WARNING",
            )

    def _update_crew_status(self) -> None:
        """Update crew status based on aircraft phases."""
        if not self.crew_scheduler:
            return

        from atcsim.agents.crew_scheduling import CrewStatus, MIN_REST_PERIOD_MINUTES

        aircraft_list = self.engine.get_all_aircraft()
        all_crew = list(self.crew_scheduler.get_all_crew())

        # Track which aircraft are assigned to crew
        assigned_aircraft: set[str] = set()
        for crew in all_crew:
            if crew.assigned_flight:
                assigned_aircraft.add(crew.assigned_flight)

        # Define flight phases for assignment eligibility
        AIRBORNE_PHASES = (
            FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB,
            FlightPhase.CRUISE, FlightPhase.DESCENT, FlightPhase.APPROACH,
            FlightPhase.FINAL_APPROACH, FlightPhase.HOLDING,
        )
        DEPARTURE_GROUND_PHASES = (
            FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
            FlightPhase.HOLDING_SHORT,
        )
        ARRIVAL_GROUND_PHASES = (
            FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN, FlightPhase.PARKED,
        )

        for crew in all_crew:
            if crew.status == CrewStatus.RESTING:
                # Transition RESTING → ON_DUTY after sufficient rest (600 min = 10 hours per FAR 117.25)
                if crew.rest_duration_minutes >= MIN_REST_PERIOD_MINUTES:
                    self.crew_scheduler.report_for_duty(crew.crew_id)
                    self._add_event(
                        "CREW",
                        f"{crew.crew_id} reported for duty",
                        severity="INFO",
                    )

            elif crew.status == CrewStatus.ON_DUTY:
                # If crew has no assignment, find an aircraft to assign
                if crew.assigned_flight is None:
                    # Priority 1: Aircraft about to depart (holding short)
                    for ac in aircraft_list:
                        if ac.phase in DEPARTURE_GROUND_PHASES and ac.callsign not in assigned_aircraft:
                            if self.crew_scheduler.assign_to_flight(crew.crew_id, ac.callsign, 180):
                                assigned_aircraft.add(ac.callsign)
                                self._add_event(
                                    "CREW",
                                    f"{crew.crew_id} assigned to {ac.callsign}",
                                    severity="INFO",
                                )
                            break

                # If crew has assignment and aircraft is taking off, begin flying
                if crew.assigned_flight:
                    for ac in aircraft_list:
                        if ac.callsign == crew.assigned_flight:
                            if ac.phase in (FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB):
                                if self.crew_scheduler.begin_flight(crew.crew_id):
                                    self._add_event(
                                        "CREW",
                                        f"{crew.crew_id} flying {ac.callsign}",
                                        severity="INFO",
                                    )
                            break

                # Transition to RESTING if FDP exhausted and no assignment
                if crew.fdp_remaining_minutes < 60 and crew.assigned_flight is None:
                    self.crew_scheduler.end_duty(crew.crew_id)
                    self._add_event(
                        "CREW",
                        f"{crew.crew_id} ending duty (FDP low)",
                        severity="INFO",
                    )

            elif crew.status == CrewStatus.FLYING:
                # Transition FLYING → ON_DUTY when aircraft lands
                if crew.assigned_flight:
                    for ac in aircraft_list:
                        if ac.callsign == crew.assigned_flight:
                            if ac.phase in ARRIVAL_GROUND_PHASES:
                                self.crew_scheduler.complete_flight(crew.crew_id)
                                self._add_event(
                                    "CREW",
                                    f"{crew.crew_id} completed flight {ac.callsign}",
                                    severity="INFO",
                                )
                            break

    def get_events(self, limit: int = 50) -> list[SimulationEvent]:
        """Get recent events."""
        return self._events[-limit:]

    def get_statistics(self) -> dict[str, Any]:
        """Get simulation statistics."""
        return {
            "phase_transitions": self._phase_transitions,
            "requests_generated": self._requests_generated,
            "conflicts_detected": self._conflicts_detected,
            "clearances_issued": self._clearances_issued,
            "dispatch_blocks": self._dispatch_blocks,
            "events_logged": len(self._events),
        }

    def get_active_conflicts(self) -> list[ConflictResult]:
        """Get currently active conflicts."""
        aircraft_list = self.engine.get_all_aircraft()
        airborne = [
            ac for ac in aircraft_list
            if not ac.phase.is_on_ground and ac.phase != FlightPhase.PARKED
        ]

        if len(airborne) < 2:
            return []

        return self.conflict_detector.check_all_pairs(airborne)

    def issue_initial_clearances(self, aircraft_list: list[Aircraft]) -> int:
        """
        Issue appropriate clearances for aircraft based on their current phase.

        This should be called after aircraft are created to bootstrap clearances
        so that aircraft can progress through phases with enforcement enabled.

        Ground phases get departure clearances (IFR, PUSHBACK, TAXI, TAKEOFF).
        Airborne phases get arrival clearances (APPROACH, LAND).

        Args:
            aircraft_list: List of aircraft to issue clearances for

        Returns:
            Number of clearances issued
        """
        # Define phase categories
        GROUND_DEPARTURE_PHASES = (
            FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
            FlightPhase.HOLDING_SHORT,
        )
        TAKEOFF_PHASES = (FlightPhase.TAKEOFF_ROLL, FlightPhase.ROTATION)
        AIRBORNE_PHASES = (
            FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB, FlightPhase.CRUISE,
            FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH,
            FlightPhase.HOLDING,
        )

        clearances_issued = 0

        for aircraft in aircraft_list:
            callsign = aircraft.callsign

            if aircraft.phase == FlightPhase.PARKED:
                # No clearances needed for parked aircraft
                continue

            # Issue clearances with validate=False to bypass dependency checks
            # (we're bootstrapping the initial state)

            if aircraft.phase in GROUND_DEPARTURE_PHASES:
                # Check dispatch eligibility before issuing departure clearances
                # Per 14 CFR 121.363: Must verify airworthiness before dispatch
                dispatch_result = self.dispatch_checker.check_dispatch(aircraft)
                if not dispatch_result.can_dispatch:
                    self._dispatch_blocks += 1
                    self._log_event(
                        "DISPATCH_BLOCKED",
                        callsign,
                        f"Cannot dispatch: {', '.join(dispatch_result.block_details)}",
                        severity="WARNING",
                    )
                    logger.warning(
                        f"Dispatch blocked for {callsign}: "
                        f"{dispatch_result.block_details}"
                    )
                    continue  # Skip clearance issuance for this aircraft

                # Departing aircraft need: IFR_CLEARANCE, PUSHBACK, TAXI, TAKEOFF
                clearances_to_issue = [
                    ClearanceType.IFR_CLEARANCE,
                    ClearanceType.PUSHBACK,
                    ClearanceType.TAXI,
                    ClearanceType.TAKEOFF,
                ]
            elif aircraft.phase in TAKEOFF_PHASES:
                # Taking off - need departure clearances
                clearances_to_issue = [
                    ClearanceType.IFR_CLEARANCE,
                    ClearanceType.PUSHBACK,
                    ClearanceType.TAXI,
                    ClearanceType.TAKEOFF,
                ]
            elif aircraft.phase in AIRBORNE_PHASES:
                # Airborne - need arrival clearances: APPROACH, LAND
                clearances_to_issue = [
                    ClearanceType.APPROACH,
                    ClearanceType.LAND,
                ]
            elif aircraft.phase in (FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN):
                # Already landing/taxiing in - clearances already executed
                clearances_to_issue = [
                    ClearanceType.APPROACH,
                    ClearanceType.LAND,
                ]
            elif aircraft.phase == FlightPhase.GO_AROUND:
                # Go-around needs approach clearance for retry
                clearances_to_issue = [
                    ClearanceType.APPROACH,
                ]
            elif aircraft.phase == FlightPhase.DIVERTING:
                # Diverting needs approach clearance
                clearances_to_issue = [
                    ClearanceType.APPROACH,
                    ClearanceType.LAND,
                ]
            else:
                # Unknown phase - skip
                continue

            for clearance_type in clearances_to_issue:
                clearance = Clearance(
                    clearance_type=clearance_type,
                    aircraft_callsign=callsign,
                    issued_by="SYSTEM",  # Bootstrapped by simulation
                )
                # Issue with validate=False to skip dependency checks
                clearance_id, error = self.clearance_delivery.issue(
                    clearance, validate=False
                )
                if clearance_id:
                    clearances_issued += 1
                    logger.debug(
                        f"Issued {clearance_type.name} to {callsign} (bootstrap)"
                    )
                else:
                    logger.warning(
                        f"Failed to issue {clearance_type.name} to {callsign}: {error}"
                    )

            self._add_event(
                "CLEARANCE",
                f"Initial clearances issued to {callsign} ({aircraft.phase.name})",
                callsign,
                "INFO",
            )

        self._clearances_issued += clearances_issued
        return clearances_issued
