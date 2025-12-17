"""Fixtures for ground operations tests."""

import pytest
from datetime import datetime, timedelta, timezone

from atcsim.ground.passenger_scaling import (
    PassengerManifest,
    BoardingMethod,
    BoardingStrategy,
    create_manifest,
    get_aircraft_capacity,
)
from atcsim.ground.turnaround import (
    Turnaround,
    TurnaroundActivity,
    ActivityType,
    ActivityStatus,
    create_standard_turnaround,
    create_quick_turnaround,
)
from atcsim.ground.services import (
    GroundServicesManager,
    ServiceProvider,
    GroundEquipment,
    EquipmentType,
    EquipmentStatus,
    GateAssignment,
    create_ground_services_manager,
    create_default_service_provider,
)
from atcsim.ground.coordinators import (
    FuelingCoordinator,
    BaggageCoordinator,
    CateringCoordinator,
    GateCoordinator,
    GroundOperationsCoordinator,
    create_ground_operations_coordinator,
)


@pytest.fixture
def base_time():
    """Standard test time."""
    return datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def passenger_manifest():
    """Create standard passenger manifest for B738."""
    return create_manifest(
        total_passengers=150,
        checked_bags=120,
        wheelchair_passengers=2,
        unaccompanied_minors=1,
        connecting_passengers=25,
    )


@pytest.fixture
def small_manifest():
    """Create small manifest for regional jet."""
    return create_manifest(
        total_passengers=50,
        checked_bags=40,
        wheelchair_passengers=0,
        unaccompanied_minors=0,
    )


@pytest.fixture
def large_manifest():
    """Create large manifest for widebody."""
    return create_manifest(
        total_passengers=300,
        checked_bags=250,
        wheelchair_passengers=5,
        unaccompanied_minors=2,
        connecting_passengers=60,
    )


@pytest.fixture
def ground_equipment():
    """Create basic ground equipment."""
    return GroundEquipment(
        equipment_type=EquipmentType.BELT_LOADER,
        equipment_number="BL-01",
        operator="Test Ground Services",
        home_base="A1",
    )


@pytest.fixture
def fuel_truck():
    """Create fuel truck equipment."""
    return GroundEquipment(
        equipment_type=EquipmentType.FUEL_TRUCK,
        equipment_number="FT-01",
        operator="Test Fueling",
    )


@pytest.fixture
def service_provider():
    """Create service provider with equipment."""
    provider = ServiceProvider(
        name="Test Ground Services",
        icao_code="TGS",
        provides_ramp=True,
        provides_fueling=True,
        provides_catering=True,
    )

    # Add some equipment
    for i in range(3):
        provider.add_equipment(GroundEquipment(
            equipment_type=EquipmentType.BELT_LOADER,
            equipment_number=f"BL-{i+1:02d}",
        ))

    for i in range(2):
        provider.add_equipment(GroundEquipment(
            equipment_type=EquipmentType.FUEL_TRUCK,
            equipment_number=f"FT-{i+1:02d}",
        ))

    provider.add_equipment(GroundEquipment(
        equipment_type=EquipmentType.CATERING_TRUCK,
        equipment_number="CT-01",
    ))

    return provider


@pytest.fixture
def ground_services_manager():
    """Create configured ground services manager."""
    manager = create_ground_services_manager("KJFK")
    provider = create_default_service_provider("JFK Ground", 5, 3, 4)
    manager.add_provider(provider)

    # Add gates
    for terminal in ["A", "B"]:
        for i in range(5):
            manager.add_gate(f"{terminal}{i+1}")

    return manager


@pytest.fixture
def gate_assignment(base_time):
    """Create gate assignment."""
    return GateAssignment(
        gate="A1",
        terminal="A",
        callsign="TEST123",
        aircraft_type="B738",
        scheduled_arrival=base_time,
        scheduled_departure=base_time + timedelta(hours=1),
    )


@pytest.fixture
def turnaround_activity():
    """Create basic turnaround activity."""
    return TurnaroundActivity(
        activity_type=ActivityType.DEPLANING,
        planned_duration_minutes=10.0,
        minimum_duration_minutes=5.0,
        maximum_duration_minutes=15.0,
    )


@pytest.fixture
def standard_turnaround():
    """Create standard turnaround with all activities."""
    return create_standard_turnaround("TEST123", "A1", "B738")


@pytest.fixture
def quick_turnaround():
    """Create quick turnaround."""
    return create_quick_turnaround("QUICK01", "B2", "A320")


@pytest.fixture
def fueling_coordinator(ground_services_manager):
    """Create fueling coordinator."""
    coord = FuelingCoordinator()
    coord.services_manager = ground_services_manager
    return coord


@pytest.fixture
def baggage_coordinator(ground_services_manager):
    """Create baggage coordinator."""
    coord = BaggageCoordinator()
    coord.services_manager = ground_services_manager
    return coord


@pytest.fixture
def catering_coordinator(ground_services_manager):
    """Create catering coordinator."""
    coord = CateringCoordinator()
    coord.services_manager = ground_services_manager
    return coord


@pytest.fixture
def gate_coordinator(ground_services_manager):
    """Create gate coordinator."""
    coord = GateCoordinator()
    coord.services_manager = ground_services_manager
    return coord


@pytest.fixture
def ground_ops_coordinator(ground_services_manager):
    """Create ground operations coordinator."""
    return create_ground_operations_coordinator(
        airport_icao="KJFK",
        services_manager=ground_services_manager,
    )
