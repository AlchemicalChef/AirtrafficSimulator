"""
Aviation radio phraseology formatting.

Provides standard ATC and pilot phraseology following FAA and ICAO standards.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Optional

from atcsim.comms.transmission import (
    Transmission,
    TransmissionPriority,
    TransmissionType,
    create_transmission,
)


class PhoneticAlphabet(Enum):
    """ICAO phonetic alphabet."""

    A = "ALPHA"
    B = "BRAVO"
    C = "CHARLIE"
    D = "DELTA"
    E = "ECHO"
    F = "FOXTROT"
    G = "GOLF"
    H = "HOTEL"
    I = "INDIA"
    J = "JULIET"
    K = "KILO"
    L = "LIMA"
    M = "MIKE"
    N = "NOVEMBER"
    O = "OSCAR"
    P = "PAPA"
    Q = "QUEBEC"
    R = "ROMEO"
    S = "SIERRA"
    T = "TANGO"
    U = "UNIFORM"
    V = "VICTOR"
    W = "WHISKEY"
    X = "XRAY"
    Y = "YANKEE"
    Z = "ZULU"


# Phonetic numbers
PHONETIC_NUMBERS = {
    "0": "ZERO",
    "1": "ONE",
    "2": "TWO",
    "3": "THREE",
    "4": "FOUR",
    "5": "FIVE",
    "6": "SIX",
    "7": "SEVEN",
    "8": "EIGHT",
    "9": "NINER",
}


def spell_phonetic(text: str) -> str:
    """
    Spell text using phonetic alphabet.

    Args:
        text: Text to spell

    Returns:
        Phonetic spelling
    """
    result = []
    for char in text.upper():
        if char.isalpha():
            try:
                result.append(PhoneticAlphabet[char].value)
            except KeyError:
                result.append(char)
        elif char.isdigit():
            result.append(PHONETIC_NUMBERS.get(char, char))
        elif char == " ":
            continue
        else:
            result.append(char)
    return " ".join(result)


def format_altitude(altitude: int) -> str:
    """
    Format altitude for radio communication.

    Args:
        altitude: Altitude in feet

    Returns:
        Formatted altitude string
    """
    if altitude >= 18000:
        # Flight level
        fl = altitude // 100
        return f"flight level {fl}"
    elif altitude >= 10000:
        # Read as single digits: "ONE TWO THOUSAND"
        thousands = altitude // 1000
        hundreds = (altitude % 1000) // 100

        if hundreds == 0:
            return f"{_digit_words(thousands)} thousand"
        else:
            return f"{_digit_words(thousands)} thousand {_digit_words(hundreds)} hundred"
    else:
        # Read as grouped digits
        thousands = altitude // 1000
        hundreds = (altitude % 1000) // 100

        if thousands > 0 and hundreds > 0:
            return f"{_digit_words(thousands)} thousand {_digit_words(hundreds)} hundred"
        elif thousands > 0:
            return f"{_digit_words(thousands)} thousand"
        elif hundreds > 0:
            return f"{_digit_words(hundreds)} hundred"
        else:
            return str(altitude)


def format_heading(heading: int) -> str:
    """
    Format heading for radio communication.

    Args:
        heading: Heading in degrees

    Returns:
        Formatted heading string (e.g., "two seven zero")
    """
    # Normalize to 0-360
    heading = heading % 360
    if heading == 0:
        heading = 360

    # Format as three digits
    heading_str = f"{heading:03d}"
    return " ".join(PHONETIC_NUMBERS[d] for d in heading_str)


def format_frequency(frequency: str) -> str:
    """
    Format frequency for radio communication.

    Args:
        frequency: Frequency string (e.g., "120.800")

    Returns:
        Formatted frequency (e.g., "one two zero point eight")
    """
    parts = frequency.split(".")
    if len(parts) != 2:
        return frequency

    whole = parts[0]
    decimal = parts[1]

    # Format whole part
    whole_words = " ".join(PHONETIC_NUMBERS[d] for d in whole)

    # Format decimal part (drop trailing zeros)
    decimal = decimal.rstrip("0") or "0"
    decimal_words = " ".join(PHONETIC_NUMBERS[d] for d in decimal)

    return f"{whole_words} point {decimal_words}"


def format_squawk(code: str) -> str:
    """
    Format squawk code for radio communication.

    Args:
        code: 4-digit squawk code

    Returns:
        Formatted code (e.g., "squawk one two zero zero")
    """
    return "squawk " + " ".join(PHONETIC_NUMBERS[d] for d in code)


def format_runway(runway: str) -> str:
    """
    Format runway designator for radio communication.

    Args:
        runway: Runway designator (e.g., "13R", "04L")

    Returns:
        Formatted runway (e.g., "runway one three right")
    """
    result = ["runway"]

    for char in runway:
        if char.isdigit():
            result.append(PHONETIC_NUMBERS[char])
        elif char.upper() == "L":
            result.append("left")
        elif char.upper() == "R":
            result.append("right")
        elif char.upper() == "C":
            result.append("center")

    return " ".join(result)


def _digit_words(n: int) -> str:
    """Convert number to word form for digits."""
    words = {
        0: "zero", 1: "one", 2: "two", 3: "three", 4: "four",
        5: "five", 6: "six", 7: "seven", 8: "eight", 9: "niner",
        10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen",
        14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen",
        18: "eighteen", 19: "nineteen", 20: "twenty", 30: "thirty",
        40: "forty", 50: "fifty",
    }
    if n in words:
        return words[n]
    if n < 100:
        tens = (n // 10) * 10
        ones = n % 10
        return f"{words[tens]} {words[ones]}"
    return str(n)


@dataclass
class TransmissionBuilder:
    """
    Builder for creating properly formatted transmissions.

    Helps construct transmissions with correct phraseology.
    """

    sender: str = ""
    recipient: str = ""
    frequency: str = ""
    transmission_type: TransmissionType = TransmissionType.ACKNOWLEDGMENT
    priority: TransmissionPriority = TransmissionPriority.NORMAL

    _parts: list[str] = field(default_factory=list)
    _clearance_id: Optional[str] = None
    _in_response_to: Optional[str] = None

    def set_parties(
        self, sender: str, recipient: str, frequency: str
    ) -> "TransmissionBuilder":
        """Set sender, recipient, and frequency."""
        self.sender = sender
        self.recipient = recipient
        self.frequency = frequency
        return self

    def set_type(self, t: TransmissionType) -> "TransmissionBuilder":
        """Set transmission type."""
        self.transmission_type = t
        return self

    def set_priority(self, p: TransmissionPriority) -> "TransmissionBuilder":
        """Set priority."""
        self.priority = p
        return self

    def set_clearance(self, clearance_id: str) -> "TransmissionBuilder":
        """Associate with a clearance."""
        self._clearance_id = clearance_id
        return self

    def responding_to(self, transmission_id: str) -> "TransmissionBuilder":
        """Mark as response to another transmission."""
        self._in_response_to = transmission_id
        return self

    def add(self, text: str) -> "TransmissionBuilder":
        """Add text to the transmission."""
        self._parts.append(text)
        return self

    def address(self) -> "TransmissionBuilder":
        """Add recipient address (e.g., "American one two three")."""
        self._parts.append(self.recipient)
        return self

    def callsign(self) -> "TransmissionBuilder":
        """Add sender callsign."""
        self._parts.append(self.sender)
        return self

    def altitude(self, alt: int, action: str = "maintain") -> "TransmissionBuilder":
        """Add altitude instruction."""
        self._parts.append(f"{action} {format_altitude(alt)}")
        return self

    def heading(self, hdg: int, turn: Optional[str] = None) -> "TransmissionBuilder":
        """Add heading instruction."""
        if turn:
            self._parts.append(f"turn {turn} heading {format_heading(hdg)}")
        else:
            self._parts.append(f"fly heading {format_heading(hdg)}")
        return self

    def speed(self, kts: int, action: str = "maintain") -> "TransmissionBuilder":
        """Add speed instruction."""
        self._parts.append(f"{action} {kts} knots")
        return self

    def runway(self, rwy: str) -> "TransmissionBuilder":
        """Add runway reference."""
        self._parts.append(format_runway(rwy))
        return self

    def cleared_takeoff(self, runway: str) -> "TransmissionBuilder":
        """Add takeoff clearance."""
        self.transmission_type = TransmissionType.TAKEOFF
        self._parts.append(format_runway(runway))
        self._parts.append("cleared for takeoff")
        return self

    def cleared_land(self, runway: str) -> "TransmissionBuilder":
        """Add landing clearance."""
        self.transmission_type = TransmissionType.LANDING
        self._parts.append(format_runway(runway))
        self._parts.append("cleared to land")
        return self

    def contact(self, facility: str, frequency: str) -> "TransmissionBuilder":
        """Add frequency change instruction."""
        self.transmission_type = TransmissionType.FREQUENCY
        self._parts.append(f"contact {facility} {format_frequency(frequency)}")
        return self

    def squawk(self, code: str) -> "TransmissionBuilder":
        """Add squawk instruction."""
        self.transmission_type = TransmissionType.SQUAWK
        self._parts.append(format_squawk(code))
        return self

    def direct(self, fix: str) -> "TransmissionBuilder":
        """Add direct-to instruction."""
        self._parts.append(f"proceed direct {fix}")
        return self

    def hold(
        self,
        fix: str,
        direction: str = "right",
        inbound_course: Optional[int] = None,
    ) -> "TransmissionBuilder":
        """Add holding instruction."""
        parts = [f"hold {direction} at {fix}"]
        if inbound_course:
            parts.append(f"{format_heading(inbound_course)} inbound")
        else:
            parts.append("as published")
        self._parts.append(" ".join(parts))
        return self

    def roger(self) -> "TransmissionBuilder":
        """Add roger acknowledgment."""
        self._parts.append("roger")
        return self

    def wilco(self) -> "TransmissionBuilder":
        """Add wilco (will comply)."""
        self._parts.append("wilco")
        return self

    def unable(self, reason: Optional[str] = None) -> "TransmissionBuilder":
        """Add unable response."""
        self.transmission_type = TransmissionType.UNABLE
        if reason:
            self._parts.append(f"unable {reason}")
        else:
            self._parts.append("unable")
        return self

    def standby(self) -> "TransmissionBuilder":
        """Add standby."""
        self.transmission_type = TransmissionType.STANDBY
        self._parts.append("standby")
        return self

    def traffic(
        self,
        position: str,
        altitude: int,
        direction: str = "",
    ) -> "TransmissionBuilder":
        """Add traffic advisory."""
        self.transmission_type = TransmissionType.TRAFFIC_ADVISORY
        parts = [f"traffic {position}"]
        parts.append(format_altitude(altitude))
        if direction:
            parts.append(direction)
        self._parts.append(" ".join(parts))
        return self

    def build(self) -> Transmission:
        """Build the transmission."""
        content = " ".join(self._parts)

        return create_transmission(
            sender=self.sender,
            recipient=self.recipient,
            frequency=self.frequency,
            content=content,
            transmission_type=self.transmission_type,
            priority=self.priority,
            clearance_id=self._clearance_id,
            in_response_to=self._in_response_to,
        )

    def reset(self) -> "TransmissionBuilder":
        """Reset builder for reuse."""
        self._parts.clear()
        self._clearance_id = None
        self._in_response_to = None
        self.transmission_type = TransmissionType.ACKNOWLEDGMENT
        self.priority = TransmissionPriority.NORMAL
        return self


class Phraseology:
    """
    Standard aviation phraseology generator.

    Creates properly formatted ATC and pilot transmissions.
    """

    @staticmethod
    def clearance(
        controller: str,
        pilot: str,
        frequency: str,
        clearance_id: str,
        **kwargs: Any,
    ) -> Transmission:
        """Create a clearance transmission."""
        builder = TransmissionBuilder()
        builder.set_parties(controller, pilot, frequency)
        builder.set_type(TransmissionType.CLEARANCE)
        builder.set_clearance(clearance_id)

        builder.address()

        if "destination" in kwargs:
            builder.add(f"cleared to {kwargs['destination']}")
        if "route" in kwargs:
            builder.add(kwargs["route"])
        if "altitude" in kwargs:
            builder.altitude(kwargs["altitude"], "climb and maintain")
        if "squawk" in kwargs:
            builder.squawk(kwargs["squawk"])

        return builder.build()

    @staticmethod
    def altitude_assignment(
        controller: str,
        pilot: str,
        frequency: str,
        altitude: int,
        clearance_id: str,
        climb: bool = True,
    ) -> Transmission:
        """Create an altitude assignment."""
        builder = TransmissionBuilder()
        builder.set_parties(controller, pilot, frequency)
        builder.set_type(TransmissionType.ALTITUDE)
        builder.set_clearance(clearance_id)

        builder.address()
        action = "climb and maintain" if climb else "descend and maintain"
        builder.altitude(altitude, action)

        return builder.build()

    @staticmethod
    def heading_assignment(
        controller: str,
        pilot: str,
        frequency: str,
        heading: int,
        clearance_id: str,
        turn: Optional[str] = None,
    ) -> Transmission:
        """Create a heading assignment."""
        builder = TransmissionBuilder()
        builder.set_parties(controller, pilot, frequency)
        builder.set_type(TransmissionType.HEADING)
        builder.set_clearance(clearance_id)

        builder.address()
        builder.heading(heading, turn)

        return builder.build()

    @staticmethod
    def takeoff_clearance(
        controller: str,
        pilot: str,
        frequency: str,
        runway: str,
        clearance_id: str,
        heading: Optional[int] = None,
    ) -> Transmission:
        """Create a takeoff clearance."""
        builder = TransmissionBuilder()
        builder.set_parties(controller, pilot, frequency)
        builder.set_type(TransmissionType.TAKEOFF)
        builder.set_clearance(clearance_id)

        builder.address()
        builder.runway(runway)
        if heading:
            builder.heading(heading)
        builder.add("cleared for takeoff")

        return builder.build()

    @staticmethod
    def landing_clearance(
        controller: str,
        pilot: str,
        frequency: str,
        runway: str,
        clearance_id: str,
        wind: Optional[str] = None,
    ) -> Transmission:
        """Create a landing clearance."""
        builder = TransmissionBuilder()
        builder.set_parties(controller, pilot, frequency)
        builder.set_type(TransmissionType.LANDING)
        builder.set_clearance(clearance_id)

        builder.address()
        if wind:
            builder.add(f"wind {wind}")
        builder.cleared_land(runway)

        return builder.build()

    @staticmethod
    def frequency_change(
        controller: str,
        pilot: str,
        frequency: str,
        new_facility: str,
        new_frequency: str,
        clearance_id: str,
    ) -> Transmission:
        """Create a frequency change instruction."""
        builder = TransmissionBuilder()
        builder.set_parties(controller, pilot, frequency)
        builder.set_type(TransmissionType.FREQUENCY)
        builder.set_clearance(clearance_id)

        builder.address()
        builder.contact(new_facility, new_frequency)

        return builder.build()

    @staticmethod
    def pilot_readback(
        pilot: str,
        controller: str,
        frequency: str,
        original_transmission_id: str,
        **kwargs: Any,
    ) -> Transmission:
        """Create a pilot readback."""
        builder = TransmissionBuilder()
        builder.set_parties(pilot, controller, frequency)
        builder.set_type(TransmissionType.READBACK)
        builder.responding_to(original_transmission_id)

        # Readback the key elements
        if "altitude" in kwargs:
            builder.altitude(kwargs["altitude"])
        if "heading" in kwargs:
            builder.heading(kwargs["heading"])
        if "runway" in kwargs:
            builder.runway(kwargs["runway"])
            if kwargs.get("cleared_takeoff"):
                builder.add("cleared for takeoff")
            elif kwargs.get("cleared_land"):
                builder.add("cleared to land")
        if "squawk" in kwargs:
            builder.squawk(kwargs["squawk"])
        if "frequency" in kwargs:
            builder.add(format_frequency(kwargs["frequency"]))

        builder.callsign()

        return builder.build()

    @staticmethod
    def emergency(
        sender: str,
        frequency: str,
        nature: str,
        souls: int,
        fuel_hours: float,
    ) -> Transmission:
        """Create an emergency declaration."""
        builder = TransmissionBuilder()
        builder.sender = sender
        builder.recipient = "ALL"
        builder.frequency = frequency
        builder.set_type(TransmissionType.EMERGENCY_DECLARATION)
        builder.set_priority(TransmissionPriority.EMERGENCY)

        builder.add("MAYDAY MAYDAY MAYDAY")
        builder.callsign()
        builder.add(nature)
        builder.add(f"{souls} souls on board")
        builder.add(f"{fuel_hours:.1f} hours fuel remaining")

        return builder.build()

    @staticmethod
    def radio_check(sender: str, frequency: str) -> Transmission:
        """Create a radio check request."""
        builder = TransmissionBuilder()
        builder.sender = sender
        builder.recipient = "ALL"
        builder.frequency = frequency
        builder.set_type(TransmissionType.RADIO_CHECK)

        builder.add(f"{sender} radio check on {format_frequency(frequency)}")

        return builder.build()
