"""Pytest configuration and fixtures for aircraft scheduler tests."""

import pytest
from datetime import datetime, timezone, timedelta
from typing import List

from atcsim.agents.aircraft_scheduler import (
    AircraftScheduler,
    AircraftFleet,
    FlightLeg,
    Rotation,
    AircraftAvailability,
    MaintenanceType,
    SwapRequest,
    create_aircraft,
    create_flight_leg,
)

from atcsim.agents.crew_scheduling import (
    CrewScheduler,
    CrewDutyState,
    CrewBase,
    CrewStatus,
    RestFacilityClass,
    FatigueRiskLevel,
    create_crew_member,
    create_crew_base,
    MIN_REST_PERIOD_MINUTES,
    MAX_FLIGHT_TIME_UNAUGMENTED,
)


@pytest.fixture
def base_time() -> datetime:
    """Base time for all test scenarios."""
    return datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def scheduler() -> AircraftScheduler:
    """Create a fresh aircraft scheduler instance."""
    return AircraftScheduler()


@pytest.fixture
def aircraft_fleet_a320() -> AircraftFleet:
    """Create an A320 aircraft."""
    return AircraftFleet(
        tail_number="N12345",
        aircraft_type="A320",
        airline_code="AAL",
        availability=AircraftAvailability.AVAILABLE,
        current_location="KJFK",
        passenger_capacity=150,
        cargo_capacity_kg=2000.0,
    )


@pytest.fixture
def aircraft_fleet_b738() -> AircraftFleet:
    """Create a B737-800 aircraft."""
    return AircraftFleet(
        tail_number="N67890",
        aircraft_type="B738",
        airline_code="AAL",
        availability=AircraftAvailability.AVAILABLE,
        current_location="KLAX",
        passenger_capacity=175,
        cargo_capacity_kg=2500.0,
    )


@pytest.fixture
def aircraft_fleet_maintenance() -> AircraftFleet:
    """Create an aircraft in maintenance."""
    return AircraftFleet(
        tail_number="N99999",
        aircraft_type="A320",
        airline_code="AAL",
        availability=AircraftAvailability.MAINTENANCE,
        current_location="KJFK",
        passenger_capacity=150,
    )


@pytest.fixture
def aircraft_fleet_flying() -> AircraftFleet:
    """Create a flying aircraft."""
    return AircraftFleet(
        tail_number="N11111",
        aircraft_type="B738",
        airline_code="AAL",
        availability=AircraftAvailability.FLYING,
        current_location="KJFK",
        passenger_capacity=175,
        current_flight_id="FLT001",
    )


@pytest.fixture
def sample_flight_jfk_lax(base_time: datetime) -> FlightLeg:
    """Create a sample JFK to LAX flight."""
    return FlightLeg(
        flight_id="AA100-1",
        flight_number="AA100",
        origin="KJFK",
        destination="KLAX",
        scheduled_departure=base_time + timedelta(hours=2),
        scheduled_arrival=base_time + timedelta(hours=8),
        status="SCHEDULED",
        passenger_count=120,
        cargo_weight_kg=1500.0,
    )


@pytest.fixture
def sample_flight_lax_ord(base_time: datetime) -> FlightLeg:
    """Create a sample LAX to ORD flight."""
    return FlightLeg(
        flight_id="AA200-1",
        flight_number="AA200",
        origin="KLAX",
        destination="KORD",
        scheduled_departure=base_time + timedelta(hours=10),
        scheduled_arrival=base_time + timedelta(hours=14),
        status="SCHEDULED",
        passenger_count=140,
        cargo_weight_kg=1800.0,
    )


@pytest.fixture
def sample_flight_ord_jfk(base_time: datetime) -> FlightLeg:
    """Create a sample ORD to JFK flight."""
    return FlightLeg(
        flight_id="AA300-1",
        flight_number="AA300",
        origin="KORD",
        destination="KJFK",
        scheduled_departure=base_time + timedelta(hours=16),
        scheduled_arrival=base_time + timedelta(hours=19),
        status="SCHEDULED",
        passenger_count=130,
        cargo_weight_kg=1600.0,
    )


@pytest.fixture
def sample_rotation(
    sample_flight_jfk_lax: FlightLeg,
    sample_flight_lax_ord: FlightLeg,
    sample_flight_ord_jfk: FlightLeg,
) -> Rotation:
    """Create a sample 3-leg rotation."""
    rotation = Rotation(
        legs=[sample_flight_jfk_lax, sample_flight_lax_ord, sample_flight_ord_jfk],
        start_base="KJFK",
        end_base="KJFK",
    )
    return rotation


