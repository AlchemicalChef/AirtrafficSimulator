"""
Reliability Program Management.

Tracks system reliability per 14 CFR 121 Appendix H.

References:
- 14 CFR 121 Appendix H: Continuous Airworthiness Maintenance Program
- AC 120-17A: Maintenance Control by Reliability Methods
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, List


@dataclass
class ReliabilityEvent:
    """A reliability event (failure, delay, etc.)."""

    system: str
    event_type: str  # "failure", "delay", "unscheduled_removal", etc.
    date: datetime
    description: str = ""
    corrective_action: str = ""
    flight_hours: Optional[float] = None
    cycles: Optional[int] = None


class ReliabilityProgram:
    """
    Reliability program per 14 CFR 121 Appendix H.

    Tracks system performance and calculates failure rates
    for reliability-centered maintenance decisions.
    """

    def __init__(self):
        """Initialize the reliability program."""
        self._events: List[ReliabilityEvent] = []
        self._system_flight_hours: dict[str, float] = {}
        self._alert_levels: dict[str, float] = {}

    def record_event(
        self,
        system: str,
        event_type: str,
        date: datetime,
        description: str = "",
        corrective_action: str = "",
        flight_hours: Optional[float] = None,
        cycles: Optional[int] = None,
    ) -> ReliabilityEvent:
        """
        Record a reliability event.

        Args:
            system: System name (e.g., "hydraulic", "avionics")
            event_type: Event type (e.g., "failure", "delay")
            date: Date of event
            description: Event description
            corrective_action: Corrective action taken
            flight_hours: Flight hours at time of event
            cycles: Flight cycles at time of event

        Returns:
            The recorded event
        """
        event = ReliabilityEvent(
            system=system,
            event_type=event_type,
            date=date,
            description=description,
            corrective_action=corrective_action,
            flight_hours=flight_hours,
            cycles=cycles,
        )
        self._events.append(event)
        return event

    def calculate_failure_rate(
        self,
        system: str,
        months: int = 12,
        event_type: str = "failure",
    ) -> float:
        """
        Calculate failure rate for a system.

        Args:
            system: System name
            months: Period to calculate over
            event_type: Type of events to count

        Returns:
            Failure rate (events per period)
        """
        from datetime import timezone as tz
        cutoff = datetime.now(tz.utc) - timedelta(days=months * 30)

        events = []
        for e in self._events:
            if e.system != system or e.event_type != event_type:
                continue
            # Handle timezone comparison
            event_date = e.date
            if event_date.tzinfo is None:
                event_date = event_date.replace(tzinfo=tz.utc)
            if event_date >= cutoff:
                events.append(e)

        return float(len(events))

    def get_events(
        self,
        system: Optional[str] = None,
        event_type: Optional[str] = None,
        since: Optional[datetime] = None,
    ) -> List[ReliabilityEvent]:
        """
        Get reliability events matching criteria.

        Args:
            system: Filter by system (optional)
            event_type: Filter by event type (optional)
            since: Filter events after this date (optional)

        Returns:
            List of matching events
        """
        events = self._events

        if system:
            events = [e for e in events if e.system == system]
        if event_type:
            events = [e for e in events if e.event_type == event_type]
        if since:
            events = [e for e in events if e.date >= since]

        return events

    def set_alert_level(self, system: str, threshold: float) -> None:
        """
        Set alert level threshold for a system.

        Args:
            system: System name
            threshold: Alert threshold (failure rate)
        """
        self._alert_levels[system] = threshold

    def check_alerts(self, months: int = 12) -> List[str]:
        """
        Check which systems exceed their alert levels.

        Args:
            months: Period to check

        Returns:
            List of systems exceeding alert levels
        """
        alerts = []
        for system, threshold in self._alert_levels.items():
            rate = self.calculate_failure_rate(system, months)
            if rate > threshold:
                alerts.append(system)
        return alerts

    def get_system_summary(self, system: str, months: int = 12) -> dict:
        """
        Get summary statistics for a system.

        Args:
            system: System name
            months: Period to summarize

        Returns:
            Summary dictionary
        """
        failure_rate = self.calculate_failure_rate(system, months, "failure")
        delay_rate = self.calculate_failure_rate(system, months, "delay")
        removal_rate = self.calculate_failure_rate(
            system, months, "unscheduled_removal"
        )

        return {
            "system": system,
            "period_months": months,
            "failure_rate": failure_rate,
            "delay_rate": delay_rate,
            "removal_rate": removal_rate,
            "total_events": int(failure_rate + delay_rate + removal_rate),
        }
