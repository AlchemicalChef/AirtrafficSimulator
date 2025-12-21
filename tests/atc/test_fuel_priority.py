"""Tests for fuel-aware priority management in ATC sequencing.

Tests FuelAwarePriorityManager per AIM 5-5-15 (Minimum Fuel Advisory)
and MAYDAY FUEL emergency handling.
"""

import pytest

from atcsim.atc.fuel_priority import (
    FuelAwarePriorityManager,
    FuelPriorityLevel,
    FuelPriorityState,
    create_fuel_priority_manager,
)


class TestFuelPriorityLevel:
    """Tests for FuelPriorityLevel enum values."""

    def test_priority_ordering(self):
        """Test that priority levels are properly ordered."""
        # Lower value = higher priority
        assert FuelPriorityLevel.FUEL_EMERGENCY.value < FuelPriorityLevel.MINIMUM_FUEL.value
        assert FuelPriorityLevel.MINIMUM_FUEL.value < FuelPriorityLevel.MONITOR.value
        assert FuelPriorityLevel.MONITOR.value < FuelPriorityLevel.NORMAL.value

    def test_all_levels_defined(self):
        """Test that all expected levels are defined."""
        levels = list(FuelPriorityLevel)
        assert FuelPriorityLevel.FUEL_EMERGENCY in levels
        assert FuelPriorityLevel.MINIMUM_FUEL in levels
        assert FuelPriorityLevel.MONITOR in levels
        assert FuelPriorityLevel.NORMAL in levels


class TestFuelAwarePriorityManager:
    """Tests for FuelAwarePriorityManager."""

    @pytest.fixture
    def manager(self) -> FuelAwarePriorityManager:
        """Create a fuel priority manager for testing."""
        return create_fuel_priority_manager()

    def test_default_initialization(self, manager):
        """Test default manager initialization."""
        assert manager is not None

    def test_calculate_priority_normal(self, manager):
        """Test priority calculation for normal fuel state."""
        # Normal fuel state - plenty of reserve
        result = manager.calculate_priority(
            callsign="AAL123",
            fuel_remaining_lbs=40000,
            fuel_flow_lbs_hr=3000,
            reserve_fuel_lbs=5000,
            time_to_dest_min=60,  # 1 hour
        )
        assert result.priority_level == FuelPriorityLevel.NORMAL

    def test_calculate_priority_with_declared_minimum(self, manager):
        """Test priority for declared MINIMUM FUEL per AIM 5-5-15."""
        result = manager.calculate_priority(
            callsign="UAL456",
            fuel_remaining_lbs=20000,
            fuel_flow_lbs_hr=3000,
            reserve_fuel_lbs=5000,
            time_to_dest_min=60,
            has_declared_minimum_fuel=True,
        )
        assert result.priority_level == FuelPriorityLevel.MINIMUM_FUEL

    def test_calculate_priority_with_emergency(self, manager):
        """Test priority for MAYDAY FUEL emergency."""
        result = manager.calculate_priority(
            callsign="DAL789",
            fuel_remaining_lbs=15000,
            fuel_flow_lbs_hr=3000,
            reserve_fuel_lbs=5000,
            time_to_dest_min=60,
            has_declared_emergency=True,
        )
        assert result.priority_level == FuelPriorityLevel.FUEL_EMERGENCY

    def test_calculate_priority_tight_margin(self, manager):
        """Test priority with very tight fuel margin."""
        # Fuel at destination will be less than reserve
        result = manager.calculate_priority(
            callsign="SWA123",
            fuel_remaining_lbs=8000,  # Will have ~5000 at dest
            fuel_flow_lbs_hr=3000,
            reserve_fuel_lbs=5000,
            time_to_dest_min=60,  # Burns 3000
        )
        # Should be elevated priority due to tight margin
        assert result.priority_level in (
            FuelPriorityLevel.MINIMUM_FUEL,
            FuelPriorityLevel.MONITOR,
        )


class TestFuelPriorityState:
    """Tests for FuelPriorityState dataclass."""

    def test_state_creation(self):
        """Test creating a priority state."""
        state = FuelPriorityState(
            callsign="AAL123",
            fuel_remaining_lbs=40000,
            endurance_minutes=120,
            priority_score=100,
            priority_level=FuelPriorityLevel.NORMAL,
            reason="Normal fuel state",
        )
        assert state.callsign == "AAL123"
        assert state.fuel_remaining_lbs == 40000
        assert state.priority_level == FuelPriorityLevel.NORMAL

    def test_is_emergency(self):
        """Test emergency detection."""
        state = FuelPriorityState(
            callsign="AAL123",
            fuel_remaining_lbs=10000,
            endurance_minutes=30,
            priority_level=FuelPriorityLevel.FUEL_EMERGENCY,
        )
        assert state.is_emergency() is True

    def test_is_minimum_fuel(self):
        """Test minimum fuel detection."""
        state = FuelPriorityState(
            callsign="AAL123",
            fuel_remaining_lbs=15000,
            endurance_minutes=45,
            priority_level=FuelPriorityLevel.MINIMUM_FUEL,
        )
        assert state.is_minimum_fuel() is True

    def test_requires_priority(self):
        """Test priority requirement detection."""
        normal_state = FuelPriorityState(
            callsign="AAL123",
            fuel_remaining_lbs=40000,
            endurance_minutes=120,
            priority_score=100,
            priority_level=FuelPriorityLevel.NORMAL,
        )
        assert normal_state.requires_priority() is False

        priority_state = FuelPriorityState(
            callsign="UAL456",
            fuel_remaining_lbs=15000,
            endurance_minutes=45,
            priority_score=20,
            priority_level=FuelPriorityLevel.MINIMUM_FUEL,
        )
        assert priority_state.requires_priority() is True


class TestIntegration:
    """Integration tests for fuel priority in sequencing."""

    def test_manager_can_be_used_in_sequencing(self):
        """Test that manager works with sequencing integration."""
        manager = create_fuel_priority_manager()

        # Simulate aircraft in sequence with different fuel states
        aircraft_fuel_states = [
            ("AAL123", 50000, 3000, 5000, 60, False, False),  # Normal
            ("UAL456", 25000, 3000, 5000, 60, True, False),   # Declared minimum
            ("DAL789", 18000, 3000, 5000, 60, False, True),   # Emergency
        ]

        priorities = []
        for callsign, remaining, flow, reserve, time, min_decl, emerg in aircraft_fuel_states:
            result = manager.calculate_priority(
                callsign=callsign,
                fuel_remaining_lbs=remaining,
                fuel_flow_lbs_hr=flow,
                reserve_fuel_lbs=reserve,
                time_to_dest_min=time,
                has_declared_minimum_fuel=min_decl,
                has_declared_emergency=emerg,
            )
            priorities.append((callsign, result.priority_level))

        # Verify we got priorities for all
        assert len(priorities) == 3

        # Verify priority ordering
        assert priorities[0][1] == FuelPriorityLevel.NORMAL
        assert priorities[1][1] == FuelPriorityLevel.MINIMUM_FUEL
        assert priorities[2][1] == FuelPriorityLevel.FUEL_EMERGENCY
