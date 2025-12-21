"""
Go-Around Manager for Safety-Based Missed Approaches.

Per FAA regulations (7110.65, AIM), go-arounds occur ONLY for safety reasons:
    - Unstable approach (speed, glideslope, configuration)
    - Runway incursion
    - Traffic conflict / insufficient spacing
    - Wind shear
    - Pilot request

IMPORTANT: Go-arounds are NOT triggered by controller workload.
Controller overload is handled by WorkloadMonitor through flow management
(MIT, holding, AAR reduction, GDP).

Regulatory References:
    - FAA Order 7110.65 Section 4-8-9: Missed approach procedures
    - AIM 5-4-21: Missed approach execution
    - FAA AC 120-71A: Stabilized approach criteria
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Callable, Optional

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.atc.sequencing import ArrivalSequencer
    from atcsim.core.flight_progression import FlightProgressionManager

logger = logging.getLogger(__name__)


# =============================================================================
# WIND SHEAR ALERT SYSTEM (FAA 7110.65 3-1-8b)
# =============================================================================


@dataclass
class WindShearAlert:
    """
    Wind shear alert per FAA 7110.65 3-1-8(b).

    Controllers must issue wind shear alerts when:
    - Pilot reports wind shear on approach/departure
    - LLWAS (Low-Level Wind Shear Alert System) detects wind shear
    - TDWR (Terminal Doppler Weather Radar) detects microburst
    """

    alert_type: str  # "MICROBURST", "WIND_SHEAR", "LLWAS", "PIREP"
    runway: str
    location: str  # "DEPARTURE", "ARRIVAL", "ALL RUNWAYS"
    gain_loss_kts: int  # Gain/loss in knots (e.g., -20 = 20kt loss)
    altitude_ft: int  # Altitude of event
    issued_time: float  # Simulation time when issued
    expires_time: float  # When alert expires
    source: str = ""  # LLWAS, TDWR, or pilot callsign for PIREP

    @property
    def is_microburst(self) -> bool:
        """Check if this is a microburst alert (most severe)."""
        return self.alert_type == "MICROBURST" or abs(self.gain_loss_kts) >= 30

    def to_phraseology(self) -> str:
        """Generate ATC phraseology for wind shear alert."""
        if self.is_microburst:
            return (
                f"MICROBURST ALERT, {self.location}, "
                f"{abs(self.gain_loss_kts)} KNOT {'LOSS' if self.gain_loss_kts < 0 else 'GAIN'} "
                f"AT {self.altitude_ft} FEET"
            )
        return (
            f"WIND SHEAR ALERT, {self.location}, "
            f"{abs(self.gain_loss_kts)} KNOT {'LOSS' if self.gain_loss_kts < 0 else 'GAIN'}"
        )


@dataclass
class WindShearDetector:
    """
    Wind shear detection system per FAA 7110.65 3-1-8(b).

    Integrates LLWAS, TDWR, and pilot reports.
    """

    airport: str

    # Active alerts by runway
    active_alerts: dict[str, list[WindShearAlert]] = field(default_factory=dict)

    # Alert duration (seconds) - alerts expire after this time
    alert_duration: float = 600.0  # 10 minutes

    # Thresholds per FAA/airline standards
    MICROBURST_THRESHOLD_KTS: int = 30  # >=30kt = microburst
    SIGNIFICANT_SHEAR_THRESHOLD_KTS: int = 15  # >=15kt = significant

    def add_llwas_alert(
        self,
        runway: str,
        gain_loss_kts: int,
        altitude_ft: int,
        sim_time: float,
    ) -> WindShearAlert:
        """Add LLWAS-detected wind shear alert."""
        alert_type = "MICROBURST" if abs(gain_loss_kts) >= self.MICROBURST_THRESHOLD_KTS else "LLWAS"
        location = f"RUNWAY {runway}" if runway else "ALL RUNWAYS"

        alert = WindShearAlert(
            alert_type=alert_type,
            runway=runway,
            location=location,
            gain_loss_kts=gain_loss_kts,
            altitude_ft=altitude_ft,
            issued_time=sim_time,
            expires_time=sim_time + self.alert_duration,
            source="LLWAS",
        )

        self._add_alert(runway, alert)
        logger.warning(f"LLWAS ALERT: {alert.to_phraseology()}")
        return alert

    def add_tdwr_alert(
        self,
        runway: str,
        gain_loss_kts: int,
        altitude_ft: int,
        sim_time: float,
    ) -> WindShearAlert:
        """Add TDWR-detected microburst/wind shear alert."""
        alert_type = "MICROBURST" if abs(gain_loss_kts) >= self.MICROBURST_THRESHOLD_KTS else "WIND_SHEAR"
        location = f"RUNWAY {runway} APPROACH" if runway else "TERMINAL AREA"

        alert = WindShearAlert(
            alert_type=alert_type,
            runway=runway,
            location=location,
            gain_loss_kts=gain_loss_kts,
            altitude_ft=altitude_ft,
            issued_time=sim_time,
            expires_time=sim_time + self.alert_duration,
            source="TDWR",
        )

        self._add_alert(runway, alert)
        logger.warning(f"TDWR ALERT: {alert.to_phraseology()}")
        return alert

    def add_pirep(
        self,
        runway: str,
        gain_loss_kts: int,
        altitude_ft: int,
        reporting_callsign: str,
        sim_time: float,
    ) -> WindShearAlert:
        """Add pilot-reported wind shear."""
        alert = WindShearAlert(
            alert_type="PIREP",
            runway=runway,
            location=f"RUNWAY {runway}",
            gain_loss_kts=gain_loss_kts,
            altitude_ft=altitude_ft,
            issued_time=sim_time,
            expires_time=sim_time + self.alert_duration,
            source=reporting_callsign,
        )

        self._add_alert(runway, alert)
        logger.info(f"PIREP from {reporting_callsign}: {alert.to_phraseology()}")
        return alert

    def _add_alert(self, runway: str, alert: WindShearAlert) -> None:
        """Add alert to active alerts."""
        if runway not in self.active_alerts:
            self.active_alerts[runway] = []
        self.active_alerts[runway].append(alert)

    def get_alerts_for_runway(
        self,
        runway: str,
        sim_time: float,
    ) -> list[WindShearAlert]:
        """Get active alerts for a runway, removing expired ones."""
        if runway not in self.active_alerts:
            return []

        # Filter out expired alerts
        active = [a for a in self.active_alerts[runway] if a.expires_time > sim_time]
        self.active_alerts[runway] = active
        return active

    def has_active_alert(
        self,
        runway: str,
        sim_time: float,
    ) -> bool:
        """Check if runway has any active wind shear alerts."""
        return len(self.get_alerts_for_runway(runway, sim_time)) > 0

    def has_microburst(
        self,
        runway: str,
        sim_time: float,
    ) -> bool:
        """Check if runway has active microburst alert."""
        alerts = self.get_alerts_for_runway(runway, sim_time)
        return any(a.is_microburst for a in alerts)

    def check_go_around_required(
        self,
        runway: str,
        sim_time: float,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if wind shear conditions require go-around.

        Per FAA 7110.65 3-1-8(b), controllers must issue alerts.
        Go-around is mandatory for microburst or significant shear.

        Returns:
            (go_around_required, reason)
        """
        alerts = self.get_alerts_for_runway(runway, sim_time)
        if not alerts:
            return False, None

        # Microburst = mandatory go-around
        microburst_alerts = [a for a in alerts if a.is_microburst]
        if microburst_alerts:
            worst = max(microburst_alerts, key=lambda a: abs(a.gain_loss_kts))
            return True, f"MICROBURST {abs(worst.gain_loss_kts)}kt loss"

        # Significant shear (>=15kt) = recommend go-around
        significant = [a for a in alerts if abs(a.gain_loss_kts) >= self.SIGNIFICANT_SHEAR_THRESHOLD_KTS]
        if significant:
            worst = max(significant, key=lambda a: abs(a.gain_loss_kts))
            return True, f"Wind shear {abs(worst.gain_loss_kts)}kt loss"

        return False, None

    def clear_alerts(self, runway: str) -> None:
        """Clear all alerts for a runway."""
        if runway in self.active_alerts:
            self.active_alerts[runway] = []


