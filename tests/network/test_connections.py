"""
Comprehensive tests for network/connections module.

Tests cover:
1. MCTRule creation and storage
2. PassengerConnection properties (scheduled_connection_time, is_legal_connection, buffer_minutes)
3. MCTDatabase: add_rule(), get_mct() with interline buffer, peak hour buffer, terminal-specific rules
4. ConnectionManager: register_connection(), check_connection()
5. Status transitions: PROTECTED → AT_RISK → MISCONNECT
6. update_arrival_time() - downstream connection impact
7. update_departure_time() - finalize missed connections
8. find_rebooking_options(), rebook_passengers()
9. ConnectionAnalytics: get_analytics(), get_metrics()
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from atcsim.network.connections import (
    # Enums
    ConnectionType,
    ConnectionStatus,
    MisconnectReason,
    # Classes
    MCTRule,
    PassengerConnection,
    MissedConnection,
    ConnectionAnalytics,
    MCTDatabase,
    ConnectionManager,
    # Factory functions
    create_connection_manager,
    create_mct_database,
    add_custom_mct_rule,
)


# =============================================================================
# MCTRule Tests
# =============================================================================

class TestMCTRule:
    """Test MCTRule dataclass and behavior."""

    def test_mct_rule_creation_minimal(self):
        """Test creating MCT rule with minimal parameters."""
        rule = MCTRule(
            airport_icao="KJFK",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=60,
        )

        assert rule.airport_icao == "KJFK"
        assert rule.connection_type == ConnectionType.DOMESTIC_DOMESTIC
        assert rule.mct_minutes == 60
        assert rule.interline_additional == 15  # Default
        assert rule.peak_hour_buffer == 10  # Default
        assert rule.terminal_specific == {}
        assert rule.notes == ""

    def test_mct_rule_creation_full(self):
        """Test creating MCT rule with all parameters."""
        terminal_specific = {
            ("A", "B"): 90,
            ("B", "C"): 120,
        }

        rule = MCTRule(
            airport_icao="KLAX",
            connection_type=ConnectionType.INTERNATIONAL_DOMESTIC,
            mct_minutes=120,
            terminal_specific=terminal_specific,
            interline_additional=20,
            peak_hour_buffer=15,
            notes="Extra time required for customs",
        )

        assert rule.airport_icao == "KLAX"
        assert rule.connection_type == ConnectionType.INTERNATIONAL_DOMESTIC
        assert rule.mct_minutes == 120
        assert rule.terminal_specific == terminal_specific
        assert rule.interline_additional == 20
        assert rule.peak_hour_buffer == 15
        assert rule.notes == "Extra time required for customs"

    def test_mct_rule_terminal_specific_lookup(self):
        """Test looking up terminal-specific MCT."""
        terminal_specific = {
            ("1", "2"): 75,
            ("1", "3"): 90,
            ("2", "3"): 60,
        }

        rule = MCTRule(
            airport_icao="KORD",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=60,
            terminal_specific=terminal_specific,
        )

        assert rule.terminal_specific[("1", "2")] == 75
        assert rule.terminal_specific[("1", "3")] == 90
        assert rule.terminal_specific[("2", "3")] == 60


# =============================================================================
# PassengerConnection Tests
# =============================================================================

class TestPassengerConnection:
    """Test PassengerConnection dataclass and properties."""

    def test_connection_creation_with_defaults(self):
        """Test creating connection with default values."""
        conn = PassengerConnection()

        assert conn.id is not None
        assert conn.inbound_flight_id == ""
        assert conn.outbound_flight_id == ""
        assert conn.status == ConnectionStatus.PENDING
        assert conn.passenger_count == 1
        assert conn.has_checked_bags is False
        assert conn.needs_wheelchair is False
        assert conn.unaccompanied_minor is False

    def test_connection_scheduled_connection_time(self, base_time):
        """Test scheduled_connection_time property calculation."""
        conn = PassengerConnection(
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        assert conn.scheduled_connection_time == 75

    def test_connection_scheduled_connection_time_zero_when_missing(self):
        """Test scheduled_connection_time returns 0 when times are missing."""
        conn = PassengerConnection()
        assert conn.scheduled_connection_time == 0

        conn.scheduled_arrival = datetime.now(timezone.utc)
        assert conn.scheduled_connection_time == 0

    def test_connection_is_legal_connection_true(self, base_time):
        """Test is_legal_connection returns True when time meets MCT."""
        conn = PassengerConnection(
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
            required_mct_minutes=60,
        )

        assert conn.is_legal_connection is True

    def test_connection_is_legal_connection_false(self, base_time):
        """Test is_legal_connection returns False when time below MCT."""
        conn = PassengerConnection(
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=45),
            required_mct_minutes=60,
        )

        assert conn.is_legal_connection is False

    def test_connection_is_legal_connection_exact_mct(self, base_time):
        """Test is_legal_connection with exactly MCT time."""
        conn = PassengerConnection(
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=60),
            required_mct_minutes=60,
        )

        assert conn.is_legal_connection is True

    def test_connection_buffer_minutes_positive(self):
        """Test buffer_minutes calculation with positive buffer."""
        conn = PassengerConnection(
            required_mct_minutes=60,
            available_connection_time=90,
        )

        assert conn.buffer_minutes == 30

    def test_connection_buffer_minutes_negative(self):
        """Test buffer_minutes calculation with negative buffer (insufficient time)."""
        conn = PassengerConnection(
            required_mct_minutes=60,
            available_connection_time=45,
        )

        assert conn.buffer_minutes == -15

    def test_connection_buffer_minutes_zero(self):
        """Test buffer_minutes when exactly at MCT."""
        conn = PassengerConnection(
            required_mct_minutes=60,
            available_connection_time=60,
        )

        assert conn.buffer_minutes == 0


# =============================================================================
# MCTDatabase Tests
# =============================================================================

class TestMCTDatabase:
    """Test MCTDatabase functionality."""

    def test_database_initialization_loads_defaults(self):
        """Test database initializes with default rules."""
        db = MCTDatabase()

        # Should have rules for major airports
        assert "KJFK" in db._rules
        assert "KLAX" in db._rules
        assert "KORD" in db._rules
        assert "KATL" in db._rules

    def test_add_rule_new_airport(self):
        """Test adding rule for new airport."""
        db = MCTDatabase()
        db._rules = {}  # Clear defaults

        rule = MCTRule(
            airport_icao="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=45,
        )

        db.add_rule(rule)

        assert "KTEST" in db._rules
        assert ConnectionType.DOMESTIC_DOMESTIC in db._rules["KTEST"]
        assert db._rules["KTEST"][ConnectionType.DOMESTIC_DOMESTIC] == rule

    def test_add_rule_existing_airport(self):
        """Test adding additional rule to existing airport."""
        db = MCTDatabase()
        db._rules = {}

        rule1 = MCTRule(
            airport_icao="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=45,
        )

        rule2 = MCTRule(
            airport_icao="KTEST",
            connection_type=ConnectionType.INTERNATIONAL_DOMESTIC,
            mct_minutes=120,
        )

        db.add_rule(rule1)
        db.add_rule(rule2)

        assert len(db._rules["KTEST"]) == 2
        assert ConnectionType.DOMESTIC_DOMESTIC in db._rules["KTEST"]
        assert ConnectionType.INTERNATIONAL_DOMESTIC in db._rules["KTEST"]

    def test_add_rule_overwrites_existing_type(self):
        """Test adding rule overwrites existing rule for same type."""
        db = MCTDatabase()
        db._rules = {}

        rule1 = MCTRule(
            airport_icao="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=45,
        )

        rule2 = MCTRule(
            airport_icao="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=60,
        )

        db.add_rule(rule1)
        db.add_rule(rule2)

        assert db._rules["KTEST"][ConnectionType.DOMESTIC_DOMESTIC].mct_minutes == 60

    def test_get_mct_basic(self):
        """Test basic MCT retrieval."""
        db = MCTDatabase()

        mct = db.get_mct(
            airport="KJFK",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        )

        assert mct == 60  # Default for KJFK domestic-domestic

    def test_get_mct_with_interline_buffer(self, custom_mct_database):
        """Test MCT with interline buffer added."""
        db = custom_mct_database

        # Base MCT
        mct_online = db.get_mct(
            airport="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_interline=False,
        )

        # With interline buffer
        mct_interline = db.get_mct(
            airport="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_interline=True,
        )

        assert mct_interline == mct_online + 15

    def test_get_mct_with_peak_hour_buffer(self, custom_mct_database):
        """Test MCT with peak hour buffer added."""
        db = custom_mct_database

        # Off-peak
        mct_offpeak = db.get_mct(
            airport="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_peak_hour=False,
        )

        # Peak hour
        mct_peak = db.get_mct(
            airport="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_peak_hour=True,
        )

        assert mct_peak == mct_offpeak + 10

    def test_get_mct_with_both_buffers(self, custom_mct_database):
        """Test MCT with both interline and peak hour buffers."""
        db = custom_mct_database

        mct = db.get_mct(
            airport="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_interline=True,
            is_peak_hour=True,
        )

        # Base 45 + interline 15 + peak 10 = 70
        assert mct == 70

    def test_get_mct_terminal_specific(self, custom_mct_database):
        """Test terminal-specific MCT override."""
        db = custom_mct_database

        # Cross-terminal (A to B)
        mct_cross = db.get_mct(
            airport="KTERMINAL",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            inbound_terminal="A",
            outbound_terminal="B",
        )

        # Same terminal (A to A)
        mct_same = db.get_mct(
            airport="KTERMINAL",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            inbound_terminal="A",
            outbound_terminal="A",
        )

        assert mct_cross == 60
        assert mct_same == 30

    def test_get_mct_terminal_specific_with_buffers(self, custom_mct_database):
        """Test terminal-specific MCT still applies buffers."""
        db = custom_mct_database

        mct = db.get_mct(
            airport="KTERMINAL",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            inbound_terminal="A",
            outbound_terminal="A",
            is_interline=True,
            is_peak_hour=True,
        )

        # Terminal-specific 30 + default interline 15 + default peak 10 = 55
        assert mct == 55

    def test_get_mct_fallback_to_default(self):
        """Test MCT falls back to default when airport not in database."""
        db = MCTDatabase()
        db._rules = {}  # Clear all rules

        mct = db.get_mct(
            airport="KUNKN",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
        )

        assert mct == 60  # Default for domestic-domestic

    def test_get_mct_international_domestic_default(self):
        """Test default MCT for international-domestic."""
        db = MCTDatabase()
        db._rules = {}

        mct = db.get_mct(
            airport="KUNKN",
            connection_type=ConnectionType.INTERNATIONAL_DOMESTIC,
        )

        assert mct == 120  # Default for international-domestic (customs)

    def test_get_mct_online_connection(self):
        """Test MCT for online connection type."""
        db = MCTDatabase()
        db._rules = {}

        mct = db.get_mct(
            airport="KUNKN",
            connection_type=ConnectionType.ONLINE,
        )

        assert mct == 45  # Default for same airline


# =============================================================================
# ConnectionManager Registration Tests
# =============================================================================

class TestConnectionManagerRegistration:
    """Test ConnectionManager connection registration."""

    def test_manager_initialization(self):
        """Test manager initializes correctly."""
        manager = ConnectionManager()

        assert manager._mct_db is not None
        assert len(manager._connections) == 0
        assert len(manager._missed_connections) == 0
        assert manager._total_connections_checked == 0
        assert manager._total_misconnects == 0

    def test_register_connection_basic(self, connection_manager, base_time):
        """Test registering a basic connection."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
            passenger_count=10,
        )

        assert conn.id in connection_manager._connections
        assert conn.inbound_flight_id == "AA100"
        assert conn.outbound_flight_id == "AA200"
        assert conn.passenger_count == 10

    def test_register_connection_calculates_mct(self, custom_connection_manager, base_time):
        """Test connection registration calculates correct MCT."""
        conn = custom_connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KTEST",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=50),  # 8:50 AM is still peak
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_interline=False,
        )

        # Base MCT 45 + peak hour 10 = 55 (departure at 8:50 AM is peak)
        assert conn.required_mct_minutes == 55

    def test_register_connection_interline_adds_buffer(self, custom_connection_manager, off_peak_time):
        """Test interline connection adds extra buffer."""
        conn = custom_connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="DL200",
            connection_airport="KTEST",
            scheduled_arrival=off_peak_time,
            scheduled_departure=off_peak_time + timedelta(minutes=90),
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            is_interline=True,
        )

        # Base 45 + interline 15 = 60 (no peak hour)
        assert conn.required_mct_minutes == 60

    def test_register_connection_checked_bags_adds_time(self, custom_connection_manager, off_peak_time):
        """Test checked bags add extra connection time."""
        conn = custom_connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KTEST",
            scheduled_arrival=off_peak_time,
            scheduled_departure=off_peak_time + timedelta(minutes=90),
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            has_checked_bags=True,
        )

        # Base 45 + bags 15 = 60
        assert conn.required_mct_minutes == 60

    def test_register_connection_sets_status_protected(self, connection_manager, base_time):
        """Test connection with good buffer is marked PROTECTED."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),  # 120 min connection
        )

        # MCT is ~70 (60 base + 10 peak), buffer > 30
        assert conn.status == ConnectionStatus.PROTECTED

    def test_register_connection_sets_status_at_risk_tight(self, connection_manager, base_time):
        """Test tight connection is marked AT_RISK."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=80),  # 80 min connection
        )

        # MCT is ~70, buffer < 30
        assert conn.status == ConnectionStatus.AT_RISK

    def test_register_connection_sets_status_at_risk_illegal(self, connection_manager, base_time):
        """Test illegal connection (below MCT) is marked AT_RISK."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=50),  # 50 min, below MCT
        )

        assert conn.status == ConnectionStatus.AT_RISK

    def test_register_connection_tracks_by_inbound(self, connection_manager, base_time):
        """Test connections are indexed by inbound flight."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        assert conn.id in connection_manager._connections_by_inbound["AA100"]

    def test_register_connection_tracks_by_outbound(self, connection_manager, base_time):
        """Test connections are indexed by outbound flight."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        assert conn.id in connection_manager._connections_by_outbound["AA200"]

    def test_register_multiple_connections_same_inbound(self, connection_manager, base_time):
        """Test multiple connections from same inbound flight."""
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA300",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        inbound_conns = connection_manager._connections_by_inbound["AA100"]
        assert len(inbound_conns) == 2
        assert conn1.id in inbound_conns
        assert conn2.id in inbound_conns


# =============================================================================
# ConnectionManager Check Connection Tests
# =============================================================================

class TestConnectionManagerCheckConnection:
    """Test connection checking and status updates."""

    def test_check_connection_makes_mct(self, connection_manager, base_time):
        """Test checking connection that makes MCT."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        will_make, reason = connection_manager.check_connection(
            connection_id=conn.id,
            actual_arrival=base_time,
            actual_departure=base_time + timedelta(minutes=90),
        )

        assert will_make is True
        assert reason is None

    def test_check_connection_misses_mct_inbound_delay(self, connection_manager, base_time):
        """Test checking connection missed due to inbound delay."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        # Inbound delayed by 30 minutes
        will_make, reason = connection_manager.check_connection(
            connection_id=conn.id,
            actual_arrival=base_time + timedelta(minutes=30),
            actual_departure=base_time + timedelta(minutes=75),
        )

        assert will_make is False
        assert reason == MisconnectReason.INBOUND_DELAY

    def test_check_connection_misses_mct_outbound_early(self, connection_manager, base_time):
        """Test checking connection missed due to outbound departing early."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        # Outbound departs 20 minutes early
        will_make, reason = connection_manager.check_connection(
            connection_id=conn.id,
            actual_arrival=base_time,
            actual_departure=base_time + timedelta(minutes=55),
        )

        assert will_make is False
        assert reason == MisconnectReason.OUTBOUND_EARLY

    def test_check_connection_insufficient_time(self, connection_manager, base_time):
        """Test connection with insufficient scheduled time."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=45),  # Too short
        )

        will_make, reason = connection_manager.check_connection(
            connection_id=conn.id,
        )

        assert will_make is False
        assert reason == MisconnectReason.INSUFFICIENT_TIME

    def test_check_connection_updates_status_protected(self, connection_manager, base_time):
        """Test connection status updates to PROTECTED when sufficient buffer."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        connection_manager.check_connection(
            connection_id=conn.id,
            actual_arrival=base_time,
            actual_departure=base_time + timedelta(minutes=120),
        )

        assert conn.status == ConnectionStatus.PROTECTED

    def test_check_connection_updates_status_at_risk(self, connection_manager, base_time):
        """Test connection status updates to AT_RISK when marginal buffer."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        # With 50 min delay: 70 min available, MCT=60, buffer=10 < 15 => AT_RISK
        connection_manager.check_connection(
            connection_id=conn.id,
            actual_arrival=base_time + timedelta(minutes=50),
            actual_departure=base_time + timedelta(minutes=120),
        )

        assert conn.status == ConnectionStatus.AT_RISK

    def test_check_connection_nonexistent(self, connection_manager):
        """Test checking nonexistent connection."""
        will_make, reason = connection_manager.check_connection(
            connection_id="nonexistent",
        )

        assert will_make is False
        assert reason is None

    def test_check_connection_increments_counter(self, connection_manager, base_time):
        """Test check_connection increments total checked counter."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        assert connection_manager._total_connections_checked == 0

        connection_manager.check_connection(conn.id)
        assert connection_manager._total_connections_checked == 1

        connection_manager.check_connection(conn.id)
        assert connection_manager._total_connections_checked == 2


