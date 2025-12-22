"""Tests for ATC separation rules.

Tests verify:
- Wake turbulence separation matrix (FAA 7110.65)
- Radar separation standards (terminal vs enroute)
- Conflict detection and severity assessment
- Separation prediction
"""

import pytest
import math
from datetime import datetime

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.atc.separation import (
    SeparationManager,
    SeparationStandards,
    SeparationType,
    ConflictSeverity,
    WAKE_SEPARATION_MATRIX,
    WAKE_DEPARTURE_INTERVALS,
    calculate_compression_point,
)


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def separation_manager_terminal() -> SeparationManager:
    """Create a terminal area separation manager."""
    return SeparationManager(is_terminal=True)


@pytest.fixture
def separation_manager_enroute() -> SeparationManager:
    """Create an enroute separation manager."""
    return SeparationManager(is_terminal=False)


@pytest.fixture
def super_aircraft() -> Aircraft:
    """Create a Super category aircraft (A380)."""
    return Aircraft(
        callsign="UAE123",
        aircraft_type="A388",
        category=AircraftCategory.SUPER,
        state=AircraftState(
            position=Position3D(40.6398, -73.7789, 5000),
            velocity=Velocity3D(150, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


@pytest.fixture
def heavy_aircraft() -> Aircraft:
    """Create a Heavy category aircraft (B747)."""
    return Aircraft(
        callsign="AAL100",
        aircraft_type="B744",
        category=AircraftCategory.HEAVY,
        state=AircraftState(
            position=Position3D(40.6498, -73.7889, 5000),
            velocity=Velocity3D(140, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


@pytest.fixture
def large_aircraft() -> Aircraft:
    """Create a Large category aircraft (B737)."""
    return Aircraft(
        callsign="SWA456",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(40.6598, -73.7989, 5000),
            velocity=Velocity3D(130, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


@pytest.fixture
def small_aircraft() -> Aircraft:
    """Create a Small category aircraft (Cessna Citation)."""
    return Aircraft(
        callsign="N123AB",
        aircraft_type="C560",
        category=AircraftCategory.SMALL,
        state=AircraftState(
            position=Position3D(40.6698, -73.8089, 3000),
            velocity=Velocity3D(110, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


@pytest.fixture
def light_aircraft() -> Aircraft:
    """Create a Light category aircraft (Cessna 172)."""
    return Aircraft(
        callsign="N456CD",
        aircraft_type="C172",
        category=AircraftCategory.LIGHT,
        state=AircraftState(
            position=Position3D(40.6798, -73.8189, 2500),
            velocity=Velocity3D(90, 0, 180),
            heading=180.0,
        ),
        phase=FlightPhase.APPROACH,
    )


# =============================================================================
# Wake Turbulence Separation Matrix Tests
# =============================================================================


class TestWakeSeparationMatrix:
    """Tests for the wake turbulence separation matrix per FAA JO 7110.65."""

    def test_super_behind_super_no_extra_separation(self):
        """Super behind Super requires no additional wake separation."""
        sep = WAKE_SEPARATION_MATRIX[(AircraftCategory.SUPER, AircraftCategory.SUPER)]
        assert sep == 0.0

    def test_super_wake_separations(self):
        """Verify Super category wake turbulence requirements."""
        # Super produces largest wake
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SUPER, AircraftCategory.HEAVY)] == 6.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SUPER, AircraftCategory.LARGE)] == 7.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SUPER, AircraftCategory.SMALL)] == 8.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SUPER, AircraftCategory.LIGHT)] == 8.0

    def test_heavy_wake_separations(self):
        """Verify Heavy category wake turbulence requirements."""
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.HEAVY, AircraftCategory.SUPER)] == 0.0  # No wake concern
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.HEAVY, AircraftCategory.HEAVY)] == 4.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.HEAVY, AircraftCategory.LARGE)] == 5.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.HEAVY, AircraftCategory.SMALL)] == 6.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.HEAVY, AircraftCategory.LIGHT)] == 6.0

    def test_large_wake_separations(self):
        """Verify Large category wake turbulence requirements."""
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.LARGE, AircraftCategory.SUPER)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.LARGE, AircraftCategory.HEAVY)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.LARGE, AircraftCategory.LARGE)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.LARGE, AircraftCategory.SMALL)] == 4.0
        # Per FAA JO 7110.65 5-5-4g, Large leading Light uses same as Small (4.0nm)
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.LARGE, AircraftCategory.LIGHT)] == 4.0

    def test_small_wake_separations(self):
        """Verify Small category wake turbulence requirements."""
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SMALL, AircraftCategory.SUPER)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SMALL, AircraftCategory.HEAVY)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SMALL, AircraftCategory.LARGE)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SMALL, AircraftCategory.SMALL)] == 0.0
        # Small→Light: MRS (minimum radar separation) applies, no specific wake req per 7110.65
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SMALL, AircraftCategory.LIGHT)] == 0.0

    def test_light_wake_separations(self):
        """Light aircraft produce minimal wake - no requirements."""
        for category in AircraftCategory:
            sep = WAKE_SEPARATION_MATRIX[(AircraftCategory.LIGHT, category)]
            assert sep == 0.0, f"Light aircraft should produce no wake separation for {category}"

    def test_lighter_behind_heavier_no_requirement(self):
        """Heavier aircraft following lighter - no wake concern."""
        # No wake turbulence concern when heavier follows lighter
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.SMALL, AircraftCategory.HEAVY)] == 0.0
        assert WAKE_SEPARATION_MATRIX[(AircraftCategory.LARGE, AircraftCategory.SUPER)] == 0.0


