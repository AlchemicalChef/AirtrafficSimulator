"""
Agent Messaging System.

Provides structured inter-agent communication including:
- Point-to-point messaging
- Broadcast/multicast
- Request-response patterns
- Message acknowledgment
- Message routing and filtering

Message Types:
    - INFORM: Share information
    - REQUEST: Request action
    - CONFIRM: Confirm receipt/action
    - REFUSE: Refuse request
    - QUERY: Ask for information

ATC-Specific:
    - CLEARANCE: ATC clearance issued
    - READBACK: Pilot readback
    - HANDOFF: Controller handoff
    - DELAY_NOTIFICATION: Delay propagation
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import Any, Callable, Dict, List, Optional, Set
from uuid import uuid4

from atcsim.agents.base import (
    AgentMessage,
    MessageType,
    AgentType,
)


logger = logging.getLogger(__name__)


# =============================================================================
# Extended Message Types (ATC-Specific)
# =============================================================================

class ATCMessageType(Enum):
    """Extended message types for ATC communication."""

    # Standard radio communication
    INITIAL_CONTACT = auto()        # First contact on frequency
    FREQUENCY_CHANGE = auto()       # Handoff to new frequency
    POSITION_REPORT = auto()        # PIREP / position update

    # Clearances
    DEPARTURE_CLEARANCE = auto()
    ENROUTE_CLEARANCE = auto()
    APPROACH_CLEARANCE = auto()
    LANDING_CLEARANCE = auto()
    TAXI_CLEARANCE = auto()

    # Traffic management
    TRAFFIC_ADVISORY = auto()       # Traffic information
    ALTITUDE_RESTRICTION = auto()   # Crossing restriction
    SPEED_RESTRICTION = auto()      # Speed control
    HOLDING_INSTRUCTIONS = auto()   # Hold pattern

    # Emergency
    EMERGENCY_DECLARATION = auto()  # Mayday/Pan-Pan
    EMERGENCY_RESPONSE = auto()     # ATC emergency handling

    # Airport operations
    GATE_ASSIGNMENT = auto()
    RUNWAY_ASSIGNMENT = auto()
    GROUND_STOP = auto()
    GDP_NOTIFICATION = auto()       # Ground delay program
    DELAY_PROPAGATION = auto()      # Cascading delay notice


# =============================================================================
# Message Patterns
# =============================================================================

@dataclass
class MessagePattern:
    """
    Defines a communication pattern between agents.

    Patterns:
    - ONE_WAY: Fire and forget
    - REQUEST_RESPONSE: Expect reply
    - SUBSCRIBE: Ongoing updates
    """

    pattern_type: str  # "one_way", "request_response", "subscribe"
    timeout_seconds: float = 30.0
    max_retries: int = 3
    requires_ack: bool = False


# Standard patterns
PATTERNS = {
    "clearance": MessagePattern(
        pattern_type="request_response",
        timeout_seconds=10.0,
        max_retries=2,
        requires_ack=True,
    ),
    "advisory": MessagePattern(
        pattern_type="one_way",
        timeout_seconds=0,
        max_retries=0,
        requires_ack=False,
    ),
    "handoff": MessagePattern(
        pattern_type="request_response",
        timeout_seconds=30.0,
        max_retries=3,
        requires_ack=True,
    ),
    "delay_notification": MessagePattern(
        pattern_type="one_way",
        timeout_seconds=0,
        max_retries=0,
        requires_ack=False,
    ),
}


# =============================================================================
# Message Content Structures
# =============================================================================

@dataclass
class ClearanceContent:
    """Content for clearance messages."""

    clearance_type: str              # DEPARTURE, ENROUTE, APPROACH, LANDING, TAXI
    instructions: List[str] = field(default_factory=list)
    altitude: Optional[int] = None   # feet
    heading: Optional[int] = None    # degrees
    speed: Optional[int] = None      # knots
    route: Optional[str] = None      # Route string
    restrictions: List[str] = field(default_factory=list)
    void_time: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for message content."""
        return {
            "clearance_type": self.clearance_type,
            "instructions": self.instructions,
            "altitude": self.altitude,
            "heading": self.heading,
            "speed": self.speed,
            "route": self.route,
            "restrictions": self.restrictions,
            "void_time": self.void_time.isoformat() if self.void_time else None,
        }


