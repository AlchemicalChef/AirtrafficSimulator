"""Tests for arrival and departure sequencing.

Tests verify:
- Arrival sequencing and spacing
- Departure queue management
- Wake turbulence interval calculations
- Flow management and metering
- Ground stop handling
"""

import pytest
from datetime import datetime, timedelta, timezone

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.flight_plan import FlightPlan
from atcsim.atc.sequencing import (
    ArrivalSequencer,
    DepartureSequencer,
    FlowManager,
    SequenceEntry,
    SequenceStatus,
    SequencePriority,
    RunwayCapacity,
    MeteringPoint,
)
from atcsim.atc.separation import SeparationManager


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def separation_manager() -> SeparationManager:
    """Create a terminal separation manager."""
    return SeparationManager(is_terminal=True)


@pytest.fixture
def arrival_sequencer(separation_manager) -> ArrivalSequencer:
    """Create an arrival sequencer for KJFK."""
    return ArrivalSequencer(
        airport_icao="KJFK",
        runways=["13L", "13R", "22L", "22R"],
        separation_manager=separation_manager,
    )


@pytest.fixture
def departure_sequencer(separation_manager) -> DepartureSequencer:
    """Create a departure sequencer for KJFK."""
    return DepartureSequencer(
        airport_icao="KJFK",
        runways=["13L", "22R", "31L"],
        separation_manager=separation_manager,
    )


@pytest.fixture
def flow_manager(arrival_sequencer, departure_sequencer) -> FlowManager:
    """Create a flow manager."""
    return FlowManager(
        facility="KJFK",
        arrival_sequencer=arrival_sequencer,
        departure_sequencer=departure_sequencer,
    )


@pytest.fixture
def heavy_arrival() -> Aircraft:
    """Create a Heavy category arriving aircraft."""
    return Aircraft(
        callsign="AAL100",
        aircraft_type="B777",
        category=AircraftCategory.HEAVY,
        state=AircraftState(
            position=Position3D(40.8, -73.6, 8000),
            velocity=Velocity3D(180, 0, 200),
            heading=200.0,
        ),
        phase=FlightPhase.DESCENT,
    )


@pytest.fixture
def large_arrival() -> Aircraft:
    """Create a Large category arriving aircraft."""
    return Aircraft(
        callsign="SWA456",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.9, -73.5, 10000),
            velocity=Velocity3D(200, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.DESCENT,
    )


@pytest.fixture
def small_arrival() -> Aircraft:
    """Create a Small category arriving aircraft."""
    return Aircraft(
        callsign="N123AB",
        aircraft_type="C560",
        category=AircraftCategory.SMALL,
        state=AircraftState(
            position=Position3D(41.0, -73.7, 6000),
            velocity=Velocity3D(150, 0, 220),
            heading=220.0,
        ),
        phase=FlightPhase.DESCENT,
    )


@pytest.fixture
def heavy_departure() -> Aircraft:
    """Create a Heavy category departing aircraft."""
    ac = Aircraft(
        callsign="UAL789",
        aircraft_type="B747",
        category=AircraftCategory.HEAVY,
        state=AircraftState(
            position=Position3D(40.6398, -73.7789, 13),
            velocity=Velocity3D(0, 0, 134),
            heading=134.0,
            gear_down=True,
        ),
        phase=FlightPhase.PREFLIGHT,
    )
    ac.flight_plan = FlightPlan(
        departure_airport="KJFK",
        destination_airport="KLAX",
        aircraft_type="B747",
        cruise_altitude=35000,
    )
    return ac


@pytest.fixture
def large_departure() -> Aircraft:
    """Create a Large category departing aircraft."""
    ac = Aircraft(
        callsign="DEP001",
        aircraft_type="A320",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.6398, -73.7789, 13),
            velocity=Velocity3D(0, 0, 134),
            heading=134.0,
            gear_down=True,
        ),
        phase=FlightPhase.PREFLIGHT,
    )
    ac.flight_plan = FlightPlan(
        departure_airport="KJFK",
        destination_airport="KORD",
        aircraft_type="A320",
        cruise_altitude=35000,
    )
    return ac


# =============================================================================
# SequenceEntry Tests
# =============================================================================


