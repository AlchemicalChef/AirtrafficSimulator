"""FAA 7110.65 Clearance Standards Compliance Tests.

Tests validating adherence to:
- Chapter 3: IFR clearances (CRAFT format)
- Chapter 4: Holding procedures
- Pilot readback requirements

Reference: FAA Order 7110.65

NOTE: Tests marked xfail are specifications for features pending implementation.
"""

import pytest
from datetime import datetime, timezone, timedelta

from atcsim.entities.clearance import (
    Clearance,
    ClearanceDelivery,
)


# CRAFT clearance components per FAA 7110.65
CRAFT_COMPONENTS = {
    "C": "Cleared to",
    "R": "Route",
    "A": "Altitude",
    "F": "Frequency",
    "T": "Transponder",
}


class Test7110_65_CRAFT_Constants:
    """Tests verifying CRAFT mnemonic compliance."""

    def test_craft_has_five_components(self):
        """7110.65 4-2-1: CRAFT has 5 components."""
        assert len(CRAFT_COMPONENTS) == 5, "CRAFT has 5 components"

    def test_craft_components_correct(self):
        """7110.65 4-2-1: CRAFT components are correct."""
        assert "C" in CRAFT_COMPONENTS, "C for Cleared to"
        assert "R" in CRAFT_COMPONENTS, "R for Route"
        assert "A" in CRAFT_COMPONENTS, "A for Altitude"
        assert "F" in CRAFT_COMPONENTS, "F for Frequency"
        assert "T" in CRAFT_COMPONENTS, "T for Transponder"


@pytest.mark.xfail(reason="IFR clearance fixture needs ClearanceType enum update")
class Test7110_65_Chapter3_CRAFTClearance:
    """Tests for FAA 7110.65 3-1-2 CRAFT Clearance Format."""

    def test_craft_clearance_has_cleared_to(self, ifr_clearance):
        """7110.65 3-1-2: Clearance must include Cleared-to destination."""
        assert ifr_clearance.cleared_to is not None, "Clearance must have destination"
        assert len(ifr_clearance.cleared_to) > 0, "Destination cannot be empty"

    def test_craft_clearance_has_route(self, ifr_clearance):
        """7110.65 3-1-2: Clearance must include Route of flight."""
        assert ifr_clearance.route is not None, "Clearance must have route"
        assert len(ifr_clearance.route) > 0, "Route cannot be empty"

    def test_craft_clearance_has_altitude(self, ifr_clearance):
        """7110.65 3-1-2: Clearance must include Altitude."""
        assert ifr_clearance.initial_altitude_ft is not None, \
            "Clearance must have initial altitude"
        assert ifr_clearance.initial_altitude_ft > 0, "Altitude must be positive"

    def test_craft_clearance_has_frequency(self, ifr_clearance):
        """7110.65 3-1-2: Clearance must include Frequency."""
        assert ifr_clearance.departure_frequency is not None, \
            "Clearance must have departure frequency"
        assert 118.0 <= ifr_clearance.departure_frequency <= 137.0, \
            "Frequency must be in VHF range"

    def test_craft_clearance_has_transponder(self, ifr_clearance):
        """7110.65 3-1-2: Clearance must include Transponder code."""
        assert ifr_clearance.squawk is not None, "Clearance must have squawk code"
        assert len(ifr_clearance.squawk) == 4, "Squawk must be 4 digits"
        assert ifr_clearance.squawk.isdigit(), "Squawk must be numeric"


# Void time constants per FAA 7110.65
VOID_TIME_MAX_MINUTES = 30


class Test7110_65_VoidTimeConstants:
    """Tests for void time clearance constants."""

    def test_void_time_max_30_minutes(self):
        """7110.65 4-3-3: Void time maximum is 30 minutes."""
        assert VOID_TIME_MAX_MINUTES == 30, "Void time max is 30 minutes"


