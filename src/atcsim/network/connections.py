"""
Connection Management and MCT Enforcement.

Enforces Minimum Connection Time (MCT) rules and tracks passenger
connections, missed connections, and rebooking.

Gap Addressed:
    - Previously: Connections assumed successful if time existed
    - Now: Strict MCT enforcement with missed connection tracking

MCT Components:
    - Terminal transfer time
    - Security re-screening (if applicable)
    - Immigration/customs (international)
    - Gate distance/walking time
    - Buffer for delays
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from enum import Enum, auto
from typing import Dict, List, Optional, Any, Set, Tuple
from uuid import uuid4
from collections import defaultdict

logger = logging.getLogger(__name__)


class ConnectionType(Enum):
    """Types of passenger connections."""

    DOMESTIC_DOMESTIC = auto()      # Domestic to domestic
    DOMESTIC_INTERNATIONAL = auto() # Domestic to international
    INTERNATIONAL_DOMESTIC = auto() # International to domestic (customs)
    INTERNATIONAL_INTERNATIONAL = auto()  # International to international
    ONLINE = auto()                 # Same airline
    INTERLINE = auto()              # Different airlines
    CODESHARE = auto()              # Codeshare partner


class ConnectionStatus(Enum):
    """Status of a connection attempt."""

    PENDING = auto()        # Connection not yet attempted
    PROTECTED = auto()      # Sufficient time, connection protected
    AT_RISK = auto()        # Connection time tight, at risk
    MISCONNECT = auto()     # Connection missed
    COMPLETED = auto()      # Passenger successfully connected
    REBOOKED = auto()       # Passenger rebooked on alternate


class MisconnectReason(Enum):
    """Reason for missed connection."""

    INSUFFICIENT_TIME = auto()      # Not enough time between flights
    INBOUND_DELAY = auto()          # Inbound flight delayed
    OUTBOUND_EARLY = auto()         # Outbound departed early
    GATE_DISTANCE = auto()          # Gates too far apart
    SECURITY_QUEUE = auto()         # Security re-screening delay
    CUSTOMS_DELAY = auto()          # Customs/immigration delay
    BAGGAGE_TRANSFER = auto()       # Bags didn't make connection
    TERMINAL_CHANGE = auto()        # Terminal change required
    PASSENGER_ERROR = auto()        # Passenger missed connection (their fault)


@dataclass
class MCTRule:
    """
    Minimum Connection Time rule for an airport.

    MCT varies based on:
    - Connection type (domestic/international)
    - Terminal configuration
    - Whether interline or online
    - Time of day
    """

    airport_icao: str
    connection_type: ConnectionType
    mct_minutes: int
    terminal_specific: Dict[Tuple[str, str], int] = field(default_factory=dict)
    interline_additional: int = 15  # Extra time for interline connections
    peak_hour_buffer: int = 10      # Additional buffer during peak hours
    notes: str = ""


@dataclass
class PassengerConnection:
    """
    A single passenger connection between flights.

    Tracks the connection details, timing, and status.
    """

    id: str = field(default_factory=lambda: str(uuid4()))

    # Flight details
    inbound_flight_id: str = ""
    outbound_flight_id: str = ""
    inbound_callsign: str = ""
    outbound_callsign: str = ""

    # Airport and terminal
    connection_airport: str = ""
    inbound_terminal: str = ""
    outbound_terminal: str = ""
    inbound_gate: str = ""
    outbound_gate: str = ""

    # Timing
    scheduled_arrival: Optional[datetime] = None
    actual_arrival: Optional[datetime] = None
    scheduled_departure: Optional[datetime] = None
    actual_departure: Optional[datetime] = None

    # Connection details
    connection_type: ConnectionType = ConnectionType.DOMESTIC_DOMESTIC
    is_interline: bool = False
    passenger_count: int = 1

    # Status
    status: ConnectionStatus = ConnectionStatus.PENDING
    misconnect_reason: Optional[MisconnectReason] = None

    # MCT
    required_mct_minutes: int = 60
    available_connection_time: int = 0  # Calculated actual time

    # Passenger details
    passenger_names: List[str] = field(default_factory=list)
    has_checked_bags: bool = False
    needs_wheelchair: bool = False
    unaccompanied_minor: bool = False

    @property
    def scheduled_connection_time(self) -> int:
        """Scheduled connection time in minutes."""
        if self.scheduled_arrival and self.scheduled_departure:
            delta = self.scheduled_departure - self.scheduled_arrival
            return int(delta.total_seconds() / 60)
        return 0

    @property
    def is_legal_connection(self) -> bool:
        """Check if scheduled connection time meets MCT."""
        return self.scheduled_connection_time >= self.required_mct_minutes

    @property
    def buffer_minutes(self) -> int:
        """Buffer time beyond MCT."""
        return self.available_connection_time - self.required_mct_minutes


@dataclass
class MissedConnection:
    """Record of a missed connection."""

    id: str = field(default_factory=lambda: str(uuid4()))
    connection_id: str = ""
    inbound_flight_id: str = ""
    outbound_flight_id: str = ""
    connection_airport: str = ""
    passenger_count: int = 1
    reason: MisconnectReason = MisconnectReason.INSUFFICIENT_TIME
    time_short_minutes: int = 0  # How many minutes short
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Rebooking
    is_rebooked: bool = False
    rebook_flight_id: Optional[str] = None
    rebook_delay_minutes: int = 0  # Total delay to final destination


@dataclass
class ConnectionAnalytics:
    """Analytics for connection performance."""

    total_connections: int = 0
    successful_connections: int = 0
    missed_connections: int = 0
    at_risk_connections: int = 0
    rebooked_connections: int = 0
    total_passengers_affected: int = 0
    avg_connection_buffer_minutes: float = 0.0
    misconnect_rate: float = 0.0


# =============================================================================
# MCT Database
# =============================================================================

class MCTDatabase:
    """
    Database of Minimum Connection Time rules by airport.

    Contains industry-standard MCT values and airport-specific rules.
    """

    def __init__(self):
        """Initialize with default MCT values."""
        self._rules: Dict[str, Dict[ConnectionType, MCTRule]] = {}
        self._load_default_rules()

    def _load_default_rules(self) -> None:
        """Load default MCT rules for major airports."""
        # Default MCT rules (simplified - real values vary significantly)
        default_rules = [
            # Major US hubs
            ("KJFK", ConnectionType.DOMESTIC_DOMESTIC, 60),
            ("KJFK", ConnectionType.DOMESTIC_INTERNATIONAL, 90),
            ("KJFK", ConnectionType.INTERNATIONAL_DOMESTIC, 120),
            ("KJFK", ConnectionType.INTERNATIONAL_INTERNATIONAL, 90),

            ("KLAX", ConnectionType.DOMESTIC_DOMESTIC, 75),
            ("KLAX", ConnectionType.DOMESTIC_INTERNATIONAL, 90),
            ("KLAX", ConnectionType.INTERNATIONAL_DOMESTIC, 120),

            ("KORD", ConnectionType.DOMESTIC_DOMESTIC, 60),
            ("KORD", ConnectionType.DOMESTIC_INTERNATIONAL, 90),
            ("KORD", ConnectionType.INTERNATIONAL_DOMESTIC, 105),

            ("KDFW", ConnectionType.DOMESTIC_DOMESTIC, 45),
            ("KDFW", ConnectionType.DOMESTIC_INTERNATIONAL, 75),
            ("KDFW", ConnectionType.INTERNATIONAL_DOMESTIC, 90),

            ("KATL", ConnectionType.DOMESTIC_DOMESTIC, 45),
            ("KATL", ConnectionType.DOMESTIC_INTERNATIONAL, 75),
            ("KATL", ConnectionType.INTERNATIONAL_DOMESTIC, 90),

            ("KDEN", ConnectionType.DOMESTIC_DOMESTIC, 60),
            ("KDEN", ConnectionType.DOMESTIC_INTERNATIONAL, 90),

            ("KSFO", ConnectionType.DOMESTIC_DOMESTIC, 60),
            ("KSFO", ConnectionType.INTERNATIONAL_DOMESTIC, 120),
        ]

        for airport, conn_type, mct in default_rules:
            self.add_rule(MCTRule(
                airport_icao=airport,
                connection_type=conn_type,
                mct_minutes=mct,
            ))

    def add_rule(self, rule: MCTRule) -> None:
        """Add an MCT rule."""
        if rule.airport_icao not in self._rules:
            self._rules[rule.airport_icao] = {}
        self._rules[rule.airport_icao][rule.connection_type] = rule

    def get_mct(
        self,
        airport: str,
        connection_type: ConnectionType,
        is_interline: bool = False,
        is_peak_hour: bool = False,
        inbound_terminal: str = "",
        outbound_terminal: str = "",
    ) -> int:
        """
        Get MCT for a specific connection.

        Args:
            airport: Airport ICAO code
            connection_type: Type of connection
            is_interline: True if different airlines
            is_peak_hour: True if during peak hours
            inbound_terminal: Arriving terminal (for terminal-specific MCT)
            outbound_terminal: Departing terminal

        Returns:
            MCT in minutes
        """
        # Get base rule
        airport_rules = self._rules.get(airport, {})
        rule = airport_rules.get(connection_type)

        if not rule:
            # Fall back to default based on connection type
            defaults = {
                ConnectionType.DOMESTIC_DOMESTIC: 60,
                ConnectionType.DOMESTIC_INTERNATIONAL: 90,
                ConnectionType.INTERNATIONAL_DOMESTIC: 120,
                ConnectionType.INTERNATIONAL_INTERNATIONAL: 90,
                ConnectionType.ONLINE: 45,
                ConnectionType.INTERLINE: 75,
            }
            mct = defaults.get(connection_type, 60)
        else:
            mct = rule.mct_minutes

            # Check terminal-specific MCT
            if inbound_terminal and outbound_terminal:
                terminal_key = (inbound_terminal, outbound_terminal)
                if terminal_key in rule.terminal_specific:
                    mct = rule.terminal_specific[terminal_key]

            # Add interline buffer
            if is_interline:
                mct += rule.interline_additional

            # Add peak hour buffer
            if is_peak_hour:
                mct += rule.peak_hour_buffer

        return mct


# =============================================================================
# Connection Manager
# =============================================================================

class ConnectionManager:
    """
    Manages passenger connections and enforces MCT rules.

    Features:
    - MCT enforcement
    - Connection status tracking
    - Missed connection recording
    - Rebooking suggestions
    - Analytics
    """

    def __init__(self, mct_database: Optional[MCTDatabase] = None):
        """
        Initialize the connection manager.

        Args:
            mct_database: Optional custom MCT database
        """
        self._mct_db = mct_database or MCTDatabase()

        # Connection tracking
        self._connections: Dict[str, PassengerConnection] = {}
        self._connections_by_inbound: Dict[str, List[str]] = defaultdict(list)
        self._connections_by_outbound: Dict[str, List[str]] = defaultdict(list)

        # Missed connections
        self._missed_connections: Dict[str, MissedConnection] = {}

        # Current time reference
        self._current_time: datetime = datetime.now(timezone.utc)

        # Metrics
        self._total_connections_checked = 0
        self._total_misconnects = 0

    # -------------------------------------------------------------------------
    # Connection Registration
    # -------------------------------------------------------------------------

    def register_connection(
        self,
        inbound_flight_id: str,
        outbound_flight_id: str,
        connection_airport: str,
        scheduled_arrival: datetime,
        scheduled_departure: datetime,
        passenger_count: int = 1,
        connection_type: ConnectionType = ConnectionType.DOMESTIC_DOMESTIC,
        is_interline: bool = False,
        inbound_terminal: str = "",
        outbound_terminal: str = "",
        has_checked_bags: bool = False,
    ) -> PassengerConnection:
        """
        Register a passenger connection.

        Args:
            inbound_flight_id: Arriving flight ID
            outbound_flight_id: Departing flight ID
            connection_airport: Connection airport ICAO
            scheduled_arrival: Scheduled arrival time
            scheduled_departure: Scheduled departure time
            passenger_count: Number of passengers connecting
            connection_type: Type of connection
            is_interline: Different airlines
            inbound_terminal: Arriving terminal
            outbound_terminal: Departing terminal
            has_checked_bags: Passengers have checked baggage

        Returns:
            PassengerConnection object
        """
        # Get MCT
        is_peak = scheduled_departure.hour in {6, 7, 8, 17, 18, 19}
        mct = self._mct_db.get_mct(
            airport=connection_airport,
            connection_type=connection_type,
            is_interline=is_interline,
            is_peak_hour=is_peak,
            inbound_terminal=inbound_terminal,
            outbound_terminal=outbound_terminal,
        )

        # Add time for checked bags if needed
        if has_checked_bags:
            mct += 15  # Extra time for bag transfer

        # Create connection
        connection = PassengerConnection(
            inbound_flight_id=inbound_flight_id,
            outbound_flight_id=outbound_flight_id,
            connection_airport=connection_airport,
            scheduled_arrival=scheduled_arrival,
            scheduled_departure=scheduled_departure,
            connection_type=connection_type,
            is_interline=is_interline,
            inbound_terminal=inbound_terminal,
            outbound_terminal=outbound_terminal,
            passenger_count=passenger_count,
            required_mct_minutes=mct,
            has_checked_bags=has_checked_bags,
        )

        # Calculate available connection time
        connection.available_connection_time = connection.scheduled_connection_time

        # Set initial status based on MCT
        if connection.available_connection_time < mct:
            connection.status = ConnectionStatus.AT_RISK
            logger.warning(
                f"Connection {connection.id} is illegal: "
                f"{connection.available_connection_time}min < MCT {mct}min"
            )
        elif connection.available_connection_time < mct + 30:
            connection.status = ConnectionStatus.AT_RISK
        else:
            connection.status = ConnectionStatus.PROTECTED

        # Store
        self._connections[connection.id] = connection
        self._connections_by_inbound[inbound_flight_id].append(connection.id)
        self._connections_by_outbound[outbound_flight_id].append(connection.id)

        logger.debug(
            f"Registered connection: {inbound_flight_id} -> {outbound_flight_id} "
            f"({passenger_count} pax, MCT={mct}min, available={connection.available_connection_time}min)"
        )

        return connection

    # -------------------------------------------------------------------------
    # MCT Enforcement
    # -------------------------------------------------------------------------

    def check_connection(
        self,
        connection_id: str,
        actual_arrival: Optional[datetime] = None,
        actual_departure: Optional[datetime] = None,
    ) -> Tuple[bool, Optional[MisconnectReason]]:
        """
        Check if a connection will make MCT.

        Args:
            connection_id: Connection to check
            actual_arrival: Actual or estimated arrival time
            actual_departure: Actual or estimated departure time

        Returns:
            Tuple of (will_make_connection, reason_if_not)
        """
        connection = self._connections.get(connection_id)
        if not connection:
            return False, None

        self._total_connections_checked += 1

        # Use actual times if available, else scheduled
        arrival = actual_arrival or connection.scheduled_arrival
        departure = actual_departure or connection.scheduled_departure

        if not arrival or not departure:
            return False, MisconnectReason.INSUFFICIENT_TIME

        # Calculate actual available connection time
        available = int((departure - arrival).total_seconds() / 60)
        connection.available_connection_time = available

        # Check against MCT
        if available < connection.required_mct_minutes:
            # Connection will be missed
            time_short = connection.required_mct_minutes - available

            # Determine reason
            if actual_arrival and actual_arrival > connection.scheduled_arrival:
                reason = MisconnectReason.INBOUND_DELAY
            elif actual_departure and actual_departure < connection.scheduled_departure:
                reason = MisconnectReason.OUTBOUND_EARLY
            else:
                reason = MisconnectReason.INSUFFICIENT_TIME

            return False, reason

        # Check marginal connections
        if available < connection.required_mct_minutes + 15:
            connection.status = ConnectionStatus.AT_RISK
        else:
            connection.status = ConnectionStatus.PROTECTED

        return True, None

    def update_arrival_time(
        self,
        inbound_flight_id: str,
        actual_arrival: datetime,
    ) -> List[PassengerConnection]:
        """
        Update arrival time for a flight and check all its connections.

        Args:
            inbound_flight_id: Flight that arrived
            actual_arrival: Actual arrival time

        Returns:
            List of connections that are now at risk or missed
        """
        # Update current time reference for timestamp tracking
        self._current_time = actual_arrival

        affected = []
        connection_ids = self._connections_by_inbound.get(inbound_flight_id, [])

        for conn_id in connection_ids:
            connection = self._connections.get(conn_id)
            if not connection or connection.status in {
                ConnectionStatus.COMPLETED,
                ConnectionStatus.MISCONNECT,
                ConnectionStatus.REBOOKED,
            }:
                continue

            connection.actual_arrival = actual_arrival

            will_make, reason = self.check_connection(conn_id, actual_arrival=actual_arrival)

            if not will_make:
                self._record_misconnect(connection, reason)
                affected.append(connection)
            elif connection.status == ConnectionStatus.AT_RISK:
                affected.append(connection)

        return affected

    def update_departure_time(
        self,
        outbound_flight_id: str,
        actual_departure: datetime,
    ) -> List[MissedConnection]:
        """
        Update departure time and finalize any missed connections.

        Args:
            outbound_flight_id: Flight that departed
            actual_departure: Actual departure time

        Returns:
            List of missed connections for this flight
        """
        missed = []
        connection_ids = self._connections_by_outbound.get(outbound_flight_id, [])

        for conn_id in connection_ids:
            connection = self._connections.get(conn_id)
            if not connection:
                continue

            connection.actual_departure = actual_departure

            if connection.status == ConnectionStatus.AT_RISK:
                # Final check
                will_make, reason = self.check_connection(
                    conn_id,
                    actual_arrival=connection.actual_arrival,
                    actual_departure=actual_departure,
                )

                if not will_make:
                    misconnect = self._record_misconnect(connection, reason)
                    if misconnect:
                        missed.append(misconnect)
                else:
                    connection.status = ConnectionStatus.COMPLETED

            elif connection.status == ConnectionStatus.PROTECTED:
                connection.status = ConnectionStatus.COMPLETED

        return missed

    def _record_misconnect(
        self,
        connection: PassengerConnection,
        reason: Optional[MisconnectReason],
    ) -> Optional[MissedConnection]:
        """Record a missed connection."""
        if connection.status == ConnectionStatus.MISCONNECT:
            return None  # Already recorded

        connection.status = ConnectionStatus.MISCONNECT
        connection.misconnect_reason = reason or MisconnectReason.INSUFFICIENT_TIME

        # Calculate how short
        time_short = connection.required_mct_minutes - connection.available_connection_time

        misconnect = MissedConnection(
            connection_id=connection.id,
            inbound_flight_id=connection.inbound_flight_id,
            outbound_flight_id=connection.outbound_flight_id,
            connection_airport=connection.connection_airport,
            passenger_count=connection.passenger_count,
            reason=reason or MisconnectReason.INSUFFICIENT_TIME,
            time_short_minutes=max(0, time_short),
            timestamp=self._current_time,
        )

        self._missed_connections[misconnect.id] = misconnect
        self._total_misconnects += connection.passenger_count

        logger.warning(
            f"Missed connection: {connection.inbound_flight_id} -> {connection.outbound_flight_id} "
            f"({connection.passenger_count} pax, {time_short}min short)"
        )

        return misconnect

    # -------------------------------------------------------------------------
    # Rebooking
    # -------------------------------------------------------------------------

    def find_rebooking_options(
        self,
        missed_connection_id: str,
        available_flights: List[Dict[str, Any]],
        max_delay_hours: int = 24,
    ) -> List[Dict[str, Any]]:
        """
        Find rebooking options for a missed connection.

        Args:
            missed_connection_id: ID of the missed connection
            available_flights: List of available flights with schedule info
            max_delay_hours: Maximum acceptable delay to final destination

        Returns:
            List of rebooking options sorted by delay
        """
        misconnect = self._missed_connections.get(missed_connection_id)
        if not misconnect:
            return []

        connection = self._connections.get(misconnect.connection_id)
        if not connection:
            return []

        options = []
        cutoff_time = self._current_time + timedelta(hours=max_delay_hours)

        for flight in available_flights:
            # Check if flight goes to same destination
            # (In real implementation, would check final destination, not just next leg)

            flight_departure = flight.get("departure_time")
            if not flight_departure or flight_departure > cutoff_time:
                continue

            # Check MCT for new connection
            new_arrival = connection.actual_arrival or connection.scheduled_arrival
            if new_arrival and flight_departure:
                new_available = int((flight_departure - new_arrival).total_seconds() / 60)
                if new_available >= connection.required_mct_minutes:
                    delay = int((flight_departure - connection.scheduled_departure).total_seconds() / 60)
                    options.append({
                        "flight_id": flight.get("flight_id"),
                        "departure_time": flight_departure,
                        "delay_minutes": delay,
                        "connection_time_minutes": new_available,
                        "has_capacity": flight.get("available_seats", 0) >= connection.passenger_count,
                    })

        # Sort by delay
        options.sort(key=lambda x: x["delay_minutes"])
        return options

    def rebook_passengers(
        self,
        missed_connection_id: str,
        new_flight_id: str,
        delay_minutes: int,
    ) -> bool:
        """
        Rebook passengers on a new flight.

        Args:
            missed_connection_id: Missed connection to rebook
            new_flight_id: New flight to book passengers on
            delay_minutes: Total delay to final destination

        Returns:
            True if successful
        """
        misconnect = self._missed_connections.get(missed_connection_id)
        if not misconnect:
            return False

        connection = self._connections.get(misconnect.connection_id)
        if not connection:
            return False

        # Update misconnect record
        misconnect.is_rebooked = True
        misconnect.rebook_flight_id = new_flight_id
        misconnect.rebook_delay_minutes = delay_minutes

        # Update connection status
        connection.status = ConnectionStatus.REBOOKED

        logger.info(
            f"Rebooked {connection.passenger_count} passengers from missed connection "
            f"onto {new_flight_id} ({delay_minutes}min delay)"
        )

        return True

    # -------------------------------------------------------------------------
    # Query Methods
    # -------------------------------------------------------------------------

    def get_connection(self, connection_id: str) -> Optional[PassengerConnection]:
        """Get a connection by ID."""
        return self._connections.get(connection_id)

    def get_connections_for_flight(
        self,
        flight_id: str,
        direction: str = "outbound",
    ) -> List[PassengerConnection]:
        """
        Get all connections for a flight.

        Args:
            flight_id: Flight ID
            direction: "inbound" (arriving passengers) or "outbound" (departing passengers)

        Returns:
            List of connections
        """
        if direction == "outbound":
            conn_ids = self._connections_by_outbound.get(flight_id, [])
        else:
            conn_ids = self._connections_by_inbound.get(flight_id, [])

        return [self._connections[cid] for cid in conn_ids if cid in self._connections]

    def get_at_risk_connections(self) -> List[PassengerConnection]:
        """Get all connections currently at risk."""
        return [
            c for c in self._connections.values()
            if c.status == ConnectionStatus.AT_RISK
        ]

    def get_missed_connections(
        self,
        since: Optional[datetime] = None,
    ) -> List[MissedConnection]:
        """Get missed connections, optionally filtered by time."""
        missed = list(self._missed_connections.values())
        if since:
            missed = [m for m in missed if m.timestamp >= since]
        return missed

    def get_unrbooked_passengers(self) -> List[MissedConnection]:
        """Get missed connections that haven't been rebooked."""
        return [
            m for m in self._missed_connections.values()
            if not m.is_rebooked
        ]

    # -------------------------------------------------------------------------
    # Analytics
    # -------------------------------------------------------------------------

    def get_analytics(self) -> ConnectionAnalytics:
        """Get connection performance analytics."""
        total = len(self._connections)
        successful = sum(
            1 for c in self._connections.values()
            if c.status == ConnectionStatus.COMPLETED
        )
        # Count both MISCONNECT and REBOOKED as missed (REBOOKED were originally missed)
        missed = sum(
            1 for c in self._connections.values()
            if c.status in {ConnectionStatus.MISCONNECT, ConnectionStatus.REBOOKED}
        )
        at_risk = sum(
            1 for c in self._connections.values()
            if c.status == ConnectionStatus.AT_RISK
        )
        rebooked = sum(
            1 for c in self._connections.values()
            if c.status == ConnectionStatus.REBOOKED
        )

        total_pax_affected = sum(
            c.passenger_count for c in self._connections.values()
            if c.status in {ConnectionStatus.MISCONNECT, ConnectionStatus.REBOOKED}
        )

        # Average buffer
        buffers = [
            c.buffer_minutes for c in self._connections.values()
            if c.status == ConnectionStatus.COMPLETED
        ]
        avg_buffer = sum(buffers) / len(buffers) if buffers else 0.0

        return ConnectionAnalytics(
            total_connections=total,
            successful_connections=successful,
            missed_connections=missed,
            at_risk_connections=at_risk,
            rebooked_connections=rebooked,
            total_passengers_affected=total_pax_affected,
            avg_connection_buffer_minutes=avg_buffer,
            misconnect_rate=missed / total if total > 0 else 0.0,
        )

    def get_metrics(self) -> Dict[str, Any]:
        """Get connection manager metrics."""
        analytics = self.get_analytics()
        return {
            "total_connections": analytics.total_connections,
            "successful": analytics.successful_connections,
            "missed": analytics.missed_connections,
            "at_risk": analytics.at_risk_connections,
            "rebooked": analytics.rebooked_connections,
            "passengers_affected": analytics.total_passengers_affected,
            "misconnect_rate": f"{analytics.misconnect_rate:.1%}",
            "avg_buffer_minutes": f"{analytics.avg_connection_buffer_minutes:.0f}",
            "total_checked": self._total_connections_checked,
        }


# =============================================================================
# Factory Functions
# =============================================================================

def create_connection_manager(
    custom_mct_database: Optional[MCTDatabase] = None,
) -> ConnectionManager:
    """
    Create a new connection manager.

    Args:
        custom_mct_database: Optional custom MCT rules

    Returns:
        ConnectionManager instance
    """
    return ConnectionManager(mct_database=custom_mct_database)


def create_mct_database() -> MCTDatabase:
    """Create an MCT database with default rules."""
    return MCTDatabase()


def add_custom_mct_rule(
    database: MCTDatabase,
    airport: str,
    connection_type: ConnectionType,
    mct_minutes: int,
    **kwargs: Any,
) -> None:
    """
    Add a custom MCT rule to the database.

    Args:
        database: MCT database to update
        airport: Airport ICAO code
        connection_type: Type of connection
        mct_minutes: MCT in minutes
        **kwargs: Additional rule parameters
    """
    database.add_rule(MCTRule(
        airport_icao=airport,
        connection_type=connection_type,
        mct_minutes=mct_minutes,
        **kwargs,
    ))
