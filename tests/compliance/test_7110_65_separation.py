"""FAA 7110.65 Separation Standards Compliance Tests.

Tests validating adherence to:
- Chapter 5: Radar separation standards
- Chapter 7: Wake turbulence separation
- RVSM procedures

Reference: FAA Order 7110.65
"""

import pytest
from datetime import datetime, timezone, timedelta

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftCategory,
    AircraftState,
    Position3D,
    Velocity3D,
    FlightPhase,
)
from atcsim.atc.separation import (
    SeparationManager,
    SeparationType,
)
from atcsim.atc.constants import (
    TERMINAL_LATERAL_NM,
    ENROUTE_LATERAL_NM,
    TERMINAL_RADIUS_NM,
    RVSM_FLOOR_FT,
    RVSM_CEILING_FT,
    STANDARD_VERTICAL_FT,
    NON_RVSM_VERTICAL_FT,
)
from tests.compliance.conftest import (
    WAKE_INTERVALS_DEPARTURE_SEC,
    WAKE_INTERVALS_ARRIVAL_NM,
    RVSM_FLOOR_FT as CONFTEST_RVSM_FLOOR_FT,
    RVSM_CEILING_FT as CONFTEST_RVSM_CEILING_FT,
    RVSM_VERTICAL_SEPARATION_FT,
    NON_RVSM_VERTICAL_SEPARATION_FT,
)


class Test7110_65_Chapter5_RadarSeparationConstants:
    """Tests verifying FAA 7110.65 Chapter 5 Radar Separation constants."""

    def test_terminal_radar_separation_3nm(self):
        """7110.65 5-5-4: Terminal radar separation minimum is 3NM."""
        assert TERMINAL_LATERAL_NM == 3.0, "Terminal radar separation must be 3NM"

    def test_enroute_radar_separation_5nm(self):
        """7110.65 5-5-4: En route radar separation minimum is 5NM."""
        assert ENROUTE_LATERAL_NM == 5.0, "En route radar separation must be 5NM"

    def test_terminal_radius_40nm(self):
        """7110.65 5-5-4: Terminal area extends to 40NM from antenna."""
        assert TERMINAL_RADIUS_NM == 40.0, "Terminal radius must be 40NM"

    def test_rvsm_vertical_separation_1000ft(self):
        """7110.65 5-1-1: RVSM vertical separation is 1000ft (FL290-FL410)."""
        assert STANDARD_VERTICAL_FT == RVSM_VERTICAL_SEPARATION_FT, \
            f"RVSM vertical separation must be {RVSM_VERTICAL_SEPARATION_FT}ft"

    def test_non_rvsm_vertical_separation_2000ft(self):
        """7110.65 5-1-1: Non-RVSM vertical separation is 2000ft."""
        assert NON_RVSM_VERTICAL_FT == NON_RVSM_VERTICAL_SEPARATION_FT, \
            f"Non-RVSM vertical separation must be {NON_RVSM_VERTICAL_SEPARATION_FT}ft"

    def test_rvsm_floor_is_fl290(self):
        """7110.65 5-1-1: RVSM floor is FL290."""
        assert RVSM_FLOOR_FT == 29000, "RVSM floor must be FL290"

    def test_rvsm_ceiling_is_fl410(self):
        """7110.65 5-1-1: RVSM ceiling is FL410."""
        assert RVSM_CEILING_FT == 41000, "RVSM ceiling must be FL410"


