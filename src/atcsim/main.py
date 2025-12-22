"""
Main entry point for the ATC Simulator.

Provides CLI interface and demo mode for the simulation.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from typing import Optional

from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.text import Text

from atcsim.core.engine import SimulationEngine, SimulationConfig
from atcsim.core.time_manager import TimeManagerConfig, TimeMode
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftConfiguration,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.airport import (
    create_kjfk, create_kewr, create_klga, create_kteb,
    create_khpn, create_kfrg, create_kcdw,
)
from atcsim.agents.controller.core import ControllerAgent
from atcsim.agents.human_factors import ExperienceLevel, FatigueLevel

# MAS and demo imports (optional, graceful fallback)
MAS_DEMO_AVAILABLE = False
try:
    from atcsim.agents.integration import (
        AircraftPilot,
        AircraftCrewIntegration,
        FacilityController,
    )
    from atcsim.agents.crew_scheduling import (
        CrewScheduler, CrewDutyState, CrewBase, CrewStatus,
        create_crew_member, create_crew_base,
    )
    from atcsim.demo.event_scheduler import (
        DemoEventScheduler, DemoEvent, EventPhase, DemoEventType
    )
    from atcsim.demo.validation_collector import ValidationCollector
    from atcsim.demo.ground_demo import (
        DemoTurnaroundManager,
        create_demo_turnaround_manager,
    )
    from atcsim.demo.arrival_scheduler import ArrivalScheduler, ArrivalSchedulerConfig
    from atcsim.demo.aircraft_factory import (
        GroundOperation,
        ControllerStatus,
        AIRPORT_POSITIONS,
        determine_nearest_airport,
        create_expanded_aircraft,
    )
    from atcsim.demo.crew_factory import (
        create_crew_for_area,
        assign_crew_to_aircraft,
    )
    from atcsim.demo.controller_factory import create_controllers
    from atcsim.demo.display import (
        create_ground_operations,
        create_status_table,
        create_expanded_status_table,
        create_controller_table,
        create_ground_ops_table,
        create_simulation_panel,
        create_expanded_simulation_panel,
    )
    from atcsim.demo.runners import create_demo_aircraft
    from atcsim.atc.safety_alerts import SafetyAlert, AlertType, AlertSeverity
    from atcsim.core.simulation_manager import SimulationManager
    MAS_DEMO_AVAILABLE = True
except ImportError:
    pass  # MAS_DEMO_AVAILABLE stays False


# Import demo factory modules (don't require MAS)
from atcsim.demo.aircraft_factory import (
    GroundOperation,
    ControllerStatus,
    AIRPORT_POSITIONS,
    determine_nearest_airport,
    create_expanded_aircraft,
)
from atcsim.demo.crew_factory import (
    create_crew_for_area,
    assign_crew_to_aircraft,
)
from atcsim.demo.controller_factory import create_controllers
from atcsim.demo.display import (
    GroundOperation as DisplayGroundOperation,
    create_ground_operations,
    create_status_table,
    create_expanded_status_table,
    create_controller_table,
    create_ground_ops_table,
    create_simulation_panel,
    create_expanded_simulation_panel,
)
from atcsim.demo.runners import create_demo_aircraft


# Setup logging
logging.basicConfig(
    level=logging.WARNING,  # Reduced noise for demo
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


console = Console()


# =============================================================================
# DEMO RUNNER FUNCTIONS
# =============================================================================
# Factory functions are now in:
# - atcsim.demo.aircraft_factory (create_expanded_aircraft, etc.)
# - atcsim.demo.crew_factory (create_crew_for_area, assign_crew_to_aircraft)
# - atcsim.demo.controller_factory (create_controllers)
# - atcsim.demo.display (create_status_table, etc.)
# - atcsim.demo.runners (create_demo_aircraft)
# =============================================================================




async def run_demo(duration_seconds: float = 60.0, time_scale: float = 10.0) -> None:
    """
    Run a demo simulation.

    Args:
        duration_seconds: How long to run (in simulation time)
        time_scale: Time acceleration factor
    """
    console.print("[bold green]ATC Simulator Demo[/bold green]")
    console.print(f"Running for {duration_seconds}s simulation time at {time_scale}x speed\n")

    # Create simulation config
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=datetime.now(timezone.utc),
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]Added airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]Added airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]Added airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]Added airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]Added airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]Added airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]Added airport:[/green] {cdw.icao} - {cdw.name}")

    # Add demo aircraft
    for aircraft in create_demo_aircraft():
        engine.add_aircraft(aircraft)
        console.print(f"[green]Added aircraft:[/green] {aircraft.callsign} ({aircraft.aircraft_type})")

    console.print()

    # Run simulation with live display
    await engine.start()

    start_time = engine.sim_time.epoch_seconds
    end_time = start_time + duration_seconds

    with Live(console=console, refresh_per_second=4) as live:
        while engine.sim_time.epoch_seconds < end_time:
            await engine.tick()

            # Update display
            layout = Layout()
            layout.split_column(
                Layout(create_simulation_panel(engine), name="status", size=15),
                Layout(create_status_table(engine), name="aircraft"),
            )
            live.update(layout)

            # Yield to allow display updates
            await asyncio.sleep(0.05)

    await engine.stop()

    console.print("\n[bold green]Simulation complete![/bold green]")
    console.print(f"Final statistics: {engine.get_statistics()}")


async def run_expanded_demo(
    duration_seconds: float = 3600.0,
    time_scale: float = 60.0,
) -> None:
    """
    Run an expanded demo simulation with multiple actor types.

    Args:
        duration_seconds: How long to run (in simulation time) - default 1 hour
        time_scale: Time acceleration factor - default 60x (~1 minute real time)
    """
    console.print("[bold green]ATC Simulator - Expanded Demo[/bold green]")
    console.print(f"Duration: {duration_seconds/60:.0f} minutes simulation time")
    console.print(f"Speed: {time_scale}x (real time: ~{duration_seconds/time_scale:.0f}s)\n")

    # Create simulation config
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=datetime.now(timezone.utc),
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]+ Airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]+ Airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]+ Airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]+ Airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]+ Airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]+ Airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]+ Airport:[/green] {cdw.icao} - {cdw.name}")

    # Create and add expanded aircraft fleet
    aircraft_list = create_expanded_aircraft()
    for aircraft in aircraft_list:
        engine.add_aircraft(aircraft)

    console.print(f"[green]+ Aircraft:[/green] {len(aircraft_list)} active")

    # Count by category
    deps = sum(1 for a in aircraft_list if a.phase in (
        FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
        FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
        FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB
    ))
    arrs = sum(1 for a in aircraft_list if a.phase in (
        FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.FINAL_APPROACH,
        FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN
    ))
    ovfl = sum(1 for a in aircraft_list if a.phase == FlightPhase.CRUISE)
    hold = sum(1 for a in aircraft_list if a.phase == FlightPhase.HOLDING)
    emrg = sum(1 for a in aircraft_list if a.squawk_code == "7700")

    console.print(f"  [dim]Departures: {deps}, Arrivals: {arrs}, Overflights: {ovfl}[/dim]")
    console.print(f"  [dim]Holding: {hold}, Emergency: {emrg}[/dim]")

    # Create controllers
    controllers = create_controllers()
    console.print(f"[green]+ Controllers:[/green] {len(controllers)} positions")
    for ctrl in controllers:
        console.print(f"  [dim]{ctrl.position_id} ({ctrl.facility})[/dim]")

    # Assign aircraft to controllers based on phase
    for aircraft in aircraft_list:
        phase = aircraft.phase
        if phase in (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN):
            # Ground control
            controllers[1].tracked_aircraft.add(aircraft.callsign)
        elif phase in (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
                       FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH):
            # Local control
            controllers[0].tracked_aircraft.add(aircraft.callsign)
        elif phase in (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
            # Departure control
            controllers[3].tracked_aircraft.add(aircraft.callsign)
        elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING):
            # Approach control
            controllers[2].tracked_aircraft.add(aircraft.callsign)

    # Create ground operations
    ground_ops = create_ground_operations()
    console.print(f"[green]+ Ground Ops:[/green] {len(ground_ops)} active turnarounds")

    console.print()

    # Run simulation with live display
    await engine.start()

    start_time = engine.sim_time.epoch_seconds
    end_time = start_time + duration_seconds

    with Live(console=console, refresh_per_second=4) as live:
        while engine.sim_time.epoch_seconds < end_time:
            await engine.tick()

            # Calculate elapsed simulation time
            elapsed = engine.sim_time.epoch_seconds - start_time
            elapsed_minutes = int(elapsed // 60)

            # Build the display layout
            layout = Layout()

            # Top row: simulation panel and controller status
            top_row = Layout()
            top_row.split_row(
                Layout(create_expanded_simulation_panel(engine, elapsed, duration_seconds), name="sim", ratio=2),
                Layout(create_controller_table(controllers), name="ctrl", ratio=1),
            )

            # Bottom row: aircraft status and ground ops
            bottom_row = Layout()
            bottom_row.split_row(
                Layout(create_expanded_status_table(engine), name="aircraft", ratio=2),
                Layout(create_ground_ops_table(ground_ops, elapsed_minutes), name="ground", ratio=1),
            )

            layout.split_column(
                Layout(top_row, name="top", size=12),
                Layout(bottom_row, name="bottom"),
            )

            live.update(layout)

            # Yield to allow display updates
            await asyncio.sleep(0.05)

    await engine.stop()

    # Final summary
    console.print("\n[bold green]Simulation complete![/bold green]")
    stats = engine.get_statistics()
    console.print(f"Duration: {duration_seconds/60:.0f} minutes simulation time")
    console.print(f"Ticks: {stats['tick_count']:,}")
    console.print(f"Events processed: {stats['events_processed']:,}")


# =============================================================================
# 4-HOUR MAS DEMO
# =============================================================================


def create_mas_display_panel(
    engine: SimulationEngine,
    event_scheduler: "DemoEventScheduler",
    validation: "ValidationCollector",
    turnaround_manager: "DemoTurnaroundManager",
    crew_scheduler: "CrewScheduler",
    elapsed_sim_seconds: float,
    duration_seconds: float,
) -> Panel:
    """Create the MAS demo status panel with all systems."""
    stats = engine.get_statistics()
    agent_metrics = engine.get_agent_metrics()

    # Calculate progress
    progress_pct = min(100, (elapsed_sim_seconds / duration_seconds) * 100)
    elapsed_hours = elapsed_sim_seconds / 3600
    elapsed_min = int((elapsed_sim_seconds % 3600) // 60)
    elapsed_sec = int(elapsed_sim_seconds % 60)
    total_hours = int(duration_seconds // 3600)

    # Current phase
    phase = event_scheduler.current_phase
    phase_colors = {
        "NORMAL_OPS": "green",
        "WEATHER": "yellow",
        "IROPS": "red",
        "RECOVERY": "cyan",
    }
    phase_color = phase_colors.get(phase.name, "white")

    # Get upcoming events
    upcoming = event_scheduler.get_upcoming(elapsed_sim_seconds, count=2)
    upcoming_str = ""
    for event in upcoming:
        mins_until = (event.scheduled_time_seconds - elapsed_sim_seconds) / 60
        upcoming_str += f"\n  [{phase_color}]{event.event_type.name}[/{phase_color}] in {mins_until:.0f}m"

    # Crew metrics
    crew_metrics = crew_scheduler.get_metrics()
    flying = crew_metrics['status_counts'].get('FLYING', 0)
    on_duty = crew_metrics['status_counts'].get('ON_DUTY', 0)
    resting = crew_metrics['status_counts'].get('RESTING', 0)

    # Turnaround metrics
    turn_metrics = turnaround_manager.get_metrics()

    # Agent count
    agent_count = agent_metrics.get('agent_count', 0) if agent_metrics.get('mas_available') else 0

    content = f"""[bold]Time:[/bold] {int(elapsed_hours)}:{elapsed_min:02d}:{elapsed_sec:02d} / {total_hours}:00:00  [dim]({progress_pct:.0f}%)[/dim]
