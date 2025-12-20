"""
Readback tracking for clearance confirmation.

Tracks clearances that require readback and verifies pilot responses.
Implements ReadbackTracking property from TLA+ RadioProtocol.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Callable, Optional

from atcsim.comms.transmission import (
    Transmission,
    TransmissionType,
)

logger = logging.getLogger(__name__)


class ReadbackStatus(Enum):
    """Status of a pending readback."""

    PENDING = auto()  # Awaiting readback
    RECEIVED = auto()  # Readback received, not yet verified
    CORRECT = auto()  # Readback verified correct
    INCORRECT = auto()  # Readback incorrect, needs correction
    TIMEOUT = auto()  # No readback within timeout
    CANCELLED = auto()  # Clearance cancelled


@dataclass
class PendingReadback:
    """
    Tracks a clearance awaiting readback.

    Corresponds to pending_readback in TLA+ RadioProtocol.
    """

    # Original clearance
    clearance_id: str
    transmission_id: str
    transmission: Transmission

    # Parties
    controller: str  # Controller who issued clearance
    pilot: str  # Pilot who must readback

    # Status
    status: ReadbackStatus = ReadbackStatus.PENDING

    # Timing
    issued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    readback_at: Optional[datetime] = None
    verified_at: Optional[datetime] = None

    # Readback content
    expected_elements: list[str] = field(default_factory=list)
    readback_transmission_id: Optional[str] = None
    readback_content: Optional[str] = None
    missing_elements: list[str] = field(default_factory=list)

    @property
    def is_pending(self) -> bool:
        """Check if readback is still pending."""
        return self.status in (ReadbackStatus.PENDING, ReadbackStatus.RECEIVED)

    @property
    def is_complete(self) -> bool:
        """Check if readback process is complete."""
        return self.status in (
            ReadbackStatus.CORRECT,
            ReadbackStatus.INCORRECT,
            ReadbackStatus.TIMEOUT,
            ReadbackStatus.CANCELLED,
        )

    @property
    def elapsed_seconds(self) -> float:
        """Seconds since clearance was issued."""
        return (datetime.now(timezone.utc) - self.issued_at).total_seconds()


@dataclass
class ReadbackResult:
    """Result of readback verification."""

    pending_readback_id: str
    correct: bool
    missing_elements: list[str] = field(default_factory=list)
    extra_elements: list[str] = field(default_factory=list)
    similarity_score: float = 0.0


class ReadbackTracker:
    """
    Tracks pending readbacks and verifies responses.

    Ensures that clearances requiring readback are properly confirmed
    before pilots can proceed with execution.
    """

    def __init__(
        self,
        timeout_seconds: float = 30.0,
    ):
        """
        Initialize the readback tracker.

        Args:
            timeout_seconds: Time before readback times out
        """
        self._timeout = timeout_seconds

        # Pending readbacks by pilot callsign
        self._pending: dict[str, PendingReadback] = {}

        # History
        self._completed: list[PendingReadback] = []
        self._history_limit = 100

        # Statistics
        self._total_issued = 0
        self._total_correct = 0
        self._total_incorrect = 0
        self._total_timeout = 0

        # Callbacks
        self._on_readback_received: list[Callable[[PendingReadback], None]] = []
        self._on_readback_verified: list[Callable[[PendingReadback, bool], None]] = []
        self._on_timeout: list[Callable[[PendingReadback], None]] = []

    @property
    def pending_count(self) -> int:
        """Number of pending readbacks."""
        return len(self._pending)

    def on_readback_received(self, callback: Callable[[PendingReadback], None]) -> None:
        """Register callback for readback received."""
        self._on_readback_received.append(callback)

    def on_readback_verified(
        self, callback: Callable[[PendingReadback, bool], None]
    ) -> None:
        """Register callback for readback verification."""
        self._on_readback_verified.append(callback)

    def on_timeout(self, callback: Callable[[PendingReadback], None]) -> None:
        """Register callback for timeout."""
        self._on_timeout.append(callback)

    def track_clearance(
        self,
        transmission: Transmission,
        clearance_id: str,
        expected_elements: Optional[list[str]] = None,
    ) -> Optional[PendingReadback]:
        """
        Track a clearance that requires readback.

        Args:
            transmission: The clearance transmission
            clearance_id: Associated clearance ID
            expected_elements: Elements that must be read back

        Returns:
            PendingReadback if tracking started, None if not required
        """
        # Only track transmissions that require readback
        if not transmission.requires_readback:
            return None

        if transmission.is_broadcast:
            # Broadcasts don't require readback
            return None

        pilot = transmission.recipient
        controller = transmission.sender

        # Create pending readback
        pending = PendingReadback(
            clearance_id=clearance_id,
            transmission_id=transmission.id,
            transmission=transmission,
            controller=controller,
            pilot=pilot,
            expected_elements=expected_elements or self._extract_elements(transmission),
        )

        # Check if pilot already has pending readback
        existing = self._pending.get(pilot)
        if existing:
            # New clearance supersedes old one
            existing.status = ReadbackStatus.CANCELLED
            self._move_to_history(existing)
            logger.debug(f"Cancelled previous pending readback for {pilot}")

        self._pending[pilot] = pending
        self._total_issued += 1

        logger.debug(
            f"Tracking readback from {pilot} for {transmission.transmission_type.name}"
        )

        return pending

    def receive_readback(
        self,
        pilot: str,
        readback_transmission: Transmission,
    ) -> Optional[ReadbackResult]:
        """
        Process a readback from a pilot.

        Args:
            pilot: Pilot callsign
            readback_transmission: The readback transmission

        Returns:
            ReadbackResult with verification, or None if no pending readback
        """
        pending = self._pending.get(pilot)
        if not pending:
            logger.warning(f"Received readback from {pilot} but no pending clearance")
            return None

        # Update pending readback
        pending.readback_at = datetime.now(timezone.utc)
        pending.readback_transmission_id = readback_transmission.id
        pending.readback_content = readback_transmission.content
        pending.status = ReadbackStatus.RECEIVED

        # Notify callbacks
        for callback in self._on_readback_received:
            try:
                callback(pending)
            except Exception as e:
                logger.error(f"Error in readback received callback: {e}")

        # Verify the readback
        result = self._verify_readback(pending, readback_transmission)

        # Update status based on result
        if result.correct:
            pending.status = ReadbackStatus.CORRECT
            self._total_correct += 1
        else:
            pending.status = ReadbackStatus.INCORRECT
            pending.missing_elements = result.missing_elements
            self._total_incorrect += 1

        pending.verified_at = datetime.now(timezone.utc)

        # Notify verification callbacks
        for callback in self._on_readback_verified:
            try:
                callback(pending, result.correct)
            except Exception as e:
                logger.error(f"Error in readback verified callback: {e}")

        # Move to history if complete
        if result.correct:
            del self._pending[pilot]
            self._move_to_history(pending)

        logger.debug(
            f"Readback from {pilot}: {'CORRECT' if result.correct else 'INCORRECT'}"
        )

        return result

    def check_timeouts(self, current_sim_time: float = 0.0) -> list[PendingReadback]:
        """
        Check for timed out readbacks.

        Args:
            current_sim_time: Current simulation time (unused, uses wall clock)

        Returns:
            List of timed out readbacks
        """
        timed_out = []

        for pilot, pending in list(self._pending.items()):
            if pending.elapsed_seconds > self._timeout:
                pending.status = ReadbackStatus.TIMEOUT
                self._total_timeout += 1
                timed_out.append(pending)

                # Notify callbacks
                for callback in self._on_timeout:
                    try:
                        callback(pending)
                    except Exception as e:
                        logger.error(f"Error in timeout callback: {e}")

                del self._pending[pilot]
                self._move_to_history(pending)

                logger.warning(
                    f"Readback timeout for {pilot} "
                    f"(clearance: {pending.transmission.transmission_type.name})"
                )

        return timed_out

    def cancel_pending(self, pilot: str) -> Optional[PendingReadback]:
        """
        Cancel a pending readback.

        Args:
            pilot: Pilot callsign

        Returns:
            The cancelled pending readback, or None
        """
        pending = self._pending.pop(pilot, None)
        if pending:
            pending.status = ReadbackStatus.CANCELLED
            self._move_to_history(pending)
            logger.debug(f"Cancelled pending readback for {pilot}")
        return pending

    def get_pending(self, pilot: str) -> Optional[PendingReadback]:
        """Get pending readback for a pilot."""
        return self._pending.get(pilot)

    def get_all_pending(self) -> list[PendingReadback]:
        """Get all pending readbacks."""
        return list(self._pending.values())

    def _verify_readback(
        self,
        pending: PendingReadback,
        readback: Transmission,
    ) -> ReadbackResult:
        """
        Verify a readback against expected elements.

        Simple verification based on presence of key elements.
        More sophisticated verification could use NLP/fuzzy matching.
        """
        expected = set(pending.expected_elements)
        content_upper = readback.content.upper()

        # Check each expected element
        missing = []
        found = []
        for element in expected:
            # Simple presence check (case-insensitive)
            if element.upper() in content_upper:
                found.append(element)
            else:
                missing.append(element)

        # Calculate similarity score
        if expected:
            similarity = len(found) / len(expected)
        else:
            similarity = 1.0

        # Consider correct if all critical elements present
        correct = len(missing) == 0

        return ReadbackResult(
            pending_readback_id=pending.transmission_id,
            correct=correct,
            missing_elements=missing,
            similarity_score=similarity,
        )

    def _extract_elements(self, transmission: Transmission) -> list[str]:
        """
        Extract key elements that must be read back.

        Based on transmission type, extract the critical information.
        """
        elements = [transmission.sender]  # Pilot must address controller

        # Extract based on transmission type
        content = transmission.content
        words = content.split()

        if transmission.transmission_type == TransmissionType.ALTITUDE:
            # Extract altitude numbers
            for word in words:
                if word.replace(",", "").isdigit():
                    elements.append(word.replace(",", ""))
                elif word.upper().startswith("FL"):
                    elements.append(word)

        elif transmission.transmission_type == TransmissionType.HEADING:
            # Extract heading numbers
            for word in words:
                if word.isdigit() and len(word) == 3:
                    elements.append(word)

        elif transmission.transmission_type == TransmissionType.SPEED:
            # Extract speed
            for i, word in enumerate(words):
                if word.isdigit() and i + 1 < len(words):
                    if words[i + 1].upper() in ("KNOTS", "KT", "KTS"):
                        elements.append(word)

        elif transmission.transmission_type == TransmissionType.SQUAWK:
            # Extract squawk code
            for word in words:
                if len(word) == 4 and all(c in "01234567" for c in word):
                    elements.append(word)

        elif transmission.transmission_type == TransmissionType.FREQUENCY:
            # Extract frequency
            for word in words:
                if "." in word:
                    try:
                        freq = float(word)
                        if 118.0 <= freq <= 137.0:
                            elements.append(word)
                    except ValueError:
                        pass

        elif transmission.transmission_type in (
            TransmissionType.TAKEOFF,
            TransmissionType.LANDING,
            TransmissionType.HOLD_SHORT,
        ):
            # Extract runway
            for word in words:
                if any(c.isdigit() for c in word) and any(
                    c in "LRC" for c in word.upper()
                ):
                    elements.append(word)
                elif word.isdigit() and 1 <= int(word) <= 36:
                    elements.append(word)

        # Pilot must include their callsign
        elements.append(transmission.recipient)

        return elements

    def _move_to_history(self, pending: PendingReadback) -> None:
        """Move a pending readback to history."""
        self._completed.append(pending)
        if len(self._completed) > self._history_limit:
            self._completed = self._completed[-self._history_limit:]

    def get_statistics(self) -> dict:
        """Get readback statistics."""
        return {
            "pending_count": len(self._pending),
            "total_issued": self._total_issued,
            "total_correct": self._total_correct,
            "total_incorrect": self._total_incorrect,
            "total_timeout": self._total_timeout,
            "accuracy_rate": (
                self._total_correct / self._total_issued * 100
                if self._total_issued > 0
                else 0.0
            ),
            "timeout_rate": (
                self._total_timeout / self._total_issued * 100
                if self._total_issued > 0
                else 0.0
            ),
        }

    def __repr__(self) -> str:
        return f"ReadbackTracker(pending={len(self._pending)}, issued={self._total_issued})"