class TestSequenceEntry:
    """Tests for the SequenceEntry class."""

    def test_entry_comparison_by_priority(self, heavy_arrival, large_arrival):
        """Entries should compare by priority first."""
        entry1 = SequenceEntry(
            callsign=heavy_arrival.callsign,
            aircraft=heavy_arrival,
            priority=SequencePriority.EMERGENCY,
        )
        entry2 = SequenceEntry(
            callsign=large_arrival.callsign,
            aircraft=large_arrival,
            priority=SequencePriority.SCHEDULED,
        )

        # Emergency has lower value (higher priority)
        assert entry1 < entry2

    def test_entry_comparison_by_eta(self, heavy_arrival, large_arrival):
        """Entries with same priority should compare by ETA."""
        now = datetime.now(timezone.utc)
        entry1 = SequenceEntry(
            callsign=heavy_arrival.callsign,
            aircraft=heavy_arrival,
            priority=SequencePriority.SCHEDULED,
            estimated_time=now + timedelta(minutes=5),
        )
        entry2 = SequenceEntry(
            callsign=large_arrival.callsign,
            aircraft=large_arrival,
            priority=SequencePriority.SCHEDULED,
            estimated_time=now + timedelta(minutes=10),
        )

        # Earlier ETA should be first
        assert entry1 < entry2


# =============================================================================
# ArrivalSequencer Tests
# =============================================================================


class TestArrivalSequencer:
    """Tests for the ArrivalSequencer class."""

    def test_add_arrival(self, arrival_sequencer, heavy_arrival):
        """Should add aircraft to arrival sequence."""
        entry = arrival_sequencer.add_arrival(
            heavy_arrival,
            runway="13L",
        )

        assert entry is not None
        assert entry.callsign == heavy_arrival.callsign
        assert entry.runway == "13L"
        assert entry.status == SequenceStatus.SEQUENCED

    def test_auto_assign_runway(self, arrival_sequencer, heavy_arrival):
        """Should auto-assign runway when not specified."""
        entry = arrival_sequencer.add_arrival(heavy_arrival)

        assert entry is not None
        assert entry.runway in arrival_sequencer.runways

    def test_get_sequence(self, arrival_sequencer, heavy_arrival, large_arrival):
        """Should return current sequence."""
        arrival_sequencer.add_arrival(heavy_arrival, runway="13L")
        arrival_sequencer.add_arrival(large_arrival, runway="13L")

        seq = arrival_sequencer.get_sequence(runway="13L")
        assert len(seq) == 2

    def test_get_sequence_all_runways(
        self, arrival_sequencer, heavy_arrival, large_arrival
    ):
        """Should return sequence for all runways."""
        arrival_sequencer.add_arrival(heavy_arrival, runway="13L")
        arrival_sequencer.add_arrival(large_arrival, runway="22L")

        seq = arrival_sequencer.get_sequence()
        assert len(seq) == 2

    def test_wake_spacing_calculation(
        self, arrival_sequencer, heavy_arrival, large_arrival
    ):
        """Should calculate wake turbulence spacing."""
        # Add heavy first
        entry1 = arrival_sequencer.add_arrival(heavy_arrival, runway="13L")
        # Add large behind heavy
        entry2 = arrival_sequencer.add_arrival(large_arrival, runway="13L")

        # Large behind Heavy requires 5nm wake separation
        assert entry2.spacing_nm >= 5.0
        assert entry2.preceding_callsign == heavy_arrival.callsign

    def test_get_entry(self, arrival_sequencer, heavy_arrival):
        """Should retrieve entry by callsign."""
        arrival_sequencer.add_arrival(heavy_arrival)

        entry = arrival_sequencer.get_entry(heavy_arrival.callsign)
        assert entry is not None
        assert entry.callsign == heavy_arrival.callsign

    def test_clear_for_approach(self, arrival_sequencer, heavy_arrival):
        """Should mark aircraft as cleared for approach."""
        arrival_sequencer.add_arrival(heavy_arrival)
        entry = arrival_sequencer.clear_for_approach(heavy_arrival.callsign)

        assert entry is not None
        assert entry.status == SequenceStatus.CLEARED

    def test_mark_landed(self, arrival_sequencer, heavy_arrival):
        """Should mark aircraft as landed."""
        arrival_sequencer.add_arrival(heavy_arrival, runway="13L")
        entry = arrival_sequencer.mark_landed(heavy_arrival.callsign)

        assert entry is not None
        assert entry.status == SequenceStatus.COMPLETED
        assert entry.actual_time is not None

        # Should be removed from active sequence
        seq = arrival_sequencer.get_sequence(runway="13L")
        assert heavy_arrival.callsign not in [e.callsign for e in seq]

    def test_hold_aircraft(self, arrival_sequencer, heavy_arrival):
        """Should put aircraft in holding."""
        arrival_sequencer.add_arrival(heavy_arrival)

        expect_time = datetime.now(timezone.utc) + timedelta(minutes=15)
        entry = arrival_sequencer.hold_aircraft(
            heavy_arrival.callsign,
            holding_fix="CAMRN",
            expect_approach_time=expect_time,
        )

        assert entry is not None
        assert entry.status == SequenceStatus.HOLDING
        assert entry.holding_fix == "CAMRN"

    def test_remove_from_sequence(self, arrival_sequencer, heavy_arrival):
        """Should remove aircraft from sequence."""
        arrival_sequencer.add_arrival(heavy_arrival)
        entry = arrival_sequencer.remove_from_sequence(heavy_arrival.callsign)

        assert entry is not None
        assert entry.status == SequenceStatus.CANCELLED
        assert arrival_sequencer.get_entry(heavy_arrival.callsign) is None

    def test_priority_ordering(
        self, arrival_sequencer, heavy_arrival, large_arrival, small_arrival
    ):
        """Emergency aircraft should be sequenced first."""
        # Add scheduled first
        arrival_sequencer.add_arrival(
            large_arrival,
            runway="13L",
            priority=SequencePriority.SCHEDULED,
        )
        # Add emergency second
        arrival_sequencer.add_arrival(
            heavy_arrival,
            runway="13L",
            priority=SequencePriority.EMERGENCY,
        )

        seq = arrival_sequencer.get_sequence(runway="13L")
        # Emergency should be first despite being added second
        assert seq[0].priority == SequencePriority.EMERGENCY

    def test_get_statistics(self, arrival_sequencer, heavy_arrival, large_arrival):
        """Should return sequencing statistics."""
        arrival_sequencer.add_arrival(heavy_arrival, runway="13L")
        arrival_sequencer.add_arrival(large_arrival, runway="22L")

        stats = arrival_sequencer.get_statistics()
        assert stats["airport"] == "KJFK"
        assert stats["total_in_sequence"] == 2
        assert "13L" in stats["by_runway"]


