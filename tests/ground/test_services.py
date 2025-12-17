"""
Comprehensive tests for ground services module.

Tests all enums, dataclasses, and the GroundServicesManager.
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from atcsim.ground.services import (
    EquipmentType,
    EquipmentStatus,
    GroundEquipment,
    ServiceProvider,
    GateAssignment,
    GroundServicesManager,
    create_ground_services_manager,
    create_default_service_provider,
)


# ==============================================================================
# ENUM TESTS
# ==============================================================================


class TestEquipmentType:
    """Test EquipmentType enum."""

    def test_all_passenger_handling_types_exist(self):
        """All passenger handling equipment types should exist."""
        assert hasattr(EquipmentType, "JETBRIDGE")
        assert hasattr(EquipmentType, "AIR_STAIRS")
        assert hasattr(EquipmentType, "PASSENGER_BUS")
        assert hasattr(EquipmentType, "WHEELCHAIR_LIFT")

    def test_all_baggage_cargo_types_exist(self):
        """All baggage/cargo equipment types should exist."""
        assert hasattr(EquipmentType, "BELT_LOADER")
        assert hasattr(EquipmentType, "CONTAINER_LOADER")
        assert hasattr(EquipmentType, "BAGGAGE_CART")
        assert hasattr(EquipmentType, "CARGO_LOADER")
        assert hasattr(EquipmentType, "ULD_DOLLY")

    def test_all_fuel_types_exist(self):
        """All fuel equipment types should exist."""
        assert hasattr(EquipmentType, "FUEL_TRUCK")
        assert hasattr(EquipmentType, "FUEL_HYDRANT_CART")

    def test_all_servicing_types_exist(self):
        """All servicing equipment types should exist."""
        assert hasattr(EquipmentType, "LAVATORY_TRUCK")
        assert hasattr(EquipmentType, "WATER_TRUCK")
        assert hasattr(EquipmentType, "CATERING_TRUCK")
        assert hasattr(EquipmentType, "CATERING_HIGH_LOADER")

    def test_all_power_air_types_exist(self):
        """All power/air equipment types should exist."""
        assert hasattr(EquipmentType, "GROUND_POWER_UNIT")
        assert hasattr(EquipmentType, "AIR_START_UNIT")
        assert hasattr(EquipmentType, "PRECONDITIONED_AIR")

    def test_all_aircraft_movement_types_exist(self):
        """All aircraft movement equipment types should exist."""
        assert hasattr(EquipmentType, "PUSHBACK_TUG")
        assert hasattr(EquipmentType, "TOW_BAR")
        assert hasattr(EquipmentType, "TOWBARLESS_TUG")

    def test_all_deicing_types_exist(self):
        """All de-icing equipment types should exist."""
        assert hasattr(EquipmentType, "DEICE_TRUCK")
        assert hasattr(EquipmentType, "ANTI_ICE_TRUCK")

    def test_all_support_types_exist(self):
        """All support equipment types should exist."""
        assert hasattr(EquipmentType, "CREW_BUS")
        assert hasattr(EquipmentType, "MAINTENANCE_VEHICLE")

    def test_equipment_type_count(self):
        """Verify expected number of equipment types (25 total)."""
        equipment_types = [e for e in EquipmentType]
        assert len(equipment_types) == 25


class TestEquipmentStatus:
    """Test EquipmentStatus enum."""

    def test_all_status_values_exist(self):
        """All equipment status values should exist."""
        assert hasattr(EquipmentStatus, "AVAILABLE")
        assert hasattr(EquipmentStatus, "ASSIGNED")
        assert hasattr(EquipmentStatus, "IN_USE")
        assert hasattr(EquipmentStatus, "EN_ROUTE")
        assert hasattr(EquipmentStatus, "MAINTENANCE")
        assert hasattr(EquipmentStatus, "REFUELING")

    def test_status_count(self):
        """Verify expected number of status values (6 total)."""
        statuses = [s for s in EquipmentStatus]
        assert len(statuses) == 6


# ==============================================================================
# GROUND EQUIPMENT TESTS
# ==============================================================================


class TestGroundEquipment:
    """Test GroundEquipment dataclass."""

    def test_creation_with_defaults(self):
        """Equipment should be created with sensible defaults."""
        equipment = GroundEquipment()

        assert equipment.id is not None
        assert len(equipment.id) > 0
        assert equipment.equipment_type == EquipmentType.BELT_LOADER
        assert equipment.status == EquipmentStatus.AVAILABLE
        assert equipment.equipment_number == ""
        assert equipment.operator == ""
        assert equipment.current_location == ""
        assert equipment.home_base == ""
        assert equipment.assigned_to is None
        assert equipment.assigned_at is None
        assert equipment.expected_release is None
        assert equipment.fuel_level_percent == 100.0
        assert equipment.operating_hours == 0.0
        assert equipment.last_maintenance is None
        assert equipment.next_maintenance is None

    def test_creation_with_custom_values(self, ground_equipment):
        """Equipment should accept custom values."""
        assert ground_equipment.equipment_type == EquipmentType.BELT_LOADER
        assert ground_equipment.equipment_number == "BL-01"
        assert ground_equipment.operator == "Test Ground Services"
        assert ground_equipment.home_base == "A1"

    def test_is_available_when_status_available(self, ground_equipment):
        """is_available should return True when status is AVAILABLE."""
        ground_equipment.status = EquipmentStatus.AVAILABLE
        assert ground_equipment.is_available is True

    def test_is_available_when_status_not_available(self, ground_equipment):
        """is_available should return False when status is not AVAILABLE."""
        ground_equipment.status = EquipmentStatus.ASSIGNED
        assert ground_equipment.is_available is False

        ground_equipment.status = EquipmentStatus.IN_USE
        assert ground_equipment.is_available is False

        ground_equipment.status = EquipmentStatus.MAINTENANCE
        assert ground_equipment.is_available is False

    def test_needs_fuel_below_threshold(self, ground_equipment):
        """needs_fuel should return True when fuel below 25%."""
        ground_equipment.fuel_level_percent = 24.0
        assert ground_equipment.needs_fuel is True

        ground_equipment.fuel_level_percent = 10.0
        assert ground_equipment.needs_fuel is True

        ground_equipment.fuel_level_percent = 0.0
        assert ground_equipment.needs_fuel is True

    def test_needs_fuel_above_threshold(self, ground_equipment):
        """needs_fuel should return False when fuel at or above 25%."""
        ground_equipment.fuel_level_percent = 25.0
        assert ground_equipment.needs_fuel is False

        ground_equipment.fuel_level_percent = 50.0
        assert ground_equipment.needs_fuel is False

        ground_equipment.fuel_level_percent = 100.0
        assert ground_equipment.needs_fuel is False

    def test_needs_maintenance_when_overdue(self, ground_equipment):
        """needs_maintenance should return True when maintenance is overdue."""
        past_time = datetime.now(timezone.utc) - timedelta(hours=1)
        ground_equipment.next_maintenance = past_time
        assert ground_equipment.needs_maintenance is True

    def test_needs_maintenance_when_not_overdue(self, ground_equipment):
        """needs_maintenance should return False when maintenance not overdue."""
        future_time = datetime.now(timezone.utc) + timedelta(hours=1)
        ground_equipment.next_maintenance = future_time
        assert ground_equipment.needs_maintenance is False

    def test_needs_maintenance_when_no_schedule(self, ground_equipment):
        """needs_maintenance should return False when no maintenance scheduled."""
        ground_equipment.next_maintenance = None
        assert ground_equipment.needs_maintenance is False

    def test_assign_updates_all_fields(self, ground_equipment):
        """assign() should update status, assignment, and location."""
        callsign = "TEST123"
        location = "A1"

        ground_equipment.assign(callsign, location)

        assert ground_equipment.status == EquipmentStatus.ASSIGNED
        assert ground_equipment.assigned_to == callsign
        assert ground_equipment.current_location == location
        assert ground_equipment.assigned_at is not None
        assert isinstance(ground_equipment.assigned_at, datetime)

    def test_start_service_changes_status(self, ground_equipment):
        """start_service() should change status to IN_USE."""
        ground_equipment.start_service()
        assert ground_equipment.status == EquipmentStatus.IN_USE

    def test_release_clears_assignment(self, ground_equipment):
        """release() should clear assignment and reset status."""
        # First assign
        ground_equipment.assign("TEST123", "A1")
        ground_equipment.expected_release = datetime.now(timezone.utc) + timedelta(hours=1)

        # Then release
        ground_equipment.release()

        assert ground_equipment.status == EquipmentStatus.AVAILABLE
        assert ground_equipment.assigned_to is None
        assert ground_equipment.assigned_at is None
        assert ground_equipment.expected_release is None

    def test_send_to_maintenance(self, ground_equipment):
        """send_to_maintenance() should update status and clear assignment."""
        ground_equipment.assign("TEST123", "A1")

        ground_equipment.send_to_maintenance("Scheduled maintenance")

        assert ground_equipment.status == EquipmentStatus.MAINTENANCE
        assert ground_equipment.assigned_to is None

    def test_unique_ids_for_different_instances(self):
        """Each equipment instance should have a unique ID."""
        equipment1 = GroundEquipment()
        equipment2 = GroundEquipment()

        assert equipment1.id != equipment2.id


# ==============================================================================
# SERVICE PROVIDER TESTS
# ==============================================================================


class TestServiceProvider:
    """Test ServiceProvider dataclass."""

    def test_creation_with_defaults(self):
        """Provider should be created with sensible defaults."""
        provider = ServiceProvider()

        assert provider.id is not None
        assert len(provider.id) > 0
        assert provider.name == ""
        assert provider.icao_code == ""
        assert provider.provides_fueling is False
        assert provider.provides_catering is False
        assert provider.provides_cleaning is False
        assert provider.provides_ramp is False
        assert provider.provides_passenger is False
        assert provider.equipment == {}
        assert provider.airports == []
        assert provider.on_time_performance == 0.95
        assert provider.average_delay_minutes == 5.0

    def test_creation_with_service_flags(self, service_provider):
        """Provider should accept service capability flags."""
        assert service_provider.name == "Test Ground Services"
        assert service_provider.icao_code == "TGS"
        assert service_provider.provides_ramp is True
        assert service_provider.provides_fueling is True
        assert service_provider.provides_catering is True

    def test_add_equipment_sets_operator(self):
        """add_equipment() should set the operator name on equipment."""
        provider = ServiceProvider(name="Test Provider")
        equipment = GroundEquipment(equipment_number="BL-01")

        provider.add_equipment(equipment)

        assert equipment.operator == "Test Provider"
        assert equipment.id in provider.equipment
        assert provider.equipment[equipment.id] == equipment

    def test_add_multiple_equipment(self, service_provider):
        """Provider should manage multiple equipment items."""
        assert len(service_provider.equipment) == 6  # 3 loaders + 2 trucks + 1 catering

    def test_get_available_equipment_by_type(self, service_provider):
        """get_available_equipment() should filter by type and availability."""
        belt_loaders = service_provider.get_available_equipment(EquipmentType.BELT_LOADER)
        assert len(belt_loaders) == 3

        fuel_trucks = service_provider.get_available_equipment(EquipmentType.FUEL_TRUCK)
        assert len(fuel_trucks) == 2

    def test_get_available_equipment_excludes_unavailable(self, service_provider):
        """get_available_equipment() should exclude non-available equipment."""
        # Mark one belt loader as in use
        belt_loaders = list(service_provider.equipment.values())
        belt_loader = [e for e in belt_loaders if e.equipment_type == EquipmentType.BELT_LOADER][0]
        belt_loader.status = EquipmentStatus.IN_USE

        available = service_provider.get_available_equipment(EquipmentType.BELT_LOADER)
        assert len(available) == 2
        assert belt_loader not in available

    def test_get_available_equipment_empty_when_none(self, service_provider):
        """get_available_equipment() should return empty list when none available."""
        available = service_provider.get_available_equipment(EquipmentType.DEICE_TRUCK)
        assert available == []

    def test_request_equipment_success(self, service_provider):
        """request_equipment() should assign and return equipment."""
        equipment = service_provider.request_equipment(
            EquipmentType.BELT_LOADER,
            "TEST123",
            "A1"
        )

        assert equipment is not None
        assert equipment.equipment_type == EquipmentType.BELT_LOADER
        assert equipment.status == EquipmentStatus.ASSIGNED
        assert equipment.assigned_to == "TEST123"
        assert equipment.current_location == "A1"

    def test_request_equipment_returns_none_when_unavailable(self, service_provider):
        """request_equipment() should return None when type unavailable."""
        equipment = service_provider.request_equipment(
            EquipmentType.DEICE_TRUCK,
            "TEST123",
            "A1"
        )

        assert equipment is None

    def test_request_equipment_returns_first_available(self, service_provider):
        """request_equipment() should return first available equipment."""
        # Get all belt loaders
        belt_loaders = [
            e for e in service_provider.equipment.values()
            if e.equipment_type == EquipmentType.BELT_LOADER
        ]

        # Request one
        equipment = service_provider.request_equipment(
            EquipmentType.BELT_LOADER,
            "TEST123",
            "A1"
        )

        # Should be the first one
        assert equipment == belt_loaders[0]


# ==============================================================================
# GATE ASSIGNMENT TESTS
# ==============================================================================


class TestGateAssignment:
    """Test GateAssignment dataclass."""

    def test_creation_with_defaults(self):
        """GateAssignment should be created with sensible defaults."""
        assignment = GateAssignment()

        assert assignment.id is not None
        assert len(assignment.id) > 0
        assert assignment.gate == ""
        assert assignment.terminal == ""
        assert assignment.callsign == ""
        assert assignment.aircraft_id == ""
        assert assignment.aircraft_type == ""
        assert assignment.scheduled_arrival is None
        assert assignment.scheduled_departure is None
        assert assignment.actual_arrival is None
        assert assignment.actual_departure is None
        assert assignment.is_occupied is False
        assert assignment.has_conflict is False
        assert assignment.conflict_with is None

    def test_creation_with_timing_data(self, gate_assignment, base_time):
        """GateAssignment should accept timing data."""
        assert gate_assignment.gate == "A1"
        assert gate_assignment.terminal == "A"
        assert gate_assignment.callsign == "TEST123"
        assert gate_assignment.aircraft_type == "B738"
        assert gate_assignment.scheduled_arrival == base_time
        assert gate_assignment.scheduled_departure == base_time + timedelta(hours=1)

    def test_duration_minutes_calculation(self, gate_assignment):
        """duration_minutes should calculate time between arrival and departure."""
        assert gate_assignment.duration_minutes == 60.0

    def test_duration_minutes_zero_when_missing_times(self):
        """duration_minutes should return 0 when times are missing."""
        assignment = GateAssignment()
        assert assignment.duration_minutes == 0.0

        assignment.scheduled_arrival = datetime.now(timezone.utc)
        assert assignment.duration_minutes == 0.0

    def test_is_overdue_when_past_departure_and_occupied(self, base_time):
        """is_overdue should be True when past departure and occupied."""
        # Create assignment in the past
        past_departure = datetime.now(timezone.utc) - timedelta(hours=1)
        assignment = GateAssignment(
            scheduled_departure=past_departure,
            is_occupied=True
        )

        assert assignment.is_overdue is True

    def test_is_overdue_false_when_not_occupied(self, base_time):
        """is_overdue should be False when not occupied."""
        past_departure = datetime.now(timezone.utc) - timedelta(hours=1)
        assignment = GateAssignment(
            scheduled_departure=past_departure,
            is_occupied=False
        )

        assert assignment.is_overdue is False

    def test_is_overdue_false_when_before_departure(self, base_time):
        """is_overdue should be False when before departure time."""
        future_departure = datetime.now(timezone.utc) + timedelta(hours=1)
        assignment = GateAssignment(
            scheduled_departure=future_departure,
            is_occupied=True
        )

        assert assignment.is_overdue is False

    def test_is_overdue_false_when_no_scheduled_departure(self):
        """is_overdue should be False when no scheduled departure."""
        assignment = GateAssignment(is_occupied=True)
        assert assignment.is_overdue is False

    def test_occupy_marks_occupied_and_sets_arrival(self, gate_assignment):
        """occupy() should mark as occupied and set actual arrival."""
        assert gate_assignment.is_occupied is False
        assert gate_assignment.actual_arrival is None

        gate_assignment.occupy()

        assert gate_assignment.is_occupied is True
        assert gate_assignment.actual_arrival is not None
        assert isinstance(gate_assignment.actual_arrival, datetime)

    def test_vacate_marks_vacant_and_sets_departure(self, gate_assignment):
        """vacate() should mark as vacant and set actual departure."""
        gate_assignment.occupy()

        gate_assignment.vacate()

        assert gate_assignment.is_occupied is False
        assert gate_assignment.actual_departure is not None
        assert isinstance(gate_assignment.actual_departure, datetime)


# ==============================================================================
# GROUND SERVICES MANAGER TESTS
# ==============================================================================


class TestGroundServicesManager:
    """Test GroundServicesManager class."""

    def test_creation_with_airport_code(self):
        """Manager should be created with airport code."""
        manager = GroundServicesManager(airport_icao="KJFK", terminal="A")

        assert manager.airport_icao == "KJFK"
        assert manager.terminal == "A"
        assert manager.providers == {}
        assert manager.gate_assignments == {}
        assert manager.gate_schedule == {}
        assert manager.shared_equipment == {}
        assert manager.gates == []
        assert manager.gate_aircraft_restrictions == {}

    def test_add_provider(self, service_provider):
        """add_provider() should add provider to manager."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_provider(service_provider)

        assert service_provider.id in manager.providers
        assert manager.providers[service_provider.id] == service_provider

    def test_add_gate_without_restrictions(self):
        """add_gate() should add gate to system."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        assert "A1" in manager.gates
        assert "A1" in manager.gate_schedule
        assert manager.gate_schedule["A1"] == []
        assert "A1" not in manager.gate_aircraft_restrictions

    def test_add_gate_with_restrictions(self):
        """add_gate() should store aircraft restrictions."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1", aircraft_restrictions=["B738", "A320"])

        assert "A1" in manager.gates
        assert "A1" in manager.gate_aircraft_restrictions
        assert manager.gate_aircraft_restrictions["A1"] == ["B738", "A320"]

    def test_assign_gate_success(self, base_time):
        """assign_gate() should create successful assignment."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        arrival = base_time
        departure = base_time + timedelta(hours=1)

        assignment = manager.assign_gate(
            gate="A1",
            callsign="TEST123",
            arrival=arrival,
            departure=departure,
            aircraft_type="B738"
        )

        assert assignment is not None
        assert assignment.gate == "A1"
        assert assignment.callsign == "TEST123"
        assert assignment.aircraft_type == "B738"
        assert assignment.scheduled_arrival == arrival
        assert assignment.scheduled_departure == departure
        assert assignment.id in manager.gate_assignments
        assert assignment in manager.gate_schedule["A1"]

    def test_assign_gate_rejects_restricted_aircraft(self, base_time):
        """assign_gate() should reject aircraft not in restrictions."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1", aircraft_restrictions=["B738", "A320"])

        assignment = manager.assign_gate(
            gate="A1",
            callsign="TEST123",
            arrival=base_time,
            departure=base_time + timedelta(hours=1),
            aircraft_type="B777"  # Not in allowed list
        )

        assert assignment is None

    def test_assign_gate_allows_permitted_aircraft(self, base_time):
        """assign_gate() should allow aircraft in restrictions."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1", aircraft_restrictions=["B738", "A320"])

        assignment = manager.assign_gate(
            gate="A1",
            callsign="TEST123",
            arrival=base_time,
            departure=base_time + timedelta(hours=1),
            aircraft_type="B738"
        )

        assert assignment is not None

    def test_check_gate_conflict_detects_overlap(self, base_time):
        """_check_gate_conflict() should detect time overlaps."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        # Assign first aircraft
        manager.assign_gate(
            gate="A1",
            callsign="FIRST",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        # Try to assign overlapping aircraft
        conflict = manager._check_gate_conflict(
            gate="A1",
            arrival=base_time + timedelta(minutes=30),
            departure=base_time + timedelta(hours=1, minutes=30)
        )

        assert conflict is not None

    def test_check_gate_conflict_allows_sequential(self, base_time):
        """_check_gate_conflict() should allow sequential assignments with buffer."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        # Assign first aircraft
        manager.assign_gate(
            gate="A1",
            callsign="FIRST",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        # Try to assign with proper buffer (default 10 minutes)
        conflict = manager._check_gate_conflict(
            gate="A1",
            arrival=base_time + timedelta(hours=1, minutes=15),
            departure=base_time + timedelta(hours=2, minutes=15)
        )

        assert conflict is None

    def test_check_gate_conflict_respects_buffer(self, base_time):
        """_check_gate_conflict() should respect buffer time."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        # Assign first aircraft
        manager.assign_gate(
            gate="A1",
            callsign="FIRST",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        # Try to assign within buffer (10 minutes)
        conflict = manager._check_gate_conflict(
            gate="A1",
            arrival=base_time + timedelta(hours=1, minutes=5),
            departure=base_time + timedelta(hours=2, minutes=5)
        )

        assert conflict is not None

    def test_assign_gate_calls_conflict_callback(self, base_time):
        """assign_gate() should call conflict callback when conflict occurs."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        conflict_callback = Mock()
        manager.on_gate_conflict(conflict_callback)

        # Assign first aircraft
        manager.assign_gate(
            gate="A1",
            callsign="FIRST",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        # Try conflicting assignment
        result = manager.assign_gate(
            gate="A1",
            callsign="SECOND",
            arrival=base_time + timedelta(minutes=30),
            departure=base_time + timedelta(hours=1, minutes=30)
        )

        assert result is None
        assert conflict_callback.called
        assert conflict_callback.call_count == 1

    def test_find_available_gate_success(self, base_time):
        """find_available_gate() should find available gate."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")
        manager.add_gate("A2")

        gate = manager.find_available_gate(
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        assert gate is not None
        assert gate in ["A1", "A2"]

    def test_find_available_gate_skips_occupied(self, base_time):
        """find_available_gate() should skip occupied gates."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")
        manager.add_gate("A2")

        # Occupy A1
        manager.assign_gate(
            gate="A1",
            callsign="FIRST",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        # Find gate for overlapping time
        gate = manager.find_available_gate(
            arrival=base_time + timedelta(minutes=30),
            departure=base_time + timedelta(hours=1, minutes=30)
        )

        assert gate == "A2"

    def test_find_available_gate_respects_terminal_preference(self, base_time):
        """find_available_gate() should respect terminal preference."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")
        manager.add_gate("B1")

        gate = manager.find_available_gate(
            arrival=base_time,
            departure=base_time + timedelta(hours=1),
            preferred_terminal="B"
        )

        assert gate == "B1"

    def test_find_available_gate_respects_aircraft_restrictions(self, base_time):
        """find_available_gate() should respect aircraft restrictions."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1", aircraft_restrictions=["B738"])
        manager.add_gate("A2")  # No restrictions

        gate = manager.find_available_gate(
            arrival=base_time,
            departure=base_time + timedelta(hours=1),
            aircraft_type="B777"
        )

        assert gate == "A2"

    def test_find_available_gate_returns_none_when_none_available(self, base_time):
        """find_available_gate() should return None when no gates available."""
        manager = GroundServicesManager(airport_icao="KJFK")
        manager.add_gate("A1")

        # Occupy the only gate
        manager.assign_gate(
            gate="A1",
            callsign="FIRST",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )

        # Try to find gate for overlapping time
        gate = manager.find_available_gate(
            arrival=base_time + timedelta(minutes=30),
            departure=base_time + timedelta(hours=1, minutes=30)
        )

        assert gate is None

    def test_request_service_equipment_from_provider(self, ground_services_manager):
        """request_service_equipment() should get equipment from provider."""
        equipment = ground_services_manager.request_service_equipment(
            EquipmentType.BELT_LOADER,
            "TEST123",
            "A1"
        )

        assert equipment is not None
        assert equipment.equipment_type == EquipmentType.BELT_LOADER
        assert equipment.assigned_to == "TEST123"

    def test_request_service_equipment_from_shared_pool(self):
        """request_service_equipment() should use shared pool when provider unavailable."""
        manager = GroundServicesManager(airport_icao="KJFK")

        # Add shared equipment
        shared = GroundEquipment(equipment_type=EquipmentType.DEICE_TRUCK)
        manager.shared_equipment[shared.id] = shared

        equipment = manager.request_service_equipment(
            EquipmentType.DEICE_TRUCK,
            "TEST123",
            "A1"
        )

        assert equipment is not None
        assert equipment == shared
        assert equipment.assigned_to == "TEST123"

    def test_request_service_equipment_returns_none_when_unavailable(self, ground_services_manager):
        """request_service_equipment() should return None when unavailable."""
        equipment = ground_services_manager.request_service_equipment(
            EquipmentType.DEICE_TRUCK,
            "TEST123",
            "A1"
        )

        assert equipment is None

    def test_release_equipment_from_provider(self, ground_services_manager):
        """release_equipment() should release provider equipment."""
        # Request equipment first
        equipment = ground_services_manager.request_service_equipment(
            EquipmentType.BELT_LOADER,
            "TEST123",
            "A1"
        )

        assert equipment.status == EquipmentStatus.ASSIGNED

        # Release it
        result = ground_services_manager.release_equipment(equipment.id)

        assert result is True
        assert equipment.status == EquipmentStatus.AVAILABLE
        assert equipment.assigned_to is None

    def test_release_equipment_from_shared_pool(self):
        """release_equipment() should release shared pool equipment."""
        manager = GroundServicesManager(airport_icao="KJFK")

        # Add and assign shared equipment
        shared = GroundEquipment(equipment_type=EquipmentType.DEICE_TRUCK)
        manager.shared_equipment[shared.id] = shared
        shared.assign("TEST123", "A1")

        # Release it
        result = manager.release_equipment(shared.id)

        assert result is True
        assert shared.status == EquipmentStatus.AVAILABLE

    def test_release_equipment_returns_false_for_unknown_id(self, ground_services_manager):
        """release_equipment() should return False for unknown equipment."""
        result = ground_services_manager.release_equipment("unknown-id")
        assert result is False

    def test_get_gate_status_all_gates(self, ground_services_manager, base_time):
        """get_gate_status() should return status for all gates."""
        # Occupy one gate
        assignment = ground_services_manager.assign_gate(
            gate="A1",
            callsign="TEST123",
            arrival=base_time,
            departure=base_time + timedelta(hours=1)
        )
        assignment.occupy()

        status = ground_services_manager.get_gate_status()

        assert "A1" in status
        assert status["A1"]["occupied"] is True
        assert status["A1"]["aircraft"] == "TEST123"
        assert status["A1"]["departure"] is not None

        assert "A2" in status
        assert status["A2"]["occupied"] is False
        assert status["A2"]["aircraft"] is None

    def test_get_equipment_availability_counts_by_type(self, ground_services_manager):
        """get_equipment_availability() should count available equipment by type."""
        availability = ground_services_manager.get_equipment_availability()

        assert "BELT_LOADER" in availability
        assert availability["BELT_LOADER"] == 5  # From default provider

        assert "FUEL_TRUCK" in availability
        assert availability["FUEL_TRUCK"] == 3

        assert "PUSHBACK_TUG" in availability
        assert availability["PUSHBACK_TUG"] == 4

        # Types not in provider should be 0
        assert availability["DEICE_TRUCK"] == 0

    def test_get_equipment_availability_excludes_unavailable(self, ground_services_manager):
        """get_equipment_availability() should exclude non-available equipment."""
        # Assign one belt loader
        ground_services_manager.request_service_equipment(
            EquipmentType.BELT_LOADER,
            "TEST123",
            "A1"
        )

        availability = ground_services_manager.get_equipment_availability()

        # Should have one less available
        assert availability["BELT_LOADER"] == 4


# ==============================================================================
# FACTORY FUNCTION TESTS
# ==============================================================================


class TestFactoryFunctions:
    """Test factory functions."""

    def test_create_ground_services_manager_basic(self):
        """create_ground_services_manager() should create manager."""
        manager = create_ground_services_manager("KJFK")

        assert isinstance(manager, GroundServicesManager)
        assert manager.airport_icao == "KJFK"
        assert manager.terminal == ""

    def test_create_ground_services_manager_with_terminal(self):
        """create_ground_services_manager() should accept terminal."""
        manager = create_ground_services_manager("KJFK", terminal="A")

        assert manager.airport_icao == "KJFK"
        assert manager.terminal == "A"

    def test_create_default_service_provider_basic(self):
        """create_default_service_provider() should create provider with equipment."""
        provider = create_default_service_provider("Test Provider")

        assert isinstance(provider, ServiceProvider)
        assert provider.name == "Test Provider"
        assert provider.provides_ramp is True
        assert provider.provides_fueling is True

        # Default equipment counts
        assert len(provider.get_available_equipment(EquipmentType.BELT_LOADER)) == 5
        assert len(provider.get_available_equipment(EquipmentType.FUEL_TRUCK)) == 3
        assert len(provider.get_available_equipment(EquipmentType.PUSHBACK_TUG)) == 4

    def test_create_default_service_provider_custom_counts(self):
        """create_default_service_provider() should accept custom equipment counts."""
        provider = create_default_service_provider(
            "Test Provider",
            num_belt_loaders=10,
            num_fuel_trucks=5,
            num_tugs=8
        )

        assert len(provider.get_available_equipment(EquipmentType.BELT_LOADER)) == 10
        assert len(provider.get_available_equipment(EquipmentType.FUEL_TRUCK)) == 5
        assert len(provider.get_available_equipment(EquipmentType.PUSHBACK_TUG)) == 8

    def test_create_default_service_provider_equipment_numbering(self):
        """create_default_service_provider() should number equipment correctly."""
        provider = create_default_service_provider("Test", 3, 2, 2)

        belt_loaders = provider.get_available_equipment(EquipmentType.BELT_LOADER)
        numbers = [e.equipment_number for e in belt_loaders]
        assert "BL-01" in numbers
        assert "BL-02" in numbers
        assert "BL-03" in numbers

        fuel_trucks = provider.get_available_equipment(EquipmentType.FUEL_TRUCK)
        numbers = [e.equipment_number for e in fuel_trucks]
        assert "FT-01" in numbers
        assert "FT-02" in numbers

        tugs = provider.get_available_equipment(EquipmentType.PUSHBACK_TUG)
        numbers = [e.equipment_number for e in tugs]
        assert "TUG-01" in numbers
        assert "TUG-02" in numbers
