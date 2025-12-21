#!/usr/bin/env python3
"""
Demonstration of Rule Violation Detection and Response.

Run with: PYTHONPATH=src ./venv/bin/python3 scripts/demo_violations.py

This script creates scenarios where aircraft violate FAA regulations
and shows how the ATC simulator platform detects and responds to them.

Violations demonstrated:
1. Separation violations (7110.65 5-5-4)
2. Wake turbulence violations (7110.65 7-4-4)
3. LUAW timeout violations (7110.65 3-9-4)
4. Fuel emergency declarations (14 CFR 91.167)
5. Speed limit violations (14 CFR 91.117)
6. Holdover time expiration (AC 120-60B)
"""

import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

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
    SeparationStandards,
    WAKE_SEPARATION_MATRIX,
    WAKE_DEPARTURE_INTERVALS,
    ConflictSeverity,
)
from atcsim.atc.sequencing import LUAWStatus, LUAWTracker
from atcsim.atc.emergency import (
    EmergencyHandler,
    create_emergency_handler,
)
from atcsim.entities.emergency import (
    Emergency,
    EmergencyType,
    EmergencySeverity,
    EmergencyInfo,
    create_emergency,
)
from atcsim.ground.deicing import (
    DeicingManager,
    DeicingOperation,
    DeicePad,
    FluidType,
    PrecipitationType,
    get_holdover_time,
)
from atcsim.core.fuel_thresholds import (
    TacticalFuelMonitor,
    FuelThresholdStatus,
    create_tactical_fuel_monitor,
)


def print_header(title: str) -> None:
    """Print a formatted header."""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def print_result(label: str, value: str, is_violation: bool = False) -> None:
    """Print a formatted result."""
    status = "[VIOLATION]" if is_violation else "[OK]"
    color = "\033[91m" if is_violation else "\033[92m"
    reset = "\033[0m"
    print(f"  {color}{status}{reset} {label}: {value}")


# =============================================================================
# SCENARIO 1: SEPARATION VIOLATIONS (7110.65 5-5-4)
# =============================================================================

def demo_separation_violations():
    """Demonstrate separation violation detection."""
    print_header("SCENARIO 1: SEPARATION VIOLATIONS (FAA 7110.65 5-5-4)")

    print("\n  Creating separation manager (Terminal area - 3nm required)...")
    sep_manager = SeparationManager(is_terminal=True)

    # Create two aircraft too close together
    print("\n  Creating aircraft pair with INSUFFICIENT separation:")

    aircraft1 = Aircraft(
        callsign="AAL123",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=5000),
            velocity=Velocity3D(ground_speed=250, vertical_speed=0, track=90),
            heading=90.0,
        ),
        phase=FlightPhase.CRUISE,
    )

    # Second aircraft only 1.5nm away (violation of 3nm terminal requirement)
    aircraft2 = Aircraft(
        callsign="UAL456",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7539, altitude_msl=5000),  # ~1.5nm east
            velocity=Velocity3D(ground_speed=250, vertical_speed=0, track=90),
            heading=90.0,
        ),
        phase=FlightPhase.CRUISE,
    )

    sep_manager.add_aircraft(aircraft1)
    sep_manager.add_aircraft(aircraft2)

    # Check separation
    state = sep_manager.check_separation(aircraft1, aircraft2)

    print(f"\n  Aircraft 1: {aircraft1.callsign} at FL050")
    print(f"  Aircraft 2: {aircraft2.callsign} at FL050")
    print(f"\n  Actual lateral separation: {state.lateral_nm:.2f} nm")
    print(f"  Required lateral separation: {state.required_lateral_nm:.1f} nm")
    print(f"  Actual vertical separation: {state.vertical_ft:.0f} ft")
    print(f"  Required vertical separation: {state.required_vertical_ft:.0f} ft")

    is_violation = not state.is_separated
    print_result(
        "Separation Status",
        f"{state.severity.name} - {'LOSS OF SEPARATION' if is_violation else 'Adequate'}",
        is_violation
    )

    if is_violation:
        print(f"\n  PLATFORM RESPONSE:")
        print(f"    - Conflict severity: {state.severity.name}")
        print(f"    - Closing rate: {state.closing_rate_kts:.1f} kts")
        if state.time_to_conflict_sec:
            print(f"    - Time to conflict: {state.time_to_conflict_sec:.0f} seconds")
        print(f"    - Action required: IMMEDIATE VECTOR TO RESOLVE")