# =============================================================================
# ConnectionManager Update Tests
# =============================================================================

class TestConnectionManagerUpdates:
    """Test arrival/departure time updates and cascading effects."""

    def test_update_arrival_time_on_time(self, connection_manager, base_time):
        """Test updating arrival time when on time."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        affected = connection_manager.update_arrival_time(
            inbound_flight_id="AA100",
            actual_arrival=base_time,
        )

        assert len(affected) == 0
        assert conn.actual_arrival == base_time
        assert conn.status == ConnectionStatus.PROTECTED

    def test_update_arrival_time_delayed_still_makes(self, connection_manager, base_time):
        """Test update with delay but still makes connection."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        # 20 minute delay, but still makes it
        affected = connection_manager.update_arrival_time(
            inbound_flight_id="AA100",
            actual_arrival=base_time + timedelta(minutes=20),
        )

        assert len(affected) == 0  # Makes it, but might be at risk
        assert conn.actual_arrival == base_time + timedelta(minutes=20)

    def test_update_arrival_time_causes_misconnect(self, connection_manager, base_time):
        """Test update causes missed connection."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        # Significant delay causes miss
        affected = connection_manager.update_arrival_time(
            inbound_flight_id="AA100",
            actual_arrival=base_time + timedelta(minutes=40),
        )

        assert len(affected) == 1
        assert affected[0].id == conn.id
        assert conn.status == ConnectionStatus.MISCONNECT

    def test_update_arrival_time_multiple_connections(self, connection_manager, base_time):
        """Test updating arrival affects multiple connections."""
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA300",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        # Delay affects both
        affected = connection_manager.update_arrival_time(
            inbound_flight_id="AA100",
            actual_arrival=base_time + timedelta(minutes=30),
        )

        # Both connections affected (one missed, one at risk)
        assert len(affected) >= 1

    def test_update_arrival_time_skips_completed(self, connection_manager, base_time):
        """Test update skips already completed connections."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        conn.status = ConnectionStatus.COMPLETED

        affected = connection_manager.update_arrival_time(
            inbound_flight_id="AA100",
            actual_arrival=base_time + timedelta(hours=5),  # Massive delay
        )

        # Should skip completed connection
        assert len(affected) == 0
        assert conn.status == ConnectionStatus.COMPLETED

    def test_update_departure_time_finalizes_at_risk(self, connection_manager, base_time):
        """Test departure update finalizes at-risk connections."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=85),
        )

        # Set up as at-risk
        conn.status = ConnectionStatus.AT_RISK
        conn.actual_arrival = base_time + timedelta(minutes=10)

        missed = connection_manager.update_departure_time(
            outbound_flight_id="AA200",
            actual_departure=base_time + timedelta(minutes=85),
        )

        # Should complete successfully
        assert len(missed) == 0
        assert conn.status == ConnectionStatus.COMPLETED

    def test_update_departure_time_finalizes_miss(self, connection_manager, base_time):
        """Test departure update finalizes missed connection."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        conn.status = ConnectionStatus.AT_RISK
        conn.actual_arrival = base_time + timedelta(minutes=40)

        missed = connection_manager.update_departure_time(
            outbound_flight_id="AA200",
            actual_departure=base_time + timedelta(minutes=75),
        )

        assert len(missed) == 1
        assert missed[0].connection_id == conn.id
        assert conn.status == ConnectionStatus.MISCONNECT

    def test_update_departure_time_completes_protected(self, connection_manager, base_time):
        """Test departure update completes protected connections."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        conn.status = ConnectionStatus.PROTECTED

        missed = connection_manager.update_departure_time(
            outbound_flight_id="AA200",
            actual_departure=base_time + timedelta(minutes=120),
        )

        assert len(missed) == 0
        assert conn.status == ConnectionStatus.COMPLETED


# =============================================================================
# Rebooking Tests
# =============================================================================

class TestConnectionManagerRebooking:
    """Test rebooking functionality."""

    def test_find_rebooking_options_basic(self, connection_manager, base_time, sample_rebooking_flights):
        """Test finding basic rebooking options."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
            passenger_count=10,
        )

        # Simulate missed connection
        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))
        misconnects = connection_manager.get_missed_connections()
        assert len(misconnects) == 1

        # Find options
        connection_manager._current_time = base_time + timedelta(minutes=40)
        options = connection_manager.find_rebooking_options(
            missed_connection_id=misconnects[0].id,
            available_flights=sample_rebooking_flights,
        )

        assert len(options) > 0
        # First option should be soonest
        assert options[0]["flight_id"] == "AA400"

    def test_find_rebooking_options_sorted_by_delay(self, connection_manager, base_time, sample_rebooking_flights):
        """Test rebooking options are sorted by delay."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
            passenger_count=5,
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))
        misconnects = connection_manager.get_missed_connections()

        connection_manager._current_time = base_time + timedelta(minutes=40)
        options = connection_manager.find_rebooking_options(
            missed_connection_id=misconnects[0].id,
            available_flights=sample_rebooking_flights,
        )

        # Verify sorted by delay
        delays = [opt["delay_minutes"] for opt in options]
        assert delays == sorted(delays)

    def test_find_rebooking_options_respects_mct(self, connection_manager, base_time):
        """Test rebooking only returns flights that meet MCT."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))
        misconnects = connection_manager.get_missed_connections()

        # Flight too soon after actual arrival
        too_soon = {
            "flight_id": "TOO_SOON",
            "departure_time": base_time + timedelta(minutes=60),  # Only 20 min after arrival
            "available_seats": 100,
        }

        good_option = {
            "flight_id": "GOOD",
            "departure_time": base_time + timedelta(minutes=150),  # 110 min after arrival
            "available_seats": 100,
        }

        connection_manager._current_time = base_time + timedelta(minutes=40)
        options = connection_manager.find_rebooking_options(
            missed_connection_id=misconnects[0].id,
            available_flights=[too_soon, good_option],
        )

        # Should only return good option
        assert len(options) == 1
        assert options[0]["flight_id"] == "GOOD"

    def test_find_rebooking_options_max_delay(self, connection_manager, base_time, sample_rebooking_flights):
        """Test rebooking respects maximum delay hours."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))
        misconnects = connection_manager.get_missed_connections()

        connection_manager._current_time = base_time + timedelta(minutes=40)
        options = connection_manager.find_rebooking_options(
            missed_connection_id=misconnects[0].id,
            available_flights=sample_rebooking_flights,
            max_delay_hours=3,
        )

        # Should exclude flights beyond 3 hours
        for opt in options:
            departure = opt["departure_time"]
            assert departure <= base_time + timedelta(minutes=40, hours=3)

    def test_rebook_passengers_success(self, connection_manager, base_time):
        """Test successfully rebooking passengers."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
            passenger_count=10,
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))
        misconnects = connection_manager.get_missed_connections()

        success = connection_manager.rebook_passengers(
            missed_connection_id=misconnects[0].id,
            new_flight_id="AA400",
            delay_minutes=60,
        )

        assert success is True
        assert misconnects[0].is_rebooked is True
        assert misconnects[0].rebook_flight_id == "AA400"
        assert misconnects[0].rebook_delay_minutes == 60
        assert conn.status == ConnectionStatus.REBOOKED

    def test_rebook_passengers_invalid_misconnect(self, connection_manager):
        """Test rebooking with invalid missed connection ID."""
        success = connection_manager.rebook_passengers(
            missed_connection_id="invalid",
            new_flight_id="AA400",
            delay_minutes=60,
        )

        assert success is False


