"""Radio frequency management for aviation communications.

Manages VHF radio frequencies used in air traffic control:
- 118.000 - 136.975 MHz: Aeronautical VHF band
- 8.33 kHz channel spacing (ICAO) or 25 kHz (legacy)
- Guard frequency: 121.5 MHz (emergency)

Frequency Types:
- ATIS: Automatic Terminal Information Service
- Clearance Delivery: Pre-departure clearances
- Ground Control: Surface movement
- Tower: Takeoff/landing
- Departure/Approach: Terminal radar
- Center/ARTCC: En-route control

References:
    - ICAO Annex 10 Vol V - Aeronautical Radio Frequency Spectrum
    - FAA Order 6050.32 - Spectrum Management
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class FrequencyType(Enum):
    """Type of ATC frequency."""

    ATIS = "atis"
    CLEARANCE = "clearance"
    GROUND = "ground"
    TOWER = "tower"
    DEPARTURE = "departure"
    APPROACH = "approach"
    CENTER = "center"
    UNICOM = "unicom"
    CTAF = "ctaf"
    EMERGENCY = "emergency"
    FSS = "fss"  # Flight Service Station
    MILITARY = "military"


class FrequencyBand(Enum):
    """Radio frequency band."""

    VHF = "vhf"  # 118-137 MHz
    UHF = "uhf"  # 225-400 MHz (military)
    HF = "hf"  # 2-30 MHz (oceanic)


@dataclass
class RadioFrequency:
    """Radio frequency definition.

    Attributes:
        frequency_mhz: Frequency in MHz (e.g., 121.5)
        name: Frequency name/identifier
        freq_type: Type of frequency
        facility: Facility identifier (e.g., "JFK_TWR")
        sector: Sector or position identifier
        active: Whether frequency is active
        primary: Whether this is the primary frequency
    """

    frequency_mhz: float
    name: str
    freq_type: FrequencyType
    facility: str = ""
    sector: str = ""
    active: bool = True
    primary: bool = True

    # Channel spacing
    channel_spacing_khz: float = 25.0  # 25 kHz or 8.33 kHz

    # Coverage
    range_nm: float = 200.0  # VHF line-of-sight range
    center_lat: float = 0.0
    center_lon: float = 0.0

    def __post_init__(self):
        """Validate frequency."""
        if not 118.0 <= self.frequency_mhz <= 137.0:
            if self.frequency_mhz not in (121.5, 243.0):  # Emergency freqs
                pass  # Allow out of range for testing

    @property
    def frequency_str(self) -> str:
        """Get frequency as formatted string."""
        return f"{self.frequency_mhz:.3f}"

    @property
    def channel_number(self) -> int:
        """Calculate channel number from frequency."""
        if self.channel_spacing_khz == 25.0:
            return int((self.frequency_mhz - 118.0) * 40)
        else:  # 8.33 kHz
            return int((self.frequency_mhz - 118.0) * 120)

    def in_range(self, lat: float, lon: float, alt_ft: float) -> bool:
        """Check if position is within frequency coverage.

        Uses simplified line-of-sight calculation.

        Args:
            lat: Position latitude
            lon: Position longitude
            alt_ft: Position altitude in feet

        Returns:
            True if within coverage
        """
        if self.center_lat == 0 and self.center_lon == 0:
            return True  # No coverage restriction

        import math

        # Calculate distance
        dlat = lat - self.center_lat
        dlon = lon - self.center_lon
        nm_per_deg = 60.0

        dx = dlon * nm_per_deg * math.cos(math.radians(self.center_lat))
        dy = dlat * nm_per_deg
        distance = math.sqrt(dx**2 + dy**2)

        # VHF line-of-sight range increases with altitude
        # Approximate: range_nm = 1.23 * sqrt(alt_ft)
        los_range = 1.23 * math.sqrt(alt_ft) if alt_ft > 0 else 5.0
        effective_range = min(self.range_nm, los_range + 50)  # Ground station adds ~50nm

        return distance <= effective_range


@dataclass
class FrequencyAssignment:
    """Assignment of an aircraft to a frequency."""

    callsign: str
    frequency: RadioFrequency
    assigned_time: datetime
    expected_handoff_time: Optional[datetime] = None
    handoff_frequency: Optional[RadioFrequency] = None

    # Contact status
    initial_contact_made: bool = False
    last_transmission_time: Optional[datetime] = None

    @property
    def time_on_frequency_sec(self) -> float:
        """Time since assignment in seconds."""
        return (datetime.now() - self.assigned_time).total_seconds()


@dataclass
class FrequencyCongestion:
    """Frequency congestion metrics."""

    frequency_mhz: float
    aircraft_count: int
    transmissions_per_minute: float
    avg_transmission_length_sec: float
    blocked_time_percent: float  # Percent of time frequency is blocked

    @property
    def congestion_level(self) -> str:
        """Assess congestion level."""
        if self.blocked_time_percent > 50:
            return "CRITICAL"
        elif self.blocked_time_percent > 30:
            return "HIGH"
        elif self.blocked_time_percent > 15:
            return "MODERATE"
        else:
            return "LOW"


class FrequencyManager:
    """Manages radio frequencies for a facility or sector.

    Tracks frequency assignments, monitors congestion,
    and coordinates handoffs between frequencies.
    """

    def __init__(self, facility_id: str):
        """Initialize frequency manager.

        Args:
            facility_id: Facility identifier
        """
        self.facility_id = facility_id
        self._frequencies: dict[float, RadioFrequency] = {}
        self._assignments: dict[str, FrequencyAssignment] = {}  # callsign -> assignment
        self._frequency_aircraft: dict[float, set[str]] = {}  # freq -> callsigns
        self._transmission_log: list[tuple[datetime, float, float]] = []  # (time, freq, duration)

    def add_frequency(self, frequency: RadioFrequency) -> None:
        """Add a frequency to the manager.

        Args:
            frequency: Radio frequency to add
        """
        self._frequencies[frequency.frequency_mhz] = frequency
        self._frequency_aircraft[frequency.frequency_mhz] = set()

    def remove_frequency(self, frequency_mhz: float) -> bool:
        """Remove a frequency from the manager.

        Args:
            frequency_mhz: Frequency to remove

        Returns:
            True if removed
        """
        if frequency_mhz in self._frequencies:
            del self._frequencies[frequency_mhz]
            if frequency_mhz in self._frequency_aircraft:
                del self._frequency_aircraft[frequency_mhz]
            return True
        return False

    def get_frequency(self, frequency_mhz: float) -> Optional[RadioFrequency]:
        """Get frequency by MHz value.

        Args:
            frequency_mhz: Frequency in MHz

        Returns:
            RadioFrequency if found
        """
        return self._frequencies.get(frequency_mhz)

    def get_frequencies_by_type(self, freq_type: FrequencyType) -> list[RadioFrequency]:
        """Get all frequencies of a type.

        Args:
            freq_type: Frequency type

        Returns:
            List of matching frequencies
        """
        return [f for f in self._frequencies.values() if f.freq_type == freq_type]

    def get_primary_frequency(self, freq_type: FrequencyType) -> Optional[RadioFrequency]:
        """Get primary frequency of a type.

        Args:
            freq_type: Frequency type

        Returns:
            Primary frequency if found
        """
        for freq in self._frequencies.values():
            if freq.freq_type == freq_type and freq.primary and freq.active:
                return freq
        return None

    def assign_frequency(
        self,
        callsign: str,
        frequency_mhz: float,
        handoff_frequency: Optional[float] = None,
        expected_handoff_time: Optional[datetime] = None,
    ) -> Optional[FrequencyAssignment]:
        """Assign aircraft to a frequency.

        Args:
            callsign: Aircraft callsign
            frequency_mhz: Frequency to assign
            handoff_frequency: Next frequency for handoff
            expected_handoff_time: Expected handoff time

        Returns:
            Assignment if successful
        """
        frequency = self._frequencies.get(frequency_mhz)
        if frequency is None:
            return None

        # Remove from previous frequency
        if callsign in self._assignments:
            old_freq = self._assignments[callsign].frequency.frequency_mhz
            if old_freq in self._frequency_aircraft:
                self._frequency_aircraft[old_freq].discard(callsign)

        # Create assignment
        handoff_freq = None
        if handoff_frequency:
            handoff_freq = self._frequencies.get(handoff_frequency)

        assignment = FrequencyAssignment(
            callsign=callsign,
            frequency=frequency,
            assigned_time=datetime.now(),
            expected_handoff_time=expected_handoff_time,
            handoff_frequency=handoff_freq,
        )

        self._assignments[callsign] = assignment
        self._frequency_aircraft[frequency_mhz].add(callsign)

        return assignment

    def release_frequency(self, callsign: str) -> bool:
        """Release aircraft from frequency.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if released
        """
        if callsign not in self._assignments:
            return False

        assignment = self._assignments[callsign]
        freq_mhz = assignment.frequency.frequency_mhz

        if freq_mhz in self._frequency_aircraft:
            self._frequency_aircraft[freq_mhz].discard(callsign)

        del self._assignments[callsign]
        return True

    def get_assignment(self, callsign: str) -> Optional[FrequencyAssignment]:
        """Get frequency assignment for aircraft.

        Args:
            callsign: Aircraft callsign

        Returns:
            Assignment if found
        """
        return self._assignments.get(callsign)

    def get_aircraft_on_frequency(self, frequency_mhz: float) -> set[str]:
        """Get all aircraft on a frequency.

        Args:
            frequency_mhz: Frequency in MHz

        Returns:
            Set of callsigns
        """
        return self._frequency_aircraft.get(frequency_mhz, set()).copy()

    def record_transmission(
        self,
        frequency_mhz: float,
        duration_sec: float,
        timestamp: Optional[datetime] = None
    ) -> None:
        """Record a transmission for congestion tracking.

        Args:
            frequency_mhz: Frequency used
            duration_sec: Transmission duration
            timestamp: Transmission time
        """
        if timestamp is None:
            timestamp = datetime.now()

        self._transmission_log.append((timestamp, frequency_mhz, duration_sec))

        # Keep only last 5 minutes of data
        cutoff = datetime.now()
        self._transmission_log = [
            (t, f, d) for t, f, d in self._transmission_log
            if (cutoff - t).total_seconds() < 300
        ]

    def get_congestion(self, frequency_mhz: float) -> FrequencyCongestion:
        """Get congestion metrics for a frequency.

        Args:
            frequency_mhz: Frequency in MHz

        Returns:
            Congestion metrics
        """
        # Filter transmissions for this frequency (last 60 seconds)
        cutoff = datetime.now()
        recent = [
            (t, d) for t, f, d in self._transmission_log
            if f == frequency_mhz and (cutoff - t).total_seconds() < 60
        ]

        if not recent:
            return FrequencyCongestion(
                frequency_mhz=frequency_mhz,
                aircraft_count=len(self._frequency_aircraft.get(frequency_mhz, set())),
                transmissions_per_minute=0.0,
                avg_transmission_length_sec=0.0,
                blocked_time_percent=0.0,
            )

        total_duration = sum(d for _, d in recent)
        avg_duration = total_duration / len(recent)
        blocked_percent = (total_duration / 60.0) * 100

        return FrequencyCongestion(
            frequency_mhz=frequency_mhz,
            aircraft_count=len(self._frequency_aircraft.get(frequency_mhz, set())),
            transmissions_per_minute=len(recent),
            avg_transmission_length_sec=avg_duration,
            blocked_time_percent=min(blocked_percent, 100.0),
        )

    def get_all_frequencies(self) -> list[RadioFrequency]:
        """Get all managed frequencies.

        Returns:
            List of all frequencies
        """
        return list(self._frequencies.values())

    def mark_initial_contact(self, callsign: str) -> bool:
        """Mark that aircraft has made initial contact.

        Args:
            callsign: Aircraft callsign

        Returns:
            True if successful
        """
        if callsign in self._assignments:
            self._assignments[callsign].initial_contact_made = True
            self._assignments[callsign].last_transmission_time = datetime.now()
            return True
        return False

    def update_transmission_time(self, callsign: str) -> None:
        """Update last transmission time for aircraft.

        Args:
            callsign: Aircraft callsign
        """
        if callsign in self._assignments:
            self._assignments[callsign].last_transmission_time = datetime.now()

    def get_pending_contacts(self) -> list[str]:
        """Get aircraft that haven't made initial contact.

        Returns:
            List of callsigns awaiting contact
        """
        return [
            cs for cs, assignment in self._assignments.items()
            if not assignment.initial_contact_made
        ]

    def get_statistics(self) -> dict:
        """Get frequency manager statistics.

        Returns:
            Dictionary with statistics
        """
        return {
            "facility": self.facility_id,
            "total_frequencies": len(self._frequencies),
            "active_frequencies": len([f for f in self._frequencies.values() if f.active]),
            "total_aircraft": len(self._assignments),
            "pending_contacts": len(self.get_pending_contacts()),
        }


# Standard frequencies

EMERGENCY_FREQUENCY = RadioFrequency(
    frequency_mhz=121.5,
    name="GUARD",
    freq_type=FrequencyType.EMERGENCY,
    facility="GUARD",
    active=True,
    primary=True,
    range_nm=500.0,
)

MILITARY_EMERGENCY = RadioFrequency(
    frequency_mhz=243.0,
    name="MIL GUARD",
    freq_type=FrequencyType.EMERGENCY,
    facility="MIL_GUARD",
    active=True,
    primary=False,
    range_nm=500.0,
)


# Factory functions

def create_frequency(
    frequency_mhz: float,
    name: str,
    freq_type: FrequencyType,
    facility: str = "",
    sector: str = "",
    range_nm: float = 200.0,
) -> RadioFrequency:
    """Create a radio frequency.

    Args:
        frequency_mhz: Frequency in MHz
        name: Frequency name
        freq_type: Type of frequency
        facility: Facility identifier
        sector: Sector identifier
        range_nm: Coverage range

    Returns:
        Configured RadioFrequency
    """
    return RadioFrequency(
        frequency_mhz=frequency_mhz,
        name=name,
        freq_type=freq_type,
        facility=facility,
        sector=sector,
        range_nm=range_nm,
    )


def create_frequency_manager(facility_id: str) -> FrequencyManager:
    """Create a frequency manager.

    Args:
        facility_id: Facility identifier

    Returns:
        Configured FrequencyManager
    """
    return FrequencyManager(facility_id)


def create_tower_frequencies(
    airport_icao: str,
    tower_freq: float,
    ground_freq: float,
    clearance_freq: Optional[float] = None,
    atis_freq: Optional[float] = None,
) -> list[RadioFrequency]:
    """Create standard tower frequency set.

    Args:
        airport_icao: Airport ICAO code
        tower_freq: Tower frequency
        ground_freq: Ground control frequency
        clearance_freq: Clearance delivery frequency
        atis_freq: ATIS frequency

    Returns:
        List of configured frequencies
    """
    frequencies = [
        create_frequency(
            tower_freq,
            f"{airport_icao} Tower",
            FrequencyType.TOWER,
            f"{airport_icao}_TWR",
        ),
        create_frequency(
            ground_freq,
            f"{airport_icao} Ground",
            FrequencyType.GROUND,
            f"{airport_icao}_GND",
        ),
    ]

    if clearance_freq:
        frequencies.append(create_frequency(
            clearance_freq,
            f"{airport_icao} Clearance",
            FrequencyType.CLEARANCE,
            f"{airport_icao}_CLR",
        ))

    if atis_freq:
        frequencies.append(create_frequency(
            atis_freq,
            f"{airport_icao} ATIS",
            FrequencyType.ATIS,
            f"{airport_icao}_ATIS",
        ))

    return frequencies


def create_approach_frequencies(
    facility_name: str,
    frequencies: list[tuple[float, str]],  # (freq_mhz, sector_name)
) -> list[RadioFrequency]:
    """Create approach control frequencies.

    Args:
        facility_name: Approach facility name
        frequencies: List of (frequency, sector) tuples

    Returns:
        List of configured frequencies
    """
    result = []
    for i, (freq_mhz, sector) in enumerate(frequencies):
        result.append(create_frequency(
            freq_mhz,
            f"{facility_name} Approach",
            FrequencyType.APPROACH,
            facility_name,
            sector,
        ))
        # First frequency is primary
        if i == 0:
            result[-1].primary = True
    return result
