"""
ATC-specific prompt templates for LLM generation.

Provides structured prompts for generating realistic ATC phraseology
including pilot transmissions, controller clearances, and callouts.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional


class PromptCategory(Enum):
    """Category of ATC prompt."""

    PILOT_READBACK = auto()
    PILOT_REQUEST = auto()
    PILOT_UNABLE = auto()
    PILOT_TCAS = auto()
    CONTROLLER_CLEARANCE = auto()
    CONTROLLER_DENIAL = auto()
    CONTROLLER_TRAFFIC = auto()
    ATIS = auto()
    EMERGENCY = auto()


@dataclass
class PromptTemplate:
    """A structured prompt template with metadata."""

    name: str
    category: PromptCategory
    template: str
    example_output: str
    max_tokens: int = 50
    temperature: float = 0.7

    def format(self, **kwargs) -> str:
        """Format the template with provided variables."""
        return self.template.format(**kwargs)


# =============================================================================
# PILOT PROMPTS
# =============================================================================

PILOT_READBACK = PromptTemplate(
    name="pilot_readback",
    category=PromptCategory.PILOT_READBACK,
    template="""Generate a realistic pilot radio readback.
Callsign: {callsign}
Clearance type: {clearance_type}
Value: {value}
Format: Brief professional ATC phraseology (5-15 words)
Example: "Climb and maintain flight level three five zero, Delta one two three"
Output only the readback, nothing else:""",
    example_output="Climb and maintain flight level three five zero, Delta one two three",
    max_tokens=40,
)

PILOT_UNABLE = PromptTemplate(
    name="pilot_unable",
    category=PromptCategory.PILOT_UNABLE,
    template="""Generate a realistic pilot "unable" transmission.
Callsign: {callsign}
Clearance type: {clearance_type}
Reason: {reason}
Experience level: {experience}
Format: Brief professional ATC phraseology (5-15 words)
Example: "Unable flight level three five zero, traffic, request flight level three three zero"
Output only the transmission, nothing else:""",
    example_output="Unable flight level three five zero, traffic, request flight level three three zero",
    max_tokens=50,
)

PILOT_REQUEST = PromptTemplate(
    name="pilot_request",
    category=PromptCategory.PILOT_REQUEST,
    template="""Generate a realistic pilot request to ATC.
Callsign: {callsign}
Request type: {request_type}
Reason: {reason}
Current conditions: {conditions}
Format: Brief professional ATC phraseology (10-20 words)
Example: "Approach, Delta one two three, request direct JELSY, weather deviation"
Output only the request, nothing else:""",
    example_output="Approach, Delta one two three, request direct JELSY, weather deviation",
    max_tokens=50,
)

PILOT_WEATHER_DEVIATION = PromptTemplate(
    name="pilot_weather_deviation",
    category=PromptCategory.PILOT_REQUEST,
    template="""Generate a realistic pilot weather deviation request.
Callsign: {callsign}
Direction: {direction}
Distance: {distance_nm} nautical miles
Weather type: {weather_type}
Format: Brief professional ATC phraseology (10-20 words)
Example: "Approach, Delta one two three, request deviation left twenty miles for weather"
Output only the request, nothing else:""",
    example_output="Approach, Delta one two three, request deviation left twenty miles for weather",
    max_tokens=40,
)

PILOT_TCAS_CALLOUT = PromptTemplate(
    name="pilot_tcas_callout",
    category=PromptCategory.PILOT_TCAS,
    template="""Generate a realistic cockpit TCAS callout.
Alert type: {alert_type}
Recommended action: {action}
Urgency: {urgency}
Format: Brief urgent pilot callout (3-8 words)
Example for RA climb: "Traffic! Climb! Climb!"
Example for TA: "Traffic, twelve o'clock, same altitude"
Output only the callout, nothing else:""",
    example_output="Traffic! Climb! Climb!",
    max_tokens=20,
    temperature=0.5,  # More deterministic for safety
)


# =============================================================================
# CONTROLLER PROMPTS
# =============================================================================

CONTROLLER_CLEARANCE = PromptTemplate(
    name="controller_clearance",
    category=PromptCategory.CONTROLLER_CLEARANCE,
    template="""Generate a realistic ATC clearance.
Callsign: {callsign}
Clearance type: {clearance_type}
Value: {value}
Reason: {reason}
Format: Standard ATC phraseology (10-25 words)
Example: "Delta one two three, turn left heading two seven zero, vectors for traffic"
Output only the clearance, nothing else:""",
    example_output="Delta one two three, turn left heading two seven zero, vectors for traffic",
    max_tokens=60,
)

CONTROLLER_DENIAL = PromptTemplate(
    name="controller_denial",
    category=PromptCategory.CONTROLLER_DENIAL,
    template="""Generate a realistic ATC denial with alternative.
Callsign: {callsign}
Request: {request}
Denial reason: {reason}
Alternative: {alternative}
Format: Standard ATC phraseology (15-30 words)
Example: "Delta one two three, unable flight level three five zero, traffic, I can give you flight level three three zero"
Output only the response, nothing else:""",
    example_output="Delta one two three, unable flight level three five zero, traffic, I can give you flight level three three zero",
    max_tokens=70,
)

CONTROLLER_TRAFFIC_ADVISORY = PromptTemplate(
    name="controller_traffic_advisory",
    category=PromptCategory.CONTROLLER_TRAFFIC,
    template="""Generate a realistic ATC traffic advisory.