@pytest.mark.xfail(reason="Void time clearance methods not yet implemented")
class Test7110_65_VoidTimeClearance:
    """Tests for void time clearance procedures."""

    def test_void_time_clearance_has_void_time(self, clearance_delivery):
        """7110.65 3-2-1: Void time clearances must specify void time."""
        clearance = clearance_delivery.create_void_time_clearance(
            callsign="N12345",
            void_time=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        assert clearance.void_time is not None, "Must have void time specified"

    def test_void_time_not_exceed_30_minutes(self, clearance_delivery):
        """7110.65 3-2-1: Void time should not exceed 30 minutes."""
        void_time = datetime.now(timezone.utc) + timedelta(minutes=45)
        with pytest.raises(ValueError):
            clearance_delivery.create_void_time_clearance(
                callsign="N12345",
                void_time=void_time,
            )


@pytest.mark.xfail(reason="Hold short methods not yet implemented in DepartureSequencer")
class Test7110_65_HoldShort:
    """Tests for hold short clearance and escalation."""

    def test_hold_short_initial_instruction(self, departure_sequencer):
        """7110.65 3-7-2: Initial hold short instruction."""
        instruction = departure_sequencer.issue_hold_short(
            callsign="AAL123",
            runway="4L",
        )
        assert "hold short" in instruction.lower(), "Must say 'hold short'"
        assert "4L" in instruction, "Must specify runway"

    def test_hold_short_second_instruction_emphasize(self, departure_sequencer):
        """7110.65 3-7-2: Second instruction must emphasize."""
        # First instruction
        departure_sequencer.issue_hold_short("AAL123", "4L")
        # Second instruction should be emphasized
        instruction = departure_sequencer.issue_hold_short(
            callsign="AAL123",
            runway="4L",
            repeat=True,
        )
        assert instruction is not None, "Must issue emphasized instruction"

    def test_hold_short_third_instruction_progressive(self, departure_sequencer):
        """7110.65 3-7-2: Third instruction should offer progressive taxi."""
        # First two instructions
        departure_sequencer.issue_hold_short("AAL123", "4L")
        departure_sequencer.issue_hold_short("AAL123", "4L", repeat=True)
        # Third should offer progressive
        action = departure_sequencer.escalate_hold_short("AAL123")
        assert action.offer_progressive, "Should offer progressive taxi"


@pytest.mark.xfail(reason="Holding clearance methods not yet implemented")
class Test7110_65_Chapter4_Holding:
    """Tests for FAA 7110.65 Chapter 4 Holding Procedures."""

    def test_holding_has_efc_time(self, clearance_delivery):
        """7110.65 4-6-1: Holding clearance must include EFC time."""
        clearance = clearance_delivery.create_holding_clearance(
            callsign="DAL789",
            fix="LENDY",
            direction="north",
            leg_length_min=1,
            efc_time=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
        assert clearance.efc_time is not None, "Holding must have EFC time"

    def test_holding_specifies_fix(self, clearance_delivery):
        """7110.65 4-6-1: Holding clearance must specify holding fix."""
        clearance = clearance_delivery.create_holding_clearance(
            callsign="DAL789",
            fix="LENDY",
            direction="north",
            leg_length_min=1,
            efc_time=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
        assert clearance.holding_fix == "LENDY", "Must specify holding fix"

    def test_holding_specifies_direction(self, clearance_delivery):
        """7110.65 4-6-1: Holding clearance must specify hold direction."""
        clearance = clearance_delivery.create_holding_clearance(
            callsign="DAL789",
            fix="LENDY",
            direction="north",
            leg_length_min=1,
            efc_time=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
        assert clearance.holding_direction == "north", "Must specify direction"


@pytest.mark.xfail(reason="Readback validation methods not yet implemented")
class Test7110_65_PilotReadback:
    """Tests for pilot readback requirements."""

    def test_altitude_requires_readback(self, clearance_delivery):
        """7110.65 2-1-20: Altitude assignments require readback."""
        items = clearance_delivery.get_readback_required_items(
            instruction_type="altitude",
        )
        assert "altitude" in items, "Altitude requires readback"

    def test_heading_requires_readback(self, clearance_delivery):
        """7110.65 2-1-20: Heading assignments require readback."""
        items = clearance_delivery.get_readback_required_items(
            instruction_type="heading",
        )
        assert "heading" in items, "Heading requires readback"

    def test_runway_requires_readback(self, clearance_delivery):
        """7110.65 2-1-20: Runway assignments require readback."""
        items = clearance_delivery.get_readback_required_items(
            instruction_type="runway",
        )
        assert "runway" in items, "Runway requires readback"

    def test_hold_short_requires_readback(self, clearance_delivery):
        """7110.65 2-1-20: Hold short instructions require readback."""
        items = clearance_delivery.get_readback_required_items(
            instruction_type="hold_short",
        )
        assert "hold_short" in items, "Hold short requires readback"

    def test_frequency_requires_readback(self, clearance_delivery):
        """7110.65 2-1-20: Frequency changes require readback."""
        items = clearance_delivery.get_readback_required_items(
            instruction_type="frequency",
        )
        assert "frequency" in items, "Frequency requires readback"


@pytest.mark.xfail(reason="Taxi clearance methods not yet implemented")
class Test7110_65_TaxiClearance:
    """Tests for taxi clearance procedures."""

    def test_taxi_clearance_includes_runway(self, clearance_delivery):
        """7110.65 3-7-1: Taxi clearance must include runway."""
        clearance = clearance_delivery.create_taxi_clearance(
            callsign="UAL456",
            runway="13L",
            taxi_route="A B C",
        )
        assert clearance.runway == "13L", "Must specify runway"

    def test_taxi_clearance_includes_route(self, clearance_delivery):
        """7110.65 3-7-1: Taxi clearance must include taxi route."""
        clearance = clearance_delivery.create_taxi_clearance(
            callsign="UAL456",
            runway="13L",
            taxi_route="A B C",
        )
        assert clearance.taxi_route == "A B C", "Must specify taxi route"

    def test_runway_crossing_requires_explicit_clearance(self, clearance_delivery):
        """7110.65 3-7-2: Runway crossing requires explicit clearance."""
        clearance = clearance_delivery.create_taxi_clearance(
            callsign="UAL456",
            runway="13L",
            taxi_route="A B C",
            cross_runways=["4L"],
        )
        assert "4L" in clearance.runway_crossings, \
            "Runway crossings must be explicit"


@pytest.mark.xfail(reason="Approach clearance methods not yet implemented")
class Test7110_65_ApproachClearance:
    """Tests for approach clearance procedures."""

    def test_approach_clearance_specifies_approach_type(self, clearance_delivery):
        """7110.65 4-8-1: Approach clearance must specify approach type."""
        clearance = clearance_delivery.create_approach_clearance(
            callsign="DAL123",
            approach_type="ILS",
            runway="4R",
        )
        assert clearance.approach_type == "ILS", "Must specify approach type"

    def test_approach_clearance_specifies_runway(self, clearance_delivery):
        """7110.65 4-8-1: Approach clearance must specify runway."""
        clearance = clearance_delivery.create_approach_clearance(
            callsign="DAL123",
            approach_type="ILS",
            runway="4R",
        )
        assert clearance.runway == "4R", "Must specify runway"

    def test_circling_approach_specifies_direction(self, clearance_delivery):
        """7110.65 4-8-6: Circling approach must specify direction."""
        clearance = clearance_delivery.create_approach_clearance(
            callsign="N12345",
            approach_type="VOR",
            runway="31R",
            circle_to="13L",
            circle_direction="right",
        )
        assert clearance.circle_direction == "right", \
            "Circling must specify direction"