# =============================================================================
# Query Methods Tests
# =============================================================================

class TestConnectionManagerQueries:
    """Test query methods."""

    def test_get_connection(self, connection_manager, base_time):
        """Test retrieving connection by ID."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        retrieved = connection_manager.get_connection(conn.id)
        assert retrieved == conn

    def test_get_connection_nonexistent(self, connection_manager):
        """Test getting nonexistent connection."""
        result = connection_manager.get_connection("nonexistent")
        assert result is None

    def test_get_connections_for_flight_outbound(self, connection_manager, base_time):
        """Test getting connections for outbound flight."""
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA150",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        connections = connection_manager.get_connections_for_flight(
            flight_id="AA200",
            direction="outbound",
        )

        assert len(connections) == 2
        assert conn1 in connections
        assert conn2 in connections

    def test_get_connections_for_flight_inbound(self, connection_manager, base_time):
        """Test getting connections for inbound flight."""
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA300",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )

        connections = connection_manager.get_connections_for_flight(
            flight_id="AA100",
            direction="inbound",
        )

        assert len(connections) == 2

    def test_get_at_risk_connections(self, connection_manager, base_time):
        """Test getting all at-risk connections."""
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA150",
            outbound_flight_id="AA250",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=150),
        )

        conn1.status = ConnectionStatus.AT_RISK
        conn2.status = ConnectionStatus.PROTECTED

        at_risk = connection_manager.get_at_risk_connections()
        assert len(at_risk) == 1
        assert at_risk[0].id == conn1.id

    def test_get_missed_connections(self, connection_manager, base_time):
        """Test getting all missed connections."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))

        missed = connection_manager.get_missed_connections()
        assert len(missed) == 1

    def test_get_missed_connections_filtered_by_time(self, connection_manager, base_time):
        """Test getting missed connections filtered by timestamp."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))

        # Filter to only recent
        recent = connection_manager.get_missed_connections(
            since=base_time + timedelta(hours=1),
        )

        # Should be empty if filtered to future
        assert len(recent) == 0

    def test_get_unrebooked_passengers(self, connection_manager, base_time):
        """Test getting unrebooked passengers."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )

        connection_manager.update_arrival_time("AA100", base_time + timedelta(minutes=40))

        unrebooked = connection_manager.get_unrbooked_passengers()
        assert len(unrebooked) == 1

        # Rebook them
        misconnects = connection_manager.get_missed_connections()
        connection_manager.rebook_passengers(misconnects[0].id, "AA400", 60)

        unrebooked = connection_manager.get_unrbooked_passengers()
        assert len(unrebooked) == 0