Callsign: {callsign}
Traffic position: {position}
Traffic altitude: {altitude}
Traffic type: {traffic_type}
Format: Standard ATC phraseology (15-25 words)
Example: "Delta one two three, traffic twelve o'clock, five miles, opposite direction, Boeing seven thirty seven, flight level three three zero"
Output only the advisory, nothing else:""",
    example_output="Delta one two three, traffic twelve o'clock, five miles, opposite direction, Boeing seven thirty seven, flight level three three zero",
    max_tokens=60,
)

CONTROLLER_CONFLICT_RESOLUTION = PromptTemplate(
    name="controller_conflict_resolution",
    category=PromptCategory.CONTROLLER_CLEARANCE,
    template="""Generate a realistic ATC conflict resolution clearance.
Callsign: {callsign}
Conflict type: {conflict_type}
Resolution: {resolution}
Urgency: {urgency}
Format: Standard ATC phraseology, urgent tone (10-20 words)
Example: "Delta one two three, turn right immediately heading three six zero, traffic alert"
Output only the clearance, nothing else:""",
    example_output="Delta one two three, turn right immediately heading three six zero, traffic alert",
    max_tokens=50,
    temperature=0.5,
)


# =============================================================================
# ATIS AND INFORMATION
# =============================================================================

ATIS_NARRATIVE = PromptTemplate(
    name="atis_narrative",
    category=PromptCategory.ATIS,
    template="""Generate a realistic ATIS broadcast.
Airport: {airport}
Information letter: {info_letter}
Time: {time_zulu}
Weather: {weather}
Wind: {wind}
Visibility: {visibility}
Ceiling: {ceiling}
Altimeter: {altimeter}
Runways in use: {runways}
NOTAMs: {notams}
Format: Full ATIS broadcast format
Output only the ATIS, nothing else:""",
    example_output="Kennedy International Airport information Alpha, two three four five zulu...",
    max_tokens=200,
    temperature=0.3,  # Consistent format
)


# =============================================================================
# EMERGENCY
# =============================================================================

EMERGENCY_PILOT_DECLARATION = PromptTemplate(
    name="emergency_pilot_declaration",
    category=PromptCategory.EMERGENCY,
    template="""Generate a realistic pilot emergency declaration.
Callsign: {callsign}
Emergency type: {emergency_type}
Nature: {nature}
Souls on board: {souls}
Fuel remaining: {fuel}
Format: Emergency declaration phraseology (20-40 words)
Example: "Mayday, mayday, mayday, Delta one two three, engine failure, requesting immediate return, one hundred fifty souls on board, two hours fuel remaining"
Output only the declaration, nothing else:""",
    example_output="Mayday, mayday, mayday, Delta one two three, engine failure, requesting immediate return, one hundred fifty souls on board, two hours fuel remaining",
    max_tokens=80,
    temperature=0.4,
)

EMERGENCY_CONTROLLER_RESPONSE = PromptTemplate(
    name="emergency_controller_response",
    category=PromptCategory.EMERGENCY,
    template="""Generate a realistic ATC emergency response.
Callsign: {callsign}
Emergency type: {emergency_type}
Cleared action: {cleared_action}
Format: Emergency response phraseology (15-30 words)
Example: "Delta one two three, roger mayday, cleared direct Kennedy, runway four left cleared to land, emergency equipment standing by"
Output only the response, nothing else:""",
    example_output="Delta one two three, roger mayday, cleared direct Kennedy, runway four left cleared to land, emergency equipment standing by",
    max_tokens=60,
    temperature=0.4,
)


# =============================================================================
# PROMPT REGISTRY
# =============================================================================

PROMPTS: dict[str, PromptTemplate] = {
    # Pilot
    "pilot_readback": PILOT_READBACK,
    "pilot_unable": PILOT_UNABLE,
    "pilot_request": PILOT_REQUEST,
    "pilot_weather_deviation": PILOT_WEATHER_DEVIATION,
    "pilot_tcas_callout": PILOT_TCAS_CALLOUT,
    # Controller
    "controller_clearance": CONTROLLER_CLEARANCE,
    "controller_denial": CONTROLLER_DENIAL,
    "controller_traffic_advisory": CONTROLLER_TRAFFIC_ADVISORY,
    "controller_conflict_resolution": CONTROLLER_CONFLICT_RESOLUTION,
    # Information
    "atis_narrative": ATIS_NARRATIVE,
    # Emergency
    "emergency_pilot_declaration": EMERGENCY_PILOT_DECLARATION,
    "emergency_controller_response": EMERGENCY_CONTROLLER_RESPONSE,
}


def get_prompt(name: str) -> Optional[PromptTemplate]:
    """Get a prompt template by name."""
    return PROMPTS.get(name)


def list_prompts(category: Optional[PromptCategory] = None) -> list[str]:
    """List available prompt names, optionally filtered by category."""
    if category is None:
        return list(PROMPTS.keys())
    return [
        name for name, prompt in PROMPTS.items()
        if prompt.category == category
    ]