@dataclass
class ReadbackContent:
    """Content for readback messages."""

    original_message_id: str
    readback_text: str
    is_correct: bool = True
    corrections: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_message_id": self.original_message_id,
            "readback_text": self.readback_text,
            "is_correct": self.is_correct,
            "corrections": self.corrections,
        }


@dataclass
class HandoffContent:
    """Content for handoff messages."""

    aircraft_id: str
    callsign: str
    from_facility: str
    to_facility: str
    from_frequency: str
    to_frequency: str
    current_altitude: int
    current_heading: int
    current_speed: int
    remarks: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aircraft_id": self.aircraft_id,
            "callsign": self.callsign,
            "from_facility": self.from_facility,
            "to_facility": self.to_facility,
            "from_frequency": self.from_frequency,
            "to_frequency": self.to_frequency,
            "current_altitude": self.current_altitude,
            "current_heading": self.current_heading,
            "current_speed": self.current_speed,
            "remarks": self.remarks,
        }


@dataclass
class DelayNotificationContent:
    """Content for delay propagation messages."""

    flight_id: str
    callsign: str
    origin: str
    destination: str
    delay_minutes: int
    delay_reason: str
    propagated_from: Optional[str] = None  # Source flight causing delay
    estimated_departure: Optional[datetime] = None
    estimated_arrival: Optional[datetime] = None
    affected_connections: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flight_id": self.flight_id,
            "callsign": self.callsign,
            "origin": self.origin,
            "destination": self.destination,
            "delay_minutes": self.delay_minutes,
            "delay_reason": self.delay_reason,
            "propagated_from": self.propagated_from,
            "estimated_departure": (
                self.estimated_departure.isoformat()
                if self.estimated_departure else None
            ),
            "estimated_arrival": (
                self.estimated_arrival.isoformat()
                if self.estimated_arrival else None
            ),
            "affected_connections": self.affected_connections,
        }


@dataclass
class GateAssignmentContent:
    """Content for gate assignment messages."""

    flight_id: str
    callsign: str
    gate: str
    terminal: str
    expected_arrival: datetime
    taxi_route: List[str] = field(default_factory=list)
    ground_services_ready_time: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flight_id": self.flight_id,
            "callsign": self.callsign,
            "gate": self.gate,
            "terminal": self.terminal,
            "expected_arrival": self.expected_arrival.isoformat(),
            "taxi_route": self.taxi_route,
            "ground_services_ready_time": (
                self.ground_services_ready_time.isoformat()
                if self.ground_services_ready_time else None
            ),
        }


@dataclass
class EmergencyDeclarationContent:
    """Content for emergency declaration messages (pilot to ATC)."""

    callsign: str
    severity: str              # "MAYDAY" or "PAN_PAN"
    nature: str                # Nature of emergency
    souls_on_board: int = 0
    fuel_remaining_minutes: float = 0.0
    fuel_remaining_lbs: float = 0.0
    current_altitude: int = 0
    current_heading: int = 0
    pilot_intentions: str = ""
    hazmat_on_board: bool = False
    hazmat_description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "callsign": self.callsign,
            "severity": self.severity,
            "nature": self.nature,
            "souls_on_board": self.souls_on_board,
            "fuel_remaining_minutes": self.fuel_remaining_minutes,
            "fuel_remaining_lbs": self.fuel_remaining_lbs,
            "current_altitude": self.current_altitude,
            "current_heading": self.current_heading,
            "pilot_intentions": self.pilot_intentions,
            "hazmat_on_board": self.hazmat_on_board,
            "hazmat_description": self.hazmat_description,
        }


@dataclass
class EmergencyResponseContent:
    """Content for emergency response messages (ATC to pilot)."""

    callsign: str
    response_type: str         # "ACKNOWLEDGE", "VECTORS", "APPROACH", "LANDING"
    squawk: str = "7700"
    heading: Optional[int] = None
    altitude: Optional[int] = None
    runway: Optional[str] = None
    approach: Optional[str] = None
    frequency: Optional[str] = None
    emergency_services_status: str = ""  # "NOTIFIED", "STANDING_BY", "EN_ROUTE"
    special_instructions: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "callsign": self.callsign,
            "response_type": self.response_type,
            "squawk": self.squawk,
            "heading": self.heading,
            "altitude": self.altitude,
            "runway": self.runway,
            "approach": self.approach,
            "frequency": self.frequency,
            "emergency_services_status": self.emergency_services_status,
            "special_instructions": self.special_instructions,
        }


