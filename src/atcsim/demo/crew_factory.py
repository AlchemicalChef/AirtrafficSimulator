"""
Crew factory functions for demo scenarios.

Creates crew members for various airports.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from atcsim.entities.aircraft import Aircraft, FlightPhase

if TYPE_CHECKING:
    from atcsim.agents.crew_scheduling import CrewScheduler


def create_crew_for_area(
    crew_scheduler: "CrewScheduler",
    area: str = "N90",
    crew_per_aircraft: int = 2,
    extra_reserve_ratio: float = 0.2,
) -> int:
    """
    Create crew members for all airports in the specified area.

    Args:
        crew_scheduler: The crew scheduler to register crews with
        area: Area to create crews for ("N90", "PHL", "MIDWEST", "NORTHEAST", "ALL")
        crew_per_aircraft: Crew members per aircraft (typically 2 for commercial)
        extra_reserve_ratio: Extra reserve crew as a ratio (0.2 = 20% more)

    Returns:
        Number of crew members created
    """
    from atcsim.agents.crew_scheduling import (
        CrewStatus, create_crew_member, create_crew_base,
    )

    # Define crew configurations by airport
    # Format: (airport, crew_pairs, base_name, timezone_offset, part_117_fdp, flight_time)
    AIRPORT_CREW_CONFIG = {
        # N90 Area
        "JFK": (12, "New York JFK", -5.0, 600, 480, CrewStatus.ON_DUTY),
        "EWR": (10, "Newark Liberty", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "LGA": (10, "LaGuardia", -5.0, 480, 360, CrewStatus.ON_DUTY),
        "TEB": (4, "Teterboro", -5.0, 720, 600, CrewStatus.ON_DUTY),
        "HPN": (4, "Westchester", -5.0, 660, 540, CrewStatus.ON_DUTY),
        "FRG": (4, "Republic", -5.0, 600, 480, CrewStatus.RESTING),
        "CDW": (2, "Caldwell", -5.0, 600, 480, CrewStatus.ON_DUTY),
        # PHL Area
        "PHL": (12, "Philadelphia Intl", -5.0, 600, 480, CrewStatus.ON_DUTY),
        "TTN": (4, "Trenton-Mercer", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "PNE": (2, "Northeast Philadelphia", -5.0, 600, 480, CrewStatus.RESTING),
        "ILG": (2, "Wilmington", -5.0, 540, 420, CrewStatus.RESTING),
        # MIDWEST Area
        "DTW": (14, "Detroit Metro", -5.0, 600, 480, CrewStatus.ON_DUTY),
        "CLE": (8, "Cleveland Hopkins", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "PIT": (8, "Pittsburgh Intl", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "IND": (6, "Indianapolis Intl", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "CMH": (6, "Columbus Intl", -5.0, 540, 420, CrewStatus.ON_DUTY),
        "BUF": (6, "Buffalo Niagara", -5.0, 480, 360, CrewStatus.ON_DUTY),
        "DAY": (4, "Dayton Intl", -5.0, 480, 360, CrewStatus.RESTING),
        "CVG": (6, "Cincinnati/Northern KY", -5.0, 540, 420, CrewStatus.ON_DUTY),
    }

    # Airports by area
    AIRPORTS_BY_AREA = {
        "N90": ["JFK", "EWR", "LGA", "TEB", "HPN", "FRG", "CDW"],
        "PHL": ["PHL", "TTN", "PNE", "ILG"],
        "MIDWEST": ["DTW", "CLE", "PIT", "IND", "CMH", "BUF", "DAY", "CVG"],
        "NORTHEAST": ["JFK", "EWR", "LGA", "TEB", "HPN", "FRG", "CDW", "PHL", "TTN", "PNE", "ILG"],
        "ALL": list(AIRPORT_CREW_CONFIG.keys()),
    }

    airports_to_process = AIRPORTS_BY_AREA.get(area, AIRPORTS_BY_AREA["N90"])
    total_crew = 0

    for airport in airports_to_process:
        if airport not in AIRPORT_CREW_CONFIG:
            continue

        crew_pairs, base_name, tz_offset, fdp, flight_time, default_status = AIRPORT_CREW_CONFIG[airport]

        # Create base
        base = create_crew_base(airport, base_name, tz_offset)
        crew_scheduler.register_base(base)

        # Add extra reserve
        total_pairs = int(crew_pairs * (1 + extra_reserve_ratio))

        # Create crew members
        for i in range(total_pairs * crew_per_aircraft):
            # Vary FDP slightly for realism
            fdp_variation = fdp + (i % 5) * 30 - 60  # ±60 minutes variation
            flight_time_variation = flight_time + (i % 3) * 20 - 30

            # Determine status (first 2/3 on duty, rest reserve/resting)
            if i < (total_pairs * crew_per_aircraft * 2 // 3):
                status = default_status
            else:
                status = CrewStatus.RESTING

            crew = create_crew_member(
                name=f"{airport}_Crew_{i:02d}",
                position="CAPTAIN" if i % 2 == 0 else "FIRST_OFFICER",
                base=base,
                crew_id=f"{airport.lower()}_crew_{i:02d}",
            )
            crew.status = status
            crew.fdp_remaining_minutes = max(300, fdp_variation)
            crew.flight_time_remaining_minutes = max(240, flight_time_variation)

            crew_scheduler.register_crew(crew)
            total_crew += 1

    return total_crew


def assign_crew_to_aircraft(
    crew_scheduler: "CrewScheduler",
    aircraft_list: list[Aircraft],
) -> int:
    """
    Assign crews to aircraft based on their current flight phase.

    This function should be called AFTER creating both aircraft and crews,
    during simulation initialization. It ensures that:
    - All non-parked aircraft have crew assigned at startup
    - Crew status matches aircraft phase (FLYING for airborne, ON_DUTY for ground)

    For each aircraft, assigns 2 crew members (Captain + First Officer).
    Sets crew status appropriately:
    - Ground phases: ON_DUTY with assigned_flight
    - Airborne phases: FLYING with assigned_flight
    - PARKED: No assignment (turnaround complete)

    Args:
        crew_scheduler: The crew scheduler with registered crews
        aircraft_list: List of aircraft to assign crews to

    Returns:
        Number of crew members assigned to flights
    """
    from atcsim.agents.crew_scheduling import CrewStatus

    GROUND_PHASES = (
        FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
        FlightPhase.HOLDING_SHORT,
    )
    AIRBORNE_PHASES = (
        FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB,
        FlightPhase.CRUISE, FlightPhase.DESCENT, FlightPhase.APPROACH,
        FlightPhase.FINAL_APPROACH, FlightPhase.HOLDING,
    )
    ARRIVAL_GROUND_PHASES = (
        FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN,
    )

    assigned_count = 0

    # Get available crew (ON_DUTY with no assignment)
    available_crew = [
        c for c in crew_scheduler.get_all_crew()
        if c.status == CrewStatus.ON_DUTY and c.assigned_flight is None
    ]

    for aircraft in aircraft_list:
        # Skip parked aircraft - no crew needed
        if aircraft.phase == FlightPhase.PARKED:
            continue

        # Need 2 crew members per aircraft
        if len(available_crew) < 2:
            break  # Not enough crew available

        crew_pair = available_crew[:2]
        available_crew = available_crew[2:]

        for crew in crew_pair:
            # Assign crew to flight
            crew_scheduler.assign_to_flight(crew.crew_id, aircraft.callsign, 180)

            # Set crew to FLYING if aircraft is airborne or on arrival ground roll
            if aircraft.phase in AIRBORNE_PHASES or aircraft.phase in ARRIVAL_GROUND_PHASES:
                crew_scheduler.begin_flight(crew.crew_id)

            assigned_count += 1

    return assigned_count