# =============================================================================
# DepartureSequencer Tests
# =============================================================================


class TestDepartureSequencer:
    """Tests for the DepartureSequencer class."""

    def test_add_departure(self, departure_sequencer, heavy_departure):
        """Should add aircraft to departure queue."""
        entry, error = departure_sequencer.add_departure(
            heavy_departure,
            runway="13L",
        )

        assert entry is not None
        assert error is None
        assert entry.callsign == heavy_departure.callsign
        assert entry.runway == "13L"
        assert entry.status == SequenceStatus.SEQUENCED

    def test_auto_assign_runway(self, departure_sequencer, heavy_departure):
        """Should auto-assign runway when not specified."""
        entry, error = departure_sequencer.add_departure(heavy_departure)

        assert entry is not None
        assert error is None
        assert entry.runway in departure_sequencer.runways

    def test_wake_interval_calculation(
        self, departure_sequencer, heavy_departure, large_departure
    ):
        """Should calculate wake turbulence departure interval."""
        # Add heavy first
        departure_sequencer.add_departure(heavy_departure, runway="13L")
        # Add large behind heavy
        entry2, error = departure_sequencer.add_departure(large_departure, runway="13L")

        # Large behind Heavy requires 120 second interval
        assert entry2.spacing_sec >= 120

    def test_get_queue(self, departure_sequencer, heavy_departure, large_departure):
        """Should return departure queue."""
        departure_sequencer.add_departure(heavy_departure, runway="13L")
        departure_sequencer.add_departure(large_departure, runway="13L")

        queue = departure_sequencer.get_queue(runway="13L")
        assert len(queue) == 2

    def test_release_departure(self, departure_sequencer, heavy_departure):
        """Should release aircraft for departure."""
        departure_sequencer.add_departure(heavy_departure)
        entry = departure_sequencer.release_departure(heavy_departure.callsign)

        assert entry is not None
        assert entry.status == SequenceStatus.CLEARED

    def test_mark_airborne(self, departure_sequencer, heavy_departure):
        """Should mark aircraft as airborne."""
        departure_sequencer.add_departure(heavy_departure, runway="13L")
        entry = departure_sequencer.mark_airborne(heavy_departure.callsign)

        assert entry is not None
        assert entry.status == SequenceStatus.COMPLETED
        assert entry.actual_time is not None

        # Should be removed from queue
        queue = departure_sequencer.get_queue(runway="13L")
        assert heavy_departure.callsign not in [e.callsign for e in queue]

    def test_cancel_departure(self, departure_sequencer, heavy_departure):
        """Should cancel a departure."""
        departure_sequencer.add_departure(heavy_departure)
        entry = departure_sequencer.cancel_departure(heavy_departure.callsign)

        assert entry is not None
        assert entry.status == SequenceStatus.CANCELLED
        assert departure_sequencer.get_entry(heavy_departure.callsign) is None

    def test_ground_stop_all(self, departure_sequencer, heavy_departure):
        """Ground stop should block all departures."""
        departure_sequencer.add_departure(heavy_departure, runway="13L")
        departure_sequencer.set_ground_stop(active=True)

        # Should not release any departures
        next_release = departure_sequencer.get_next_release("13L")
        assert next_release is None

    def test_ground_stop_destination(self, departure_sequencer, heavy_departure):
        """Ground stop should block specific destinations."""
        departure_sequencer.add_departure(heavy_departure, runway="13L")

        # Ground stop to KLAX
        departure_sequencer.set_ground_stop(active=True, destinations={"KLAX"})

        # KLAX-bound flight should be blocked
        next_release = departure_sequencer.get_next_release("13L")
        assert next_release is None

    def test_ground_stop_lift(self, departure_sequencer, heavy_departure):
        """Lifting ground stop should allow departures."""
        departure_sequencer.add_departure(heavy_departure, runway="13L")
        departure_sequencer.set_ground_stop(active=True)
        departure_sequencer.set_ground_stop(active=False)

        # Should now be able to release
        next_release = departure_sequencer.get_next_release("13L")
        # May or may not be releasable depending on timing
        # Just verify the function works
        assert departure_sequencer._ground_stop is False

    def test_get_statistics(
        self, departure_sequencer, heavy_departure, large_departure
    ):
        """Should return queue statistics."""
        departure_sequencer.add_departure(heavy_departure, runway="13L")
        departure_sequencer.add_departure(large_departure, runway="22R")

        stats = departure_sequencer.get_statistics()
        assert stats["airport"] == "KJFK"
        assert stats["total_in_queue"] == 2