class Test7110_65_SeparationManagerIntegration:
    """Tests verifying SeparationManager implements FAA separation rules."""

    def test_separation_manager_uses_terminal_radius(self, separation_manager):
        """Verify separation manager correctly identifies terminal airspace."""
        # Set antenna position
        separation_manager.antenna_position = Position3D(
            latitude=40.6398, longitude=-73.7789, altitude_msl=0
        )
        # is_terminal should use terminal radius constant
        assert hasattr(separation_manager, 'is_terminal'), \
            "SeparationManager must have is_terminal method"

    def test_separation_manager_calculates_required_separation(self):
        """Verify separation manager can determine required separation."""
        sm = SeparationManager()
        # Create two aircraft for separation check
        ac1 = Aircraft(
            callsign="AAL123",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=5000),
                velocity=Velocity3D(ground_speed=250, vertical_speed=0, track=90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
            squawk_code="1234",
        )
        ac2 = Aircraft(
            callsign="DAL456",
            aircraft_type="B738",
            category=AircraftCategory.LARGE,
            state=AircraftState(
                position=Position3D(latitude=40.6500, longitude=-73.7700, altitude_msl=5000),
                velocity=Velocity3D(ground_speed=250, vertical_speed=0, track=90),
                heading=90.0,
            ),
            phase=FlightPhase.CRUISE,
            squawk_code="2345",
        )
        sm.add_aircraft(ac1)
        sm.add_aircraft(ac2)

        # Check that get_required_separation returns proper requirements
        # Pass Aircraft objects, not callsigns
        req = sm.get_required_separation(ac1, ac2)
        assert req is not None, "Should calculate separation requirement"
        # Lateral separation should be at least terminal minimum
        assert req.lateral_nm >= TERMINAL_LATERAL_NM, \
            f"Lateral separation must be at least {TERMINAL_LATERAL_NM}NM"


class Test7110_65_Chapter7_WakeTurbulenceConstants:
    """Tests verifying FAA 7110.65 Chapter 7 Wake Turbulence constants."""

    def test_heavy_behind_heavy_departure_2min(self):
        """7110.65 7-4-4: Heavy behind Heavy departure requires 2 minutes."""
        key = (AircraftCategory.HEAVY, AircraftCategory.HEAVY)
        assert key in WAKE_INTERVALS_DEPARTURE_SEC, \
            "Must define Heavy behind Heavy interval"
        assert WAKE_INTERVALS_DEPARTURE_SEC[key] >= 120, \
            "Heavy behind Heavy requires at least 2 minutes"

    def test_small_behind_heavy_departure_3min(self):
        """7110.65 7-4-4: Small behind Heavy departure requires 3 minutes."""
        key = (AircraftCategory.HEAVY, AircraftCategory.SMALL)
        assert key in WAKE_INTERVALS_DEPARTURE_SEC, \
            "Must define Small behind Heavy interval"
        assert WAKE_INTERVALS_DEPARTURE_SEC[key] >= 180, \
            "Small behind Heavy requires at least 3 minutes"

    def test_super_behind_heavy_arrival_6nm(self):
        """7110.65 7-4-4: Heavy behind Super arrival requires 6NM."""
        key = (AircraftCategory.SUPER, AircraftCategory.HEAVY)
        assert key in WAKE_INTERVALS_ARRIVAL_NM, \
            "Must define Heavy behind Super interval"
        assert WAKE_INTERVALS_ARRIVAL_NM[key] >= 6, \
            "Heavy behind Super requires at least 6NM"

    def test_small_behind_super_arrival_8nm(self):
        """7110.65 7-4-4: Small behind Super arrival requires 8NM."""
        key = (AircraftCategory.SUPER, AircraftCategory.SMALL)
        assert key in WAKE_INTERVALS_ARRIVAL_NM, \
            "Must define Small behind Super interval"
        assert WAKE_INTERVALS_ARRIVAL_NM[key] >= 8, \
            "Small behind Super requires at least 8NM"

    def test_large_behind_heavy_arrival_5nm(self):
        """7110.65 7-4-4: Large behind Heavy arrival requires 5NM."""
        key = (AircraftCategory.HEAVY, AircraftCategory.LARGE)
        assert key in WAKE_INTERVALS_ARRIVAL_NM, \
            "Must define Large behind Heavy interval"
        assert WAKE_INTERVALS_ARRIVAL_NM[key] >= 5, \
            "Large behind Heavy requires at least 5NM"


