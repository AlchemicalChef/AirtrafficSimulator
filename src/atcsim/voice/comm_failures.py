"""Communication failure handling for aviation radio.

Simulates and detects communication failures in air traffic control:
- Stuck microphone (open PTT)
- NORDO (no radio communication)
- Radio interference
- Equipment failures

References:
    - FAA 7110.65 10-4 - Communications Failure
    - 14 CFR 91.185 - IFR Operations: Two-way Radio Failure
    - AIM 6-4-1 - Two-Way Radio Communications Failure
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Callable


class CommFailureType(Enum):
    """Type of communication failure."""

    STUCK_MIC = "stuck_mic"  # Open PTT blocking frequency
    NORDO = "nordo"  # No radio communications
    RECEIVER_FAILURE = "rx_failure"  # Cannot receive
    TRANSMITTER_FAILURE = "tx_failure"  # Cannot transmit
    INTERFERENCE = "interference"  # Frequency interference
    HETERODYNE = "heterodyne"  # Beat frequency interference
    SELCAL_FAILURE = "selcal"  # SELCAL not responding
    PARTIAL = "partial"  # Intermittent communications
    # New failure types
    SIGNAL_DEGRADATION = "signal_degradation"  # Gradual quality loss
    PROPAGATION = "propagation"  # Terrain/LOS obstruction
    FREQUENCY_ERROR = "frequency_error"  # Wrong frequency tuned
    SQUELCH_MALFUNCTION = "squelch"  # Squelch threshold issues
    WEATHER_EFFECT = "weather"  # P-static, icing, lightning
    FACILITY_FAILURE = "facility"  # ATC equipment failure
    HUMAN_FACTOR = "human_factor"  # Distraction, workload
    PTT_MALFUNCTION = "ptt"  # Intermittent PTT/dead mic


class CommStatus(Enum):
    """Communications status."""

    NORMAL = "normal"
    DEGRADED = "degraded"
    FAILED = "failed"
    UNKNOWN = "unknown"


class NORDOProcedure(Enum):
    """NORDO recovery procedure phase."""

    DETECTION = "detection"  # Identifying NORDO condition
    BLIND_CALLS = "blind_calls"  # Broadcasting in the blind
    ALTERNATE_FREQ = "alternate_freq"  # Trying alternate frequencies
    IDENT_SQUAWK = "ident_squawk"  # Requesting transponder ident
    SQUAWK_7600 = "squawk_7600"  # Lost comm squawk
    VISUAL_SIGNALS = "visual_signals"  # Light gun signals
    CLEARANCE_ASSUMED = "clearance_assumed"  # Last assigned/expected


# =============================================================================
# HETERODYNE INTERFERENCE MODEL
# =============================================================================

class HeterodyneCategory(Enum):
    """Category of heterodyne interference based on beat frequency.

    When two carriers at frequencies f1 and f2 are received simultaneously,
    they produce a beat frequency at |f1 - f2|. The effect on intelligibility
    depends on where this beat frequency falls.

    References:
        - ITU-R SM.1446 - Definition of spectrum use
        - ICAO Annex 10 Vol III - VHF channel spacing
    """

    CO_CHANNEL = "co_channel"  # Same frequency, complete interference
    NEAR_CO_CHANNEL = "near_co_channel"  # <100 Hz, slow warbling/fading
    AUDIBLE_HETERODYNE = "audible_heterodyne"  # 100-3000 Hz, squeal/whistle
    EDGE_HETERODYNE = "edge_heterodyne"  # 3000-8330 Hz, partial interference
    ADJACENT_CHANNEL = "adjacent_channel"  # >8.33 kHz, minimal if good selectivity


@dataclass
class HeterodyneEvent:
    """Heterodyne interference event.

    Models the beat frequency interference when two transmitters operate
    on the same or nearby frequencies simultaneously.

    Attributes:
        frequency1_mhz: First transmitter frequency
        frequency2_mhz: Second transmitter frequency
        callsign1: First transmitter callsign
        callsign2: Second transmitter callsign
        start_time: When interference started
        end_time: When interference ended
        beat_frequency_hz: Calculated beat frequency
        category: Heterodyne category
        intelligibility1: Intelligibility of first transmission (0-1)
        intelligibility2: Intelligibility of second transmission (0-1)
        power_ratio_db: Power difference between transmitters
    """

    frequency1_mhz: float
    frequency2_mhz: float
    callsign1: str
    callsign2: str
    start_time: datetime
    end_time: Optional[datetime] = None
    beat_frequency_hz: float = 0.0
    category: HeterodyneCategory = HeterodyneCategory.CO_CHANNEL
    intelligibility1: float = 0.0
    intelligibility2: float = 0.0
    power_ratio_db: float = 0.0
    resolved: bool = False

    def __post_init__(self):
        """Calculate beat frequency and category."""
        if self.beat_frequency_hz == 0.0:
            self.beat_frequency_hz = abs(self.frequency1_mhz - self.frequency2_mhz) * 1_000_000  # Convert to Hz
            self.category = HeterodyneCalculator.categorize_beat_frequency(self.beat_frequency_hz)

    @property
    def duration_sec(self) -> float:
        """Duration of interference in seconds."""
        end = self.end_time if self.resolved else datetime.now()
        return (end - self.start_time).total_seconds()

    @property
    def dominant_callsign(self) -> str:
        """Get callsign of stronger signal (capture effect)."""
        if self.power_ratio_db >= 6.0:
            return self.callsign1
        elif self.power_ratio_db <= -6.0:
            return self.callsign2
        return ""  # Neither dominates

    def resolve(self) -> None:
        """Mark heterodyne as resolved."""
        self.end_time = datetime.now()
        self.resolved = True


class HeterodyneCalculator:
    """Calculates heterodyne interference effects.

    Models the physical phenomenon of beat frequency interference
    in aviation VHF communications (118-137 MHz band).

    The heterodyne effect occurs when two RF carriers mix in a receiver,
    producing sum and difference frequencies. The difference frequency
    (beat frequency) falls in the audible range when carriers are close,
    producing the characteristic "heterodyne whistle."

    Key thresholds:
        - 0 Hz: Co-channel, direct interference
        - <100 Hz: Slow fading/warbling, unintelligible
        - 100-3000 Hz: Audible heterodyne squeal, very difficult
        - 3000-8330 Hz: Edge of audible, some intelligibility
        - >8330 Hz: Adjacent channel, receiver filters help

    FM Capture Effect:
        In FM receivers (aviation VHF is AM, but principle applies),
        a signal 6+ dB stronger will "capture" the receiver.
        In AM, both signals are heard but stronger dominates.
    """

    # Voice frequency band (affects intelligibility)
    VOICE_LOW_HZ = 300.0  # Lower limit of voice band
    VOICE_HIGH_HZ = 3000.0  # Upper limit of voice band

    # Channel spacing thresholds
    CHANNEL_SPACING_833_HZ = 8330.0  # 8.33 kHz ICAO spacing
    CHANNEL_SPACING_25K_HZ = 25000.0  # 25 kHz legacy spacing

    # Capture effect threshold (AM radio)
    CAPTURE_THRESHOLD_DB = 6.0  # Signal difference for capture

    @classmethod
    def categorize_beat_frequency(cls, beat_freq_hz: float) -> HeterodyneCategory:
        """Categorize interference based on beat frequency.

        Args:
            beat_freq_hz: Beat frequency in Hz

        Returns:
            HeterodyneCategory classification
        """
        if beat_freq_hz < 10.0:
            return HeterodyneCategory.CO_CHANNEL
        elif beat_freq_hz < 100.0:
            return HeterodyneCategory.NEAR_CO_CHANNEL
        elif beat_freq_hz < 3000.0:
            return HeterodyneCategory.AUDIBLE_HETERODYNE
        elif beat_freq_hz < cls.CHANNEL_SPACING_833_HZ:
            return HeterodyneCategory.EDGE_HETERODYNE
        else:
            return HeterodyneCategory.ADJACENT_CHANNEL

    @classmethod
    def calculate_beat_frequency(
        cls,
        freq1_mhz: float,
        freq2_mhz: float,
    ) -> float:
        """Calculate beat frequency between two carriers.

        Args:
            freq1_mhz: First frequency in MHz
            freq2_mhz: Second frequency in MHz

        Returns:
            Beat frequency in Hz
        """
        return abs(freq1_mhz - freq2_mhz) * 1_000_000

    @classmethod
    def calculate_intelligibility(
        cls,
        beat_freq_hz: float,
        power_ratio_db: float = 0.0,
        is_stronger: bool = True,
    ) -> float:
        """Calculate intelligibility of a transmission under heterodyne.

        Models how understandable a transmission is when interfered with.
        Based on beat frequency location relative to voice band and
        relative signal strength (capture effect).

        Args:
            beat_freq_hz: Beat frequency in Hz
            power_ratio_db: Power advantage/disadvantage in dB
            is_stronger: Whether this is the stronger signal

        Returns:
            Intelligibility score 0.0 (unintelligible) to 1.0 (clear)
        """
        category = cls.categorize_beat_frequency(beat_freq_hz)

        # Base intelligibility by category
        base_intel = {
            HeterodyneCategory.CO_CHANNEL: 0.1,  # Almost unintelligible
            HeterodyneCategory.NEAR_CO_CHANNEL: 0.15,  # Slow warbling
            HeterodyneCategory.AUDIBLE_HETERODYNE: 0.25,  # Squeal interference
            HeterodyneCategory.EDGE_HETERODYNE: 0.5,  # Partial
            HeterodyneCategory.ADJACENT_CHANNEL: 0.85,  # Good selectivity helps
        }.get(category, 0.5)

        # Apply capture effect for AM receivers
        # Stronger signal gets intelligibility boost
        if abs(power_ratio_db) >= cls.CAPTURE_THRESHOLD_DB:
            if is_stronger:
                # Capture effect - stronger signal dominates
                capture_bonus = min(0.5, abs(power_ratio_db) / 20.0)
                base_intel = min(1.0, base_intel + capture_bonus)
            else:
                # Weaker signal is suppressed
                capture_penalty = min(0.4, abs(power_ratio_db) / 20.0)
                base_intel = max(0.0, base_intel - capture_penalty)

        # Heterodyne in voice band is most disruptive
        if cls.VOICE_LOW_HZ <= beat_freq_hz <= cls.VOICE_HIGH_HZ:
            # Heterodyne squeal masks voice frequencies
            base_intel *= 0.6

        return round(base_intel, 2)

    @classmethod
    def calculate_interference(
        cls,
        freq1_mhz: float,
        freq2_mhz: float,
        callsign1: str,
        callsign2: str,
        power1_dbm: float = 0.0,
        power2_dbm: float = 0.0,
    ) -> HeterodyneEvent:
        """Calculate full heterodyne interference event.

        Args:
            freq1_mhz: First transmitter frequency
            freq2_mhz: Second transmitter frequency
            callsign1: First transmitter callsign
            callsign2: Second transmitter callsign
            power1_dbm: First transmitter power in dBm
            power2_dbm: Second transmitter power in dBm

        Returns:
            HeterodyneEvent with calculated parameters
        """
        beat_freq = cls.calculate_beat_frequency(freq1_mhz, freq2_mhz)
        category = cls.categorize_beat_frequency(beat_freq)
        power_ratio = power1_dbm - power2_dbm

        intel1 = cls.calculate_intelligibility(
            beat_freq,
            power_ratio,
            is_stronger=(power_ratio >= 0),
        )
        intel2 = cls.calculate_intelligibility(
            beat_freq,
            -power_ratio,
            is_stronger=(power_ratio < 0),
        )

        return HeterodyneEvent(
            frequency1_mhz=freq1_mhz,
            frequency2_mhz=freq2_mhz,
            callsign1=callsign1,
            callsign2=callsign2,
            start_time=datetime.now(),
            beat_frequency_hz=beat_freq,
            category=category,
            intelligibility1=intel1,
            intelligibility2=intel2,
            power_ratio_db=power_ratio,
        )

    @classmethod
    def get_heterodyne_description(cls, category: HeterodyneCategory) -> str:
        """Get human-readable description of heterodyne effect.

        Args:
            category: Heterodyne category

        Returns:
            Description string
        """
        descriptions = {
            HeterodyneCategory.CO_CHANNEL: "Co-channel interference - transmissions overlap completely",
            HeterodyneCategory.NEAR_CO_CHANNEL: "Near co-channel - slow fading/warbling effect",
            HeterodyneCategory.AUDIBLE_HETERODYNE: "Heterodyne whistle - audible squeal masking voice",
            HeterodyneCategory.EDGE_HETERODYNE: "Edge heterodyne - high-pitched interference",
            HeterodyneCategory.ADJACENT_CHANNEL: "Adjacent channel - minimal with good selectivity",
        }
        return descriptions.get(category, "Unknown interference type")

    @classmethod
    def estimate_message_recovery(
        cls,
        intelligibility: float,
        message_length: int = 10,
        pilot_experience: float = 0.7,
    ) -> tuple[float, int]:
        """Estimate how much of a message can be recovered.

        Experienced pilots can often reconstruct partial messages
        from context and standard phraseology.

        Args:
            intelligibility: Base intelligibility score
            message_length: Number of words in message
            pilot_experience: Experience factor 0-1 (affects reconstruction)

        Returns:
            Tuple of (recovery_probability, estimated_words_understood)
        """
        # Base words understood
        base_words = int(message_length * intelligibility)

        # Experience helps reconstruct from partial
        if intelligibility > 0.3:
            reconstruction_bonus = (1.0 - intelligibility) * pilot_experience * 0.3
            recovery_prob = min(1.0, intelligibility + reconstruction_bonus)
        else:
            # Too garbled to reconstruct
            recovery_prob = intelligibility

        estimated_words = int(message_length * recovery_prob)

        return round(recovery_prob, 2), estimated_words


class HeterodyneDetector:
    """Detects and tracks heterodyne interference events.

    Monitors active transmissions on frequencies and identifies
    when simultaneous transmissions create heterodyne interference.
    """

    def __init__(self):
        """Initialize heterodyne detector."""
        self._active_transmissions: dict[str, tuple[float, float, datetime]] = {}  # callsign -> (freq, power, start)
        self._heterodyne_events: list[HeterodyneEvent] = []
        self._callbacks: list[Callable[[HeterodyneEvent], None]] = []

    def start_transmission(
        self,
        callsign: str,
        frequency_mhz: float,
        power_dbm: float = 0.0,
        timestamp: Optional[datetime] = None,
    ) -> Optional[HeterodyneEvent]:
        """Record transmission start and check for heterodyne.

        Args:
            callsign: Transmitter callsign
            frequency_mhz: Transmission frequency
            power_dbm: Transmitter power in dBm
            timestamp: Start time

        Returns:
            HeterodyneEvent if interference detected
        """
        if timestamp is None:
            timestamp = datetime.now()

        # Check for interference with existing transmissions
        heterodyne_event = None
        for other_cs, (other_freq, other_power, _) in self._active_transmissions.items():
            beat_freq = HeterodyneCalculator.calculate_beat_frequency(frequency_mhz, other_freq)

            # Interference if within 25 kHz (even adjacent channel has some effect)
            if beat_freq < HeterodyneCalculator.CHANNEL_SPACING_25K_HZ:
                heterodyne_event = HeterodyneCalculator.calculate_interference(
                    frequency_mhz, other_freq,
                    callsign, other_cs,
                    power_dbm, other_power,
                )
                self._heterodyne_events.append(heterodyne_event)

                for callback in self._callbacks:
                    callback(heterodyne_event)

        # Record this transmission
        self._active_transmissions[callsign] = (frequency_mhz, power_dbm, timestamp)

        return heterodyne_event

    def end_transmission(
        self,
        callsign: str,
        timestamp: Optional[datetime] = None,
    ) -> Optional[float]:
        """Record transmission end.

        Args:
            callsign: Transmitter callsign
            timestamp: End time

        Returns:
            Duration of transmission in seconds
        """
        if callsign not in self._active_transmissions:
            return None

        freq, power, start_time = self._active_transmissions.pop(callsign)

        if timestamp is None:
            timestamp = datetime.now()

        duration = (timestamp - start_time).total_seconds()

        # Resolve any active heterodyne events involving this callsign
        for event in self._heterodyne_events:
            if not event.resolved and (event.callsign1 == callsign or event.callsign2 == callsign):
                event.resolve()

        return duration

    def get_active_heterodynes(self) -> list[HeterodyneEvent]:
        """Get all active heterodyne events.

        Returns:
            List of unresolved heterodyne events
        """
        return [e for e in self._heterodyne_events if not e.resolved]

    def get_heterodyne_for_frequency(self, frequency_mhz: float) -> list[HeterodyneEvent]:
        """Get heterodyne events affecting a frequency.

        Args:
            frequency_mhz: Frequency to check

        Returns:
            List of heterodyne events on or near this frequency
        """
        result = []
        for event in self._heterodyne_events:
            if not event.resolved:
                if (abs(event.frequency1_mhz - frequency_mhz) < 0.025 or
                    abs(event.frequency2_mhz - frequency_mhz) < 0.025):
                    result.append(event)
        return result

    def register_callback(self, callback: Callable[[HeterodyneEvent], None]) -> None:
        """Register callback for heterodyne events.

        Args:
            callback: Function to call on heterodyne detection
        """
        self._callbacks.append(callback)

    def get_statistics(self) -> dict:
        """Get heterodyne detection statistics.

        Returns:
            Dict with statistics
        """
        active = self.get_active_heterodynes()
        by_category = {}
        for event in self._heterodyne_events:
            cat = event.category.value
            by_category[cat] = by_category.get(cat, 0) + 1

        return {
            "total_events": len(self._heterodyne_events),
            "active_events": len(active),
            "events_by_category": by_category,
            "active_transmissions": len(self._active_transmissions),
        }

    def get_event_history(self, limit: int = 50) -> list[HeterodyneEvent]:
        """Get heterodyne event history.

        Args:
            limit: Maximum events to return

        Returns:
            Recent heterodyne events
        """
        return sorted(
            self._heterodyne_events,
            key=lambda e: e.start_time,
            reverse=True,
        )[:limit]


# Factory function for heterodyne detector
def create_heterodyne_detector() -> HeterodyneDetector:
    """Create a heterodyne detector.

    Returns:
        Configured HeterodyneDetector
    """
    return HeterodyneDetector()


# =============================================================================
# SIGNAL DEGRADATION MODEL (Continuous 0-100%)
# =============================================================================


class DegradationType(Enum):
    """Type of gradual signal degradation."""

    ANTENNA_EFFICIENCY = "antenna"  # Corrosion, ice, damage
    TX_POWER = "tx_power"  # PA amplifier, voltage
    RX_SENSITIVITY = "rx_sensitivity"  # Front-end, AGC
    AUDIO_QUALITY = "audio"  # Clipping, distortion


@dataclass
class SignalQualityState:
    """Continuous signal quality state for an aircraft.

    Models gradual degradation of communication equipment
    using continuous 0-100% effectiveness values.

    Attributes:
        callsign: Aircraft callsign
        antenna_efficiency_pct: Antenna effectiveness (ice, corrosion, damage)
        tx_power_pct: Transmitter power output level
        rx_sensitivity_pct: Receiver sensitivity level
        squelch_offset_db: Squelch threshold error (+ = too high)
        noise_floor_db: Environmental noise floor
        last_update: Last state update time
    """

    callsign: str
    antenna_efficiency_pct: float = 100.0
    tx_power_pct: float = 100.0
    rx_sensitivity_pct: float = 100.0
    squelch_offset_db: float = 0.0
    noise_floor_db: float = -110.0  # Typical VHF noise floor
    last_update: datetime = field(default_factory=datetime.now)

    @property
    def composite_quality_pct(self) -> float:
        """Calculate overall signal quality.

        Returns:
            Composite quality 0-100%
        """
        # Multiplicative model - all factors compound
        return (
            self.antenna_efficiency_pct *
            self.tx_power_pct *
            self.rx_sensitivity_pct
        ) / 10000

    @property
    def effective_tx_power_db(self) -> float:
        """Calculate effective transmit power reduction.

        Returns:
            Power reduction in dB (0 = no loss, negative = loss)
        """
        import math
        if self.tx_power_pct <= 0:
            return -60.0  # Essentially no signal
        return 10 * math.log10(self.tx_power_pct / 100.0)

    @property
    def effective_rx_sensitivity_db(self) -> float:
        """Calculate effective receiver sensitivity degradation.

        Returns:
            Sensitivity degradation in dB
        """
        import math
        if self.rx_sensitivity_pct <= 0:
            return -60.0
        return 10 * math.log10(self.rx_sensitivity_pct / 100.0)

    def get_quality_level(self) -> str:
        """Get human-readable quality level.

        Returns:
            Quality level string
        """
        q = self.composite_quality_pct
        if q >= 90:
            return "EXCELLENT"
        elif q >= 70:
            return "GOOD"
        elif q >= 50:
            return "MARGINAL"
        elif q >= 25:
            return "POOR"
        else:
            return "UNUSABLE"


class SignalDegradationTracker:
    """Tracks gradual equipment degradation using Weibull distribution.

    Models realistic equipment wear and environmental effects
    on radio communication quality.

    References:
        - Weibull distribution for equipment reliability modeling
        - FAA AC 43.13-1B - Acceptable Means of Compliance
    """

    # Weibull shape parameters for different failure modes
    WEIBULL_SHAPES = {
        DegradationType.ANTENNA_EFFICIENCY: 2.5,  # Wear-out
        DegradationType.TX_POWER: 2.0,  # Gradual degradation
        DegradationType.RX_SENSITIVITY: 1.8,  # Mixed failure modes
        DegradationType.AUDIO_QUALITY: 3.0,  # Steep wear-out
    }

    # Mean time between failures (hours) for each component
    MTBF_HOURS = {
        DegradationType.ANTENNA_EFFICIENCY: 5000,
        DegradationType.TX_POWER: 3000,
        DegradationType.RX_SENSITIVITY: 4000,
        DegradationType.AUDIO_QUALITY: 6000,
    }

    def __init__(self):
        """Initialize degradation tracker."""
        self._states: dict[str, SignalQualityState] = {}
        self._operating_hours: dict[str, float] = {}
        self._callbacks: list[Callable[[str, SignalQualityState], None]] = []

    def get_or_create_state(self, callsign: str) -> SignalQualityState:
        """Get or create signal quality state for aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            SignalQualityState for the aircraft
        """
        if callsign not in self._states:
            self._states[callsign] = SignalQualityState(callsign=callsign)
            self._operating_hours[callsign] = 0.0
        return self._states[callsign]

    def apply_wear(
        self,
        callsign: str,
        elapsed_hours: float,
        degradation_type: Optional[DegradationType] = None,
    ) -> SignalQualityState:
        """Apply time-based equipment wear.

        Uses Weibull distribution to model realistic degradation.

        Args:
            callsign: Aircraft callsign
            elapsed_hours: Hours of operation
            degradation_type: Specific type to degrade (or all if None)

        Returns:
            Updated SignalQualityState
        """
        import math
        import random

        state = self.get_or_create_state(callsign)
        self._operating_hours[callsign] += elapsed_hours
        total_hours = self._operating_hours[callsign]

        types_to_apply = (
            [degradation_type] if degradation_type
            else list(DegradationType)
        )

        for dtype in types_to_apply:
            shape = self.WEIBULL_SHAPES.get(dtype, 2.0)
            mtbf = self.MTBF_HOURS.get(dtype, 4000)

            # Weibull reliability: R(t) = exp(-(t/scale)^shape)
            scale = mtbf / math.gamma(1 + 1/shape)
            reliability = math.exp(-((total_hours / scale) ** shape))

            # Add random variation
            variation = random.gauss(0, 0.02)
            effectiveness = max(0, min(100, reliability * 100 + variation * 100))

            if dtype == DegradationType.ANTENNA_EFFICIENCY:
                state.antenna_efficiency_pct = effectiveness
            elif dtype == DegradationType.TX_POWER:
                state.tx_power_pct = effectiveness
            elif dtype == DegradationType.RX_SENSITIVITY:
                state.rx_sensitivity_pct = effectiveness

        state.last_update = datetime.now()

        # Notify callbacks if quality degraded significantly
        if state.composite_quality_pct < 70:
            for callback in self._callbacks:
                callback(callsign, state)

        return state

    def apply_environmental(
        self,
        callsign: str,
        ice_accumulation_pct: float = 0.0,
        corrosion_level: float = 0.0,
        voltage_drop_pct: float = 0.0,
    ) -> SignalQualityState:
        """Apply environmental degradation factors.

        Args:
            callsign: Aircraft callsign
            ice_accumulation_pct: Ice on antenna 0-100%
            corrosion_level: Antenna corrosion 0-1
            voltage_drop_pct: Power supply voltage drop 0-100%

        Returns:
            Updated SignalQualityState
        """
        state = self.get_or_create_state(callsign)

        # Ice reduces antenna efficiency
        if ice_accumulation_pct > 0:
            ice_factor = 1.0 - (ice_accumulation_pct / 100.0) * 0.8
            state.antenna_efficiency_pct *= ice_factor

        # Corrosion increases antenna impedance mismatch
        if corrosion_level > 0:
            corrosion_factor = 1.0 - corrosion_level * 0.5
            state.antenna_efficiency_pct *= corrosion_factor

        # Voltage drop reduces TX power
        if voltage_drop_pct > 0:
            voltage_factor = 1.0 - (voltage_drop_pct / 100.0) * 0.6
            state.tx_power_pct *= voltage_factor

        state.last_update = datetime.now()
        return state

    def set_noise_floor(self, callsign: str, noise_db: float) -> None:
        """Set environmental noise floor.

        Args:
            callsign: Aircraft callsign
            noise_db: Noise floor in dB (typical -110 to -90)
        """
        state = self.get_or_create_state(callsign)
        state.noise_floor_db = noise_db

    def calculate_effective_range(
        self,
        callsign: str,
        base_range_nm: float = 200.0,
    ) -> float:
        """Calculate effective communication range.

        Args:
            callsign: Aircraft callsign
            base_range_nm: Nominal VHF range in nautical miles

        Returns:
            Effective range in NM
        """
        import math

        state = self.get_or_create_state(callsign)

        # Range is proportional to sqrt of power
        power_factor = math.sqrt(state.tx_power_pct / 100.0)

        # Antenna affects range linearly
        antenna_factor = state.antenna_efficiency_pct / 100.0

        return base_range_nm * power_factor * antenna_factor

    def calculate_link_margin(
        self,
        callsign: str,
        path_loss_db: float,
        required_snr_db: float = 10.0,
    ) -> float:
        """Calculate link margin for communication.

        Args:
            callsign: Aircraft callsign
            path_loss_db: Path loss in dB
            required_snr_db: Required SNR for readable signal

        Returns:
            Link margin in dB (positive = good, negative = marginal/lost)
        """
        state = self.get_or_create_state(callsign)

        # Typical VHF aircraft radio: 25W (44 dBm)
        base_tx_power_dbm = 44.0
        effective_tx = base_tx_power_dbm + state.effective_tx_power_db

        # Antenna gain (typical dipole ~2 dBi)
        antenna_gain = 2.0 * (state.antenna_efficiency_pct / 100.0)

        # Received signal strength
        rx_signal = effective_tx + antenna_gain - path_loss_db

        # Receiver sensitivity affected by degradation
        rx_sensitivity = -107.0 + state.effective_rx_sensitivity_db

        # SNR at receiver
        snr = rx_signal - state.noise_floor_db

        # Link margin
        return snr - required_snr_db

    def get_signal_quality(self, callsign: str) -> Optional[SignalQualityState]:
        """Get current signal quality state.

        Args:
            callsign: Aircraft callsign

        Returns:
            SignalQualityState if tracked
        """
        return self._states.get(callsign)

    def reset_state(self, callsign: str) -> None:
        """Reset signal quality to pristine condition.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._states:
            self._states[callsign] = SignalQualityState(callsign=callsign)
            self._operating_hours[callsign] = 0.0

    def register_callback(
        self,
        callback: Callable[[str, SignalQualityState], None],
    ) -> None:
        """Register callback for degradation alerts.

        Args:
            callback: Function called when quality degrades
        """
        self._callbacks.append(callback)

    def get_degraded_aircraft(self, threshold_pct: float = 70.0) -> list[str]:
        """Get aircraft with degraded signal quality.

        Args:
            threshold_pct: Quality threshold

        Returns:
            List of callsigns below threshold
        """
        return [
            cs for cs, state in self._states.items()
            if state.composite_quality_pct < threshold_pct
        ]

    def get_statistics(self) -> dict:
        """Get degradation statistics.

        Returns:
            Dictionary with stats
        """
        if not self._states:
            return {
                "tracked_aircraft": 0,
                "degraded_count": 0,
                "avg_quality_pct": 100.0,
            }

        qualities = [s.composite_quality_pct for s in self._states.values()]
        return {
            "tracked_aircraft": len(self._states),
            "degraded_count": len(self.get_degraded_aircraft()),
            "avg_quality_pct": sum(qualities) / len(qualities),
            "min_quality_pct": min(qualities),
            "max_quality_pct": max(qualities),
        }


