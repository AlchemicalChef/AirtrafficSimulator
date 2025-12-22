"""
Main TUI application for ATC Simulator.

Provides a full-screen terminal interface with radar scope,
event log, and dashboard panels.
"""

from __future__ import annotations

import asyncio
import math
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Optional, Any

from rich.console import Console
from rich.live import Live
from rich.layout import Layout
from rich.panel import Panel
from rich.text import Text

from atcsim.tui.config import (
    RadarScopeConfig,
    TUIConfig,
    DEFAULT_RADAR_CONFIG,
    DEFAULT_TUI_CONFIG,
    RADAR_CONFIGS,
    RADAR_CONFIG_NATIONAL,
)
from atcsim.tui.radar_scope import RadarScope
from atcsim.tui.event_log import EventLog, SimulationEventAdapter
from atcsim.tui.panels import (
    create_status_bar,
    create_controller_panel,
    create_crew_panel,
    create_ground_ops_panel,
    create_ground_movement_panel,
    create_fuel_panel,
    create_arrival_panel,
    create_congestion_panel,
    create_runway_safety_panel,
    create_surveillance_panel,
    create_voice_comm_panel,
    create_metrics_bar,
    create_validation_panel,
    create_side_panels,
    create_emergency_comms_panel,
    create_faa_compliance_panel,
    create_runway_ops_panel,
    create_compliance_ops_panel,
    create_tab_bar,
    create_radar_view_bar,
    create_atis_panel,
    create_runway_config_panel,
    create_deicing_panel,
    create_pushback_panel,
    create_environment_panel,
    MetricsSnapshot,
    EmergencyComm,
    RunwayOpsData,
    ComplianceOpsData,
    SurveillanceData,
    VoiceCommData,
    FuelStatusData,
    GroundMovementData,
    CongestionStatusData,
    ATISData,
    RunwayConfigData,
    DeicingData,
    PushbackData,
    EnvironmentData,
)

from atcsim.demo.emergency_manager import EmergencyManager, EmergencyState, EmergencyType
from atcsim.demo.emergency_coordinator import EmergencyCoordinator, ATCInstruction
from atcsim.atc.tfm import TFMManager, create_tfm_manager
from atcsim.demo.event_scheduler import DemoEventType

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine
    from atcsim.core.simulation_manager import SimulationManager
    from atcsim.agents.controller.core import ControllerAgent
    from atcsim.agents.crew_scheduling import CrewScheduler
    from atcsim.agents.airport import AirportAgent
    from atcsim.data.pipelines.weather import WeatherCache
    from atcsim.demo.event_scheduler import DemoEventScheduler
    from atcsim.demo.validation_collector import ValidationCollector
    from atcsim.demo.ground_demo import DemoTurnaroundManager
    from atcsim.demo.arrival_scheduler import ArrivalScheduler
    from atcsim.agents.integration import FacilityController
    from atcsim.surveillance.manager import SurveillanceManager
    from atcsim.voice.manager import VoiceManager
    from atcsim.demo.environment_controller import EnvironmentController


# Airport positions for controller assignment (lat, lon)
AIRPORT_POSITIONS = {
    "JFK": (40.6398, -73.7789),
    "EWR": (40.6895, -74.1745),
    "LGA": (40.7769, -73.8740),
    "TEB": (40.8501, -74.0608),
    "HPN": (41.0670, -73.7076),
    "FRG": (40.7288, -73.4134),
    "CDW": (40.8752, -74.2814),
}