# =============================================================================
# Analytics Tests
# =============================================================================

class TestConnectionManagerAnalytics:
    """Test analytics and metrics."""

    def test_get_analytics_empty(self, connection_manager):
        """Test analytics with no connections."""
        analytics = connection_manager.get_analytics()

        assert analytics.total_connections == 0
        assert analytics.successful_connections == 0
        assert analytics.missed_connections == 0
        assert analytics.at_risk_connections == 0
        assert analytics.rebooked_connections == 0
        assert analytics.total_passengers_affected == 0
        assert analytics.avg_connection_buffer_minutes == 0.0
        assert analytics.misconnect_rate == 0.0

    def test_get_analytics_with_connections(self, connection_manager, base_time):
        """Test analytics with various connection states."""
        # Protected connection
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=150),
            passenger_count=10,
        )
        conn1.status = ConnectionStatus.COMPLETED
        conn1.available_connection_time = 150

        # At-risk connection
        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA150",
            outbound_flight_id="AA250",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=80),
            passenger_count=5,
        )
        conn2.status = ConnectionStatus.AT_RISK

        # Missed connection
        conn3 = connection_manager.register_connection(
            inbound_flight_id="AA200",
            outbound_flight_id="AA300",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
            passenger_count=8,
        )
        connection_manager.update_arrival_time("AA200", base_time + timedelta(minutes=40))

        analytics = connection_manager.get_analytics()

        assert analytics.total_connections == 3
        assert analytics.successful_connections == 1
        assert analytics.missed_connections == 1
        assert analytics.at_risk_connections == 1
        assert analytics.total_passengers_affected == 8

    def test_get_analytics_misconnect_rate(self, connection_manager, base_time):
        """Test misconnect rate calculation."""
        # 2 successful
        for i in range(2):
            conn = connection_manager.register_connection(
                inbound_flight_id=f"AA{i}00",
                outbound_flight_id=f"AA{i}50",
                connection_airport="KJFK",
                scheduled_arrival=base_time,
                scheduled_departure=base_time + timedelta(minutes=150),
            )
            conn.status = ConnectionStatus.COMPLETED

        # 1 missed
        conn = connection_manager.register_connection(
            inbound_flight_id="AA300",
            outbound_flight_id="AA350",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
        )
        connection_manager.update_arrival_time("AA300", base_time + timedelta(minutes=40))

        analytics = connection_manager.get_analytics()

        assert analytics.total_connections == 3
        assert analytics.missed_connections == 1
        assert analytics.misconnect_rate == pytest.approx(1/3)

    def test_get_analytics_average_buffer(self, connection_manager, base_time):
        """Test average buffer calculation."""
        conn1 = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=150),
        )
        conn1.status = ConnectionStatus.COMPLETED
        conn1.available_connection_time = 150
        conn1.required_mct_minutes = 70

        conn2 = connection_manager.register_connection(
            inbound_flight_id="AA150",
            outbound_flight_id="AA250",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=120),
        )
        conn2.status = ConnectionStatus.COMPLETED
        conn2.available_connection_time = 120
        conn2.required_mct_minutes = 70

        analytics = connection_manager.get_analytics()

        # Buffer: (150-70 + 120-70) / 2 = (80 + 50) / 2 = 65
        assert analytics.avg_connection_buffer_minutes == 65.0

    def test_get_metrics(self, connection_manager, base_time):
        """Test get_metrics returns formatted dictionary."""
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
        )

        metrics = connection_manager.get_metrics()

        assert "total_connections" in metrics
        assert "successful" in metrics
        assert "missed" in metrics
        assert "at_risk" in metrics
        assert "rebooked" in metrics
        assert "passengers_affected" in metrics
        assert "misconnect_rate" in metrics
        assert "avg_buffer_minutes" in metrics
        assert "total_checked" in metrics

        # Check formatting
        assert isinstance(metrics["misconnect_rate"], str)
        assert "%" in metrics["misconnect_rate"]