def create_signal_degradation_tracker() -> SignalDegradationTracker:
    """Create a signal degradation tracker.

    Returns:
        Configured SignalDegradationTracker
    """
    return SignalDegradationTracker()


# =============================================================================
# FREQUENCY SELECTION ERRORS
# =============================================================================


class FrequencyErrorType(Enum):
    """Type of frequency selection error."""

    PILOT_ERROR = "pilot_error"  # Wrong frequency entered
    STUCK_SELECTOR = "stuck_selector"  # Hardware malfunction
    DUAL_WATCH_MISCONFIG = "dual_watch"  # Wrong secondary
    NOT_MONITORING = "not_monitoring"  # Distracted, not listening


@dataclass
class FrequencyErrorEvent:
    """Frequency selection error event.

    Tracks when aircraft is tuned to wrong frequency.

    Attributes:
        callsign: Aircraft callsign
        intended_freq_mhz: Assigned/expected frequency
        actual_freq_mhz: Actually tuned frequency
        error_type: Type of error
        detected_time: When error was detected
        duration_sec: How long error persisted
        resolved: Whether error is corrected
    """

    callsign: str
    intended_freq_mhz: float
    actual_freq_mhz: float
    error_type: FrequencyErrorType
    detected_time: datetime = field(default_factory=datetime.now)
    resolved_time: Optional[datetime] = None
    resolved: bool = False

    @property
    def duration_sec(self) -> float:
        """Duration of frequency error."""
        end = self.resolved_time if self.resolved else datetime.now()
        return (end - self.detected_time).total_seconds()

    @property
    def frequency_offset_khz(self) -> float:
        """Offset between intended and actual frequency in kHz."""
        return abs(self.intended_freq_mhz - self.actual_freq_mhz) * 1000

    def resolve(self) -> None:
        """Mark error as resolved."""
        self.resolved = True
        self.resolved_time = datetime.now()


