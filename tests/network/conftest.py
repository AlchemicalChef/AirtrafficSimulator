"""Fixtures for network/connections tests."""

import pytest
from datetime import datetime, timedelta, timezone

from atcsim.network.connections import (
    MCTRule,
    PassengerConnection,
    MCTDatabase,
    ConnectionManager,
    ConnectionType,
    ConnectionStatus,
    MisconnectReason,
    create_connection_manager,
    create_mct_database,
)


@pytest.fixture
def base_time():
    """Standard test time - 8 AM peak hour."""
    return datetime(2025, 1, 15, 8, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def off_peak_time():
    """Off-peak time - 2 PM."""
    return datetime(2025, 1, 15, 14, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def mct_database():
    """Create MCT database with default rules."""
    return create_mct_database()


@pytest.fixture
def custom_mct_database():
    """Create MCT database with custom rules for testing."""
    db = MCTDatabase()

    # Clear default rules
    db._rules = {}

    # Add custom test rules
    db.add_rule(MCTRule(
        airport_icao="KTEST",
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        mct_minutes=45,
        interline_additional=15,
        peak_hour_buffer=10,
    ))

    db.add_rule(MCTRule(
        airport_icao="KTEST",
        connection_type=ConnectionType.DOMESTIC_INTERNATIONAL,
        mct_minutes=90,
        interline_additional=20,
        peak_hour_buffer=10,
    ))

    db.add_rule(MCTRule(
        airport_icao="KTEST",
        connection_type=ConnectionType.INTERNATIONAL_DOMESTIC,
        mct_minutes=120,
        interline_additional=20,
        peak_hour_buffer=15,
    ))

    # Add terminal-specific rules for KTEST
    terminal_specific = {
        ("A", "B"): 60,  # Cross-terminal requires more time
        ("A", "A"): 30,  # Same terminal less time
    }

    db.add_rule(MCTRule(
        airport_icao="KTERMINAL",
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        mct_minutes=45,
        terminal_specific=terminal_specific,
    ))

    return db


@pytest.fixture
def connection_manager(mct_database):
    """Create connection manager with default MCT database."""
    return ConnectionManager(mct_database=mct_database)


@pytest.fixture
def custom_connection_manager(custom_mct_database):
    """Create connection manager with custom MCT database."""
    return ConnectionManager(mct_database=custom_mct_database)


@pytest.fixture
def domestic_domestic_connection(base_time):
    """Create a simple domestic-to-domestic connection."""
    return PassengerConnection(
        inbound_flight_id="AA100",
        outbound_flight_id="AA200",
        inbound_callsign="AAL100",
        outbound_callsign="AAL200",
        connection_airport="KJFK",
        inbound_terminal="A",
        outbound_terminal="A",
        inbound_gate="A1",
        outbound_gate="A5",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(minutes=90),
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        is_interline=False,
        passenger_count=10,
        required_mct_minutes=60,
    )


@pytest.fixture
def international_domestic_connection(base_time):
    """Create an international-to-domestic connection (customs required)."""
    return PassengerConnection(
        inbound_flight_id="BA100",
        outbound_flight_id="AA300",
        inbound_callsign="BAW100",
        outbound_callsign="AAL300",
        connection_airport="KJFK",
        inbound_terminal="B",
        outbound_terminal="A",
        inbound_gate="B12",
        outbound_gate="A10",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(minutes=150),
        connection_type=ConnectionType.INTERNATIONAL_DOMESTIC,
        is_interline=True,
        passenger_count=25,
        required_mct_minutes=120,
        has_checked_bags=True,
    )


@pytest.fixture
def tight_connection(base_time):
    """Create a tight connection just meeting MCT."""
    return PassengerConnection(
        inbound_flight_id="DL100",
        outbound_flight_id="DL200",
        inbound_callsign="DAL100",
        outbound_callsign="DAL200",
        connection_airport="KATL",
        inbound_terminal="A",
        outbound_terminal="A",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(minutes=50),
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        is_interline=False,
        passenger_count=5,
        required_mct_minutes=45,
    )


@pytest.fixture
def illegal_connection(base_time):
    """Create an illegal connection (below MCT)."""
    return PassengerConnection(
        inbound_flight_id="UA100",
        outbound_flight_id="UA200",
        inbound_callsign="UAL100",
        outbound_callsign="UAL200",
        connection_airport="KORD",
        inbound_terminal="C",
        outbound_terminal="C",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(minutes=30),
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        is_interline=False,
        passenger_count=3,
        required_mct_minutes=60,
    )


@pytest.fixture
def interline_connection(base_time):
    """Create an interline connection (different airlines)."""
    return PassengerConnection(
        inbound_flight_id="AA100",
        outbound_flight_id="DL300",
        inbound_callsign="AAL100",
        outbound_callsign="DAL300",
        connection_airport="KLAX",
        inbound_terminal="4",
        outbound_terminal="2",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(minutes=120),
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        is_interline=True,
        passenger_count=8,
        required_mct_minutes=90,  # 75 base + 15 interline
        has_checked_bags=True,
    )


@pytest.fixture
def connection_with_special_needs(base_time):
    """Create a connection with passengers needing assistance."""
    return PassengerConnection(
        inbound_flight_id="WN100",
        outbound_flight_id="WN200",
        inbound_callsign="SWA100",
        outbound_callsign="SWA200",
        connection_airport="KDEN",
        inbound_terminal="A",
        outbound_terminal="A",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(minutes=75),
        connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        is_interline=False,
        passenger_count=4,
        required_mct_minutes=60,
        needs_wheelchair=True,
        unaccompanied_minor=True,
        passenger_names=["John Doe", "Jane Smith", "Minor Child", "Elderly Passenger"],
    )


@pytest.fixture
def sample_rebooking_flights(base_time):
    """Create sample flights for rebooking options."""
    return [
        {
            "flight_id": "AA400",
            "departure_time": base_time + timedelta(minutes=120),
            "available_seats": 50,
        },
        {
            "flight_id": "AA500",
            "departure_time": base_time + timedelta(minutes=180),
            "available_seats": 100,
        },
        {
            "flight_id": "AA600",
            "departure_time": base_time + timedelta(minutes=240),
            "available_seats": 30,
        },
        {
            "flight_id": "AA700",
            "departure_time": base_time + timedelta(hours=6),
            "available_seats": 150,
        },
        {
            "flight_id": "AA800",
            "departure_time": base_time + timedelta(hours=12),
            "available_seats": 200,
        },
    ]


@pytest.fixture
def peak_hours():
    """Return list of peak hour values (0-23)."""
    return {6, 7, 8, 17, 18, 19}


@pytest.fixture
def connection_types():
    """Return all connection types for parameterized testing."""
    return [
        ConnectionType.DOMESTIC_DOMESTIC,
        ConnectionType.DOMESTIC_INTERNATIONAL,
        ConnectionType.INTERNATIONAL_DOMESTIC,
        ConnectionType.INTERNATIONAL_INTERNATIONAL,
        ConnectionType.ONLINE,
        ConnectionType.INTERLINE,
        ConnectionType.CODESHARE,
    ]
