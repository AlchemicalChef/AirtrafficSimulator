"""
Controller agent package.

Provides the ControllerAgent and related classes for modeling
ATC controller decision-making with probabilistic behavior.

This package uses composition to organize functionality:
- core: Main ControllerAgent class with BDI architecture
- request: Request handling and prioritization
- clearance: Clearance issuance and readback verification
- conflict: Safety alert and conflict resolution
- phraseology: Natural language generation (LLM + templates)
"""

# Core agent
from atcsim.agents.controller.core import (
    ControllerAgent,
    ControllerState,
    create_controller,
    create_controller_with_llm,
)

# Request handling
from atcsim.agents.controller.request import (
    RequestHandler,
    PilotRequest,
    RequestPriority,
    RequestDecision,
)

# Clearance handling
from atcsim.agents.controller.clearance import (
    ClearanceManager,
    ControllerAction,
)

# Conflict handling
from atcsim.agents.controller.conflict import (
    ConflictHandler,
)

# Phraseology generation
from atcsim.agents.controller.phraseology import (
    ControllerPhraseologyGenerator,
)

__all__ = [
    # Core
    "ControllerAgent",
    "ControllerState",
    "create_controller",
    "create_controller_with_llm",
    # Request
    "RequestHandler",
    "PilotRequest",
    "RequestPriority",
    "RequestDecision",
    # Clearance
    "ClearanceManager",
    "ControllerAction",
    # Conflict
    "ConflictHandler",
    # Phraseology
    "ControllerPhraseologyGenerator",
]
