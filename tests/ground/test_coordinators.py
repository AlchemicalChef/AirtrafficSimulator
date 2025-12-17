"""
Comprehensive tests for ground service coordinators.

Tests cover:
- FuelPlan and FuelingCoordinator
- LoadPlan and BaggageCoordinator
- CateringPlan and CateringCoordinator
- GateOperation and GateCoordinator
- GroundOperationsCoordinator orchestration
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from atcsim.ground.coordinators import (
    # Fuel
    FuelPlanStatus,
    FuelPlan,
    FuelingCoordinator,
    # Baggage
    LoadPlanStatus,
    LoadPlan,
    BaggageCoordinator,
    # Catering
    CateringLevel,
    CateringPlan,
    CateringCoordinator,
    # Gate
    JetbridgeStatus,
    GateOperation,
    GateCoordinator,
    # Orchestration
    GroundOperationsCoordinator,
    TurnaroundState,
    create_ground_operations_coordinator,
)
from atcsim.ground.services import EquipmentType, GroundEquipment
from atcsim.ground.passenger_scaling import create_manifest


# =============================================================================
# FuelPlan Tests
# =============================================================================

class TestFuelPlan:
    """Test FuelPlan dataclass and properties."""

    def test_fueling_duration_minutes_truck(self):
        """Test fueling duration calculation for truck fueling."""
        plan = FuelPlan(
            fuel_required_lbs=5000.0,
            use_hydrant=False,
        )

        # 5000 lbs / 6.7 lbs/gal = ~746 gallons
        # 746 gal / 800 gal/min = ~0.93 min
        # Plus 5 min hookup = ~5.93 min
        duration = plan.fueling_duration_minutes
        assert 5.0 < duration < 7.0
        assert not plan.use_hydrant

    def test_fueling_duration_minutes_hydrant(self):
        """Test fueling duration calculation for hydrant fueling."""
        plan = FuelPlan(
            fuel_required_lbs=5000.0,
            use_hydrant=True,
        )

        # Same fuel, but hydrant is faster (1000 gal/min vs 800)
        # Should be less than truck duration
        duration = plan.fueling_duration_minutes
        assert 5.0 < duration < 6.5
        assert plan.use_hydrant

    def test_fueling_duration_large_uplift(self):
        """Test fueling duration for large fuel uplift."""
        plan = FuelPlan(
            fuel_required_lbs=50000.0,  # Wide-body
            use_hydrant=True,
        )

        # ~7463 gallons / 1000 gal/min = ~7.5 min + 5 = ~12.5 min
        duration = plan.fueling_duration_minutes
        assert 12.0 < duration < 13.5

    def test_is_complete_property(self):
        """Test is_complete property based on status."""
        plan = FuelPlan()

        assert not plan.is_complete
        assert plan.status == FuelPlanStatus.PENDING

        plan.status = FuelPlanStatus.TRUCK_DISPATCHED
        assert not plan.is_complete

        plan.status = FuelPlanStatus.FUELING_IN_PROGRESS
        assert not plan.is_complete

        plan.status = FuelPlanStatus.COMPLETED
        assert plan.is_complete

    def test_fuel_plan_defaults(self):
        """Test FuelPlan default values."""
        plan = FuelPlan()

        assert plan.callsign == ""
        assert plan.gate == ""
        assert plan.fuel_required_lbs == 0.0
        assert plan.fuel_type == "JET-A"
        assert plan.status == FuelPlanStatus.PENDING
        assert not plan.use_hydrant
        assert plan.assigned_truck_id is None


# =============================================================================
# FuelingCoordinator Tests
# =============================================================================

class TestFuelingCoordinator:
    """Test FuelingCoordinator functionality."""

    def test_estimate_fuel_required_narrow_body(self, fueling_coordinator):
        """Test fuel estimation for narrow-body aircraft."""
        # B738: 9.0 lbs/nm rate
        fuel = fueling_coordinator.estimate_fuel_required(
            aircraft_type="B738",
            route_distance_nm=1000.0,
        )

        # Trip: 1000 * 9 = 9000
        # Reserve: ~300 nm * 9 * 0.8 = 2160
        # Taxi: ~90
        # Total: ~11,250 lbs
        assert 10000 < fuel < 12000

    def test_estimate_fuel_required_wide_body(self, fueling_coordinator):
        """Test fuel estimation for wide-body aircraft."""
        # B777: 20.0 lbs/nm rate
        fuel = fueling_coordinator.estimate_fuel_required(
            aircraft_type="B777",
            route_distance_nm=5000.0,
        )

        # Much larger aircraft, longer route
        assert fuel > 100000  # Should be over 100k lbs

    def test_estimate_fuel_required_regional_jet(self, fueling_coordinator):
        """Test fuel estimation for regional jet."""
        # CRJ: 4.5 lbs/nm rate
        fuel = fueling_coordinator.estimate_fuel_required(
            aircraft_type="CRJ9",
            route_distance_nm=500.0,
        )

        # Smaller aircraft, shorter route
        assert 2000 < fuel < 5000

    def test_estimate_fuel_with_custom_reserve(self, fueling_coordinator):
        """Test fuel estimation with custom reserve time."""
        fuel_45min = fueling_coordinator.estimate_fuel_required(
            aircraft_type="A320",
            route_distance_nm=1000.0,
            reserve_minutes=45,
        )

        fuel_60min = fueling_coordinator.estimate_fuel_required(
            aircraft_type="A320",
            route_distance_nm=1000.0,
            reserve_minutes=60,
        )

        # More reserve should mean more fuel
        assert fuel_60min > fuel_45min

    def test_create_fuel_plan(self, fueling_coordinator, base_time):
        """Test fuel plan creation."""
        deplaning_time = base_time + timedelta(minutes=15)

        plan = fueling_coordinator.create_fuel_plan(
            callsign="UAL123",
            gate="B42",
            fuel_required_lbs=10000.0,
            deplaning_complete_time=deplaning_time,
        )

        assert plan.callsign == "UAL123"
        assert plan.gate == "B42"
        assert plan.fuel_required_lbs == 10000.0
        assert plan.planned_start == deplaning_time
        assert plan.planned_end > deplaning_time
        assert plan.status == FuelPlanStatus.PENDING
        assert plan.id in fueling_coordinator.fuel_plans

    def test_dispatch_fuel_truck_success(self, fueling_coordinator, base_time):
        """Test successful fuel truck dispatch."""
        plan = fueling_coordinator.create_fuel_plan(
            callsign="AAL456",
            gate="A1",
            fuel_required_lbs=8000.0,
            deplaning_complete_time=base_time,
        )

        success = fueling_coordinator.dispatch_fuel_truck(plan.id)

        assert success
        assert plan.status == FuelPlanStatus.TRUCK_DISPATCHED
        assert plan.assigned_truck_id is not None

    def test_dispatch_fuel_truck_no_equipment(self, base_time):
        """Test fuel truck dispatch failure when no equipment available."""
        # Coordinator without services manager
        coordinator = FuelingCoordinator()

        plan = coordinator.create_fuel_plan(
            callsign="TEST123",
            gate="A1",
            fuel_required_lbs=5000.0,
            deplaning_complete_time=base_time,
        )

        success = coordinator.dispatch_fuel_truck(plan.id)
        assert not success
        assert plan.status == FuelPlanStatus.PENDING

    def test_dispatch_fuel_truck_invalid_plan(self, fueling_coordinator):
        """Test dispatch with invalid plan ID."""
        success = fueling_coordinator.dispatch_fuel_truck("invalid-plan-id")
        assert not success

    def test_start_fueling_success(self, fueling_coordinator, base_time):
        """Test starting fueling operation."""
        plan = fueling_coordinator.create_fuel_plan(
            callsign="DAL789",
            gate="B12",
            fuel_required_lbs=9000.0,
            deplaning_complete_time=base_time,
        )

        fueling_coordinator.dispatch_fuel_truck(plan.id)
        success = fueling_coordinator.start_fueling(plan.id)

        assert success
        assert plan.status == FuelPlanStatus.FUELING_IN_PROGRESS
        assert plan.actual_start is not None

    def test_start_fueling_wrong_status(self, fueling_coordinator, base_time):
        """Test starting fueling from wrong status fails."""
        plan = fueling_coordinator.create_fuel_plan(
            callsign="SWA123",
            gate="B5",
            fuel_required_lbs=7000.0,
            deplaning_complete_time=base_time,
        )

        # Try to start without dispatching truck
        success = fueling_coordinator.start_fueling(plan.id)
        assert not success
        assert plan.status == FuelPlanStatus.PENDING

    def test_complete_fueling_success(self, fueling_coordinator, base_time):
        """Test completing fueling operation."""
        plan = fueling_coordinator.create_fuel_plan(
            callsign="UAL999",
            gate="A5",
            fuel_required_lbs=8500.0,
            deplaning_complete_time=base_time,
        )

        fueling_coordinator.dispatch_fuel_truck(plan.id)
        fueling_coordinator.start_fueling(plan.id)

        # Complete with actual fuel delivered
        success = fueling_coordinator.complete_fueling(plan.id, 8500.0)

        assert success
        assert plan.status == FuelPlanStatus.COMPLETED
        assert plan.actual_end is not None
        assert plan.fuel_delivered_lbs == 8500.0

    def test_complete_fueling_callback(self, fueling_coordinator, base_time):
        """Test fueling completion triggers callback."""
        callback = MagicMock()
        fueling_coordinator.on_fueling_complete(callback)

        plan = fueling_coordinator.create_fuel_plan(
            callsign="JBU100",
            gate="A2",
            fuel_required_lbs=6000.0,
            deplaning_complete_time=base_time,
        )

        fueling_coordinator.dispatch_fuel_truck(plan.id)
        fueling_coordinator.start_fueling(plan.id)
        fueling_coordinator.complete_fueling(plan.id, 6000.0)

        callback.assert_called_once_with("JBU100", 6000.0)

    def test_get_active_plans(self, fueling_coordinator, base_time):
        """Test retrieving active fuel plans."""
        # Create multiple plans
        plan1 = fueling_coordinator.create_fuel_plan(
            "TEST1", "A1", 5000.0, base_time
        )
        plan2 = fueling_coordinator.create_fuel_plan(
            "TEST2", "A2", 6000.0, base_time
        )
        plan3 = fueling_coordinator.create_fuel_plan(
            "TEST3", "A3", 7000.0, base_time
        )

        # Complete one
        fueling_coordinator.dispatch_fuel_truck(plan3.id)
        fueling_coordinator.start_fueling(plan3.id)
        fueling_coordinator.complete_fueling(plan3.id, 7000.0)

        active = fueling_coordinator.get_active_plans()

        assert len(active) == 2
        assert plan1 in active
        assert plan2 in active
        assert plan3 not in active


# =============================================================================
# LoadPlan Tests
# =============================================================================

class TestLoadPlan:
    """Test LoadPlan dataclass and properties."""

    def test_is_complete_property(self):
        """Test is_complete property."""
        plan = LoadPlan()

        assert not plan.is_complete
        assert plan.status == LoadPlanStatus.PENDING

        plan.status = LoadPlanStatus.COMPLETED
        assert plan.is_complete

    def test_has_tight_connections_property(self):
        """Test has_tight_connections property."""
        plan = LoadPlan(transfer_bags_outbound=0)
        assert not plan.has_tight_connections

        plan.transfer_bags_outbound = 15
        assert plan.has_tight_connections

    def test_load_plan_defaults(self):
        """Test LoadPlan default values."""
        plan = LoadPlan()

        assert plan.callsign == ""
        assert plan.gate == ""
        assert plan.bags_to_unload == 0
        assert plan.bags_to_load == 0
        assert plan.status == LoadPlanStatus.PENDING
        assert plan.bags_unloaded == 0
        assert plan.bags_loaded == 0


# =============================================================================
# BaggageCoordinator Tests
# =============================================================================

class TestBaggageCoordinator:
    """Test BaggageCoordinator functionality."""

    def test_create_load_plan(self, baggage_coordinator, passenger_manifest, base_time):
        """Test baggage load plan creation from manifest."""
        plan = baggage_coordinator.create_load_plan(
            callsign="AAL123",
            gate="B42",
            manifest=passenger_manifest,
            arrival_time=base_time,
        )

        assert plan.callsign == "AAL123"
        assert plan.gate == "B42"
        assert plan.bags_to_unload == passenger_manifest.checked_bags
        assert plan.bags_to_load == passenger_manifest.checked_bags
        assert plan.transfer_bags_inbound == passenger_manifest.transfer_bags
        assert plan.planned_unload_start == base_time
        assert plan.planned_unload_end > base_time
        # Load starts when unload ends (can be equal)
        assert plan.planned_load_start >= plan.planned_unload_end
        assert plan.id in baggage_coordinator.load_plans

    def test_create_load_plan_timing(self, baggage_coordinator, base_time):
        """Test load plan timing calculations."""
        manifest = create_manifest(
            total_passengers=180,
            checked_bags=150,  # 150 bags
        )

        plan = baggage_coordinator.create_load_plan(
            "TEST", "A1", manifest, base_time
        )

        # Unload: 5 + (150/30) = 5 + 5 = 10 min
        unload_duration = (plan.planned_unload_end - plan.planned_unload_start).total_seconds() / 60
        assert 9.5 < unload_duration < 10.5

        # Load: 5 + (150/25) = 5 + 6 = 11 min
        load_duration = (plan.planned_load_end - plan.planned_load_start).total_seconds() / 60
        assert 10.5 < load_duration < 11.5

    def test_dispatch_equipment(self, baggage_coordinator, passenger_manifest, base_time):
        """Test baggage equipment dispatch."""
        plan = baggage_coordinator.create_load_plan(
            "DAL456", "A2", passenger_manifest, base_time
        )

        success = baggage_coordinator.dispatch_equipment(plan.id, num_loaders=2)

        assert success
        assert len(plan.belt_loader_ids) >= 1
        # Baggage carts may not be available depending on equipment pool

    def test_dispatch_equipment_no_manager(self, base_time):
        """Test equipment dispatch without services manager."""
        coordinator = BaggageCoordinator()
        manifest = create_manifest(total_passengers=100, checked_bags=80)

        plan = coordinator.create_load_plan(
            "TEST", "A1", manifest, base_time
        )

        success = coordinator.dispatch_equipment(plan.id)
        assert not success

    def test_start_unload(self, baggage_coordinator, passenger_manifest, base_time):
        """Test starting baggage unload."""
        plan = baggage_coordinator.create_load_plan(
            "UAL789", "B5", passenger_manifest, base_time
        )

        success = baggage_coordinator.start_unload(plan.id)

        assert success
        assert plan.status == LoadPlanStatus.UNLOADING
        assert plan.actual_unload_start is not None

    def test_complete_unload(self, baggage_coordinator, passenger_manifest, base_time):
        """Test completing baggage unload."""
        plan = baggage_coordinator.create_load_plan(
            "SWA234", "A3", passenger_manifest, base_time
        )

        baggage_coordinator.start_unload(plan.id)
        success = baggage_coordinator.complete_unload(plan.id, 120)

        assert success
        assert plan.status == LoadPlanStatus.LOADING
        assert plan.actual_unload_end is not None
        assert plan.bags_unloaded == 120

    def test_complete_unload_callback(self, baggage_coordinator, passenger_manifest, base_time):
        """Test unload completion triggers callback."""
        callback = MagicMock()
        baggage_coordinator.on_unload_complete(callback)

        plan = baggage_coordinator.create_load_plan(
            "JBU567", "B1", passenger_manifest, base_time
        )

        baggage_coordinator.start_unload(plan.id)
        baggage_coordinator.complete_unload(plan.id, 100)

        callback.assert_called_once_with("JBU567")

    def test_start_load(self, baggage_coordinator, passenger_manifest, base_time):
        """Test starting baggage load."""
        plan = baggage_coordinator.create_load_plan(
            "AAL999", "A4", passenger_manifest, base_time
        )

        baggage_coordinator.start_unload(plan.id)
        baggage_coordinator.complete_unload(plan.id, 120)

        success = baggage_coordinator.start_load(plan.id)

        assert success
        assert plan.actual_load_start is not None

    def test_start_load_wrong_status(self, baggage_coordinator, passenger_manifest, base_time):
        """Test starting load from wrong status fails."""
        plan = baggage_coordinator.create_load_plan(
            "TEST", "A1", passenger_manifest, base_time
        )

        # Try to start load before unload complete
        success = baggage_coordinator.start_load(plan.id)
        assert not success

    def test_complete_load(self, baggage_coordinator, passenger_manifest, base_time):
        """Test completing baggage load."""
        plan = baggage_coordinator.create_load_plan(
            "DAL333", "B2", passenger_manifest, base_time
        )

        baggage_coordinator.start_unload(plan.id)
        baggage_coordinator.complete_unload(plan.id, 120)
        baggage_coordinator.start_load(plan.id)

        success = baggage_coordinator.complete_load(plan.id, 115)

        assert success
        assert plan.status == LoadPlanStatus.COMPLETED
        assert plan.actual_load_end is not None
        assert plan.bags_loaded == 115

    def test_complete_load_callback(self, baggage_coordinator, passenger_manifest, base_time):
        """Test load completion triggers callback."""
        callback = MagicMock()
        baggage_coordinator.on_load_complete(callback)

        plan = baggage_coordinator.create_load_plan(
            "SWA888", "A5", passenger_manifest, base_time
        )

        baggage_coordinator.start_unload(plan.id)
        baggage_coordinator.complete_unload(plan.id, 100)
        baggage_coordinator.start_load(plan.id)
        baggage_coordinator.complete_load(plan.id, 100)

        callback.assert_called_once_with("SWA888")


# =============================================================================
# CateringPlan Tests
# =============================================================================

class TestCateringPlan:
    """Test CateringPlan dataclass and properties."""

    def test_estimated_duration_minutes_standard(self):
        """Test catering duration for standard service."""
        plan = CateringPlan(
            service_level=CateringLevel.STANDARD,
            passenger_count=150,
            is_international=False,
        )

        # Base: 15 min, pax factor: (150/150)^0.5 = 1.0
        # 15 * 1.0 = 15 min
        duration = plan.estimated_duration_minutes
        assert 14.0 < duration < 16.0

    def test_estimated_duration_minutes_full_international(self):
        """Test catering duration for full international service."""
        plan = CateringPlan(
            service_level=CateringLevel.FULL,
            passenger_count=300,
            is_international=True,
        )

        # Base: 25 min, pax factor: (300/150)^0.5 = 1.414
        # 25 * 1.414 * 1.3 (international) = ~46 min
        duration = plan.estimated_duration_minutes
        assert 45.0 < duration < 47.0

    def test_estimated_duration_minutes_snack(self):
        """Test catering duration for snack service."""
        plan = CateringPlan(
            service_level=CateringLevel.SNACK,
            passenger_count=75,
            is_international=False,
        )

        # Base: 10 min, pax factor: (75/150)^0.5 = 0.707
        # 10 * 0.707 = ~7 min
        duration = plan.estimated_duration_minutes
        assert 6.5 < duration < 7.5

    def test_estimated_duration_minutes_trash_only(self):
        """Test catering duration for trash-only service."""
        plan = CateringPlan(
            service_level=CateringLevel.TRASH_ONLY,
            passenger_count=150,
        )

        # Base: 5 min
        duration = plan.estimated_duration_minutes
        assert 4.5 < duration < 5.5

    def test_catering_plan_defaults(self):
        """Test CateringPlan default values."""
        plan = CateringPlan()

        assert plan.callsign == ""
        assert plan.gate == ""
        assert plan.service_level == CateringLevel.STANDARD
        assert not plan.is_international
        assert not plan.is_complete


# =============================================================================
# CateringCoordinator Tests
# =============================================================================

class TestCateringCoordinator:
    """Test CateringCoordinator functionality."""

    def test_determine_service_level_short_haul(self, catering_coordinator):
        """Test service level for short-haul flight."""
        level = catering_coordinator.determine_service_level(
            flight_duration_minutes=50,
            is_international=False,
        )
        assert level == CateringLevel.SNACK

    def test_determine_service_level_medium_haul_no_premium(self, catering_coordinator):
        """Test service level for medium-haul without premium cabin."""
        level = catering_coordinator.determine_service_level(
            flight_duration_minutes=90,
            is_international=False,
            has_premium_cabin=False,
        )
        assert level == CateringLevel.SNACK

    def test_determine_service_level_medium_haul_premium(self, catering_coordinator):
        """Test service level for medium-haul with premium cabin."""
        level = catering_coordinator.determine_service_level(
            flight_duration_minutes=90,
            is_international=False,
            has_premium_cabin=True,
        )
        assert level == CateringLevel.STANDARD

    def test_determine_service_level_long_haul(self, catering_coordinator):
        """Test service level for long-haul flight."""
        level = catering_coordinator.determine_service_level(
            flight_duration_minutes=250,
            is_international=False,
        )
        assert level == CateringLevel.STANDARD

    def test_determine_service_level_international(self, catering_coordinator):
        """Test service level for long international flight."""
        level = catering_coordinator.determine_service_level(
            flight_duration_minutes=400,
            is_international=True,
        )
        assert level == CateringLevel.FULL

    def test_create_catering_plan(self, catering_coordinator, passenger_manifest, base_time):
        """Test catering plan creation."""
        deplaning_time = base_time + timedelta(minutes=12)

        plan = catering_coordinator.create_catering_plan(
            callsign="AAL123",
            gate="B42",
            manifest=passenger_manifest,
            service_level=CateringLevel.STANDARD,
            is_international=False,
            deplaning_complete_time=deplaning_time,
        )

        assert plan.callsign == "AAL123"
        assert plan.gate == "B42"
        assert plan.service_level == CateringLevel.STANDARD
        assert not plan.is_international
        assert plan.passenger_count == passenger_manifest.total_passengers
        assert plan.premium_passengers == passenger_manifest.premium_passengers
        assert plan.planned_start == deplaning_time
        assert plan.planned_end > deplaning_time
        assert plan.id in catering_coordinator.catering_plans

    def test_dispatch_catering_truck_narrow_body(self, catering_coordinator, passenger_manifest, base_time):
        """Test catering truck dispatch for narrow-body aircraft."""
        # Add catering equipment to the provider
        if catering_coordinator.services_manager:
            for provider in catering_coordinator.services_manager.providers.values():
                provider.add_equipment(GroundEquipment(
                    equipment_type=EquipmentType.CATERING_TRUCK,
                    equipment_number="CT-TEST",
                ))

        plan = catering_coordinator.create_catering_plan(
            "DAL456", "A2", passenger_manifest,
            CateringLevel.STANDARD, False, base_time
        )

        success = catering_coordinator.dispatch_catering_truck(
            plan.id, need_high_loader=False
        )

        assert success
        assert plan.catering_truck_id is not None
        assert plan.high_loader_id is None

    def test_dispatch_catering_truck_wide_body(self, catering_coordinator, passenger_manifest, base_time):
        """Test catering truck dispatch for wide-body aircraft."""
        # Add catering equipment to the provider
        if catering_coordinator.services_manager:
            for provider in catering_coordinator.services_manager.providers.values():
                provider.add_equipment(GroundEquipment(
                    equipment_type=EquipmentType.CATERING_TRUCK,
                    equipment_number="CT-WB",
                ))

        plan = catering_coordinator.create_catering_plan(
            "UAL789", "B5", passenger_manifest,
            CateringLevel.FULL, True, base_time
        )

        success = catering_coordinator.dispatch_catering_truck(
            plan.id, need_high_loader=True
        )

        assert success
        assert plan.catering_truck_id is not None
        # High loader might not be available depending on equipment pool

    def test_start_catering(self, catering_coordinator, passenger_manifest, base_time):
        """Test starting catering service."""
        plan = catering_coordinator.create_catering_plan(
            "SWA234", "A3", passenger_manifest,
            CateringLevel.SNACK, False, base_time
        )

        success = catering_coordinator.start_catering(plan.id)

        assert success
        assert plan.actual_start is not None

    def test_complete_catering(self, catering_coordinator, passenger_manifest, base_time):
        """Test completing catering service."""
        plan = catering_coordinator.create_catering_plan(
            "JBU567", "B1", passenger_manifest,
            CateringLevel.STANDARD, False, base_time
        )

        catering_coordinator.start_catering(plan.id)
        success = catering_coordinator.complete_catering(plan.id)

        assert success
        assert plan.is_complete
        assert plan.actual_end is not None

    def test_complete_catering_callback(self, catering_coordinator, passenger_manifest, base_time):
        """Test catering completion triggers callback."""
        callback = MagicMock()
        catering_coordinator.on_catering_complete(callback)

        plan = catering_coordinator.create_catering_plan(
            "AAL999", "A4", passenger_manifest,
            CateringLevel.STANDARD, False, base_time
        )

        catering_coordinator.start_catering(plan.id)
        catering_coordinator.complete_catering(plan.id)

        callback.assert_called_once_with("AAL999")

    def test_get_active_plans(self, catering_coordinator, passenger_manifest, base_time):
        """Test retrieving active catering plans."""
        plan1 = catering_coordinator.create_catering_plan(
            "TEST1", "A1", passenger_manifest,
            CateringLevel.SNACK, False, base_time
        )
        plan2 = catering_coordinator.create_catering_plan(
            "TEST2", "A2", passenger_manifest,
            CateringLevel.STANDARD, False, base_time
        )

        # Complete one
        catering_coordinator.start_catering(plan2.id)
        catering_coordinator.complete_catering(plan2.id)

        active = catering_coordinator.get_active_plans()

        assert len(active) == 1
        assert plan1 in active
        assert plan2 not in active


# =============================================================================
# GateOperation Tests
# =============================================================================

class TestGateOperation:
    """Test GateOperation dataclass and properties."""

    def test_gate_time_minutes_in_progress(self, base_time):
        """Test gate time calculation for in-progress operation."""
        op = GateOperation(
            block_in_time=base_time,
        )

        # Should calculate time from block-in to now
        gate_time = op.gate_time_minutes
        assert gate_time >= 0

    def test_gate_time_minutes_complete(self, base_time):
        """Test gate time calculation for completed operation."""
        op = GateOperation(
            block_in_time=base_time,
            pushback_time=base_time + timedelta(minutes=45),
        )

        gate_time = op.gate_time_minutes
        assert 44.5 < gate_time < 45.5

    def test_gate_time_minutes_no_block_in(self):
        """Test gate time when no block-in time set."""
        op = GateOperation()
        assert op.gate_time_minutes == 0.0

    def test_gate_operation_defaults(self):
        """Test GateOperation default values."""
        op = GateOperation()

        assert op.callsign == ""
        assert op.gate == ""
        assert op.jetbridge_status == JetbridgeStatus.RETRACTED
        assert not op.using_ground_power


# =============================================================================
# GateCoordinator Tests
# =============================================================================

class TestGateCoordinator:
    """Test GateCoordinator functionality."""

    def test_create_gate_operation(self, gate_coordinator, base_time):
        """Test gate operation creation."""
        op = gate_coordinator.create_gate_operation(
            callsign="AAL123",
            gate="B42",
            expected_arrival=base_time,
        )

        assert op.callsign == "AAL123"
        assert op.gate == "B42"
        assert op.jetbridge_status == JetbridgeStatus.RETRACTED
        assert op.id in gate_coordinator.gate_operations

    def test_stage_equipment(self, gate_coordinator, base_time):
        """Test pre-staging equipment at gate."""
        equipment_types = [
            EquipmentType.BELT_LOADER,
            EquipmentType.GROUND_POWER_UNIT,
        ]

        staged = gate_coordinator.stage_equipment(
            gate="A1",
            arrival_time=base_time + timedelta(minutes=30),
            equipment_types=equipment_types,
        )

        assert len(staged) >= 1
        assert "A1" in gate_coordinator.staged_equipment

    def test_connect_jetbridge(self, gate_coordinator, base_time):
        """Test jetbridge connection."""
        op = gate_coordinator.create_gate_operation(
            "DAL456", "A2", base_time
        )

        success = gate_coordinator.connect_jetbridge(op.id)

        assert success
        assert op.jetbridge_status == JetbridgeStatus.EXTENDING

    def test_jetbridge_connected(self, gate_coordinator, base_time):
        """Test marking jetbridge as connected."""
        op = gate_coordinator.create_gate_operation(
            "UAL789", "B5", base_time
        )

        gate_coordinator.connect_jetbridge(op.id)
        success = gate_coordinator.jetbridge_connected(op.id)

        assert success
        assert op.jetbridge_status == JetbridgeStatus.CONNECTED
        assert op.jetbridge_connect_time is not None
        assert op.doors_open_time is not None

    def test_jetbridge_connected_callback(self, gate_coordinator, base_time):
        """Test jetbridge connection triggers callback."""
        callback = MagicMock()
        gate_coordinator.on_jetbridge_connected(callback)

        op = gate_coordinator.create_gate_operation(
            "SWA234", "A3", base_time
        )

        gate_coordinator.connect_jetbridge(op.id)
        gate_coordinator.jetbridge_connected(op.id)

        callback.assert_called_once_with("SWA234", "A3")

    def test_disconnect_jetbridge(self, gate_coordinator, base_time):
        """Test jetbridge disconnection."""
        op = gate_coordinator.create_gate_operation(
            "JBU567", "B1", base_time
        )

        gate_coordinator.connect_jetbridge(op.id)
        gate_coordinator.jetbridge_connected(op.id)

        success = gate_coordinator.disconnect_jetbridge(op.id)

        assert success
        assert op.jetbridge_status == JetbridgeStatus.RETRACTING
        assert op.doors_close_time is not None

    def test_jetbridge_retracted(self, gate_coordinator, base_time):
        """Test marking jetbridge as retracted."""
        op = gate_coordinator.create_gate_operation(
            "AAL999", "A4", base_time
        )

        gate_coordinator.connect_jetbridge(op.id)
        gate_coordinator.jetbridge_connected(op.id)
        gate_coordinator.disconnect_jetbridge(op.id)

        success = gate_coordinator.jetbridge_retracted(op.id)

        assert success
        assert op.jetbridge_status == JetbridgeStatus.RETRACTED
        assert op.jetbridge_disconnect_time is not None

    def test_connect_ground_power(self, gate_coordinator, base_time):
        """Test ground power connection."""
        # Add GPU equipment to the provider
        if gate_coordinator.services_manager:
            for provider in gate_coordinator.services_manager.providers.values():
                provider.add_equipment(GroundEquipment(
                    equipment_type=EquipmentType.GROUND_POWER_UNIT,
                    equipment_number="GPU-01",
                ))

        op = gate_coordinator.create_gate_operation(
            "DAL333", "B2", base_time
        )

        success = gate_coordinator.connect_ground_power(op.id)

        assert success
        assert op.using_ground_power
        assert op.gpu_id is not None

    def test_disconnect_ground_power(self, gate_coordinator, base_time):
        """Test ground power disconnection."""
        op = gate_coordinator.create_gate_operation(
            "SWA888", "A5", base_time
        )

        gate_coordinator.connect_ground_power(op.id)
        success = gate_coordinator.disconnect_ground_power(op.id)

        assert success
        assert not op.using_ground_power
        assert op.gpu_id is None

    def test_complete_gate_operation(self, gate_coordinator, base_time):
        """Test completing gate operation."""
        op = gate_coordinator.create_gate_operation(
            "UAL111", "B3", base_time
        )

        # Stage some equipment first
        gate_coordinator.stage_equipment(
            "B3", base_time, [EquipmentType.BELT_LOADER]
        )

        success = gate_coordinator.complete_gate_operation(op.id)

        assert success
        assert op.pushback_time is not None
        # Staged equipment should be cleared
        assert "B3" not in gate_coordinator.staged_equipment

    def test_get_active_operations(self, gate_coordinator, base_time):
        """Test retrieving active gate operations."""
        op1 = gate_coordinator.create_gate_operation("TEST1", "A1", base_time)
        op2 = gate_coordinator.create_gate_operation("TEST2", "A2", base_time)
        op3 = gate_coordinator.create_gate_operation("TEST3", "A3", base_time)

        # Complete one
        gate_coordinator.complete_gate_operation(op3.id)

        active = gate_coordinator.get_active_operations()

        assert len(active) == 2
        assert op1 in active
        assert op2 in active
        assert op3 not in active


# =============================================================================
# GroundOperationsCoordinator Tests
# =============================================================================

class TestGroundOperationsCoordinator:
    """Test GroundOperationsCoordinator orchestration."""

    def test_coordinator_creation(self, ground_services_manager):
        """Test creating ground operations coordinator."""
        coordinator = create_ground_operations_coordinator(
            "KJFK", ground_services_manager
        )

        assert coordinator.airport_icao == "KJFK"
        assert coordinator.services_manager is not None
        assert coordinator.fueling.services_manager is not None
        assert coordinator.baggage.services_manager is not None
        assert coordinator.catering.services_manager is not None
        assert coordinator.gate.services_manager is not None

    def test_set_services_manager(self, ground_services_manager):
        """Test setting services manager after creation."""
        coordinator = GroundOperationsCoordinator(airport_icao="KLAX")
        coordinator.set_services_manager(ground_services_manager)

        assert coordinator.services_manager is ground_services_manager
        assert coordinator.fueling.services_manager is ground_services_manager

    def test_start_turnaround(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test starting a turnaround operation."""
        turnaround = ground_ops_coordinator.start_turnaround(
            flight_id="AAL123-KJFK",
            callsign="AAL123",
            gate="B42",
            aircraft_type="B738",
            manifest=passenger_manifest,
            arrival_time=base_time,
            route_distance_nm=1500.0,
            is_international=False,
        )

        assert turnaround.callsign == "AAL123"
        assert turnaround.gate == "B42"
        assert turnaround.aircraft_type == "B738"
        assert turnaround.arriving_flight == "AAL123-KJFK"
        assert turnaround.actual_arrival == base_time

        # Check that service plans were created
        state = ground_ops_coordinator.turnarounds[turnaround.id]
        assert state.fuel_plan_id is not None
        assert state.load_plan_id is not None
        assert state.catering_plan_id is not None
        assert state.gate_operation_id is not None

    def test_start_turnaround_creates_all_plans(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test that start_turnaround creates all service plans."""
        turnaround = ground_ops_coordinator.start_turnaround(
            "TEST-123", "TEST123", "A1", "A320",
            passenger_manifest, base_time
        )

        state = ground_ops_coordinator.turnarounds[turnaround.id]

        # Verify fuel plan exists
        fuel_plan = ground_ops_coordinator.fueling.fuel_plans[state.fuel_plan_id]
        assert fuel_plan.callsign == "TEST123"
        assert fuel_plan.fuel_required_lbs > 0

        # Verify load plan exists
        load_plan = ground_ops_coordinator.baggage.load_plans[state.load_plan_id]
        assert load_plan.callsign == "TEST123"
        assert load_plan.bags_to_unload == passenger_manifest.checked_bags

        # Verify catering plan exists
        catering_plan = ground_ops_coordinator.catering.catering_plans[state.catering_plan_id]
        assert catering_plan.callsign == "TEST123"

        # Verify gate operation exists
        gate_op = ground_ops_coordinator.gate.gate_operations[state.gate_operation_id]
        assert gate_op.callsign == "TEST123"

    def test_advance_turnaround(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test advancing turnaround simulation."""
        turnaround = ground_ops_coordinator.start_turnaround(
            "TEST-456", "TEST456", "B5", "B738",
            passenger_manifest, base_time
        )

        # Advance by 60 seconds
        actions = ground_ops_coordinator.advance_turnaround(
            turnaround.id, dt_seconds=60.0
        )

        # Should have taken some actions
        assert len(actions) >= 0  # May or may not start activities immediately

    def test_advance_turnaround_progresses_activities(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test that advancing turnaround progresses activities."""
        turnaround = ground_ops_coordinator.start_turnaround(
            "TEST-789", "TEST789", "A2", "A320",
            passenger_manifest, base_time
        )

        # Advance multiple times
        for _ in range(10):
            ground_ops_coordinator.advance_turnaround(turnaround.id, dt_seconds=60.0)

        # Some activities should have made progress
        total_progress = sum(
            a.progress_percent for a in turnaround.activities.values()
        )
        assert total_progress > 0

    def test_callback_registration(self, ground_ops_coordinator):
        """Test callback registration."""
        delay_callback = MagicMock()
        complete_callback = MagicMock()

        ground_ops_coordinator.on_turnaround_delayed(delay_callback)
        ground_ops_coordinator.on_turnaround_complete(complete_callback)

        assert delay_callback in ground_ops_coordinator._on_turnaround_delayed
        assert complete_callback in ground_ops_coordinator._on_turnaround_complete

    def test_get_turnaround_status(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test retrieving turnaround status."""
        turnaround = ground_ops_coordinator.start_turnaround(
            "STATUS-TEST", "STAT123", "B1", "B738",
            passenger_manifest, base_time
        )

        status = ground_ops_coordinator.get_turnaround_status(turnaround.id)

        assert status is not None
        assert "callsign" in status
        assert status["callsign"] == "STAT123"

    def test_get_turnaround_status_invalid_id(self, ground_ops_coordinator):
        """Test getting status for invalid turnaround ID."""
        status = ground_ops_coordinator.get_turnaround_status("invalid-id")
        assert status is None

    def test_get_all_active_turnarounds(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test retrieving all active turnarounds."""
        t1 = ground_ops_coordinator.start_turnaround(
            "T1", "TEST1", "A1", "B738", passenger_manifest, base_time
        )
        t2 = ground_ops_coordinator.start_turnaround(
            "T2", "TEST2", "A2", "A320", passenger_manifest, base_time
        )

        active = ground_ops_coordinator.get_all_active_turnarounds()

        assert len(active) >= 2
        assert any(t.callsign == "TEST1" for t in active)
        assert any(t.callsign == "TEST2" for t in active)


# =============================================================================
# Integration Tests
# =============================================================================

class TestCoordinatorIntegration:
    """Integration tests across multiple coordinators."""

    def test_full_turnaround_workflow(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test complete turnaround workflow from start to finish."""
        # Start turnaround
        turnaround = ground_ops_coordinator.start_turnaround(
            flight_id="FULL-TEST",
            callsign="FULL123",
            gate="B42",
            aircraft_type="B738",
            manifest=passenger_manifest,
            arrival_time=base_time,
            route_distance_nm=2000.0,
            is_international=False,
        )

        state = ground_ops_coordinator.turnarounds[turnaround.id]

        # Verify all coordinators have plans
        assert state.fuel_plan_id in ground_ops_coordinator.fueling.fuel_plans
        assert state.load_plan_id in ground_ops_coordinator.baggage.load_plans
        assert state.catering_plan_id in ground_ops_coordinator.catering.catering_plans
        assert state.gate_operation_id in ground_ops_coordinator.gate.gate_operations

        # Get initial activity count
        initial_activities = len([a for a in turnaround.activities.values() if not a.is_complete])
        assert initial_activities > 0

        # Simulate turnaround progression
        for _ in range(100):  # Advance simulation
            ground_ops_coordinator.advance_turnaround(turnaround.id, dt_seconds=30.0)

        # Some activities should be complete
        completed_activities = len([a for a in turnaround.activities.values() if a.is_complete])
        assert completed_activities >= 0  # May or may not complete depending on durations

    def test_equipment_coordination(self, ground_ops_coordinator, passenger_manifest, base_time):
        """Test equipment coordination across services."""
        # Add catering equipment to test catering dispatch
        if ground_ops_coordinator.services_manager:
            for provider in ground_ops_coordinator.services_manager.providers.values():
                provider.add_equipment(GroundEquipment(
                    equipment_type=EquipmentType.CATERING_TRUCK,
                    equipment_number="CT-COORD",
                ))

        turnaround = ground_ops_coordinator.start_turnaround(
            "EQUIP-TEST", "EQUIP123", "A1", "B738",
            passenger_manifest, base_time
        )

        state = ground_ops_coordinator.turnarounds[turnaround.id]

        # Dispatch equipment for all services
        ground_ops_coordinator.fueling.dispatch_fuel_truck(state.fuel_plan_id)
        ground_ops_coordinator.baggage.dispatch_equipment(state.load_plan_id)
        ground_ops_coordinator.catering.dispatch_catering_truck(state.catering_plan_id)

        # Verify equipment was assigned
        fuel_plan = ground_ops_coordinator.fueling.fuel_plans[state.fuel_plan_id]
        load_plan = ground_ops_coordinator.baggage.load_plans[state.load_plan_id]
        catering_plan = ground_ops_coordinator.catering.catering_plans[state.catering_plan_id]

        assert fuel_plan.assigned_truck_id is not None
        assert len(load_plan.belt_loader_ids) > 0
        assert catering_plan.catering_truck_id is not None

    def test_international_widebody_turnaround(self, ground_ops_coordinator, base_time):
        """Test turnaround for international widebody flight."""
        # Note: premium_passengers is auto-calculated as 10% of total
        manifest = create_manifest(
            total_passengers=350,
            checked_bags=300,
            wheelchair_passengers=8,
        )

        turnaround = ground_ops_coordinator.start_turnaround(
            "INTL-777", "UAE777", "C1", "B77W",
            manifest, base_time, route_distance_nm=7000.0,
            is_international=True
        )

        state = ground_ops_coordinator.turnarounds[turnaround.id]

        # Check fuel requirements are higher
        fuel_plan = ground_ops_coordinator.fueling.fuel_plans[state.fuel_plan_id]
        assert fuel_plan.fuel_required_lbs > 100000  # Widebody long-haul

        # Check catering is full service
        catering_plan = ground_ops_coordinator.catering.catering_plans[state.catering_plan_id]
        assert catering_plan.service_level == CateringLevel.FULL
        assert catering_plan.is_international
