"""Tests for ATC facilities (Tower, TRACON, Center).

Tests verify:
- Facility creation and configuration
- Aircraft tracking and handoffs
- Tower clearance issuance
- TRACON sequencing integration
- Center sector management
"""

import pytest
from datetime import datetime

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.airport import create_kjfk
from atcsim.entities.clearance import ClearanceType
from atcsim.atc.controller import (
    ControllerPosition,
    PositionType,
    PositionStatus,
    SectorBoundary,
)
from atcsim.atc.facility import (
    ATCFacility,
    Tower,
    TRACON,
    Center,
    Sector,
    FacilityType,
    FacilityStatus,
    create_n90_tracon,
    create_zny_center,
)
from atcsim.atc.separation import ConflictSeverity


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def jfk_airport():
    """Create JFK airport."""
    return create_kjfk()


@pytest.fixture
def jfk_tower(jfk_airport):
    """Create JFK tower facility."""
    return Tower(jfk_airport)


@pytest.fixture
def n90_tracon():
    """Create N90 TRACON."""
    return create_n90_tracon()


@pytest.fixture
def zny_center():
    """Create ZNY Center."""
    return create_zny_center()


@pytest.fixture
def test_aircraft() -> Aircraft:
    """Create a test aircraft."""
    return Aircraft(
        callsign="AAL100",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.7, -73.8, 5000),
            velocity=Velocity3D(150, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


@pytest.fixture
def departing_aircraft() -> Aircraft:
    """Create an aircraft ready for departure."""
    return Aircraft(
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


@pytest.fixture
def sector_boundary() -> SectorBoundary:
    """Create a sample sector boundary."""
    return SectorBoundary(
        north_lat=41.5,
        south_lat=40.0,
        east_lon=-72.5,
        west_lon=-74.5,
        floor_ft=0,
        ceiling_ft=17000,
    )


# =============================================================================
# ATCFacility Base Tests
# =============================================================================


class TestATCFacility:
    """Tests for the ATCFacility base class."""

    def test_add_position(self):
        """Should add controller position to facility."""
        facility = ATCFacility(identifier="TEST")
        position = ControllerPosition(
            position_id="LC1",
            position_type=PositionType.LOCAL_CONTROL,
        )
        facility.add_position(position)

        assert "LC1" in facility.positions
        assert facility.positions["LC1"].facility == "TEST"

    def test_add_sector(self, sector_boundary):
        """Should add sector to facility."""
        facility = ATCFacility(identifier="TEST")
        sector = Sector(
            id="SEC1",
            name="Test Sector",
            facility="TEST",
            boundary=sector_boundary,
            floor_ft=0,
            ceiling_ft=10000,
        )
        facility.add_sector(sector)

        assert "SEC1" in facility.sectors

    def test_track_aircraft(self, test_aircraft):
        """Should track aircraft and assign to position."""
        facility = ATCFacility(identifier="TEST")
        position = ControllerPosition(
            position_id="LC1",
            position_type=PositionType.LOCAL_CONTROL,
        )
        position.open()
        facility.add_position(position)

        facility.track_aircraft(test_aircraft, "LC1")

        assert test_aircraft.callsign in facility.aircraft_tracked
        assert facility.aircraft_tracked[test_aircraft.callsign] == "LC1"
        assert position.has_aircraft(test_aircraft.callsign)

    def test_drop_track(self, test_aircraft):
        """Should remove aircraft from tracking."""
        facility = ATCFacility(identifier="TEST")
        position = ControllerPosition(
            position_id="LC1",
            position_type=PositionType.LOCAL_CONTROL,
        )
        position.open()
        facility.add_position(position)
        facility.track_aircraft(test_aircraft, "LC1")

        facility.drop_track(test_aircraft.callsign)

        assert test_aircraft.callsign not in facility.aircraft_tracked
        assert not position.has_aircraft(test_aircraft.callsign)

    def test_get_position_for_aircraft(self, test_aircraft):
        """Should retrieve position responsible for aircraft."""
        facility = ATCFacility(identifier="TEST")
        position = ControllerPosition(
            position_id="LC1",
            position_type=PositionType.LOCAL_CONTROL,
        )
        position.open()
        facility.add_position(position)
        facility.track_aircraft(test_aircraft, "LC1")

        result = facility.get_position_for_aircraft(test_aircraft)
        assert result == position

    def test_get_sector_for_position(self, sector_boundary):
        """Should find sector containing a position."""
        facility = ATCFacility(identifier="TEST")
        sector = Sector(
            id="SEC1",
            name="Test Sector",
            facility="TEST",
            boundary=sector_boundary,
            floor_ft=0,
            ceiling_ft=17000,
        )
        facility.add_sector(sector)

        pos_inside = Position3D(40.75, -73.5, 10000)
        pos_outside = Position3D(45.0, -70.0, 10000)

        assert facility.get_sector_for_position(pos_inside) == sector
        assert facility.get_sector_for_position(pos_outside) is None

    def test_facility_statistics(self, test_aircraft):
        """Should return facility statistics."""
        facility = ATCFacility(
            identifier="TEST",
            facility_type=FacilityType.TRACON,
        )
        position = ControllerPosition(
            position_id="LC1",
            position_type=PositionType.LOCAL_CONTROL,
        )
        position.open()
        facility.add_position(position)
        facility.track_aircraft(test_aircraft, "LC1")

        stats = facility.get_statistics()
        assert stats["facility"] == "TEST"
        assert stats["type"] == "TRACON"
        assert stats["positions_open"] == 1
        assert stats["aircraft_tracked"] == 1


# =============================================================================
# Tower Tests
# =============================================================================


class TestTower:
    """Tests for the Tower facility class."""

    def test_tower_initialization(self, jfk_tower):
        """Tower should initialize with correct settings."""
        assert jfk_tower.facility_type == FacilityType.TOWER
        assert jfk_tower.identifier == "KJFK"
        assert jfk_tower.primary_airport == "KJFK"
        assert jfk_tower.separation_manager is not None

    def test_tower_standard_positions(self, jfk_tower):
        """Tower should have standard positions."""
        assert "CD" in jfk_tower.positions  # Clearance Delivery
        assert "GC" in jfk_tower.positions  # Ground Control
        assert "LC" in jfk_tower.positions  # Local Control

        cd = jfk_tower.positions["CD"]
        assert cd.position_type == PositionType.CLEARANCE_DELIVERY

    def test_issue_ifr_clearance(self, jfk_tower, departing_aircraft):
        """Tower should issue IFR clearance."""
        clearance = jfk_tower.issue_ifr_clearance(
            departing_aircraft,
            destination="KLAX",
            route=["DEEZZ", "J80", "KEAVY"],
            altitude=35000,
            squawk="1234",
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.IFR_CLEARANCE
        assert clearance.aircraft_callsign == departing_aircraft.callsign
        assert clearance.squawk_code == "1234"

    def test_issue_taxi_clearance(self, jfk_tower, departing_aircraft):
        """Tower should issue taxi clearance."""
        clearance = jfk_tower.issue_taxi_clearance(
            departing_aircraft,
            runway="13L",
            taxi_route=["A", "B", "J"],
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.TAXI
        assert clearance.runway == "13L"

    def test_issue_takeoff_clearance(self, jfk_tower, departing_aircraft):
        """Tower should issue takeoff clearance."""
        clearance = jfk_tower.issue_takeoff_clearance(
            departing_aircraft,
            runway="13L",
            heading=140,
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.TAKEOFF
        assert clearance.runway == "13L"
        assert clearance.heading == 140

    def test_issue_landing_clearance(self, jfk_tower, test_aircraft):
        """Tower should issue landing clearance."""
        clearance = jfk_tower.issue_landing_clearance(
            test_aircraft,
            runway="13L",
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.LAND
        assert clearance.runway == "13L"


# =============================================================================
# TRACON Tests
# =============================================================================


class TestTRACON:
    """Tests for the TRACON facility class."""

    def test_tracon_initialization(self, n90_tracon):
        """TRACON should initialize with correct settings."""
        assert n90_tracon.facility_type == FacilityType.TRACON
        assert n90_tracon.identifier == "N90"
        assert "KJFK" in n90_tracon.airports_served
        assert n90_tracon.separation_manager is not None

    def test_tracon_has_positions(self, n90_tracon):
        """TRACON should have approach/departure positions."""
        assert "JFK_APP" in n90_tracon.positions
        assert "JFK_DEP" in n90_tracon.positions
        assert "EWR_APP" in n90_tracon.positions

    def test_tracon_airport_sequencing(self, n90_tracon):
        """TRACON should have sequencers for airports."""
        jfk_arr = n90_tracon.get_arrival_sequencer("KJFK")
        jfk_dep = n90_tracon.get_departure_sequencer("KJFK")
        jfk_flow = n90_tracon.get_flow_manager("KJFK")

        assert jfk_arr is not None
        assert jfk_dep is not None
        assert jfk_flow is not None

    def test_sequence_arrival(self, n90_tracon, test_aircraft):
        """TRACON should sequence arrivals."""
        entry = n90_tracon.sequence_arrival(
            test_aircraft,
            airport="KJFK",
            runway="13L",
        )

        assert entry is not None
        assert entry.callsign == test_aircraft.callsign
        assert entry.runway == "13L"

    def test_issue_approach_clearance(self, n90_tracon, test_aircraft):
        """TRACON should issue approach clearance."""
        # First add to sequence
        n90_tracon.sequence_arrival(test_aircraft, "KJFK", "13L")

        clearance = n90_tracon.issue_approach_clearance(
            test_aircraft,
            approach="ILS13L",
            runway="13L",
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.APPROACH
        assert clearance.runway == "13L"

    def test_issue_altitude(self, n90_tracon, test_aircraft):
        """TRACON should issue altitude clearance."""
        clearance = n90_tracon.issue_altitude(
            test_aircraft,
            altitude=5000,
            climb=False,
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.DESCEND_MAINTAIN
        assert clearance.altitude == 5000

    def test_issue_heading(self, n90_tracon, test_aircraft):
        """TRACON should issue heading clearance."""
        clearance = n90_tracon.issue_heading(
            test_aircraft,
            heading=270,
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.HEADING
        assert clearance.heading == 270

    def test_issue_direct(self, n90_tracon, test_aircraft):
        """TRACON should issue direct-to clearance."""
        clearance = n90_tracon.issue_direct(
            test_aircraft,
            fix="CAMRN",
        )

        assert clearance is not None
        assert clearance.clearance_type == ClearanceType.DIRECT
        assert clearance.fix == "CAMRN"


# =============================================================================
# Center Tests
# =============================================================================


class TestCenter:
    """Tests for the Center (ARTCC) facility class."""

    def test_center_initialization(self, zny_center):
        """Center should initialize with correct settings."""
        assert zny_center.facility_type == FacilityType.CENTER
        assert zny_center.identifier == "ZNY"
        assert zny_center.separation_manager is not None
        # Enroute uses 5nm separation
        assert not zny_center.separation_manager.is_terminal

    def test_center_has_sectors(self, zny_center):
        """Center should have sectors defined."""
        assert len(zny_center.sectors) > 0
        assert "32" in zny_center.sectors  # Sparta High

    def test_center_sector_has_position(self, zny_center):
        """Each sector should have an assigned position."""
        for sector_id, sector in zny_center.sectors.items():
            assert sector.assigned_position is not None
            assert sector.assigned_position in zny_center.positions

    def test_create_sector(self, sector_boundary):
        """Center should create sectors with positions."""
        center = Center(
            identifier="ZNY",
            name="New York Center",
            boundary=sector_boundary,
        )

        sector = center.create_sector(
            sector_id="99",
            name="Test Sector",
            boundary=sector_boundary,
            floor_ft=24000,
            ceiling_ft=60000,
        )

        assert sector is not None
        assert "99" in center.sectors
        assert "R99" in center.positions  # Radar position created


# =============================================================================
# Handoff Integration Tests
# =============================================================================


class TestFacilityHandoffs:
    """Tests for handoffs within facilities."""

    def test_initiate_handoff_within_facility(self, jfk_tower, departing_aircraft):
        """Should initiate handoff between positions."""
        # Open positions
        jfk_tower.positions["GC"].open()
        jfk_tower.positions["LC"].open()

        # Track aircraft on ground control
        jfk_tower.track_aircraft(departing_aircraft, "GC")

        # Initiate handoff to local control
        handoff = jfk_tower.initiate_handoff(
            departing_aircraft.callsign,
            "LC",
            departing_aircraft,
        )

        assert handoff is not None
        assert handoff.from_position == "GC"
        assert handoff.to_position == "LC"

    def test_accept_handoff(self, jfk_tower, departing_aircraft):
        """Should accept handoff."""
        jfk_tower.positions["GC"].open()
        jfk_tower.positions["LC"].open()
        jfk_tower.track_aircraft(departing_aircraft, "GC")

        jfk_tower.initiate_handoff(departing_aircraft.callsign, "LC")
        accepted = jfk_tower.accept_handoff(departing_aircraft.callsign)

        assert accepted is not None
        assert accepted.accepted_at is not None

    def test_complete_handoff(self, jfk_tower, departing_aircraft):
        """Should complete handoff and transfer aircraft."""
        jfk_tower.positions["GC"].open()
        jfk_tower.positions["LC"].open()
        jfk_tower.track_aircraft(departing_aircraft, "GC")

        jfk_tower.initiate_handoff(departing_aircraft.callsign, "LC")
        jfk_tower.accept_handoff(departing_aircraft.callsign)
        completed = jfk_tower.complete_handoff(departing_aircraft.callsign)

        assert completed is not None
        # Aircraft should now be with LC
        assert jfk_tower.aircraft_tracked[departing_aircraft.callsign] == "LC"


# =============================================================================
# Conflict Detection Integration Tests
# =============================================================================


class TestFacilityConflictDetection:
    """Tests for conflict detection in facilities."""

    def test_check_conflicts_no_conflicts(self, jfk_tower, test_aircraft):
        """Should return empty list when no conflicts."""
        jfk_tower.positions["LC"].open()
        jfk_tower.track_aircraft(test_aircraft, "LC")

        conflicts = jfk_tower.check_conflicts()
        assert conflicts == []

    def test_check_conflicts_with_conflict(self, jfk_tower):
        """Should detect conflicts between aircraft."""
        jfk_tower.positions["LC"].open()

        # Create two aircraft very close together
        ac1 = Aircraft(
            callsign="CONF1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.6398, -73.7789, 2000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )
        ac2 = Aircraft(
            callsign="CONF2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.6399, -73.7790, 2050),  # Very close
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )

        jfk_tower.track_aircraft(ac1, "LC")
        jfk_tower.track_aircraft(ac2, "LC")

        conflicts = jfk_tower.check_conflicts()
        # Should detect at least one conflict
        assert len(conflicts) > 0


# =============================================================================
# Factory Function Tests
# =============================================================================


class TestFactoryFunctions:
    """Tests for facility factory functions."""

    def test_create_n90_tracon(self):
        """N90 factory should create valid TRACON."""
        tracon = create_n90_tracon()

        assert tracon.identifier == "N90"
        assert tracon.name == "New York TRACON"
        assert "KJFK" in tracon.airports_served
        assert "KLGA" in tracon.airports_served
        assert "KEWR" in tracon.airports_served
        assert "KTEB" in tracon.airports_served

        # Should have sequencers for major airports
        assert tracon.get_arrival_sequencer("KJFK") is not None
        assert tracon.get_arrival_sequencer("KLGA") is not None
        assert tracon.get_arrival_sequencer("KEWR") is not None

    def test_create_zny_center(self):
        """ZNY factory should create valid Center."""
        center = create_zny_center()

        assert center.identifier == "ZNY"
        assert center.name == "New York Center"
        assert center.facility_type == FacilityType.CENTER

        # Should have high-altitude sectors
        assert "32" in center.sectors  # Sparta High
        assert "56" in center.sectors  # Kennedy High
        assert "17" in center.sectors  # Hampton High


# =============================================================================
# Radar Availability Tests (FAA 7110.65 Chapter 6)
# =============================================================================


class TestRadarAvailability:
    """Tests for radar availability tracking per FAA 7110.65 Chapter 6."""

    def test_radar_available_by_default(self):
        """Radar should be available by default."""
        facility = ATCFacility(identifier="TEST")
        assert facility.radar_available is True
        assert facility.is_radar_operational() is True
        assert facility.radar_failure_time is None

    def test_set_radar_failure(self):
        """Should mark radar as failed."""
        facility = ATCFacility(identifier="TEST")

        facility.set_radar_failure()

        assert facility.radar_available is False
        assert facility.is_radar_operational() is False
        assert facility.radar_failure_time is not None

    def test_restore_radar(self):
        """Should restore radar after failure."""
        facility = ATCFacility(identifier="TEST")
        facility.set_radar_failure()

        facility.restore_radar()

        assert facility.radar_available is True
        assert facility.is_radar_operational() is True
        assert facility.radar_failure_time is None

    def test_radar_failure_time_recorded(self):
        """Should record time of radar failure."""
        from datetime import datetime

        facility = ATCFacility(identifier="TEST")
        before = datetime.now()

        facility.set_radar_failure()

        after = datetime.now()
        assert facility.radar_failure_time is not None
        assert before <= facility.radar_failure_time <= after

    def test_tower_radar_tracking(self, jfk_tower):
        """Tower should track radar availability."""
        assert jfk_tower.is_radar_operational() is True

        jfk_tower.set_radar_failure()
        assert jfk_tower.is_radar_operational() is False

        jfk_tower.restore_radar()
        assert jfk_tower.is_radar_operational() is True

    def test_tracon_radar_tracking(self, n90_tracon):
        """TRACON should track radar availability."""
        assert n90_tracon.is_radar_operational() is True

        n90_tracon.set_radar_failure()
        assert n90_tracon.is_radar_operational() is False

    def test_center_radar_tracking(self, zny_center):
        """Center should track radar availability."""
        assert zny_center.is_radar_operational() is True

        zny_center.set_radar_failure()
        assert zny_center.is_radar_operational() is False