class GoAroundReason(Enum):
    """
    Valid reasons for go-around (FAA 7110.65 compliant).

    NOTE: There is intentionally NO 'CONTROLLER_OVERLOAD' reason.
          Per FAA regulations, controller workload is managed through
          flow control measures, not go-arounds.
    """

    # Approach stability (AC 120-71A)
    UNSTABLE_APPROACH = auto()  # Speed, glideslope, localizer, config deviation
    LATE_CONFIGURATION = auto()  # Not configured by stabilization altitude

    # Runway safety
    RUNWAY_INCURSION = auto()  # Obstacle/vehicle/aircraft on runway
    RUNWAY_NOT_CLEAR = auto()  # Preceding aircraft not vacated

    # Traffic/spacing
    TRAFFIC_CONFLICT = auto()  # Insufficient spacing from traffic
    WAKE_TURBULENCE = auto()  # Insufficient wake separation

    # Weather
    WIND_SHEAR = auto()  # Wind shear alert or encounter
    VISIBILITY = auto()  # Visibility below minimums at DA/MDA

    # Crew/aircraft
    PILOT_REQUEST = auto()  # Pilot initiated
    EQUIPMENT_FAILURE = auto()  # Aircraft system malfunction

    # ATC directed (for spacing, not overload)
    ATC_REQUESTED = auto()  # Controller-initiated for spacing


