"""
Tests for geometric conflict detection module.

Tests CPA computation, tau calculation, conflict state classification,
and integration with SeparationManager.
"""

import math
import pytest
from unittest.mock import MagicMock

from atcsim.atc.geometric_cd import (
    GeometricConflictDetector,
    ConflictState,
    ConflictResult,
    CPAResult,
    TauResult,
    EncounterGeometry,
    compute_avoidance_vector,
    NMAC_HORIZONTAL_NM,
    NMAC_VERTICAL_FT,
)
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    Position3D,
    Velocity3D,
    AircraftCategory,
    FlightPhase,
)


# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def detector_terminal():
    """Create terminal area conflict detector."""
    return GeometricConflictDetector(is_terminal=True)


@pytest.fixture
def detector_enroute():
    """Create enroute conflict detector."""
    return GeometricConflictDetector(is_terminal=False)


def create_aircraft(
    callsign: str,
    lat: float,
    lon: float,
    alt: float,
    ground_speed: float,
    track: float,
    vertical_speed: float = 0.0,
) -> Aircraft:
    """Create an aircraft with specified state."""
    aircraft = Aircraft(
        callsign=callsign,
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
    )

    aircraft.state = AircraftState(
        position=Position3D(lat, lon, alt),
        velocity=Velocity3D(ground_speed, vertical_speed, track),
        heading=track,
        pitch=0.0,
        bank=0.0,
        indicated_airspeed=ground_speed * 0.9,
        true_airspeed=ground_speed,
        mach=0.78,
    )

    return aircraft


# =============================================================================
# CPA COMPUTATION TESTS
# =============================================================================


class TestCPAComputation:
    """Tests for closest point of approach calculation."""

    def test_cpa_head_on_collision_course(self, detector_terminal):
        """Two aircraft on head-on collision course."""
        # Aircraft 1 at origin heading north
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)

        # Aircraft 2 north of aircraft 1, heading south
        pos2 = Position3D(40.1, -74.0, 10000)  # ~6nm north
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=180)

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Should converge
        assert cpa.is_converging()
        assert cpa.time_to_cpa_sec > 0

        # Miss distance should be small (near collision)
        assert cpa.horizontal_miss_nm < 0.5

        # Vertical separation constant
        assert cpa.vertical_miss_ft == pytest.approx(0, abs=1)

    def test_cpa_parallel_tracks(self, detector_terminal):
        """Two aircraft on parallel non-converging tracks."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=90)  # East

        pos2 = Position3D(40.05, -74.0, 10000)  # 3nm north
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=90)  # Also east

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Same speed, same direction - CPA at t=0
        assert cpa.time_to_cpa_sec == pytest.approx(0, abs=1)

        # Horizontal miss should be current distance (~3nm)
        assert 2 < cpa.horizontal_miss_nm < 4

    def test_cpa_diverging_aircraft(self, detector_terminal):
        """Two aircraft moving apart."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)  # North

        pos2 = Position3D(40.0, -74.1, 10000)  # West of ac1
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=270)  # West

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # CPA should be at t=0 (now) since they're diverging
        assert cpa.time_to_cpa_sec == 0

    def test_cpa_vertical_convergence(self, detector_terminal):
        """Two aircraft converging vertically."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=1000, track=90)  # Climbing

        pos2 = Position3D(40.0, -74.0, 12000)  # Same position, 2000ft higher
        vel2 = Velocity3D(ground_speed=400, vertical_speed=-1000, track=90)  # Descending

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Should converge vertically
        assert cpa.vertical_closure_fpm > 0

        # At 2000fpm closure, should meet in ~1 minute
        # Vertical CPA at 11000ft in 60 seconds

    def test_cpa_crossing_traffic(self, detector_terminal):
        """Two aircraft crossing at 90 degrees."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)  # North

        # Aircraft coming from east
        pos2 = Position3D(40.05, -73.9, 10000)  # NE
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=270)  # West

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Should have a CPA time in the future
        assert cpa.time_to_cpa_sec > 0
        assert cpa.is_converging()


