"""
Display functions for demo scenarios.

Creates Rich tables and panels for simulation status display.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from rich.table import Table
from rich.panel import Panel

from atcsim.entities.aircraft import FlightPhase

if TYPE_CHECKING:
    from atcsim.core.engine import SimulationEngine
    from atcsim.agents.controller.core import ControllerAgent


@dataclass
class GroundOperation:
    """Represents an active ground operation at a gate."""

    gate: str
    registration: str
    activity: str
    minutes_remaining: int


def create_ground_operations() -> list[GroundOperation]:
    """Create active ground operations for display."""
    return [
        # JFK Operations (Terminal B)
        GroundOperation(
            gate="JFK-B32",
            registration="N789DL",
            activity="Deplaning",
            minutes_remaining=8,
        ),
        GroundOperation(
            gate="JFK-B28",
            registration="N456UA",
            activity="Fueling + Catering",
            minutes_remaining=15,
        ),
        GroundOperation(
            gate="JFK-B24",
            registration="N123AA",
            activity="Boarding complete",
            minutes_remaining=2,
        ),
        # EWR Operations (Terminal C)
        GroundOperation(
            gate="EWR-C71",
            registration="N301UA",
            activity="Deplaning",
            minutes_remaining=12,
        ),
        GroundOperation(
            gate="EWR-C85",
            registration="N892UP",
            activity="Cargo loading",
            minutes_remaining=20,
        ),
        # LGA Operations (Terminal B)
        GroundOperation(
            gate="LGA-B12",
            registration="N234JB",
            activity="Boarding",
            minutes_remaining=8,
        ),
        GroundOperation(
            gate="LGA-B18",
            registration="N415WN",
            activity="Fueling",
            minutes_remaining=6,
        ),
        # Teterboro GA Operations (FBO)
        GroundOperation(
            gate="TEB-FBO1",
            registration="N550GV",
            activity="Fueling",
            minutes_remaining=10,
        ),
        GroundOperation(
            gate="TEB-FBO2",
            registration="N100FX",
            activity="Pax boarding",
            minutes_remaining=5,
        ),
        # Westchester (HPN) Corporate Operations
        GroundOperation(
            gate="HPN-SIG-1",
            registration="N900EJ",
            activity="Fueling + Catering",
            minutes_remaining=12,
        ),
        GroundOperation(
            gate="HPN-T-2",
            registration="N615JB",
            activity="Deplaning",
            minutes_remaining=8,
        ),
        # Republic (FRG) GA Operations
        GroundOperation(
            gate="FRG-TRN-5",
            registration="N172SP",
            activity="Preflight",
            minutes_remaining=15,
        ),
        GroundOperation(
            gate="FRG-SHL-1",
            registration="N560XL",
            activity="Fueling",
            minutes_remaining=10,
        ),
        # Essex County (CDW) GA Operations
        GroundOperation(
            gate="CDW-ECA-1",
            registration="N182RG",
            activity="Preflight",
            minutes_remaining=8,
        ),
        GroundOperation(
            gate="CDW-ABA-2",
            registration="N90KT",
            activity="Tiedown",
            minutes_remaining=5,
        ),
    ]


def create_status_table(engine: "SimulationEngine") -> Table:
    """Create a status table for display."""
    table = Table(title="Aircraft Status")

    table.add_column("Callsign", style="cyan", no_wrap=True)
    table.add_column("Type", style="magenta")
    table.add_column("Phase", style="green")
    table.add_column("Altitude", justify="right", style="yellow")
    table.add_column("Speed", justify="right")
    table.add_column("Heading", justify="right")
    table.add_column("Position", style="dim")

    for aircraft in engine.get_all_aircraft():
        state = aircraft.state
        table.add_row(
            aircraft.callsign,
            aircraft.aircraft_type,
            aircraft.phase.name,
            f"{state.position.altitude_msl:,.0f} ft",
            f"{state.velocity.ground_speed:.0f} kt",
            f"{state.heading:.0f}",
            f"{state.position.latitude:.3f}N, {state.position.longitude:.3f}W",
        )

    return table


def create_expanded_status_table(engine: "SimulationEngine") -> Table:
    """Create an expanded status table with emergency highlighting."""
    table = Table(title="Aircraft Status", show_lines=False)

    table.add_column("Callsign", style="cyan", no_wrap=True, width=10)
    table.add_column("Type", style="magenta", width=5)
    table.add_column("Phase", style="green", width=14)
    table.add_column("Alt", justify="right", style="yellow", width=10)
    table.add_column("Spd", justify="right", width=6)
    table.add_column("VS", justify="right", width=7)
    table.add_column("Hdg", justify="right", width=4)

    for aircraft in sorted(engine.get_all_aircraft(), key=lambda a: a.callsign):
        state = aircraft.state

        # Highlight emergencies
        callsign_style = "bold red" if aircraft.squawk_code == "7700" else "cyan"
        emergency_marker = " [red]![/red]" if aircraft.squawk_code == "7700" else ""

        # Format vertical speed
        vs = state.velocity.vertical_speed
        if vs > 100:
            vs_str = f"[green]+{vs:.0f}[/green]"
        elif vs < -100:
            vs_str = f"[red]{vs:.0f}[/red]"
        else:
            vs_str = "0"

        table.add_row(
            f"[{callsign_style}]{aircraft.callsign}{emergency_marker}[/{callsign_style}]",
            aircraft.aircraft_type,
            aircraft.phase.name,
            f"{state.position.altitude_msl:,.0f}",
            f"{state.velocity.ground_speed:.0f}",
            vs_str,
            f"{state.heading:.0f}",
        )

    return table


def create_controller_table(controllers: list["ControllerAgent"]) -> Table:
    """Create a controller status table."""
    table = Table(title="Controller Status", show_lines=False)

    table.add_column("Position", style="cyan", width=10)
    table.add_column("Facility", style="magenta", width=6)
    table.add_column("Aircraft", justify="right", width=8)
    table.add_column("Workload", style="yellow", width=12)

    for controller in controllers:
        tracked = len(controller.tracked_aircraft)
        max_ac = controller._max_aircraft if hasattr(controller, '_max_aircraft') else 20

        # Determine workload indicator
        ratio = tracked / max_ac if max_ac > 0 else 0
        if ratio < 0.3:
            workload = "[green]NORMAL[/green]"
        elif ratio < 0.6:
            workload = "[yellow]MODERATE[/yellow]"
        elif ratio < 0.8:
            workload = "[orange1]HIGH[/orange1]"
        else:
            workload = "[red]OVERLOAD[/red]"

        table.add_row(
            controller.position_id,
            controller.facility,
            f"{tracked}/{max_ac}",
            workload,
        )

    return table


def create_ground_ops_table(operations: list[GroundOperation], elapsed_minutes: int) -> Table:
    """Create a ground operations status table."""
    table = Table(title="Ground Operations", show_lines=False)

    table.add_column("Gate", style="cyan", width=6)
    table.add_column("Aircraft", style="magenta", width=8)
    table.add_column("Activity", style="green", width=18)
    table.add_column("Remaining", justify="right", style="yellow", width=10)

    for op in operations:
        # Simulate time passing
        remaining = max(0, op.minutes_remaining - elapsed_minutes)
        if remaining == 0:
            status = "[green]Complete[/green]"
        elif remaining <= 2:
            status = f"[yellow]{remaining} min[/yellow]"
        else:
            status = f"{remaining} min"

        table.add_row(
            op.gate,
            op.registration,
            op.activity,
            status,
        )

    return table


def create_simulation_panel(engine: "SimulationEngine") -> Panel:
    """Create a simulation status panel."""
    stats = engine.get_statistics()

    content = f"""
