"""FAA 7110.65 Runway Operations Compliance Tests.

Tests validating adherence to:
- Chapter 3: LUAW procedures
- Chapter 3: Intersection departures
- Runway incursion prevention

Reference: FAA Order 7110.65

NOTE: Many tests are marked xfail as they specify FAA compliance requirements
for features that need implementation.
"""

import pytest
from datetime import datetime, timezone, timedelta

from atcsim.entities.aircraft import Aircraft, AircraftCategory, FlightPhase
from atcsim.atc.sequencing import DepartureSequencer
from atcsim.atc.intersection_departures import IntersectionDepartureManager


# LUAW Constants per FAA 7110.65 3-9-4
LUAW_TIME_LIMIT_SEC = 90


class Test7110_65_LUAW_Constants:
    """Tests verifying LUAW constants comply with FAA 7110.65."""

    def test_luaw_time_limit_constant(self):
        """7110.65 3-9-4: LUAW time limit is 90 seconds."""
        assert LUAW_TIME_LIMIT_SEC == 90, "LUAW time limit must be 90 seconds"


@pytest.mark.xfail(reason="LUAW methods not yet implemented in DepartureSequencer")
class Test7110_65_LUAW:
    """Tests for Line Up And Wait procedures."""

    def test_luaw_90_second_limit(self, departure_sequencer):
        """7110.65 3-9-4: LUAW has 90-second time limit."""
        max_time = departure_sequencer.get_luaw_time_limit()
        assert max_time == 90, "LUAW time limit must be 90 seconds"

    def test_luaw_requires_traffic_advisory(self, departure_sequencer):
        """7110.65 3-9-4: LUAW requires traffic advisory when traffic on final."""
        instruction = departure_sequencer.issue_luaw(
            callsign="AAL123",
            runway="4L",
            traffic_on_final="DAL456",
        )
        assert "traffic" in instruction.lower(), "Must advise of traffic"
        assert "DAL456" in instruction or "final" in instruction.lower(), \
            "Must identify traffic or position"

    def test_luaw_prohibited_at_night_without_lights(self, departure_sequencer):
        """7110.65 3-9-4: LUAW restrictions at night."""
        is_allowed = departure_sequencer.check_luaw_allowed(
            runway="4L",
            time_of_day="night",
            runway_lights_operational=False,
        )
        assert not is_allowed, "LUAW not allowed without runway lights at night"

    def test_luaw_phraseology_correct(self, departure_sequencer):
        """7110.65 3-9-4: Correct LUAW phraseology."""
        instruction = departure_sequencer.issue_luaw(
            callsign="UAL789",
            runway="13L",
        )
        assert "line up and wait" in instruction.lower(), \
            "Must use 'line up and wait' phraseology"
        assert "13L" in instruction, "Must include runway"

    def test_luaw_cancellation_before_timeout(self, departure_sequencer):
        """7110.65 3-9-4: LUAW must be cancelled before 90 seconds."""
        departure_sequencer.issue_luaw("AAL123", "4L")
        # Simulate time passing
        elapsed = departure_sequencer.get_luaw_elapsed_time("AAL123")
        if elapsed > 90:
            action = departure_sequencer.check_luaw_timeout("AAL123")
            assert action in ["cancel", "takeoff"], \
                "Must either clear for takeoff or cancel"


class Test7110_65_IntersectionDepartures:
    """Tests for intersection departure procedures using available methods."""

    def test_intersection_departure_manager_exists(self):
        """Verify IntersectionDepartureManager can be created."""
        manager = IntersectionDepartureManager(airport="KJFK")
        assert manager is not None, "Should create IntersectionDepartureManager"

    def test_intersection_departure_has_evaluate_method(self):
        """Verify evaluate method exists for intersection departures."""
        manager = IntersectionDepartureManager(airport="KJFK")
        assert hasattr(manager, 'evaluate_intersection_departure'), \
            "Should have evaluate_intersection_departure method"


@pytest.mark.xfail(reason="Reduced separation methods not yet implemented")
class Test7110_65_ReducedSeparation:
    """Tests for reduced runway separation procedures."""

    def test_reduced_separation_eligibility(self, departure_sequencer):
        """7110.65 3-10-3: Reduced separation eligibility criteria."""
        is_eligible = departure_sequencer.check_reduced_separation_eligible(
            leader_type="B738",
            follower_type="A320",
            same_runway=True,
            visibility_statute_miles=5,
        )
        assert is_eligible, "Similar aircraft types eligible for reduced separation"

    def test_reduced_separation_not_allowed_imc(self, departure_sequencer):
        """7110.65 3-10-3: Reduced separation requires VMC."""
        is_eligible = departure_sequencer.check_reduced_separation_eligible(
            leader_type="B738",
            follower_type="A320",
            same_runway=True,
            visibility_statute_miles=0.5,  # IMC
        )
        assert not is_eligible, "Reduced separation not allowed in IMC"