@dataclass
class SoulsFuelReportContent:
    """Content for souls/fuel report (pilot response to ATC request)."""

    callsign: str
    souls_on_board: int
    fuel_remaining_minutes: float = 0.0
    fuel_remaining_lbs: float = 0.0
    injuries: int = 0
    hazmat_on_board: bool = False
    hazmat_description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "callsign": self.callsign,
            "souls_on_board": self.souls_on_board,
            "fuel_remaining_minutes": self.fuel_remaining_minutes,
            "fuel_remaining_lbs": self.fuel_remaining_lbs,
            "injuries": self.injuries,
            "hazmat_on_board": self.hazmat_on_board,
            "hazmat_description": self.hazmat_description,
        }


# =============================================================================
# Message Builder
# =============================================================================

class MessageBuilder:
    """
    Fluent builder for constructing agent messages.

    Usage:
        message = (MessageBuilder()
            .from_agent("CTRL_001")
            .to_agent("PILOT_DAL123")
            .type(MessageType.CLEARANCE)
            .content(clearance_content.to_dict())
            .priority(5)
            .require_ack()
            .build())
    """

    def __init__(self):
        self._sender_id = ""
        self._receiver_id = ""
        self._message_type = MessageType.INFORM
        self._content: Dict[str, Any] = {}
        self._priority = 0
        self._requires_ack = False
        self._in_reply_to: Optional[str] = None

    def from_agent(self, agent_id: str) -> "MessageBuilder":
        """Set sender agent ID."""
        self._sender_id = agent_id
        return self

    def to_agent(self, agent_id: str) -> "MessageBuilder":
        """Set receiver agent ID."""
        self._receiver_id = agent_id
        return self

    def type(self, message_type: MessageType) -> "MessageBuilder":
        """Set message type."""
        self._message_type = message_type
        return self

    def content(self, content: Dict[str, Any]) -> "MessageBuilder":
        """Set message content."""
        self._content = content
        return self

    def priority(self, priority: int) -> "MessageBuilder":
        """Set message priority."""
        self._priority = priority
        return self

    def require_ack(self) -> "MessageBuilder":
        """Mark message as requiring acknowledgment."""
        self._requires_ack = True
        return self

    def in_reply_to(self, message_id: str) -> "MessageBuilder":
        """Set this as a reply to another message."""
        self._in_reply_to = message_id
        return self

    def build(self) -> AgentMessage:
        """Build the message."""
        return AgentMessage(
            sender_id=self._sender_id,
            receiver_id=self._receiver_id,
            message_type=self._message_type,
            content=self._content,
            priority=self._priority,
            requires_ack=self._requires_ack,
            in_reply_to=self._in_reply_to,
        )


# =============================================================================
# Conversation Tracker
# =============================================================================

@dataclass
class Conversation:
    """
    Tracks a multi-message conversation between agents.

    Used for request-response patterns and ongoing dialogues.
    """

    id: str = field(default_factory=lambda: str(uuid4()))
    participants: Set[str] = field(default_factory=set)
    messages: List[AgentMessage] = field(default_factory=list)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    is_complete: bool = False
    pattern: MessagePattern = field(default_factory=lambda: PATTERNS["advisory"])

    def add_message(self, message: AgentMessage) -> None:
        """Add a message to the conversation."""
        self.messages.append(message)
        self.participants.add(message.sender_id)
        if message.receiver_id:
            self.participants.add(message.receiver_id)

    @property
    def last_message(self) -> Optional[AgentMessage]:
        """Get the most recent message."""
        return self.messages[-1] if self.messages else None

    @property
    def message_count(self) -> int:
        """Get total messages in conversation."""
        return len(self.messages)

    def is_timed_out(self) -> bool:
        """Check if conversation has timed out."""
        if self.is_complete:
            return False
        elapsed = (datetime.now(timezone.utc) - self.started_at).total_seconds()
        return elapsed > self.pattern.timeout_seconds