class FrequencyErrorDetector:
    """Detects frequency selection errors.

    Tracks assigned vs tuned frequencies and identifies
    when aircraft are on the wrong frequency.
    """

    # Common frequency transposition errors (kHz)
    COMMON_ERRORS = [
        10.0,   # 1 and 0 transposed
        100.0,  # Digit shifted
        8.33,   # 8.33 vs 25 kHz spacing
        25.0,   # Channel off by one
    ]

    def __init__(self):
        """Initialize frequency error detector."""
        self._assignments: dict[str, float] = {}  # callsign -> assigned freq
        self._tuned: dict[str, float] = {}  # callsign -> tuned freq
        self._errors: list[FrequencyErrorEvent] = []
        self._callbacks: list[Callable[[FrequencyErrorEvent], None]] = []

    def track_assignment(
        self,
        callsign: str,
        frequency_mhz: float,
    ) -> None:
        """Record frequency assignment.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Assigned frequency
        """
        self._assignments[callsign] = frequency_mhz

        # Check if already tuned to different frequency
        if callsign in self._tuned:
            self._check_for_error(callsign)

    def report_tuned_frequency(
        self,
        callsign: str,
        frequency_mhz: float,
    ) -> Optional[FrequencyErrorEvent]:
        """Report aircraft's tuned frequency.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Currently tuned frequency

        Returns:
            FrequencyErrorEvent if error detected
        """
        self._tuned[callsign] = frequency_mhz
        return self._check_for_error(callsign)

    def _check_for_error(self, callsign: str) -> Optional[FrequencyErrorEvent]:
        """Check for frequency error.

        Args:
            callsign: Aircraft callsign

        Returns:
            FrequencyErrorEvent if mismatch found
        """
        if callsign not in self._assignments or callsign not in self._tuned:
            return None

        assigned = self._assignments[callsign]
        tuned = self._tuned[callsign]

        # Allow 1 kHz tolerance for rounding
        if abs(assigned - tuned) < 0.001:
            # Correct frequency - resolve any existing error
            for event in self._errors:
                if event.callsign == callsign and not event.resolved:
                    event.resolve()
            return None

        # Check if already tracking this error
        for event in self._errors:
            if (event.callsign == callsign and
                not event.resolved and
                abs(event.actual_freq_mhz - tuned) < 0.001):
                return event

        # Determine error type
        error_type = self._classify_error(assigned, tuned)

        event = FrequencyErrorEvent(
            callsign=callsign,
            intended_freq_mhz=assigned,
            actual_freq_mhz=tuned,
            error_type=error_type,
        )
        self._errors.append(event)

        for callback in self._callbacks:
            callback(event)

        return event

    def _classify_error(
        self,
        intended: float,
        actual: float,
    ) -> FrequencyErrorType:
        """Classify the type of frequency error.

        Args:
            intended: Intended frequency
            actual: Actual frequency

        Returns:
            FrequencyErrorType
        """
        offset_khz = abs(intended - actual) * 1000

        # Check for common transposition patterns
        for common in self.COMMON_ERRORS:
            if abs(offset_khz - common) < 1.0:
                return FrequencyErrorType.PILOT_ERROR

        # Large offset suggests stuck selector
        if offset_khz > 1000:  # More than 1 MHz off
            return FrequencyErrorType.STUCK_SELECTOR

        return FrequencyErrorType.PILOT_ERROR

    def simulate_not_monitoring(
        self,
        callsign: str,
        probability: float = 0.01,
    ) -> bool:
        """Simulate pilot not monitoring assigned frequency.

        Args:
            callsign: Aircraft callsign
            probability: Probability of not monitoring (0-1)

        Returns:
            True if not monitoring simulated
        """
        import random

        if random.random() < probability:
            if callsign in self._assignments:
                event = FrequencyErrorEvent(
                    callsign=callsign,
                    intended_freq_mhz=self._assignments[callsign],
                    actual_freq_mhz=self._assignments[callsign],  # Same freq but not monitoring
                    error_type=FrequencyErrorType.NOT_MONITORING,
                )
                self._errors.append(event)

                for callback in self._callbacks:
                    callback(event)
                return True

        return False

    def clear_assignment(self, callsign: str) -> None:
        """Clear frequency tracking for aircraft.

        Args:
            callsign: Aircraft callsign
        """
        self._assignments.pop(callsign, None)
        self._tuned.pop(callsign, None)

    def register_callback(
        self,
        callback: Callable[[FrequencyErrorEvent], None],
    ) -> None:
        """Register callback for frequency errors.

        Args:
            callback: Function to call on error detection
        """
        self._callbacks.append(callback)

    def get_active_errors(self) -> list[FrequencyErrorEvent]:
        """Get unresolved frequency errors.

        Returns:
            List of active errors
        """
        return [e for e in self._errors if not e.resolved]

    def get_statistics(self) -> dict:
        """Get frequency error statistics.

        Returns:
            Dictionary with stats
        """
        active = self.get_active_errors()
        by_type = {}
        for e in self._errors:
            t = e.error_type.value
            by_type[t] = by_type.get(t, 0) + 1

        return {
            "total_errors": len(self._errors),
            "active_errors": len(active),
            "tracked_aircraft": len(self._assignments),
            "errors_by_type": by_type,
        }


def create_frequency_error_detector() -> FrequencyErrorDetector:
    """Create a frequency error detector.

    Returns:
        Configured FrequencyErrorDetector
    """
    return FrequencyErrorDetector()


# =============================================================================
# SQUELCH/AUDIO MALFUNCTIONS
# =============================================================================


class SquelchMalfunctionType(Enum):
    """Type of squelch malfunction."""

    THRESHOLD_HIGH = "threshold_high"  # Blocks weak signals
    THRESHOLD_LOW = "threshold_low"  # Noise breakthrough
    STUCK_OPEN = "stuck_open"  # Always receiving noise
    STUCK_CLOSED = "stuck_closed"  # Never receives


@dataclass
class AudioQualityState:
    """Audio quality state for an aircraft.

    Tracks squelch and audio issues that affect
    ability to hear/transmit clearly.

    Attributes:
        callsign: Aircraft callsign
        squelch_malfunction: Type of squelch issue
        squelch_threshold_offset_db: Squelch error (+high, -low)
        audio_clipping: Whether TX audio is clipping
        volume_level_pct: Headset/speaker volume 0-100%
        feedback_loop: Whether audio feedback exists
        sidetone_failure: Cannot hear own transmission
    """

    callsign: str
    squelch_malfunction: Optional[SquelchMalfunctionType] = None
    squelch_threshold_offset_db: float = 0.0
    audio_clipping: bool = False
    volume_level_pct: float = 100.0
    feedback_loop: bool = False
    sidetone_failure: bool = False

    @property
    def rx_functional(self) -> bool:
        """Check if receiver audio is functional."""
        if self.squelch_malfunction == SquelchMalfunctionType.STUCK_CLOSED:
            return False
        if self.volume_level_pct < 10:
            return False
        return True

    @property
    def tx_functional(self) -> bool:
        """Check if transmitter audio is functional."""
        if self.feedback_loop:
            return False  # Feedback prevents normal operation
        return True


