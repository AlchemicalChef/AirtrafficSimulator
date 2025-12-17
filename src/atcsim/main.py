"""
Main entry point for the ATC Simulator.

Provides CLI interface and demo mode for the simulation.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime, timezone

from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout

from atcsim.core.engine import SimulationEngine, SimulationConfig
from atcsim.core.time_manager import TimeManagerConfig, TimeMode
from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)
from atcsim.entities.airport import create_kjfk


# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


console = Console()


def create_demo_aircraft() -> list[Aircraft]:
    """Create demo aircraft for the simulation."""
    aircraft_list = []

    # AAL123 - Departing JFK
    aal123 = Aircraft(
        callsign="AAL123",
        aircraft_type="B738",
        category=AircraftCategory.LARGE,
        airline_icao="AAL",
        registration="N123AA",
        state=AircraftState(
            position=Position3D(
                latitude=40.6398,
                longitude=-73.7789,
                altitude_msl=13.0,
            ),
            velocity=Velocity3D(ground_speed=0, vertical_speed=0, track=134),
            heading=134.0,
            indicated_airspeed=0,
            fuel_remaining=35000,
            gross_weight=155000,
        ),
        phase=FlightPhase.PREFLIGHT,
        squawk_code="1234",
    )
    aircraft_list.append(aal123)

    # UAL456 - Inbound to JFK at FL350
    ual456 = Aircraft(
        callsign="UAL456",
        aircraft_type="B739",
        category=AircraftCategory.LARGE,
        airline_icao="UAL",
        registration="N456UA",
        state=AircraftState(
            position=Position3D(
                latitude=41.5,  # North of JFK
                longitude=-73.5,
                altitude_msl=35000,
            ),
            velocity=Velocity3D(ground_speed=450, vertical_speed=0, track=180),
            heading=180.0,
            indicated_airspeed=280,
            true_airspeed=450,
            mach=0.78,
            fuel_remaining=25000,
            gross_weight=145000,
        ),
        phase=FlightPhase.CRUISE,
        squawk_code="2345",
        assigned_altitude=35000,
    )
    aircraft_list.append(ual456)

    # DAL789 - Climbing out of JFK
    dal789 = Aircraft(
        callsign="DAL789",
        aircraft_type="A320",
        category=AircraftCategory.LARGE,
        airline_icao="DAL",
        registration="N789DL",
        state=AircraftState(
            position=Position3D(
                latitude=40.7,
                longitude=-73.9,
                altitude_msl=8000,
            ),
            velocity=Velocity3D(ground_speed=280, vertical_speed=2500, track=45),
            heading=45.0,
            indicated_airspeed=250,
            true_airspeed=280,
            fuel_remaining=30000,
            gross_weight=160000,
        ),
        phase=FlightPhase.CLIMB,
        squawk_code="3456",
        assigned_altitude=15000,
        cleared_altitude=15000,
    )
    aircraft_list.append(dal789)

    return aircraft_list


def create_status_table(engine: SimulationEngine) -> Table:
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


def create_simulation_panel(engine: SimulationEngine) -> Panel:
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

    # Add JFK
    jfk = create_kjfk()
    engine.add_airport(jfk)
    console.print(f"[green]Added airport:[/green] {jfk.icao} - {jfk.name}")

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


def main() -> int:
    """Main entry point."""
    try:
        asyncio.run(run_demo(duration_seconds=120.0, time_scale=20.0))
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