# =============================================================================
# TAU CALCULATION TESTS
# =============================================================================


class TestTauCalculation:
    """Tests for TCAS tau calculation."""

    def test_tau_converging_aircraft(self, detector_terminal):
        """Calculate tau for converging aircraft."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)

        pos2 = Position3D(40.1, -74.0, 10000)  # 6nm ahead
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=180)

        tau = detector_terminal.compute_tau(pos1, vel1, pos2, vel2)

        # Closing at ~800 kts (combined speed)
        # At 6nm, tau should be roughly 6nm / (800kts) * 3600 = ~27 seconds
        assert tau.tau_horizontal_sec < 60
        assert tau.slant_range_nm > 0

    def test_tau_diverging_no_alert(self, detector_terminal):
        """Diverging aircraft should have infinite tau."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)  # North

        pos2 = Position3D(39.9, -74.0, 10000)  # South
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=180)  # Going further south

        tau = detector_terminal.compute_tau(pos1, vel1, pos2, vel2)

        # Tau should be infinite (or very large) for diverging
        assert tau.tau_horizontal_sec == float('inf') or tau.tau_horizontal_sec > 1000

        # No alerts for diverging traffic
        assert not tau.ta_triggered
        assert not tau.ra_triggered

    def test_tau_sensitivity_level(self, detector_terminal):
        """Check sensitivity level assignment by altitude."""
        # Low altitude (SL 2-3)
        pos1 = Position3D(40.0, -74.0, 2000)
        vel1 = Velocity3D(ground_speed=200, vertical_speed=0, track=0)
        pos2 = Position3D(40.01, -74.0, 2000)
        vel2 = Velocity3D(ground_speed=200, vertical_speed=0, track=180)

        tau_low = detector_terminal.compute_tau(pos1, vel1, pos2, vel2)
        assert tau_low.sensitivity_level in (2, 3)

        # High altitude (SL 6-7)
        pos1_high = Position3D(40.0, -74.0, 35000)
        vel1_high = Velocity3D(ground_speed=450, vertical_speed=0, track=0)
        pos2_high = Position3D(40.01, -74.0, 35000)
        vel2_high = Velocity3D(ground_speed=450, vertical_speed=0, track=180)

        tau_high = detector_terminal.compute_tau(pos1_high, vel1_high, pos2_high, vel2_high)
        assert tau_high.sensitivity_level in (6, 7)


# =============================================================================
# ENCOUNTER GEOMETRY TESTS
# =============================================================================