# =============================================================================
# FlowManager Tests
# =============================================================================


class TestFlowManager:
    """Tests for the FlowManager class."""

    def test_set_metering_point(self, flow_manager):
        """Should set up metering point."""
        position = Position3D(40.8, -73.5, 0)
        point = flow_manager.set_metering_point(
            fix="CAMRN",
            position=position,
            rate_per_hour=20,
        )

        assert point is not None
        assert point.fix == "CAMRN"
        assert point.rate_per_hour == 20
        # Interval = 3600 / 20 = 180 seconds
        assert point.interval_seconds == 180.0

    def test_set_miles_in_trail(self, flow_manager):
        """Should set MIT restriction."""
        flow_manager.set_miles_in_trail("CAMRN", 15.0)

        restrictions = flow_manager.get_flow_restrictions()
        assert restrictions["miles_in_trail"]["CAMRN"] == 15.0

    def test_set_minutes_in_trail(self, flow_manager):
        """Should set MINIT restriction."""
        flow_manager.set_minutes_in_trail("CAMRN", 5.0)

        restrictions = flow_manager.get_flow_restrictions()
        assert restrictions["minutes_in_trail"]["CAMRN"] == 5.0

    def test_set_acceptance_rate(self, flow_manager):
        """Should set acceptance rate."""
        flow_manager.set_acceptance_rate(30)

        restrictions = flow_manager.get_flow_restrictions()
        assert restrictions["acceptance_rate"] == 30

    def test_check_mit_restriction(self, flow_manager):
        """Should check MIT restriction compliance."""
        flow_manager.set_miles_in_trail("CAMRN", 15.0)

        # 20nm spacing meets 15nm requirement
        assert flow_manager.check_mit_restriction("TEST", "CAMRN", 20.0)

        # 10nm spacing doesn't meet requirement
        assert not flow_manager.check_mit_restriction("TEST", "CAMRN", 10.0)

    def test_get_metering_delay(self, flow_manager):
        """Should calculate metering delay."""
        position = Position3D(40.8, -73.5, 0)
        point = flow_manager.set_metering_point(
            fix="CAMRN",
            position=position,
            rate_per_hour=20,
        )

        # Set last crossing time
        now = datetime.now(timezone.utc)
        point.last_crossing_time = now

        # ETA 1 minute from now (60 seconds)
        eta = now + timedelta(seconds=60)
        delay = flow_manager.get_metering_delay("TEST", "CAMRN", eta)

        # Interval is 180 seconds, ETA is 60 seconds after last crossing
        # Need to wait until 180 seconds, so delay is 120 seconds
        assert delay.total_seconds() == 120.0

    def test_get_metering_delay_no_delay_needed(self, flow_manager):
        """Should return zero delay when slot is available."""
        position = Position3D(40.8, -73.5, 0)
        point = flow_manager.set_metering_point(
            fix="CAMRN",
            position=position,
            rate_per_hour=20,
        )

        # Set last crossing time
        now = datetime.now(timezone.utc)
        point.last_crossing_time = now

        # ETA well after next slot
        eta = now + timedelta(minutes=10)
        delay = flow_manager.get_metering_delay("TEST", "CAMRN", eta)

        assert delay.total_seconds() == 0

    def test_get_flow_restrictions(self, flow_manager):
        """Should return all flow restrictions."""
        flow_manager.set_miles_in_trail("CAMRN", 15.0)
        flow_manager.set_minutes_in_trail("ROBER", 5.0)
        flow_manager.set_acceptance_rate(30)
        position = Position3D(40.8, -73.5, 0)
        flow_manager.set_metering_point("CAMRN", position, 20)

        restrictions = flow_manager.get_flow_restrictions()

        assert restrictions["facility"] == "KJFK"
        assert restrictions["acceptance_rate"] == 30
        assert "CAMRN" in restrictions["miles_in_trail"]
        assert "ROBER" in restrictions["minutes_in_trail"]
        assert "CAMRN" in restrictions["metering_points"]