# =============================================================================
# Factory Function Tests
# =============================================================================

class TestFactoryFunctions:
    """Test factory functions."""

    def test_create_connection_manager_default(self):
        """Test creating connection manager with defaults."""
        manager = create_connection_manager()

        assert manager is not None
        assert manager._mct_db is not None
        assert len(manager._connections) == 0

    def test_create_connection_manager_custom_db(self, custom_mct_database):
        """Test creating connection manager with custom database."""
        manager = create_connection_manager(custom_mct_database=custom_mct_database)

        assert manager._mct_db == custom_mct_database

    def test_create_mct_database(self):
        """Test creating MCT database."""
        db = create_mct_database()

        assert db is not None
        assert len(db._rules) > 0

    def test_add_custom_mct_rule(self):
        """Test adding custom MCT rule via factory function."""
        db = create_mct_database()

        add_custom_mct_rule(
            database=db,
            airport="KTEST",
            connection_type=ConnectionType.DOMESTIC_DOMESTIC,
            mct_minutes=55,
            interline_additional=20,
            peak_hour_buffer=15,
        )

        assert "KTEST" in db._rules
        rule = db._rules["KTEST"][ConnectionType.DOMESTIC_DOMESTIC]
        assert rule.mct_minutes == 55
        assert rule.interline_additional == 20
        assert rule.peak_hour_buffer == 15