[bold]Phase:[/bold] [{phase_color}]{phase.name}[/{phase_color}]  [bold]Scale:[/bold] {stats['time_scale']}x
[bold]Ticks:[/bold] {stats['tick_count']:,}  [bold]Events:[/bold] {stats['events_processed']:,}

[bold]MAS Agents:[/bold] {agent_count} registered
[bold]Aircraft:[/bold] {stats['active_flights']} active

[bold]Crew Status:[/bold]
  Flying: {flying}  On Duty: {on_duty}  Resting: {resting}

[bold]Ground Ops:[/bold] {turn_metrics['active']} active turnarounds

[bold]Upcoming Events:[/bold]{upcoming_str if upcoming_str else " None"}
"""
    return Panel(content, title="4-Hour MAS Demo", border_style="blue")


def create_validation_panel(validation: "ValidationCollector") -> Panel:
    """Create validation metrics panel."""
    metrics = validation.metrics

    # Calculate pilot averages
    pilot_count = len(metrics.pilot_metrics)
    if pilot_count > 0:
        avg_compliance = sum(
            pm.compliance_rate for pm in metrics.pilot_metrics.values()
        ) / pilot_count
        avg_readback = sum(
            pm.readback_accuracy for pm in metrics.pilot_metrics.values()
        ) / pilot_count
    else:
        avg_compliance = avg_readback = 1.0

    # Calculate controller averages
    ctrl_count = len(metrics.controller_metrics)
    if ctrl_count > 0:
        total_clearances = sum(
            cm.clearances_issued for cm in metrics.controller_metrics.values()
        )
        avg_workload = sum(
            cm.average_workload for cm in metrics.controller_metrics.values()
        ) / ctrl_count
    else:
        total_clearances = 0
        avg_workload = 0.0

    # Safety
    safety = metrics.safety

    content = f"""[bold]Pilot Performance[/bold]
  Compliance: {avg_compliance:.1%}
  Readback: {avg_readback:.1%}