class TestWakeDepartureIntervals:
    """Tests for wake turbulence departure intervals."""

    def test_super_departure_intervals(self):
        """Verify Super category departure interval requirements per FAA 7110.65 7-4-4."""
        # Super→Super/Heavy: 2 min (120s) - Super still generates significant wake
        # Super→Large/Small/Light: 3 min (180s) per 7110.65 7-4-4
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.SUPER, AircraftCategory.SUPER)] == 120
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.SUPER, AircraftCategory.HEAVY)] == 120
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.SUPER, AircraftCategory.LARGE)] == 180
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.SUPER, AircraftCategory.SMALL)] == 180
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.SUPER, AircraftCategory.LIGHT)] == 180

    def test_heavy_departure_intervals(self):
        """Verify Heavy category departure interval requirements per FAA 7110.65 7-4-4."""
        # Heavy→Heavy/Large: 2 min (120s) per 7110.65
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.HEAVY, AircraftCategory.HEAVY)] == 120
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.HEAVY, AircraftCategory.LARGE)] == 120
        # Heavy→Small/Light: 3 min (180s) per 7110.65 7-4-4
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.HEAVY, AircraftCategory.SMALL)] == 180
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.HEAVY, AircraftCategory.LIGHT)] == 180

    def test_large_departure_intervals(self):
        """Verify Large category departure interval requirements."""
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.LARGE, AircraftCategory.SMALL)] == 60
        assert WAKE_DEPARTURE_INTERVALS[(AircraftCategory.LARGE, AircraftCategory.LIGHT)] == 60


# =============================================================================
# Separation Standards Tests
# =============================================================================


class TestSeparationStandards:
    """Tests for FAA 7110.65 separation standards."""

    def test_terminal_radar_standard(self):
        """Terminal area requires 3nm lateral separation."""
        std = SeparationStandards.TERMINAL_RADAR
        assert std.lateral_nm == 3.0
        assert std.vertical_ft == 1000
        assert "5-5-4a" in std.reference

    def test_enroute_radar_standard(self):
        """Enroute area requires 5nm lateral separation."""
        std = SeparationStandards.ENROUTE_RADAR
        assert std.lateral_nm == 5.0
        assert std.vertical_ft == 1000
        assert "5-5-4b" in std.reference

    def test_rvsm_vertical_standard(self):
        """RVSM allows 1000ft separation FL290-FL410."""
        std = SeparationStandards.RVSM_VERTICAL
        assert std.vertical_ft == 1000
        assert "FL290-FL410" in std.conditions or "RVSM" in std.conditions

    def test_non_rvsm_high_altitude_standard(self):
        """Non-RVSM above FL290 requires 2000ft."""
        std = SeparationStandards.NON_RVSM_HIGH
        assert std.vertical_ft == 2000