[bold]Simulation Time:[/bold] {stats['sim_time']}
[bold]Time Scale:[/bold] {stats['time_scale']}x
[bold]State:[/bold] {stats['state']}
[bold]Ticks:[/bold] {stats['tick_count']:,}

[bold]Flights:[/bold]
  Active: {stats['active_flights']}
  Completed: {stats['completed_flights']}
  Total: {stats['total_flights']}

[bold]Events:[/bold]
  Processed: {stats['events_processed']:,}
  Pending: {stats['events_pending']}
"""
    return Panel(content, title="Simulation Status", border_style="blue")


def create_expanded_simulation_panel(
    engine: "SimulationEngine",
    elapsed_sim_seconds: float,
    duration_seconds: float,
) -> Panel:
    """Create an expanded simulation status panel with progress."""
    stats = engine.get_statistics()

    # Calculate progress
    progress_pct = min(100, (elapsed_sim_seconds / duration_seconds) * 100)
    elapsed_min = int(elapsed_sim_seconds // 60)
    elapsed_sec = int(elapsed_sim_seconds % 60)
    total_min = int(duration_seconds // 60)

    # Count aircraft by category
    departures = arrivals = overflights = ground = 0
    emergency = False
    for ac in engine.get_all_aircraft():
        if ac.squawk_code == "7700":
            emergency = True
        phase = ac.phase
        if phase in (FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
                     FlightPhase.HOLDING_SHORT, FlightPhase.TAKEOFF_ROLL,
                     FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
            departures += 1
        elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH,
                       FlightPhase.FINAL_APPROACH, FlightPhase.LANDING_ROLL,
                       FlightPhase.TAXI_IN):
            arrivals += 1
        elif phase == FlightPhase.CRUISE:
            overflights += 1
        elif phase in (FlightPhase.PARKED, FlightPhase.HOLDING):
            ground += 1

    emergency_str = "[bold red] EMERGENCY ACTIVE[/bold red]" if emergency else ""

    content = f"""[bold]Time:[/bold] {elapsed_min:02d}:{elapsed_sec:02d} / {total_min:02d}:00  [dim]({progress_pct:.0f}%)[/dim]{emergency_str}
[bold]Scale:[/bold] {stats['time_scale']}x  [bold]Ticks:[/bold] {stats['tick_count']:,}

[bold]Aircraft:[/bold] {stats['active_flights']} active
  Departures: {departures}  Arrivals: {arrivals}
  Overflights: {overflights}  Ground/Hold: {ground}
"""
    return Panel(content, title="Simulation Status", border_style="blue")