class TestEncounterGeometry:
    """Tests for encounter geometry classification."""

    def test_head_on_encounter(self, detector_terminal):
        """Classify head-on encounter."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)

        pos2 = Position3D(40.1, -74.0, 10000)
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=180)

        geom = detector_terminal.compute_encounter_geometry(pos1, vel1, pos2, vel2)

        assert geom.is_head_on
        assert not geom.is_overtake
        assert not geom.is_crossing
        assert geom.ac2_in_front  # ac2 is ahead of ac1

    def test_overtake_encounter(self, detector_terminal):
        """Classify overtaking encounter."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)  # North

        pos2 = Position3D(40.1, -74.0, 10000)  # Ahead
        vel2 = Velocity3D(ground_speed=300, vertical_speed=0, track=0)  # Also north, slower

        geom = detector_terminal.compute_encounter_geometry(pos1, vel1, pos2, vel2)

        assert geom.is_overtake
        assert not geom.is_head_on
        assert not geom.is_crossing

    def test_crossing_encounter(self, detector_terminal):
        """Classify crossing encounter."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)  # North

        pos2 = Position3D(40.0, -73.9, 10000)  # East
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=270)  # West

        geom = detector_terminal.compute_encounter_geometry(pos1, vel1, pos2, vel2)

        assert geom.is_crossing
        assert not geom.is_head_on
        assert not geom.is_overtake
        assert geom.ac2_on_right  # ac2 is to the right of ac1


# =============================================================================
# CONFLICT DETECTION TESTS
# =============================================================================


class TestConflictDetection:
    """Tests for full conflict detection."""

    def test_detect_clear_no_conflict(self, detector_terminal):
        """Well-separated aircraft should be CLEAR."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 90)
        ac2 = create_aircraft("UAL200", 41.0, -74.0, 35000, 450, 270)  # Far away

        result = detector_terminal.detect_conflict(ac1, ac2)

        assert result.state == ConflictState.CLEAR
        assert result.lateral_margin > 1.0
        assert result.vertical_margin > 1.0

    def test_detect_active_conflict(self, detector_terminal):
        """Aircraft in current separation violation."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 90)
        ac2 = create_aircraft("UAL200", 40.001, -74.001, 10200, 400, 270)  # Very close

        result = detector_terminal.detect_conflict(ac1, ac2)

        assert result.state in (ConflictState.ACTIVE, ConflictState.CRITICAL)

    def test_detect_imminent_conflict(self, detector_terminal):
        """Aircraft converging to conflict within 2 minutes."""
        # Head-on, 3nm apart at 800kts closure = ~14 seconds to CPA
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)

        result = detector_terminal.detect_conflict(ac1, ac2)

        assert result.state in (ConflictState.IMMINENT, ConflictState.PREDICTED)
        assert result.time_to_loss_sec is not None or result.cpa.time_to_cpa_sec < 120

    def test_detect_monitoring_zone(self, detector_terminal):
        """Aircraft within 150% of separation (monitoring zone)."""
        # 4nm apart when 3nm required = 133% of required
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 90)
        ac2 = create_aircraft("UAL200", 40.065, -74.0, 10000, 400, 90)  # ~4nm north, same direction

        result = detector_terminal.detect_conflict(ac1, ac2)

        # Should be MONITORING or CLEAR (parallel tracks)
        assert result.state in (ConflictState.MONITORING, ConflictState.CLEAR)
        assert result.lateral_margin > 1.0  # Still have required separation

    def test_enroute_larger_separation(self, detector_enroute):
        """Enroute detector uses 5nm separation standard."""
        # 4nm apart - OK for terminal, conflict for enroute
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 35000, 450, 0)
        ac2 = create_aircraft("UAL200", 40.065, -74.0, 35000, 450, 180)

        result = detector_enroute.detect_conflict(ac1, ac2)

        # At 4nm with 5nm required, should be in conflict zone
        assert result.required_lateral_nm == 5.0

    def test_nmac_zone_critical(self, detector_terminal):
        """Aircraft in NMAC zone should be CRITICAL."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 90)
        # Very close - within NMAC zone (0.5nm horizontal, 100ft vertical)
        ac2 = create_aircraft("UAL200", 40.0001, -74.0001, 10050, 400, 270)

        result = detector_terminal.detect_conflict(ac1, ac2)

        # Should detect as CRITICAL (NMAC) or ACTIVE
        assert result.state in (ConflictState.CRITICAL, ConflictState.ACTIVE)


# =============================================================================
# UNCERTAINTY HANDLING TESTS
# =============================================================================