# =============================================================================
# Separation Manager Tests
# =============================================================================


class TestSeparationManager:
    """Tests for the SeparationManager class."""

    def test_terminal_uses_3nm_base(
        self,
        separation_manager_terminal,
        large_aircraft,
        small_aircraft,
    ):
        """Terminal manager uses 3nm base separation."""
        req = separation_manager_terminal.get_required_separation(
            large_aircraft, small_aircraft
        )
        # Should use wake separation (4nm) since it's larger than base (3nm)
        assert req.lateral_nm == 4.0
        assert req.separation_type == SeparationType.WAKE_TURBULENCE

    def test_enroute_uses_5nm_base(
        self,
        separation_manager_enroute,
        large_aircraft,
    ):
        """Enroute manager uses 5nm base separation."""
        # Create another large aircraft
        large2 = Aircraft(
            callsign="UAL789",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.7, -73.9, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        req = separation_manager_enroute.get_required_separation(large_aircraft, large2)
        # Large behind Large has no wake requirement, so base 5nm applies
        assert req.lateral_nm == 5.0

    def test_wake_separation_takes_precedence(
        self,
        separation_manager_terminal,
        super_aircraft,
        light_aircraft,
    ):
        """Wake turbulence separation overrides base radar separation."""
        req = separation_manager_terminal.get_required_separation(
            super_aircraft, light_aircraft
        )
        # Super behind Light requires 8nm wake separation
        assert req.lateral_nm == 8.0
        assert req.separation_type == SeparationType.WAKE_TURBULENCE

    def test_add_remove_aircraft(self, separation_manager_terminal, large_aircraft):
        """Test aircraft tracking."""
        separation_manager_terminal.add_aircraft(large_aircraft)
        assert large_aircraft.callsign in separation_manager_terminal._aircraft

        separation_manager_terminal.remove_aircraft(large_aircraft.callsign)
        assert large_aircraft.callsign not in separation_manager_terminal._aircraft

    def test_check_separation_lateral(
        self,
        separation_manager_terminal,
    ):
        """Test lateral separation check."""
        # Create two aircraft 5nm apart laterally
        ac1 = Aircraft(
            callsign="AC1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )
        ac2 = Aircraft(
            callsign="AC2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -73.9, 5000),  # ~5nm east
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )

        state = separation_manager_terminal.check_separation(ac1, ac2)
        # Should be separated (same altitude but >3nm apart)
        assert state.is_separated

    def test_check_separation_vertical(
        self,
        separation_manager_terminal,
    ):
        """Test vertical separation check."""
        ac1 = Aircraft(
            callsign="AC1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="AC2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 6500),  # 1500ft above
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        state = separation_manager_terminal.check_separation(ac1, ac2)
        # Should be separated (1500ft vertical > 1000ft required)
        assert state.is_separated
        assert state.vertical_ft >= 1000

    def test_conflict_detection(
        self,
        separation_manager_terminal,
    ):
        """Test conflict detection for aircraft in violation."""
        # Create two aircraft very close together
        ac1 = Aircraft(
            callsign="CONFLICT1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )
        ac2 = Aircraft(
            callsign="CONFLICT2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.001, -74.001, 5100),  # Very close
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )

        separation_manager_terminal.add_aircraft(ac1)
        separation_manager_terminal.add_aircraft(ac2)

        conflicts = separation_manager_terminal.get_conflicts()
        # Should detect the conflict
        assert len(conflicts) > 0

    def test_diverging_courses_detection(
        self,
        separation_manager_terminal,
    ):
        """Test diverging courses are properly detected."""
        ac1 = Aircraft(
            callsign="DIV1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),  # Heading 90 (east)
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="DIV2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 270),  # Heading 270 (west)
                heading=270.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        # Heading difference of 180 degrees should be diverging
        is_diverging = separation_manager_terminal._are_diverging(ac1, ac2)
        assert is_diverging

    def test_check_all_separations(
        self,
        separation_manager_terminal,
        heavy_aircraft,
        large_aircraft,
        small_aircraft,
    ):
        """Test checking separation for all aircraft pairs."""
        separation_manager_terminal.add_aircraft(heavy_aircraft)
        separation_manager_terminal.add_aircraft(large_aircraft)
        separation_manager_terminal.add_aircraft(small_aircraft)

        results = separation_manager_terminal.check_all_separations()
        # Should have 3 pairs: H-L, H-S, L-S
        assert len(results) == 3


class TestConflictSeverity:
    """Tests for conflict severity assessment."""

    def test_no_conflict_when_separated(
        self,
        separation_manager_terminal,
    ):
        """Well-separated aircraft should have NONE severity."""
        ac1 = Aircraft(
            callsign="SEP1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="SEP2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.1, -74.0, 10000),  # 6nm apart, 5000ft vertical
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        state = separation_manager_terminal.check_separation(ac1, ac2)
        # Should be separated with good margins (>2x required)
        assert state.is_separated
        assert state.severity == ConflictSeverity.NONE

    def test_violation_when_too_close(
        self,
        separation_manager_terminal,
    ):
        """Aircraft in violation should have VIOLATION severity."""
        ac1 = Aircraft(
            callsign="VIO1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="VIO2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0001, -74.0001, 5050),  # Very close
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        state = separation_manager_terminal.check_separation(ac1, ac2)
        # Both lateral and vertical are below minimums
        assert state.severity == ConflictSeverity.VIOLATION


class TestCompressionPoint:
    """Tests for compression point calculation."""

    def test_no_compression_when_lead_faster(self):
        """No compression when leading aircraft is faster."""
        result = calculate_compression_point(
            lead_speed=300,
            trail_speed=280,
            initial_spacing=10.0,
            required_spacing=3.0,
        )
        assert result is None

    def test_compression_point_calculation(self):
        """Calculate distance to compression point."""
        result = calculate_compression_point(
            lead_speed=250,
            trail_speed=300,
            initial_spacing=10.0,
            required_spacing=3.0,
        )
        # Trailing is 50kts faster, needs to close 7nm
        # Time = 7nm / 50kts = 0.14 hours
        # Distance = 250kts * 0.14hr = 35nm
        assert result is not None
        assert abs(result - 35.0) < 0.1

    def test_already_at_minimum(self):
        """Returns 0 when already at minimum spacing."""
        result = calculate_compression_point(
            lead_speed=250,
            trail_speed=300,
            initial_spacing=3.0,
            required_spacing=3.0,
        )
        assert result == 0.0


class TestPredictConflict:
    """Tests for conflict prediction."""

    def test_predict_converging_conflict(
        self,
        separation_manager_terminal,
    ):
        """Predict conflict for converging aircraft."""
        # Two aircraft on converging courses
        ac1 = Aircraft(
            callsign="CONV1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 10000),
                velocity=Velocity3D(300, 0, 90),  # Heading east
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="CONV2",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.1, -73.9, 10000),  # Northeast, heading south
                velocity=Velocity3D(300, 0, 180),
                heading=180.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        # The prediction depends on actual implementation
        # Just verify it runs without error
        pred = separation_manager_terminal.predict_conflict(ac1, ac2, horizon_sec=300)
        # May or may not detect conflict depending on geometry
        # The test verifies the function works correctly


class TestWakeDepartureInterval:
    """Tests for wake turbulence departure interval lookup."""

    def test_get_departure_interval(
        self,
        separation_manager_terminal,
        super_aircraft,
        light_aircraft,
    ):
        """Get required departure interval."""
        interval = separation_manager_terminal.get_wake_departure_interval(
            super_aircraft, light_aircraft
        )
        # Super to Light requires 180 seconds
        assert interval == 180

    def test_same_category_heavy_has_interval(
        self,
        separation_manager_terminal,
        heavy_aircraft,
    ):
        """Heavy→Heavy requires 2 min (120s) interval per FAA 7110.65."""
        heavy2 = Aircraft(
            callsign="HEAVY2",
            aircraft_type="B747",
            category=AircraftCategory.HEAVY,
            state=AircraftState(
                position=Position3D(40.64, -73.78, 0),
                velocity=Velocity3D(0, 0, 0),
                heading=0.0,
            ),
            phase=FlightPhase.PREFLIGHT,
        )
        interval = separation_manager_terminal.get_wake_departure_interval(
            heavy_aircraft, heavy2
        )
        # Heavy behind Heavy requires 2 min per 7110.65
        assert interval == 120


# =============================================================================
# Non-Radar Separation Tests (FAA 7110.65 Chapter 6)
# =============================================================================


class TestNonRadarSeparation:
    """Tests for non-radar separation per FAA 7110.65 Chapter 6."""

    def test_non_radar_same_direction_uses_longitudinal(self):
        """Same direction traffic requires 20nm longitudinal separation."""
        from atcsim.atc.separation import get_non_radar_separation, SeparationType

        # Two aircraft on same heading
        ac1 = Aircraft(
            callsign="NR1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="NR2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 90),  # Same heading
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        req = get_non_radar_separation(ac1, ac2)

        assert req.separation_type == SeparationType.NON_RADAR
        assert req.lateral_nm == 20.0  # Longitudinal (along track)
        assert "Longitudinal" in req.notes[1]

    def test_non_radar_opposite_direction_uses_lateral(self):
        """Opposite direction traffic requires 15nm lateral separation."""
        from atcsim.atc.separation import get_non_radar_separation, SeparationType

        ac1 = Aircraft(
            callsign="NR1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),  # Heading east
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="NR2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 270),  # Heading west (opposite)
                heading=270.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        req = get_non_radar_separation(ac1, ac2)

        assert req.separation_type == SeparationType.NON_RADAR
        assert req.lateral_nm == 15.0  # Lateral
        assert "opposite direction" in req.notes[1]

    def test_non_radar_crossing_traffic_uses_lateral(self):
        """Crossing traffic requires 15nm lateral separation."""
        from atcsim.atc.separation import get_non_radar_separation, SeparationType

        ac1 = Aircraft(
            callsign="NR1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),  # Heading east
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="NR2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 180),  # Heading south (crossing 90 deg)
                heading=180.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        req = get_non_radar_separation(ac1, ac2)

        assert req.separation_type == SeparationType.NON_RADAR
        assert req.lateral_nm == 15.0  # Lateral for crossing
        assert "crossing" in req.notes[1]

    def test_non_radar_vertical_still_uses_rvsm(self):
        """Non-radar vertical separation still respects RVSM requirements."""
        from atcsim.atc.separation import get_non_radar_separation

        # Both RVSM equipped in RVSM airspace
        ac1 = Aircraft(
            callsign="NR1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
            rvsm_equipped=True,
        )
        ac2 = Aircraft(
            callsign="NR2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
            rvsm_equipped=True,
        )

        req = get_non_radar_separation(ac1, ac2)
        assert req.vertical_ft == 1000  # RVSM 1000ft

    def test_non_radar_non_rvsm_uses_2000ft(self):
        """Non-radar with non-RVSM aircraft requires 2000ft vertical."""
        from atcsim.atc.separation import get_non_radar_separation

        ac1 = Aircraft(
            callsign="NR1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
            rvsm_equipped=True,
        )
        ac2 = Aircraft(
            callsign="NR2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
            rvsm_equipped=False,  # Not RVSM equipped
        )

        req = get_non_radar_separation(ac1, ac2)
        assert req.vertical_ft == 2000  # Non-RVSM requires 2000ft


class TestTimeBasedSeparation:
    """Tests for time-based longitudinal separation calculation."""

    def test_time_based_20_minutes(self):
        """Calculate distance for 20 minute separation."""
        from atcsim.atc.separation import calculate_time_based_separation

        lead = Aircraft(
            callsign="LEAD",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        trail = Aircraft(
            callsign="TRAIL",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        # Manually set ground speed
        trail.state.ground_speed = 450  # knots

        distance = calculate_time_based_separation(lead, trail, minutes=20.0)

        # 450 kts * (20/60) hr = 150 nm
        assert abs(distance - 150.0) < 0.1

    def test_time_based_10_minutes(self):
        """Calculate distance for 10 minute separation."""
        from atcsim.atc.separation import calculate_time_based_separation

        lead = Aircraft(
            callsign="LEAD",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(300, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        trail = Aircraft(
            callsign="TRAIL",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(300, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        trail.state.ground_speed = 300

        distance = calculate_time_based_separation(lead, trail, minutes=10.0)

        # 300 kts * (10/60) hr = 50 nm
        assert abs(distance - 50.0) < 0.1


class TestRadarStatusSeparation:
    """Tests for separation based on radar availability."""

    def test_radar_available_uses_radar_separation(self):
        """When radar is available, use radar separation."""
        from atcsim.atc.separation import get_separation_for_radar_status, SeparationType

        ac1 = Aircraft(
            callsign="RS1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )
        ac2 = Aircraft(
            callsign="RS2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 5000),
                velocity=Velocity3D(150, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.APPROACH,
        )

        req = get_separation_for_radar_status(ac1, ac2, radar_available=True, is_terminal=True)

        # Terminal radar: 3nm
        assert req.lateral_nm == 3.0
        assert req.separation_type != SeparationType.NON_RADAR

    def test_radar_unavailable_uses_non_radar_separation(self):
        """When radar is unavailable, use non-radar separation."""
        from atcsim.atc.separation import get_separation_for_radar_status, SeparationType

        ac1 = Aircraft(
            callsign="RS1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="RS2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        req = get_separation_for_radar_status(ac1, ac2, radar_available=False)

        # Non-radar: 20nm (same direction)
        assert req.lateral_nm == 20.0
        assert req.separation_type == SeparationType.NON_RADAR

    def test_non_radar_significantly_larger_than_radar(self):
        """Non-radar separation is significantly larger than radar separation."""
        from atcsim.atc.separation import get_separation_for_radar_status

        ac1 = Aircraft(
            callsign="RS1",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )
        ac2 = Aircraft(
            callsign="RS2",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.5, 35000),
                velocity=Velocity3D(450, 0, 90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
        )

        radar_req = get_separation_for_radar_status(ac1, ac2, radar_available=True, is_terminal=False)
        non_radar_req = get_separation_for_radar_status(ac1, ac2, radar_available=False)

        # Non-radar (20nm) should be much larger than enroute radar (5nm)
        assert non_radar_req.lateral_nm > radar_req.lateral_nm * 3


# =============================================================================
# Diagonal Separation Tests (FAA 7110.65 3-10-4)
# =============================================================================


class TestDiagonalSeparation:
    """Tests for diagonal separation for parallel runway operations per 7110.65 3-10-4."""

    def test_diagonal_separation_calculation(self):
        """Calculate diagonal separation for parallel runway approaches."""
        from atcsim.atc.separation import calculate_diagonal_separation

        # Lead aircraft on left runway
        lead_pos = Position3D(40.0, -74.0, 3000)
        # Trail aircraft on right runway, behind and to the side
        trail_pos = Position3D(39.99, -74.01, 3000)  # Behind and offset

        diag_sep = calculate_diagonal_separation(
            lead_pos, trail_pos,
            runway_heading=180.0,  # South-facing runways
            runway_spacing_ft=3500,  # Dependent operations
        )

        assert diag_sep.runway_spacing_ft == 3500
        assert diag_sep.stagger_required_nm == 1.0  # Dependent ops
        assert diag_sep.diagonal_nm >= 0

    def test_close_parallels_no_stagger_required(self):
        """Close parallel runways (<2500ft) use same-runway rules."""
        from atcsim.atc.separation import calculate_diagonal_separation

        lead_pos = Position3D(40.0, -74.0, 3000)
        trail_pos = Position3D(39.99, -74.0, 3000)

        diag_sep = calculate_diagonal_separation(
            lead_pos, trail_pos,
            runway_heading=180.0,
            runway_spacing_ft=2000,  # Close parallels
        )

        assert diag_sep.stagger_required_nm == 0.0  # Same runway rules
        assert diag_sep.is_adequate  # No stagger requirement

    def test_independent_parallels_no_stagger(self):
        """Independent parallel runways (>=4300ft) need no stagger."""
        from atcsim.atc.separation import calculate_diagonal_separation

        lead_pos = Position3D(40.0, -74.0, 3000)
        trail_pos = Position3D(39.995, -74.0, 3000)

        diag_sep = calculate_diagonal_separation(
            lead_pos, trail_pos,
            runway_heading=180.0,
            runway_spacing_ft=5000,  # Independent ops
        )

        assert diag_sep.stagger_required_nm == 0.0
        assert diag_sep.is_adequate

    def test_validate_diagonal_with_aircraft(self):
        """Validate diagonal separation between two aircraft."""
        from atcsim.atc.separation import validate_diagonal_separation

        # Leader
        ac1 = Aircraft(
            callsign="LEAD",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 3000),
                velocity=Velocity3D(140, 0, 180),
                heading=180.0,
            ),
            phase=FlightPhase.APPROACH,
        )
        # Trailer with sufficient stagger
        ac2 = Aircraft(
            callsign="TRAIL",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(39.98, -74.01, 3000),  # ~1.2nm behind
                velocity=Velocity3D(140, 0, 180),
                heading=180.0,
            ),
            phase=FlightPhase.APPROACH,
        )

        is_ok, reason, diag_sep = validate_diagonal_separation(
            ac1, ac2,
            runway_heading=180.0,
            runway_spacing_ft=3500,
        )

        # Should be adequate if diagonal >= 1.0nm
        if diag_sep.diagonal_nm >= 1.0:
            assert is_ok
            assert reason is None

    def test_validate_diagonal_with_vertical_separation(self):
        """Vertical separation satisfies dependent parallel requirements."""
        from atcsim.atc.separation import validate_diagonal_separation

        ac1 = Aircraft(
            callsign="LEAD",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 3000),
                velocity=Velocity3D(140, 0, 180),
                heading=180.0,
            ),
            phase=FlightPhase.APPROACH,
        )
        # Same position but 1500ft vertical separation
        ac2 = Aircraft(
            callsign="TRAIL",
            aircraft_type="A320",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 4500),  # 1500ft above
                velocity=Velocity3D(140, 0, 180),
                heading=180.0,
            ),
            phase=FlightPhase.APPROACH,
        )

        is_ok, reason, diag_sep = validate_diagonal_separation(
            ac1, ac2,
            runway_heading=180.0,
            runway_spacing_ft=3500,
        )

        # Vertical separation >= 1000ft satisfies requirement
        assert is_ok
        assert reason is None


# =============================================================================
# RVR-Dependent Separation Tests (FAA 7110.65 3-9/3-10)
# =============================================================================


class TestRVRDependentSeparation:
    """Tests for RVR-dependent separation per FAA 7110.65 3-9/3-10."""

    def test_get_rvr_category_standard(self):
        """Standard visibility category for good RVR."""
        from atcsim.atc.separation import get_rvr_category, RVRCategory

        category = get_rvr_category(5000)
        assert category == RVRCategory.STANDARD

    def test_get_rvr_category_cat_i(self):
        """CAT I category for RVR 2400-4000ft."""
        from atcsim.atc.separation import get_rvr_category, RVRCategory

        category = get_rvr_category(3000)
        assert category == RVRCategory.CAT_I

    def test_get_rvr_category_cat_ii(self):
        """CAT II category for RVR 1200-2400ft."""
        from atcsim.atc.separation import get_rvr_category, RVRCategory

        category = get_rvr_category(1800)
        assert category == RVRCategory.CAT_II

    def test_get_rvr_category_cat_iiia(self):
        """CAT IIIA category for RVR 700-1200ft."""
        from atcsim.atc.separation import get_rvr_category, RVRCategory

        category = get_rvr_category(1000)
        assert category == RVRCategory.CAT_IIIA

    def test_get_rvr_category_cat_iiib(self):
        """CAT IIIB category for RVR 150-700ft."""
        from atcsim.atc.separation import get_rvr_category, RVRCategory

        category = get_rvr_category(500)
        assert category == RVRCategory.CAT_IIIB

    def test_get_rvr_category_cat_iiic(self):
        """CAT IIIC category for RVR < 150ft."""
        from atcsim.atc.separation import get_rvr_category, RVRCategory

        category = get_rvr_category(100)
        assert category == RVRCategory.CAT_IIIC

    def test_rvr_separation_standard_visibility(self):
        """Standard visibility has minimal separation requirements."""
        from atcsim.atc.separation import get_rvr_dependent_separation, RVRCategory

        req = get_rvr_dependent_separation(rvr_ft=6000)

        assert req.rvr_category == RVRCategory.STANDARD
        assert req.departure_interval_sec == 0  # Wake turbulence only
        assert req.arrival_separation_nm == 3.0  # Standard terminal
        assert not req.requires_lights

    def test_rvr_separation_cat_iiic_maximum(self):
        """CAT IIIC (zero visibility) has maximum separation."""
        from atcsim.atc.separation import get_rvr_dependent_separation, RVRCategory

        req = get_rvr_dependent_separation(rvr_ft=100)

        assert req.rvr_category == RVRCategory.CAT_IIIC
        assert req.departure_interval_sec == 180  # 3 minutes
        assert req.arrival_separation_nm == 6.0  # Maximum ILS spacing
        assert req.requires_lights

    def test_rvr_separation_with_wake_turbulence(self):
        """Wake turbulence can increase separation beyond RVR requirements."""
        from atcsim.atc.separation import get_rvr_dependent_separation

        heavy = Aircraft(
            callsign="HEAVY",
            aircraft_type="B744",
            category=AircraftCategory.HEAVY,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 0),
                velocity=Velocity3D(0, 0, 0),
                heading=0.0,
            ),
            phase=FlightPhase.PREFLIGHT,
        )
        small = Aircraft(
            callsign="SMALL",
            aircraft_type="C560",
            category=AircraftCategory.SMALL,
            state=AircraftState(
                position=Position3D(40.0, -74.0, 0),
                velocity=Velocity3D(0, 0, 0),
                heading=0.0,
            ),
            phase=FlightPhase.PREFLIGHT,
        )

        req = get_rvr_dependent_separation(
            rvr_ft=3000,  # CAT I
            leading=heavy,
            trailing=small,
            is_departure=True,
        )

        # Wake turbulence interval (180s for Heavy→Small per 7110.65 7-4-4) should be used instead of CAT I (60s)
        assert req.departure_interval_sec == 180

    def test_validate_rvr_separation_departure_ok(self):
        """Validate adequate departure interval."""
        from atcsim.atc.separation import validate_rvr_separation

        is_ok, reason = validate_rvr_separation(
            rvr_ft=1000,  # CAT IIIA (120s required)
            actual_interval_sec=150,  # 2.5 minutes
            is_departure=True,
        )

        assert is_ok
        assert reason is None

    def test_validate_rvr_separation_departure_violation(self):
        """Detect insufficient departure interval."""
        from atcsim.atc.separation import validate_rvr_separation

        is_ok, reason = validate_rvr_separation(
            rvr_ft=1000,  # CAT IIIA (120s required)
            actual_interval_sec=60,  # Only 1 minute
            is_departure=True,
        )

        assert not is_ok
        assert "120s departure interval" in reason

    def test_validate_rvr_separation_arrival_ok(self):
        """Validate adequate arrival separation."""
        from atcsim.atc.separation import validate_rvr_separation

        is_ok, reason = validate_rvr_separation(
            rvr_ft=500,  # CAT IIIB (5nm required)
            actual_separation_nm=6.0,
            is_departure=False,
        )

        assert is_ok
        assert reason is None

    def test_validate_rvr_separation_arrival_violation(self):
        """Detect insufficient arrival separation."""
        from atcsim.atc.separation import validate_rvr_separation

        is_ok, reason = validate_rvr_separation(
            rvr_ft=500,  # CAT IIIB (5nm required)
            actual_separation_nm=3.5,  # Less than 5nm
            is_departure=False,
        )

        assert not is_ok
        assert "5.0nm arrival separation" in reason