class AudioQualityTracker:
    """Tracks audio quality issues.

    Models squelch malfunctions and audio distortion
    that affect communication intelligibility.
    """

    # Typical squelch threshold for VHF aviation
    NOMINAL_SQUELCH_DB = -107.0

    def __init__(self):
        """Initialize audio quality tracker."""
        self._states: dict[str, AudioQualityState] = {}
        self._callbacks: list[Callable[[str, AudioQualityState], None]] = []

    def get_or_create_state(self, callsign: str) -> AudioQualityState:
        """Get or create audio quality state.

        Args:
            callsign: Aircraft callsign

        Returns:
            AudioQualityState
        """
        if callsign not in self._states:
            self._states[callsign] = AudioQualityState(callsign=callsign)
        return self._states[callsign]

    def apply_squelch_malfunction(
        self,
        callsign: str,
        malfunction_type: SquelchMalfunctionType,
        severity_db: float = 10.0,
    ) -> AudioQualityState:
        """Apply a squelch malfunction.

        Args:
            callsign: Aircraft callsign
            malfunction_type: Type of malfunction
            severity_db: Threshold offset in dB

        Returns:
            Updated AudioQualityState
        """
        state = self.get_or_create_state(callsign)
        state.squelch_malfunction = malfunction_type

        if malfunction_type == SquelchMalfunctionType.THRESHOLD_HIGH:
            state.squelch_threshold_offset_db = abs(severity_db)
        elif malfunction_type == SquelchMalfunctionType.THRESHOLD_LOW:
            state.squelch_threshold_offset_db = -abs(severity_db)
        elif malfunction_type == SquelchMalfunctionType.STUCK_OPEN:
            state.squelch_threshold_offset_db = -50.0  # Always open
        elif malfunction_type == SquelchMalfunctionType.STUCK_CLOSED:
            state.squelch_threshold_offset_db = 50.0  # Never opens

        for callback in self._callbacks:
            callback(callsign, state)

        return state

    def set_audio_clipping(self, callsign: str, clipping: bool) -> None:
        """Set audio clipping state.

        Args:
            callsign: Aircraft callsign
            clipping: Whether audio is clipping
        """
        state = self.get_or_create_state(callsign)
        state.audio_clipping = clipping

    def set_volume_level(self, callsign: str, volume_pct: float) -> None:
        """Set volume level.

        Args:
            callsign: Aircraft callsign
            volume_pct: Volume level 0-100%
        """
        state = self.get_or_create_state(callsign)
        state.volume_level_pct = max(0, min(100, volume_pct))

    def calculate_audibility(
        self,
        callsign: str,
        signal_strength_db: float,
        noise_floor_db: float = -110.0,
    ) -> float:
        """Calculate audibility of received signal.

        Args:
            callsign: Aircraft callsign
            signal_strength_db: Received signal in dB
            noise_floor_db: Noise floor in dB

        Returns:
            Audibility score 0.0 (inaudible) to 1.0 (clear)
        """
        state = self.get_or_create_state(callsign)

        # Check for stuck closed squelch
        if state.squelch_malfunction == SquelchMalfunctionType.STUCK_CLOSED:
            return 0.0

        # Calculate effective squelch threshold
        threshold = self.NOMINAL_SQUELCH_DB + state.squelch_threshold_offset_db

        # Signal must exceed threshold
        if signal_strength_db < threshold:
            return 0.0

        # Calculate SNR
        snr = signal_strength_db - noise_floor_db

        # Base audibility from SNR
        if snr < 6:
            audibility = 0.1
        elif snr < 10:
            audibility = 0.3
        elif snr < 15:
            audibility = 0.6
        elif snr < 20:
            audibility = 0.85
        else:
            audibility = 1.0

        # Apply volume reduction
        audibility *= (state.volume_level_pct / 100.0)

        # Squelch too low causes noise degradation
        if state.squelch_malfunction == SquelchMalfunctionType.THRESHOLD_LOW:
            audibility *= 0.7

        if state.squelch_malfunction == SquelchMalfunctionType.STUCK_OPEN:
            audibility *= 0.5  # Constant noise background

        return audibility

    def clear_malfunction(self, callsign: str) -> None:
        """Clear squelch malfunction.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._states:
            state = self._states[callsign]
            state.squelch_malfunction = None
            state.squelch_threshold_offset_db = 0.0

    def register_callback(
        self,
        callback: Callable[[str, AudioQualityState], None],
    ) -> None:
        """Register callback for audio issues.

        Args:
            callback: Function to call on issues
        """
        self._callbacks.append(callback)

    def get_aircraft_with_issues(self) -> list[str]:
        """Get aircraft with audio issues.

        Returns:
            List of callsigns with issues
        """
        return [
            cs for cs, state in self._states.items()
            if state.squelch_malfunction is not None or
            state.audio_clipping or
            state.volume_level_pct < 50
        ]

    def get_statistics(self) -> dict:
        """Get audio quality statistics.

        Returns:
            Dictionary with stats
        """
        issues = self.get_aircraft_with_issues()
        return {
            "tracked_aircraft": len(self._states),
            "aircraft_with_issues": len(issues),
            "squelch_malfunctions": len([
                s for s in self._states.values()
                if s.squelch_malfunction is not None
            ]),
        }


def create_audio_quality_tracker() -> AudioQualityTracker:
    """Create an audio quality tracker.

    Returns:
        Configured AudioQualityTracker
    """
    return AudioQualityTracker()


# =============================================================================
# WEATHER EFFECTS ON COMMUNICATIONS
# =============================================================================


class WeatherCommEffect(Enum):
    """Weather effect on communications."""

    PSTATIC = "p_static"  # Precipitation static
    ANTENNA_ICE = "antenna_ice"  # Ice accumulation
    LIGHTNING_DAMAGE = "lightning"  # Post-strike intermittent


@dataclass
class WeatherEffectsState:
    """Weather effects on aircraft communications.

    Attributes:
        callsign: Aircraft callsign
        p_static_db: P-static noise floor increase
        antenna_ice_pct: Ice coverage on antenna 0-100%
        lightning_damage: Whether lightning damage exists
        lightning_strike_time: When lightning struck
    """

    callsign: str
    p_static_db: float = 0.0
    antenna_ice_pct: float = 0.0
    lightning_damage: bool = False
    lightning_strike_time: Optional[datetime] = None

    @property
    def effective_noise_floor_increase(self) -> float:
        """Calculate total noise floor increase from weather.

        Returns:
            Noise increase in dB
        """
        total = self.p_static_db

        # Lightning damage causes intermittent +20dB noise bursts
        if self.lightning_damage:
            total += 10.0

        return total

    @property
    def antenna_efficiency_factor(self) -> float:
        """Calculate antenna efficiency reduction from ice.

        Returns:
            Efficiency factor 0-1
        """
        # Heavy ice can reduce efficiency by up to 50%
        return 1.0 - (self.antenna_ice_pct / 100.0) * 0.5


class WeatherEffectsCalculator:
    """Calculates weather effects on communications.

    Models precipitation static, antenna icing, and
    lightning damage effects on radio equipment.

    References:
        - AIM 6-3-4 (Communications)
        - FAA AC 00-6B (Aviation Weather)
    """

    # P-static noise floor increase per mm/hr precipitation
    PSTATIC_DB_PER_MMHR = 0.5

    # Ice accumulation rate per minute in icing conditions
    ICE_RATE_PCT_PER_MIN = 0.5

    def __init__(self):
        """Initialize weather effects calculator."""
        self._states: dict[str, WeatherEffectsState] = {}
        self._callbacks: list[Callable[[str, WeatherEffectsState], None]] = []

    def get_or_create_state(self, callsign: str) -> WeatherEffectsState:
        """Get or create weather effects state.

        Args:
            callsign: Aircraft callsign

        Returns:
            WeatherEffectsState
        """
        if callsign not in self._states:
            self._states[callsign] = WeatherEffectsState(callsign=callsign)
        return self._states[callsign]

    def calculate_p_static(
        self,
        callsign: str,
        precip_rate_mmhr: float,
        airspeed_kts: float,
    ) -> float:
        """Calculate precipitation static noise.

        P-static increases with precipitation rate and airspeed.

        Args:
            callsign: Aircraft callsign
            precip_rate_mmhr: Precipitation rate in mm/hr
            airspeed_kts: Aircraft airspeed in knots

        Returns:
            P-static noise floor increase in dB
        """
        state = self.get_or_create_state(callsign)

        # Base P-static from precipitation
        base_pstatic = precip_rate_mmhr * self.PSTATIC_DB_PER_MMHR

        # Airspeed factor - higher speed = more static
        speed_factor = min(2.0, airspeed_kts / 250.0)

        state.p_static_db = base_pstatic * speed_factor

        if state.p_static_db > 10:
            for callback in self._callbacks:
                callback(callsign, state)

        return state.p_static_db

    def calculate_ice_accumulation(
        self,
        callsign: str,
        temp_c: float,
        in_cloud: bool,
        duration_min: float,
        anti_ice_on: bool = False,
    ) -> float:
        """Calculate antenna ice accumulation.

        Args:
            callsign: Aircraft callsign
            temp_c: Outside air temperature in Celsius
            in_cloud: Whether in visible moisture
            duration_min: Duration in icing conditions
            anti_ice_on: Whether anti-ice is active

        Returns:
            Ice accumulation percentage
        """
        state = self.get_or_create_state(callsign)

        # Icing only occurs in specific temperature range with moisture
        if not in_cloud or temp_c > 0 or temp_c < -20:
            # Ice sublimation when conditions improve
            if state.antenna_ice_pct > 0:
                state.antenna_ice_pct = max(0, state.antenna_ice_pct - duration_min * 0.2)
            return state.antenna_ice_pct

        # Ice accumulation rate depends on temperature
        # Maximum around -5 to -10 C
        if -10 <= temp_c <= -2:
            rate_factor = 1.5  # Severe
        elif -15 <= temp_c < -10 or -2 < temp_c <= 0:
            rate_factor = 1.0  # Moderate
        else:
            rate_factor = 0.5  # Light

        # Anti-ice reduces accumulation
        if anti_ice_on:
            rate_factor *= 0.2

        accumulation = duration_min * self.ICE_RATE_PCT_PER_MIN * rate_factor
        state.antenna_ice_pct = min(100, state.antenna_ice_pct + accumulation)

        if state.antenna_ice_pct > 25:
            for callback in self._callbacks:
                callback(callsign, state)

        return state.antenna_ice_pct

    def apply_lightning_strike(self, callsign: str) -> WeatherEffectsState:
        """Apply lightning strike damage effects.

        Args:
            callsign: Aircraft callsign

        Returns:
            Updated WeatherEffectsState
        """
        state = self.get_or_create_state(callsign)
        state.lightning_damage = True
        state.lightning_strike_time = datetime.now()

        for callback in self._callbacks:
            callback(callsign, state)

        return state

    def repair_lightning_damage(self, callsign: str) -> None:
        """Mark lightning damage as repaired.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._states:
            self._states[callsign].lightning_damage = False

    def clear_weather_effects(self, callsign: str) -> None:
        """Clear all weather effects.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._states:
            state = self._states[callsign]
            state.p_static_db = 0.0
            state.antenna_ice_pct = 0.0

    def register_callback(
        self,
        callback: Callable[[str, WeatherEffectsState], None],
    ) -> None:
        """Register callback for weather effects.

        Args:
            callback: Function to call on significant effects
        """
        self._callbacks.append(callback)

    def get_affected_aircraft(self) -> list[str]:
        """Get aircraft with weather comm effects.

        Returns:
            List of affected callsigns
        """
        return [
            cs for cs, state in self._states.items()
            if state.p_static_db > 5 or
            state.antenna_ice_pct > 10 or
            state.lightning_damage
        ]

    def get_statistics(self) -> dict:
        """Get weather effects statistics.

        Returns:
            Dictionary with stats
        """
        affected = self.get_affected_aircraft()
        return {
            "tracked_aircraft": len(self._states),
            "affected_aircraft": len(affected),
            "lightning_damaged": len([
                s for s in self._states.values()
                if s.lightning_damage
            ]),
            "severe_pstatic": len([
                s for s in self._states.values()
                if s.p_static_db > 15
            ]),
        }


def create_weather_effects_calculator() -> WeatherEffectsCalculator:
    """Create a weather effects calculator.

    Returns:
        Configured WeatherEffectsCalculator
    """
    return WeatherEffectsCalculator()


# =============================================================================
# ATC FACILITY STATUS
# =============================================================================


class FacilityFailureType(Enum):
    """Type of ATC facility failure."""

    PRIMARY_TX_DOWN = "primary_tx"  # Primary transmitter failed
    BACKUP_TX_DEGRADED = "backup_tx"  # Backup with reduced power
    RECEIVER_DOWN = "rx_down"  # Cannot hear aircraft
    MULTICOUPLER_FAILURE = "multicoupler"  # Antenna distribution failed
    POWER_DEGRADED = "power"  # Generator/UPS issues


@dataclass
class FacilityStatus:
    """ATC facility equipment status.

    Tracks status of ground-based communication equipment.

    Attributes:
        facility_id: Facility identifier (e.g., "JFK_TWR")
        frequencies: Frequencies served by facility
        primary_tx_operational: Primary transmitter status
        backup_tx_operational: Backup transmitter status
        receiver_operational: Receiver status
        tx_power_pct: Transmitter power level 0-100%
        coverage_reduction_pct: Coverage reduction from issues
        failure_time: When failure occurred
    """

    facility_id: str
    frequencies: list = field(default_factory=list)
    primary_tx_operational: bool = True
    backup_tx_operational: bool = True
    receiver_operational: bool = True
    tx_power_pct: float = 100.0
    coverage_reduction_pct: float = 0.0
    failure_time: Optional[datetime] = None

    @property
    def fully_operational(self) -> bool:
        """Check if facility is fully operational."""
        return (
            self.primary_tx_operational and
            self.receiver_operational and
            self.tx_power_pct >= 95
        )

    @property
    def degraded(self) -> bool:
        """Check if facility is degraded but operational."""
        return (
            not self.fully_operational and
            (self.primary_tx_operational or self.backup_tx_operational) and
            self.receiver_operational
        )

    @property
    def failed(self) -> bool:
        """Check if facility has critical failure."""
        return (
            not self.receiver_operational or
            (not self.primary_tx_operational and not self.backup_tx_operational)
        )


class FacilityStatusTracker:
    """Tracks ATC facility equipment status.

    Monitors ground-based communication equipment and
    calculates effective coverage.
    """

    def __init__(self):
        """Initialize facility status tracker."""
        self._facilities: dict[str, FacilityStatus] = {}
        self._callbacks: list[Callable[[str, FacilityStatus], None]] = []

    def get_or_create_facility(
        self,
        facility_id: str,
        frequencies: Optional[list] = None,
    ) -> FacilityStatus:
        """Get or create facility status.

        Args:
            facility_id: Facility identifier
            frequencies: Frequencies served

        Returns:
            FacilityStatus
        """
        if facility_id not in self._facilities:
            self._facilities[facility_id] = FacilityStatus(
                facility_id=facility_id,
                frequencies=frequencies or [],
            )
        return self._facilities[facility_id]

    def report_failure(
        self,
        facility_id: str,
        failure_type: FacilityFailureType,
    ) -> FacilityStatus:
        """Report equipment failure.

        Args:
            facility_id: Facility identifier
            failure_type: Type of failure

        Returns:
            Updated FacilityStatus
        """
        status = self.get_or_create_facility(facility_id)
        status.failure_time = datetime.now()

        if failure_type == FacilityFailureType.PRIMARY_TX_DOWN:
            status.primary_tx_operational = False
            # Backup at 50% power typically
            status.tx_power_pct = 50.0 if status.backup_tx_operational else 0.0
            status.coverage_reduction_pct = 50.0

        elif failure_type == FacilityFailureType.BACKUP_TX_DEGRADED:
            status.backup_tx_operational = False
            if not status.primary_tx_operational:
                status.tx_power_pct = 0.0
                status.coverage_reduction_pct = 100.0

        elif failure_type == FacilityFailureType.RECEIVER_DOWN:
            status.receiver_operational = False

        elif failure_type == FacilityFailureType.MULTICOUPLER_FAILURE:
            # Reduces all operations
            status.tx_power_pct = 50.0
            status.coverage_reduction_pct = 40.0

        elif failure_type == FacilityFailureType.POWER_DEGRADED:
            status.tx_power_pct = 75.0
            status.coverage_reduction_pct = 25.0

        for callback in self._callbacks:
            callback(facility_id, status)

        return status

    def restore_equipment(
        self,
        facility_id: str,
        failure_type: FacilityFailureType,
    ) -> FacilityStatus:
        """Restore failed equipment.

        Args:
            facility_id: Facility identifier
            failure_type: Type of failure to restore

        Returns:
            Updated FacilityStatus
        """
        status = self.get_or_create_facility(facility_id)

        if failure_type == FacilityFailureType.PRIMARY_TX_DOWN:
            status.primary_tx_operational = True
            status.tx_power_pct = 100.0
            status.coverage_reduction_pct = 0.0

        elif failure_type == FacilityFailureType.BACKUP_TX_DEGRADED:
            status.backup_tx_operational = True

        elif failure_type == FacilityFailureType.RECEIVER_DOWN:
            status.receiver_operational = True

        elif failure_type in (FacilityFailureType.MULTICOUPLER_FAILURE,
                              FacilityFailureType.POWER_DEGRADED):
            status.tx_power_pct = 100.0
            status.coverage_reduction_pct = 0.0

        if status.fully_operational:
            status.failure_time = None

        return status

    def get_effective_coverage(
        self,
        facility_id: str,
        base_range_nm: float = 60.0,
    ) -> float:
        """Get effective coverage range.

        Args:
            facility_id: Facility identifier
            base_range_nm: Nominal coverage range

        Returns:
            Effective range in NM
        """
        import math

        status = self.get_or_create_facility(facility_id)

        if status.failed:
            return 0.0

        # Range proportional to sqrt of power
        power_factor = math.sqrt(status.tx_power_pct / 100.0)

        return base_range_nm * power_factor

    def is_frequency_available(
        self,
        facility_id: str,
        frequency_mhz: float,
    ) -> bool:
        """Check if frequency is available.

        Args:
            facility_id: Facility identifier
            frequency_mhz: Frequency to check

        Returns:
            True if frequency is usable
        """
        status = self.get_or_create_facility(facility_id)
        return not status.failed

    def can_receive(self, facility_id: str) -> bool:
        """Check if facility can receive.

        Args:
            facility_id: Facility identifier

        Returns:
            True if receiver operational
        """
        status = self.get_or_create_facility(facility_id)
        return status.receiver_operational

    def can_transmit(self, facility_id: str) -> bool:
        """Check if facility can transmit.

        Args:
            facility_id: Facility identifier

        Returns:
            True if any transmitter operational
        """
        status = self.get_or_create_facility(facility_id)
        return status.primary_tx_operational or status.backup_tx_operational

    def register_callback(
        self,
        callback: Callable[[str, FacilityStatus], None],
    ) -> None:
        """Register callback for facility status changes.

        Args:
            callback: Function to call on status change
        """
        self._callbacks.append(callback)

    def get_degraded_facilities(self) -> list[str]:
        """Get facilities with degraded status.

        Returns:
            List of facility IDs
        """
        return [
            fid for fid, status in self._facilities.items()
            if status.degraded or status.failed
        ]

    def get_statistics(self) -> dict:
        """Get facility status statistics.

        Returns:
            Dictionary with stats
        """
        degraded = self.get_degraded_facilities()
        failed = [
            fid for fid, status in self._facilities.items()
            if status.failed
        ]

        return {
            "total_facilities": len(self._facilities),
            "degraded_facilities": len(degraded),
            "failed_facilities": len(failed),
            "facility_ids_degraded": degraded,
        }


def create_facility_status_tracker() -> FacilityStatusTracker:
    """Create a facility status tracker.

    Returns:
        Configured FacilityStatusTracker
    """
    return FacilityStatusTracker()


# =============================================================================
# HUMAN FACTORS
# =============================================================================


class HumanFactorType(Enum):
    """Type of human factor affecting communications."""

    DISTRACTION = "distraction"  # Momentary lapse
    WORKLOAD = "workload"  # Task saturation
    LANGUAGE_BARRIER = "language"  # ESL issues
    FATIGUE = "fatigue"  # Tiredness


@dataclass
class HumanFactorsState:
    """Human factors state for pilot/controller.

    Models attention, workload, and language factors
    that affect communication effectiveness.

    Attributes:
        callsign: Aircraft or position callsign
        attention_level_pct: Current attention level 0-100%
        workload_level_pct: Current workload 0-100%
        language_proficiency: ICAO language proficiency 1-6
        fatigue_level_pct: Fatigue level 0-100%
        last_response_time: Time of last response
    """

    callsign: str
    attention_level_pct: float = 100.0
    workload_level_pct: float = 0.0
    language_proficiency: int = 6  # ICAO Level 6 = Expert
    fatigue_level_pct: float = 0.0
    last_response_time: Optional[datetime] = None

    def missed_transmission_probability(self) -> float:
        """Calculate probability of missing a transmission.

        Returns:
            Probability 0-1
        """
        # Base probability from attention
        attention_factor = (100 - self.attention_level_pct) / 100.0

        # Workload increases missed probability
        workload_factor = (self.workload_level_pct / 100.0) * 0.3

        # Fatigue increases missed probability
        fatigue_factor = (self.fatigue_level_pct / 100.0) * 0.2

        return min(0.8, attention_factor + workload_factor + fatigue_factor)

    def readback_error_probability(self) -> float:
        """Calculate probability of readback error.

        Returns:
            Probability 0-1
        """
        # Language proficiency affects readback accuracy
        # Level 6=0%, Level 5=5%, Level 4=15%, etc.
        language_factor = max(0, (6 - self.language_proficiency) * 0.05)

        # Workload and fatigue increase errors
        workload_factor = (self.workload_level_pct / 100.0) * 0.1
        fatigue_factor = (self.fatigue_level_pct / 100.0) * 0.1

        return min(0.5, language_factor + workload_factor + fatigue_factor)

    @property
    def effective(self) -> bool:
        """Check if pilot/controller is effective."""
        return (
            self.attention_level_pct > 50 and
            self.workload_level_pct < 90 and
            self.fatigue_level_pct < 80
        )


class HumanFactorsTracker:
    """Tracks human factors affecting communications.

    Models pilot and controller attention, workload,
    and other human factors that impact comm quality.
    """

    # Fatigue accumulation rate per hour
    FATIGUE_RATE_PER_HOUR = 5.0

    def __init__(self):
        """Initialize human factors tracker."""
        self._states: dict[str, HumanFactorsState] = {}
        self._callbacks: list[Callable[[str, HumanFactorsState], None]] = []

    def get_or_create_state(self, callsign: str) -> HumanFactorsState:
        """Get or create human factors state.

        Args:
            callsign: Aircraft or position callsign

        Returns:
            HumanFactorsState
        """
        if callsign not in self._states:
            self._states[callsign] = HumanFactorsState(callsign=callsign)
        return self._states[callsign]

    def update_attention(
        self,
        callsign: str,
        attention_pct: float,
    ) -> HumanFactorsState:
        """Update attention level.

        Args:
            callsign: Aircraft callsign
            attention_pct: Attention level 0-100%

        Returns:
            Updated state
        """
        state = self.get_or_create_state(callsign)
        state.attention_level_pct = max(0, min(100, attention_pct))

        if state.attention_level_pct < 50:
            for callback in self._callbacks:
                callback(callsign, state)

        return state

    def update_workload(
        self,
        callsign: str,
        workload_pct: float,
    ) -> HumanFactorsState:
        """Update workload level.

        Args:
            callsign: Aircraft callsign
            workload_pct: Workload level 0-100%

        Returns:
            Updated state
        """
        state = self.get_or_create_state(callsign)
        state.workload_level_pct = max(0, min(100, workload_pct))

        if state.workload_level_pct > 80:
            for callback in self._callbacks:
                callback(callsign, state)

        return state

    def set_language_proficiency(
        self,
        callsign: str,
        icao_level: int,
    ) -> HumanFactorsState:
        """Set ICAO language proficiency level.

        Args:
            callsign: Aircraft callsign
            icao_level: ICAO level 1-6

        Returns:
            Updated state
        """
        state = self.get_or_create_state(callsign)
        state.language_proficiency = max(1, min(6, icao_level))
        return state

    def apply_fatigue(
        self,
        callsign: str,
        hours_on_duty: float,
    ) -> HumanFactorsState:
        """Apply fatigue based on duty time.

        Args:
            callsign: Aircraft callsign
            hours_on_duty: Hours on duty

        Returns:
            Updated state
        """
        state = self.get_or_create_state(callsign)

        # Fatigue accumulates non-linearly
        # First 8 hours: 5% per hour
        # After 8 hours: 8% per hour
        if hours_on_duty <= 8:
            state.fatigue_level_pct = hours_on_duty * self.FATIGUE_RATE_PER_HOUR
        else:
            state.fatigue_level_pct = (
                8 * self.FATIGUE_RATE_PER_HOUR +
                (hours_on_duty - 8) * self.FATIGUE_RATE_PER_HOUR * 1.6
            )

        state.fatigue_level_pct = min(100, state.fatigue_level_pct)

        if state.fatigue_level_pct > 60:
            for callback in self._callbacks:
                callback(callsign, state)

        return state

    def simulate_distraction(
        self,
        callsign: str,
        duration_sec: float,
    ) -> bool:
        """Simulate momentary distraction.

        Args:
            callsign: Aircraft callsign
            duration_sec: Distraction duration

        Returns:
            True if distraction applied
        """
        import random

        state = self.get_or_create_state(callsign)

        # Reduce attention temporarily
        attention_drop = min(50, duration_sec * 5)
        state.attention_level_pct = max(
            20,
            state.attention_level_pct - attention_drop
        )

        for callback in self._callbacks:
            callback(callsign, state)

        return True

    def record_response(self, callsign: str) -> None:
        """Record successful response.

        Args:
            callsign: Aircraft callsign
        """
        state = self.get_or_create_state(callsign)
        state.last_response_time = datetime.now()

        # Response indicates attention - boost slightly
        state.attention_level_pct = min(100, state.attention_level_pct + 5)

    def register_callback(
        self,
        callback: Callable[[str, HumanFactorsState], None],
    ) -> None:
        """Register callback for human factors issues.

        Args:
            callback: Function to call on issues
        """
        self._callbacks.append(callback)

    def get_impaired_operators(self) -> list[str]:
        """Get operators with impaired effectiveness.

        Returns:
            List of callsigns
        """
        return [
            cs for cs, state in self._states.items()
            if not state.effective
        ]

    def get_statistics(self) -> dict:
        """Get human factors statistics.

        Returns:
            Dictionary with stats
        """
        impaired = self.get_impaired_operators()
        return {
            "tracked_operators": len(self._states),
            "impaired_operators": len(impaired),
            "high_workload": len([
                s for s in self._states.values()
                if s.workload_level_pct > 70
            ]),
            "fatigued": len([
                s for s in self._states.values()
                if s.fatigue_level_pct > 50
            ]),
        }


def create_human_factors_tracker() -> HumanFactorsTracker:
    """Create a human factors tracker.

    Returns:
        Configured HumanFactorsTracker
    """
    return HumanFactorsTracker()


# =============================================================================
# PTT/MICROPHONE MALFUNCTIONS
# =============================================================================


class PTTMalfunctionType(Enum):
    """Type of PTT/microphone malfunction."""

    INTERMITTENT = "intermittent"  # Random keying failures
    DEAD_MIC = "dead_mic"  # No modulation
    VOX_FALSE_TRIGGER = "vox_trigger"  # Unintended transmissions


@dataclass
class PTTMalfunctionState:
    """PTT/microphone malfunction state.

    Attributes:
        callsign: Aircraft callsign
        malfunction_type: Type of malfunction
        failure_probability: Probability of failure per transmission
        active: Whether malfunction is active
    """

    callsign: str
    malfunction_type: Optional[PTTMalfunctionType] = None
    failure_probability: float = 0.0
    active: bool = False


class PTTMalfunctionTracker:
    """Tracks PTT and microphone malfunctions.

    Models intermittent keying failures and dead microphone
    conditions that prevent successful transmission.
    """

    def __init__(self):
        """Initialize PTT malfunction tracker."""
        self._states: dict[str, PTTMalfunctionState] = {}
        self._callbacks: list[Callable[[str, PTTMalfunctionType], None]] = []

    def get_or_create_state(self, callsign: str) -> PTTMalfunctionState:
        """Get or create PTT state.

        Args:
            callsign: Aircraft callsign

        Returns:
            PTTMalfunctionState
        """
        if callsign not in self._states:
            self._states[callsign] = PTTMalfunctionState(callsign=callsign)
        return self._states[callsign]

    def apply_malfunction(
        self,
        callsign: str,
        malfunction_type: PTTMalfunctionType,
        failure_probability: float = 0.3,
    ) -> PTTMalfunctionState:
        """Apply PTT malfunction.

        Args:
            callsign: Aircraft callsign
            malfunction_type: Type of malfunction
            failure_probability: Failure rate per transmission

        Returns:
            Updated state
        """
        state = self.get_or_create_state(callsign)
        state.malfunction_type = malfunction_type
        state.failure_probability = failure_probability
        state.active = True

        for callback in self._callbacks:
            callback(callsign, malfunction_type)

        return state

    def simulate_transmission(
        self,
        callsign: str,
    ) -> tuple[bool, Optional[PTTMalfunctionType]]:
        """Simulate transmission attempt.

        Args:
            callsign: Aircraft callsign

        Returns:
            Tuple of (success, failure_type if failed)
        """
        import random

        state = self.get_or_create_state(callsign)

        if not state.active or state.malfunction_type is None:
            return (True, None)

        # Dead mic always fails
        if state.malfunction_type == PTTMalfunctionType.DEAD_MIC:
            return (False, state.malfunction_type)

        # Intermittent fails probabilistically
        if state.malfunction_type == PTTMalfunctionType.INTERMITTENT:
            if random.random() < state.failure_probability:
                return (False, state.malfunction_type)

        # VOX false trigger - successful but unintended
        if state.malfunction_type == PTTMalfunctionType.VOX_FALSE_TRIGGER:
            # This represents accidental transmission, not failure
            pass

        return (True, None)

    def simulate_vox_trigger(
        self,
        callsign: str,
        ambient_noise_db: float,
        threshold_db: float = -40.0,
    ) -> bool:
        """Simulate VOX false trigger.

        Args:
            callsign: Aircraft callsign
            ambient_noise_db: Ambient noise level
            threshold_db: VOX trigger threshold

        Returns:
            True if false trigger occurred
        """
        import random

        state = self.get_or_create_state(callsign)

        if state.malfunction_type != PTTMalfunctionType.VOX_FALSE_TRIGGER:
            return False

        # Higher noise = higher false trigger probability
        if ambient_noise_db > threshold_db:
            margin = ambient_noise_db - threshold_db
            probability = min(0.5, margin / 20.0)
            return random.random() < probability

        return False

    def clear_malfunction(self, callsign: str) -> None:
        """Clear PTT malfunction.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._states:
            state = self._states[callsign]
            state.malfunction_type = None
            state.active = False
            state.failure_probability = 0.0

    def register_callback(
        self,
        callback: Callable[[str, PTTMalfunctionType], None],
    ) -> None:
        """Register callback for PTT malfunctions.

        Args:
            callback: Function to call on malfunction
        """
        self._callbacks.append(callback)

    def get_aircraft_with_issues(self) -> list[str]:
        """Get aircraft with PTT issues.

        Returns:
            List of callsigns
        """
        return [
            cs for cs, state in self._states.items()
            if state.active and state.malfunction_type is not None
        ]

    def get_statistics(self) -> dict:
        """Get PTT malfunction statistics.

        Returns:
            Dictionary with stats
        """
        with_issues = self.get_aircraft_with_issues()
        return {
            "tracked_aircraft": len(self._states),
            "aircraft_with_issues": len(with_issues),
            "dead_mics": len([
                s for s in self._states.values()
                if s.malfunction_type == PTTMalfunctionType.DEAD_MIC
            ]),
            "intermittent": len([
                s for s in self._states.values()
                if s.malfunction_type == PTTMalfunctionType.INTERMITTENT
            ]),
        }


