"""
Crew role definitions for dual-pilot operations.

Defines the crew hierarchy and duty assignments for flight deck operations.
"""

from __future__ import annotations

from enum import Enum, auto


class CrewRole(Enum):
    """
    Flight crew role in the aircraft hierarchy.

    Defines the authority structure per FAR Part 91.3:
    - Captain (PIC) has final authority and responsibility
    - First Officer assists and can assume command if needed
    """

    CAPTAIN = auto()        # Pilot-in-Command (PIC)
    FIRST_OFFICER = auto()  # Second-in-Command (SIC)


class PilotDuty(Enum):
    """
    Current duty assignment during flight operations.

    Standard airline practice alternates duties between legs:
    - Pilot Flying (PF): Manipulates controls, flies the aircraft
    - Pilot Monitoring (PM): Monitors instruments, cross-checks, handles comms

    Cross-checking by PM is a critical safety layer that catches:
    - Readback errors
    - Altitude busts
    - TCAS maneuver errors
    - Approach instability
    """

    PILOT_FLYING = auto()     # PF - controls aircraft
    PILOT_MONITORING = auto() # PM - monitors/cross-checks


def get_authority_weight(role: CrewRole) -> float:
    """
    Get the authority weight for a crew role.

    Used in CRM calculations for authority gradient effects.
    Higher weight = more authority in decision-making.

    Args:
        role: Crew role

    Returns:
        Authority weight (0.0 to 1.0)
    """
    if role == CrewRole.CAPTAIN:
        return 1.0
    elif role == CrewRole.FIRST_OFFICER:
        return 0.6
    return 0.5


def default_duty_for_role(role: CrewRole) -> PilotDuty:
    """
    Get the default duty assignment for a crew role.

    By convention, Captain typically flies the outbound leg
    and First Officer flies the return leg.

    Args:
        role: Crew role

    Returns:
        Default pilot duty
    """
    if role == CrewRole.CAPTAIN:
        return PilotDuty.PILOT_FLYING
    return PilotDuty.PILOT_MONITORING
