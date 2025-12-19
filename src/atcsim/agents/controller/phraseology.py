"""
Controller phraseology generation.

Generates natural language transmissions for controller communications
using LLM (when available) or templates as fallback.
"""

from __future__ import annotations

import logging
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.entities.clearance import Clearance, ClearanceType
    from atcsim.agents.controller.request import PilotRequest, RequestDecision
    from atcsim.agents.human_factors import WorkloadState

# LLM integration (optional)
try:
    from atcsim.llm import (
        LocalLLMClient,
        CONTROLLER_CLEARANCE,
        CONTROLLER_DENIAL,
        validate_atc_text,
    )
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False
    LocalLLMClient = None  # type: ignore


logger = logging.getLogger(__name__)


class ControllerPhraseologyGenerator:
    """
    Generates controller radio transmissions.

    Uses LLM for natural language generation when available,
    falls back to templates otherwise.
    """

    def __init__(
        self,
        position_id: str,
        llm_client: Optional["LocalLLMClient"] = None,
    ):
        """
        Initialize the phraseology generator.

        Args:
            position_id: Controller position identifier
            llm_client: Optional LLM client for natural language
        """
        self.position_id = position_id
        self.llm_client = llm_client

    @property
    def llm_enabled(self) -> bool:
        """Check if LLM generation is available."""
        return LLM_AVAILABLE and self.llm_client is not None

    # =========================================================================
    # CLEARANCE TEXT GENERATION
    # =========================================================================

    async def generate_clearance(
        self,
        callsign: str,
        clearance: "Clearance",
        reason: str = "",
    ) -> str:
        """
        Generate natural language clearance transmission.

        Args:
            callsign: Aircraft callsign
            clearance: Clearance to issue
            reason: Optional reason for clearance

        Returns:
            Natural language transmission text
        """
        if not self.llm_enabled:
            return self.template_clearance(callsign, clearance, reason)

        try:
            from atcsim.entities.clearance import ClearanceType

            # Determine clearance type and value
            if clearance.altitude is not None:
                clearance_type = "ALTITUDE"
                value = f"flight level {clearance.altitude // 100}"
            elif clearance.heading is not None:
                clearance_type = "HEADING"
                value = f"heading {clearance.heading:03d}"
            elif clearance.speed is not None:
                clearance_type = "SPEED"
                value = f"{clearance.speed} knots"
            else:
                clearance_type = clearance.clearance_type.name
                value = str(clearance)

            response = await self.llm_client.generate(
                CONTROLLER_CLEARANCE.template,
                context={
                    "callsign": callsign,
                    "clearance_type": clearance_type,
                    "value": value,
                    "reason": reason or "traffic",
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self.template_clearance(callsign, clearance, reason)

        except Exception as e:
            logger.debug(f"LLM clearance generation failed: {e}")
            return self.template_clearance(callsign, clearance, reason)

    def template_clearance(
        self,
        callsign: str,
        clearance: "Clearance",
        reason: str = "",
    ) -> str:
        """
        Generate template-based clearance (fallback).

        Args:
            callsign: Aircraft callsign
            clearance: Clearance to issue
            reason: Optional reason

        Returns:
            Template-based transmission text
        """
        from atcsim.entities.clearance import ClearanceType

        if clearance.altitude is not None:
            action = "climb and maintain" if clearance.clearance_type == ClearanceType.CLIMB_MAINTAIN else "descend and maintain"
            value = f"flight level {clearance.altitude // 100}"
        elif clearance.heading is not None:
            action = "turn left" if clearance.heading < 180 else "turn right"
            value = f"heading {clearance.heading:03d}"
        elif clearance.speed is not None:
            action = "maintain"
            value = f"{clearance.speed} knots"
        else:
            action = clearance.clearance_type.name.lower().replace("_", " ")
            value = ""

        text = f"{callsign}, {action} {value}".strip()
        if reason:
            text += f", {reason}"
        return text

    # =========================================================================
    # DENIAL TEXT GENERATION
    # =========================================================================

    async def generate_denial(
        self,
        callsign: str,
        request: "PilotRequest",
        decision: "RequestDecision",
        alternative: str = "",
        workload: Optional["WorkloadState"] = None,
        equipment_degraded: bool = False,
    ) -> str:
        """
        Generate natural language denial transmission.

        Args:
            callsign: Aircraft callsign
            request: The pilot request being denied
            decision: The denial decision type
            alternative: Optional alternative to offer
            workload: Current workload state
            equipment_degraded: Whether equipment is degraded

        Returns:
            Natural language transmission text
        """
        if not self.llm_enabled:
            return self.template_denial(callsign, request, decision, alternative)

        try:
            from atcsim.agents.human_factors import WorkloadState

            # Determine reason based on context
            if workload == WorkloadState.OVERLOAD:
                reason = "high traffic volume"
            elif equipment_degraded:
                reason = "equipment limitations"
            else:
                reason = "traffic"

            response = await self.llm_client.generate(
                CONTROLLER_DENIAL.template,
                context={
                    "callsign": callsign,
                    "request": f"{request.request_type} {request.requested_value or ''}".strip(),
                    "reason": reason,
                    "alternative": alternative or "standby",
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self.template_denial(callsign, request, decision, alternative)

        except Exception as e:
            logger.debug(f"LLM denial generation failed: {e}")
            return self.template_denial(callsign, request, decision, alternative)

    def template_denial(
        self,
        callsign: str,
        request: "PilotRequest",
        decision: "RequestDecision",
        alternative: str = "",
    ) -> str:
        """
        Generate template-based denial (fallback).

        Args:
            callsign: Aircraft callsign
            request: The pilot request
            decision: The denial decision type
            alternative: Optional alternative

        Returns:
            Template-based transmission text
        """
        from atcsim.agents.controller.request import RequestDecision

        if decision == RequestDecision.STANDBY:
            return f"{callsign}, standby"
        elif decision == RequestDecision.UNABLE:
            return f"{callsign}, unable"
        elif decision == RequestDecision.DENIED_WITH_ALTERNATIVE:
            return f"{callsign}, unable {request.request_type}, {alternative or 'standby for options'}"
        else:
            return f"{callsign}, unable {request.request_type}, traffic"

    # =========================================================================
    # APPROVAL TEXT GENERATION
    # =========================================================================

    async def generate_approval(
        self,
        callsign: str,
        request: "PilotRequest",
        restriction: str = "",
    ) -> str:
        """
        Generate natural language approval transmission.

        Args:
            callsign: Aircraft callsign
            request: The pilot request being approved
            restriction: Optional restriction to add

        Returns:
            Natural language transmission text
        """
        if not self.llm_enabled:
            return self.template_approval(callsign, request, restriction)

        try:
            clearance_type = request.request_type.upper()
            value = request.requested_value or "as requested"
            reason = "approved" if not restriction else restriction

            response = await self.llm_client.generate(
                CONTROLLER_CLEARANCE.template,
                context={
                    "callsign": callsign,
                    "clearance_type": clearance_type,
                    "value": value,
                    "reason": reason,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self.template_approval(callsign, request, restriction)

        except Exception as e:
            logger.debug(f"LLM approval generation failed: {e}")
            return self.template_approval(callsign, request, restriction)

    def template_approval(
        self,
        callsign: str,
        request: "PilotRequest",
        restriction: str = "",
    ) -> str:
        """
        Generate template-based approval (fallback).

        Args:
            callsign: Aircraft callsign
            request: The pilot request
            restriction: Optional restriction

        Returns:
            Template-based transmission text
        """
        if restriction:
            return f"{callsign}, {request.request_type} approved, {restriction}"
        return f"{callsign}, {request.request_type} approved"