@pytest.fixture
def multiple_aircraft(base_time: datetime) -> List[AircraftFleet]:
    """Create multiple aircraft for batch testing."""
    return [
        AircraftFleet(
            tail_number=f"N{1000 + i}",
            aircraft_type="A320" if i % 2 == 0 else "B738",
            airline_code="AAL",
            availability=AircraftAvailability.AVAILABLE,
            current_location="KJFK",
            passenger_capacity=150 + (i * 5),
        )
        for i in range(5)
    ]


@pytest.fixture
def multiple_flights(base_time: datetime) -> List[FlightLeg]:
    """Create multiple flights for batch testing."""
    flights = []
    airports = ["KJFK", "KLAX", "KORD", "KATL", "KDFW"]

    for i in range(10):
        origin = airports[i % len(airports)]
        destination = airports[(i + 1) % len(airports)]

        flights.append(
            FlightLeg(
                flight_id=f"AA{100 + i}-TEST",
                flight_number=f"AA{100 + i}",
                origin=origin,
                destination=destination,
                scheduled_departure=base_time + timedelta(hours=i * 2),
                scheduled_arrival=base_time + timedelta(hours=i * 2 + 4),
                status="SCHEDULED",
                passenger_count=100 + i * 5,
                cargo_weight_kg=1000.0 + i * 100,
            )
        )

    return flights


@pytest.fixture
def overlapping_flight(base_time: datetime) -> FlightLeg:
    """Create a flight that overlaps with sample_flight_jfk_lax."""
    return FlightLeg(
        flight_id="AA150-1",
        flight_number="AA150",
        origin="KJFK",
        destination="KSFO",
        scheduled_departure=base_time + timedelta(hours=4),  # Overlaps with JFK-LAX
        scheduled_arrival=base_time + timedelta(hours=10),
        status="SCHEDULED",
    )


@pytest.fixture
def swap_request(aircraft_fleet_a320: AircraftFleet, aircraft_fleet_b738: AircraftFleet) -> SwapRequest:
    """Create a sample swap request."""
    return SwapRequest(
        original_tail=aircraft_fleet_a320.tail_number,
        replacement_tail=aircraft_fleet_b738.tail_number,
        affected_flights=["AA100-1", "AA200-1"],
        reason="Original aircraft has mechanical issue",
    )


@pytest.fixture
def populated_scheduler(
    scheduler: AircraftScheduler,
    aircraft_fleet_a320: AircraftFleet,
    aircraft_fleet_b738: AircraftFleet,
    sample_flight_jfk_lax: FlightLeg,
    sample_flight_lax_ord: FlightLeg,
) -> AircraftScheduler:
    """Create a scheduler with some aircraft and flights already registered."""
    scheduler.register_aircraft(aircraft_fleet_a320)
    scheduler.register_aircraft(aircraft_fleet_b738)
    scheduler.add_flight(sample_flight_jfk_lax)
    scheduler.add_flight(sample_flight_lax_ord)
    return scheduler


# =============================================================================
# Crew Scheduling Fixtures
# =============================================================================

@pytest.fixture
def jfk_base() -> CrewBase:
    """JFK crew base (Eastern Time, UTC-4 in summer)."""
    return create_crew_base("JFK", "John F. Kennedy International", -4.0)


@pytest.fixture
def lax_base() -> CrewBase:
    """LAX crew base (Pacific Time, UTC-7 in summer)."""
    return create_crew_base("LAX", "Los Angeles International", -7.0)


@pytest.fixture
def dxb_base() -> CrewBase:
    """DXB crew base (Gulf Standard Time, UTC+4)."""
    return create_crew_base("DXB", "Dubai International", 4.0)


@pytest.fixture
def crew_scheduler(jfk_base: CrewBase, lax_base: CrewBase, base_time: datetime) -> CrewScheduler:
    """Create a crew scheduler with registered bases."""
    scheduler = CrewScheduler()
    scheduler.register_base(jfk_base)
    scheduler.register_base(lax_base)
    scheduler.update_time(base_time)
    return scheduler


@pytest.fixture
def rested_crew(jfk_base: CrewBase) -> CrewDutyState:
    """Create a well-rested crew member ready for duty."""
    crew = create_crew_member(
        name="John Smith",
        position="CAPTAIN",
        base=jfk_base,
        crew_id="crew-001"
    )
    crew.rest_duration_minutes = MIN_REST_PERIOD_MINUTES + 120  # 12 hours rest
    crew.status = CrewStatus.RESTING
    crew.flight_time_7_day = 0
    crew.flight_time_28_day = 0
    crew.flight_time_365_day = 0
    return crew