def create_ptt_malfunction_tracker() -> PTTMalfunctionTracker:
    """Create a PTT malfunction tracker.

    Returns:
        Configured PTTMalfunctionTracker
    """
    return PTTMalfunctionTracker()


@dataclass
class StuckMicEvent:
    """Stuck microphone event.

    Attributes:
        frequency_mhz: Affected frequency
        start_time: When stuck mic detected
        end_time: When resolved
        duration_sec: Total duration
        source_callsign: Aircraft causing stuck mic (if known)
        blocking_transmissions: Count of blocked transmissions
        resolved: Whether issue is resolved
    """

    frequency_mhz: float
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_sec: float = 0.0
    source_callsign: str = ""
    blocking_transmissions: int = 0
    resolved: bool = False

    def update_duration(self) -> None:
        """Update duration to current time."""
        if not self.resolved:
            self.duration_sec = (datetime.now() - self.start_time).total_seconds()
        elif self.end_time:
            self.duration_sec = (self.end_time - self.start_time).total_seconds()

    def resolve(self) -> None:
        """Mark stuck mic as resolved."""
        self.end_time = datetime.now()
        self.resolved = True
        self.update_duration()


@dataclass
class NORDOEvent:
    """NORDO (no radio) event tracking.

    Attributes:
        callsign: Aircraft callsign
        detected_time: When NORDO was detected
        last_contact_time: Last successful communication
        last_frequency: Last known frequency
        current_procedure: Current NORDO procedure phase
        blind_calls_made: Number of blind calls
        alternate_freqs_tried: Frequencies attempted
        squawk_7600: Whether 7600 was squawked
        resolution_time: When communications restored
        resolved: Whether NORDO is resolved
    """

    callsign: str
    detected_time: datetime
    last_contact_time: Optional[datetime] = None
    last_frequency: float = 0.0
    current_procedure: NORDOProcedure = NORDOProcedure.DETECTION
    blind_calls_made: int = 0
    alternate_freqs_tried: list = field(default_factory=list)
    squawk_7600: bool = False
    resolution_time: Optional[datetime] = None
    resolved: bool = False

    @property
    def time_since_contact_sec(self) -> float:
        """Time since last contact in seconds."""
        if self.last_contact_time:
            return (datetime.now() - self.last_contact_time).total_seconds()
        return (datetime.now() - self.detected_time).total_seconds()

    @property
    def nordo_duration_sec(self) -> float:
        """Duration of NORDO condition in seconds."""
        end = self.resolution_time if self.resolved else datetime.now()
        return (end - self.detected_time).total_seconds()

    def advance_procedure(self) -> NORDOProcedure:
        """Advance to next NORDO procedure phase."""
        procedures = list(NORDOProcedure)
        current_idx = procedures.index(self.current_procedure)
        if current_idx < len(procedures) - 1:
            self.current_procedure = procedures[current_idx + 1]
        return self.current_procedure

    def resolve(self) -> None:
        """Mark NORDO as resolved."""
        self.resolution_time = datetime.now()
        self.resolved = True


