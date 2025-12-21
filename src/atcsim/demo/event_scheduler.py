"""
Demo Event Scheduler for dynamic simulation events.

Schedules events across a 4-hour demo in 4 phases:
- Hour 1: Normal Operations (traffic build, baseline conflicts)
- Hour 2: Weather Degradation (SIGMET, IFR conditions, ground stop)
- Hour 3: IROPS (mechanical returns, crew issues, diversions)
- Hour 4: Recovery (ground stop lifted, VFR returns, validation)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import Callable, Optional, Any
from uuid import uuid4

logger = logging.getLogger(__name__)


class EventPhase(Enum):
    """Demo phases with distinct operational characteristics."""

    NORMAL_OPS = auto()      # Hour 1: Normal operations
    WEATHER = auto()         # Hour 2: Weather degradation
    IROPS = auto()           # Hour 3: Irregular operations
    RECOVERY = auto()        # Hour 4: Recovery phase


class DemoEventType(Enum):
    """Types of events that can be scheduled in the demo."""

    # Traffic events
    TRAFFIC_BUILD = auto()          # Increase traffic density
    TRAFFIC_PEAK = auto()           # Peak traffic reached

    # Weather events
    WEATHER_UPDATE = auto()         # General weather update
    SIGMET_ISSUED = auto()          # SIGMET issued
    IFR_CONDITIONS = auto()         # IFR conditions begin
    VFR_RESTORED = auto()           # VFR conditions restored
    VMC_TO_IMC = auto()             # VMC to IMC transition (7110.65 5-4-9)
    IMC_TO_VMC = auto()             # IMC to VMC transition

    # Low Visibility Operations (FAA 7110.65 3-9/3-10)
    LOW_RVR = auto()                # RVR below CAT I minimums
    RVR_CAT_II = auto()             # CAT II conditions (1200-2400ft RVR)
    RVR_CAT_III = auto()            # CAT III conditions (<1200ft RVR)
    RVR_IMPROVING = auto()          # RVR improving

    # Flow control events
    GROUND_STOP = auto()            # Ground stop initiated
    GROUND_STOP_LIFTED = auto()     # Ground stop lifted
    GROUND_DELAY = auto()           # Ground delay program

    # Safety events
    CONFLICT_DETECTED = auto()      # Conflict detected
    TCAS_TA = auto()                # TCAS Traffic Advisory
    TCAS_RA = auto()                # TCAS Resolution Advisory

    # IROPS events
    IROPS_DECLARED = auto()         # Irregular operations declared
    MAINTENANCE_REQUIRED = auto()   # Unscheduled maintenance
    MECHANICAL_RETURN = auto()      # Air return for mechanical
    MEDICAL_DIVERT = auto()         # Medical emergency divert
    CREW_DUTY_ISSUE = auto()        # Crew legality problem

    # Emergency events (FAA 7110.65 Chapter 10)
    LOST_COMMS = auto()             # Lost communications - squawk 7600 (10-6)
    MEDICAL_EMERGENCY = auto()      # Medical emergency - MEDEVAC (10-4)
    FUEL_EMERGENCY = auto()         # Minimum fuel / emergency fuel

    # Crew events
    CREW_CHANGE = auto()            # Crew swap
    CREW_REST_REQUIRED = auto()     # Crew needs rest

    # Delay events
    DELAY_ANNOUNCED = auto()        # Delay announced
    DELAY_CASCADING = auto()        # Delays propagating

    # Validation events
    VALIDATION_CHECKPOINT = auto()  # Hourly validation checkpoint
    VALIDATION_SUMMARY = auto()     # Final validation summary


@dataclass
class DemoEvent:
    """A scheduled demo event."""

    event_id: str = field(default_factory=lambda: str(uuid4()))
    event_type: DemoEventType = DemoEventType.TRAFFIC_BUILD
    phase: EventPhase = EventPhase.NORMAL_OPS
    scheduled_time_seconds: float = 0.0  # Sim seconds from start
    description: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    triggered: bool = False
    trigger_time: Optional[float] = None

    @property
    def scheduled_minutes(self) -> float:
        """Get scheduled time in minutes."""
        return self.scheduled_time_seconds / 60.0


class DemoEventScheduler:
    """
    Schedules and triggers events throughout a demo simulation.

    Provides a timeline of events that exercise all simulation systems
    including weather transitions, safety alerts, crew scheduling, and
    irregular operations handling.
    """

    def __init__(
        self,
        duration_seconds: float = 14400.0,  # 4 hours
        start_time: Optional[datetime] = None,
    ):
        """
        Initialize the event scheduler.

        Args:
            duration_seconds: Total demo duration in sim seconds
            start_time: Demo start time (defaults to now)
        """
        self.duration_seconds = duration_seconds
        self.start_time = start_time or datetime.now()

        # Event storage
        self._events: list[DemoEvent] = []
        self._callbacks: dict[DemoEventType, list[Callable[[DemoEvent], None]]] = {}

        # Metrics
        self._events_triggered = 0
        self._current_phase = EventPhase.NORMAL_OPS

        # Build default timeline
        self._build_default_timeline()

    @property
    def events(self) -> list[DemoEvent]:
        """Get all scheduled events."""
        return sorted(self._events, key=lambda e: e.scheduled_time_seconds)

    @property
    def pending_events(self) -> list[DemoEvent]:
        """Get events not yet triggered."""
        return [e for e in self._events if not e.triggered]

    @property
    def current_phase(self) -> EventPhase:
        """Get current demo phase."""
        return self._current_phase

    def _build_default_timeline(self) -> None:
        """Build the default 4-hour event timeline."""
        hour = 3600.0  # seconds

        # =====================================================================
        # HOUR 1: NORMAL OPERATIONS (0-60 minutes)
        # =====================================================================
        self._schedule(
            DemoEventType.TRAFFIC_BUILD,
            scheduled_seconds=0,
            phase=EventPhase.NORMAL_OPS,
            description="Demo starting - traffic building",
            data={"target_rate": 60},  # 60 ops/hour
        )

        self._schedule(
            DemoEventType.TRAFFIC_PEAK,
            scheduled_seconds=30 * 60,  # T+30min
            phase=EventPhase.NORMAL_OPS,
            description="Traffic peak reached",
            data={"aircraft_count": 20},
        )

        self._schedule(
            DemoEventType.CONFLICT_DETECTED,
            scheduled_seconds=35 * 60,  # T+35min
            phase=EventPhase.NORMAL_OPS,
            description="First predicted conflict detected",
            data={"severity": "CAUTION"},
        )

        self._schedule(
            DemoEventType.TCAS_TA,
            scheduled_seconds=45 * 60,  # T+45min
            phase=EventPhase.NORMAL_OPS,
            description="First TCAS Traffic Advisory",
            data={"intruder_range_nm": 5.0},
        )

        self._schedule(
            DemoEventType.VALIDATION_CHECKPOINT,
            scheduled_seconds=55 * 60,  # T+55min
            phase=EventPhase.NORMAL_OPS,
            description="Hour 1 validation checkpoint",
            data={"hour": 1},
        )

        # =====================================================================
        # HOUR 2: WEATHER DEGRADATION (60-120 minutes)
        # =====================================================================
        self._schedule(
            DemoEventType.WEATHER_UPDATE,
            scheduled_seconds=65 * 60,  # T+65min
            phase=EventPhase.WEATHER,
            description="Weather beginning to deteriorate",
            data={"ceiling_ft": 3000, "visibility_sm": 5},
        )

        self._schedule(
            DemoEventType.SIGMET_ISSUED,
            scheduled_seconds=75 * 60,  # T+75min
            phase=EventPhase.WEATHER,
            description="SIGMET issued - convective activity",
            data={"sigmet_id": "SIGMET CHARLIE 1"},
        )

        self._schedule(
            DemoEventType.IFR_CONDITIONS,
            scheduled_seconds=95 * 60,  # T+95min
            phase=EventPhase.WEATHER,
            description="IFR conditions at field",
            data={"ceiling_ft": 800, "visibility_sm": 2},
        )

        self._schedule(
            DemoEventType.LOW_RVR,
            scheduled_seconds=98 * 60,  # T+98min
            phase=EventPhase.WEATHER,
            description="RVR dropping below CAT I minimums",
            data={"rvr_ft": 2000, "category": "CAT_I"},
        )

        self._schedule(
            DemoEventType.GROUND_STOP,
            scheduled_seconds=100 * 60,  # T+100min
            phase=EventPhase.WEATHER,
            description="Ground stop implemented",
            data={"reason": "IFR", "duration_minutes": 45},
        )

        self._schedule(
            DemoEventType.RVR_CAT_II,
            scheduled_seconds=102 * 60,  # T+102min
            phase=EventPhase.WEATHER,
            description="RVR CAT II conditions",
            data={"rvr_ft": 1500, "category": "CAT_II", "separation_nm": 4.0},
        )

        self._schedule(
            DemoEventType.DELAY_CASCADING,
            scheduled_seconds=105 * 60,  # T+105min
            phase=EventPhase.WEATHER,
            description="Delays propagating through system",
            data={"average_delay_minutes": 25},
        )

        self._schedule(
            DemoEventType.VMC_TO_IMC,
            scheduled_seconds=108 * 60,  # T+108min
            phase=EventPhase.WEATHER,
            description="VMC to IMC transition in progress",
            data={"ceiling_ft": 500, "visibility_sm": 1.5},
        )

        self._schedule(
            DemoEventType.VALIDATION_CHECKPOINT,
            scheduled_seconds=115 * 60,  # T+115min
            phase=EventPhase.WEATHER,
            description="Hour 2 validation checkpoint",
            data={"hour": 2},
        )

        # =====================================================================
        # HOUR 3: IROPS (120-180 minutes)
        # =====================================================================
        self._schedule(
            DemoEventType.IROPS_DECLARED,
            scheduled_seconds=120 * 60,  # T+120min
            phase=EventPhase.IROPS,
            description="IROPS declared",
            data={"reason": "Weather + delays"},
        )

        self._schedule(
            DemoEventType.MECHANICAL_RETURN,
            scheduled_seconds=125 * 60,  # T+125min
            phase=EventPhase.IROPS,
            description="Air return - hydraulic indication",
            data={"callsign": "DAL789", "reason": "HYD PRESS"},
        )

        self._schedule(
            DemoEventType.TCAS_RA,
            scheduled_seconds=135 * 60,  # T+135min
            phase=EventPhase.IROPS,
            description="TCAS Resolution Advisory",
            data={"intruder_range_nm": 2.0, "ra_type": "CLIMB"},
        )

        self._schedule(
            DemoEventType.CREW_DUTY_ISSUE,
            scheduled_seconds=145 * 60,  # T+145min
            phase=EventPhase.IROPS,
            description="Crew approaching FDP limit",
            data={"crew_id": "crew_03", "remaining_minutes": 45},
        )

        self._schedule(
            DemoEventType.LOST_COMMS,
            scheduled_seconds=150 * 60,  # T+150min
            phase=EventPhase.IROPS,
            description="Lost communications - squawk 7600",
            data={
                "callsign": "DAL321",
                "squawk": "7600",
                "last_altitude": 35000,
                "last_route": ["MERIT", "J80", "LAX"],
                "clearance_limit": "LAX",
            },
        )

        self._schedule(
            DemoEventType.MEDICAL_EMERGENCY,
            scheduled_seconds=155 * 60,  # T+155min
            phase=EventPhase.IROPS,
            description="Medical emergency - MEDEVAC priority",
            data={
                "callsign": "UAL456",
                "is_medevac": True,
                "patient_condition": "CRITICAL",
                "divert_to": "KEWR",
                "requires_priority": True,
            },
        )

        self._schedule(
            DemoEventType.MEDICAL_DIVERT,
            scheduled_seconds=158 * 60,  # T+158min
            phase=EventPhase.IROPS,
            description="Medical emergency divert in progress",
            data={"callsign": "UAL456", "divert_to": "KEWR"},
        )

        self._schedule(
            DemoEventType.CREW_CHANGE,
            scheduled_seconds=165 * 60,  # T+165min
            phase=EventPhase.IROPS,
            description="Emergency crew swap",
            data={"flight": "AAL123", "new_crew": "reserve_01"},
        )

        self._schedule(
            DemoEventType.VALIDATION_CHECKPOINT,
            scheduled_seconds=175 * 60,  # T+175min
            phase=EventPhase.IROPS,
            description="Hour 3 validation checkpoint",
            data={"hour": 3},
        )

        # =====================================================================
        # HOUR 4: RECOVERY (180-240 minutes)
        # =====================================================================
        self._schedule(
            DemoEventType.GROUND_STOP_LIFTED,
            scheduled_seconds=185 * 60,  # T+185min
            phase=EventPhase.RECOVERY,
            description="Ground stop lifted",
            data={"backlog_flights": 12},
        )

        self._schedule(
            DemoEventType.RVR_IMPROVING,
            scheduled_seconds=188 * 60,  # T+188min
            phase=EventPhase.RECOVERY,
            description="RVR improving above CAT I",
            data={"rvr_ft": 3500, "category": "CAT_I"},
        )

        self._schedule(
            DemoEventType.VFR_RESTORED,
            scheduled_seconds=190 * 60,  # T+190min
            phase=EventPhase.RECOVERY,
            description="VFR conditions restored",
            data={"ceiling_ft": 4500, "visibility_sm": 8},
        )

        self._schedule(
            DemoEventType.IMC_TO_VMC,
            scheduled_seconds=192 * 60,  # T+192min
            phase=EventPhase.RECOVERY,
            description="IMC to VMC transition complete",
            data={"ceiling_ft": 5000, "visibility_sm": 10},
        )

        self._schedule(
            DemoEventType.TRAFFIC_BUILD,
            scheduled_seconds=200 * 60,  # T+200min
            phase=EventPhase.RECOVERY,
            description="Recovery push - increased traffic",
            data={"target_rate": 80},  # Surge to clear backlog
        )

        self._schedule(
            DemoEventType.DELAY_ANNOUNCED,
            scheduled_seconds=220 * 60,  # T+220min
            phase=EventPhase.RECOVERY,
            description="Average delays reducing",
            data={"average_delay_minutes": 10},
        )

        self._schedule(
            DemoEventType.VALIDATION_CHECKPOINT,
            scheduled_seconds=230 * 60,  # T+230min
            phase=EventPhase.RECOVERY,
            description="Hour 4 validation checkpoint",
            data={"hour": 4},
        )

        self._schedule(
            DemoEventType.VALIDATION_SUMMARY,
            scheduled_seconds=235 * 60,  # T+235min
            phase=EventPhase.RECOVERY,
            description="Final validation summary",
            data={"final": True},
        )

    def _schedule(
        self,
        event_type: DemoEventType,
        scheduled_seconds: float,
        phase: EventPhase,
        description: str = "",
        data: Optional[dict] = None,
    ) -> DemoEvent:
        """Schedule an event."""
        event = DemoEvent(
            event_type=event_type,
            phase=phase,
            scheduled_time_seconds=scheduled_seconds,
            description=description,
            data=data or {},
        )
        self._events.append(event)
        return event

    def subscribe(
        self,
        event_type: DemoEventType,
        callback: Callable[[DemoEvent], None],
    ) -> None:
        """
        Subscribe to events of a specific type.

        Args:
            event_type: Type of event to subscribe to
            callback: Function to call when event triggers
        """
        if event_type not in self._callbacks:
            self._callbacks[event_type] = []
        self._callbacks[event_type].append(callback)

    def subscribe_all(
        self,
        callback: Callable[[DemoEvent], None],
    ) -> None:
        """Subscribe to all event types."""
        for event_type in DemoEventType:
            self.subscribe(event_type, callback)

    def check_and_trigger(
        self,
        current_sim_seconds: float,
    ) -> list[DemoEvent]:
        """
        Check for and trigger any due events.

        Args:
            current_sim_seconds: Current simulation time in seconds

        Returns:
            List of triggered events
        """
        triggered = []

        # Update current phase based on time
        hour = current_sim_seconds / 3600.0
        if hour < 1:
            self._current_phase = EventPhase.NORMAL_OPS
        elif hour < 2:
            self._current_phase = EventPhase.WEATHER
        elif hour < 3:
            self._current_phase = EventPhase.IROPS
        else:
            self._current_phase = EventPhase.RECOVERY

        # Check each pending event
        for event in self._events:
            if event.triggered:
                continue

            if current_sim_seconds >= event.scheduled_time_seconds:
                event.triggered = True
                event.trigger_time = current_sim_seconds
                triggered.append(event)
                self._events_triggered += 1

                # Log the event
                logger.info(
                    f"[{event.phase.name}] {event.event_type.name}: "
                    f"{event.description}"
                )

                # Call subscribers
                if event.event_type in self._callbacks:
                    for callback in self._callbacks[event.event_type]:
                        try:
                            callback(event)
                        except Exception as e:
                            logger.error(
                                f"Error in event callback for {event.event_type}: {e}"
                            )

        return triggered

    def get_phase_events(self, phase: EventPhase) -> list[DemoEvent]:
        """Get all events for a specific phase."""
        return [e for e in self._events if e.phase == phase]

    def get_upcoming(
        self,
        current_sim_seconds: float,
        count: int = 5,
    ) -> list[DemoEvent]:
        """Get next N upcoming events."""
        pending = [
            e for e in self._events
            if not e.triggered and e.scheduled_time_seconds > current_sim_seconds
        ]
        pending.sort(key=lambda e: e.scheduled_time_seconds)
        return pending[:count]

    def get_metrics(self) -> dict[str, Any]:
        """Get scheduler metrics."""
        return {
            "total_events": len(self._events),
            "triggered": self._events_triggered,
            "pending": len(self.pending_events),
            "current_phase": self._current_phase.name,
            "by_phase": {
                phase.name: len(self.get_phase_events(phase))
                for phase in EventPhase
            },
        }
