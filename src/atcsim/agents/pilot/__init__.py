"""
Pilot agent package.

Provides the PilotAgent and related classes for modeling
pilot decision-making with probabilistic behavior.

This package uses composition to organize functionality:
- core: Main PilotAgent class with BDI architecture
- clearance: Clearance handling and readback generation
- tcas: TCAS alert response handling
- weather: Weather awareness and deviation requests
- approach: Approach stability and go-around decisions
- phraseology: Natural language generation (LLM + templates)
"""

# Core agent
from atcsim.agents.pilot.core import (
    PilotAgent,
    PilotState,
    create_pilot,
    create_pilot_with_llm,
)

# Clearance handling
from atcsim.agents.pilot.clearance import (
    ClearanceHandler,
    PilotDecision,
    ReadbackResult,
    PilotAction,
)

# TCAS response
from atcsim.agents.pilot.tcas import (
    TCASResponder,
    TCASResponse,
)

# Weather assessment
from atcsim.agents.pilot.weather import (
    WeatherAssessor,
)

# Approach handling
from atcsim.agents.pilot.approach import (
    ApproachHandler,
)

# Phraseology generation
from atcsim.agents.pilot.phraseology import (
    PhraseologyGenerator,
)

__all__ = [
    # Core
    "PilotAgent",
    "PilotState",
    "create_pilot",
    "create_pilot_with_llm",
    # Clearance
    "ClearanceHandler",
    "PilotDecision",
    "ReadbackResult",
    "PilotAction",
    # TCAS
    "TCASResponder",
    "TCASResponse",
    # Weather
    "WeatherAssessor",
    # Approach
    "ApproachHandler",
    # Phraseology
    "PhraseologyGenerator",
]