class ConversationTracker:
    """
    Tracks ongoing conversations between agents.

    Useful for:
    - Request-response correlation
    - Handoff procedures
    - Multi-step clearance processes
    """

    def __init__(self):
        self._conversations: Dict[str, Conversation] = {}
        self._message_to_conversation: Dict[str, str] = {}

    def start_conversation(
        self,
        initial_message: AgentMessage,
        pattern_name: str = "advisory",
    ) -> Conversation:
        """Start a new conversation."""
        pattern = PATTERNS.get(pattern_name, PATTERNS["advisory"])
        conversation = Conversation(pattern=pattern)
        conversation.add_message(initial_message)

        self._conversations[conversation.id] = conversation
        self._message_to_conversation[initial_message.id] = conversation.id

        return conversation

    def add_to_conversation(
        self,
        conversation_id: str,
        message: AgentMessage,
    ) -> Optional[Conversation]:
        """Add a message to an existing conversation."""
        conversation = self._conversations.get(conversation_id)
        if not conversation:
            return None

        conversation.add_message(message)
        self._message_to_conversation[message.id] = conversation_id
        return conversation

    def get_conversation(self, conversation_id: str) -> Optional[Conversation]:
        """Get a conversation by ID."""
        return self._conversations.get(conversation_id)

    def get_conversation_for_message(
        self,
        message_id: str,
    ) -> Optional[Conversation]:
        """Get the conversation containing a message."""
        conv_id = self._message_to_conversation.get(message_id)
        return self._conversations.get(conv_id) if conv_id else None

    def complete_conversation(self, conversation_id: str) -> None:
        """Mark a conversation as complete."""
        conversation = self._conversations.get(conversation_id)
        if conversation:
            conversation.is_complete = True

    def cleanup_timed_out(self) -> int:
        """Remove timed-out conversations. Returns count removed."""
        timed_out = [
            conv_id for conv_id, conv in self._conversations.items()
            if conv.is_timed_out()
        ]
        for conv_id in timed_out:
            conv = self._conversations.pop(conv_id)
            for msg in conv.messages:
                self._message_to_conversation.pop(msg.id, None)
        return len(timed_out)


# =============================================================================
# Message Filters
# =============================================================================

class MessageFilter:
    """
    Filter for selecting messages.

    Usage:
        filter = (MessageFilter()
            .from_type(AgentType.CONTROLLER)
            .message_type(MessageType.CLEARANCE)
            .since(five_mins_ago))

        matching = filter.apply(messages)
    """

    def __init__(self):
        self._sender_ids: Optional[Set[str]] = None
        self._receiver_ids: Optional[Set[str]] = None
        self._message_types: Optional[Set[MessageType]] = None
        self._since: Optional[datetime] = None
        self._until: Optional[datetime] = None
        self._priority_min: Optional[int] = None

    def from_agents(self, agent_ids: List[str]) -> "MessageFilter":
        """Filter by sender agent IDs."""
        self._sender_ids = set(agent_ids)
        return self

    def to_agents(self, agent_ids: List[str]) -> "MessageFilter":
        """Filter by receiver agent IDs."""
        self._receiver_ids = set(agent_ids)
        return self

    def message_types(self, types: List[MessageType]) -> "MessageFilter":
        """Filter by message types."""
        self._message_types = set(types)
        return self

    def since(self, timestamp: datetime) -> "MessageFilter":
        """Filter messages since timestamp."""
        self._since = timestamp
        return self

    def until(self, timestamp: datetime) -> "MessageFilter":
        """Filter messages until timestamp."""
        self._until = timestamp
        return self

    def min_priority(self, priority: int) -> "MessageFilter":
        """Filter by minimum priority."""
        self._priority_min = priority
        return self

    def matches(self, message: AgentMessage) -> bool:
        """Check if a message matches the filter."""
        if self._sender_ids and message.sender_id not in self._sender_ids:
            return False
        if self._receiver_ids and message.receiver_id not in self._receiver_ids:
            return False
        if self._message_types and message.message_type not in self._message_types:
            return False
        if self._since and message.timestamp < self._since:
            return False
        if self._until and message.timestamp > self._until:
            return False
        if self._priority_min and message.priority < self._priority_min:
            return False
        return True

    def apply(self, messages: List[AgentMessage]) -> List[AgentMessage]:
        """Apply filter to a list of messages."""
        return [msg for msg in messages if self.matches(msg)]