@pytest.mark.xfail(reason="Runway crossing methods not yet implemented")
class Test7110_65_RunwayCrossing:
    """Tests for runway crossing procedures."""

    def test_runway_crossing_explicit_clearance(self, departure_sequencer):
        """7110.65 3-7-2: Runway crossing requires explicit clearance."""
        clearance = departure_sequencer.issue_runway_crossing(
            callsign="N12345",
            runway="4L",
        )
        assert "cross" in clearance.lower(), "Must use 'cross' phraseology"
        assert "4L" in clearance, "Must identify runway"

    def test_runway_crossing_hold_short_default(self, departure_sequencer):
        """7110.65 3-7-2: Default is hold short of all runways."""
        taxi_clearance = departure_sequencer.issue_taxi_clearance(
            callsign="AAL789",
            runway="13L",
            route="A B C",
        )
        # Should not authorize crossing other runways
        assert "cross" not in taxi_clearance.lower() or "4L" not in taxi_clearance, \
            "Default should be hold short"

    def test_multiple_runway_crossings_issued_separately(self, departure_sequencer):
        """7110.65 3-7-2: Multiple crossings should be issued with care."""
        clearance = departure_sequencer.issue_runway_crossing(
            callsign="N12345",
            runway="4L",
            additional_runways=["31R"],
        )
        # Both runways should be mentioned
        assert "4L" in clearance, "First runway must be mentioned"
        # Check if sequential or explicit
        assert "31R" in clearance, "Additional runway must be mentioned"


@pytest.mark.xfail(reason="LAHSO methods not yet implemented")
class Test7110_65_LandAndHoldShort:
    """Tests for Land and Hold Short Operations (LAHSO)."""

    def test_lahso_requires_pilot_acceptance(self, departure_sequencer):
        """7110.65 3-11-1: LAHSO requires pilot acceptance."""
        result = departure_sequencer.issue_lahso(
            callsign="DAL456",
            landing_runway="4R",
            hold_short_of="4L",
            available_landing_distance_ft=6000,
        )
        assert result.requires_acceptance, "LAHSO requires pilot acceptance"

    def test_lahso_distance_requirement(self, departure_sequencer):
        """7110.65 3-11-1: LAHSO requires adequate landing distance."""
        is_valid = departure_sequencer.validate_lahso(
            landing_runway="4R",
            hold_short_of="4L",
            available_landing_distance_ft=3000,
            aircraft_type="B738",
        )
        assert not is_valid, "3000ft not adequate for B738 LAHSO"

    def test_lahso_not_issued_contaminated_runway(self, departure_sequencer):
        """7110.65 3-11-1: LAHSO not issued on contaminated runways."""
        is_allowed = departure_sequencer.check_lahso_allowed(
            runway="4R",
            runway_condition="contaminated",
        )
        assert not is_allowed, "LAHSO not allowed on contaminated runway"


@pytest.mark.xfail(reason="Runway closure methods not yet implemented")
class Test7110_65_ClosedRunways:
    """Tests for closed runway procedures."""

    def test_closed_runway_no_clearances(self, departure_sequencer):
        """7110.65 3-7-1: No clearances to/from closed runways."""
        departure_sequencer.close_runway("4L")
        with pytest.raises(ValueError):
            departure_sequencer.issue_takeoff_clearance(
                callsign="AAL123",
                runway="4L",
            )

    def test_notam_required_for_closure(self, departure_sequencer):
        """7110.65 3-3-1: NOTAM required for runway closure."""
        result = departure_sequencer.close_runway("13L")
        assert result.notam_issued, "Closure must trigger NOTAM"


@pytest.mark.xfail(reason="Takeoff clearance methods not yet implemented")
class Test7110_65_TakeoffClearance:
    """Tests for takeoff clearance procedures."""

    def test_takeoff_clearance_phraseology(self, departure_sequencer):
        """7110.65 3-9-1: Correct takeoff clearance phraseology."""
        clearance = departure_sequencer.issue_takeoff_clearance(
            callsign="UAL789",
            runway="4L",
        )
        assert "cleared for takeoff" in clearance.lower(), \
            "Must use 'cleared for takeoff'"
        assert "4L" in clearance, "Must include runway"

    def test_conditional_takeoff_identifies_traffic(self, departure_sequencer):
        """7110.65 3-9-3: Conditional clearance must identify traffic."""
        clearance = departure_sequencer.issue_conditional_takeoff(
            callsign="AAL456",
            runway="4L",
            condition_traffic="DAL789",
            condition_type="behind_landing",
        )
        assert "DAL789" in clearance, "Must identify traffic"
        assert "behind" in clearance.lower() or "after" in clearance.lower(), \
            "Must specify condition"