@dataclass
class GoAroundEvent:
    """Record of a go-around event."""

    callsign: str
    reason: GoAroundReason
    altitude_agl: float
    runway: str
    airport: str
    details: str = ""


@dataclass
class GoAroundManager:
    """
    Manages go-around decisions and execution for safety reasons.

    This class is responsible for:
        1. Assessing when a go-around is required (safety only)
        2. Triggering the go-around execution (phase transition)
        3. Re-sequencing the aircraft for another approach

    It does NOT handle:
        - Controller workload (see WorkloadMonitor)
        - Flow management (see TFMManager)
        - Traffic delays (see ArrivalSequencer holding)
    """

    airport: str

    # Connected systems
    arrival_sequencer: Optional["ArrivalSequencer"] = None
    flight_progression: Optional["FlightProgressionManager"] = None

    # Stabilized approach criteria (per AC 120-71A)
    stabilization_altitude_agl: float = 1000.0  # feet AGL
    max_airspeed_deviation: float = 10.0  # knots
    max_glideslope_deviation: float = 1.0  # dots
    max_localizer_deviation: float = 1.0  # dots

    # Go-around history
    _go_around_history: list[GoAroundEvent] = field(default_factory=list)

    # Callbacks
    _on_go_around: list[Callable[[GoAroundEvent], None]] = field(default_factory=list)

    def register_go_around_callback(
        self,
        callback: Callable[[GoAroundEvent], None],
    ) -> None:
        """Register callback for go-around events."""
        self._on_go_around.append(callback)

    def _notify_go_around(self, event: GoAroundEvent) -> None:
        """Notify observers of a go-around."""
        for callback in self._on_go_around:
            try:
                callback(event)
            except Exception as e:
                logger.error(f"Go-around callback error: {e}")

    def assess_for_go_around(
        self,
        aircraft: "Aircraft",
        runway_clear: bool = True,
        approach_stable: bool = True,
        wind_shear_alert: bool = False,
        visibility_adequate: bool = True,
        preceding_clear: bool = True,
    ) -> Optional[GoAroundReason]:
        """
        Assess whether a go-around is required for SAFETY reasons.

        This method evaluates safety conditions ONLY.
        It does NOT consider controller workload.

        Args:
            aircraft: Aircraft on approach
            runway_clear: True if runway is clear of obstructions
            approach_stable: True if approach meets stability criteria
            wind_shear_alert: True if wind shear alert active
            visibility_adequate: True if visibility above minimums
            preceding_clear: True if preceding aircraft has vacated

        Returns:
            GoAroundReason if go-around required, None otherwise
        """
        # Check conditions in priority order

        # 1. Runway incursion - highest priority
        if not runway_clear:
            logger.warning(f"{aircraft.callsign}: Runway incursion - go around")
            return GoAroundReason.RUNWAY_INCURSION

        # 2. Wind shear - immediate safety threat
        if wind_shear_alert:
            logger.warning(f"{aircraft.callsign}: Wind shear alert - go around")
            return GoAroundReason.WIND_SHEAR

        # 3. Visibility below minimums
        if not visibility_adequate:
            logger.warning(f"{aircraft.callsign}: Below minimums - go around")
            return GoAroundReason.VISIBILITY

        # 4. Preceding aircraft not clear
        if not preceding_clear:
            logger.warning(f"{aircraft.callsign}: Preceding not clear - go around")
            return GoAroundReason.RUNWAY_NOT_CLEAR

        # 5. Unstable approach
        if not approach_stable:
            logger.warning(f"{aircraft.callsign}: Unstable approach - go around")
            return GoAroundReason.UNSTABLE_APPROACH

        return None

    def execute_go_around(
        self,
        callsign: str,
        reason: GoAroundReason,
        runway: str = "",
        altitude_agl: float = 0.0,
        details: str = "",
    ) -> bool:
        """
        Execute a go-around and re-sequence the aircraft.

        This triggers:
            1. Flight phase transition to GO_AROUND
            2. Removal from current approach sequence
            3. Re-addition to arrival sequence with delay

        Args:
            callsign: Aircraft callsign
            reason: Reason for go-around (must be safety-related)
            runway: Runway aircraft was approaching
            altitude_agl: Altitude AGL at go-around initiation
            details: Additional details for logging

        Returns:
            True if go-around executed successfully
        """
        logger.warning(
            f"{callsign}: GO AROUND - {reason.name} at {altitude_agl:.0f}ft AGL"
            f"{f' ({details})' if details else ''}"
        )

        # Record the event
        event = GoAroundEvent(
            callsign=callsign,
            reason=reason,
            altitude_agl=altitude_agl,
            runway=runway,
            airport=self.airport,
            details=details,
        )
        self._go_around_history.append(event)

        # Trigger flight phase transition
        if self.flight_progression:
            self.flight_progression.trigger_go_around(callsign, reason)

        # Re-sequence aircraft
        if self.arrival_sequencer:
            # Remove from current sequence
            self.arrival_sequencer.remove_from_sequence(callsign)

            # Note: Aircraft will be re-added when ready for approach
            # This would typically happen after completing the missed approach
            # procedure and contacting approach control

        # Notify observers
        self._notify_go_around(event)

        return True

    def pilot_initiated_go_around(
        self,
        callsign: str,
        runway: str = "",
        altitude_agl: float = 0.0,
    ) -> bool:
        """
        Handle pilot-initiated go-around.

        Pilots may initiate go-around for any reason.
        This is always honored.

        Args:
            callsign: Aircraft callsign
            runway: Runway approached
            altitude_agl: Current altitude AGL

        Returns:
            True if go-around processed
        """
        return self.execute_go_around(
            callsign=callsign,
            reason=GoAroundReason.PILOT_REQUEST,
            runway=runway,
            altitude_agl=altitude_agl,
            details="Pilot initiated",
        )

    def atc_initiated_go_around(
        self,
        callsign: str,
        runway: str = "",
        altitude_agl: float = 0.0,
        spacing_reason: str = "",
    ) -> bool:
        """
        Handle ATC-initiated go-around for spacing.

        Controllers may direct a go-around for spacing purposes
        (e.g., preceding aircraft slow to clear runway).

        NOTE: This is for SPACING, not workload. Workload is handled
              by flow management (MIT, holding, AAR reduction).

        Args:
            callsign: Aircraft callsign
            runway: Runway approached
            altitude_agl: Current altitude AGL
            spacing_reason: Reason for spacing go-around

        Returns:
            True if go-around processed
        """
        return self.execute_go_around(
            callsign=callsign,
            reason=GoAroundReason.ATC_REQUESTED,
            runway=runway,
            altitude_agl=altitude_agl,
            details=spacing_reason or "Traffic spacing",
        )

    def get_statistics(self) -> dict:
        """Get go-around statistics."""
        by_reason = {}
        for event in self._go_around_history:
            reason_name = event.reason.name
            by_reason[reason_name] = by_reason.get(reason_name, 0) + 1

        return {
            "airport": self.airport,
            "total_go_arounds": len(self._go_around_history),
            "by_reason": by_reason,
        }

    def get_recent_go_arounds(self, count: int = 10) -> list[GoAroundEvent]:
        """Get the N most recent go-around events."""
        return self._go_around_history[-count:]