# =============================================================================
# Convenience Functions
# =============================================================================

def create_clearance_message(
    controller_id: str,
    pilot_id: str,
    clearance: ClearanceContent,
) -> AgentMessage:
    """Create a clearance message from controller to pilot."""
    return (MessageBuilder()
        .from_agent(controller_id)
        .to_agent(pilot_id)
        .type(MessageType.CLEARANCE)
        .content(clearance.to_dict())
        .require_ack()
        .build())


def create_readback_message(
    pilot_id: str,
    controller_id: str,
    readback: ReadbackContent,
) -> AgentMessage:
    """Create a readback message from pilot to controller."""
    return (MessageBuilder()
        .from_agent(pilot_id)
        .to_agent(controller_id)
        .type(MessageType.READBACK)
        .content(readback.to_dict())
        .in_reply_to(readback.original_message_id)
        .build())


def create_handoff_message(
    from_controller_id: str,
    to_controller_id: str,
    handoff: HandoffContent,
) -> AgentMessage:
    """Create a handoff request message."""
    return (MessageBuilder()
        .from_agent(from_controller_id)
        .to_agent(to_controller_id)
        .type(MessageType.HANDOFF)
        .content(handoff.to_dict())
        .priority(5)
        .require_ack()
        .build())


def create_delay_notification(
    airport_id: str,
    receiver_id: str,
    delay: DelayNotificationContent,
) -> AgentMessage:
    """Create a delay notification message."""
    return (MessageBuilder()
        .from_agent(airport_id)
        .to_agent(receiver_id)
        .type(MessageType.INFORM)
        .content({
            "notification_type": "DELAY",
            **delay.to_dict(),
        })
        .build())


def create_gate_assignment_message(
    airport_id: str,
    pilot_id: str,
    assignment: GateAssignmentContent,
) -> AgentMessage:
    """Create a gate assignment message."""
    return (MessageBuilder()
        .from_agent(airport_id)
        .to_agent(pilot_id)
        .type(MessageType.INFORM)
        .content({
            "notification_type": "GATE_ASSIGNMENT",
            **assignment.to_dict(),
        })
        .build())


def create_emergency_declaration_message(
    pilot_id: str,
    controller_id: str,
    declaration: EmergencyDeclarationContent,
) -> AgentMessage:
    """
    Create an emergency declaration message from pilot to ATC.

    This is the initial MAYDAY/PAN PAN transmission.
    """
    return (MessageBuilder()
        .from_agent(pilot_id)
        .to_agent(controller_id)
        .type(MessageType.REQUEST)  # Emergency is a request for priority handling
        .content({
            "message_type": "EMERGENCY_DECLARATION",
            **declaration.to_dict(),
        })
        .priority(10)  # Highest priority
        .require_ack()
        .build())


def create_emergency_response_message(
    controller_id: str,
    pilot_id: str,
    response: EmergencyResponseContent,
) -> AgentMessage:
    """
    Create an emergency response message from ATC to pilot.

    This includes acknowledgment, vectors, and clearances.
    """
    return (MessageBuilder()
        .from_agent(controller_id)
        .to_agent(pilot_id)
        .type(MessageType.CONFIRM)
        .content({
            "message_type": "EMERGENCY_RESPONSE",
            **response.to_dict(),
        })
        .priority(10)
        .require_ack()
        .build())


def create_souls_fuel_report_message(
    pilot_id: str,
    controller_id: str,
    report: SoulsFuelReportContent,
    in_reply_to: Optional[str] = None,
) -> AgentMessage:
    """
    Create a souls/fuel report message from pilot to ATC.

    This is the response to ATC's request for souls and fuel information.
    """
    builder = (MessageBuilder()
        .from_agent(pilot_id)
        .to_agent(controller_id)
        .type(MessageType.INFORM)
        .content({
            "message_type": "SOULS_FUEL_REPORT",
            **report.to_dict(),
        })
        .priority(9))

    if in_reply_to:
        builder.in_reply_to(in_reply_to)

    return builder.build()


# Emergency communication pattern
PATTERNS["emergency"] = MessagePattern(
    pattern_type="request_response",
    timeout_seconds=5.0,      # Quick response expected
    max_retries=3,
    requires_ack=True,
)