class ATCSimTUI:
    """
    Main TUI application for ATC Simulator.

    Provides a full-screen terminal interface with:
    - Radar scope showing aircraft positions
    - Event log with scrolling events
    - Controller, crew, and ground ops panels
    - Status bar and metrics
    """

    def __init__(
        self,
        engine: "SimulationEngine",
        controllers: Optional[list["ControllerAgent"]] = None,
        facility_controllers: Optional[list["FacilityController"]] = None,
        event_scheduler: Optional["DemoEventScheduler"] = None,
        validation: Optional["ValidationCollector"] = None,
        crew_scheduler: Optional["CrewScheduler"] = None,
        turnaround_manager: Optional["DemoTurnaroundManager"] = None,
        arrival_scheduler: Optional["ArrivalScheduler"] = None,
        surveillance_manager: Optional["SurveillanceManager"] = None,
        voice_manager: Optional["VoiceManager"] = None,
        radar_config: Optional[RadarScopeConfig] = None,
        tui_config: Optional[TUIConfig] = None,
    ):
        """
        Initialize the TUI application.

        Args:
            engine: The simulation engine
            controllers: List of controller agents
            facility_controllers: Optional list of facility controllers for simulation manager
            event_scheduler: Optional demo event scheduler
            validation: Optional validation collector
            crew_scheduler: Optional crew scheduler
            turnaround_manager: Optional turnaround manager
            arrival_scheduler: Optional arrival scheduler for staggered arrivals
            surveillance_manager: Optional surveillance manager for sensor fusion
            voice_manager: Optional voice manager for radio communications
            radar_config: Optional radar scope configuration
            tui_config: Optional TUI configuration
        """
        self.engine = engine
        self.controllers = controllers or []
        self.facility_controllers = facility_controllers or []
        self.event_scheduler = event_scheduler
        self.validation = validation
        self.crew_scheduler = crew_scheduler
        self.turnaround_manager = turnaround_manager
        self.arrival_scheduler = arrival_scheduler
        self.surveillance_manager = surveillance_manager

        # Create default VoiceManager if none provided
        if voice_manager is None:
            from atcsim.voice.manager import create_voice_manager
            # Create voice manager for JFK Tower with common frequencies
            self.voice_manager = create_voice_manager(
                facility_id="KJFK_TWR",
                default_frequencies=[
                    119.1,   # Tower
                    121.9,   # Ground
                    135.05,  # Clearance Delivery
                    123.9,   # Ground (alternate)
                    128.125, # Approach
                ],
            )
        else:
            self.voice_manager = voice_manager

        # Use NATIONAL (all TRACONs) as default radar view
        self.radar_config = radar_config or RADAR_CONFIG_NATIONAL
        self.tui_config = tui_config or DEFAULT_TUI_CONFIG

        self.console = Console()
        self.radar_scope = RadarScope(self.radar_config, console=self.console)
        self.event_log = EventLog(max_entries=self.tui_config.max_event_entries)
        self.event_adapter = SimulationEventAdapter(self.event_log)

        # Initialize simulation manager for flight progression and conflict detection
        self.sim_manager: Optional["SimulationManager"] = None

        # Track traffic history for sparkline
        self._traffic_history: list[int] = []
        self._last_traffic_sample = 0.0

        # Track simulation timing
        self._start_time: float = 0.0
        self._duration_seconds: float = 0.0

        # Panel page navigation (0=Radar, 1=Ops, 2=Fuel, 3=Safety, 4=Tech, 5=Env)
        self._current_page: int = 0
        self._page_count: int = 6

        # Environment controller for page 5
        self.environment_controller: Optional["EnvironmentController"] = None
        self._env_feedback_message: Optional[str] = None
        self._env_feedback_expire: float = 0.0

        # Radar view index (0=National, 1=N90, 2=PHL, 3=Midwest, 4=Northeast)
        self._radar_view_index: int = 0

        # Emergency communications log
        self._emergency_comms: list[EmergencyComm] = []
        self._last_emergency_update: float = 0.0
        self._emergency_phase: dict[str, int] = {}  # Track comm phase per callsign

        # Dynamic emergency manager
        self.emergency_manager = EmergencyManager()
        self.emergency_manager.on_emergency_declared = self._on_emergency_declared
        self.emergency_manager.on_emergency_update = self._on_emergency_update
        self.emergency_manager.on_emergency_resolved = self._on_emergency_resolved

        # Emergency coordinator for ATC response (traffic diversion, ground stops)
        self.emergency_coordinator = EmergencyCoordinator()
        self.emergency_coordinator.connect_emergency_manager(self.emergency_manager)
        self.emergency_coordinator.on_instruction = self._on_atc_instruction
        self.emergency_coordinator.engine = self.engine  # For ground stop holding logic

        # TFM Manager for ground stop coordination (FAA Command Center integration)
        self.tfm_manager = create_tfm_manager(facility_id="N90")
        self.emergency_coordinator.set_tfm_manager(self.tfm_manager)

        # FAA 7110.65 runway operations trackers
        self._init_runway_ops_trackers()

    def _init_runway_ops_trackers(self) -> None:
        """Initialize FAA 7110.65 runway operations trackers."""
        from atcsim.atc.sequencing import (
            RunwayOccupancyTracker,
            LUAWTracker,
            ImmediateTakeoffTracker,
            SimultaneousOperationsLogger,
            ReducedRunwaySeparationTracker,
            PatternWorkTracker,
        )
        from atcsim.atc.separation import WakeFinalApproachMonitor
        from atcsim.atc.go_around import WindShearDetector

        # Runway occupancy tracking (3-10-3)
        self._occupancy_tracker = RunwayOccupancyTracker(airport="N90")

        # LUAW 90-second limit (3-9-4)
        self._luaw_tracker = LUAWTracker(airport="N90")

        # Immediate takeoff (3-9-5)
        self._immediate_tracker = ImmediateTakeoffTracker(airport="N90")

        # Simultaneous operations logging (3-10-4)
        self._simul_ops_logger = SimultaneousOperationsLogger(airport="N90")

        # Reduced runway separation (3-10-6)
        self._rrs_tracker = ReducedRunwaySeparationTracker(airport="N90")

        # Pattern work (3-10-8)
        self._pattern_tracker = PatternWorkTracker(airport="N90")

        # Wake turbulence on final (7-4-4)
        self._wake_monitors: dict[str, WakeFinalApproachMonitor] = {}

        # Wind shear detector (3-1-8b)
        self._wind_shear_detector = WindShearDetector(airport="N90")

    def _collect_runway_ops_data(self) -> RunwayOpsData:
        """Collect current runway operations data for display."""
        data = RunwayOpsData()

        # Runway occupancy
        for runway, occ in self._occupancy_tracker.active_occupancies.items():
            data.occupied_runways.append((
                runway,
                occ.callsign,
                occ.occupancy_seconds,
            ))
        data.extended_alerts = len(self._occupancy_tracker.extended_alerts)

        # LUAW status
        for runway, status in self._luaw_tracker.active_luaw.items():
            data.active_luaw.append((
                runway,
                status.callsign,
                status.get_status(),
                status.time_remaining,
            ))
        data.luaw_compliance_rate = self._luaw_tracker.get_compliance_rate()

        # Immediate takeoff
        for callsign, status in self._immediate_tracker.active_instructions.items():
            data.pending_immediates.append((
                callsign,
                status.runway,
                status.time_remaining,
            ))
        data.immediate_compliance_rate = self._immediate_tracker.get_compliance_rate()

        # Wake turbulence on final
        for runway, monitor in self._wake_monitors.items():
            for cs, (ac, dist) in monitor.aircraft_on_final.items():
                data.aircraft_on_final.append((runway, cs, dist))
            data.wake_advisories += len(monitor.advisories_issued)
            data.wake_violations += len(monitor.violations)

        # Simultaneous operations
        stats = self._simul_ops_logger.get_statistics()
        data.active_simul_ops = stats.get("total_operations", 0)
        data.simul_safety_rate = stats.get("overall_safety_rate", 100.0)

        # Pattern work
        for runway, ops in self._pattern_tracker.active_operations.items():
            for op in ops:
                data.active_patterns.append((
                    op.callsign,
                    runway,
                    op.operation_type.name,
                ))

        # RRS
        rrs_stats = self._rrs_tracker.get_statistics()
        data.active_rrs = rrs_stats.get("active_rrs", 0)
        data.rrs_safety_rate = rrs_stats.get("safety_rate", 100.0)

        # Wind shear alerts
        for runway, alerts in self._wind_shear_detector.active_alerts.items():
            for alert in alerts:
                data.active_wind_shear_alerts.append((
                    alert.runway,
                    alert.alert_type,
                    alert.gain_loss_kts,
                ))

        return data

    def _collect_compliance_ops_data(self) -> ComplianceOpsData:
        """
        Collect extended compliance operations data for the new panel.

        Aggregates data from various FAA 7110.65 enforcement modules:
        - EDCT/Ground Stop (5-7)
        - Emergency Landing Priority (10-1-1)
        - Handoff Acceptance (2-1-17)
        - Stabilized Approach (AC 120-71A)
        - Hold-Short Escalation (2-1-20)
        - Weather/ATIS (3-2-1)
        - Pilot Procedures
        """
        data = ComplianceOpsData()

        # EDCT/Ground Stop (if enforcer available)
        if hasattr(self, 'edct_enforcer') and self.edct_enforcer is not None:
            stats = self.edct_enforcer.get_statistics()
            data.edct_compliance_rate = stats.get('compliance_rate_percent', 100.0)
            data.blocked_departures = stats.get('blocked_departures', 0)

        # TFM Manager for ground stops
        if hasattr(self, 'tfm_manager') and self.tfm_manager is not None:
            data.active_ground_stops = [
                airport for airport, prog in self.tfm_manager.active_programs.items()
                if prog.is_ground_stopped
            ]
            # Collect active EDCTs
            for prog in self.tfm_manager.active_programs.values():
                for slot in prog.slots.values():
                    if slot.edct and not slot.departed:
                        data.active_edcts.append((
                            slot.callsign,
                            slot.edct.strftime('%H%MZ') if slot.edct else "",
                            slot.delay_minutes,
                        ))

        # Emergency Landing Priority
        if hasattr(self, 'emergency_priority_manager') and self.emergency_priority_manager is not None:
            stats = self.emergency_priority_manager.get_statistics()
            data.aircraft_resequenced = stats.get('aircraft_re_sequenced', 0)
            data.priorities_granted = stats.get('priorities_granted', 0)

            # Build emergency queue from active requests
            for i, req in enumerate(self.emergency_priority_manager.get_emergency_aircraft()):
                data.emergency_queue.append((
                    req.callsign,
                    req.priority_level.name,
                    i + 1,
                ))

        # Handoff Acceptance
        if hasattr(self, 'handoff_verifier') and self.handoff_verifier is not None:
            stats = self.handoff_verifier.get_statistics()
            data.handoff_acceptance_rate = stats.get('acceptance_rate', 100.0)
            data.handoff_timeouts = stats.get('timeouts', 0)

            # Get pending handoffs
            for callsign, record in self.handoff_verifier.pending_handoffs.items():
                wait_sec = (datetime.now(timezone.utc) - record.initiation_time).total_seconds()
                data.pending_handoffs.append((
                    callsign,
                    record.receiving_facility,
                    wait_sec,
                ))

        # Stabilized Approach
        if hasattr(self, 'approach_enforcer') and self.approach_enforcer is not None:
            stats = self.approach_enforcer.get_statistics()
            data.unstabilized_approaches = stats.get('unstabilized_count', 0)
            data.go_arounds_initiated = stats.get('go_arounds', 0)

            # Get active gate violations
            for violation in self.approach_enforcer.gate_violations[-3:]:
                data.gate_violations.append((
                    violation.callsign,
                    violation.gate,
                    violation.altitude,
                ))

        # Hold-Short Escalation
        if hasattr(self, 'hold_short_manager') and self.hold_short_manager is not None:
            stats = self.hold_short_manager.get_statistics()
            data.current_escalation_level = stats.get('current_level', 0)
            data.readback_error_count = stats.get('total_errors', 0)
            data.supervisor_notified = stats.get('supervisor_notified', False)

        # Weather/ATIS Enhancer
        if hasattr(self, 'atis_enhancer') and self.atis_enhancer is not None:
            # Get active weather alerts
            for alert in self.atis_enhancer.active_alerts[:3]:
                data.active_weather_alerts.append((
                    alert.runway or "ALL",
                    alert.alert_type,
                ))
            data.braking_action = getattr(self.atis_enhancer, 'braking_action', 'GOOD')
            data.pirep_count = len(getattr(self.atis_enhancer, 'pireps', []))

        # Weather Cache with location-filtered PIREPs
        if hasattr(self, 'weather_cache') and self.weather_cache is not None:
            # Get radar view center position for filtering
            center_lat = self.radar_config.center_lat
            center_lon = self.radar_config.center_lon
            radius_nm = min(self.radar_config.range_nm, 150)  # Cap at 150nm

            # Get location-filtered PIREPs
            filtered_pireps = self.weather_cache.get_pireps(
                lat=center_lat, lon=center_lon, radius_nm=radius_nm
            )
            data.pirep_count = len(filtered_pireps)

            # Extract PIREP details for display
            for pirep in filtered_pireps[:5]:
                turb = pirep.turbulence_intensity.name if pirep.turbulence_intensity else "NONE"
                icing = pirep.icing_intensity.name if pirep.icing_intensity else "NONE"
                data.nearby_pireps.append((
                    pirep.location or "UNK",
                    pirep.altitude_ft or 0,
                    turb,
                    icing,
                ))

        # Pilot Procedure Violations
        if hasattr(self, 'pilot_procedure_enforcer') and self.pilot_procedure_enforcer is not None:
            stats = self.pilot_procedure_enforcer.get_statistics()
            data.speed_violations = stats.get('speed_violations', 0)
            data.configuration_violations = stats.get('config_violations', 0)

        # Climb Gradient Enforcer
        if hasattr(self, 'climb_gradient_enforcer') and self.climb_gradient_enforcer is not None:
            stats = self.climb_gradient_enforcer.get_statistics()
            data.gradient_alternatives_issued = stats.get('alternatives_issued', 0)

        return data

    def _collect_surveillance_data(self) -> SurveillanceData:
        """Collect surveillance system status for display.

        Returns:
            SurveillanceData with current sensor fusion status
        """
        if not self.surveillance_manager:
            return SurveillanceData()

        # Get fused tracks
        fused_tracks = self.surveillance_manager.get_fused_tracks()
        status = self.surveillance_manager.get_status()
        health = self.surveillance_manager.get_health_status()

        # Build sensor list from health status
        sensors = []
        for sensor_name, sensor_health in health.items():
            status_str = "OK" if sensor_health.operational else "FAIL"
            if sensor_health.degraded:
                status_str = "DEGRADED"
            sensors.append((
                sensor_health.sensor_id,
                sensor_name,
                status_str,
                sensor_health.tracks_reported,
            ))

        # Count tracks by quality
        high_quality = sum(1 for t in fused_tracks if hasattr(t, 'quality') and t.quality.name in ('HIGH', 'EXCELLENT'))
        low_quality = sum(1 for t in fused_tracks if hasattr(t, 'quality') and t.quality.name in ('LOW', 'DEGRADED'))

        # Detect sensor failures
        sensor_failures = [
            (h.sensor_id, "OFFLINE")
            for h in health.values()
            if not h.operational
        ]

        return SurveillanceData(
            adsb_tracks=health.get("adsb", type("", (), {"tracks_reported": 0})).tracks_reported,
            radar_tracks=health.get("radar", type("", (), {"tracks_reported": 0})).tracks_reported,
            mlat_tracks=health.get("mlat", type("", (), {"tracks_reported": 0})).tracks_reported,
            fused_tracks=status.fused_tracks,
            coasting_tracks=0,  # Would need track coasting logic
            sensors=sensors,
            high_quality_tracks=high_quality,
            low_quality_tracks=low_quality,
            sensor_failures=sensor_failures,
        )

    def _collect_voice_data(self) -> VoiceCommData:
        """Collect voice communications data for display.

        Returns:
            VoiceCommData with current voice system status
        """
        if not self.voice_manager:
            return VoiceCommData()

        data = self.voice_manager.get_data()

        # Common frequency name mapping
        freq_names = {
            119.1: "TWR",
            121.9: "GND",
            135.05: "CD",
            123.9: "GND2",
            128.125: "APP",
            125.95: "DEP",
            127.4: "APP2",
            120.4: "TWR2",
            118.85: "ATIS",
            121.5: "GUARD",
        }

        # Convert active frequencies to expected format (freq, name, count)
        active_freqs = []
        for freq in data.active_frequencies:
            # Count aircraft assigned to this frequency
            count = sum(
                1 for cs, f in getattr(self.voice_manager, '_aircraft_frequencies', {}).items()
                if f == freq
            )
            name = freq_names.get(freq, f"F{freq:.1f}")
            active_freqs.append((freq, name, count))

        # Build NORDO list with duration
        nordo_list = []
        for callsign in data.nordo_aircraft:
            nordo_list.append((callsign, "DETECTION", 0.0))

        return VoiceCommData(
            active_frequencies=active_freqs,
            stuck_mic_active=data.stuck_mic_detected,
            nordo_aircraft=nordo_list,
            readbacks_pending=data.pending_readbacks,
            readback_accuracy_pct=100.0 if data.stats.readbacks_correct + data.stats.readbacks_incorrect == 0
                else (data.stats.readbacks_correct /
                      (data.stats.readbacks_correct + data.stats.readbacks_incorrect)) * 100,
        )

    def _collect_atis_data(self) -> ATISData:
        """Collect ATIS data for display.

        Returns:
            ATISData with current ATIS broadcast information
        """
        # Try to get ATIS manager from engine or simulation
        atis_manager = getattr(self.engine, 'atis_manager', None)
        if atis_manager is None:
            atis_manager = getattr(self, 'atis_manager', None)

        if atis_manager is None:
            # Return default ATIS with current runway config from engine
            arrival_rwys = []
            departure_rwys = []

            # Get runway configuration if available
            if hasattr(self.engine, 'runway_config_manager'):
                config = self.engine.runway_config_manager.get_current_config()
                if config:
                    arrival_rwys = config.arrival_runways
                    departure_rwys = config.departure_runways

            return ATISData(
                airport_icao="KJFK",
                information_letter="A",
                phonetic_letter="ALPHA",
                issue_time=datetime.now(timezone.utc).strftime("%H%M"),
                wind_direction=280,
                wind_speed=12,
                visibility_sm=10.0,
                ceiling_ft=3500,
                sky_conditions="FEW035 SCT080",
                altimeter_inhg=29.92,
                arrival_runways=arrival_rwys or ["4R", "4L"],
                departure_runways=departure_rwys or ["4L", "31L"],
                approaches_in_use=[("4R", "ILS"), ("4L", "RNAV")],
                d_atis_available=True,
            )

        # Get ATIS from manager
        current_atis = atis_manager.get_current_atis()
        if not current_atis:
            return ATISData()

        return ATISData(
            airport_icao=current_atis.airport_icao,
            information_letter=current_atis.information_letter,
            phonetic_letter=current_atis.phonetic_letter,
            issue_time=current_atis.issue_time.strftime("%H%M") if current_atis.issue_time else "",
            wind_direction=current_atis.wind_direction,
            wind_speed=current_atis.wind_speed,
            wind_gust=current_atis.wind_gust,
            visibility_sm=current_atis.visibility_sm,
            ceiling_ft=current_atis.ceiling_ft,
            sky_conditions=" ".join(current_atis.sky_conditions),
            altimeter_inhg=current_atis.altimeter_inhg,
            weather_phenomena=" ".join(current_atis.weather_phenomena),
            arrival_runways=current_atis.configuration.arrival_runways,
            departure_runways=current_atis.configuration.departure_runways,
            active_notams=len(current_atis.notams),
            d_atis_available=current_atis.d_atis_available,
        )

    def _collect_runway_config_data(self) -> RunwayConfigData:
        """Collect runway configuration data for display.

        Returns:
            RunwayConfigData with current runway configuration
        """
        config_manager = getattr(self.engine, 'runway_config_manager', None)
        if config_manager is None:
            config_manager = getattr(self, 'runway_config_manager', None)

        if config_manager is None:
            # Return default configuration
            return RunwayConfigData(
                config_name="West Plan",
                config_reason="Wind",
                arrival_runways=["4R", "4L"],
                departure_runways=["4L", "31L"],
                wind_direction=280,
                wind_speed=12,
                tailwind_component=2,
                crosswind_component=8,
            )

        current_config = config_manager.get_current_config()
        if not current_config:
            return RunwayConfigData()

        return RunwayConfigData(
            config_name=current_config.name,
            config_reason=current_config.reason.name if hasattr(current_config.reason, 'name') else str(current_config.reason),
            arrival_runways=current_config.arrival_runways,
            departure_runways=current_config.departure_runways,
            wind_direction=getattr(config_manager, '_last_wind_direction', None),
            wind_speed=getattr(config_manager, '_last_wind_speed', None),
            config_changes_today=len(getattr(config_manager, '_config_history', [])),
        )

    def _collect_deicing_data(self) -> DeicingData:
        """Collect de-icing operations data for display.

        Returns:
            DeicingData with current de-icing status
        """
        deicing_manager = getattr(self.engine, 'deicing_manager', None)
        if deicing_manager is None:
            deicing_manager = getattr(self, 'deicing_manager', None)

        if deicing_manager is None:
            # Return empty data when no manager available
            return DeicingData(
                pads_available=2,
                pads_total=2,
                pad_status=[("Pad 1", "AVAIL", ""), ("Pad 2", "AVAIL", "")],
            )

        # Get data from deicing manager
        active = []
        for op in getattr(deicing_manager, '_active_operations', {}).values():
            hot_remaining = 0.0
            if hasattr(op, 'holdover_time') and op.holdover_time:
                elapsed = (datetime.now(timezone.utc) - op.application_time).total_seconds() / 60.0
                hot_remaining = max(0, op.holdover_time.max_minutes - elapsed)
            active.append((
                op.callsign,
                op.fluid_type.name if hasattr(op.fluid_type, 'name') else str(op.fluid_type),
                hot_remaining,
                op.phase.name if hasattr(op.phase, 'name') else str(op.phase),
            ))

        return DeicingData(
            active_deicing=active,
            pads_available=getattr(deicing_manager, '_pads_available', 2),
            pads_total=getattr(deicing_manager, '_pads_total', 2),
            aircraft_deiced_today=getattr(deicing_manager, '_aircraft_deiced_today', 0),
        )

    def _collect_pushback_data(self) -> PushbackData:
        """Collect pushback operations data for display.

        Returns:
            PushbackData with current pushback status
        """
        pushback_manager = getattr(self.engine, 'pushback_manager', None)
        if pushback_manager is None:
            pushback_manager = getattr(self, 'pushback_manager', None)

        # Check turnaround manager for pushback data
        if pushback_manager is None and self.turnaround_manager:
            pushback_manager = getattr(self.turnaround_manager, 'pushback_manager', None)

        if pushback_manager is None:
            # Return empty data
            return PushbackData(
                tugs_available=4,
                tugs_total=6,
            )

        # Get active pushbacks
        active = []
        for op in getattr(pushback_manager, '_active_pushbacks', {}).values():
            elapsed = 0.0
            pct = 0.0
            if op.started_at:
                elapsed = (datetime.now(timezone.utc) - op.started_at).total_seconds()
                expected = op.expected_duration.total_seconds() if op.expected_duration else 300
                pct = min(100, (elapsed / expected) * 100)
            active.append((
                op.callsign,
                op.gate,
                op.phase.name if hasattr(op.phase, 'name') else str(op.phase),
                elapsed,
                pct,
            ))

        # Get queue
        queue = []
        for op in getattr(pushback_manager, '_pushback_queue', []):
            wait = 0.0
            if op.requested_at:
                wait = (datetime.now(timezone.utc) - op.requested_at).total_seconds() / 60.0
            queue.append((op.callsign, op.gate, wait))

        return PushbackData(
            active_pushbacks=active,
            pushback_queue=queue,
            queue_length=len(queue),
            tugs_available=getattr(pushback_manager, '_tugs_available', 4),
            tugs_total=getattr(pushback_manager, '_tugs_total', 6),
            pushbacks_completed_today=getattr(pushback_manager, '_pushbacks_completed_today', 0),
        )

    def _collect_environment_data(self, elapsed_seconds: float) -> EnvironmentData:
        """Collect environment control data for display.

        Args:
            elapsed_seconds: Current elapsed simulation time

        Returns:
            EnvironmentData with current environment state
        """
        # Check for expired feedback message
        feedback_msg = None
        if self._env_feedback_message and elapsed_seconds < self._env_feedback_expire:
            feedback_msg = self._env_feedback_message
        elif self._env_feedback_message:
            self._env_feedback_message = None

        if not self.environment_controller:
            return EnvironmentData(feedback_message=feedback_msg)

        ec = self.environment_controller
        aircraft_list = self.engine.get_all_aircraft()

        # Build closed runways list as tuples
        closed_rwys = [(rwy, reason) for rwy, reason in ec.closed_runways.items()]

        return EnvironmentData(
            # Weather
            wind_direction=ec.weather_state.wind_direction,
            wind_speed_kt=ec.weather_state.wind_speed_kt,
            visibility_sm=ec.weather_state.visibility_sm,
            ceiling_ft=ec.weather_state.ceiling_ft,
            precipitation=ec.weather_state.precipitation,
            flight_rules=ec.weather_state.flight_rules,
            # Traffic
            arrivals_spawned=ec.arrivals_spawned,
            departures_spawned=ec.departures_spawned,
            emergencies_active=ec.get_active_emergencies_count(),
            total_aircraft=len(aircraft_list),
            # Operations
            closed_runways=closed_rwys,
            ground_stops=ec.ground_stops.copy(),
            failed_equipment=ec.failed_equipment.copy(),
            # Menu state
            current_menu=ec.menu_state.current_menu,
            edit_mode=ec.menu_state.edit_mode,
            feedback_message=feedback_msg,
        )

    def _handle_env_key(self, key: str, elapsed_seconds: float) -> None:
        """Handle keyboard input for environment control page.

        Args:
            key: Key pressed
            elapsed_seconds: Current elapsed simulation time
        """
        if not self.environment_controller:
            return

        result = self.environment_controller.handle_key(key)

        if result == "EXIT":
            # Go back to main menu, not exit app
            pass
        elif result:
            # Show feedback message for 3 seconds
            self._env_feedback_message = result
            self._env_feedback_expire = elapsed_seconds + 3.0

    def _collect_fuel_data(self) -> FuelStatusData:
        """Collect fuel status data for display.

        Returns:
            FuelStatusData with current fuel monitoring status
        """
        from atcsim.core.fuel_thresholds import FuelThresholdStatus

        aircraft_list = self.engine.get_all_aircraft()
        if not aircraft_list:
            return FuelStatusData()

        aircraft_fuel = []
        minimum_fuel_advisories = []
        fuel_emergencies = []
        low_fuel_count = 0
        total_fuel_percent = 0.0
        tracked_count = 0

        for aircraft in aircraft_list:
            fuel_remaining = aircraft.state.fuel_remaining
            if fuel_remaining <= 0:
                continue

            tracked_count += 1

            # Estimate endurance (simplified - assume 150 lbs/min average)
            endurance_min = fuel_remaining / 150.0

            # Determine status from tactical monitor if available
            status = "NORMAL"
            if aircraft.tactical_fuel_monitor:
                monitor_status = aircraft.tactical_fuel_monitor.get_status()
                if monitor_status.level == FuelThresholdStatus.EMERGENCY:
                    status = "EMERGENCY"
                    fuel_emergencies.append((aircraft.callsign, endurance_min, 155))
                elif monitor_status.level == FuelThresholdStatus.MINIMUM:
                    status = "MINIMUM"
                    minimum_fuel_advisories.append((aircraft.callsign, endurance_min))
                elif monitor_status.level == FuelThresholdStatus.LOW:
                    status = "MONITOR"
                    low_fuel_count += 1

            # Add to monitored list (sort by lowest endurance)
            aircraft_fuel.append((aircraft.callsign, fuel_remaining, endurance_min, status))

            # Calculate fuel percentage (simplified - assume 50k lbs capacity)
            fuel_pct = min(100, (fuel_remaining / 50000.0) * 100)
            total_fuel_percent += fuel_pct

        avg_fuel_pct = total_fuel_percent / tracked_count if tracked_count > 0 else 100.0

        return FuelStatusData(
            aircraft_fuel=sorted(aircraft_fuel, key=lambda x: x[2])[:10],  # Top 10 by lowest endurance
            minimum_fuel_advisories=minimum_fuel_advisories,
            fuel_emergencies=fuel_emergencies,
            low_fuel_count=low_fuel_count,
            avg_fuel_percent=avg_fuel_pct,
            total_aircraft=tracked_count,
        )

    def _collect_congestion_data(self) -> CongestionStatusData:
        """Collect congestion monitoring data for display.

        Per FAA 7110.65 5-4 Traffic Management.

        Returns:
            CongestionStatusData with current congestion status
        """
        from atcsim.entities.aircraft import FlightPhase

        aircraft_list = self.engine.get_all_aircraft()

        # Count aircraft by state
        total_airborne = 0
        total_ground = 0
        total_holding = 0

        # Track per-airport queues
        airport_queues: dict[str, dict[str, int]] = {}

        for aircraft in aircraft_list:
            phase = aircraft.phase

            if phase == FlightPhase.HOLDING:
                total_holding += 1
                total_airborne += 1
            elif phase.is_on_ground:
                total_ground += 1
            else:
                total_airborne += 1

            # Track departures at origin
            origin = getattr(aircraft, 'origin', None)
            if origin and phase in (
                FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK,
                FlightPhase.TAXI_OUT, FlightPhase.HOLDING_SHORT
            ):
                if origin not in airport_queues:
                    airport_queues[origin] = {'dep': 0, 'arr': 0}
                airport_queues[origin]['dep'] += 1

            # Track arrivals at destination
            dest = getattr(aircraft, 'destination', None)
            if dest and phase in (FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH):
                if dest not in airport_queues:
                    airport_queues[dest] = {'dep': 0, 'arr': 0}
                airport_queues[dest]['arr'] += 1

        # Build airport congestion list
        airports = []
        for icao, queues in sorted(airport_queues.items()):
            total_queue = queues['dep'] + queues['arr']
            # Estimate utilization based on queue size
            util = min(100.0, total_queue * 10.0)  # 10% per queued aircraft

            # Determine level
            if util >= 90:
                level = "RED"
            elif util >= 75:
                level = "ORANGE"
            elif util >= 50:
                level = "YELLOW"
            else:
                level = "GREEN"

            # Estimate delay (2 min per aircraft in queue)
            delay = total_queue * 2.0

            airports.append((icao, level, util, total_queue, delay))

        # Sort by utilization (most congested first)
        airports.sort(key=lambda x: x[2], reverse=True)

        return CongestionStatusData(
            airports=airports[:4],  # Top 4 most congested
            total_airborne=total_airborne,
            total_ground=total_ground,
            total_holding=total_holding,
            airports_at_capacity=sum(1 for a in airports if a[1] in ("RED", "ORANGE")),
            airports_ground_stopped=0,  # Would be set from TFM manager
            system_avg_delay_min=sum(a[4] for a in airports) / len(airports) if airports else 0.0,
        )

    def _collect_ground_movement_data(self) -> GroundMovementData:
        """Collect ground movement data for display.

        Gathers data about aircraft taxiing, pushback, hold-short,
        and deicing operations per FAA 7110.65 Chapter 3-7.

        Returns:
            GroundMovementData with current ground operations status
        """
        from atcsim.entities.aircraft import FlightPhase

        aircraft_list = self.engine.get_all_aircraft()

        # Initialize lists
        active_taxi_departures = []
        active_taxi_arrivals = []
        active_pushbacks = []
        aircraft_holding_short = []
        aircraft_deicing = []

        # Collect data based on flight phase
        for aircraft in aircraft_list:
            callsign = aircraft.callsign
            phase = aircraft.phase

            # Determine gate/runway (simplified - use destination or origin)
            gate = getattr(aircraft, 'gate', 'A1')
            if hasattr(aircraft, 'origin'):
                gate = aircraft.origin[-2:] if aircraft.origin else 'A1'

            runway = "13L"  # Default runway
            if hasattr(aircraft, 'assigned_runway'):
                runway = aircraft.assigned_runway or "13L"

            if phase == FlightPhase.PUSHBACK:
                # Simulate pushback progress based on time in phase
                pct = 50.0  # Would track actual progress
                active_pushbacks.append((callsign, gate, "PUSHING", pct))

            elif phase == FlightPhase.TAXI_OUT:
                active_taxi_departures.append((callsign, gate, runway))

            elif phase == FlightPhase.HOLDING_SHORT:
                aircraft_holding_short.append((callsign, runway))

            elif phase == FlightPhase.TAXI_IN:
                active_taxi_arrivals.append((callsign, runway, gate))

            elif phase == FlightPhase.PREFLIGHT:
                # Could be deicing in winter ops
                pass

        # Get tug/deice info from ground systems if available
        tugs_available = 4
        tugs_total = 6
        pushback_queue = max(0, len([a for a in aircraft_list if a.phase == FlightPhase.PREFLIGHT]) - tugs_available)

        deice_pads_available = 2
        deice_pads_total = 3
        deice_queue = 0

        return GroundMovementData(
            active_taxi_departures=active_taxi_departures,
            active_taxi_arrivals=active_taxi_arrivals,
            pending_crossings=[],
            crossing_queue_length=0,
            runway_crossing_clearances=0,
            active_pushbacks=active_pushbacks,
            tugs_available=tugs_available,
            tugs_total=tugs_total,
            pushback_queue=pushback_queue,
            aircraft_deicing=aircraft_deicing,
            deice_queue_length=deice_queue,
            deice_pads_available=deice_pads_available,
            deice_pads_total=deice_pads_total,
            aircraft_holding_short=aircraft_holding_short,
            active_hot_spot_alerts=0,
        )

    def _update_runway_ops_trackers(self, elapsed_seconds: float) -> None:
        """
        Update runway operations trackers based on current aircraft state.

        Tracks aircraft on runways, final approach, and patterns to
        populate the runway ops panel with live data.

        Args:
            elapsed_seconds: Current elapsed simulation time
        """
        from atcsim.entities.aircraft import FlightPhase
        from atcsim.atc.sequencing import OperationType
        from atcsim.atc.separation import WakeFinalApproachMonitor

        aircraft_list = self.engine.get_all_aircraft()

        # Track aircraft phases and update trackers
        for aircraft in aircraft_list:
            callsign = aircraft.callsign
            phase = aircraft.phase

            # Determine runway from destination or position
            runway = "13L"  # Default, would be extracted from clearance in production

            # Runway occupancy - track landing roll and takeoff roll
            if phase == FlightPhase.LANDING_ROLL:
                if not self._occupancy_tracker.is_runway_occupied(runway):
                    self._occupancy_tracker.start_occupancy(
                        callsign, runway, OperationType.ARRIVAL, aircraft.category
                    )
            elif phase == FlightPhase.TAKEOFF_ROLL:
                if not self._occupancy_tracker.is_runway_occupied(runway):
                    self._occupancy_tracker.start_occupancy(
                        callsign, runway, OperationType.DEPARTURE, aircraft.category
                    )
            elif phase == FlightPhase.TAXI_IN:
                # Aircraft cleared runway after landing
                if self._occupancy_tracker.get_occupying_aircraft(runway) == callsign:
                    self._occupancy_tracker.end_occupancy(runway)
            elif phase == FlightPhase.INITIAL_CLIMB:
                # Aircraft airborne after takeoff
                if self._occupancy_tracker.get_occupying_aircraft(runway) == callsign:
                    self._occupancy_tracker.end_occupancy(runway)

            # Wake turbulence on final - track aircraft on final approach
            if phase == FlightPhase.FINAL_APPROACH:
                if runway not in self._wake_monitors:
                    self._wake_monitors[runway] = WakeFinalApproachMonitor(runway=runway)

                monitor = self._wake_monitors[runway]

                # Calculate distance to threshold (simplified)
                altitude = aircraft.state.position.altitude_msl
                # Assume 3-degree glideslope, ~318ft per nm
                distance_to_threshold = altitude / 318.0

                if callsign not in monitor.aircraft_on_final:
                    monitor.add_aircraft_on_final(aircraft, distance_to_threshold)
                else:
                    monitor.update_position(callsign, aircraft, distance_to_threshold)

            elif phase == FlightPhase.LANDING_ROLL:
                # Remove from final approach monitoring
                for monitor in self._wake_monitors.values():
                    monitor.remove_aircraft(callsign)

            # LUAW - track aircraft holding short (would be based on clearance in production)
            if phase == FlightPhase.HOLDING_SHORT:
                if not self._luaw_tracker.is_luaw_active(runway):
                    # Check if there's traffic that would require LUAW
                    # For demo, just track if aircraft is holding
                    pass  # Would issue LUAW based on traffic situation

            # Clear LUAW when takeoff roll begins
            if phase == FlightPhase.TAKEOFF_ROLL:
                if self._luaw_tracker.get_luaw_aircraft(runway) == callsign:
                    self._luaw_tracker.clear_for_takeoff(runway, callsign)

        # Check for LUAW expirations
        self._luaw_tracker.check_all_luaw()

        # Check for immediate takeoff non-compliance
        self._immediate_tracker.check_pending_immediates()

    def _get_phase_name(self) -> str:
        """Get the current simulation phase name."""
        if self.event_scheduler:
            return self.event_scheduler.current_phase.name
        return "NORMAL_OPS"

    def _get_time_scale(self) -> float:
        """Get the current time scale."""
        stats = self.engine.get_statistics()
        return stats.get('time_scale', 60.0)

    def _get_tick_count(self) -> int:
        """Get the current tick count."""
        stats = self.engine.get_statistics()
        return stats.get('tick_count', 0)

    def _collect_metrics(self, elapsed_seconds: float) -> MetricsSnapshot:
        """Collect current metrics for display."""
        from atcsim.entities.aircraft import FlightPhase

        aircraft_list = self.engine.get_all_aircraft()

        departures = arrivals = overflights = ground = holding = 0
        emergency = False

        for ac in aircraft_list:
            if ac.squawk_code == "7700":
                emergency = True

            phase = ac.phase
            if phase in (FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
                         FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
                         FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
                departures += 1
            elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH,
                           FlightPhase.FINAL_APPROACH, FlightPhase.LANDING_ROLL,
                           FlightPhase.TAXI_IN):
                arrivals += 1
            elif phase == FlightPhase.CRUISE:
                overflights += 1
            elif phase == FlightPhase.HOLDING:
                holding += 1
            elif phase == FlightPhase.PARKED:
                ground += 1

        # Sample traffic history every 30 simulation seconds
        if elapsed_seconds - self._last_traffic_sample >= 30:
            self._traffic_history.append(len(aircraft_list))
            self._last_traffic_sample = elapsed_seconds
            # Keep last 12 samples
            if len(self._traffic_history) > 12:
                self._traffic_history = self._traffic_history[-12:]

        # Get TCAS and conflict counts from validation if available
        conflicts = 0
        tcas_events = 0
        if self.validation and hasattr(self.validation, 'metrics'):
            safety = self.validation.metrics.safety
            conflicts = sum(safety.conflicts_by_severity.values())
            tcas_events = safety.tcas_ras_total

        return MetricsSnapshot(
            aircraft_count=len(aircraft_list),
            departures=departures,
            arrivals=arrivals,
            overflights=overflights,
            ground=ground,
            holding=holding,
            emergency=emergency,
            conflicts=conflicts,
            tcas_events=tcas_events,
            events_processed=self.engine.get_statistics().get('events_processed', 0),
            traffic_history=self._traffic_history.copy(),
        )

    def _build_status_bar(self, elapsed_seconds: float) -> Panel:
        """Build the status bar panel."""
        status_text = create_status_bar(
            elapsed_seconds=elapsed_seconds,
            duration_seconds=self._duration_seconds,
            phase_name=self._get_phase_name(),
            time_scale=self._get_time_scale(),
            tick_count=self._get_tick_count(),
        )
        return Panel(
            status_text,
            border_style="blue",
            padding=(0, 1),
        )

    def _build_radar_scope(self) -> Panel:
        """Build the radar scope panel."""
        aircraft_list = self.engine.get_all_aircraft()

        # Get conflict callsigns if validation available
        conflict_callsigns: set[str] = set()
        # Could extract from validation.metrics.safety if tracking individual conflicts

        return self.radar_scope.render(aircraft_list, conflict_callsigns)

    def next_page(self) -> None:
        """Switch to next panel page (wraps around)."""
        self._current_page = (self._current_page + 1) % self._page_count

    def prev_page(self) -> None:
        """Switch to previous panel page (wraps around)."""
        self._current_page = (self._current_page - 1) % self._page_count

    def set_radar_view(self, index: int) -> None:
        """
        Switch to a specific radar view.

        Args:
            index: View index (0=National, 1=N90, 2=PHL, 3=Midwest, 4=Northeast)
        """
        if 0 <= index < len(RADAR_CONFIGS):
            self._radar_view_index = index
            self.radar_config = RADAR_CONFIGS[index]
            self.radar_scope = RadarScope(self.radar_config, console=self.console)

    def register_airport_agent(self, airport_agent: "AirportAgent") -> None:
        """
        Register an airport agent for event integration.

        Connects gate reassignment events to the TUI event log.

        Args:
            airport_agent: The AirportAgent to register
        """
        airport_agent.on_gate_reassignment(self.event_adapter.on_gate_reassignment)

    def set_weather_cache(self, weather_cache: "WeatherCache") -> None:
        """
        Set the weather cache for location-filtered PIREP display.

        Args:
            weather_cache: WeatherCache instance with PIREP data
        """
        self.weather_cache = weather_cache

    def _start_keyboard_listener(self) -> None:
        """Start background thread for keyboard input."""
        import threading

        self._quit_requested = False
        self._keyboard_thread_running = True
        self._current_elapsed: float = 0.0  # Track elapsed time for env key handling

        def keyboard_loop():
            import sys
            import os
            import tty
            import termios

            fd = sys.stdin.fileno()
            old_settings = termios.tcgetattr(fd)

            try:
                tty.setcbreak(fd)

                while self._keyboard_thread_running:
                    try:
                        # Read with small timeout using select
                        import select
                        readable, _, _ = select.select([sys.stdin], [], [], 0.1)
                        if not readable:
                            continue

                        data = os.read(fd, 10)
                        if not data:
                            continue

                        chars = data.decode('utf-8', errors='ignore')

                        # Environment control page (page 5) - special key handling
                        if self._current_page == 5:
                            # Check if in edit mode for arrow key value adjustment
                            in_edit_mode = (
                                self.environment_controller and
                                self.environment_controller.menu_state.edit_mode
                            )

                            # Arrow keys: adjust values in edit mode, navigate pages otherwise
                            is_arrow_key = '\x1b[' in chars

                            if is_arrow_key:
                                if in_edit_mode:
                                    if '\x1b[C' in chars:  # Right arrow
                                        self._handle_env_key("right", self._current_elapsed)
                                        continue
                                    elif '\x1b[D' in chars:  # Left arrow
                                        self._handle_env_key("left", self._current_elapsed)
                                        continue
                                # Not in edit mode - let arrow keys fall through to normal navigation
                                # Don't continue here, let normal handling below process it
                            elif 'Q' in chars:
                                # Check if in submenu - go back, otherwise quit
                                if self.environment_controller and self.environment_controller.menu_state.current_menu != "main":
                                    self._handle_env_key("q", self._current_elapsed)
                                    continue
                                else:
                                    self._quit_requested = True
                                    break
                            elif 'q' in chars:
                                # lowercase q goes back in env menu if in submenu
                                if self.environment_controller and self.environment_controller.menu_state.current_menu != "main":
                                    self._handle_env_key("q", self._current_elapsed)
                                    continue
                                # On main menu, q quits the app
                                else:
                                    self._quit_requested = True
                                    break
                            elif '\r' in chars or '\n' in chars:
                                self._handle_env_key("enter", self._current_elapsed)
                                continue
                            elif not is_arrow_key:
                                # Forward alphanumeric keys to env handler (but not arrow key sequences)
                                handled = False
                                for c in chars.lower():
                                    if c.isalnum():
                                        self._handle_env_key(c, self._current_elapsed)
                                        handled = True
                                if handled:
                                    continue

                        # Normal page navigation
                        # Handle escape sequences (arrow keys)
                        if '\x1b[C' in chars:  # Right arrow
                            self.next_page()
                        elif '\x1b[D' in chars:  # Left arrow
                            self.prev_page()
                        elif 'q' in chars.lower():
                            self._quit_requested = True
                            break
                        # Handle number keys 1-5 for radar view switching (only on radar page)
                        elif self._current_page == 0:
                            if '1' in chars:
                                self.set_radar_view(0)  # National
                            elif '2' in chars:
                                self.set_radar_view(1)  # N90
                            elif '3' in chars:
                                self.set_radar_view(2)  # PHL
                            elif '4' in chars:
                                self.set_radar_view(3)  # Midwest
                            elif '5' in chars:
                                self.set_radar_view(4)  # Northeast

                    except (OSError, IOError):
                        continue

            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)

        self._keyboard_thread = threading.Thread(target=keyboard_loop, daemon=True)
        self._keyboard_thread.start()

    def _stop_keyboard_listener(self) -> None:
        """Stop the keyboard listener thread."""
        self._keyboard_thread_running = False
        if hasattr(self, '_keyboard_thread'):
            self._keyboard_thread.join(timeout=0.5)

    def _build_side_panels(self, elapsed_seconds: float = 0.0) -> Layout:
        """Build the side panels layout for current page.

        Args:
            elapsed_seconds: Current elapsed simulation time
        """
        layout = Layout()

        # Start with tab bar at top
        panels = [Layout(create_tab_bar(self._current_page), size=3)]

        # Add panels based on current page
        # Page 0 (Radar) is handled in build_layout - shows full radar
        if self._current_page == 1:  # Ops
            # Create row layouts for better organization
            ops_row1 = Layout(name="ops_row1")
            ops_row1.split_row(
                Layout(create_atis_panel(self._collect_atis_data()), name="atis"),
                Layout(create_runway_config_panel(self._collect_runway_config_data()), name="rwy_config"),
            )
            ops_row2 = Layout(name="ops_row2")
            ops_row2.split_row(
                Layout(create_pushback_panel(self._collect_pushback_data()), name="pushback"),
                Layout(create_deicing_panel(self._collect_deicing_data()), name="deicing"),
            )
            panels.extend([
                Layout(create_controller_panel(self.controllers), size=5),
                Layout(ops_row1, size=12),
                Layout(ops_row2, size=12),
                Layout(create_ground_movement_panel(self._collect_ground_movement_data()), size=8),
            ])
        elif self._current_page == 2:  # Fuel
            # Split fuel and congestion side by side
            fuel_row = Layout(name="fuel_row")
            fuel_row.split_row(
                Layout(create_fuel_panel(self._collect_fuel_data()), name="fuel"),
                Layout(create_congestion_panel(self._collect_congestion_data()), name="congestion"),
            )
            panels.extend([
                Layout(fuel_row, size=12),
                Layout(create_arrival_panel(None), size=10),
                Layout(create_faa_compliance_panel(self.validation), size=8),
            ])
        elif self._current_page == 3:  # Safety
            # Add runway config to safety page for quick reference
            safety_row = Layout(name="safety_row")
            safety_row.split_row(
                Layout(create_runway_ops_panel(self._collect_runway_ops_data()), name="rwy_ops"),
                Layout(create_runway_config_panel(self._collect_runway_config_data()), name="rwy_config"),
            )
            panels.extend([
                Layout(create_runway_safety_panel(None), size=12),
                Layout(safety_row, size=10),
                Layout(create_compliance_ops_panel(self._collect_compliance_ops_data()), size=10),
            ])
        elif self._current_page == 4:  # Tech
            panels.extend([
                Layout(create_surveillance_panel(self._collect_surveillance_data()), size=12),
                Layout(create_voice_comm_panel(self._collect_voice_data()), size=12),
            ])
        elif self._current_page == 5:  # Environment Control
            env_data = self._collect_environment_data(elapsed_seconds)
            panels.extend([
                Layout(create_environment_panel(env_data), size=30),
            ])

        layout.split_column(*panels)
        return layout

    def _format_sim_time(self, elapsed_seconds: float) -> str:
        """Format elapsed time as HH:MM:SS."""
        hours = int(elapsed_seconds // 3600)
        minutes = int((elapsed_seconds % 3600) // 60)
        seconds = int(elapsed_seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def _on_emergency_declared(self, callsign: str, state: EmergencyState) -> None:
        """Callback when a new emergency is declared."""
        timestamp = self._format_sim_time(state.declared_time)

        # Determine emergency call type
        if state.severity.value >= 2:  # MAYDAY or MAYDAY_FUEL
            call_type = "MAYDAY MAYDAY MAYDAY"
        else:
            call_type = "PAN PAN PAN"

        # Pilot initial call
        self._emergency_comms.append(EmergencyComm(
            timestamp=timestamp,
            sender="PILOT",
            callsign=callsign,
            message=f"{call_type}, {state.description}",
            frequency="121.5",
        ))

        # ATC acknowledgment
        self._emergency_comms.append(EmergencyComm(
            timestamp=timestamp,
            sender="ATC",
            callsign=callsign,
            message=f"roger {call_type.split()[0]}, squawk 7700, say souls on board and fuel remaining",
            frequency="121.5",
        ))

        # Pilot response with souls and fuel
        # Estimate fuel time: assume ~100 lbs/min burn rate, minimum 5 minutes
        fuel_minutes = max(5, int(state.fuel_remaining_lbs / 100))
        self._emergency_comms.append(EmergencyComm(
            timestamp=timestamp,
            sender="PILOT",
            callsign=callsign,
            message=f"{state.souls_on_board} souls, approximately {fuel_minutes} minutes fuel",
            frequency="121.5",
        ))

        # Log to event log
        self.event_log.add_event(
            f"EMERGENCY: {callsign} - {state.emergency_type.name}",
            "EMERGENCY",
            "CRITICAL",
        )

    def _on_emergency_update(self, callsign: str, state: EmergencyState) -> None:
        """Callback when an emergency state updates."""
        # Generate communications based on emergency manager state
        comms = self.emergency_manager.get_communication_for_state(
            state,
            self.engine.sim_time.epoch_seconds - self._start_time
        )

        timestamp = self._format_sim_time(
            self.engine.sim_time.epoch_seconds - self._start_time
        )

        for sender, message, frequency in comms:
            # Avoid duplicating initial declaration
            if state.phase > 0 or "MAYDAY" not in message:
                self._emergency_comms.append(EmergencyComm(
                    timestamp=timestamp,
                    sender=sender,
                    callsign=callsign,
                    message=message,
                    frequency=frequency,
                ))

        # Increment phase to track progression
        state.phase += 1

        # Limit stored communications
        if len(self._emergency_comms) > 50:
            self._emergency_comms = self._emergency_comms[-50:]

    def _on_emergency_resolved(self, callsign: str, state: EmergencyState) -> None:
        """Callback when an emergency is resolved (aircraft landed)."""
        timestamp = self._format_sim_time(
            state.resolution_time or (self.engine.sim_time.epoch_seconds - self._start_time)
        )

        # Clear old communications for this aircraft (keep last few for context)
        self._emergency_comms = [
            comm for comm in self._emergency_comms
            if comm.callsign != callsign
        ][-20:]  # Keep some recent non-emergency comms

        # Add final resolution messages
        self._emergency_comms.append(EmergencyComm(
            timestamp=timestamp,
            sender="ATC",
            callsign=callsign,
            message="on the ground, turn right when able, follow emergency vehicles",
            frequency="121.9",
        ))

        self._emergency_comms.append(EmergencyComm(
            timestamp=timestamp,
            sender="PILOT",
            callsign=callsign,
            message="clear of runway, emergency terminated, thank you for your assistance",
            frequency="121.9",
        ))

        # Clear phase tracking for this callsign
        self._emergency_phase.pop(callsign, None)

        # Log resolution
        self.event_log.add_event(
            f"EMERGENCY RESOLVED: {callsign} landed safely",
            "SYSTEM",
            "INFO",
        )

    def _on_atc_instruction(self, instruction: ATCInstruction) -> None:
        """Callback when ATC issues an instruction (diversion, ground stop, etc.)."""
        timestamp = instruction.timestamp or self._format_sim_time(
            self.engine.sim_time.epoch_seconds - self._start_time
        )

        # Add to emergency comms log
        self._emergency_comms.append(EmergencyComm(
            timestamp=timestamp,
            sender="ATC",
            callsign=instruction.callsign,
            message=instruction.instruction,
            frequency=instruction.frequency,
        ))

        # Log to event log with appropriate severity
        severity = "WARNING" if instruction.priority == "URGENT" else "INFO"
        self.event_log.add_event(
            f"ATC: {instruction.callsign} - {instruction.instruction[:50]}...",
            "CLEARANCE",
            severity,
        )

    def _update_emergency_comms(self, elapsed_seconds: float) -> None:
        """Generate emergency communications based on aircraft state.

        Uses EmergencyManager state when available for dynamic emergencies.
        Falls back to phase-based generation for aircraft not tracked by EmergencyManager.
        """
        from atcsim.entities.aircraft import FlightPhase

        # Only update every 10 simulation seconds
        if elapsed_seconds - self._last_emergency_update < 10.0:
            return
        self._last_emergency_update = elapsed_seconds

        aircraft_list = self.engine.get_all_aircraft()
        timestamp = self._format_sim_time(elapsed_seconds)

        for aircraft in aircraft_list:
            if aircraft.squawk_code != "7700":
                continue

            callsign = aircraft.callsign
            phase = aircraft.phase
            altitude = int(aircraft.state.position.altitude_msl)

            # Check if this emergency is tracked by EmergencyManager
            em_state = self.emergency_manager.get_emergency(callsign)
            if em_state is not None:
                # EmergencyManager handles communications via callbacks
                # Just generate phase-based ATC responses here
                comm_phase = self._emergency_phase.get(callsign, 0)

                if phase == FlightPhase.FINAL_APPROACH and comm_phase <= 1:
                    self._emergency_phase[callsign] = 2
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="PILOT",
                        callsign=callsign,
                        message=f"on final, {altitude} feet, gear down, runway in sight",
                        frequency="121.5",
                    ))
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="ATC",
                        callsign=callsign,
                        message="cleared to land, winds calm, equipment standing by",
                        frequency="121.5",
                    ))
                continue

            # Legacy path: aircraft not tracked by EmergencyManager
            # Initialize phase tracker for new emergencies
            if callsign not in self._emergency_phase:
                self._emergency_phase[callsign] = 0
                # Initial MAYDAY call
                if "1549" in callsign:
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="PILOT",
                        callsign=callsign,
                        message="MAYDAY MAYDAY MAYDAY, engine failure, we've lost thrust in both engines",
                        frequency="119.1",
                    ))
                else:
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="PILOT",
                        callsign=callsign,
                        message="MAYDAY MAYDAY MAYDAY, declaring fuel emergency, minimum fuel",
                        frequency="125.9",
                    ))
                self._emergency_comms.append(EmergencyComm(
                    timestamp=timestamp,
                    sender="ATC",
                    callsign=callsign,
                    message=f"roger MAYDAY, squawk 7700, say souls on board and fuel remaining",
                    frequency="119.1" if "1549" in callsign else "125.9",
                ))

            comm_phase = self._emergency_phase[callsign]

            # Generate communications based on flight phase and comm phase
            if phase == FlightPhase.APPROACH and comm_phase == 0:
                self._emergency_phase[callsign] = 1
                self._emergency_comms.append(EmergencyComm(
                    timestamp=timestamp,
                    sender="PILOT",
                    callsign=callsign,
                    message=f"155 souls, requesting immediate vectors to nearest runway",
                    frequency="119.1" if "1549" in callsign else "125.9",
                ))
                self._emergency_comms.append(EmergencyComm(
                    timestamp=timestamp,
                    sender="ATC",
                    callsign=callsign,
                    message=f"fly heading 250, vectors ILS runway 13L, cleared to land, equipment is rolling",
                    frequency="119.1" if "1549" in callsign else "125.9",
                ))

            elif phase == FlightPhase.FINAL_APPROACH and comm_phase <= 1:
                self._emergency_phase[callsign] = 2
                if "1549" in callsign:
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="PILOT",
                        callsign=callsign,
                        message=f"we're on final, {altitude} feet, gear down, runway in sight",
                        frequency="119.1",
                    ))
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="ATC",
                        callsign=callsign,
                        message="roger, runway 13L cleared to land, winds 130 at 8, emergency equipment standing by",
                        frequency="119.1",
                    ))
                else:
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="PILOT",
                        callsign=callsign,
                        message=f"on final runway 13L, {altitude} feet",
                        frequency="125.9",
                    ))
                    self._emergency_comms.append(EmergencyComm(
                        timestamp=timestamp,
                        sender="ATC",
                        callsign=callsign,
                        message="roger, cleared to land runway 13L, equipment standing by",
                        frequency="125.9",
                    ))

            elif phase == FlightPhase.LANDING_ROLL and comm_phase <= 2:
                self._emergency_phase[callsign] = 3
                self._emergency_comms.append(EmergencyComm(
                    timestamp=timestamp,
                    sender="ATC",
                    callsign=callsign,
                    message="on the ground, turn right when able, follow the fire truck",
                    frequency="121.9",
                ))

            elif phase == FlightPhase.TAXI_IN and comm_phase <= 3:
                self._emergency_phase[callsign] = 4
                self._emergency_comms.append(EmergencyComm(
                    timestamp=timestamp,
                    sender="PILOT",
                    callsign=callsign,
                    message="clear of the runway, thank you for your assistance",
                    frequency="121.9",
                ))

        # Limit stored communications
        if len(self._emergency_comms) > 50:
            self._emergency_comms = self._emergency_comms[-50:]

    def _build_emergency_comms_panel(self) -> Panel:
        """Build the emergency communications panel."""
        return create_emergency_comms_panel(self._emergency_comms, max_display=6)

    def _build_event_log(self) -> Panel:
        """Build the event log panel."""
        return self.event_log.render(height=self.tui_config.event_log_height - 2)

    def _build_metrics_bar(self, elapsed_seconds: float) -> Panel:
        """Build the metrics bar panel."""
        metrics = self._collect_metrics(elapsed_seconds)
        metrics_text = create_metrics_bar(metrics)
        return Panel(
            metrics_text,
            border_style="blue",
            padding=(0, 0),
        )

    def build_layout(self, elapsed_seconds: float) -> Layout:
        """
        Build the complete TUI layout.

        Args:
            elapsed_seconds: Elapsed simulation time

        Returns:
            Rich Layout with all components
        """
        # Update emergency communications
        self._update_emergency_comms(elapsed_seconds)

        layout = Layout()

        # Check if we have any emergency aircraft
        aircraft_list = self.engine.get_all_aircraft()
        has_emergency = any(ac.squawk_code == "7700" for ac in aircraft_list)

        # Only show event log on Ops page (page 1)
        show_event_log = self._current_page == 1

        # Main vertical split - adjust sizes based on emergency status and event log visibility
        if has_emergency and self._emergency_comms:
            if show_event_log:
                layout.split_column(
                    Layout(self._build_status_bar(elapsed_seconds), name="status", size=3),
                    Layout(name="main", size=32),
                    Layout(self._build_event_log(), name="events", size=6),
                    Layout(self._build_emergency_comms_panel(), name="emergency", size=8),
                    Layout(self._build_metrics_bar(elapsed_seconds), name="metrics", size=3),
                )
            else:
                layout.split_column(
                    Layout(self._build_status_bar(elapsed_seconds), name="status", size=3),
                    Layout(name="main", size=38),
                    Layout(self._build_emergency_comms_panel(), name="emergency", size=8),
                    Layout(self._build_metrics_bar(elapsed_seconds), name="metrics", size=3),
                )
        else:
            if show_event_log:
                layout.split_column(
                    Layout(self._build_status_bar(elapsed_seconds), name="status", size=3),
                    Layout(name="main", size=38),
                    Layout(self._build_event_log(), name="events", size=8),
                    Layout(self._build_metrics_bar(elapsed_seconds), name="metrics", size=3),
                )
            else:
                layout.split_column(
                    Layout(self._build_status_bar(elapsed_seconds), name="status", size=3),
                    Layout(name="main", size=46),  # Larger main area without event log
                    Layout(self._build_metrics_bar(elapsed_seconds), name="metrics", size=3),
                )

        # Build main area based on current page
        if self._current_page == 0:  # Radar page - full width radar with view bar
            layout["main"].split_column(
                Layout(create_tab_bar(self._current_page), size=3),
                Layout(create_radar_view_bar(
                    self._radar_view_index,
                    self.radar_config.title
                ), size=3),
                Layout(self._build_radar_scope(), name="radar"),
            )
        else:  # Other pages - full width panels (no radar)
            layout["main"].update(self._build_side_panels(elapsed_seconds))

        # Update elapsed time for keyboard thread
        if hasattr(self, '_current_elapsed'):
            self._current_elapsed = elapsed_seconds

        return layout

    def _determine_nearest_airport(self, aircraft: "Aircraft") -> str:
        """Determine the nearest airport for an aircraft based on its position."""
        from atcsim.entities.aircraft import Aircraft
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

    def _update_controller_assignments(self) -> None:
        """
        Update controller assignments based on current aircraft phases.

        Reassigns aircraft to appropriate controllers as they transition
        between flight phases (simulating handoffs). Uses airport-based
        routing to assign to the correct facility's controllers.
        """
        from atcsim.entities.aircraft import FlightPhase

        if len(self.controllers) < 2:
            return  # Need at least some controllers

        # Build controller lookup by facility and position type
        controller_lookup: dict[str, dict[str, "ControllerAgent"]] = {}
        tracon_approach = None
        tracon_departure = None

        for ctrl in self.controllers:
            facility = ctrl.facility
            position_id = ctrl.position_id

            # Determine position type
            if "_LC" in position_id or position_id.endswith("_LC"):
                pos_type = "LC"
            elif "_GC" in position_id or position_id.endswith("_GC"):
                pos_type = "GC"
            elif "_TWR" in position_id or position_id.endswith("_TWR"):
                pos_type = "TWR"
            elif "_APP" in position_id or "APP" in position_id:
                pos_type = "APP"
                if tracon_approach is None:
                    tracon_approach = ctrl
            elif "_DEP" in position_id or "DEP" in position_id:
                pos_type = "DEP"
                if tracon_departure is None:
                    tracon_departure = ctrl
            else:
                pos_type = "OTHER"

            if facility not in controller_lookup:
                controller_lookup[facility] = {}
            controller_lookup[facility][pos_type] = ctrl

        # Get current aircraft
        aircraft_list = self.engine.get_all_aircraft()

        # Clear current assignments
        for ctrl in self.controllers:
            ctrl.tracked_aircraft.clear()

        # Phase categories
        GROUND_PHASES = (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN)
        LOCAL_PHASES = (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
                        FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH)
        DEPARTURE_PHASES = (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB)
        APPROACH_PHASES = (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING)

        # Reassign based on current phase and airport
        for aircraft in aircraft_list:
            phase = aircraft.phase
            callsign = aircraft.callsign
            airport = self._determine_nearest_airport(aircraft)

            ctrl = None
            if phase in GROUND_PHASES:
                ctrl = controller_lookup.get(airport, {}).get("GC")
                if not ctrl:
                    ctrl = controller_lookup.get(airport, {}).get("TWR")
            elif phase in LOCAL_PHASES:
                ctrl = controller_lookup.get(airport, {}).get("LC")
                if not ctrl:
                    ctrl = controller_lookup.get(airport, {}).get("TWR")
            elif phase in DEPARTURE_PHASES:
                ctrl = tracon_departure
            elif phase in APPROACH_PHASES:
                ctrl = tracon_approach
            # CRUISE, PREFLIGHT, PARKED - not assigned to any controller

            if ctrl:
                ctrl.tracked_aircraft.add(callsign)

    def _update_voice_assignments(self) -> None:
        """
        Update voice frequency assignments based on aircraft flight phases.

        Assigns aircraft to appropriate radio frequencies:
        - PREFLIGHT/PUSHBACK: Clearance Delivery (135.05)
        - TAXI_OUT/TAXI_IN: Ground (121.9)
        - HOLDING_SHORT/TAKEOFF_ROLL/LANDING_ROLL: Tower (119.1)
        - INITIAL_CLIMB/CLIMB: Departure (125.95 or APP as backup)
        - DESCENT/APPROACH/FINAL_APPROACH/HOLDING: Approach (128.125)
        """
        if not self.voice_manager:
            return

        from atcsim.entities.aircraft import FlightPhase

        aircraft_list = self.engine.get_all_aircraft()

        # Phase to frequency mapping
        PHASE_FREQUENCIES = {
            FlightPhase.PREFLIGHT: 135.05,      # Clearance Delivery
            FlightPhase.PUSHBACK: 121.9,        # Ground
            FlightPhase.TAXI_OUT: 121.9,        # Ground
            FlightPhase.HOLDING_SHORT: 119.1,   # Tower
            FlightPhase.TAKEOFF_ROLL: 119.1,    # Tower
            FlightPhase.ROTATION: 119.1,        # Tower
            FlightPhase.INITIAL_CLIMB: 128.125, # Approach/Departure
            FlightPhase.CLIMB: 128.125,         # Approach/Departure
            FlightPhase.CRUISE: 128.125,        # Approach (for handoff)
            FlightPhase.DESCENT: 128.125,       # Approach
            FlightPhase.APPROACH: 128.125,      # Approach
            FlightPhase.FINAL_APPROACH: 119.1,  # Tower
            FlightPhase.HOLDING: 128.125,       # Approach
            FlightPhase.LANDING_ROLL: 119.1,    # Tower
            FlightPhase.TAXI_IN: 121.9,         # Ground
            FlightPhase.PARKED: 135.05,         # Clearance Delivery (for next flight)
            FlightPhase.GO_AROUND: 119.1,       # Tower
            FlightPhase.DIVERTING: 128.125,     # Approach
        }

        for aircraft in aircraft_list:
            freq = PHASE_FREQUENCIES.get(aircraft.phase, 128.125)
            self.voice_manager.assign_frequency(aircraft.callsign, freq)

    def add_demo_events(self, elapsed_seconds: float) -> None:
        """
        Check for and log demo events.

        Handles new FAA compliance event types:
        - RVR conditions (LOW_RVR, RVR_CAT_II, RVR_CAT_III, RVR_IMPROVING)
        - Lost communications (LOST_COMMS)
        - Medical emergencies (MEDICAL_EMERGENCY)
        - Weather transitions (VMC_TO_IMC, IMC_TO_VMC)

        Args:
            elapsed_seconds: Current elapsed simulation time
        """
        if not self.event_scheduler:
            return

        # Get triggered events
        triggered = self.event_scheduler.check_and_trigger(elapsed_seconds)
        for event in triggered:
            # Determine severity based on event type
            severity = "INFO"
            if "GROUND_STOP" in event.event_type.name:
                severity = "WARNING"
            elif event.event_type in (
                DemoEventType.LOST_COMMS,
                DemoEventType.MEDICAL_EMERGENCY,
                DemoEventType.FUEL_EMERGENCY,
            ):
                severity = "CRITICAL"
            elif event.event_type in (
                DemoEventType.LOW_RVR,
                DemoEventType.RVR_CAT_II,
                DemoEventType.RVR_CAT_III,
                DemoEventType.VMC_TO_IMC,
            ):
                severity = "WARNING"

            # Log to event adapter
            self.event_adapter.on_system_event(
                f"[{event.event_type.name}] {event.description}",
                severity=severity,
            )

            # Handle specific event types with emergency coordinator
            self._handle_faa_event(event, elapsed_seconds)

    def _handle_faa_event(self, event: Any, elapsed_seconds: float) -> None:
        """
        Handle FAA compliance events by invoking emergency coordinator methods.

        Args:
            event: Demo event from scheduler
            elapsed_seconds: Current elapsed simulation time
        """
        event_type = event.event_type
        data = event.data or {}

        # RVR conditions - update separation requirements
        if event_type in (
            DemoEventType.LOW_RVR,
            DemoEventType.RVR_CAT_II,
            DemoEventType.RVR_CAT_III,
            DemoEventType.RVR_IMPROVING,
        ):
            rvr_ft = data.get("rvr_ft", 6000)
            rvr_sep = self.emergency_coordinator.update_rvr_conditions(
                rvr_ft, elapsed_seconds
            )

            # Record in validation if available
            if self.validation:
                self.validation.record_separation_check("RVR", is_violation=False)

            # Add RVR advisory to emergency comms
            timestamp = self._format_sim_time(elapsed_seconds)
            category = data.get("category", "STANDARD")
            self._emergency_comms.append(EmergencyComm(
                timestamp=timestamp,
                sender="ATC",
                callsign="ALL",
                message=f"ATIS UPDATE: RVR {rvr_ft}ft, {category} operations in effect",
                frequency="ATIS",
            ))

        # Lost communications
        elif event_type == DemoEventType.LOST_COMMS:
            callsign = data.get("callsign", "UNKNOWN")
            last_altitude = data.get("last_altitude", 0)
            last_route = data.get("last_route", [])
            clearance_limit = data.get("clearance_limit", "")

            self.emergency_coordinator.handle_lost_communications(
                callsign=callsign,
                last_altitude=last_altitude,
                last_route=last_route,
                clearance_limit=clearance_limit,
                sim_time=elapsed_seconds,
            )

            # Record in validation
            if self.validation:
                self.validation.record_lost_comms()

        # Medical emergency
        elif event_type == DemoEventType.MEDICAL_EMERGENCY:
            callsign = data.get("callsign", "UNKNOWN")
            patient_condition = data.get("patient_condition", "UNKNOWN")
            divert_to = data.get("divert_to", "NEAREST")

            self.emergency_coordinator.handle_medevac_emergency(
                callsign=callsign,
                patient_condition=patient_condition,
                patient_count=1,
                destination_facility=divert_to,
                sim_time=elapsed_seconds,
            )

            # Record in validation
            if self.validation:
                self.validation.record_medical_emergency()

        # VMC to IMC transition
        elif event_type == DemoEventType.VMC_TO_IMC:
            ceiling_ft = data.get("ceiling_ft", 1000)
            visibility_sm = data.get("visibility_sm", 3.0)

            # Issue advisory to all VFR aircraft
            timestamp = self._format_sim_time(elapsed_seconds)
            self._emergency_comms.append(EmergencyComm(
                timestamp=timestamp,
                sender="ATC",
                callsign="ALL VFR",
                message=(
                    f"WEATHER ADVISORY: IMC conditions approaching. "
                    f"Ceiling {ceiling_ft}ft, visibility {visibility_sm}SM. "
                    f"VFR aircraft advise intentions."
                ),
                frequency="121.5",
            ))

            # Record in validation
            if self.validation:
                self.validation.record_weather_transition()

        # IMC to VMC transition
        elif event_type == DemoEventType.IMC_TO_VMC:
            ceiling_ft = data.get("ceiling_ft", 5000)
            visibility_sm = data.get("visibility_sm", 10.0)

            timestamp = self._format_sim_time(elapsed_seconds)
            self._emergency_comms.append(EmergencyComm(
                timestamp=timestamp,
                sender="ATC",
                callsign="ALL",
                message=(
                    f"WEATHER ADVISORY: VMC restored. "
                    f"Ceiling {ceiling_ft}ft, visibility {visibility_sm}SM. "
                    f"Visual approaches available."
                ),
                frequency="ATIS",
            ))

    async def run(
        self,
        duration_seconds: float = 14400.0,
        start_epoch: Optional[float] = None,
    ) -> None:
        """
        Run the TUI with live updates.

        Args:
            duration_seconds: Simulation duration in seconds
            start_epoch: Optional start epoch (uses engine time if not provided)

        Navigation:
            - Left/Right arrows: Switch between panel pages
            - 'q': Quit simulation
        """
        import logging
        from atcsim.core.simulation_manager import SimulationManager

        # Suppress logging during TUI display
        logging.getLogger("atcsim").setLevel(logging.ERROR)

        self._duration_seconds = duration_seconds
        self._start_time = start_epoch or self.engine.sim_time.epoch_seconds
        end_time = self._start_time + duration_seconds

        # Track simulation start datetime for crew scheduler updates
        sim_start_datetime = datetime.now(timezone.utc)
        last_minute = -1

        # Initialize simulation manager for flight progression and conflict detection
        self.sim_manager = SimulationManager(
            engine=self.engine,
            facility_controllers=self.facility_controllers,
            crew_scheduler=self.crew_scheduler,
            arrival_scheduler=self.arrival_scheduler,
        )

        # Configure TFM manager for ground stop enforcement per FAA 7110.65 5-7
        if hasattr(self, 'tfm_manager') and self.tfm_manager is not None:
            self.sim_manager.configure_tfm_manager(self.tfm_manager)

        # Initialize environment controller for interactive control
        from atcsim.demo.environment_controller import EnvironmentController
        self.environment_controller = EnvironmentController(
            engine=self.engine,
            arrival_scheduler=self.arrival_scheduler,
            emergency_manager=self.emergency_manager,
            emergency_coordinator=self.emergency_coordinator,
        )

        # Connect emergency coordinator to clearance system for issuing emergency landing clearances
        self.emergency_coordinator.set_clearance_delivery(self.sim_manager.clearance_delivery)

        # Connect controller agent for proper emergency communication
        # Use an approach controller for handling emergency aircraft
        if self.facility_controllers:
            approach_controller = next(
                (fc for fc in self.facility_controllers if "APP" in fc.position_id),
                None
            )
            if approach_controller:
                self.emergency_coordinator.set_controller_agent(approach_controller.controller)
                logging.getLogger(__name__).info(
                    f"Emergency coordinator connected to {approach_controller.position_id}"
                )

            # Register all pilot agents with the emergency coordinator for communication
            for fc in self.facility_controllers:
                for callsign, ac_pilot in fc.aircraft_pilots.items():
                    # Set aircraft reference on pilot agent for emergency handling
                    if ac_pilot.aircraft:
                        ac_pilot.pilot.set_aircraft(ac_pilot.aircraft)

                        # Initialize fuel manager for delay acceptance decisions
                        if hasattr(ac_pilot.pilot, 'initialize_fuel_manager'):
                            ac_pilot.pilot.initialize_fuel_manager(
                                aircraft_type=ac_pilot.aircraft.aircraft_type,
                                trip_distance_nm=500.0,  # Estimate
                                alternate_distance_nm=100.0,
                            )

                    # Register pilot agent with emergency coordinator
                    self.emergency_coordinator.register_pilot_agent(callsign, ac_pilot.pilot)

        # Issue initial clearances for all aircraft based on their phase
        # This enables clearance enforcement while allowing aircraft to progress
        aircraft_list = self.engine.get_all_aircraft()
        clearances_issued = self.sim_manager.issue_initial_clearances(aircraft_list)
        logging.getLogger(__name__).info(
            f"Issued {clearances_issued} initial clearances to {len(aircraft_list)} aircraft"
        )

        # Register any existing emergency aircraft with the EmergencyManager
        for aircraft in aircraft_list:
            if aircraft.squawk_code == "7700":
                # Determine emergency type from callsign/position
                if "1549" in aircraft.callsign:
                    etype = EmergencyType.ENGINE_FAILURE
                else:
                    etype = EmergencyType.FUEL_EMERGENCY
                self.emergency_manager.declare_emergency(aircraft, etype, 0.0)
                self.event_log.add_event(
                    f"INITIAL EMERGENCY: {aircraft.callsign} - {etype.name}",
                    "EMERGENCY",
                    "CRITICAL",
                )

        # Register event callback to log to TUI
        def on_sim_event(event):
            self.event_log.add_event(
                event.description,
                event.event_type,
                event.severity,
            )

        self.sim_manager.on_event = on_sim_event

        # Add initial event
        self.event_log.add_event(
            f"TUI started - {duration_seconds/3600:.1f}h simulation",
            "SYSTEM",
            "INFO",
        )

        # Use Live with alternate screen for flicker-free updates
        try:
            # Start keyboard listener thread
            self._start_keyboard_listener()

            with Live(
                self.build_layout(0.0),
                console=self.console,
                screen=True,  # Use alternate screen buffer
                refresh_per_second=2,
            ) as live:
                while self.engine.sim_time.epoch_seconds < end_time:
                    # Check if quit was requested via keyboard
                    if self._quit_requested:
                        self.event_log.add_event(
                            "User requested quit",
                            "SYSTEM",
                            "INFO",
                        )
                        break

                    # Tick the simulation
                    await self.engine.tick()

                    # Calculate elapsed time
                    elapsed = self.engine.sim_time.epoch_seconds - self._start_time
                    elapsed_minutes = int(elapsed // 60)

                    # Check for demo events
                    self.add_demo_events(elapsed)

                    # Update simulation manager (flight progression, conflicts, pilot requests)
                    self.sim_manager.update(elapsed)

                    # Update FAA 7110.65 runway operations trackers
                    self._update_runway_ops_trackers(elapsed)

                    # Update dynamic emergency system (random emergencies, state progression)
                    aircraft_list = self.engine.get_all_aircraft()
                    new_emergencies = self.emergency_manager.update(elapsed, aircraft_list)
                    for emergency in new_emergencies:
                        self.event_log.add_event(
                            f"NEW EMERGENCY: {emergency.callsign} - {emergency.emergency_type.name}",
                            "EMERGENCY",
                            "CRITICAL",
                        )

                    # Update emergency coordinator (traffic diversion, ground stops)
                    self.emergency_coordinator.update(elapsed, aircraft_list)

                    # Periodic fuel check for aircraft holding due to ground stops (every 30 sim seconds)
                    if int(elapsed) % 30 == 0 and int(elapsed) != getattr(self, '_last_fuel_check', -1):
                        self._last_fuel_check = int(elapsed)
                        diversion_instructions = self.emergency_coordinator.check_holding_fuel_status(elapsed)
                        for instr in diversion_instructions:
                            self.event_log.add_event(
                                f"FUEL DIVERSION: {instr.callsign} - {instr.instruction}",
                                "FUEL",
                                "HIGH",
                            )

                    # Update crew scheduler every simulated minute
                    if elapsed_minutes > last_minute:
                        last_minute = elapsed_minutes
                        if self.crew_scheduler:
                            current_sim_time = sim_start_datetime + timedelta(seconds=elapsed)
                            self.crew_scheduler.update_time(current_sim_time)

                        # Update turnaround manager
                        if self.turnaround_manager:
                            current_sim_time = sim_start_datetime + timedelta(seconds=elapsed)
                            self.turnaround_manager.update(current_sim_time, 1)

                        # Update controller assignments based on current aircraft phases
                        self._update_controller_assignments()

                        # Update voice frequency assignments
                        self._update_voice_assignments()

                    # Update the live display
                    live.update(self.build_layout(elapsed))

                    # Small yield
                    await asyncio.sleep(0.01)

        finally:
            # Stop keyboard listener thread
            self._stop_keyboard_listener()

        # Final message
        self.console.print("\n[bold green]Simulation complete![/bold green]")

    async def run_with_engine_control(
        self,
        duration_seconds: float = 14400.0,
    ) -> None:
        """
        Run TUI with full engine lifecycle control.

        Starts and stops the engine automatically.

        Args:
            duration_seconds: Simulation duration in seconds
        """
        await self.engine.start()

        try:
            await self.run(duration_seconds)
        finally:
            await self.engine.stop()


def create_tui(
    engine: "SimulationEngine",
    controllers: Optional[list["ControllerAgent"]] = None,
    **kwargs,
) -> ATCSimTUI:
    """
    Factory function to create a TUI instance.

    Args:
        engine: The simulation engine
        controllers: List of controller agents
        **kwargs: Additional arguments passed to ATCSimTUI

    Returns:
        Configured ATCSimTUI instance
    """
    return ATCSimTUI(
        engine=engine,
        controllers=controllers,
        **kwargs,
    )