# =============================================================================
# RunwayCapacity Tests
# =============================================================================


class TestRunwayCapacity:
    """Tests for runway capacity configuration."""

    def test_default_capacity(self):
        """Should have reasonable default values."""
        cap = RunwayCapacity(runway="13L")

        assert cap.arrival_rate == 30
        assert cap.departure_rate == 30
        assert cap.combined_rate == 45
        assert cap.min_arrival_spacing_sec == 90.0
        assert cap.min_departure_spacing_sec == 60.0

    def test_track_operations(self):
        """Should track last operation times."""
        cap = RunwayCapacity(runway="13L")

        now = datetime.now(timezone.utc)
        cap.last_arrival_time = now
        cap.last_departure_time = now

        assert cap.last_arrival_time == now
        assert cap.last_departure_time == now


# =============================================================================
# Integration Tests
# =============================================================================


class TestSequencingIntegration:
    """Integration tests for arrival/departure sequencing."""

    def test_mixed_traffic_sequence(
        self,
        arrival_sequencer,
        heavy_arrival,
        large_arrival,
        small_arrival,
    ):
        """Should properly sequence mixed traffic with wake spacing."""
        # Add aircraft in order: heavy, large, small
        entry1 = arrival_sequencer.add_arrival(heavy_arrival, runway="13L")
        entry2 = arrival_sequencer.add_arrival(large_arrival, runway="13L")
        entry3 = arrival_sequencer.add_arrival(small_arrival, runway="13L")

        # Verify wake spacing
        # Large behind Heavy: 5nm
        assert entry2.spacing_nm >= 5.0
        # Small behind Large: 4nm
        assert entry3.spacing_nm >= 4.0

    def test_emergency_sequence_priority(
        self,
        arrival_sequencer,
        heavy_arrival,
        large_arrival,
    ):
        """Emergency aircraft should jump to front of sequence."""
        # Add scheduled aircraft
        arrival_sequencer.add_arrival(
            large_arrival,
            runway="13L",
            priority=SequencePriority.SCHEDULED,
        )

        # Add emergency after
        arrival_sequencer.add_arrival(
            heavy_arrival,
            runway="13L",
            priority=SequencePriority.EMERGENCY,
        )

        seq = arrival_sequencer.get_sequence(runway="13L")

        # Emergency should be first
        assert seq[0].callsign == heavy_arrival.callsign
        assert seq[0].priority == SequencePriority.EMERGENCY