# =============================================================================
# SCENARIO 2: WAKE TURBULENCE VIOLATIONS (7110.65 7-4-4)
# =============================================================================

def demo_wake_turbulence_violations():
    """Demonstrate wake turbulence violation detection."""
    print_header("SCENARIO 2: WAKE TURBULENCE VIOLATIONS (FAA 7110.65 7-4-4)")

    sep_manager = SeparationManager(is_terminal=True)

    # Heavy aircraft leading
    heavy = Aircraft(
        callsign="UAE1",
        aircraft_type="A388",
        category=AircraftCategory.SUPER,
        state=AircraftState(
            position=Position3D(latitude=40.6398, longitude=-73.7789, altitude_msl=3000),
            velocity=Velocity3D(ground_speed=160, vertical_speed=0, track=40),
            heading=40.0,
        ),
        phase=FlightPhase.APPROACH,
    )

    # Small aircraft following too close (should be 8nm behind Super)
    small = Aircraft(
        callsign="N12345",
        aircraft_type="C172",
        category=AircraftCategory.SMALL,
        state=AircraftState(
            position=Position3D(latitude=40.5998, longitude=-73.7289, altitude_msl=3000),  # ~4nm behind
            velocity=Velocity3D(ground_speed=120, vertical_speed=0, track=40),
            heading=40.0,
        ),
        phase=FlightPhase.APPROACH,
    )

    sep_manager.add_aircraft(heavy)
    sep_manager.add_aircraft(small)

    print(f"\n  Leader: {heavy.callsign} (SUPER - A380)")
    print(f"  Follower: {small.callsign} (SMALL - C172)")

    # Get wake turbulence requirement
    wake_req = WAKE_SEPARATION_MATRIX.get(
        (AircraftCategory.SUPER, AircraftCategory.SMALL), 0.0
    )
    print(f"\n  Required wake separation (Super→Small): {wake_req:.0f} nm")

    state = sep_manager.check_separation(heavy, small)
    print(f"  Actual separation: {state.lateral_nm:.2f} nm")

    is_violation = state.lateral_nm < wake_req
    print_result(
        "Wake Turbulence Separation",
        f"{'INSUFFICIENT' if is_violation else 'Adequate'} - {state.lateral_nm:.2f}nm vs {wake_req:.0f}nm required",
        is_violation
    )

    if is_violation:
        print(f"\n  PLATFORM RESPONSE:")
        print(f"    - CAUTION WAKE TURBULENCE, SUPER A380 PRECEDING")
        print(f"    - Increase separation to {wake_req:.0f}nm minimum")
        print(f"    - Consider altitude adjustment to avoid wake")

    # Also show departure intervals
    print(f"\n  Departure Wake Intervals (Super leading):")
    for follower in [AircraftCategory.HEAVY, AircraftCategory.LARGE, AircraftCategory.SMALL]:
        interval = WAKE_DEPARTURE_INTERVALS.get((AircraftCategory.SUPER, follower), 0)
        print(f"    Super → {follower.name}: {interval}s ({interval/60:.1f} min)")


# =============================================================================
# SCENARIO 3: LUAW TIMEOUT VIOLATIONS (7110.65 3-9-4)
# =============================================================================

