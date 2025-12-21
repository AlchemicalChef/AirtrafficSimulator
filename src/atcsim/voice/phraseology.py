"""Standard ATC phraseology for aviation communications.

Provides templates and generators for standard FAA/ICAO phraseology
used in air traffic control communications.

Phraseology Categories:
- Initial contact
- Clearances (IFR, taxi, takeoff, landing)
- Instructions (altitude, heading, speed)
- Position reports
- Traffic advisories
- Emergency communications

References:
    - FAA 7110.65 - Air Traffic Control
    - AIM Chapter 4 - Air Traffic Control
    - ICAO Doc 9432 - Manual of Radiotelephony
    - P/CG - Pilot/Controller Glossary
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PhraseologyType(Enum):
    """Categories of ATC phraseology."""

    INITIAL_CONTACT = "initial_contact"
    CLEARANCE = "clearance"
    TAXI = "taxi"
    TAKEOFF = "takeoff"
    LANDING = "landing"
    ALTITUDE = "altitude"
    HEADING = "heading"
    SPEED = "speed"
    FREQUENCY = "frequency"
    TRAFFIC = "traffic"
    HOLDING = "holding"
    APPROACH = "approach"
    EMERGENCY = "emergency"
    ACKNOWLEDGMENT = "acknowledgment"


# =============================================================================
# CALLSIGN FORMATTING
# =============================================================================

def format_callsign(callsign: str, use_phonetic: bool = False) -> str:
    """Format callsign for radio communication.

    Args:
        callsign: Aircraft callsign
        use_phonetic: Use phonetic alphabet for letters

    Returns:
        Formatted callsign
    """
    if use_phonetic:
        phonetic = {
            'A': 'ALPHA', 'B': 'BRAVO', 'C': 'CHARLIE', 'D': 'DELTA',
            'E': 'ECHO', 'F': 'FOXTROT', 'G': 'GOLF', 'H': 'HOTEL',
            'I': 'INDIA', 'J': 'JULIET', 'K': 'KILO', 'L': 'LIMA',
            'M': 'MIKE', 'N': 'NOVEMBER', 'O': 'OSCAR', 'P': 'PAPA',
            'Q': 'QUEBEC', 'R': 'ROMEO', 'S': 'SIERRA', 'T': 'TANGO',
            'U': 'UNIFORM', 'V': 'VICTOR', 'W': 'WHISKEY', 'X': 'XRAY',
            'Y': 'YANKEE', 'Z': 'ZULU',
        }
        result = []
        for char in callsign.upper():
            if char in phonetic:
                result.append(phonetic[char])
            else:
                result.append(char)
        return ' '.join(result)

    return callsign.upper()


def format_numbers(value: int, group_digits: bool = True) -> str:
    """Format numbers for radio communication.

    Args:
        value: Numeric value
        group_digits: Group digits individually

    Returns:
        Formatted number string
    """
    if group_digits:
        return ' '.join(list(str(value)))
    return str(value)


def format_altitude(altitude_ft: int) -> str:
    """Format altitude for radio communication.

    Args:
        altitude_ft: Altitude in feet

    Returns:
        Formatted altitude string
    """
    if altitude_ft >= 18000:
        # Flight level
        fl = altitude_ft // 100
        return f"FLIGHT LEVEL {fl}"
    elif altitude_ft >= 10000:
        thousands = altitude_ft // 1000
        hundreds = (altitude_ft % 1000) // 100
        if hundreds == 0:
            return f"{thousands} THOUSAND"
        return f"{thousands} THOUSAND {hundreds} HUNDRED"
    else:
        thousands = altitude_ft // 1000
        hundreds = (altitude_ft % 1000) // 100
        if thousands == 0:
            return f"{hundreds} HUNDRED"
        elif hundreds == 0:
            return f"{thousands} THOUSAND"
        return f"{thousands} THOUSAND {hundreds} HUNDRED"


def format_heading(heading_deg: int) -> str:
    """Format heading for radio communication.

    Args:
        heading_deg: Heading in degrees

    Returns:
        Formatted heading string
    """
    return f"HEADING {heading_deg:03d}"


def format_frequency(frequency_mhz: float) -> str:
    """Format frequency for radio communication.

    Args:
        frequency_mhz: Frequency in MHz

    Returns:
        Formatted frequency string
    """
    return f"{frequency_mhz:.3f}"


def format_runway(runway: str) -> str:
    """Format runway identifier.

    Args:
        runway: Runway identifier (e.g., "04L")

    Returns:
        Formatted runway string
    """
    runway = runway.upper()
    # Add "RUNWAY" prefix if not present
    if not runway.startswith("RUNWAY"):
        runway = f"RUNWAY {runway}"

    # Replace L/R/C with words
    runway = runway.replace("L", " LEFT")
    runway = runway.replace("R", " RIGHT")
    runway = runway.replace("C", " CENTER")

    return runway


# =============================================================================
# CLEARANCE PHRASEOLOGY
# =============================================================================

def clearance_ifr(
    callsign: str,
    destination: str,
    route: str,
    altitude: int,
    departure_frequency: float,
    squawk: str,
    sid: Optional[str] = None,
) -> str:
    """Generate IFR clearance (CRAFT format).

    C - Clearance limit
    R - Route
    A - Altitude
    F - Frequency
    T - Transponder

    Args:
        callsign: Aircraft callsign
        destination: Destination airport
        route: Cleared route
        altitude: Initial altitude
        departure_frequency: Departure frequency
        squawk: Transponder code
        sid: SID if applicable

    Returns:
        IFR clearance phraseology
    """
    parts = [f"{callsign}, CLEARED TO {destination}"]

    if sid:
        parts.append(f"{sid} DEPARTURE")

    parts.append(f"THEN AS FILED")

    if route and route != "AS FILED":
        parts.append(f"VIA {route}")

    parts.append(f"CLIMB AND MAINTAIN {format_altitude(altitude)}")
    parts.append(f"DEPARTURE FREQUENCY {format_frequency(departure_frequency)}")
    parts.append(f"SQUAWK {squawk}")

    return ", ".join(parts)


def clearance_taxi(
    callsign: str,
    runway: str,
    taxi_route: str,
    hold_short: Optional[str] = None,
) -> str:
    """Generate taxi clearance.

    Args:
        callsign: Aircraft callsign
        runway: Departure runway
        taxi_route: Taxi route
        hold_short: Runway to hold short of

    Returns:
        Taxi clearance phraseology
    """
    clearance = f"{callsign}, TAXI TO {format_runway(runway)} VIA {taxi_route}"

    if hold_short:
        clearance += f", HOLD SHORT OF {format_runway(hold_short)}"

    return clearance


def clearance_takeoff(
    callsign: str,
    runway: str,
    wind: Optional[tuple[int, int]] = None,
) -> str:
    """Generate takeoff clearance.

    Args:
        callsign: Aircraft callsign
        runway: Departure runway
        wind: Wind (direction, speed) if applicable

    Returns:
        Takeoff clearance phraseology
    """
    clearance = f"{callsign}, {format_runway(runway)}, CLEARED FOR TAKEOFF"

    if wind:
        direction, speed = wind
        clearance += f", WIND {direction:03d} AT {speed}"

    return clearance


def clearance_landing(
    callsign: str,
    runway: str,
    wind: Optional[tuple[int, int]] = None,
) -> str:
    """Generate landing clearance.

    Args:
        callsign: Aircraft callsign
        runway: Landing runway
        wind: Wind (direction, speed) if applicable

    Returns:
        Landing clearance phraseology
    """
    clearance = f"{callsign}, {format_runway(runway)}, CLEARED TO LAND"

    if wind:
        direction, speed = wind
        clearance += f", WIND {direction:03d} AT {speed}"

    return clearance


def clearance_option(callsign: str, runway: str) -> str:
    """Generate cleared for the option.

    Args:
        callsign: Aircraft callsign
        runway: Runway

    Returns:
        Option clearance phraseology
    """
    return f"{callsign}, {format_runway(runway)}, CLEARED FOR THE OPTION"


def clearance_approach(
    callsign: str,
    approach_type: str,
    runway: str,
) -> str:
    """Generate approach clearance.

    Args:
        callsign: Aircraft callsign
        approach_type: Type of approach (ILS, RNAV, etc.)
        runway: Approach runway

    Returns:
        Approach clearance phraseology
    """
    return f"{callsign}, CLEARED {approach_type} APPROACH {format_runway(runway)}"


# =============================================================================
# INSTRUCTION PHRASEOLOGY
# =============================================================================

def instruction_altitude(
    callsign: str,
    altitude: int,
    action: str = "CLIMB AND MAINTAIN",
) -> str:
    """Generate altitude instruction.

    Args:
        callsign: Aircraft callsign
        altitude: Target altitude
        action: Action (CLIMB AND MAINTAIN, DESCEND AND MAINTAIN, MAINTAIN)

    Returns:
        Altitude instruction phraseology
    """
    return f"{callsign}, {action} {format_altitude(altitude)}"


def instruction_heading(
    callsign: str,
    heading: int,
    turn: Optional[str] = None,
) -> str:
    """Generate heading instruction.

    Args:
        callsign: Aircraft callsign
        heading: Target heading
        turn: Turn direction (LEFT, RIGHT) if specified

    Returns:
        Heading instruction phraseology
    """
    if turn:
        return f"{callsign}, TURN {turn} {format_heading(heading)}"
    return f"{callsign}, FLY {format_heading(heading)}"


def instruction_speed(
    callsign: str,
    speed: int,
    speed_type: str = "INDICATED",
) -> str:
    """Generate speed instruction.

    Args:
        callsign: Aircraft callsign
        speed: Target speed in knots
        speed_type: Speed type (INDICATED, MACH)

    Returns:
        Speed instruction phraseology
    """
    if speed_type == "MACH":
        return f"{callsign}, MAINTAIN MACH {speed / 100:.2f}"
    return f"{callsign}, MAINTAIN {speed} KNOTS"


def instruction_frequency(
    callsign: str,
    frequency: float,
    facility: str,
) -> str:
    """Generate frequency change instruction.

    Args:
        callsign: Aircraft callsign
        frequency: New frequency
        facility: Facility name

    Returns:
        Frequency instruction phraseology
    """
    return f"{callsign}, CONTACT {facility} {format_frequency(frequency)}"


def instruction_hold_short(callsign: str, runway: str) -> str:
    """Generate hold short instruction.

    Args:
        callsign: Aircraft callsign
        runway: Runway to hold short of

    Returns:
        Hold short instruction phraseology
    """
    return f"{callsign}, HOLD SHORT OF {format_runway(runway)}"


def instruction_line_up_wait(callsign: str, runway: str) -> str:
    """Generate line up and wait instruction.

    Args:
        callsign: Aircraft callsign
        runway: Runway

    Returns:
        Line up and wait phraseology
    """
    return f"{callsign}, {format_runway(runway)}, LINE UP AND WAIT"


def instruction_cross_runway(
    callsign: str,
    runway: str,
    expedite: bool = False,
) -> str:
    """Generate runway crossing instruction.

    Args:
        callsign: Aircraft callsign
        runway: Runway to cross
        expedite: Whether to expedite

    Returns:
        Runway crossing phraseology
    """
    instruction = f"{callsign}, CROSS {format_runway(runway)}"
    if expedite:
        instruction += ", EXPEDITE"
    return instruction


# =============================================================================
# TRAFFIC ADVISORIES
# =============================================================================

def traffic_advisory(
    callsign: str,
    clock_position: int,
    distance_nm: float,
    altitude: int,
    direction: str,
    aircraft_type: str,
) -> str:
    """Generate traffic advisory.

    Args:
        callsign: Aircraft callsign
        clock_position: Traffic clock position (1-12)
        distance_nm: Distance in nm
        altitude: Traffic altitude
        direction: Traffic direction/movement
        aircraft_type: Type of traffic

    Returns:
        Traffic advisory phraseology
    """
    return (
        f"{callsign}, TRAFFIC {clock_position} O'CLOCK, "
        f"{distance_nm:.0f} MILES, {format_altitude(altitude)}, "
        f"{direction}, {aircraft_type}"
    )


def traffic_in_sight_response(callsign: str) -> str:
    """Generate traffic in sight acknowledgment.

    Args:
        callsign: Aircraft callsign

    Returns:
        Traffic in sight response
    """
    return f"{callsign}, ROGER, MAINTAIN VISUAL SEPARATION"


def traffic_not_in_sight_response(callsign: str) -> str:
    """Generate traffic not in sight acknowledgment.

    Args:
        callsign: Aircraft callsign

    Returns:
        Traffic not in sight response
    """
    return f"{callsign}, ROGER, ADDITIONAL TRAFFIC ADVISORIES TO FOLLOW"


# =============================================================================
# HOLDING PHRASEOLOGY
# =============================================================================

def holding_instructions(
    callsign: str,
    fix: str,
    direction: str,
    turns: str,
    leg_length: str,
    expect_time: str,
) -> str:
    """Generate holding instructions.

    Args:
        callsign: Aircraft callsign
        fix: Holding fix
        direction: Hold direction (NORTH, EAST, etc.)
        turns: Turn direction (RIGHT, LEFT)
        leg_length: Leg length or time
        expect_time: Expect further clearance time

    Returns:
        Holding instructions phraseology
    """
    return (
        f"{callsign}, HOLD {direction} OF {fix}, "
        f"{turns} TURNS, {leg_length} LEGS, "
        f"EXPECT FURTHER CLEARANCE {expect_time}"
    )


def expect_further_clearance(callsign: str, time: str) -> str:
    """Generate expect further clearance.

    Args:
        callsign: Aircraft callsign
        time: EFC time

    Returns:
        EFC phraseology
    """
    return f"{callsign}, EXPECT FURTHER CLEARANCE {time}"


# =============================================================================
# EMERGENCY PHRASEOLOGY
# =============================================================================

def emergency_declare(
    callsign: str,
    nature: str,
    souls: int,
    fuel_hours: float,
    intentions: str,
) -> str:
    """Generate emergency declaration (pilot).

    Args:
        callsign: Aircraft callsign
        nature: Nature of emergency
        souls: Souls on board
        fuel_hours: Fuel remaining in hours
        intentions: Pilot intentions

    Returns:
        Emergency declaration phraseology
    """
    return (
        f"MAYDAY MAYDAY MAYDAY, {callsign}, {nature}, "
        f"SOULS ON BOARD {souls}, FUEL REMAINING {fuel_hours:.1f} HOURS, "
        f"{intentions}"
    )


def emergency_acknowledge(
    callsign: str,
    runway: str,
    services: str,
) -> str:
    """Generate emergency acknowledgment (ATC).

    Args:
        callsign: Aircraft callsign
        runway: Assigned runway
        services: Services available

    Returns:
        Emergency acknowledgment phraseology
    """
    return (
        f"{callsign}, ROGER MAYDAY, {format_runway(runway)} CLEARED TO LAND, "
        f"{services} STANDING BY"
    )


def pan_pan(callsign: str, nature: str, request: str) -> str:
    """Generate urgency call.

    Args:
        callsign: Aircraft callsign
        nature: Nature of urgency
        request: Request

    Returns:
        PAN PAN phraseology
    """
    return f"PAN PAN PAN PAN, {callsign}, {nature}, REQUEST {request}"


# =============================================================================
# ACKNOWLEDGMENTS AND RESPONSES
# =============================================================================

def pilot_readback_altitude(
    callsign: str,
    altitude: int,
    action: str = "CLIMBING TO",
) -> str:
    """Generate pilot altitude readback.

    Args:
        callsign: Aircraft callsign
        altitude: Assigned altitude
        action: Action being taken

    Returns:
        Altitude readback phraseology
    """
    return f"{action} {format_altitude(altitude)}, {callsign}"


def pilot_readback_heading(callsign: str, heading: int) -> str:
    """Generate pilot heading readback.

    Args:
        callsign: Aircraft callsign
        heading: Assigned heading

    Returns:
        Heading readback phraseology
    """
    return f"{format_heading(heading)}, {callsign}"


def pilot_readback_frequency(callsign: str, frequency: float) -> str:
    """Generate pilot frequency readback.

    Args:
        callsign: Aircraft callsign
        frequency: New frequency

    Returns:
        Frequency readback phraseology
    """
    return f"{format_frequency(frequency)}, {callsign}"


def pilot_wilco(callsign: str) -> str:
    """Generate WILCO acknowledgment.

    Args:
        callsign: Aircraft callsign

    Returns:
        WILCO phraseology
    """
    return f"WILCO, {callsign}"


def pilot_roger(callsign: str) -> str:
    """Generate ROGER acknowledgment.

    Args:
        callsign: Aircraft callsign

    Returns:
        ROGER phraseology
    """
    return f"ROGER, {callsign}"


def pilot_unable(callsign: str, reason: str = "") -> str:
    """Generate UNABLE response.

    Args:
        callsign: Aircraft callsign
        reason: Reason if provided

    Returns:
        UNABLE phraseology
    """
    if reason:
        return f"UNABLE {reason}, {callsign}"
    return f"UNABLE, {callsign}"


def correction(callsign: str, correct_value: str) -> str:
    """Generate correction phraseology.

    Args:
        callsign: Aircraft callsign
        correct_value: Correct value

    Returns:
        Correction phraseology
    """
    return f"{callsign}, NEGATIVE, {correct_value}"


def say_again(callsign: Optional[str] = None) -> str:
    """Generate say again request.

    Args:
        callsign: Callsign if addressing specific aircraft

    Returns:
        Say again phraseology
    """
    if callsign:
        return f"{callsign}, SAY AGAIN"
    return "SAY AGAIN"


def read_back(callsign: str) -> str:
    """Request readback from pilot.

    Args:
        callsign: Aircraft callsign

    Returns:
        Read back request phraseology
    """
    return f"{callsign}, READ BACK"