@pytest.fixture
def on_duty_crew(jfk_base: CrewBase, base_time: datetime) -> CrewDutyState:
    """Create a crew member on duty with FDP time remaining."""
    crew = create_crew_member(
        name="Jane Doe",
        position="FIRST_OFFICER",
        base=jfk_base,
        crew_id="crew-002"
    )
    crew.status = CrewStatus.ON_DUTY
    crew.duty_start_time = base_time - timedelta(hours=2)
    crew.fdp_remaining_minutes = 600  # 10 hours remaining
    crew.flight_time_remaining_minutes = MAX_FLIGHT_TIME_UNAUGMENTED
    crew.flight_time_today_minutes = 0
    crew.segments_today = 0
    crew.flight_time_7_day = 1200  # 20 hours in last 7 days
    crew.flight_time_28_day = 3600  # 60 hours in last 28 days
    crew.flight_time_365_day = 20000  # 333 hours in last year
    return crew


@pytest.fixture
def fatigued_crew(jfk_base: CrewBase, base_time: datetime) -> CrewDutyState:
    """Create a crew member approaching FDP limits."""
    crew = create_crew_member(
        name="Bob Wilson",
        position="PILOT",
        base=jfk_base,
        crew_id="crew-003"
    )
    crew.status = CrewStatus.ON_DUTY
    crew.duty_start_time = base_time - timedelta(hours=10)
    crew.fdp_remaining_minutes = 90  # 1.5 hours remaining
    crew.flight_time_remaining_minutes = 120  # 2 hours remaining
    crew.flight_time_today_minutes = 420  # 7 hours flown today
    crew.segments_today = 3
    crew.fatigue_risk_level = FatigueRiskLevel.HIGH
    return crew


@pytest.fixture
def crew_near_7day_limit(jfk_base: CrewBase) -> CrewDutyState:
    """Create a crew member near the 7-day flight time limit."""
    crew = create_crew_member(
        name="Sarah Chen",
        position="CAPTAIN",
        base=jfk_base,
        crew_id="crew-004"
    )
    crew.status = CrewStatus.RESTING
    crew.rest_duration_minutes = MIN_REST_PERIOD_MINUTES + 60
    crew.flight_time_7_day = 4080  # 68 hours (2 hours from limit)
    crew.flight_time_28_day = 5000
    crew.flight_time_365_day = 30000
    return crew


@pytest.fixture
def crew_near_28day_limit(jfk_base: CrewBase) -> CrewDutyState:
    """Create a crew member near the 28-day flight time limit."""
    crew = create_crew_member(
        name="Mike Rodriguez",
        position="FIRST_OFFICER",
        base=jfk_base,
        crew_id="crew-005"
    )
    crew.status = CrewStatus.RESTING
    crew.rest_duration_minutes = MIN_REST_PERIOD_MINUTES + 60
    crew.flight_time_7_day = 2400  # 40 hours
    crew.flight_time_28_day = 5880  # 98 hours (2 hours from limit)
    crew.flight_time_365_day = 40000
    return crew


@pytest.fixture
def augmented_crew(lax_base: CrewBase, base_time: datetime) -> CrewDutyState:
    """Create a crew member configured for augmented operations."""
    crew = create_crew_member(
        name="Alice Johnson",
        position="CAPTAIN",
        base=lax_base,
        crew_id="crew-006"
    )
    crew.status = CrewStatus.ON_DUTY
    crew.duty_start_time = base_time - timedelta(hours=1)
    crew.is_augmented = True
    crew.rest_facility_class = RestFacilityClass.CLASS_1
    crew.fdp_remaining_minutes = 900  # 15 hours (13 base + 3 extension - 1 elapsed)
    crew.flight_time_remaining_minutes = 780  # 13 hours for Class 1
    return crew


@pytest.fixture
def crew_flights() -> List[dict]:
    """Sample flight data for crew testing."""
    return [
        {
            "flight_id": "AA100",
            "duration_minutes": 180,  # 3 hours
            "origin": "JFK",
            "destination": "ORD",
        },
        {
            "flight_id": "AA200",
            "duration_minutes": 90,  # 1.5 hours
            "origin": "ORD",
            "destination": "DCA",
        },
        {
            "flight_id": "AA300",
            "duration_minutes": 120,  # 2 hours
            "origin": "DCA",
            "destination": "MIA",
        },
        {
            "flight_id": "AA400",
            "duration_minutes": 150,  # 2.5 hours
            "origin": "MIA",
            "destination": "JFK",
        },
    ]


@pytest.fixture
def long_haul_flight() -> dict:
    """Long-haul flight requiring augmented crew."""
    return {
        "flight_id": "AA8800",
        "duration_minutes": 720,  # 12 hours
        "origin": "LAX",
        "destination": "SYD",
    }


@pytest.fixture
def ultra_long_haul_flight() -> dict:
    """Ultra-long-haul flight (Class 1 rest required)."""
    return {
        "flight_id": "SQ21",
        "duration_minutes": 1080,  # 18 hours
        "origin": "SIN",
        "destination": "EWR",
    }