def demo_luaw_violations():
    """Demonstrate LUAW timeout violation detection."""
    print_header("SCENARIO 3: LUAW TIMEOUT VIOLATIONS (FAA 7110.65 3-9-4)")

    print("\n  Per 7110.65 3-9-4: Aircraft lined up and waiting cannot exceed 90 seconds")

    tracker = LUAWTracker(airport="KJFK")

    # Simulate LUAW issued 95 seconds ago (VIOLATION)
    expired_time = datetime.now(timezone.utc) - timedelta(seconds=95)

    luaw_status = LUAWStatus(
        callsign="DAL789",
        runway="4L",
        luaw_time=expired_time,
        traffic_callsign="AAL123",
        traffic_position="short final",
    )

    print(f"\n  Aircraft: {luaw_status.callsign}")
    print(f"  Runway: {luaw_status.runway}")
    print(f"  Traffic: {luaw_status.traffic_callsign} on {luaw_status.traffic_position}")
    print(f"  LUAW issued: {luaw_status.wait_time_seconds:.0f} seconds ago")
    print(f"  Maximum allowed: {luaw_status.MAX_LUAW_SECONDS:.0f} seconds")

    is_expired = luaw_status.is_expired
    status = luaw_status.get_status()

    print_result(
        "LUAW Status",
        f"{status} - Wait time {luaw_status.wait_time_seconds:.0f}s",
        is_expired
    )

    if is_expired:
        print(f"\n  PLATFORM RESPONSE:")
        print(f"    - LUAW TIME LIMIT EXCEEDED")
        print(f"    - Must either:")
        print(f"      1. Clear for takeoff: '{luaw_status.callsign} RUNWAY {luaw_status.runway} CLEARED FOR TAKEOFF'")
        print(f"      2. Cancel takeoff: '{luaw_status.callsign} CANCEL TAKEOFF CLEARANCE, HOLD POSITION'")
        print(f"    - Log incident for review")

    # Show warning thresholds
    print(f"\n  LUAW Alert Thresholds:")
    print(f"    - Normal: 0-{luaw_status.WARNING_THRESHOLD_SEC:.0f}s")
    print(f"    - Warning: {luaw_status.WARNING_THRESHOLD_SEC:.0f}-{luaw_status.CRITICAL_THRESHOLD_SEC:.0f}s")
    print(f"    - Critical: {luaw_status.CRITICAL_THRESHOLD_SEC:.0f}-{luaw_status.MAX_LUAW_SECONDS:.0f}s")
    print(f"    - EXPIRED: >{luaw_status.MAX_LUAW_SECONDS:.0f}s")


# =============================================================================
# SCENARIO 4: FUEL EMERGENCY (14 CFR 91.167)
# =============================================================================

def demo_fuel_emergency():
    """Demonstrate fuel emergency detection and response."""
    print_header("SCENARIO 4: FUEL EMERGENCY (14 CFR 91.167)")

    print("\n  Creating tactical fuel monitor...")

    monitor = create_tactical_fuel_monitor(
        aircraft_type="B738",
        destination="KJFK",
        alternate="KEWR",
        distance_to_dest_nm=150,
        distance_to_alternate_nm=30,
        cruise_fuel_flow_lbs_hr=5100,
        reserve_fuel_lbs=3825,  # 45 min at cruise
        initial_fuel_lbs=4000,  # CRITICALLY LOW - below Bingo!
    )

    print(f"\n  Aircraft: B738 en route to KJFK")
    print(f"  Alternate: KEWR (30nm from destination)")
    print(f"  Current fuel: {monitor.current_fuel_lbs:.0f} lbs")
    print(f"  Burn rate: 5100 lbs/hr")

    print(f"\n  Tactical Thresholds:")
    print(f"    - Bingo (must divert): {monitor.thresholds.bingo_fuel_lbs:.0f} lbs")
    print(f"    - Joker (consider divert): {monitor.thresholds.joker_fuel_lbs:.0f} lbs")
    print(f"    - Divert decision: {monitor.thresholds.divert_decision_fuel_lbs:.0f} lbs")

    status = monitor.check_fuel_status()
    margins = monitor.get_fuel_margin()

    is_emergency = status in [FuelThresholdStatus.BINGO, FuelThresholdStatus.EMERGENCY]

    print_result(
        "Fuel Status",
        f"{status.name}",
        is_emergency
    )

    print(f"\n  Fuel Margins:")
    print(f"    - Above Bingo: {margins['above_bingo']:.0f} lbs")
    print(f"    - Above Joker: {margins['above_joker']:.0f} lbs")

    should_divert, reason = monitor.should_divert()

    if should_divert or status != FuelThresholdStatus.NORMAL:
        print(f"\n  PLATFORM RESPONSE:")
        print(f"    - {monitor.get_status_message()}")
        if status == FuelThresholdStatus.EMERGENCY:
            print(f"    - DECLARE MAYDAY FUEL")
            print(f"    - Squawk 7700")
            print(f"    - Request immediate priority handling")
        elif status == FuelThresholdStatus.BINGO:
            print(f"    - Execute immediate divert to {monitor.alternate}")
            print(f"    - Advise ATC: 'MINIMUM FUEL'")
        elif status == FuelThresholdStatus.JOKER:
            print(f"    - Evaluate divert options")
            print(f"    - Monitor fuel closely")


# =============================================================================
# SCENARIO 5: EMERGENCY DECLARATION (7110.65 10-1-1)
# =============================================================================