class TestUncertaintyHandling:
    """Tests for conservative uncertainty handling."""

    def test_uncertainty_increases_detection_threshold(self, detector_terminal):
        """Uncertainty buffer should make detection more conservative."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10200, 400, 180)

        # With uncertainty
        result_with = detector_terminal.detect_conflict(
            ac1, ac2, apply_uncertainty=True
        )

        # Without uncertainty
        result_without = detector_terminal.detect_conflict(
            ac1, ac2, apply_uncertainty=False
        )

        # With uncertainty should have position uncertainty noted
        assert result_with.position_uncertainty_nm > 0
        assert result_without.position_uncertainty_nm == 0


# =============================================================================
# CHECK ALL PAIRS TESTS
# =============================================================================


class TestCheckAllPairs:
    """Tests for batch conflict detection."""

    def test_check_all_pairs_empty(self, detector_terminal):
        """Empty aircraft list returns empty results."""
        results = detector_terminal.check_all_pairs([])
        assert results == []

    def test_check_all_pairs_single(self, detector_terminal):
        """Single aircraft returns empty results."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 90)
        results = detector_terminal.check_all_pairs([ac1])
        assert results == []

    def test_check_all_pairs_multiple(self, detector_terminal):
        """Check multiple aircraft pairs."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)  # Converging
        ac3 = create_aircraft("DAL300", 41.0, -75.0, 35000, 450, 90)  # Far away

        results = detector_terminal.check_all_pairs([ac1, ac2, ac3])

        # Should find conflict between ac1 and ac2, not with ac3
        callsign_pairs = {(r.aircraft1, r.aircraft2) for r in results}
        assert ("AAL100", "UAL200") in callsign_pairs or ("UAL200", "AAL100") in callsign_pairs

    def test_check_all_pairs_sorted_by_severity(self, detector_terminal):
        """Results should be sorted by severity (most critical first)."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)  # Conflict
        ac3 = create_aircraft("DAL300", 40.08, -74.0, 10000, 400, 180)  # Further out

        results = detector_terminal.check_all_pairs([ac1, ac2, ac3])

        # If there are multiple results, they should be sorted
        if len(results) >= 2:
            severity_order = {
                ConflictState.CRITICAL: 0,
                ConflictState.ACTIVE: 1,
                ConflictState.IMMINENT: 2,
                ConflictState.PREDICTED: 3,
                ConflictState.MONITORING: 4,
            }
            for i in range(len(results) - 1):
                assert severity_order[results[i].state] <= severity_order[results[i + 1].state]


# =============================================================================
# AVOIDANCE VECTOR TESTS
# =============================================================================