[bold]Controller Performance[/bold]
  Clearances: {total_clearances}
  Avg Workload: {avg_workload:.2f}

[bold]Safety[/bold]
  Conflicts: {sum(safety.conflicts_by_severity.values())}
  Violations: {safety.separation_violations}
  TCAS RAs: {safety.tcas_ras_total}
"""
    return Panel(content, title="Validation Metrics", border_style="green")


def create_crew_table(crew_scheduler: "CrewScheduler") -> Table:
    """Create crew status table."""
    table = Table(title="Crew Status", show_lines=False)

    table.add_column("Crew ID", style="cyan", width=12)
    table.add_column("Base", style="dim", width=4)
    table.add_column("Status", style="magenta", width=10)
    table.add_column("FDP Rem", justify="right", width=7)
    table.add_column("Fatigue", style="yellow", width=10)

    # Show up to 16 crew members (mix of all airports)
    all_crew = list(crew_scheduler.get_all_crew())
    # Sort by base: JFK, EWR, LGA, TEB
    base_order = {"jfk": 0, "ewr": 1, "lga": 2, "teb": 3}
    all_crew.sort(key=lambda c: (base_order.get(c.crew_id.split("_")[0], 9), c.crew_id))

    for crew in all_crew[:16]:
        status = crew.status.name
        if status == "FLYING":
            status_str = "[green]FLYING[/green]"
        elif status == "ON_DUTY":
            status_str = "[cyan]ON_DUTY[/cyan]"
        elif status == "RESTING":
            status_str = "[dim]RESTING[/dim]"
        else:
            status_str = status

        fatigue = crew.to_fatigue_level().name
        if fatigue == "EXHAUSTED":
            fatigue_str = "[red]EXHAUSTED[/red]"
        elif fatigue == "FATIGUED":
            fatigue_str = "[yellow]FATIGUED[/yellow]"
        else:
            fatigue_str = fatigue

        fdp_str = f"{crew.fdp_remaining_minutes}m" if crew.status == CrewStatus.ON_DUTY else "-"

        # Determine base from crew ID prefix
        crew_prefix = crew.crew_id.split("_")[0].upper()
        base = crew_prefix if crew_prefix in ("JFK", "EWR", "LGA", "TEB") else "???"

        table.add_row(
            crew.crew_id[:12],
            base,
            status_str,
            fdp_str,
            fatigue_str,
        )

    return table


def create_turnaround_table(manager: "DemoTurnaroundManager") -> Table:
    """Create turnaround operations table."""
    table = Table(title="Ground Operations", show_lines=False)

    table.add_column("Gate", style="cyan", width=10)
    table.add_column("Aircraft", style="magenta", width=8)
    table.add_column("Activity", style="green", width=12)
    table.add_column("Remain", justify="right", width=6)
    table.add_column("Crew", width=6)

    # Show up to 10 operations (all airports)
    for op in manager.get_active_operations()[:10]:
        crew_str = "[green]OK[/green]" if op['crew_arrived'] else "[yellow]Wait[/yellow]"

        # Color-code by airport
        gate = op['gate']
        if gate.startswith("TEB"):
            gate_str = f"[bold magenta]{gate}[/bold magenta]"
        elif gate.startswith("EWR"):
            gate_str = f"[blue]{gate}[/blue]"
        elif gate.startswith("LGA"):
            gate_str = f"[yellow]{gate}[/yellow]"
        else:  # JFK
            gate_str = f"[green]{gate}[/green]"

        table.add_row(
            gate_str,
            op['registration'][:8],
            op['activity'][:12],
            f"{op['remaining_min']}m",
            crew_str,
        )

    return table


async def run_mas_demo(
    duration_seconds: float = 14400.0,  # 4 hours
    time_scale: float = 60.0,
    seed: Optional[int] = None,
) -> None:
    """
    Run the 4-hour fully-implemented MAS demo.

    This demo includes:
    - All agents registered with MAS scheduler
    - Crew scheduling with transfer time
    - Real turnaround operations
    - Dynamic event timeline (4 phases)
    - Validation metrics collection

    Args:
        duration_seconds: Simulation duration (default 4 hours = 14400s)
        time_scale: Time acceleration (default 60x = ~4 min real time)
        seed: Random seed for reproducibility
    """
    if not MAS_DEMO_AVAILABLE:
        console.print("[red]MAS demo components not available. Run standard demo.[/red]")
        await run_expanded_demo(duration_seconds=3600.0, time_scale=60.0)
        return

    console.print("[bold green]ATC Simulator - 4-Hour MAS Demo[/bold green]")
    console.print(f"Duration: {duration_seconds/3600:.0f} hours simulation time")
    console.print(f"Speed: {time_scale}x (real time: ~{duration_seconds/time_scale/60:.1f} min)")
    console.print()

    # =========================================================================
    # SETUP PHASE
    # =========================================================================

    # Create simulation config
    start_time = datetime.now(timezone.utc)
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=start_time,
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]+ Airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]+ Airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]+ Airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]+ Airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]+ Airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]+ Airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]+ Airport:[/green] {cdw.icao} - {cdw.name}")

    # Create and add expanded aircraft fleet
    aircraft_list = create_expanded_aircraft()
    for aircraft in aircraft_list:
        engine.add_aircraft(aircraft)
    console.print(f"[green]+ Aircraft:[/green] {len(aircraft_list)} active")

    # =========================================================================
    # MAS AGENT REGISTRATION
    # =========================================================================

    # Create crew scheduler and populate with crews for all areas
    crew_scheduler = CrewScheduler()
    crew_count = create_crew_for_area(crew_scheduler, area="ALL", extra_reserve_ratio=0.25)

    console.print(f"[green]+ Crew:[/green] {crew_count} members (all areas: N90/PHL/MIDWEST)")

    # Assign crews to aircraft based on their current flight phase
    # This ensures aircraft have crew BEFORE simulation starts
    assigned_crew = assign_crew_to_aircraft(crew_scheduler, aircraft_list)
    console.print(f"[green]+ Crew assigned:[/green] {assigned_crew} to active flights")

    # Create controllers and register with MAS
    controllers = create_controllers()
    facility_controllers: list[FacilityController] = []

    for ctrl in controllers:
        fc = FacilityController.create(
            position_id=ctrl.position_id,
            facility_id=ctrl.facility,
            experience=ctrl._experience if hasattr(ctrl, '_experience') else ExperienceLevel.STANDARD,
            seed=seed,
        )
        facility_controllers.append(fc)

        # Register with MAS scheduler
        if engine.agent_scheduler:
            engine.register_agent(fc.controller, priority=60, group="controllers")

    console.print(f"[green]+ Controllers:[/green] {len(controllers)} registered with MAS")

    # Create dual-pilot aircraft crews and register with MAS
    aircraft_crews: list[AircraftCrewIntegration] = []
    for aircraft in aircraft_list:
        ac_crew = AircraftCrewIntegration.create(
            aircraft=aircraft,
            captain_experience=ExperienceLevel.CAPTAIN,
            fo_experience=ExperienceLevel.STANDARD,
            seed=seed,
        )
        aircraft_crews.append(ac_crew)

        # Register BOTH Captain and FO with MAS scheduler
        if engine.agent_scheduler:
            engine.register_agent(ac_crew.captain, priority=50, group="pilots")
            engine.register_agent(ac_crew.first_officer, priority=50, group="pilots")

    console.print(f"[green]+ Crews:[/green] {len(aircraft_crews)} dual-pilot crews ({len(aircraft_crews) * 2} pilots) registered with MAS")

    # Create legacy single-pilot mapping for controller assignment
    # (Controllers still use AircraftPilot interface for now)
    aircraft_pilots_for_controllers: list[AircraftPilot] = []
    for ac_crew in aircraft_crews:
        # Create AircraftPilot wrapper using PF for controller compatibility
        ac_pilot = AircraftPilot(
            aircraft_id=ac_crew.aircraft_id,
            callsign=ac_crew.callsign,
            pilot=ac_crew.pilot_flying,
            _aircraft_ref=ac_crew._aircraft_ref,
        )
        aircraft_pilots_for_controllers.append(ac_pilot)

    # Build controller lookup by facility and position type
    # Structure: {facility: {"LC": controller, "GC": controller, "TWR": controller}}
    controller_lookup: dict[str, dict[str, "FacilityController"]] = {}
    tracon_approach: Optional["FacilityController"] = None
    tracon_departure: Optional["FacilityController"] = None

    for fc in facility_controllers:
        facility = fc.controller.facility
        pos_id = fc.position_id

        # Categorize by position type
        if "APP" in pos_id:
            if tracon_approach is None:
                tracon_approach = fc
        elif "DEP" in pos_id:
            if tracon_departure is None:
                tracon_departure = fc
        else:
            # Tower controller - categorize by LC/GC/TWR
            if facility not in controller_lookup:
                controller_lookup[facility] = {}
            if "_LC" in pos_id:
                controller_lookup[facility]["LC"] = fc
            elif "_GC" in pos_id:
                controller_lookup[facility]["GC"] = fc
            elif "_TWR" in pos_id:
                controller_lookup[facility]["TWR"] = fc

    # Assign aircraft to controllers based on phase AND airport
    GROUND_PHASES = (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN, FlightPhase.PREFLIGHT)
    LOCAL_PHASES = (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL, FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH)
    DEPARTURE_PHASES = (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB)
    APPROACH_PHASES = (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING, FlightPhase.CRUISE)

    for aircraft, ac_pilot in zip(aircraft_list, aircraft_pilots_for_controllers):
        phase = aircraft.phase
        airport = determine_nearest_airport(aircraft)

        fc: Optional["FacilityController"] = None

        if phase in GROUND_PHASES:
            # Assign to ground control at this airport
            fc = controller_lookup.get(airport, {}).get("GC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in LOCAL_PHASES:
            # Assign to local control at this airport
            fc = controller_lookup.get(airport, {}).get("LC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in DEPARTURE_PHASES:
            # Assign to TRACON departure
            fc = tracon_departure
        elif phase in APPROACH_PHASES:
            # Assign to TRACON approach
            fc = tracon_approach

        if fc:
            fc.accept_aircraft(ac_pilot)

    # =========================================================================
    # DEMO SYSTEMS SETUP
    # =========================================================================

    # Create event scheduler
    event_scheduler = DemoEventScheduler(
        duration_seconds=duration_seconds,
        start_time=start_time,
    )
    console.print(f"[green]+ Events:[/green] {len(event_scheduler.events)} scheduled across 4 phases")

    # Set up event handlers that cause real state changes
    # These connect the event scheduler to the simulation state

    def handle_ground_stop(event: DemoEvent) -> None:
        """Stop all departures when ground stop is implemented."""
        logger.warning(f"GROUND STOP: {event.description}")
        # Mark engine as ground-stopped (departures should check this)
        if hasattr(engine, 'ground_stop_active'):
            engine.ground_stop_active = True
        # Notify all controllers
        for fc in facility_controllers:
            fc.controller.queue_safety_alert(
                SafetyAlert(
                    alert_type=AlertType.CA,
                    severity=AlertSeverity.WARNING,
                    callsign="ALL",
                    time_to_conflict_seconds=0,
                )
            )

    def handle_ground_stop_lifted(event: DemoEvent) -> None:
        """Resume departures when ground stop is lifted."""
        logger.info(f"GROUND STOP LIFTED: {event.description}")
        if hasattr(engine, 'ground_stop_active'):
            engine.ground_stop_active = False

    def handle_weather_change(event: DemoEvent) -> None:
        """Update weather state based on event."""
        logger.info(f"WEATHER: {event.description}")
        # Log weather transition (actual weather model integration TBD)
        if event.event_type == DemoEventType.IFR_CONDITIONS:
            ceiling = event.data.get("ceiling_ft", 800)
            visibility = event.data.get("visibility_sm", 2)
            logger.warning(f"IFR CONDITIONS: Ceiling {ceiling}ft, Visibility {visibility}sm")
        elif event.event_type == DemoEventType.VFR_RESTORED:
            ceiling = event.data.get("ceiling_ft", 5000)
            visibility = event.data.get("visibility_sm", 10)
            logger.info(f"VFR RESTORED: Ceiling {ceiling}ft, Visibility {visibility}sm")

    def handle_irops(event: DemoEvent) -> None:
        """Handle irregular operations declaration."""
        logger.warning(f"IROPS DECLARED: {event.description}")
        # Could increase controller workload, trigger crew reassignments, etc.

    def handle_mechanical_return(event: DemoEvent) -> None:
        """Handle aircraft returning for mechanical issue."""
        callsign = event.data.get("callsign", "")
        reason = event.data.get("reason", "MECHANICAL")
        logger.warning(f"MECHANICAL RETURN: {callsign} - {reason}")
        # In full implementation, would find aircraft and change its flight phase

    def handle_crew_issue(event: DemoEvent) -> None:
        """Handle crew duty time approaching limits."""
        crew_id = event.data.get("crew_id", "")
        remaining = event.data.get("remaining_minutes", 0)
        logger.warning(f"CREW DUTY ISSUE: {crew_id} - {remaining}min remaining")
        # Crew scheduler will handle this via its update loop

    # Subscribe handlers to event types
    event_scheduler.subscribe(DemoEventType.GROUND_STOP, handle_ground_stop)
    event_scheduler.subscribe(DemoEventType.GROUND_STOP_LIFTED, handle_ground_stop_lifted)
    event_scheduler.subscribe(DemoEventType.WEATHER_UPDATE, handle_weather_change)
    event_scheduler.subscribe(DemoEventType.IFR_CONDITIONS, handle_weather_change)
    event_scheduler.subscribe(DemoEventType.VFR_RESTORED, handle_weather_change)
    event_scheduler.subscribe(DemoEventType.IROPS_DECLARED, handle_irops)
    event_scheduler.subscribe(DemoEventType.MECHANICAL_RETURN, handle_mechanical_return)
    event_scheduler.subscribe(DemoEventType.CREW_DUTY_ISSUE, handle_crew_issue)

    # Create validation collector
    validation = ValidationCollector()

    # Create turnaround manager (all airports)
    turnaround_manager = create_demo_turnaround_manager(
        start_time=start_time,
        include_all_airports=True,
    )
    console.print(f"[green]+ Turnarounds:[/green] {turnaround_manager.get_metrics()['active']} active (JFK/EWR/LGA/TEB)")

    # Create arrival scheduler for dynamic arrivals
    arrival_config = ArrivalSchedulerConfig(
        min_spawn_interval=90.0,   # 1.5 minutes between spawns
        max_spawn_interval=180.0,  # 3 minutes between spawns
        max_arrivals=25,           # Max concurrent arrivals
    )
    arrival_scheduler = ArrivalScheduler(config=arrival_config)
    existing_callsigns = [ac.callsign for ac in aircraft_list]
    arrival_scheduler.add_existing_callsigns(existing_callsigns)
    arrival_scheduler.pre_schedule(count=5, start_time=60.0)
    console.print(f"[green]+ Arrivals:[/green] Scheduler ready (max {arrival_config.max_arrivals} concurrent)")

    # Create simulation manager for flight progression and conflict detection
    sim_manager = SimulationManager(
        engine=engine,
        facility_controllers=facility_controllers,
        crew_scheduler=crew_scheduler,
        arrival_scheduler=arrival_scheduler,
    )

    # Issue initial clearances so aircraft can progress
    clearances_issued = sim_manager.issue_initial_clearances(aircraft_list)
    console.print(f"[green]+ Clearances:[/green] {clearances_issued} initial clearances issued")

    # Register event callback for simulation events
    def on_sim_event(event):
        if event.severity in ("WARNING", "CRITICAL"):
            logger.warning(f"SIM_EVENT: {event.description}")

    sim_manager.on_event = on_sim_event

    console.print()
    console.print(f"[bold]MAS Status:[/bold] {engine.agent_count} agents registered")
    console.print()

    # =========================================================================
    # SIMULATION LOOP
    # =========================================================================

    await engine.start()

    sim_start_time = engine.sim_time.epoch_seconds
    sim_end_time = sim_start_time + duration_seconds
    last_minute = -1

    with Live(console=console, refresh_per_second=4) as live:
        while engine.sim_time.epoch_seconds < sim_end_time:
            await engine.tick()

            # Calculate elapsed simulation time
            elapsed = engine.sim_time.epoch_seconds - sim_start_time
            elapsed_minutes = int(elapsed // 60)

            # Update crew scheduler time
            crew_scheduler.update_time(
                start_time + timedelta(seconds=elapsed)
            )

            # Update simulation manager (flight progression, conflicts, pilot requests)
            sim_manager.update(elapsed)

            # Check for triggered events
            triggered = event_scheduler.check_and_trigger(elapsed)
            for event in triggered:
                # Log significant events
                if event.event_type.name in ("GROUND_STOP", "TCAS_RA", "IROPS_DECLARED"):
                    console.print(
                        f"[yellow]EVENT:[/yellow] {event.description}"
                    )

            # Update turnarounds every simulated minute
            if elapsed_minutes > last_minute:
                last_minute = elapsed_minutes
                turnaround_manager.update(
                    start_time + timedelta(seconds=elapsed),
                    1,  # 1 minute elapsed
                )

                # Update validation metrics
                validation.update_time(elapsed)
                for ac_crew in aircraft_crews:
                    # Collect metrics from BOTH Captain and FO
                    validation.collect_pilot_metrics(ac_crew.captain)
                    validation.collect_pilot_metrics(ac_crew.first_officer)
                for fc in facility_controllers:
                    validation.collect_controller_metrics(fc.controller)

            # Build the display layout
            layout = Layout()

            # Top row: main status and validation
            top_row = Layout()
            top_row.split_row(
                Layout(
                    create_mas_display_panel(
                        engine, event_scheduler, validation,
                        turnaround_manager, crew_scheduler,
                        elapsed, duration_seconds,
                    ),
                    name="status",
                    ratio=2,
                ),
                Layout(create_validation_panel(validation), name="validation", ratio=1),
            )

            # Middle row: aircraft and controllers
            mid_row = Layout()
            mid_row.split_row(
                Layout(create_expanded_status_table(engine), name="aircraft", ratio=2),
                Layout(create_controller_table(controllers), name="controllers", ratio=1),
            )

            # Bottom row: crew and turnarounds
            bottom_row = Layout()
            bottom_row.split_row(
                Layout(create_crew_table(crew_scheduler), name="crew", ratio=1),
                Layout(create_turnaround_table(turnaround_manager), name="ground", ratio=1),
            )

            layout.split_column(
                Layout(top_row, name="top", size=16),
                Layout(mid_row, name="middle"),
                Layout(bottom_row, name="bottom", size=12),
            )

            live.update(layout)

            # Yield to allow display updates
            await asyncio.sleep(0.05)

    await engine.stop()

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================

    console.print("\n[bold green]4-Hour MAS Demo Complete![/bold green]")
    console.print()

    # Engine stats
    stats = engine.get_statistics()
    console.print(f"[bold]Simulation:[/bold]")
    console.print(f"  Duration: {duration_seconds/3600:.0f} hours")
    console.print(f"  Ticks: {stats['tick_count']:,}")
    console.print(f"  Events: {stats['events_processed']:,}")
    console.print()

    # Event scheduler stats
    event_metrics = event_scheduler.get_metrics()
    console.print(f"[bold]Demo Events:[/bold]")
    console.print(f"  Triggered: {event_metrics['triggered']}/{event_metrics['total_events']}")
    console.print()

    # Validation summary
    console.print("[bold]Validation Summary:[/bold]")
    console.print(validation.format_summary_text())


# =============================================================================
# TUI DEMO (RADAR SCOPE)
# =============================================================================


async def run_tui_demo(
    duration_seconds: float = 14400.0,  # 4 hours
    time_scale: float = 60.0,
    seed: Optional[int] = None,
) -> None:
    """
    Run the simulation with the enhanced TUI (radar scope display).

    This demo includes:
    - ASCII radar scope with aircraft positions
    - Real-time event log
    - Controller, crew, and ground ops panels
    - Status bar and metrics

    Args:
        duration_seconds: Simulation duration (default 4 hours = 14400s)
        time_scale: Time acceleration (default 60x = ~4 min real time)
        seed: Random seed for reproducibility
    """
    if not MAS_DEMO_AVAILABLE:
        console.print("[red]MAS demo components not available. Run standard demo.[/red]")
        await run_expanded_demo(duration_seconds=3600.0, time_scale=60.0)
        return

    # Import TUI
    from atcsim.tui import ATCSimTUI, RadarScopeConfig

    console.print("[bold green]ATC Simulator - TUI Demo (Radar Scope)[/bold green]")
    console.print(f"Duration: {duration_seconds/3600:.0f} hours simulation time")
    console.print(f"Speed: {time_scale}x (real time: ~{duration_seconds/time_scale/60:.1f} min)")
    console.print()

    # =========================================================================
    # SETUP PHASE (same as run_mas_demo)
    # =========================================================================

    # Create simulation config
    start_time = datetime.now(timezone.utc)
    config = SimulationConfig(
        time_config=TimeManagerConfig(
            initial_time=start_time,
            time_scale=time_scale,
            mode=TimeMode.ACCELERATED,
        ),
        max_aircraft=500,  # Higher limit for continuous arrival spawning
    )

    # Create engine
    engine = SimulationEngine(config)

    # Add NY Metro airports (7 airports)
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]+ Airport:[/green] {jfk.icao} - {jfk.name}")

    ewr = create_kewr()
    engine.add_airport(ewr)
    console.print(f"[green]+ Airport:[/green] {ewr.icao} - {ewr.name}")

    lga = create_klga()
    engine.add_airport(lga)
    console.print(f"[green]+ Airport:[/green] {lga.icao} - {lga.name}")

    teb = create_kteb()
    engine.add_airport(teb)
    console.print(f"[green]+ Airport:[/green] {teb.icao} - {teb.name}")

    hpn = create_khpn()
    engine.add_airport(hpn)
    console.print(f"[green]+ Airport:[/green] {hpn.icao} - {hpn.name}")

    frg = create_kfrg()
    engine.add_airport(frg)
    console.print(f"[green]+ Airport:[/green] {frg.icao} - {frg.name}")

    cdw = create_kcdw()
    engine.add_airport(cdw)
    console.print(f"[green]+ Airport:[/green] {cdw.icao} - {cdw.name}")

    # Create and add expanded aircraft fleet
    aircraft_list = create_expanded_aircraft()
    for aircraft in aircraft_list:
        engine.add_aircraft(aircraft)
    console.print(f"[green]+ Aircraft:[/green] {len(aircraft_list)} active")

    # Create crew scheduler and populate with crews for all areas
    crew_scheduler = CrewScheduler()

    # Create crews for all areas (N90 + PHL + MIDWEST)
    # Use "ALL" to get comprehensive coverage matching aircraft
    crew_count = create_crew_for_area(crew_scheduler, area="ALL", extra_reserve_ratio=0.25)

    console.print(f"[green]+ Crew:[/green] {crew_count} members (all areas: N90/PHL/MIDWEST)")

    # Assign crews to aircraft based on their current flight phase
    # This ensures aircraft have crew BEFORE simulation starts
    assigned_crew = assign_crew_to_aircraft(crew_scheduler, aircraft_list)
    console.print(f"[green]+ Crew assigned:[/green] {assigned_crew} to active flights")

    # Create controllers and register with MAS
    controllers = create_controllers()
    facility_controllers: list[FacilityController] = []

    for ctrl in controllers:
        fc = FacilityController.create(
            position_id=ctrl.position_id,
            facility_id=ctrl.facility,
            experience=ctrl._experience if hasattr(ctrl, '_experience') else ExperienceLevel.STANDARD,
            seed=seed,
        )
        facility_controllers.append(fc)

        if engine.agent_scheduler:
            engine.register_agent(fc.controller, priority=60, group="controllers")

    console.print(f"[green]+ Controllers:[/green] {len(controllers)} registered with MAS")

    # Create dual-pilot aircraft crews and register with MAS
    aircraft_crews: list[AircraftCrewIntegration] = []
    for aircraft in aircraft_list:
        ac_crew = AircraftCrewIntegration.create(
            aircraft=aircraft,
            captain_experience=ExperienceLevel.CAPTAIN,
            fo_experience=ExperienceLevel.STANDARD,
            seed=seed,
        )
        aircraft_crews.append(ac_crew)

        if engine.agent_scheduler:
            engine.register_agent(ac_crew.captain, priority=50, group="pilots")
            engine.register_agent(ac_crew.first_officer, priority=50, group="pilots")

    console.print(f"[green]+ Crews:[/green] {len(aircraft_crews)} dual-pilot crews")

    # Create legacy single-pilot mapping for controller assignment
    aircraft_pilots_for_controllers: list[AircraftPilot] = []
    for ac_crew in aircraft_crews:
        ac_pilot = AircraftPilot(
            aircraft_id=ac_crew.aircraft_id,
            callsign=ac_crew.callsign,
            pilot=ac_crew.pilot_flying,
            _aircraft_ref=ac_crew._aircraft_ref,
        )
        aircraft_pilots_for_controllers.append(ac_pilot)

    # Build controller lookup by facility and position type
    controller_lookup: dict[str, dict[str, "FacilityController"]] = {}
    tracon_approach: Optional["FacilityController"] = None
    tracon_departure: Optional["FacilityController"] = None

    for fc in facility_controllers:
        facility = fc.controller.facility
        pos_id = fc.position_id

        if "APP" in pos_id:
            if tracon_approach is None:
                tracon_approach = fc
        elif "DEP" in pos_id:
            if tracon_departure is None:
                tracon_departure = fc
        else:
            if facility not in controller_lookup:
                controller_lookup[facility] = {}
            if "_LC" in pos_id:
                controller_lookup[facility]["LC"] = fc
            elif "_GC" in pos_id:
                controller_lookup[facility]["GC"] = fc
            elif "_TWR" in pos_id:
                controller_lookup[facility]["TWR"] = fc

    # Assign aircraft to controllers based on phase AND airport
    GROUND_PHASES = (FlightPhase.TAXI_OUT, FlightPhase.PUSHBACK, FlightPhase.TAXI_IN, FlightPhase.PREFLIGHT)
    LOCAL_PHASES = (FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL, FlightPhase.LANDING_ROLL, FlightPhase.FINAL_APPROACH)
    DEPARTURE_PHASES = (FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB)
    APPROACH_PHASES = (FlightPhase.DESCENT, FlightPhase.APPROACH, FlightPhase.HOLDING, FlightPhase.CRUISE)

    for aircraft, ac_pilot in zip(aircraft_list, aircraft_pilots_for_controllers):
        phase = aircraft.phase
        airport = determine_nearest_airport(aircraft)

        fc: Optional["FacilityController"] = None

        if phase in GROUND_PHASES:
            fc = controller_lookup.get(airport, {}).get("GC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in LOCAL_PHASES:
            fc = controller_lookup.get(airport, {}).get("LC") or controller_lookup.get(airport, {}).get("TWR")
        elif phase in DEPARTURE_PHASES:
            fc = tracon_departure
        elif phase in APPROACH_PHASES:
            fc = tracon_approach

        if fc:
            fc.accept_aircraft(ac_pilot)

    # Create event scheduler
    event_scheduler = DemoEventScheduler(
        duration_seconds=duration_seconds,
        start_time=start_time,
    )
    console.print(f"[green]+ Events:[/green] {len(event_scheduler.events)} scheduled")

    # Create validation collector
    validation = ValidationCollector()

    # Create turnaround manager (all airports)
    turnaround_manager = create_demo_turnaround_manager(
        start_time=start_time,
        include_all_airports=True,
    )
    console.print(f"[green]+ Turnarounds:[/green] {turnaround_manager.get_metrics()['active']} active (JFK/EWR/LGA/TEB)")

    # Create arrival scheduler for staggered arrivals
    from atcsim.demo.arrival_scheduler import ArrivalScheduler, ArrivalSchedulerConfig

    arrival_config = ArrivalSchedulerConfig(
        min_spawn_interval=90.0,   # 1.5 minutes between spawns
        max_spawn_interval=180.0,  # 3 minutes between spawns
        max_arrivals=25,           # Max concurrent arrivals
    )
    arrival_scheduler = ArrivalScheduler(config=arrival_config)

    # Add existing callsigns to avoid duplicates
    existing_callsigns = [ac.callsign for ac in aircraft_list]
    arrival_scheduler.add_existing_callsigns(existing_callsigns)

    # Pre-schedule some arrivals to start coming in immediately
    arrival_scheduler.pre_schedule(count=5, start_time=60.0)  # Start after 1 minute

    console.print(f"[green]+ Arrivals:[/green] {len(arrival_scheduler.get_scheduled())} scheduled")

    console.print()
    console.print(f"[bold]MAS Status:[/bold] {engine.agent_count} agents registered")
    console.print()
    console.print("[bold cyan]Starting TUI... Press Ctrl+C to stop[/bold cyan]")
    console.print()

    # Small delay to let user see the setup
    await asyncio.sleep(1.0)

    # =========================================================================
    # RUN TUI
    # =========================================================================

    # Use default radar config (120x34, centered on JFK/LGA/EWR)
    # The default config in tui/config.py has proper bounds for NY TRACON
    radar_config = None  # Will use DEFAULT_RADAR_CONFIG

    # Create TUI - use facility_controllers' inner controllers (they have tracked aircraft)
    # Also pass facility_controllers for simulation manager (phase progression, conflicts)
    tui = ATCSimTUI(
        engine=engine,
        controllers=[fc.controller for fc in facility_controllers],
        facility_controllers=facility_controllers,
        event_scheduler=event_scheduler,
        validation=validation,
        crew_scheduler=crew_scheduler,
        turnaround_manager=turnaround_manager,
        arrival_scheduler=arrival_scheduler,
        radar_config=radar_config,
    )

    # Run with engine control
    await engine.start()

    sim_start_time = engine.sim_time.epoch_seconds
    last_minute = -1

    try:
        await tui.run(
            duration_seconds=duration_seconds,
            start_epoch=sim_start_time,
        )
    except KeyboardInterrupt:
        console.print("\n[yellow]TUI interrupted by user[/yellow]")
    finally:
        await engine.stop()

    # =========================================================================
    # FINAL SUMMARY
    # =========================================================================

    console.print("\n[bold green]TUI Demo Complete![/bold green]")
    console.print()

    stats = engine.get_statistics()
    console.print(f"[bold]Simulation:[/bold]")
    console.print(f"  Duration: {duration_seconds/3600:.0f} hours")
    console.print(f"  Ticks: {stats['tick_count']:,}")
    console.print(f"  Events: {stats['events_processed']:,}")


def main() -> int:
    """Main entry point."""
    try:
        # Run TUI demo by default (radar scope + dashboard)
        # Use: duration_seconds=14400.0 (4 hours), time_scale=60.0 (~4 min real time)
        if MAS_DEMO_AVAILABLE:
            asyncio.run(run_tui_demo(duration_seconds=14400.0, time_scale=60.0))
        else:
            # Fallback to 1-hour expanded demo
            asyncio.run(run_expanded_demo(duration_seconds=3600.0, time_scale=60.0))
        return 0
    except KeyboardInterrupt:
        console.print("\n[yellow]Simulation interrupted by user[/yellow]")
        return 1
    except Exception as e:
        console.print(f"\n[red]Error: {e}[/red]")
        logger.exception("Simulation error")
        return 1


if __name__ == "__main__":
    sys.exit(main())
