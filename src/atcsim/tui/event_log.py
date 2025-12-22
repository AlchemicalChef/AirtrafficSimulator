"""
Event log component for TUI display.

Displays a scrolling log of simulation events with color coding.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from rich.text import Text
from rich.panel import Panel

from atcsim.tui.config import EVENT_COLORS


@dataclass
class EventLogEntry:
    """A single event log entry."""

    timestamp: datetime
    category: str  # SAFETY, CLEARANCE, WEATHER, CREW, SYSTEM, FLIGHT
    severity: str  # INFO, WARNING, CRITICAL
    message: str
    callsign: Optional[str] = None

    def format_time(self) -> str:
        """Format timestamp for display."""
        return self.timestamp.strftime("%H:%M:%S")

    def get_style(self) -> str:
        """Get the Rich style for this entry."""
        category_colors = EVENT_COLORS.get(self.category, EVENT_COLORS['SYSTEM'])
        return category_colors.get(self.severity, 'dim')


class EventLog:
    """
    Scrolling event log for TUI display.

    Maintains a fixed-size buffer of recent events and renders them
    with color coding based on category and severity.
    """

    def __init__(self, max_entries: int = 100):
        """
        Initialize the event log.

        Args:
            max_entries: Maximum number of entries to keep in buffer
        """
        self._entries: deque[EventLogEntry] = deque(maxlen=max_entries)
        self._max_entries = max_entries

    def add(self, entry: EventLogEntry) -> None:
        """
        Add a new entry to the log.

        Args:
            entry: The event log entry to add
        """
        self._entries.append(entry)

    def add_event(
        self,
        message: str,
        category: str = "SYSTEM",
        severity: str = "INFO",
        callsign: Optional[str] = None,
        timestamp: Optional[datetime] = None,
    ) -> None:
        """
        Convenience method to add an event.

        Args:
            message: Event message text
            category: Event category (SAFETY, CLEARANCE, WEATHER, CREW, SYSTEM, FLIGHT)
            severity: Event severity (INFO, WARNING, CRITICAL)
            callsign: Optional aircraft callsign
            timestamp: Optional timestamp (defaults to now)
        """
        entry = EventLogEntry(
            timestamp=timestamp or datetime.now(),
            category=category,
            severity=severity,
            message=message,
            callsign=callsign,
        )
        self.add(entry)

    def add_safety_event(
        self,
        message: str,
        severity: str = "WARNING",
        callsign: Optional[str] = None,
    ) -> None:
        """Add a safety-related event."""
        self.add_event(message, "SAFETY", severity, callsign)

    def add_clearance_event(
        self,
        message: str,
        callsign: Optional[str] = None,
    ) -> None:
        """Add a clearance event."""
        self.add_event(message, "CLEARANCE", "INFO", callsign)

    def add_weather_event(
        self,
        message: str,
        severity: str = "WARNING",
    ) -> None:
        """Add a weather event."""
        self.add_event(message, "WEATHER", severity)

    def add_flight_event(
        self,
        message: str,
        callsign: Optional[str] = None,
        severity: str = "INFO",
    ) -> None:
        """Add a flight lifecycle event."""
        self.add_event(message, "FLIGHT", severity, callsign)

    def clear(self) -> None:
        """Clear all entries."""
        self._entries.clear()

    @property
    def entries(self) -> list[EventLogEntry]:
        """Get all entries as a list (oldest first)."""
        return list(self._entries)

    @property
    def entry_count(self) -> int:
        """Get the number of entries."""
        return len(self._entries)

    def render(self, height: int = 6, width: Optional[int] = None) -> Panel:
        """
        Render the event log as a Rich Panel.

        Args:
            height: Number of lines to display
            width: Optional width limit for text wrapping

        Returns:
            Rich Panel containing the log
        """
        text = Text()

        # Get the most recent entries that fit
        entries_to_show = list(self._entries)[-height:]

        for i, entry in enumerate(entries_to_show):
            # Format: [HH:MM:SS] Message
            time_str = f"[{entry.format_time()}]"
            style = entry.get_style()

            # Add callsign if present
            if entry.callsign:
                line = f"{time_str} {entry.callsign}: {entry.message}"
            else:
                line = f"{time_str} {entry.message}"

            # Truncate if width specified
            if width and len(line) > width - 4:  # Account for panel border
                line = line[:width - 7] + "..."

            text.append(line, style=style)

            # Add newline except for last entry
            if i < len(entries_to_show) - 1:
                text.append('\n')

        # Pad with empty lines if fewer entries than height
        empty_lines = height - len(entries_to_show)
        for _ in range(empty_lines):
            text.append('\n')

        return Panel(
            text,
            title="Event Log",
            border_style="yellow",
            padding=(0, 1),
        )

    def render_text(self, height: int = 6) -> Text:
        """
        Render just the Text content without Panel wrapper.

        Args:
            height: Number of lines to display

        Returns:
            Rich Text with formatted entries
        """
        text = Text()
        entries_to_show = list(self._entries)[-height:]

        for i, entry in enumerate(entries_to_show):
            time_str = f"[{entry.format_time()}]"
            style = entry.get_style()

            if entry.callsign:
                line = f"{time_str} {entry.callsign}: {entry.message}"
            else:
                line = f"{time_str} {entry.message}"

            text.append(line, style=style)

            if i < len(entries_to_show) - 1:
                text.append('\n')

        return text


class SimulationEventAdapter:
    """
    Adapter to convert simulation events to EventLog entries.

    Subscribes to the simulation EventBus and populates the EventLog.
    """

    def __init__(self, event_log: EventLog):
        """
        Initialize the adapter.

        Args:
            event_log: The EventLog to populate
        """
        self.event_log = event_log

    def on_flight_event(self, event_type: str, callsign: str, details: str = "") -> None:
        """Handle a flight lifecycle event."""
        message = f"{event_type}"
        if details:
            message = f"{event_type}: {details}"

        # Determine severity based on event type
        severity = "INFO"
        if "EMERGENCY" in event_type or "TCAS_RA" in event_type:
            severity = "CRITICAL"
        elif "WARNING" in event_type or "CONFLICT" in event_type:
            severity = "WARNING"

        self.event_log.add_flight_event(message, callsign, severity)

    def on_clearance_event(self, callsign: str, clearance_type: str, details: str = "") -> None:
        """Handle a clearance event."""
        message = f"Cleared {clearance_type}"
        if details:
            message = f"{message} {details}"
        self.event_log.add_clearance_event(message, callsign)

    def on_safety_event(self, event_type: str, callsigns: list[str], details: str = "") -> None:
        """Handle a safety event."""
        callsign_str = ", ".join(callsigns) if callsigns else "N/A"
        message = f"{event_type}"
        if details:
            message = f"{message}: {details}"

        severity = "CRITICAL" if "RA" in event_type or "VIOLATION" in event_type else "WARNING"
        self.event_log.add_safety_event(message, severity, callsign_str)

    def on_weather_event(self, event_type: str, details: str = "") -> None:
        """Handle a weather event."""
        message = f"{event_type}"
        if details:
            message = f"{message}: {details}"

        severity = "CRITICAL" if "SEVERE" in event_type else "WARNING"
        self.event_log.add_weather_event(message, severity)

    def on_system_event(self, message: str, severity: str = "INFO") -> None:
        """Handle a system event."""
        self.event_log.add_event(message, "SYSTEM", severity)

    def on_gate_reassignment(
        self, callsign: str, old_gate: str, new_gate: str, airport: str
    ) -> None:
        """Handle a gate reassignment event."""
        message = f"Gate change {old_gate}→{new_gate} at {airport}"
        self.event_log.add_flight_event(message, callsign, "INFO")