class TestAvoidanceVector:
    """Tests for avoidance vector computation."""

    def test_lateral_avoidance(self, detector_terminal):
        """Compute lateral (heading) avoidance."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)

        conflict = detector_terminal.detect_conflict(ac1, ac2)
        heading_change, alt_change = compute_avoidance_vector(conflict, "lateral")

        assert heading_change is not None
        assert alt_change is None
        assert -30 <= heading_change <= 30  # Reasonable heading change

    def test_vertical_avoidance(self, detector_terminal):
        """Compute vertical (altitude) avoidance."""
        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)

        conflict = detector_terminal.detect_conflict(ac1, ac2)
        heading_change, alt_change = compute_avoidance_vector(conflict, "vertical")

        assert heading_change is None
        assert alt_change is not None
        assert abs(alt_change) >= 1000  # At least 1000ft change


# =============================================================================
# INTEGRATION WITH SEPARATION MANAGER TESTS
# =============================================================================


class TestSeparationManagerIntegration:
    """Tests for integration with SeparationManager."""

    def test_separation_manager_uses_geometric_cd(self):
        """SeparationManager should use geometric CD when enabled."""
        from atcsim.atc.separation import SeparationManager

        manager = SeparationManager(is_terminal=True, use_geometric_cd=True)

        assert manager.geometric_cd is not None
        assert manager.use_geometric_cd is True

    def test_separation_manager_geometric_cd_disabled(self):
        """SeparationManager can disable geometric CD."""
        from atcsim.atc.separation import SeparationManager

        manager = SeparationManager(is_terminal=True, use_geometric_cd=False)

        assert manager.geometric_cd is None
        assert manager.use_geometric_cd is False

    def test_predict_conflict_uses_geometric(self):
        """predict_conflict should use geometric CPA when available."""
        from atcsim.atc.separation import SeparationManager

        manager = SeparationManager(is_terminal=True, use_geometric_cd=True)

        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)

        manager.add_aircraft(ac1)
        manager.add_aircraft(ac2)

        prediction = manager.predict_conflict(ac1, ac2)

        # Should return a prediction (converging aircraft)
        assert prediction is not None
        assert prediction.time_to_cpa_sec >= 0

    def test_get_geometric_analysis(self):
        """get_geometric_analysis returns full geometric result."""
        from atcsim.atc.separation import SeparationManager

        manager = SeparationManager(is_terminal=True, use_geometric_cd=True)

        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)

        manager.add_aircraft(ac1)
        manager.add_aircraft(ac2)

        result = manager.get_geometric_analysis(ac1, ac2)

        assert result is not None
        assert result.cpa is not None
        assert result.tau is not None

    def test_get_all_geometric_conflicts(self):
        """get_all_geometric_conflicts returns sorted conflicts."""
        from atcsim.atc.separation import SeparationManager

        manager = SeparationManager(is_terminal=True, use_geometric_cd=True)

        ac1 = create_aircraft("AAL100", 40.0, -74.0, 10000, 400, 0)
        ac2 = create_aircraft("UAL200", 40.05, -74.0, 10000, 400, 180)
        ac3 = create_aircraft("DAL300", 41.0, -75.0, 35000, 450, 90)

        manager.add_aircraft(ac1)
        manager.add_aircraft(ac2)
        manager.add_aircraft(ac3)

        conflicts = manager.get_all_geometric_conflicts()

        # Should find conflict between ac1 and ac2
        assert any(
            (c.aircraft1 == "AAL100" and c.aircraft2 == "UAL200") or
            (c.aircraft1 == "UAL200" and c.aircraft2 == "AAL100")
            for c in conflicts
        )


# =============================================================================
# EDGE CASES AND REGRESSION TESTS
# =============================================================================


class TestEdgeCases:
    """Edge cases and regression tests."""

    def test_stationary_aircraft(self, detector_terminal):
        """Handle aircraft with zero velocity."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=0, vertical_speed=0, track=0)

        pos2 = Position3D(40.01, -74.0, 10000)
        vel2 = Velocity3D(ground_speed=0, vertical_speed=0, track=0)

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # CPA should be at t=0 (no movement)
        assert cpa.time_to_cpa_sec == 0

    def test_same_position_aircraft(self, detector_terminal):
        """Handle aircraft at same position (edge case)."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)

        pos2 = Position3D(40.0, -74.0, 10000)  # Exact same position
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=180)

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Should handle without crashing
        assert cpa.horizontal_miss_nm >= 0

    def test_very_high_speed(self, detector_terminal):
        """Handle very high speed aircraft."""
        pos1 = Position3D(40.0, -74.0, 60000)
        vel1 = Velocity3D(ground_speed=1500, vertical_speed=0, track=0)  # Mach 2+

        pos2 = Position3D(40.1, -74.0, 60000)
        vel2 = Velocity3D(ground_speed=1500, vertical_speed=0, track=180)

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Should compute valid CPA
        assert cpa.time_to_cpa_sec >= 0
        assert cpa.horizontal_miss_nm >= 0

    def test_extreme_vertical_rates(self, detector_terminal):
        """Handle extreme climb/descent rates."""
        pos1 = Position3D(40.0, -74.0, 5000)
        vel1 = Velocity3D(ground_speed=250, vertical_speed=6000, track=0)  # Military climb

        pos2 = Position3D(40.0, -74.0, 15000)
        vel2 = Velocity3D(ground_speed=250, vertical_speed=-6000, track=0)  # Steep descent

        cpa = detector_terminal.compute_cpa(pos1, vel1, pos2, vel2)

        # Should handle high vertical rates
        assert cpa.vertical_closure_fpm != 0

    def test_antipodal_tracks(self, detector_terminal):
        """Handle exactly opposite tracks."""
        pos1 = Position3D(40.0, -74.0, 10000)
        vel1 = Velocity3D(ground_speed=400, vertical_speed=0, track=0)

        pos2 = Position3D(40.0, -74.1, 10000)
        vel2 = Velocity3D(ground_speed=400, vertical_speed=0, track=180)

        geom = detector_terminal.compute_encounter_geometry(pos1, vel1, pos2, vel2)

        assert geom.is_head_on