# =============================================================================
# Integration Tests
# =============================================================================

class TestConnectionWorkflows:
    """Test complete connection workflows."""

    def test_complete_connection_workflow_success(self, connection_manager, base_time):
        """Test complete workflow: register → arrive → depart → complete."""
        # 1. Register
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=90),
            passenger_count=15,
        )

        assert conn.status in {ConnectionStatus.PROTECTED, ConnectionStatus.AT_RISK}

        # 2. Arrive on time
        affected = connection_manager.update_arrival_time("AA100", base_time)
        assert len(affected) == 0

        # 3. Depart on time
        missed = connection_manager.update_departure_time(
            "AA200",
            base_time + timedelta(minutes=90),
        )
        assert len(missed) == 0
        assert conn.status == ConnectionStatus.COMPLETED

    def test_complete_connection_workflow_missed_and_rebooked(
        self, connection_manager, base_time, sample_rebooking_flights
    ):
        """Test complete workflow: register → delayed arrival → miss → rebook."""
        # 1. Register
        conn = connection_manager.register_connection(
            inbound_flight_id="AA100",
            outbound_flight_id="AA200",
            connection_airport="KJFK",
            scheduled_arrival=base_time,
            scheduled_departure=base_time + timedelta(minutes=75),
            passenger_count=10,
        )

        # 2. Delayed arrival causes miss
        affected = connection_manager.update_arrival_time(
            "AA100",
            base_time + timedelta(minutes=40),
        )
        assert len(affected) == 1
        assert conn.status == ConnectionStatus.MISCONNECT

        # 3. Find rebooking options
        misconnects = connection_manager.get_missed_connections()
        connection_manager._current_time = base_time + timedelta(minutes=40)
        options = connection_manager.find_rebooking_options(
            missed_connection_id=misconnects[0].id,
            available_flights=sample_rebooking_flights,
        )
        assert len(options) > 0

        # 4. Rebook
        success = connection_manager.rebook_passengers(
            missed_connection_id=misconnects[0].id,
            new_flight_id=options[0]["flight_id"],
            delay_minutes=options[0]["delay_minutes"],
        )
        assert success is True
        assert conn.status == ConnectionStatus.REBOOKED

        # 5. Verify analytics
        analytics = connection_manager.get_analytics()
        assert analytics.missed_connections == 1
        assert analytics.rebooked_connections == 1
        assert analytics.total_passengers_affected == 10