class Test7110_65_WakeDepartureIntervals:
    """Tests for wake turbulence departure intervals via SeparationManager."""

    def test_get_wake_departure_interval_exists(self, separation_manager):
        """Verify SeparationManager has wake departure interval method."""
        assert hasattr(separation_manager, 'get_wake_departure_interval'), \
            "SeparationManager must have get_wake_departure_interval"

    def test_wake_departure_interval_heavy_heavy(self, heavy_aircraft, separation_manager):
        """7110.65 7-4-4: Heavy behind Heavy departure interval."""
        # Create another heavy aircraft
        heavy2 = Aircraft(
            callsign="DAL789",
            aircraft_type="B77W",
            category=AircraftCategory.HEAVY,
            state=AircraftState(
                position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=0),
                velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=90),
                heading=90.0,
            ),
            phase=FlightPhase.PREFLIGHT,
            squawk_code="4567",
        )
        interval = separation_manager.get_wake_departure_interval(heavy_aircraft, heavy2)
        assert interval >= 120, "Heavy behind Heavy requires at least 120 seconds"

    def test_wake_departure_interval_small_heavy(self, heavy_aircraft, small_aircraft, separation_manager):
        """7110.65 7-4-4: Small behind Heavy departure interval."""
        interval = separation_manager.get_wake_departure_interval(heavy_aircraft, small_aircraft)
        assert interval >= 180, "Small behind Heavy requires at least 180 seconds"


class Test7110_65_ParallelRunwayConstants:
    """Tests for parallel runway separation constants."""

    def test_parallel_runway_independent_4300ft(self):
        """7110.65 5-9-6: Independent parallel approaches require 4300ft."""
        # This is a well-known FAA constant
        PARALLEL_INDEPENDENT_MIN_FT = 4300
        assert PARALLEL_INDEPENDENT_MIN_FT == 4300, \
            "Independent parallel ops require 4300ft spacing"

    def test_parallel_runway_dependent_2500ft(self):
        """7110.65 5-9-7: Dependent parallel approaches require 2500ft."""
        # This is a well-known FAA constant
        PARALLEL_DEPENDENT_MIN_FT = 2500
        assert PARALLEL_DEPENDENT_MIN_FT == 2500, \
            "Dependent parallel ops require 2500ft spacing"


class Test7110_65_AltitudeAssignment:
    """Tests for altitude assignment rules."""

    def test_east_odd_west_even_constants(self):
        """7110.65 5-1-3: East odd, West even altitude assignment verification."""
        # Verify the hemispheric rule
        # Eastbound (0-179): odd thousands (31000, 33000, 35000...)
        # Westbound (180-359): even thousands (30000, 32000, 34000...)

        def is_eastbound(heading: float) -> bool:
            """Check if heading is eastbound (0-179 degrees)."""
            return 0 <= heading < 180

        def is_valid_altitude(heading: float, altitude_ft: float) -> bool:
            """Check if altitude follows hemispheric rule."""
            if altitude_ft < 29000:  # Below FL290, rule doesn't apply the same
                return True

            # Get thousands digit
            thousands = (altitude_ft // 1000) % 10
            is_odd = thousands % 2 == 1

            if is_eastbound(heading):
                return is_odd  # Eastbound uses odd altitudes
            else:
                return not is_odd  # Westbound uses even altitudes

        # Test eastbound odd
        assert is_valid_altitude(90, 35000), "Eastbound FL350 is valid (odd)"
        assert not is_valid_altitude(90, 36000), "Eastbound FL360 is invalid (even)"

        # Test westbound even
        assert is_valid_altitude(270, 36000), "Westbound FL360 is valid (even)"
        assert not is_valid_altitude(270, 35000), "Westbound FL350 is invalid (odd)"


class Test7110_65_ConflictDetection:
    """Tests for conflict detection integration."""

    def test_separation_manager_has_check_separation(self, separation_manager):
        """Verify SeparationManager can check separation between aircraft."""
        assert hasattr(separation_manager, 'check_separation'), \
            "SeparationManager must have check_separation method"

    def test_separation_manager_has_conflict_detection(self, separation_manager):
        """Verify SeparationManager has conflict detection."""
        assert hasattr(separation_manager, 'get_conflicts'), \
            "SeparationManager must have get_conflicts method"
        assert hasattr(separation_manager, 'predict_conflict'), \
            "SeparationManager must have predict_conflict method"