def demo_emergency_declaration():
    """Demonstrate emergency declaration handling."""
    print_header("SCENARIO 5: EMERGENCY DECLARATION (FAA 7110.65 10-1-1)")

    handler = create_emergency_handler(facility_id="KJFK", position_id="JFK_APP")

    print("\n  Aircraft declaring MAYDAY - Engine Fire")

    # Create emergency using factory function
    emergency = create_emergency(
        callsign="SWA456",
        emergency_type=EmergencyType.ENGINE_FIRE,
        severity=EmergencySeverity.DISTRESS,  # MAYDAY
        description="Engine 2 fire indication, shutting down",
        souls_on_board=143,
        fuel_minutes=45,
    )
    # Update fuel info
    emergency.emergency_info.fuel_remaining_lbs = 18000

    # Aircraft for position info
    aircraft = Aircraft(
        callsign="SWA456",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(latitude=40.75, longitude=-73.95, altitude_msl=8000),
            velocity=Velocity3D(ground_speed=280, vertical_speed=-1500, track=220),
            heading=220.0,
        ),
        phase=FlightPhase.APPROACH,
    )

    response = handler.declare_emergency(emergency, aircraft)

    print(f"\n  Emergency Details:")
    print(f"    - Callsign: {emergency.callsign}")
    print(f"    - Type: {emergency.emergency_type.name}")
    print(f"    - Severity: MAYDAY (Distress)")
    print(f"    - Nature: {emergency.nature_of_emergency}")
    print(f"    - Souls on board: {emergency.emergency_info.souls_on_board}")
    print(f"    - Fuel remaining: {emergency.emergency_info.fuel_remaining_lbs:.0f} lbs")

    print(f"\n  PLATFORM RESPONSE (per 7110.65 10-1-1):")
    print(f"    - Squawk assigned: {response.squawk_assigned}")
    print(f"    - Priority sequence: #{response.priority_sequence}")
    print(f"    - Actions taken:")
    for action in response.actions_taken:
        print(f"      • {action.name}")

    print(f"\n  ATC Phraseology:")
    print(f"    '{response.response_text}'")

    if response.arff_notification:
        print(f"\n  ARFF Alert Generated:")
        print(f"    {response.arff_notification.to_alert_message()}")


# =============================================================================
# SCENARIO 6: HOLDOVER TIME EXPIRATION (AC 120-60B)
# =============================================================================

def demo_holdover_expiration():
    """Demonstrate holdover time expiration detection."""
    print_header("SCENARIO 6: HOLDOVER TIME EXPIRATION (AC 120-60B)")

    manager = DeicingManager()

    # Add a deice pad
    pad = DeicePad(id="PAD1", name="Deice Pad 1", capacity=2)
    manager.add_pad(pad)

    print("\n  Weather Conditions:")
    print("    - Temperature: -5°C")
    print("    - Precipitation: Moderate Snow")

    # Get holdover time for these conditions
    holdover = get_holdover_time(
        FluidType.TYPE_IV,
        oat_celsius=-5.0,
        precipitation=PrecipitationType.SNOW_MODERATE
    )

    print(f"\n  Type IV Fluid Holdover Time:")
    print(f"    - Minimum: {holdover.min_minutes} minutes")
    print(f"    - Maximum: {holdover.max_minutes} minutes")

    # Create a deicing operation that completed 45 minutes ago
    current_time = datetime.now(timezone.utc)
    completed_time = current_time - timedelta(minutes=45)

    operation = DeicingOperation(
        callsign="DAL123",
        aircraft_type="B738",
        oat_celsius=-5.0,
        precipitation=PrecipitationType.SNOW_MODERATE,
        completed_at=completed_time,
        fluids_used=[FluidType.TYPE_I, FluidType.TYPE_IV],
    )
    operation.holdover_expires_at = operation.calculate_holdover_expiry()

    print(f"\n  Deicing Operation:")
    print(f"    - Aircraft: {operation.callsign}")
    print(f"    - Completed: {45} minutes ago")
    print(f"    - Fluids: Type I (deice) + Type IV (anti-ice)")

    is_valid = operation.is_holdover_valid(current_time)
    remaining = operation.time_until_expiry(current_time)

    print_result(
        "Holdover Status",
        f"{'VALID' if is_valid else 'EXPIRED'}",
        not is_valid
    )

    if remaining:
        print(f"    Time remaining: {remaining.total_seconds()/60:.1f} minutes")

    needs_retreat = operation.needs_retreatment(current_time)

    if needs_retreat or not is_valid:
        print(f"\n  PLATFORM RESPONSE:")
        print(f"    - HOLDOVER TIME EXCEEDED")
        print(f"    - Aircraft requires retreatment before takeoff")
        print(f"    - Return to deice pad for reapplication")
        print(f"    - Notify crew: 'DEICING PROTECTION EXPIRED, RETURN FOR RETREATMENT'")