@dataclass
class InterferenceEvent:
    """Radio frequency interference event.

    Attributes:
        frequency_mhz: Affected frequency
        start_time: When interference detected
        interference_type: Type of interference
        severity: Interference severity (0-1)
        intermittent: Whether interference is intermittent
        resolved: Whether interference cleared
    """

    frequency_mhz: float
    start_time: datetime
    interference_type: str = "unknown"  # "carrier", "noise", "adjacent_channel"
    severity: float = 0.5  # 0.0-1.0, 1.0 = complete block
    intermittent: bool = False
    resolved: bool = False
    end_time: Optional[datetime] = None

    @property
    def duration_sec(self) -> float:
        """Duration of interference."""
        end = self.end_time if self.resolved else datetime.now()
        return (end - self.start_time).total_seconds()


@dataclass
class EquipmentStatus:
    """Radio equipment status.

    Attributes:
        callsign: Aircraft or facility callsign
        receiver_operational: Receiver working
        transmitter_operational: Transmitter working
        backup_available: Backup radio available
        last_check_time: Last status check
    """

    callsign: str
    receiver_operational: bool = True
    transmitter_operational: bool = True
    backup_available: bool = True
    last_check_time: datetime = field(default_factory=datetime.now)

    @property
    def fully_operational(self) -> bool:
        """Check if communications fully operational."""
        return self.receiver_operational and self.transmitter_operational

    @property
    def comm_status(self) -> CommStatus:
        """Get overall communications status."""
        if self.fully_operational:
            return CommStatus.NORMAL
        elif self.receiver_operational or self.transmitter_operational:
            return CommStatus.DEGRADED
        else:
            return CommStatus.FAILED


