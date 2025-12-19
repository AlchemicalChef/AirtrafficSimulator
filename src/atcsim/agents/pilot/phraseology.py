"""
Pilot phraseology generation.

Generates natural language transmissions for pilot communications
using LLM (when available) or templates as fallback.
"""

from __future__ import annotations

import logging
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.entities.clearance import Clearance, ClearanceType
    from atcsim.atc.tcas_model import TCASAlertType, PilotResponse

# LLM integration (optional)
try:
    from atcsim.llm import (
        LocalLLMClient,
        PILOT_READBACK,
        PILOT_UNABLE,
        PILOT_TCAS_CALLOUT,
        validate_atc_text,
    )
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False
    LocalLLMClient = None  # type: ignore


logger = logging.getLogger(__name__)


class PhraseologyGenerator:
    """
    Generates pilot radio transmissions and callouts.

    Uses LLM for natural language generation when available,
    falls back to templates otherwise.
    """

    def __init__(
        self,
        callsign: str,
        llm_client: Optional["LocalLLMClient"] = None,
    ):
        """
        Initialize the phraseology generator.

        Args:
            callsign: Aircraft callsign for transmissions
            llm_client: Optional LLM client for natural language
        """
        self.callsign = callsign
        self.llm_client = llm_client

    @property
    def llm_enabled(self) -> bool:
        """Check if LLM generation is available."""
        return LLM_AVAILABLE and self.llm_client is not None

    # =========================================================================
    # READBACK GENERATION
    # =========================================================================

    async def generate_readback(
        self,
        clearance: "Clearance",
        was_correct: bool,
    ) -> str:
        """
        Generate natural language readback for a clearance.

        Args:
            clearance: The clearance to read back
            was_correct: Whether the readback should be correct

        Returns:
            Natural language transmission text
        """
        if not self.llm_enabled:
            return self.template_readback(clearance, was_correct)

        try:
            from atcsim.entities.clearance import ClearanceType

            # Determine clearance type and value for prompt
            if clearance.altitude is not None:
                clearance_type = "ALTITUDE"
                value = f"flight level {clearance.altitude // 100}"
            elif clearance.heading is not None:
                clearance_type = "HEADING"
                value = f"heading {clearance.heading:03d}"
            elif clearance.clearance_type == ClearanceType.CONTACT:
                clearance_type = "CONTACT"
                value = f"contact {clearance.frequency}"
            else:
                clearance_type = clearance.clearance_type.name
                value = str(clearance)

            response = await self.llm_client.generate(
                PILOT_READBACK.template,
                context={
                    "callsign": self.callsign,
                    "clearance_type": clearance_type,
                    "value": value,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=self.callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self.template_readback(clearance, was_correct)

        except Exception as e:
            logger.debug(f"LLM readback generation failed: {e}")
            return self.template_readback(clearance, was_correct)

    def template_readback(self, clearance: "Clearance", was_correct: bool) -> str:
        """
        Generate template-based readback (fallback).

        Args:
            clearance: The clearance to read back
            was_correct: Whether readback is correct (unused in template)

        Returns:
            Template-based transmission text
        """
        from atcsim.entities.clearance import ClearanceType

        if clearance.altitude is not None:
            value = f"flight level {clearance.altitude // 100}"
        elif clearance.heading is not None:
            value = f"heading {clearance.heading:03d}"
        elif clearance.clearance_type == ClearanceType.CONTACT:
            value = f"contact {clearance.frequency}"
        else:
            value = "roger"

        return f"{value}, {self.callsign}"

    # =========================================================================
    # UNABLE EXPLANATION
    # =========================================================================

    async def generate_unable(
        self,
        clearance: "Clearance",
        reason: str,
        experience_name: str = "STANDARD",
    ) -> str:
        """
        Generate natural language 'unable' explanation.

        Args:
            clearance: The clearance being declined
            reason: Reason for being unable
            experience_name: Pilot experience level name

        Returns:
            Natural language transmission text
        """
        if not self.llm_enabled:
            return self.template_unable(clearance, reason)

        try:
            response = await self.llm_client.generate(
                PILOT_UNABLE.template,
                context={
                    "callsign": self.callsign,
                    "clearance_type": clearance.clearance_type.name,
                    "reason": reason,
                    "experience": experience_name,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, expected_callsign=self.callsign)
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self.template_unable(clearance, reason)

        except Exception as e:
            logger.debug(f"LLM unable generation failed: {e}")
            return self.template_unable(clearance, reason)

    def template_unable(self, clearance: "Clearance", reason: str) -> str:
        """
        Generate template-based unable response (fallback).

        Args:
            clearance: The clearance being declined
            reason: Reason for being unable

        Returns:
            Template-based transmission text
        """
        clearance_desc = clearance.clearance_type.name.lower().replace('_', ' ')
        return f"Unable {clearance_desc}, {reason}, {self.callsign}"

    # =========================================================================
    # TCAS CALLOUT
    # =========================================================================

    async def generate_tcas_callout(
        self,
        alert_type: "TCASAlertType",
        maneuver: Optional[str],
        response_type: "PilotResponse",
    ) -> str:
        """
        Generate natural language TCAS callout.

        Args:
            alert_type: Type of TCAS alert
            maneuver: Recommended maneuver direction
            response_type: Pilot's response type

        Returns:
            Natural cockpit callout text
        """
        if not self.llm_enabled:
            return self.template_tcas_callout(alert_type, maneuver, response_type)

        try:
            from atcsim.atc.tcas_model import PilotResponse

            # Determine action and urgency
            if response_type == PilotResponse.COMPLY and maneuver:
                action = maneuver.upper()
                urgency = "HIGH"
            elif response_type == PilotResponse.IGNORE:
                action = "IGNORE"
                urgency = "LOW"
            else:
                action = "UNKNOWN"
                urgency = "MEDIUM"

            response = await self.llm_client.generate(
                PILOT_TCAS_CALLOUT.template,
                context={
                    "alert_type": alert_type.name,
                    "action": action,
                    "urgency": urgency,
                }
            )

            if response.success:
                result = validate_atc_text(response.text, category="pilot_tcas_callout")
                if result.is_valid:
                    return result.sanitized_text or response.text

            return self.template_tcas_callout(alert_type, maneuver, response_type)

        except Exception as e:
            logger.debug(f"LLM TCAS callout generation failed: {e}")
            return self.template_tcas_callout(alert_type, maneuver, response_type)

    def template_tcas_callout(
        self,
        alert_type: "TCASAlertType",
        maneuver: Optional[str],
        response_type: "PilotResponse",
    ) -> str:
        """
        Generate template-based TCAS callout (fallback).

        Args:
            alert_type: Type of TCAS alert
            maneuver: Recommended maneuver direction
            response_type: Pilot's response type

        Returns:
            Template-based callout text
        """
        from atcsim.atc.tcas_model import TCASAlertType, PilotResponse

        if alert_type == TCASAlertType.TRAFFIC_ADVISORY:
            return "Traffic, traffic"
        elif response_type == PilotResponse.COMPLY and maneuver:
            return f"Traffic! {maneuver}! {maneuver}!"
        elif response_type == PilotResponse.IGNORE:
            return "Traffic"
        else:
            return "TCAS"