# =============================================================================
# SCENARIO 7: RVSM EQUIPMENT VIOLATION
# =============================================================================

def demo_rvsm_violation():
    """Demonstrate RVSM equipment violation detection."""
    print_header("SCENARIO 7: RVSM AIRSPACE VIOLATION (7110.65 5-5-4c)")

    sep_manager = SeparationManager(is_terminal=False)  # Enroute

    print("\n  RVSM Airspace: FL290 (29,000ft) to FL410 (41,000ft)")
    print("  RVSM-equipped aircraft: 1000ft vertical separation")
    print("  Non-RVSM aircraft: 2000ft vertical separation required")

    # RVSM-equipped aircraft
    rvsm_aircraft = Aircraft(
        callsign="UAL100",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(latitude=41.0, longitude=-74.0, altitude_msl=35000),
            velocity=Velocity3D(ground_speed=450, vertical_speed=0, track=270),
            heading=270.0,
        ),
        phase=FlightPhase.CRUISE,
        rvsm_equipped=True,
    )

    # Non-RVSM aircraft at only 1000ft separation (VIOLATION)
    non_rvsm_aircraft = Aircraft(
        callsign="N5678X",
        aircraft_type="C550",
        category=AircraftCategory.LARGE,
        state=AircraftState(
            position=Position3D(latitude=41.0, longitude=-74.1, altitude_msl=36000),
            velocity=Velocity3D(ground_speed=400, vertical_speed=0, track=270),
            heading=270.0,
        ),
        phase=FlightPhase.CRUISE,
        rvsm_equipped=False,  # NOT RVSM equipped
    )

    sep_manager.add_aircraft(rvsm_aircraft)
    sep_manager.add_aircraft(non_rvsm_aircraft)

    state = sep_manager.check_separation(rvsm_aircraft, non_rvsm_aircraft)
    req = sep_manager.get_required_separation(rvsm_aircraft, non_rvsm_aircraft)

    print(f"\n  Aircraft 1: {rvsm_aircraft.callsign} at FL350 (RVSM equipped)")
    print(f"  Aircraft 2: {non_rvsm_aircraft.callsign} at FL360 (NOT RVSM equipped)")
    print(f"\n  Vertical separation: {state.vertical_ft:.0f} ft")
    print(f"  Required (non-RVSM): {req.vertical_ft:.0f} ft")

    is_violation = state.vertical_ft < req.vertical_ft
    print_result(
        "RVSM Separation",
        f"{'INSUFFICIENT' if is_violation else 'Adequate'} - {state.vertical_ft:.0f}ft vs {req.vertical_ft:.0f}ft required",
        is_violation
    )

    if is_violation:
        print(f"\n  PLATFORM RESPONSE:")
        print(f"    - Non-RVSM aircraft in RVSM airspace requires 2000ft separation")
        print(f"    - Current: 1000ft - VIOLATION")
        print(f"    - Action: Climb/descend one aircraft to restore 2000ft separation")
        print(f"    - Or: Restrict {non_rvsm_aircraft.callsign} to below FL290")

    for note in req.notes:
        print(f"    - {note}")


# =============================================================================
# MAIN
# =============================================================================

def main():
    """Run all violation demonstrations."""
    print("\n" + "#" * 70)
    print("#  ATC SIMULATOR - RULE VIOLATION DETECTION DEMONSTRATION")
    print("#" * 70)
    print("\nThis demonstration shows how the platform detects and responds to")
    print("violations of FAA regulations, 14 CFR, and industry standards.")

    demo_separation_violations()
    demo_wake_turbulence_violations()
    demo_luaw_violations()
    demo_fuel_emergency()
    demo_emergency_declaration()
    demo_holdover_expiration()
    demo_rvsm_violation()

    print_header("DEMONSTRATION COMPLETE")
    print("\n  The platform provides:")
    print("    - Real-time violation detection")
    print("    - Conflict severity assessment")
    print("    - Recommended controller actions")
    print("    - Regulatory reference citations")
    print("    - Automatic alert generation")
    print()


if __name__ == "__main__":
    main()