class StuckMicDetector:
    """Detects stuck microphone conditions.

    Monitors transmission duration and frequency blocking
    to identify stuck PTT situations.
    """

    # Detection thresholds
    STUCK_MIC_THRESHOLD_SEC = 30.0  # Transmission > 30 sec is stuck
    WARNING_THRESHOLD_SEC = 15.0  # Warn at 15 sec
    FREQUENCY_TIMEOUT_SEC = 60.0  # No gap > 60 sec = blocked

    def __init__(self):
        """Initialize stuck mic detector."""
        self._active_transmissions: dict[float, tuple[str, datetime]] = {}  # freq -> (callsign, start)
        self._stuck_events: list[StuckMicEvent] = []
        self._frequency_last_clear: dict[float, datetime] = {}
        self._callbacks: list[Callable[[StuckMicEvent], None]] = []

    def start_transmission(
        self,
        frequency_mhz: float,
        callsign: str,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """Record transmission start.

        Args:
            frequency_mhz: Transmission frequency
            callsign: Transmitting callsign
            timestamp: Start time
        """
        if timestamp is None:
            timestamp = datetime.now()

        self._active_transmissions[frequency_mhz] = (callsign, timestamp)

    def end_transmission(
        self,
        frequency_mhz: float,
        timestamp: Optional[datetime] = None,
    ) -> Optional[float]:
        """Record transmission end.

        Args:
            frequency_mhz: Transmission frequency
            timestamp: End time

        Returns:
            Duration of transmission in seconds
        """
        if timestamp is None:
            timestamp = datetime.now()

        if frequency_mhz not in self._active_transmissions:
            return None

        callsign, start_time = self._active_transmissions.pop(frequency_mhz)
        duration = (timestamp - start_time).total_seconds()

        # Update frequency clear time
        self._frequency_last_clear[frequency_mhz] = timestamp

        # Check if this was a stuck mic that resolved
        for event in self._stuck_events:
            if (
                event.frequency_mhz == frequency_mhz
                and not event.resolved
                and event.source_callsign == callsign
            ):
                event.resolve()
                for callback in self._callbacks:
                    callback(event)

        return duration

    def check_stuck_mic(self, frequency_mhz: float) -> Optional[StuckMicEvent]:
        """Check for stuck mic on frequency.

        Args:
            frequency_mhz: Frequency to check

        Returns:
            StuckMicEvent if stuck mic detected
        """
        if frequency_mhz not in self._active_transmissions:
            return None

        callsign, start_time = self._active_transmissions[frequency_mhz]
        duration = (datetime.now() - start_time).total_seconds()

        if duration >= self.STUCK_MIC_THRESHOLD_SEC:
            # Check if we already have an event for this
            for event in self._stuck_events:
                if (
                    event.frequency_mhz == frequency_mhz
                    and not event.resolved
                    and event.source_callsign == callsign
                ):
                    event.update_duration()
                    return event

            # Create new stuck mic event
            event = StuckMicEvent(
                frequency_mhz=frequency_mhz,
                start_time=start_time,
                source_callsign=callsign,
            )
            event.update_duration()
            self._stuck_events.append(event)

            for callback in self._callbacks:
                callback(event)

            return event

        return None

    def is_frequency_blocked(self, frequency_mhz: float) -> bool:
        """Check if frequency is blocked.

        Args:
            frequency_mhz: Frequency to check

        Returns:
            True if frequency is blocked
        """
        if frequency_mhz in self._active_transmissions:
            _, start_time = self._active_transmissions[frequency_mhz]
            duration = (datetime.now() - start_time).total_seconds()
            return duration >= self.STUCK_MIC_THRESHOLD_SEC

        return False

    def get_transmission_duration(self, frequency_mhz: float) -> Optional[float]:
        """Get current transmission duration.

        Args:
            frequency_mhz: Frequency to check

        Returns:
            Duration in seconds if transmission active
        """
        if frequency_mhz not in self._active_transmissions:
            return None

        _, start_time = self._active_transmissions[frequency_mhz]
        return (datetime.now() - start_time).total_seconds()

    def register_callback(self, callback: Callable[[StuckMicEvent], None]) -> None:
        """Register callback for stuck mic events.

        Args:
            callback: Function to call on stuck mic detection
        """
        self._callbacks.append(callback)

    def get_active_stuck_mics(self) -> list[StuckMicEvent]:
        """Get all active stuck mic events.

        Returns:
            List of unresolved stuck mic events
        """
        return [e for e in self._stuck_events if not e.resolved]

    def get_event_history(self, limit: int = 50) -> list[StuckMicEvent]:
        """Get stuck mic event history.

        Args:
            limit: Maximum events to return

        Returns:
            Recent stuck mic events
        """
        return sorted(
            self._stuck_events,
            key=lambda e: e.start_time,
            reverse=True,
        )[:limit]


class NORDOHandler:
    """Handles NORDO (no radio) conditions.

    Tracks aircraft that have lost radio contact and
    manages NORDO recovery procedures per 14 CFR 91.185.
    """

    # Detection thresholds
    INITIAL_TIMEOUT_SEC = 120.0  # 2 min no response = potential NORDO
    CONFIRMED_TIMEOUT_SEC = 300.0  # 5 min = confirmed NORDO
    BLIND_CALL_INTERVAL_SEC = 30.0  # Interval between blind calls

    def __init__(self):
        """Initialize NORDO handler."""
        self._last_contact: dict[str, datetime] = {}  # callsign -> last contact
        self._nordo_events: dict[str, NORDOEvent] = {}  # callsign -> event
        self._expected_responses: dict[str, datetime] = {}  # callsign -> expected time
        self._callbacks: list[Callable[[NORDOEvent], None]] = []

    def record_contact(self, callsign: str, timestamp: Optional[datetime] = None) -> None:
        """Record successful radio contact.

        Args:
            callsign: Aircraft callsign
            timestamp: Contact time
        """
        if timestamp is None:
            timestamp = datetime.now()

        self._last_contact[callsign] = timestamp

        # Clear expected response
        if callsign in self._expected_responses:
            del self._expected_responses[callsign]

        # Resolve any NORDO event
        if callsign in self._nordo_events:
            event = self._nordo_events[callsign]
            if not event.resolved:
                event.resolve()
                for callback in self._callbacks:
                    callback(event)

    def expect_response(
        self,
        callsign: str,
        timeout_sec: float = 30.0,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """Mark that a response is expected.

        Args:
            callsign: Aircraft callsign
            timeout_sec: Time to wait for response
            timestamp: When transmission was made
        """
        if timestamp is None:
            timestamp = datetime.now()

        self._expected_responses[callsign] = timestamp + timedelta(seconds=timeout_sec)

    def check_nordo(
        self,
        callsign: str,
        frequency_mhz: float = 0.0,
    ) -> Optional[NORDOEvent]:
        """Check if aircraft is NORDO.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Current frequency

        Returns:
            NORDOEvent if NORDO condition detected
        """
        now = datetime.now()

        # Check if we're waiting for a response
        if callsign in self._expected_responses:
            expected = self._expected_responses[callsign]
            if now > expected:
                # Response overdue
                if callsign not in self._nordo_events or self._nordo_events[callsign].resolved:
                    # Create new NORDO event
                    event = NORDOEvent(
                        callsign=callsign,
                        detected_time=now,
                        last_contact_time=self._last_contact.get(callsign),
                        last_frequency=frequency_mhz,
                    )
                    self._nordo_events[callsign] = event

                    for callback in self._callbacks:
                        callback(event)

                    return event

        # Check last contact timeout
        if callsign in self._last_contact:
            elapsed = (now - self._last_contact[callsign]).total_seconds()

            if elapsed > self.CONFIRMED_TIMEOUT_SEC:
                if callsign not in self._nordo_events or self._nordo_events[callsign].resolved:
                    event = NORDOEvent(
                        callsign=callsign,
                        detected_time=now,
                        last_contact_time=self._last_contact[callsign],
                        last_frequency=frequency_mhz,
                        current_procedure=NORDOProcedure.BLIND_CALLS,
                    )
                    self._nordo_events[callsign] = event

                    for callback in self._callbacks:
                        callback(event)

                    return event

        # Return existing active NORDO event
        if callsign in self._nordo_events and not self._nordo_events[callsign].resolved:
            return self._nordo_events[callsign]

        return None

    def record_blind_call(self, callsign: str) -> None:
        """Record that a blind call was made.

        Args:
            callsign: Target aircraft callsign
        """
        if callsign in self._nordo_events:
            event = self._nordo_events[callsign]
            event.blind_calls_made += 1

    def record_alternate_freq_try(self, callsign: str, frequency_mhz: float) -> None:
        """Record that an alternate frequency was tried.

        Args:
            callsign: Target aircraft callsign
            frequency_mhz: Frequency tried
        """
        if callsign in self._nordo_events:
            event = self._nordo_events[callsign]
            if frequency_mhz not in event.alternate_freqs_tried:
                event.alternate_freqs_tried.append(frequency_mhz)

    def record_squawk_7600(self, callsign: str) -> None:
        """Record that aircraft squawked 7600.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._nordo_events:
            event = self._nordo_events[callsign]
            event.squawk_7600 = True
            event.current_procedure = NORDOProcedure.SQUAWK_7600

    def advance_procedure(self, callsign: str) -> Optional[NORDOProcedure]:
        """Advance NORDO procedure for aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            New procedure phase
        """
        if callsign in self._nordo_events:
            return self._nordo_events[callsign].advance_procedure()
        return None

    def register_callback(self, callback: Callable[[NORDOEvent], None]) -> None:
        """Register callback for NORDO events.

        Args:
            callback: Function to call on NORDO detection
        """
        self._callbacks.append(callback)

    def get_active_nordo(self) -> list[NORDOEvent]:
        """Get all active NORDO events.

        Returns:
            List of unresolved NORDO events
        """
        return [e for e in self._nordo_events.values() if not e.resolved]

    def get_nordo_event(self, callsign: str) -> Optional[NORDOEvent]:
        """Get NORDO event for callsign.

        Args:
            callsign: Aircraft callsign

        Returns:
            NORDOEvent if exists
        """
        return self._nordo_events.get(callsign)

    def remove_aircraft(self, callsign: str) -> None:
        """Remove aircraft from tracking.

        Args:
            callsign: Aircraft callsign
        """
        self._last_contact.pop(callsign, None)
        self._expected_responses.pop(callsign, None)
        # Keep NORDO event history


class CommFailureManager:
    """Manages all types of communication failures.

    Integrates stuck mic detection, NORDO handling, heterodyne interference,
    general interference tracking, equipment status, and comprehensive
    failure mode modeling including:
    - Signal degradation (antenna, TX power, RX sensitivity)
    - Frequency selection errors
    - Squelch/audio malfunctions
    - Weather effects (P-static, icing, lightning)
    - ATC facility equipment failures
    - Human factors (attention, workload, fatigue)
    - PTT/microphone malfunctions

    References:
        - FAA 7110.65 Chapter 10 - Emergency Procedures
        - 14 CFR 91.185 - IFR Two-way Radio Failure
        - ICAO Doc 4444 Section 10.2 - Communication Failure
        - ICAO Annex 10 Vol III - Radio frequency specifications
    """

    def __init__(self):
        """Initialize comm failure manager with all failure mode trackers."""
        # Original components
        self._stuck_mic_detector = StuckMicDetector()
        self._nordo_handler = NORDOHandler()
        self._heterodyne_detector = HeterodyneDetector()
        self._interference_events: list[InterferenceEvent] = []
        self._equipment_status: dict[str, EquipmentStatus] = {}
        self._failure_callbacks: list[Callable[[CommFailureType, dict], None]] = []

        # New Tier 1 failure mode trackers
        self._signal_degradation = SignalDegradationTracker()
        self._frequency_errors = FrequencyErrorDetector()
        self._audio_quality = AudioQualityTracker()
        self._facility_status = FacilityStatusTracker()

        # New Tier 2 failure mode trackers
        self._weather_effects = WeatherEffectsCalculator()
        self._human_factors = HumanFactorsTracker()
        self._ptt_malfunctions = PTTMalfunctionTracker()

        # Register heterodyne callback
        self._heterodyne_detector.register_callback(self._on_heterodyne)

    def _on_heterodyne(self, event: HeterodyneEvent) -> None:
        """Handle heterodyne detection event.

        Args:
            event: Detected heterodyne event
        """
        self._notify_failure(CommFailureType.HETERODYNE, {
            "frequency1": event.frequency1_mhz,
            "frequency2": event.frequency2_mhz,
            "callsign1": event.callsign1,
            "callsign2": event.callsign2,
            "beat_frequency_hz": event.beat_frequency_hz,
            "category": event.category.value,
            "intelligibility1": event.intelligibility1,
            "intelligibility2": event.intelligibility2,
        })

    @property
    def stuck_mic_detector(self) -> StuckMicDetector:
        """Get stuck mic detector."""
        return self._stuck_mic_detector

    @property
    def nordo_handler(self) -> NORDOHandler:
        """Get NORDO handler."""
        return self._nordo_handler

    @property
    def heterodyne_detector(self) -> HeterodyneDetector:
        """Get heterodyne detector."""
        return self._heterodyne_detector

    @property
    def signal_degradation(self) -> SignalDegradationTracker:
        """Get signal degradation tracker."""
        return self._signal_degradation

    @property
    def frequency_errors(self) -> FrequencyErrorDetector:
        """Get frequency error detector."""
        return self._frequency_errors

    @property
    def audio_quality(self) -> AudioQualityTracker:
        """Get audio quality tracker."""
        return self._audio_quality

    @property
    def facility_status(self) -> FacilityStatusTracker:
        """Get facility status tracker."""
        return self._facility_status

    @property
    def weather_effects(self) -> WeatherEffectsCalculator:
        """Get weather effects calculator."""
        return self._weather_effects

    @property
    def human_factors(self) -> HumanFactorsTracker:
        """Get human factors tracker."""
        return self._human_factors

    @property
    def ptt_malfunctions(self) -> PTTMalfunctionTracker:
        """Get PTT malfunction tracker."""
        return self._ptt_malfunctions

    def report_interference(
        self,
        frequency_mhz: float,
        interference_type: str = "unknown",
        severity: float = 0.5,
        intermittent: bool = False,
    ) -> InterferenceEvent:
        """Report radio interference.

        Args:
            frequency_mhz: Affected frequency
            interference_type: Type of interference
            severity: Severity 0-1
            intermittent: Whether intermittent

        Returns:
            Created interference event
        """
        event = InterferenceEvent(
            frequency_mhz=frequency_mhz,
            start_time=datetime.now(),
            interference_type=interference_type,
            severity=severity,
            intermittent=intermittent,
        )
        self._interference_events.append(event)

        self._notify_failure(CommFailureType.INTERFERENCE, {
            "frequency": frequency_mhz,
            "type": interference_type,
            "severity": severity,
        })

        return event

    def resolve_interference(self, frequency_mhz: float) -> bool:
        """Resolve interference on frequency.

        Args:
            frequency_mhz: Frequency to clear

        Returns:
            True if interference was active
        """
        resolved = False
        for event in self._interference_events:
            if event.frequency_mhz == frequency_mhz and not event.resolved:
                event.resolved = True
                event.end_time = datetime.now()
                resolved = True

        return resolved

    def get_active_interference(self) -> list[InterferenceEvent]:
        """Get active interference events.

        Returns:
            List of unresolved interference events
        """
        return [e for e in self._interference_events if not e.resolved]

    def update_equipment_status(
        self,
        callsign: str,
        receiver_ok: bool = True,
        transmitter_ok: bool = True,
        backup_available: bool = True,
    ) -> EquipmentStatus:
        """Update equipment status for callsign.

        Args:
            callsign: Aircraft or facility callsign
            receiver_ok: Receiver operational
            transmitter_ok: Transmitter operational
            backup_available: Backup radio available

        Returns:
            Updated equipment status
        """
        status = EquipmentStatus(
            callsign=callsign,
            receiver_operational=receiver_ok,
            transmitter_operational=transmitter_ok,
            backup_available=backup_available,
            last_check_time=datetime.now(),
        )
        self._equipment_status[callsign] = status

        # Notify if degraded or failed
        if not status.fully_operational:
            failure_type = (
                CommFailureType.TRANSMITTER_FAILURE
                if not transmitter_ok and receiver_ok
                else CommFailureType.RECEIVER_FAILURE
                if not receiver_ok and transmitter_ok
                else CommFailureType.NORDO
            )
            self._notify_failure(failure_type, {
                "callsign": callsign,
                "status": status.comm_status.value,
            })

        return status

    def get_equipment_status(self, callsign: str) -> Optional[EquipmentStatus]:
        """Get equipment status for callsign.

        Args:
            callsign: Aircraft or facility callsign

        Returns:
            EquipmentStatus if tracked
        """
        return self._equipment_status.get(callsign)

    def get_degraded_aircraft(self) -> list[str]:
        """Get aircraft with degraded communications.

        Checks all failure mode trackers for aircraft experiencing
        any type of communication degradation.

        Returns:
            List of callsigns with comm issues
        """
        degraded = set()

        # Equipment failures
        for callsign, status in self._equipment_status.items():
            if status.comm_status != CommStatus.NORMAL:
                degraded.add(callsign)

        # NORDO aircraft
        for event in self._nordo_handler.get_active_nordo():
            degraded.add(event.callsign)

        # Signal degradation (quality < 70%)
        for callsign in self._signal_degradation.get_all_tracked():
            quality = self._signal_degradation.get_signal_quality(callsign)
            if quality and quality.composite_quality_pct < 70.0:
                degraded.add(callsign)

        # Frequency errors
        for event in self._frequency_errors.get_active_errors():
            degraded.add(event.callsign)

        # Audio malfunctions
        for callsign in self._audio_quality.get_all_tracked():
            state = self._audio_quality.get_audio_state(callsign)
            if state and state.has_malfunction:
                degraded.add(callsign)

        # Weather effects (significant P-static or icing)
        for callsign in self._weather_effects.get_all_tracked():
            state = self._weather_effects.get_weather_state(callsign)
            if state and (state.p_static_db > 10.0 or state.antenna_ice_pct > 20.0):
                degraded.add(callsign)

        # PTT malfunctions
        for callsign in self._ptt_malfunctions.get_all_tracked():
            state = self._ptt_malfunctions.get_ptt_state(callsign)
            if state and state.has_malfunction:
                degraded.add(callsign)

        # Human factors (high missed transmission probability)
        for callsign in self._human_factors.get_all_tracked():
            state = self._human_factors.get_human_factors_state(callsign)
            if state and state.missed_transmission_probability() > 0.2:
                degraded.add(callsign)

        return list(degraded)

    def register_failure_callback(
        self,
        callback: Callable[[CommFailureType, dict], None],
    ) -> None:
        """Register callback for any comm failure.

        Args:
            callback: Function to call on failure detection
        """
        self._failure_callbacks.append(callback)

    def _notify_failure(self, failure_type: CommFailureType, data: dict) -> None:
        """Notify callbacks of failure.

        Args:
            failure_type: Type of failure
            data: Failure details
        """
        for callback in self._failure_callbacks:
            callback(failure_type, data)

    def get_frequency_status(self, frequency_mhz: float) -> dict:
        """Get status of a frequency.

        Args:
            frequency_mhz: Frequency to check

        Returns:
            Dict with frequency status info
        """
        is_blocked = self._stuck_mic_detector.is_frequency_blocked(frequency_mhz)
        duration = self._stuck_mic_detector.get_transmission_duration(frequency_mhz)

        # Check interference
        interference = None
        for event in self._interference_events:
            if event.frequency_mhz == frequency_mhz and not event.resolved:
                interference = event
                break

        return {
            "frequency_mhz": frequency_mhz,
            "blocked": is_blocked,
            "transmission_duration_sec": duration,
            "stuck_mic": is_blocked,
            "interference": interference is not None,
            "interference_severity": interference.severity if interference else 0.0,
            "usable": not is_blocked and (not interference or interference.severity < 0.8),
        }

    def calculate_effective_comm_quality(
        self,
        callsign: str,
        frequency_mhz: float,
        facility_id: str,
    ) -> float:
        """Calculate overall communication quality for an aircraft.

        Combines all degradation factors to produce a single 0-100%
        quality score representing the probability of successful
        bidirectional communication.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Current frequency in MHz
            facility_id: ATC facility identifier

        Returns:
            Effective communication quality 0-100%
        """
        quality = 100.0

        # Signal degradation
        signal = self._signal_degradation.get_signal_quality(callsign)
        if signal:
            quality *= signal.composite_quality_pct / 100.0

        # Frequency error (binary - either on freq or not)
        if self._frequency_errors.has_active_error(callsign):
            quality *= 0.0  # Complete failure if on wrong frequency

        # Audio quality
        audio = self._audio_quality.get_audio_state(callsign)
        if audio:
            # Squelch issues reduce quality
            if audio.squelch_malfunction:
                quality *= 0.5
            # Volume issues
            quality *= audio.volume_level_pct / 100.0
            # Clipping reduces intelligibility
            if audio.audio_clipping:
                quality *= 0.7

        # Weather effects
        weather = self._weather_effects.get_weather_state(callsign)
        if weather:
            # P-static reduces SNR
            if weather.p_static_db > 0:
                # -3 dB per 10 dB of P-static
                snr_penalty = weather.p_static_db / 30.0
                quality *= max(0.1, 1.0 - snr_penalty)
            # Antenna icing reduces efficiency
            quality *= (100.0 - weather.antenna_ice_pct) / 100.0
            # Lightning damage causes intermittent failures
            if weather.lightning_damage:
                quality *= 0.3

        # Facility status
        facility = self._facility_status.get_facility_status(facility_id)
        if facility:
            # Facility coverage reduction
            coverage = self._facility_status.get_effective_coverage(
                facility_id, frequency_mhz
            )
            quality *= coverage / 100.0

        # PTT malfunctions
        ptt = self._ptt_malfunctions.get_ptt_state(callsign)
        if ptt and ptt.has_malfunction:
            if ptt.malfunction_type == PTTMalfunctionType.DEAD_MIC:
                quality *= 0.0  # Cannot transmit
            elif ptt.malfunction_type == PTTMalfunctionType.INTERMITTENT:
                quality *= (100.0 - ptt.failure_probability_pct) / 100.0
            # VOX false trigger doesn't reduce quality significantly

        # Human factors (probability of missing transmission)
        human = self._human_factors.get_human_factors_state(callsign)
        if human:
            miss_prob = human.missed_transmission_probability()
            quality *= (1.0 - miss_prob) * 100.0 / 100.0

        return max(0.0, min(100.0, quality))

    def get_statistics(self) -> dict:
        """Get communication failure statistics.

        Returns comprehensive statistics for all failure mode trackers.

        Returns:
            Dictionary with failure stats
        """
        active_stuck = self._stuck_mic_detector.get_active_stuck_mics()
        active_nordo = self._nordo_handler.get_active_nordo()
        active_interference = self.get_active_interference()
        active_heterodyne = self._heterodyne_detector.get_active_heterodynes()
        heterodyne_stats = self._heterodyne_detector.get_statistics()

        # Count active issues from new trackers
        signal_degraded = len([
            cs for cs in self._signal_degradation.get_all_tracked()
            if (q := self._signal_degradation.get_signal_quality(cs))
            and q.composite_quality_pct < 70.0
        ])
        freq_errors = len(self._frequency_errors.get_active_errors())
        audio_issues = len([
            cs for cs in self._audio_quality.get_all_tracked()
            if (s := self._audio_quality.get_audio_state(cs))
            and s.has_malfunction
        ])
        weather_affected = len([
            cs for cs in self._weather_effects.get_all_tracked()
            if (w := self._weather_effects.get_weather_state(cs))
            and (w.p_static_db > 10.0 or w.antenna_ice_pct > 20.0)
        ])
        ptt_issues = len([
            cs for cs in self._ptt_malfunctions.get_all_tracked()
            if (p := self._ptt_malfunctions.get_ptt_state(cs))
            and p.has_malfunction
        ])
        human_factor_issues = len([
            cs for cs in self._human_factors.get_all_tracked()
            if (h := self._human_factors.get_human_factors_state(cs))
            and h.missed_transmission_probability() > 0.2
        ])
        facility_issues = len(self._facility_status.get_failed_facilities())

        return {
            # Original stats
            "active_stuck_mics": len(active_stuck),
            "active_nordo": len(active_nordo),
            "active_interference": len(active_interference),
            "active_heterodyne": len(active_heterodyne),
            "degraded_aircraft": len(self.get_degraded_aircraft()),
            "total_stuck_mic_events": len(self._stuck_mic_detector._stuck_events),
            "total_nordo_events": len(self._nordo_handler._nordo_events),
            "total_heterodyne_events": heterodyne_stats["total_events"],
            "heterodyne_by_category": heterodyne_stats["events_by_category"],
            # New failure mode stats
            "signal_degraded_aircraft": signal_degraded,
            "frequency_errors": freq_errors,
            "audio_malfunctions": audio_issues,
            "weather_affected_aircraft": weather_affected,
            "ptt_malfunctions": ptt_issues,
            "human_factor_issues": human_factor_issues,
            "facility_failures": facility_issues,
            # Tracker totals
            "tracked_aircraft": {
                "signal_quality": len(self._signal_degradation.get_all_tracked()),
                "audio_quality": len(self._audio_quality.get_all_tracked()),
                "weather_effects": len(self._weather_effects.get_all_tracked()),
                "ptt_state": len(self._ptt_malfunctions.get_all_tracked()),
                "human_factors": len(self._human_factors.get_all_tracked()),
            },
        }


# Factory functions

def create_stuck_mic_detector() -> StuckMicDetector:
    """Create a stuck mic detector.

    Returns:
        Configured StuckMicDetector
    """
    return StuckMicDetector()


def create_nordo_handler() -> NORDOHandler:
    """Create a NORDO handler.

    Returns:
        Configured NORDOHandler
    """
    return NORDOHandler()


def create_comm_failure_manager() -> CommFailureManager:
    """Create a communication failure manager.

    Returns:
        Configured CommFailureManager
    """
    return CommFailureManager()


def create_signal_degradation_tracker() -> SignalDegradationTracker:
    """Create a signal degradation tracker.

    Returns:
        Configured SignalDegradationTracker
    """
    return SignalDegradationTracker()


def create_frequency_error_detector() -> FrequencyErrorDetector:
    """Create a frequency error detector.

    Returns:
        Configured FrequencyErrorDetector
    """
    return FrequencyErrorDetector()


def create_audio_quality_tracker() -> AudioQualityTracker:
    """Create an audio quality tracker.

    Returns:
        Configured AudioQualityTracker
    """
    return AudioQualityTracker()


def create_weather_effects_calculator() -> WeatherEffectsCalculator:
    """Create a weather effects calculator.

    Returns:
        Configured WeatherEffectsCalculator
    """
    return WeatherEffectsCalculator()


def create_facility_status_tracker() -> FacilityStatusTracker:
    """Create a facility status tracker.

    Returns:
        Configured FacilityStatusTracker
    """
    return FacilityStatusTracker()


def create_human_factors_tracker() -> HumanFactorsTracker:
    """Create a human factors tracker.

    Returns:
        Configured HumanFactorsTracker
    """
    return HumanFactorsTracker()


def create_ptt_malfunction_tracker() -> PTTMalfunctionTracker:
    """Create a PTT malfunction tracker.

    Returns:
        Configured PTTMalfunctionTracker
    """
    return PTTMalfunctionTracker()


# NORDO phraseology helpers

def generate_blind_call(callsign: str, instruction: str) -> str:
    """Generate blind call phraseology.

    Args:
        callsign: Target aircraft callsign
        instruction: Instruction to transmit

    Returns:
        Blind call phraseology
    """
    return f"{callsign}, {callsign}, if you read, {instruction}"


def generate_guard_broadcast(callsign: str, frequency_mhz: float) -> str:
    """Generate guard frequency broadcast.

    Args:
        callsign: Target aircraft callsign
        frequency_mhz: Frequency to contact

    Returns:
        Guard broadcast phraseology
    """
    freq_str = f"{frequency_mhz:.3f}"
    return f"{callsign}, {callsign}, if you read, contact on {freq_str}"


def generate_ident_request(callsign: str) -> str:
    """Generate transponder ident request.

    Args:
        callsign: Target aircraft callsign

    Returns:
        Ident request phraseology
    """
    return f"{callsign}, if you read, squawk ident"


def generate_squawk_7600_instruction(callsign: str) -> str:
    """Generate squawk 7600 instruction.

    Args:
        callsign: Target aircraft callsign

    Returns:
        Squawk instruction phraseology
    """
    return f"{callsign}, if you read, squawk seven six zero zero"


# Light gun signals (for NORDO aircraft)

LIGHT_GUN_SIGNALS = {
    # Signals to aircraft in flight
    "air": {
        "steady_green": "Cleared to land",
        "flashing_green": "Return for landing",
        "steady_red": "Give way, continue circling",
        "flashing_red": "Airport unsafe, do not land",
        "flashing_white": "Not applicable",
        "alternating_red_green": "Exercise extreme caution",
    },
    # Signals to aircraft on ground
    "ground": {
        "steady_green": "Cleared for takeoff",
        "flashing_green": "Cleared to taxi",
        "steady_red": "Stop",
        "flashing_red": "Taxi clear of runway in use",
        "flashing_white": "Return to starting point",
        "alternating_red_green": "Exercise extreme caution",
    },
}


def get_light_gun_meaning(signal: str, location: str = "ground") -> str:
    """Get meaning of light gun signal.

    Args:
        signal: Signal type (steady_green, flashing_red, etc.)
        location: "air" or "ground"

    Returns:
        Signal meaning
    """
    signals = LIGHT_GUN_SIGNALS.get(location, LIGHT_GUN_SIGNALS["ground"])
    return signals.get(signal, "Unknown signal")
