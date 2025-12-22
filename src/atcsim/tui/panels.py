"""
Dashboard panels for TUI display.

Provides panels for controller status, crew status, ground operations,
metrics, and status bar.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Optional, Any

from rich.text import Text
from rich.panel import Panel
from rich.table import Table
from rich.layout import Layout

from atcsim.tui.config import (
    make_progress_bar,
    make_sparkline,
    workload_to_color,
    WORKLOAD_LOW,
    WORKLOAD_MODERATE,
    WORKLOAD_HIGH,
    WORKLOAD_CRITICAL,
)

if TYPE_CHECKING:
    from atcsim.agents.controller.core import ControllerAgent
    from atcsim.agents.crew_scheduling import CrewScheduler, CrewDutyState, CrewStatus
    from atcsim.demo.ground_demo import DemoTurnaroundManager
    from atcsim.demo.validation_collector import ValidationCollector


# =============================================================================
# PANEL PAGE NAVIGATION
# =============================================================================

PAGE_NAMES = ["Radar", "Ops", "Fuel", "Safety", "Tech", "Env"]


def create_tab_bar(current_page: int) -> Panel:
    """
    Create navigation tab bar for panel pages.

    Displays tabs for each page with the current page highlighted.
    Arrow indicators show navigation direction.

    Args:
        current_page: Zero-indexed current page number

    Returns:
        Rich Panel containing the tab bar
    """
    text = Text()

    # Left arrow indicator (dim if on first page)
    left_style = "dim" if current_page == 0 else "bold cyan"
    text.append(" < ", style=left_style)

    # Page tabs
    for i, name in enumerate(PAGE_NAMES):
        if i > 0:
            text.append(" | ", style="dim")

        if i == current_page:
            # Current page: highlighted with brackets
            text.append("[", style="cyan")
            text.append(name, style="bold cyan reverse")
            text.append("]", style="cyan")
        else:
            text.append(name, style="white")

    # Right arrow indicator (dim if on last page)
    right_style = "dim" if current_page == len(PAGE_NAMES) - 1 else "bold cyan"
    text.append(" > ", style=right_style)

    # Navigation hint
    text.append("  ", style="dim")
    text.append("←/→", style="dim cyan")
    text.append(" navigate", style="dim")

    return Panel(
        text,
        border_style="cyan",
        padding=(0, 1),
    )


# Radar view names for display
RADAR_VIEW_NAMES = ["National", "N90", "PHL", "Midwest", "Northeast"]


def create_radar_view_bar(current_view: int, current_title: str) -> Panel:
    """
    Create radar view selector bar.

    Shows available radar views with keyboard shortcuts.

    Args:
        current_view: Zero-indexed current radar view
        current_title: Title of the current radar view

    Returns:
        Rich Panel containing the view selector
    """
    text = Text()

    # Current view title
    text.append(f" {current_title} ", style="bold white")
    text.append(" │ ", style="dim")

    # View shortcuts
    for i, name in enumerate(RADAR_VIEW_NAMES):
        if i > 0:
            text.append(" ", style="dim")

        key = str(i + 1)
        if i == current_view:
            text.append(f"[{key}:{name}]", style="bold cyan reverse")
        else:
            text.append(f"{key}:{name}", style="dim")

    return Panel(
        text,
        border_style="green",
        padding=(0, 1),
    )


# =============================================================================
# STATUS BAR
# =============================================================================

def create_status_bar(
    elapsed_seconds: float,
    duration_seconds: float,
    phase_name: str = "NORMAL_OPS",
    time_scale: float = 60.0,
    tick_count: int = 0,
) -> Text:
    """
    Create the top status bar.

    Args:
        elapsed_seconds: Elapsed simulation time in seconds
        duration_seconds: Total simulation duration in seconds
        phase_name: Current simulation phase name
        time_scale: Time acceleration factor
        tick_count: Total tick count

    Returns:
        Rich Text for the status bar
    """
    # Calculate time strings
    elapsed_hours = int(elapsed_seconds // 3600)
    elapsed_mins = int((elapsed_seconds % 3600) // 60)
    elapsed_secs = int(elapsed_seconds % 60)

    total_hours = int(duration_seconds // 3600)
    total_mins = int((duration_seconds % 3600) // 60)

    progress_pct = min(100, (elapsed_seconds / duration_seconds) * 100) if duration_seconds > 0 else 0

    # Phase colors
    phase_colors = {
        "NORMAL_OPS": "green",
        "WEATHER": "yellow",
        "IROPS": "red",
        "RECOVERY": "cyan",
    }
    phase_color = phase_colors.get(phase_name, "white")

    # Build status text
    text = Text()
    text.append("SIM: ", style="bold")
    text.append(f"{elapsed_hours}:{elapsed_mins:02d}:{elapsed_secs:02d}", style="cyan")
    text.append(f" / {total_hours}:{total_mins:02d}:00 ", style="dim")
    text.append(f"({progress_pct:.0f}%) ", style="dim")

    text.append("Phase: ", style="bold")
    text.append(f"{phase_name} ", style=phase_color)

    text.append("Scale: ", style="bold")
    text.append(f"{time_scale:.0f}x ", style="cyan")

    # Progress bar
    bar_width = 10
    filled = int((progress_pct / 100) * bar_width)
    text.append("█" * filled, style="green")
    text.append("░" * (bar_width - filled), style="dim")

    return text


# =============================================================================
# CONTROLLER STATUS PANEL
# =============================================================================

def create_controller_panel(controllers: list["ControllerAgent"]) -> Panel:
    """
    Create the controller status panel.

    Shows each controller position with aircraft count and workload bar.

    Args:
        controllers: List of controller agents

    Returns:
        Rich Panel with controller status
    """
    text = Text()

    for i, ctrl in enumerate(controllers):
        # Get tracked aircraft count
        tracked = len(ctrl.tracked_aircraft)
        max_ac = ctrl._max_aircraft if hasattr(ctrl, '_max_aircraft') else 20

        # Calculate workload ratio
        ratio = tracked / max_ac if max_ac > 0 else 0
        color = workload_to_color(ratio)

        # Position ID
        text.append(f"{ctrl.position_id:<8}", style="cyan")

        # Aircraft count
        text.append(f"{tracked:2}/{max_ac:<2} ", style="white")

        # Workload bar
        bar = make_progress_bar(ratio, width=8)
        text.append(bar, style=color)

        if i < len(controllers) - 1:
            text.append("\n")

    return Panel(
        text,
        title="Controller Status",
        border_style="cyan",
        padding=(0, 1),
    )


def create_controller_table(controllers: list["ControllerAgent"]) -> Table:
    """
    Create a table version of controller status.

    Args:
        controllers: List of controller agents

    Returns:
        Rich Table with controller status
    """
    table = Table(title="Controllers", show_lines=False, padding=(0, 1))

    table.add_column("Position", style="cyan", width=8)
    table.add_column("Count", justify="right", width=6)
    table.add_column("Load", width=10)

    for ctrl in controllers:
        tracked = len(ctrl.tracked_aircraft)
        max_ac = ctrl._max_aircraft if hasattr(ctrl, '_max_aircraft') else 20
        ratio = tracked / max_ac if max_ac > 0 else 0
        color = workload_to_color(ratio)

        bar = make_progress_bar(ratio, width=8)

        table.add_row(
            ctrl.position_id,
            f"{tracked}/{max_ac}",
            f"[{color}]{bar}[/{color}]",
        )

    return table


# =============================================================================
# CREW STATUS PANEL
# =============================================================================

def create_crew_panel(crew_scheduler: Optional["CrewScheduler"] = None) -> Panel:
    """
    Create the crew status panel.

    Shows crew counts by status and average FDP remaining.

    Args:
        crew_scheduler: Optional crew scheduler for live data

    Returns:
        Rich Panel with crew status
    """
    text = Text()

    if crew_scheduler:
        metrics = crew_scheduler.get_metrics()
        status_counts = metrics.get('status_counts', {})

        flying = status_counts.get('FLYING', 0)
        on_duty = status_counts.get('ON_DUTY', 0)
        resting = status_counts.get('RESTING', 0)

        # Calculate average FDP remaining
        all_crew = list(crew_scheduler.get_all_crew())
        on_duty_crew = [c for c in all_crew if c.status.name == 'ON_DUTY']
        avg_fdp = 0
        if on_duty_crew:
            avg_fdp = sum(c.fdp_remaining_minutes for c in on_duty_crew) / len(on_duty_crew)

        text.append("Flying:  ", style="bold")
        text.append(f"{flying:2}", style="green")
        text.append("  OnDuty: ", style="bold")
        text.append(f"{on_duty:2}", style="cyan")
        text.append("\n")

        text.append("Resting: ", style="bold")
        text.append(f"{resting:2}", style="dim")
        text.append("  FDP:    ", style="bold")
        text.append(f"{avg_fdp:.0f}m", style="yellow")
    else:
        text.append("No crew data", style="dim")

    return Panel(
        text,
        title="Crew Status",
        border_style="magenta",
        padding=(0, 1),
    )


# =============================================================================
# GROUND OPERATIONS PANEL
# =============================================================================

def create_ground_ops_panel(
    turnaround_manager: Optional["DemoTurnaroundManager"] = None,
    max_display: int = 15,
    show_by_airport: bool = True,
) -> Panel:
    """
    Create the ground operations panel.

    Shows active turnarounds with gate, aircraft, activity, and time remaining.
    Optionally groups operations by airport for better visibility.

    Args:
        turnaround_manager: Optional turnaround manager for live data
        max_display: Maximum number of operations to display
        show_by_airport: If True, group operations by airport

    Returns:
        Rich Panel with ground ops status
    """
    text = Text()

    if turnaround_manager:
        all_ops = turnaround_manager.get_active_operations()
        metrics = turnaround_manager.get_metrics()

        # Show progressive taxi status if any active
        prog_taxi_count = metrics.get('active_progressive_taxi', 0)
        if prog_taxi_count > 0:
            text.append("Progressive Taxi: ", style="bold yellow")
            text.append(f"{prog_taxi_count} active\n", style="yellow")
            text.append("─" * 42 + "\n", style="dim")

        if not all_ops:
            text.append("No active turnarounds", style="dim")
        else:
            # Summary line
            active = metrics.get('active', 0)
            completed = metrics.get('completed', 0)
            delayed = metrics.get('delayed', 0)

            text.append("Active: ", style="bold")
            text.append(f"{active}", style="green")
            text.append("  Done: ", style="bold")
            text.append(f"{completed}", style="cyan")
            if delayed > 0:
                text.append("  Delayed: ", style="bold")
                text.append(f"{delayed}", style="red")
            text.append("\n")
            text.append("─" * 42 + "\n", style="dim")

            if show_by_airport:
                # Group by airport (extract from gate prefix)
                by_airport: dict[str, list[dict]] = {}
                for op in all_ops:
                    gate = op.get('gate', '???')
                    # Extract airport code from gate (e.g., "JFK-B32" -> "JFK")
                    airport = gate.split('-')[0] if '-' in gate else gate[:3]
                    if airport not in by_airport:
                        by_airport[airport] = []
                    by_airport[airport].append(op)

                # Sort airports by number of operations (busiest first)
                sorted_airports = sorted(by_airport.keys(), key=lambda a: -len(by_airport[a]))

                displayed = 0
                for airport in sorted_airports:
                    if displayed >= max_display:
                        break

                    airport_ops = by_airport[airport]
                    # Airport header
                    text.append(f"{airport}", style="bold yellow")
                    text.append(f" ({len(airport_ops)})\n", style="dim")

                    # Show up to 3 ops per airport
                    for op in airport_ops[:3]:
                        if displayed >= max_display:
                            break

                        gate = op.get('gate', '?')
                        # Show just the gate part (e.g., "B32" from "JFK-B32")
                        gate_short = gate.split('-')[-1] if '-' in gate else gate
                        gate_short = gate_short[:5]

                        reg = op.get('registration', '?')[:7]
                        activity = op.get('activity', '?')[:12]
                        remaining = op.get('remaining_min', 0)
                        phase = op.get('phase', '')

                        # Color based on time remaining
                        time_style = "green"
                        if remaining <= 5:
                            time_style = "yellow"
                        if remaining <= 2:
                            time_style = "red bold"

                        # Phase indicator
                        phase_icon = ""
                        if "board" in activity.lower():
                            phase_icon = "+"
                        elif "fuel" in activity.lower():
                            phase_icon = "F"
                        elif "deplan" in activity.lower():
                            phase_icon = "-"
                        elif "cargo" in activity.lower():
                            phase_icon = "C"
                        elif "cater" in activity.lower():
                            phase_icon = "M"
                        elif "push" in activity.lower():
                            phase_icon = ">"

                        text.append(f"  {gate_short:<5}", style="cyan")
                        text.append(f" {reg:<7}", style="magenta")
                        text.append(f" {activity:<12}", style="white")
                        text.append(f" {remaining:2}m", style=time_style)
                        if phase_icon:
                            text.append(f" {phase_icon}", style="dim")
                        text.append("\n")
                        displayed += 1

                    # Show if more ops at this airport
                    if len(airport_ops) > 3:
                        text.append(f"    +{len(airport_ops) - 3} more\n", style="dim")

                # Show total remaining count
                remaining_count = len(all_ops) - displayed
                if remaining_count > 0:
                    text.append(f"... +{remaining_count} at other gates", style="dim")
            else:
                # Simple list view (original behavior)
                ops = all_ops[:max_display]
                text.append("Gate   Reg      Activity      Time\n", style="bold dim")
                text.append("─" * 42 + "\n", style="dim")

                for i, op in enumerate(ops):
                    gate = op.get('gate', '?')[:6]
                    reg = op.get('registration', '?')[:8]
                    activity = op.get('activity', '?')[:12]
                    remaining = op.get('remaining_min', 0)

                    # Color based on time remaining
                    time_style = "green"
                    if remaining <= 5:
                        time_style = "yellow"
                    if remaining <= 2:
                        time_style = "red bold"

                    text.append(f"{gate:<6} ", style="cyan")
                    text.append(f"{reg:<8} ", style="magenta")
                    text.append(f"{activity:<12} ", style="white")
                    text.append(f"{remaining:3}m", style=time_style)

                    if i < len(ops) - 1:
                        text.append("\n")

                # Show count if more ops exist
                if len(all_ops) > max_display:
                    text.append(f"\n... +{len(all_ops) - max_display} more", style="dim")
    else:
        text.append("No ground data available", style="dim")

    return Panel(
        text,
        title="Ground Operations",
        border_style="green",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# GROUND MOVEMENT PANEL (Taxiway, Pushback, De-icing per FAA 7110.65 3-7)
# =============================================================================


@dataclass
class GroundMovementData:
    """Data for ground movement operations panel.

    Per FAA 7110.65 Chapter 3-7 (Taxi and Ground Movement).
    """

    # Taxi clearances (3-7-3)
    active_taxi_departures: list[tuple[str, str, str]] = None  # (callsign, gate, runway)
    active_taxi_arrivals: list[tuple[str, str, str]] = None  # (callsign, runway, gate)
    pending_crossings: list[tuple[str, str]] = None  # (callsign, runway)

    # Runway crossing (3-7-2)
    crossing_queue_length: int = 0
    runway_crossing_clearances: int = 0

    # Pushback operations
    active_pushbacks: list[tuple[str, str, str, float]] = None  # (callsign, gate, phase, pct)
    tugs_available: int = 0
    tugs_total: int = 0
    pushback_queue: int = 0

    # De-icing (AC 120-60B)
    aircraft_deicing: list[tuple[str, str, float]] = None  # (callsign, fluid_type, holdover_min)
    deice_queue_length: int = 0
    deice_pads_available: int = 0
    deice_pads_total: int = 0

    # Hold-short status
    aircraft_holding_short: list[tuple[str, str]] = None  # (callsign, runway)

    # Hot spots (3-7-3)
    active_hot_spot_alerts: int = 0

    def __post_init__(self):
        if self.active_taxi_departures is None:
            self.active_taxi_departures = []
        if self.active_taxi_arrivals is None:
            self.active_taxi_arrivals = []
        if self.pending_crossings is None:
            self.pending_crossings = []
        if self.active_pushbacks is None:
            self.active_pushbacks = []
        if self.aircraft_deicing is None:
            self.aircraft_deicing = []
        if self.aircraft_holding_short is None:
            self.aircraft_holding_short = []


def create_ground_movement_panel(
    ground_data: Optional[GroundMovementData] = None,
) -> Panel:
    """Create ground movement operations panel.

    Displays real-time status of:
    - Taxi clearances (7110.65 3-7-3)
    - Runway crossings (7110.65 3-7-2)
    - Pushback operations with tug availability
    - De-icing with holdover time tracking (AC 120-60B)
    - Hold-short status

    Args:
        ground_data: Optional GroundMovementData with current status

    Returns:
        Rich Panel with ground movement status
    """
    text = Text()

    if ground_data:
        # Pushback section
        text.append("PUSHBACK ", style="bold yellow")
        if ground_data.tugs_total > 0:
            text.append(f"Tugs: {ground_data.tugs_available}/{ground_data.tugs_total}", style="cyan")
        if ground_data.pushback_queue > 0:
            text.append(f" Queue: {ground_data.pushback_queue}", style="yellow")
        text.append("\n")

        if ground_data.active_pushbacks:
            for cs, gate, phase, pct in ground_data.active_pushbacks[:3]:
                phase_short = phase[:8] if len(phase) > 8 else phase
                bar = make_progress_bar(pct / 100, 8)
                text.append(f"  {cs:<8} {gate:<5} {phase_short:<8} ", style="white")
                text.append(bar, style="green")
                text.append("\n")
        else:
            text.append("  No active pushbacks\n", style="dim")

        # Taxi section
        text.append("\nTAXI ", style="bold cyan")
        dep_count = len(ground_data.active_taxi_departures)
        arr_count = len(ground_data.active_taxi_arrivals)
        text.append(f"Dep: {dep_count}  Arr: {arr_count}", style="white")
        if ground_data.crossing_queue_length > 0:
            text.append(f"  X-ing: {ground_data.crossing_queue_length}", style="yellow")
        text.append("\n")

        # Show departures taxiing
        for cs, gate, rwy in ground_data.active_taxi_departures[:2]:
            text.append(f"  {cs:<8} {gate}→RWY {rwy}\n", style="green")

        # Show arrivals taxiing
        for cs, rwy, gate in ground_data.active_taxi_arrivals[:2]:
            text.append(f"  {cs:<8} RWY {rwy}→{gate}\n", style="cyan")

        # Hold-short
        if ground_data.aircraft_holding_short:
            text.append("\nHOLD SHORT ", style="bold red")
            text.append(f"({len(ground_data.aircraft_holding_short)})\n", style="red")
            for cs, rwy in ground_data.aircraft_holding_short[:2]:
                text.append(f"  {cs:<8} at RWY {rwy}\n", style="yellow")

        # De-icing section
        if ground_data.deice_pads_total > 0 or ground_data.aircraft_deicing:
            text.append("\nDE-ICE ", style="bold magenta")
            text.append(f"Pads: {ground_data.deice_pads_available}/{ground_data.deice_pads_total}", style="cyan")
            if ground_data.deice_queue_length > 0:
                text.append(f" Queue: {ground_data.deice_queue_length}", style="yellow")
            text.append("\n")

            for cs, fluid, holdover in ground_data.aircraft_deicing[:2]:
                hot_style = "green" if holdover > 15 else "yellow" if holdover > 5 else "red"
                text.append(f"  {cs:<8} {fluid:<6} HOT: ", style="white")
                text.append(f"{holdover:.0f}m", style=hot_style)
                text.append("\n")

        # Hot spot alerts
        if ground_data.active_hot_spot_alerts > 0:
            text.append("\n", style="white")
            text.append(f"HOT SPOT ALERTS: {ground_data.active_hot_spot_alerts}", style="bold red")

    else:
        text.append("No ground movement data", style="dim")

    return Panel(
        text,
        title="Ground Movement (3-7)",
        border_style="yellow",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# FUEL STATUS PANEL (14 CFR 91.167, AIM 5-5-15)
# =============================================================================


@dataclass
class FuelStatusData:
    """Data for fuel status panel.

    Per 14 CFR 91.167 and AIM 5-5-15.
    """

    # Aircraft fuel states (callsign, fuel_lbs, endurance_min, status)
    aircraft_fuel: list[tuple[str, float, float, str]] = None

    # Emergency tracking
    minimum_fuel_advisories: list[tuple[str, float]] = None  # (callsign, minutes)
    fuel_emergencies: list[tuple[str, float, int]] = None  # (callsign, minutes, souls)

    # Fleet summary
    low_fuel_count: int = 0  # Below 20% reserve margin
    avg_fuel_percent: float = 100.0
    total_aircraft: int = 0

    def __post_init__(self):
        if self.aircraft_fuel is None:
            self.aircraft_fuel = []
        if self.minimum_fuel_advisories is None:
            self.minimum_fuel_advisories = []
        if self.fuel_emergencies is None:
            self.fuel_emergencies = []


def create_fuel_panel(
    fuel_data: Optional[FuelStatusData] = None,
) -> Panel:
    """Create fuel status panel.

    Displays:
    - Fuel emergencies (MAYDAY FUEL) per AIM 5-5-15
    - Minimum fuel advisories
    - Aircraft with low fuel state
    - Fleet fuel summary

    Args:
        fuel_data: Optional FuelStatusData with current status

    Returns:
        Rich Panel with fuel status
    """
    text = Text()

    if fuel_data:
        # Emergencies first (highest priority)
        if fuel_data.fuel_emergencies:
            text.append("FUEL EMERGENCIES\n", style="bold red blink")
            for callsign, minutes, souls in fuel_data.fuel_emergencies:
                text.append(f"  MAYDAY {callsign} ", style="bold red")
                text.append(f"{minutes:.0f}min ", style="red")
                if souls:
                    text.append(f"SOB:{souls}\n", style="red")
                else:
                    text.append("\n")
            text.append("\n")

        # Minimum fuel advisories
        if fuel_data.minimum_fuel_advisories:
            text.append("MINIMUM FUEL ", style="bold yellow")
            text.append(f"({len(fuel_data.minimum_fuel_advisories)})\n", style="yellow")
            for callsign, minutes in fuel_data.minimum_fuel_advisories[:3]:
                text.append(f"  {callsign:<8} ", style="yellow")
                text.append(f"{minutes:.0f} min\n", style="white")
            if len(fuel_data.minimum_fuel_advisories) > 3:
                text.append(f"  +{len(fuel_data.minimum_fuel_advisories) - 3} more\n", style="dim")
            text.append("\n")

        # Low fuel aircraft
        if fuel_data.low_fuel_count > 0:
            text.append("LOW FUEL ", style="bold")
            text.append(f"{fuel_data.low_fuel_count} aircraft\n", style="yellow")

        # Fleet summary
        text.append("FLEET ", style="bold cyan")
        if fuel_data.total_aircraft > 0:
            text.append(f"{fuel_data.total_aircraft} tracked\n", style="white")

            # Average fuel bar
            avg_pct = fuel_data.avg_fuel_percent
            bar_color = "green" if avg_pct > 50 else "yellow" if avg_pct > 25 else "red"
            bar = make_progress_bar(avg_pct / 100, 15)
            text.append("  Avg: ", style="dim")
            text.append(bar, style=bar_color)
            text.append(f" {avg_pct:.0f}%\n", style=bar_color)

        # Top aircraft by fuel concern
        if fuel_data.aircraft_fuel:
            text.append("\nMONITORED\n", style="bold dim")
            # Sort by endurance (lowest first)
            sorted_fuel = sorted(fuel_data.aircraft_fuel, key=lambda x: x[2])[:4]
            for callsign, fuel_lbs, endurance, status in sorted_fuel:
                status_style = "green"
                if status == "MINIMUM":
                    status_style = "yellow"
                elif status == "EMERGENCY":
                    status_style = "red"
                elif status == "MONITOR":
                    status_style = "yellow dim"

                text.append(f"  {callsign:<8} ", style="white")
                text.append(f"{endurance:3.0f}m ", style=status_style)
                text.append(f"{fuel_lbs/1000:5.1f}k\n", style="dim")

    else:
        text.append("No fuel data available", style="dim")

    return Panel(
        text,
        title="Fuel Status (91.167)",
        border_style="cyan",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# ARRIVAL MANAGEMENT PANEL (TBFM Sequencing)
# =============================================================================


@dataclass
class ArrivalManagementData:
    """Data for arrival management panel.

    Per FAA TBFM and 7110.65 arrival sequencing.
    """

    # Arrival sequence (callsign, eta, eat, delay_min, status)
    arrival_sequence: list[tuple[str, str, str, float, str]] = None

    # Meter fixes (fix_id, rate, demand, avg_delay)
    meter_fixes: list[tuple[str, int, int, float]] = None

    # Holdings (callsign, fix, expected_time)
    aircraft_holding: list[tuple[str, str, str]] = None

    # Rate reductions
    rate_reduction_percent: float = 0.0
    normal_rate: int = 0
    current_rate: int = 0

    # Statistics
    total_sequenced: int = 0
    avg_delay_minutes: float = 0.0
    max_delay_minutes: float = 0.0
    slots_available: int = 0
    slots_allocated: int = 0

    # AFP/DSP status
    afp_active: bool = False
    afp_name: str = ""
    dsp_active: bool = False
    dsp_departures_sequenced: int = 0

    def __post_init__(self):
        if self.arrival_sequence is None:
            self.arrival_sequence = []
        if self.meter_fixes is None:
            self.meter_fixes = []
        if self.aircraft_holding is None:
            self.aircraft_holding = []


def create_arrival_panel(
    arrival_data: Optional[ArrivalManagementData] = None,
) -> Panel:
    """Create arrival management panel.

    Displays TBFM-style arrival sequencing:
    - Arrival sequence with ETA/EAT and delays
    - Meter fix status and rates
    - Aircraft in holding
    - Rate reduction status
    - AFP/DSP coordination

    Args:
        arrival_data: Optional ArrivalManagementData with current status

    Returns:
        Rich Panel with arrival management status
    """
    text = Text()

    if arrival_data:
        # AFP status (if active)
        if arrival_data.afp_active:
            text.append("AFP: ", style="bold yellow")
            text.append(f"{arrival_data.afp_name}\n", style="yellow")

        # Rate status
        if arrival_data.rate_reduction_percent > 0:
            text.append("RATE: ", style="bold cyan")
            rate_color = "yellow" if arrival_data.rate_reduction_percent < 30 else "red"
            text.append(f"{arrival_data.current_rate}/{arrival_data.normal_rate} ", style=rate_color)
            text.append(f"(-{arrival_data.rate_reduction_percent:.0f}%)\n", style=rate_color)
        else:
            text.append("Rate: ", style="bold cyan")
            text.append("Normal\n", style="green")

        # Meter fixes
        if arrival_data.meter_fixes:
            text.append("\nMETER FIXES\n", style="bold dim")
            for fix_id, rate, demand, avg_delay in arrival_data.meter_fixes[:3]:
                demand_color = "green" if demand <= rate else "yellow" if demand <= rate * 1.2 else "red"
                text.append(f"  {fix_id:<6}", style="cyan")
                text.append(f" {demand}/{rate} ", style=demand_color)
                if avg_delay > 0:
                    text.append(f"+{avg_delay:.0f}m\n", style="yellow")
                else:
                    text.append("0m\n", style="dim")

        # Arrival sequence
        if arrival_data.arrival_sequence:
            text.append("\nSEQUENCE ", style="bold")
            text.append(f"({len(arrival_data.arrival_sequence)})\n", style="dim")
            for callsign, eta, eat, delay, status in arrival_data.arrival_sequence[:5]:
                status_style = "green"
                if status == "HOLDING":
                    status_style = "yellow"
                elif status == "DELAYED":
                    status_style = "yellow"
                elif status == "FROZEN":
                    status_style = "cyan"

                text.append(f"  {callsign:<8}", style="white")
                text.append(f" {eat} ", style=status_style)
                if delay > 0:
                    text.append(f"+{delay:.0f}m ", style="yellow")
                text.append(f"[{status[:3]}]\n", style="dim")

            if len(arrival_data.arrival_sequence) > 5:
                text.append(f"  +{len(arrival_data.arrival_sequence) - 5} more\n", style="dim")

        # Holdings
        if arrival_data.aircraft_holding:
            text.append("\nHOLDING ", style="bold yellow")
            text.append(f"({len(arrival_data.aircraft_holding)})\n", style="yellow")
            for callsign, fix, exp_time in arrival_data.aircraft_holding[:3]:
                text.append(f"  {callsign} @ {fix} ", style="yellow")
                text.append(f"EFC {exp_time}\n", style="dim")

        # DSP status
        if arrival_data.dsp_active:
            text.append("\nDSP: ", style="bold magenta")
            text.append(f"{arrival_data.dsp_departures_sequenced} sequenced\n", style="magenta")

        # Summary statistics
        text.append("\n─" * 14 + "\n", style="dim")
        text.append("Avg Delay: ", style="dim")
        delay_color = "green" if arrival_data.avg_delay_minutes < 10 else "yellow" if arrival_data.avg_delay_minutes < 30 else "red"
        text.append(f"{arrival_data.avg_delay_minutes:.0f}m ", style=delay_color)

        if arrival_data.slots_allocated > 0:
            utilization = (arrival_data.slots_allocated / max(1, arrival_data.slots_available + arrival_data.slots_allocated)) * 100
            text.append(f"Util: {utilization:.0f}%", style="dim")

    else:
        text.append("TBFM Monitoring\n", style="bold cyan")
        text.append("No active sequencing\n", style="dim")
        text.append("Arrivals: normal flow\n", style="green dim")

    return Panel(
        text,
        title="Arrival Mgmt (TBFM)",
        border_style="blue",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# CONGESTION STATUS PANEL (FAA 7110.65 5-4)
# =============================================================================


@dataclass
class CongestionStatusData:
    """Data for congestion monitoring panel.

    Per FAA 7110.65 Chapter 5-4 Traffic Management.
    """

    # Airport congestion (icao, level, utilization%, queue_depth, delay_min)
    airports: list[tuple[str, str, float, int, float]] = None

    # Runway congestion (runway, dep_queue, arr_queue, utilization%)
    runways: list[tuple[str, int, int, float]] = None

    # Network metrics
    total_airborne: int = 0
    total_ground: int = 0
    total_holding: int = 0
    airports_at_capacity: int = 0
    airports_ground_stopped: int = 0

    # Flow control status
    ground_stops: list[tuple[str, str]] = None  # (icao, reason)
    gdp_active: list[tuple[str, int]] = None  # (icao, delay_minutes)
    mit_active: list[tuple[str, str, int]] = None  # (origin, dest, miles)

    # Delay metrics
    system_avg_delay_min: float = 0.0
    most_congested: Optional[str] = None

    def __post_init__(self):
        if self.airports is None:
            self.airports = []
        if self.runways is None:
            self.runways = []
        if self.ground_stops is None:
            self.ground_stops = []
        if self.gdp_active is None:
            self.gdp_active = []
        if self.mit_active is None:
            self.mit_active = []


def create_congestion_panel(
    congestion_data: Optional[CongestionStatusData] = None,
) -> Panel:
    """Create congestion monitoring panel.

    Displays:
    - Airport congestion levels with queue depths
    - Runway utilization and queues
    - Active flow control programs (GS, GDP, MIT)
    - Network-wide metrics
    - System delay trends

    Per FAA 7110.65 5-4 Traffic Management.

    Args:
        congestion_data: Optional CongestionStatusData with current status

    Returns:
        Rich Panel with congestion monitoring status
    """
    text = Text()

    if congestion_data:
        # Ground stops (highest priority)
        if congestion_data.ground_stops:
            text.append("GROUND STOP\n", style="bold red blink")
            for icao, reason in congestion_data.ground_stops[:3]:
                text.append(f"  {icao}: ", style="red")
                text.append(f"{reason}\n", style="white")
            text.append("\n")

        # GDP active
        if congestion_data.gdp_active:
            text.append("GDP ACTIVE ", style="bold yellow")
            text.append(f"({len(congestion_data.gdp_active)})\n", style="yellow")
            for icao, delay_min in congestion_data.gdp_active[:3]:
                text.append(f"  {icao}: ", style="yellow")
                text.append(f"+{delay_min}min\n", style="white")
            text.append("\n")

        # Miles-in-trail
        if congestion_data.mit_active:
            text.append("MIT ", style="bold cyan")
            text.append(f"({len(congestion_data.mit_active)})\n", style="cyan")
            for origin, dest, miles in congestion_data.mit_active[:2]:
                text.append(f"  {origin}→{dest}: ", style="cyan")
                text.append(f"{miles}mi\n", style="white")
            text.append("\n")

        # Airport congestion levels
        if congestion_data.airports:
            text.append("AIRPORT STATUS\n", style="bold")
            for icao, level, util, queue, delay in congestion_data.airports[:4]:
                # Color based on level
                level_colors = {
                    "GREEN": "green",
                    "YELLOW": "yellow",
                    "ORANGE": "bright_yellow",
                    "RED": "red",
                    "GROUND_STOP": "red blink",
                }
                color = level_colors.get(level, "white")

                text.append(f"  {icao} ", style="white")
                text.append(f"[{level[:3]}] ", style=color)
                text.append(f"{util:.0f}% ", style=color)

                # Queue indicator
                if queue > 0:
                    q_color = "green" if queue < 5 else "yellow" if queue < 10 else "red"
                    text.append(f"Q:{queue} ", style=q_color)

                # Delay indicator
                if delay > 0:
                    d_color = "green" if delay < 10 else "yellow" if delay < 30 else "red"
                    text.append(f"+{delay:.0f}m", style=d_color)
                text.append("\n")
            text.append("\n")

        # Runway queues
        if congestion_data.runways:
            text.append("RUNWAY QUEUES\n", style="bold dim")
            for runway, dep_q, arr_q, util in congestion_data.runways[:4]:
                text.append(f"  {runway}: ", style="cyan")
                text.append(f"D:{dep_q} ", style="green" if dep_q < 3 else "yellow" if dep_q < 6 else "red")
                text.append(f"A:{arr_q} ", style="blue" if arr_q < 3 else "yellow" if arr_q < 6 else "red")
                util_color = "green" if util < 70 else "yellow" if util < 90 else "red"
                text.append(f"({util:.0f}%)\n", style=util_color)
            text.append("\n")

        # Network summary
        text.append("─" * 28 + "\n", style="dim")
        text.append("Network: ", style="bold dim")
        text.append(f"Air:{congestion_data.total_airborne} ", style="cyan")
        text.append(f"Gnd:{congestion_data.total_ground} ", style="green")
        if congestion_data.total_holding > 0:
            text.append(f"Hold:{congestion_data.total_holding} ", style="yellow")
        text.append("\n")

        # Capacity status
        if congestion_data.airports_at_capacity > 0 or congestion_data.airports_ground_stopped > 0:
            text.append("Capacity: ", style="bold dim")
            if congestion_data.airports_ground_stopped > 0:
                text.append(f"{congestion_data.airports_ground_stopped} GS ", style="red")
            if congestion_data.airports_at_capacity > 0:
                text.append(f"{congestion_data.airports_at_capacity} @cap", style="yellow")
            text.append("\n")

        # System delay
        if congestion_data.system_avg_delay_min > 0:
            delay_color = "green" if congestion_data.system_avg_delay_min < 10 else "yellow" if congestion_data.system_avg_delay_min < 30 else "red"
            text.append("Sys Delay: ", style="dim")
            text.append(f"{congestion_data.system_avg_delay_min:.0f}min avg\n", style=delay_color)

    else:
        text.append("CONGESTION MONITOR\n", style="bold cyan")
        text.append("System nominal\n", style="dim green")
        text.append("No flow control active\n", style="dim")

    return Panel(
        text,
        title="Congestion (5-4)",
        border_style="magenta",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# METRICS BAR
# =============================================================================

@dataclass
class MetricsSnapshot:
    """Snapshot of key metrics for display."""

    aircraft_count: int = 0
    departures: int = 0
    arrivals: int = 0
    overflights: int = 0
    ground: int = 0
    holding: int = 0
    emergency: bool = False
    conflicts: int = 0
    tcas_events: int = 0
    events_processed: int = 0
    traffic_history: list[int] = None

    def __post_init__(self):
        if self.traffic_history is None:
            self.traffic_history = []


def create_metrics_bar(metrics: MetricsSnapshot) -> Text:
    """
    Create the bottom metrics bar.

    Shows key metrics with optional sparkline.

    Args:
        metrics: Snapshot of current metrics

    Returns:
        Rich Text for the metrics bar
    """
    text = Text()

    # Aircraft count
    text.append("Aircraft: ", style="bold")
    text.append(f"{metrics.aircraft_count} ", style="cyan")

    text.append("| Deps: ", style="dim")
    text.append(f"{metrics.departures} ", style="green")

    text.append("| Arrs: ", style="dim")
    text.append(f"{metrics.arrivals} ", style="yellow")

    text.append("| Conflicts: ", style="dim")
    if metrics.conflicts > 0:
        text.append(f"{metrics.conflicts} ", style="red")
    else:
        text.append("0 ", style="green")

    text.append("| TCAS: ", style="dim")
    if metrics.tcas_events > 0:
        text.append(f"{metrics.tcas_events} ", style="yellow")
    else:
        text.append("0 ", style="dim")

    # Emergency indicator
    if metrics.emergency:
        text.append("| ", style="dim")
        text.append("EMERGENCY", style="bold red blink")

    # Sparkline for traffic history
    if metrics.traffic_history and len(metrics.traffic_history) > 1:
        text.append(" | ", style="dim")
        sparkline = make_sparkline(metrics.traffic_history, width=12)
        text.append(sparkline, style="blue")

    return text


def create_metrics_panel(metrics: MetricsSnapshot) -> Panel:
    """
    Create the metrics bar as a panel.

    Args:
        metrics: Snapshot of current metrics

    Returns:
        Rich Panel with metrics
    """
    return Panel(
        create_metrics_bar(metrics),
        border_style="blue",
        padding=(0, 1),
    )


# =============================================================================
# VALIDATION PANEL
# =============================================================================

def create_validation_panel(validation: Optional[Any] = None) -> Panel:
    """
    Create validation metrics panel.

    Args:
        validation: Optional ValidationCollector for live data

    Returns:
        Rich Panel with validation metrics
    """
    text = Text()

    if validation and hasattr(validation, 'metrics'):
        metrics = validation.metrics

        # Pilot metrics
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

        text.append("Pilot Performance\n", style="bold")
        text.append(f"  Compliance: {avg_compliance:.0%}\n", style="green" if avg_compliance > 0.95 else "yellow")
        text.append(f"  Readback:   {avg_readback:.0%}\n", style="green" if avg_readback > 0.95 else "yellow")

        # Controller metrics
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

        text.append("\nController\n", style="bold")
        text.append(f"  Clearances: {total_clearances}\n")
        text.append(f"  Avg Load:   {avg_workload:.2f}\n")

        # Safety
        safety = metrics.safety
        text.append("\nSafety\n", style="bold")
        text.append(f"  Conflicts: {sum(safety.conflicts_by_severity.values())}\n")
        text.append(f"  TCAS RAs:  {safety.tcas_ras_total}")
    else:
        text.append("No validation data", style="dim")

    return Panel(
        text,
        title="Validation",
        border_style="green",
        padding=(0, 1),
    )


# =============================================================================
# COMBINED SIDE PANEL
# =============================================================================

def create_side_panels(
    controllers: list["ControllerAgent"],
    crew_scheduler: Optional["CrewScheduler"] = None,
    turnaround_manager: Optional["DemoTurnaroundManager"] = None,
    validation: Optional[Any] = None,
    runway_ops: Optional[RunwayOpsData] = None,
    compliance_ops: Optional["ComplianceOpsData"] = None,
    ground_movement: Optional[GroundMovementData] = None,
    fuel_status: Optional[FuelStatusData] = None,
    arrival_management: Optional[ArrivalManagementData] = None,
    runway_safety: Optional[RunwaySafetyData] = None,
    surveillance: Optional[SurveillanceData] = None,
    voice_comm: Optional[VoiceCommData] = None,
) -> Layout:
    """
    Create the combined side panels layout.

    Stacks controller, crew, ground ops, ground movement, fuel status,
    arrival management, runway safety, surveillance, voice communications,
    FAA compliance, runway ops, and compliance operations panels.

    Args:
        controllers: List of controller agents
        crew_scheduler: Optional crew scheduler
        turnaround_manager: Optional turnaround manager
        validation: Optional validation collector for FAA compliance
        runway_ops: Optional runway operations data
        compliance_ops: Optional extended compliance operations data
        ground_movement: Optional ground movement data (taxiway/pushback/deicing)
        fuel_status: Optional fuel status data (14 CFR 91.167)
        arrival_management: Optional arrival management data (TBFM)
        runway_safety: Optional runway safety data (RIMCAS/ASDE-X/Hotspot)
        surveillance: Optional surveillance data (ADS-B/Radar/MLAT)
        voice_comm: Optional voice communications data

    Returns:
        Rich Layout containing all side panels
    """
    layout = Layout()

    # Use fixed sizes to prevent jumping
    layout.split_column(
        Layout(create_controller_panel(controllers), name="controllers", size=6),
        Layout(create_crew_panel(crew_scheduler), name="crew", size=4),
        Layout(create_ground_ops_panel(turnaround_manager), name="ground", size=8),
        Layout(create_ground_movement_panel(ground_movement), name="ground_movement", size=10),
        Layout(create_fuel_panel(fuel_status), name="fuel", size=10),
        Layout(create_arrival_panel(arrival_management), name="arrival", size=12),
        Layout(create_runway_safety_panel(runway_safety), name="runway_safety", size=12),
        Layout(create_surveillance_panel(surveillance), name="surveillance", size=12),
        Layout(create_voice_comm_panel(voice_comm), name="voice_comm", size=12),
        Layout(create_runway_ops_panel(runway_ops), name="runway_ops", size=10),
        Layout(create_compliance_ops_panel(compliance_ops), name="compliance_ops", size=10),
        Layout(create_faa_compliance_panel(validation), name="faa", size=8),
    )

    return layout


# =============================================================================
# EMERGENCY COMMUNICATIONS PANEL
# =============================================================================

@dataclass
class EmergencyComm:
    """A single emergency communication entry."""
    timestamp: str
    sender: str  # "PILOT" or "ATC"
    callsign: str
    message: str
    frequency: str = "121.5"  # Emergency frequency


# =============================================================================
# FAA COMPLIANCE PANEL
# =============================================================================


def create_faa_compliance_panel(validation: Optional[Any] = None) -> Panel:
    """
    Create FAA 7110.65 compliance metrics panel.

    Shows compliance scores for key FAA regulatory requirements:
    - Readback accuracy (2-1-20)
    - CRAFT clearance compliance (3-1-2)
    - Speed limit compliance (FAR 91.117)
    - Separation standards
    - Emergency procedures

    Args:
        validation: Optional ValidationCollector for live data

    Returns:
        Rich Panel with FAA compliance metrics
    """
    text = Text()

    if validation and hasattr(validation, 'metrics') and hasattr(validation.metrics, 'faa_compliance'):
        faa = validation.metrics.faa_compliance

        # Overall compliance score
        score = faa.overall_compliance_score
        score_color = "green" if score >= 0.95 else "yellow" if score >= 0.85 else "red"
        text.append("Overall: ", style="bold")
        text.append(f"{score:.0%}\n", style=f"bold {score_color}")

        # Readback accuracy
        if faa.readbacks_validated > 0:
            rb_color = "green" if faa.readback_accuracy >= 0.95 else "yellow"
            text.append("Readback:  ", style="dim")
            text.append(f"{faa.readback_accuracy:.0%}", style=rb_color)
            text.append(f" ({faa.readbacks_correct}/{faa.readbacks_validated})\n", style="dim")

        # CRAFT compliance
        if faa.craft_clearances_issued > 0:
            craft_color = "green" if faa.craft_compliance_rate >= 0.95 else "yellow"
            text.append("CRAFT:     ", style="dim")
            text.append(f"{faa.craft_compliance_rate:.0%}", style=craft_color)
            text.append(f" ({faa.craft_clearances_complete}/{faa.craft_clearances_issued})\n", style="dim")

        # Speed compliance
        if faa.speed_validations > 0:
            spd_color = "green" if faa.speed_violations == 0 else "red"
            text.append("Speed:     ", style="dim")
            text.append(f"{faa.speed_compliance_rate:.0%}", style=spd_color)
            if faa.speed_violations > 0:
                text.append(f" ({faa.speed_violations} violations)\n", style="red")
            else:
                text.append("\n")

        # Separation
        if faa.separation_checks > 0:
            total_violations = faa.rvsm_violations + faa.diagonal_separation_violations + faa.rvr_separation_violations
            sep_color = "green" if total_violations == 0 else "red"
            text.append("Separation: ", style="dim")
            text.append(f"{faa.separation_checks} checks", style=sep_color)
            if total_violations > 0:
                text.append(f" ({total_violations} violations)\n", style="red")
            else:
                text.append("\n")

        # Emergency events
        total_emergencies = faa.lost_comms_events + faa.medical_emergencies + faa.fuel_emergencies
        if total_emergencies > 0:
            text.append("─" * 20 + "\n", style="dim")
            text.append("Emergencies:\n", style="bold yellow")
            if faa.lost_comms_events > 0:
                text.append(f"  Lost Comms: {faa.lost_comms_events}\n", style="yellow")
            if faa.medical_emergencies > 0:
                text.append(f"  Medical:    {faa.medical_emergencies}\n", style="yellow")
            if faa.fuel_emergencies > 0:
                text.append(f"  Fuel:       {faa.fuel_emergencies}\n", style="red")

        # Weather transitions
        if faa.vmc_to_imc_transitions > 0 or faa.special_vfr_clearances > 0:
            text.append("Weather:\n", style="bold")
            if faa.vmc_to_imc_transitions > 0:
                text.append(f"  VMC→IMC:    {faa.vmc_to_imc_transitions}\n", style="dim")
            if faa.special_vfr_clearances > 0:
                text.append(f"  SVFR:       {faa.special_vfr_clearances}\n", style="dim")

    else:
        text.append("No FAA compliance data\n", style="dim")
        text.append("(Tracking enabled)\n", style="dim")

    return Panel(
        text,
        title="FAA 7110.65 Compliance",
        border_style="blue",
        padding=(0, 1),
    )


# =============================================================================
# RUNWAY OPERATIONS PANEL (FAA 7110.65 Takeoff/Landing Compliance)
# =============================================================================


@dataclass
class RunwayOpsData:
    """Data for runway operations panel."""

    # Runway occupancy (3-10-3)
    occupied_runways: list[tuple[str, str, float]] = None  # (runway, callsign, seconds)
    extended_alerts: int = 0

    # LUAW tracking (3-9-4)
    active_luaw: list[tuple[str, str, str, float]] = None  # (runway, callsign, status, remaining)
    luaw_compliance_rate: float = 100.0

    # Wake turbulence on final (7-4-4)
    aircraft_on_final: list[tuple[str, str, float]] = None  # (runway, callsign, distance_nm)
    wake_advisories: int = 0
    wake_violations: int = 0

    # Immediate takeoff (3-9-5)
    pending_immediates: list[tuple[str, str, float]] = None  # (callsign, runway, remaining_sec)
    immediate_compliance_rate: float = 100.0

    # Simultaneous ops (3-10-4)
    active_simul_ops: int = 0
    simul_safety_rate: float = 100.0

    # Pattern work (3-10-8)
    active_patterns: list[tuple[str, str, str]] = None  # (callsign, runway, type)

    # RRS (3-10-6)
    active_rrs: int = 0
    rrs_safety_rate: float = 100.0

    # Wind shear (3-1-8b)
    active_wind_shear_alerts: list[tuple[str, str, int]] = None  # (runway, type, gain_loss_kts)

    def __post_init__(self):
        if self.occupied_runways is None:
            self.occupied_runways = []
        if self.active_luaw is None:
            self.active_luaw = []
        if self.aircraft_on_final is None:
            self.aircraft_on_final = []
        if self.pending_immediates is None:
            self.pending_immediates = []
        if self.active_patterns is None:
            self.active_patterns = []
        if self.active_wind_shear_alerts is None:
            self.active_wind_shear_alerts = []


def create_runway_ops_panel(
    runway_data: Optional[RunwayOpsData] = None,
) -> Panel:
    """
    Create the runway operations panel showing FAA 7110.65 compliance.

    Displays real-time status of:
    - Runway occupancy tracking (3-10-3)
    - LUAW 90-second limits (3-9-4)
    - Wake turbulence on final (7-4-4)
    - Immediate takeoff instructions (3-9-5)
    - Simultaneous operations (3-10-4)
    - Pattern work (3-10-8)
    - Reduced runway separation (3-10-6)
    - Wind shear alerts (3-1-8b)

    Args:
        runway_data: Optional RunwayOpsData with current status

    Returns:
        Rich Panel with runway operations status
    """
    text = Text()

    if runway_data is None:
        runway_data = RunwayOpsData()

    # Wind Shear Alerts (highest priority)
    if runway_data.active_wind_shear_alerts:
        text.append("⚠ WIND SHEAR\n", style="bold red blink")
        for runway, alert_type, gain_loss in runway_data.active_wind_shear_alerts[:2]:
            text.append(f"  {runway}: ", style="red")
            text.append(f"{alert_type} ", style="bold red")
            text.append(f"±{gain_loss}kt\n", style="red")
        text.append("─" * 28 + "\n", style="dim")

    # Runway Occupancy (3-10-3)
    if runway_data.occupied_runways:
        text.append("Runway Occupancy ", style="bold cyan")
        if runway_data.extended_alerts > 0:
            text.append(f"({runway_data.extended_alerts} extended)", style="red")
        text.append("\n")
        for runway, callsign, seconds in runway_data.occupied_runways[:3]:
            sec_style = "green" if seconds < 60 else "yellow" if seconds < 90 else "red"
            text.append(f"  {runway}: ", style="cyan")
            text.append(f"{callsign} ", style="white")
            text.append(f"{seconds:.0f}s\n", style=sec_style)
    else:
        text.append("Runways: ", style="bold cyan")
        text.append("Clear\n", style="green")

    # LUAW Status (3-9-4)
    if runway_data.active_luaw:
        text.append("LUAW ", style="bold yellow")
        luaw_color = "green" if runway_data.luaw_compliance_rate >= 95 else "yellow" if runway_data.luaw_compliance_rate >= 80 else "red"
        text.append(f"({runway_data.luaw_compliance_rate:.0f}%)\n", style=luaw_color)
        for runway, callsign, status, remaining in runway_data.active_luaw[:2]:
            status_style = "green" if status == "NORMAL" else "yellow" if status == "WARNING" else "red"
            text.append(f"  {runway}: ", style="yellow")
            text.append(f"{callsign} ", style="white")
            text.append(f"[{status}] ", style=status_style)
            text.append(f"{remaining:.0f}s\n", style="dim")

    # Immediate Takeoff (3-9-5)
    if runway_data.pending_immediates:
        text.append("IMMEDIATE ", style="bold magenta")
        imm_color = "green" if runway_data.immediate_compliance_rate >= 95 else "yellow"
        text.append(f"({runway_data.immediate_compliance_rate:.0f}%)\n", style=imm_color)
        for callsign, runway, remaining in runway_data.pending_immediates[:2]:
            rem_style = "green" if remaining > 10 else "yellow" if remaining > 5 else "red"
            text.append(f"  {runway}: ", style="magenta")
            text.append(f"{callsign} ", style="white")
            text.append(f"{remaining:.0f}s left\n", style=rem_style)

    # Wake on Final (7-4-4)
    if runway_data.aircraft_on_final:
        text.append("Final Approach ", style="bold blue")
        text.append(f"({len(runway_data.aircraft_on_final)})\n", style="dim")
        if runway_data.wake_violations > 0:
            text.append(f"  ⚠ {runway_data.wake_violations} wake violations\n", style="red")
        if runway_data.wake_advisories > 0:
            text.append(f"  {runway_data.wake_advisories} advisories issued\n", style="dim")

    # Simultaneous Operations (3-10-4)
    if runway_data.active_simul_ops > 0:
        sim_color = "green" if runway_data.simul_safety_rate >= 99 else "yellow" if runway_data.simul_safety_rate >= 95 else "red"
        text.append("Simul Ops: ", style="bold")
        text.append(f"{runway_data.active_simul_ops} ", style="cyan")
        text.append(f"({runway_data.simul_safety_rate:.0f}% safe)\n", style=sim_color)

    # Pattern Work (3-10-8)
    if runway_data.active_patterns:
        text.append("Pattern: ", style="bold")
        for callsign, runway, pattern_type in runway_data.active_patterns[:2]:
            abbrev = {"TOUCH_AND_GO": "T&G", "STOP_AND_GO": "S&G", "LOW_APPROACH": "LA", "OPTION": "OPT"}
            text.append(f"{callsign} ", style="white")
            text.append(f"{abbrev.get(pattern_type, pattern_type[:3])} ", style="dim")
        text.append("\n")

    # RRS (3-10-6)
    if runway_data.active_rrs > 0:
        rrs_color = "green" if runway_data.rrs_safety_rate >= 99 else "yellow"
        text.append("RRS Active: ", style="bold")
        text.append(f"{runway_data.active_rrs} ", style=rrs_color)
        text.append(f"({runway_data.rrs_safety_rate:.0f}%)\n", style="dim")

    # If nothing is happening, show idle status
    if not any([
        runway_data.occupied_runways,
        runway_data.active_luaw,
        runway_data.pending_immediates,
        runway_data.aircraft_on_final,
        runway_data.active_simul_ops,
        runway_data.active_patterns,
        runway_data.active_rrs,
        runway_data.active_wind_shear_alerts,
    ]):
        text.append("All systems nominal\n", style="dim green")
        text.append("Monitoring active\n", style="dim")

    return Panel(
        text,
        title="Runway Ops (7110.65)",
        border_style="cyan",
        padding=(0, 1),
    )


def create_emergency_comms_panel(
    comms: list[EmergencyComm],
    max_display: int = 8,
) -> Panel:
    """
    Create the emergency communications panel.

    Shows radio communications between emergency aircraft and ATC.

    Args:
        comms: List of EmergencyComm entries
        max_display: Maximum number of messages to display

    Returns:
        Rich Panel with emergency communications
    """
    text = Text()

    if not comms:
        text.append("No emergency communications", style="dim")
    else:
        # Show most recent communications
        recent_comms = comms[-max_display:]

        for comm in recent_comms:
            # Timestamp
            text.append(f"{comm.timestamp} ", style="dim")

            # Frequency indicator
            text.append(f"[{comm.frequency}] ", style="yellow dim")

            # Sender and message
            if comm.sender == "PILOT":
                text.append(f"{comm.callsign}: ", style="bold red")
                text.append(f"{comm.message}\n", style="white")
            else:  # ATC
                text.append(f"ATC: ", style="bold cyan")
                text.append(f"{comm.callsign}, {comm.message}\n", style="white")

    return Panel(
        text,
        title="[bold red]⚠ EMERGENCY COMMUNICATIONS[/bold red]",
        border_style="red",
        padding=(0, 1),
    )


# =============================================================================
# COMPLIANCE OPERATIONS PANEL (Extended FAA 7110.65 Features)
# =============================================================================


@dataclass
class ComplianceOpsData:
    """
    Extended compliance operations data for TUI display.

    Displays the new FAA 7110.65 compliance features:
    - EDCT/Ground Stop (5-7)
    - Emergency Landing Priority (10-1-1)
    - Handoff Acceptance (2-1-17)
    - Stabilized Approach (AC 120-71A)
    - Hold-Short Escalation (2-1-20)
    - Weather/ATIS (3-2-1)
    - Pilot Procedures
    """

    # EDCT/TFM (7110.65 5-7)
    active_edcts: list[tuple[str, str, float]] = None  # (callsign, edct_time, delay_min)
    active_ground_stops: list[str] = None  # Destination airports
    edct_compliance_rate: float = 100.0
    blocked_departures: int = 0

    # Emergency Landing Priority (7110.65 10-1-1)
    emergency_queue: list[tuple[str, str, int]] = None  # (callsign, priority_level, position)
    aircraft_resequenced: int = 0
    priorities_granted: int = 0

    # Handoff Acceptance (7110.65 2-1-17)
    pending_handoffs: list[tuple[str, str, float]] = None  # (callsign, facility, wait_sec)
    handoff_acceptance_rate: float = 100.0
    handoff_timeouts: int = 0

    # Stabilized Approach (AC 120-71A)
    unstabilized_approaches: int = 0
    gate_violations: list[tuple[str, str, int]] = None  # (callsign, gate, altitude)
    go_arounds_initiated: int = 0

    # Hold-Short Escalation (7110.65 2-1-20)
    current_escalation_level: int = 0
    readback_error_count: int = 0
    supervisor_notified: bool = False

    # Weather/ATIS (7110.65 3-2-1)
    active_weather_alerts: list[tuple[str, str]] = None  # (runway, alert_type)
    braking_action: str = "GOOD"
    pirep_count: int = 0
    # Nearby PIREPs: (location, altitude_ft, turbulence, icing)
    nearby_pireps: list[tuple[str, int, str, str]] = None

    # Pilot Procedures (V-speeds, gear, flaps)
    speed_violations: int = 0
    configuration_violations: int = 0

    # Climb Gradient (7110.65 3-3)
    gradient_alternatives_issued: int = 0

    def __post_init__(self):
        if self.active_edcts is None:
            self.active_edcts = []
        if self.active_ground_stops is None:
            self.active_ground_stops = []
        if self.emergency_queue is None:
            self.emergency_queue = []
        if self.pending_handoffs is None:
            self.pending_handoffs = []
        if self.gate_violations is None:
            self.gate_violations = []
        if self.active_weather_alerts is None:
            self.active_weather_alerts = []
        if self.nearby_pireps is None:
            self.nearby_pireps = []


# =============================================================================
# RUNWAY SAFETY PANEL (RIMCAS/ASDE-X/Hotspot Integration)
# =============================================================================


@dataclass
class RunwaySafetyData:
    """Data for runway safety panel.

    Integrates RIMCAS, ASDE-X, and hotspot monitoring per FAA 7110.65.
    """

    # RIMCAS Alerts (Runway Incursion Monitoring)
    rimcas_alerts: list[tuple[str, str, str, str]] = None  # (level, callsign, runway, description)
    active_incursions: int = 0
    incursion_category: str = ""  # A, B, C, D per ICAO

    # ASDE-X Surface Tracks
    surface_targets: int = 0
    tracked_aircraft: list[tuple[str, str, float, str]] = None  # (callsign, position, speed, status)
    coasting_tracks: int = 0
    dropped_tracks: int = 0

    # LUAW Status (Line Up and Wait)
    luaw_active: list[tuple[str, str, float, str]] = None  # (callsign, runway, elapsed_sec, status)
    luaw_violations: int = 0

    # Hotspot Alerts
    hotspot_alerts: list[tuple[str, str, str, str]] = None  # (hotspot_id, callsign, risk, description)
    active_hotspot_count: int = 0

    # Runway Status
    runway_status: list[tuple[str, str, str]] = None  # (runway, status, occupant)
    closed_runways: list[str] = None

    # Conflict Predictions
    predicted_conflicts: list[tuple[str, str, float, str]] = None  # (target1, target2, time_sec, type)

    # Safety Metrics
    alerts_generated: int = 0
    alerts_acknowledged: int = 0
    false_alarm_rate: float = 0.0

    def __post_init__(self):
        if self.rimcas_alerts is None:
            self.rimcas_alerts = []
        if self.tracked_aircraft is None:
            self.tracked_aircraft = []
        if self.luaw_active is None:
            self.luaw_active = []
        if self.hotspot_alerts is None:
            self.hotspot_alerts = []
        if self.runway_status is None:
            self.runway_status = []
        if self.closed_runways is None:
            self.closed_runways = []
        if self.predicted_conflicts is None:
            self.predicted_conflicts = []


def create_runway_safety_panel(
    safety_data: Optional[RunwaySafetyData] = None,
) -> Panel:
    """Create runway safety panel with RIMCAS/ASDE-X/Hotspot integration.

    Displays real-time runway safety monitoring:
    - RIMCAS incursion alerts per FAA 7110.65 3-1-6
    - ASDE-X surface tracking status
    - LUAW 90-second limit monitoring (3-9-4)
    - Hotspot entry alerts
    - Runway status and occupancy
    - Conflict predictions

    Args:
        safety_data: Optional RunwaySafetyData with current status

    Returns:
        Rich Panel with runway safety status
    """
    text = Text()

    if safety_data is None:
        safety_data = RunwaySafetyData()

    # RIMCAS Alerts (highest priority - blinking red for critical)
    if safety_data.rimcas_alerts:
        for level, callsign, runway, desc in safety_data.rimcas_alerts[:3]:
            if level == "ALERT":
                text.append("⚠ RIMCAS ALERT\n", style="bold red blink")
                text.append(f"  {callsign} RWY {runway}\n", style="red")
                text.append(f"  {desc[:30]}\n", style="red dim")
            elif level == "WARNING":
                text.append("RIMCAS WARNING\n", style="bold yellow")
                text.append(f"  {callsign} RWY {runway}\n", style="yellow")
            else:  # CAUTION
                text.append("RIMCAS CAUTION\n", style="bold cyan")
                text.append(f"  {callsign} RWY {runway}\n", style="cyan")

        if safety_data.incursion_category:
            cat_style = "red" if safety_data.incursion_category in ("A", "B") else "yellow"
            text.append(f"  Category: {safety_data.incursion_category}\n", style=cat_style)
        text.append("─" * 26 + "\n", style="dim")

    # Active Incursions
    if safety_data.active_incursions > 0:
        text.append("INCURSIONS: ", style="bold red")
        text.append(f"{safety_data.active_incursions}\n", style="red")

    # Hotspot Alerts
    if safety_data.hotspot_alerts:
        text.append("HOTSPOT ", style="bold yellow")
        text.append(f"({len(safety_data.hotspot_alerts)})\n", style="dim")
        for hs_id, callsign, risk, desc in safety_data.hotspot_alerts[:2]:
            risk_style = "red" if risk in ("HIGH", "CRITICAL") else "yellow"
            text.append(f"  {hs_id}: ", style="yellow")
            text.append(f"{callsign} ", style="white")
            text.append(f"[{risk}]\n", style=risk_style)

    # LUAW Status
    if safety_data.luaw_active:
        text.append("LUAW ", style="bold magenta")
        if safety_data.luaw_violations > 0:
            text.append(f"({safety_data.luaw_violations} violations)\n", style="red")
        else:
            text.append(f"({len(safety_data.luaw_active)} active)\n", style="dim")
        for callsign, runway, elapsed, status in safety_data.luaw_active[:2]:
            remaining = 90.0 - elapsed
            if status == "EXPIRED":
                text.append(f"  {callsign} RWY {runway} ", style="red")
                text.append("EXPIRED\n", style="bold red blink")
            elif remaining < 30:
                text.append(f"  {callsign} RWY {runway} ", style="yellow")
                text.append(f"{remaining:.0f}s\n", style="red")
            else:
                text.append(f"  {callsign} RWY {runway} ", style="white")
                text.append(f"{remaining:.0f}s\n", style="green")

    # Conflict Predictions
    if safety_data.predicted_conflicts:
        text.append("PREDICTED\n", style="bold cyan")
        for t1, t2, time_sec, conflict_type in safety_data.predicted_conflicts[:2]:
            time_style = "red" if time_sec < 15 else "yellow" if time_sec < 30 else "white"
            text.append(f"  {t1}/{t2} ", style="white")
            text.append(f"{time_sec:.0f}s ", style=time_style)
            text.append(f"[{conflict_type[:10]}]\n", style="dim")

    # ASDE-X Status
    text.append("\nASDE-X ", style="bold blue")
    text.append(f"Trk: {safety_data.surface_targets}", style="cyan")
    if safety_data.coasting_tracks > 0:
        text.append(f" Coast: {safety_data.coasting_tracks}", style="yellow")
    if safety_data.dropped_tracks > 0:
        text.append(f" Drop: {safety_data.dropped_tracks}", style="red")
    text.append("\n")

    # Runway Status
    if safety_data.runway_status:
        text.append("RUNWAYS\n", style="bold dim")
        for runway, status, occupant in safety_data.runway_status[:3]:
            if status == "OCCUPIED":
                text.append(f"  {runway}: ", style="cyan")
                text.append(f"{occupant} ", style="yellow")
                text.append("OCC\n", style="yellow")
            elif status == "CLOSED":
                text.append(f"  {runway}: ", style="cyan")
                text.append("CLOSED\n", style="red")
            else:  # CLEAR
                text.append(f"  {runway}: ", style="cyan")
                text.append("CLR\n", style="green dim")

    # Closed Runways
    if safety_data.closed_runways:
        text.append("CLOSED: ", style="bold red")
        text.append(", ".join(safety_data.closed_runways[:4]) + "\n", style="red")

    # Safety Summary
    if safety_data.alerts_generated > 0:
        ack_rate = (safety_data.alerts_acknowledged / safety_data.alerts_generated) * 100
        text.append("─" * 14 + "\n", style="dim")
        text.append(f"Alerts: {safety_data.alerts_generated} ", style="dim")
        text.append(f"({ack_rate:.0f}% ack)\n", style="dim")

    # If nothing is happening, show monitoring status
    if not any([
        safety_data.rimcas_alerts,
        safety_data.hotspot_alerts,
        safety_data.luaw_active,
        safety_data.predicted_conflicts,
        safety_data.active_incursions,
    ]):
        text.append("Surface: CLEAR\n", style="green")
        text.append("RIMCAS: Monitoring\n", style="dim")

    return Panel(
        text,
        title="Runway Safety (RIMCAS)",
        border_style="red",
        padding=(0, 1),
        expand=True,
    )


def create_compliance_ops_panel(
    ops_data: Optional[ComplianceOpsData] = None,
) -> Panel:
    """
    Create the extended compliance operations panel.

    Shows real-time status of FAA 7110.65 compliance features:
    - EDCT/Ground Stop enforcement (5-7)
    - Emergency landing priority queue (10-1-1)
    - Handoff acceptance tracking (2-1-17)
    - Stabilized approach monitoring (AC 120-71A)
    - Hold-short escalation status (2-1-20)
    - Weather/ATIS alerts (3-2-1)
    - Pilot procedure violations

    Args:
        ops_data: Optional ComplianceOpsData with current status

    Returns:
        Rich Panel with compliance operations status
    """
    text = Text()

    if ops_data is None:
        ops_data = ComplianceOpsData()

    # Ground Stops (highest priority - RED)
    if ops_data.active_ground_stops:
        text.append("⚠ GROUND STOP\n", style="bold red blink")
        for dest in ops_data.active_ground_stops[:3]:
            text.append(f"  {dest}\n", style="red")
        if ops_data.blocked_departures > 0:
            text.append(f"  {ops_data.blocked_departures} blocked\n", style="red dim")
        text.append("─" * 26 + "\n", style="dim")

    # Emergency Priority Queue (YELLOW)
    if ops_data.emergency_queue:
        text.append("Emergency Queue ", style="bold yellow")
        text.append(f"({len(ops_data.emergency_queue)})\n", style="dim")
        for callsign, level, pos in ops_data.emergency_queue[:3]:
            level_style = "red" if level == "DISTRESS" else "yellow"
            text.append(f"  {pos}. ", style="dim")
            text.append(f"{callsign} ", style="white")
            text.append(f"[{level}]\n", style=level_style)
        if ops_data.aircraft_resequenced > 0:
            text.append(f"  {ops_data.aircraft_resequenced} re-sequenced\n", style="dim")

    # EDCT Compliance (CYAN)
    if ops_data.active_edcts:
        text.append("EDCT Active ", style="bold cyan")
        edct_color = "green" if ops_data.edct_compliance_rate >= 95 else "yellow" if ops_data.edct_compliance_rate >= 80 else "red"
        text.append(f"({ops_data.edct_compliance_rate:.0f}%)\n", style=edct_color)
        for callsign, edct_time, delay in ops_data.active_edcts[:2]:
            delay_style = "green" if delay < 30 else "yellow" if delay < 60 else "red"
            text.append(f"  {callsign}: ", style="white")
            text.append(f"{edct_time} ", style="cyan")
            text.append(f"+{delay:.0f}m\n", style=delay_style)

    # Pending Handoffs (MAGENTA)
    if ops_data.pending_handoffs:
        text.append("Handoffs Pending ", style="bold magenta")
        ho_color = "green" if ops_data.handoff_acceptance_rate >= 95 else "yellow"
        text.append(f"({ops_data.handoff_acceptance_rate:.0f}%)\n", style=ho_color)
        for callsign, facility, wait_sec in ops_data.pending_handoffs[:2]:
            wait_style = "green" if wait_sec < 30 else "yellow" if wait_sec < 60 else "red"
            text.append(f"  {callsign} → ", style="white")
            text.append(f"{facility} ", style="magenta")
            text.append(f"{wait_sec:.0f}s\n", style=wait_style)
        if ops_data.handoff_timeouts > 0:
            text.append(f"  ⚠ {ops_data.handoff_timeouts} timeouts\n", style="red")

    # Approach Status (BLUE)
    if ops_data.unstabilized_approaches > 0 or ops_data.gate_violations:
        text.append("Approach Status\n", style="bold blue")
        if ops_data.unstabilized_approaches > 0:
            text.append(f"  Unstabilized: ", style="dim")
            text.append(f"{ops_data.unstabilized_approaches}\n", style="yellow")
        if ops_data.go_arounds_initiated > 0:
            text.append(f"  Go-arounds: ", style="dim")
            text.append(f"{ops_data.go_arounds_initiated}\n", style="yellow")
        for callsign, gate, alt in ops_data.gate_violations[:2]:
            text.append(f"  {callsign} ", style="white")
            text.append(f"@{gate} ", style="yellow")
            text.append(f"{alt}ft\n", style="dim")

    # Hold-Short Escalation (WHITE)
    if ops_data.current_escalation_level > 0:
        esc_color = "yellow" if ops_data.current_escalation_level == 1 else "red"
        text.append("Hold-Short Esc: ", style="bold")
        text.append(f"L{ops_data.current_escalation_level} ", style=esc_color)
        if ops_data.readback_error_count > 0:
            text.append(f"({ops_data.readback_error_count} errors)\n", style="dim")
        else:
            text.append("\n")
        if ops_data.supervisor_notified:
            text.append("  SUP notified\n", style="red")

    # Weather/ATIS (GREEN with alerts)
    if ops_data.active_weather_alerts:
        text.append("Weather Alerts\n", style="bold green")
        for runway, alert_type in ops_data.active_weather_alerts[:2]:
            text.append(f"  {runway}: ", style="cyan")
            text.append(f"{alert_type}\n", style="yellow")
    if ops_data.braking_action != "GOOD":
        text.append("Braking: ", style="bold")
        ba_color = "yellow" if ops_data.braking_action in ("MEDIUM", "FAIR") else "red"
        text.append(f"{ops_data.braking_action}\n", style=ba_color)

    # Nearby PIREPs (location-filtered)
    if ops_data.nearby_pireps:
        text.append("PIREPs Nearby\n", style="bold green")
        for loc, alt, turb, icing in ops_data.nearby_pireps[:3]:
            text.append(f"  {loc} FL{alt // 100:03d}", style="cyan")
            if turb and turb != "NONE":
                turb_color = "red" if turb in ("SEVERE", "EXTREME") else "yellow"
                text.append(f" TB:{turb}", style=turb_color)
            if icing and icing != "NONE":
                ice_color = "red" if icing in ("SEVERE", "HEAVY") else "yellow"
                text.append(f" IC:{icing}", style=ice_color)
            text.append("\n")
    elif ops_data.pirep_count > 0:
        text.append(f"PIREPs: {ops_data.pirep_count} active\n", style="dim")

    # Pilot Violations (RED)
    total_violations = ops_data.speed_violations + ops_data.configuration_violations
    if total_violations > 0:
        text.append("Pilot Violations: ", style="bold")
        text.append(f"{total_violations}\n", style="red")
        if ops_data.speed_violations > 0:
            text.append(f"  Speed: {ops_data.speed_violations}\n", style="dim")
        if ops_data.configuration_violations > 0:
            text.append(f"  Config: {ops_data.configuration_violations}\n", style="dim")

    # If nothing is happening, show nominal status
    if not any([
        ops_data.active_ground_stops,
        ops_data.emergency_queue,
        ops_data.active_edcts,
        ops_data.pending_handoffs,
        ops_data.unstabilized_approaches,
        ops_data.gate_violations,
        ops_data.current_escalation_level,
        ops_data.active_weather_alerts,
        ops_data.braking_action != "GOOD",
        total_violations,
    ]):
        text.append("All systems nominal\n", style="dim green")
        text.append("Monitoring active\n", style="dim")

    return Panel(
        text,
        title="Compliance Ops (7110.65)",
        border_style="yellow",
        padding=(0, 1),
    )


# =============================================================================
# SURVEILLANCE STATUS PANEL
# =============================================================================


@dataclass
class SurveillanceData:
    """Data for surveillance status panel.

    Displays multi-sensor surveillance system status including
    ADS-B, radar, and MLAT coverage.
    """

    # Track counts by source
    adsb_tracks: int = 0
    radar_tracks: int = 0
    mlat_tracks: int = 0
    fused_tracks: int = 0
    coasting_tracks: int = 0

    # Sensor status (sensor_id, type, status, track_count)
    sensors: list[tuple[str, str, str, int]] = None

    # ADS-B statistics
    adsb_messages_sec: float = 0.0
    adsb_coverage_percent: float = 100.0

    # Radar statistics
    radar_coverage_nm: float = 60.0
    radar_update_rate_sec: float = 5.0

    # MLAT statistics
    mlat_receivers_online: int = 0
    mlat_receivers_total: int = 0
    mlat_gdop_avg: float = 0.0

    # Quality metrics
    high_quality_tracks: int = 0
    low_quality_tracks: int = 0
    position_accuracy_avg_m: float = 50.0

    # Alerts
    sensor_failures: list[tuple[str, str]] = None  # (sensor_id, failure_type)
    coverage_gaps: list[str] = None  # Area descriptions

    def __post_init__(self):
        if self.sensors is None:
            self.sensors = []
        if self.sensor_failures is None:
            self.sensor_failures = []
        if self.coverage_gaps is None:
            self.coverage_gaps = []


def create_surveillance_panel(
    surveillance_data: Optional[SurveillanceData] = None,
) -> Panel:
    """Create surveillance status panel.

    Displays multi-sensor surveillance status:
    - Track counts by source (ADS-B, Radar, MLAT)
    - Sensor health and coverage
    - Quality metrics
    - Alerts and failures

    Args:
        surveillance_data: Optional SurveillanceData with current status

    Returns:
        Rich Panel with surveillance status
    """
    text = Text()

    if surveillance_data is None:
        surveillance_data = SurveillanceData()

    # Sensor failures (highest priority)
    if surveillance_data.sensor_failures:
        text.append("SENSOR ALERTS\n", style="bold red")
        for sensor_id, failure in surveillance_data.sensor_failures[:2]:
            text.append(f"  {sensor_id}: ", style="red")
            text.append(f"{failure}\n", style="yellow")
        text.append("─" * 26 + "\n", style="dim")

    # Track summary
    text.append("TRACKS ", style="bold cyan")
    total = surveillance_data.fused_tracks
    text.append(f"({total})\n", style="cyan")

    # Breakdown by source
    text.append("  ADS-B: ", style="dim")
    text.append(f"{surveillance_data.adsb_tracks:3}", style="green")
    text.append("  Radar: ", style="dim")
    text.append(f"{surveillance_data.radar_tracks:3}\n", style="yellow")

    text.append("  MLAT:  ", style="dim")
    text.append(f"{surveillance_data.mlat_tracks:3}", style="blue")
    text.append("  Coast: ", style="dim")
    coast_style = "green" if surveillance_data.coasting_tracks == 0 else "yellow"
    text.append(f"{surveillance_data.coasting_tracks:3}\n", style=coast_style)

    # Quality summary
    text.append("\nQUALITY\n", style="bold dim")
    hq = surveillance_data.high_quality_tracks
    lq = surveillance_data.low_quality_tracks
    if total > 0:
        hq_pct = (hq / total) * 100
        quality_style = "green" if hq_pct > 80 else "yellow" if hq_pct > 50 else "red"
        text.append(f"  High: {hq} ", style=quality_style)
        text.append(f"Low: {lq} ", style="dim")
        text.append(f"({hq_pct:.0f}%)\n", style=quality_style)
    else:
        text.append("  No tracks\n", style="dim")

    # Average accuracy
    acc = surveillance_data.position_accuracy_avg_m
    acc_style = "green" if acc < 50 else "yellow" if acc < 100 else "red"
    text.append("  Accuracy: ", style="dim")
    text.append(f"{acc:.0f}m\n", style=acc_style)

    # Sensor status
    if surveillance_data.sensors:
        text.append("\nSENSORS\n", style="bold dim")
        for sensor_id, sensor_type, status, track_count in surveillance_data.sensors[:4]:
            status_style = "green" if status == "OK" else "yellow" if status == "DEGRADED" else "red"
            type_abbrev = {"adsb": "A", "radar": "R", "mlat": "M"}.get(sensor_type.lower(), "?")
            text.append(f"  [{type_abbrev}] {sensor_id[:8]:<8} ", style="white")
            text.append(f"{status:<8}", style=status_style)
            text.append(f" {track_count}\n", style="dim")

    # MLAT receiver status
    if surveillance_data.mlat_receivers_total > 0:
        online = surveillance_data.mlat_receivers_online
        total_rx = surveillance_data.mlat_receivers_total
        rx_style = "green" if online == total_rx else "yellow" if online >= 4 else "red"
        text.append("\nMLAT RX: ", style="bold")
        text.append(f"{online}/{total_rx} ", style=rx_style)
        if surveillance_data.mlat_gdop_avg > 0:
            gdop = surveillance_data.mlat_gdop_avg
            gdop_style = "green" if gdop < 5 else "yellow" if gdop < 10 else "red"
            text.append(f"GDOP: {gdop:.1f}\n", style=gdop_style)
        else:
            text.append("\n")

    # ADS-B message rate
    if surveillance_data.adsb_messages_sec > 0:
        text.append("ADS-B: ", style="bold")
        text.append(f"{surveillance_data.adsb_messages_sec:.0f} msg/s ", style="cyan")
        cov = surveillance_data.adsb_coverage_percent
        cov_style = "green" if cov > 95 else "yellow" if cov > 80 else "red"
        text.append(f"{cov:.0f}% cov\n", style=cov_style)

    # Coverage gaps
    if surveillance_data.coverage_gaps:
        text.append("\nCOVERAGE GAPS\n", style="bold yellow")
        for gap in surveillance_data.coverage_gaps[:2]:
            text.append(f"  {gap[:25]}\n", style="yellow dim")

    # If nothing active, show monitoring status
    if not any([
        surveillance_data.fused_tracks,
        surveillance_data.sensors,
        surveillance_data.sensor_failures,
    ]):
        text.append("Surveillance Active\n", style="green")
        text.append("Awaiting targets\n", style="dim")

    return Panel(
        text,
        title="Surveillance (Multi-Sensor)",
        border_style="blue",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# VOICE COMMUNICATIONS PANEL (FAA 7110.65 Chapter 2)
# =============================================================================


@dataclass
class VoiceCommData:
    """Data for voice communications panel.

    Displays radio frequency status, transmissions, and comm failures
    per FAA 7110.65 Chapter 2.
    """

    # Active frequency (freq_mhz, name, aircraft_count)
    active_frequencies: list[tuple[float, str, int]] = None

    # Recent transmissions (callsign, message, time_ago_sec, type)
    recent_transmissions: list[tuple[str, str, float, str]] = None

    # Readback status
    readbacks_pending: int = 0
    readback_errors: int = 0
    readback_accuracy_pct: float = 100.0

    # Comm failures
    stuck_mic_active: bool = False
    stuck_mic_frequency: float = 0.0
    stuck_mic_callsign: str = ""
    stuck_mic_duration_sec: float = 0.0

    nordo_aircraft: list[tuple[str, str, float]] = None  # (callsign, procedure, duration_sec)

    # Frequency congestion
    congested_frequencies: list[tuple[float, float]] = None  # (freq_mhz, blocked_pct)

    # Interference
    interference_active: bool = False
    interference_frequency: float = 0.0

    # Guard (121.5) activity
    guard_transmissions: int = 0
    guard_active: bool = False

    # Statistics
    transmissions_per_minute: float = 0.0
    avg_transmission_sec: float = 0.0
    step_ons_detected: int = 0

    def __post_init__(self):
        if self.active_frequencies is None:
            self.active_frequencies = []
        if self.recent_transmissions is None:
            self.recent_transmissions = []
        if self.nordo_aircraft is None:
            self.nordo_aircraft = []
        if self.congested_frequencies is None:
            self.congested_frequencies = []


def create_voice_comm_panel(
    voice_data: Optional[VoiceCommData] = None,
) -> Panel:
    """Create voice communications panel.

    Displays radio communications status:
    - Active frequencies and traffic
    - Recent transmissions
    - Readback validation status
    - Stuck mic and NORDO alerts
    - Frequency congestion
    - Guard frequency activity

    Args:
        voice_data: Optional VoiceCommData with current status

    Returns:
        Rich Panel with voice communications status
    """
    text = Text()

    if voice_data is None:
        voice_data = VoiceCommData()

    # STUCK MIC ALERT (highest priority - blinking red)
    if voice_data.stuck_mic_active:
        text.append("STUCK MIC\n", style="bold red blink")
        text.append(f"  {voice_data.stuck_mic_frequency:.3f} ", style="red")
        if voice_data.stuck_mic_callsign:
            text.append(f"{voice_data.stuck_mic_callsign} ", style="yellow")
        text.append(f"{voice_data.stuck_mic_duration_sec:.0f}s\n", style="red")
        text.append("─" * 26 + "\n", style="dim")

    # NORDO Aircraft
    if voice_data.nordo_aircraft:
        text.append("NORDO ", style="bold yellow")
        text.append(f"({len(voice_data.nordo_aircraft)})\n", style="dim")
        for callsign, procedure, duration in voice_data.nordo_aircraft[:2]:
            text.append(f"  {callsign:<8} ", style="yellow")
            text.append(f"[{procedure[:10]}] ", style="dim")
            text.append(f"{duration:.0f}s\n", style="white")

    # Interference
    if voice_data.interference_active:
        text.append("INTERFERENCE ", style="bold magenta")
        text.append(f"{voice_data.interference_frequency:.3f}\n", style="magenta")

    # Guard activity
    if voice_data.guard_active or voice_data.guard_transmissions > 0:
        text.append("GUARD 121.5 ", style="bold cyan")
        if voice_data.guard_transmissions > 0:
            text.append(f"{voice_data.guard_transmissions} xmit\n", style="cyan")
        else:
            text.append("ACTIVE\n", style="yellow")

    # Active Frequencies
    if voice_data.active_frequencies:
        text.append("\nFREQUENCIES\n", style="bold dim")
        for freq_mhz, name, ac_count in voice_data.active_frequencies[:4]:
            # Check if congested
            congested = False
            for cf, blocked in voice_data.congested_frequencies:
                if cf == freq_mhz and blocked > 30:
                    congested = True
                    break

            freq_style = "red" if congested else "cyan"
            text.append(f"  {freq_mhz:.3f} ", style=freq_style)
            text.append(f"{name[:10]:<10} ", style="white")
            text.append(f"{ac_count}\n", style="dim")

    # Readback Status
    if voice_data.readbacks_pending > 0 or voice_data.readback_errors > 0:
        text.append("\nREADBACK ", style="bold")
        rb_style = "green" if voice_data.readback_accuracy_pct > 95 else "yellow" if voice_data.readback_accuracy_pct > 85 else "red"
        text.append(f"{voice_data.readback_accuracy_pct:.0f}%\n", style=rb_style)
        if voice_data.readbacks_pending > 0:
            text.append(f"  Pending: {voice_data.readbacks_pending}\n", style="dim")
        if voice_data.readback_errors > 0:
            text.append(f"  Errors: {voice_data.readback_errors}\n", style="yellow")

    # Recent Transmissions
    if voice_data.recent_transmissions:
        text.append("\nRECENT\n", style="bold dim")
        for callsign, message, time_ago, xmit_type in voice_data.recent_transmissions[:3]:
            type_style = "cyan" if xmit_type == "ATC" else "green"
            msg_short = message[:20] + "..." if len(message) > 20 else message
            text.append(f"  {callsign:<8} ", style=type_style)
            text.append(f"{msg_short}\n", style="white dim")

    # Statistics
    text.append("\n─" * 14 + "\n", style="dim")
    text.append(f"TX/min: {voice_data.transmissions_per_minute:.1f} ", style="dim")
    if voice_data.step_ons_detected > 0:
        text.append(f"StepOn: {voice_data.step_ons_detected}", style="yellow dim")

    # If nothing happening, show monitoring status
    if not any([
        voice_data.stuck_mic_active,
        voice_data.nordo_aircraft,
        voice_data.interference_active,
        voice_data.active_frequencies,
        voice_data.recent_transmissions,
    ]):
        text.append("Radio Monitoring\n", style="green")
        text.append("All frequencies clear\n", style="dim")

    return Panel(
        text,
        title="Voice Comm (7110.65 Ch.2)",
        border_style="magenta",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# ATIS PANEL (7110.65 2-9)
# =============================================================================


@dataclass
class ATISData:
    """Data for ATIS information panel.

    Displays current ATIS broadcast information per FAA 7110.65 2-9.
    """

    # ATIS identification
    airport_icao: str = ""
    information_letter: str = "A"
    phonetic_letter: str = "ALPHA"
    issue_time: str = ""

    # Weather
    wind_direction: Optional[int] = None
    wind_speed: Optional[int] = None
    wind_gust: Optional[int] = None
    visibility_sm: float = 10.0
    ceiling_ft: Optional[int] = None
    sky_conditions: str = ""
    temperature_c: Optional[float] = None
    altimeter_inhg: Optional[float] = None
    weather_phenomena: str = ""

    # Runway configuration
    arrival_runways: list[str] = None
    departure_runways: list[str] = None
    approaches_in_use: list[tuple[str, str]] = None  # (runway, approach_type)

    # NOTAMs/Remarks
    active_notams: int = 0
    remarks: list[str] = None

    # Status
    d_atis_available: bool = False
    last_update_ago_sec: float = 0.0

    def __post_init__(self):
        if self.arrival_runways is None:
            self.arrival_runways = []
        if self.departure_runways is None:
            self.departure_runways = []
        if self.approaches_in_use is None:
            self.approaches_in_use = []
        if self.remarks is None:
            self.remarks = []


def create_atis_panel(
    atis_data: Optional[ATISData] = None,
) -> Panel:
    """Create ATIS information panel.

    Displays current ATIS broadcast per FAA 7110.65 2-9.

    Args:
        atis_data: Optional ATISData with current ATIS information

    Returns:
        Rich Panel with ATIS display
    """
    text = Text()

    if atis_data is None:
        atis_data = ATISData()

    # ATIS Header
    if atis_data.airport_icao:
        text.append(f"{atis_data.airport_icao} ", style="bold cyan")
        text.append("INFO ", style="dim")
        text.append(f"{atis_data.phonetic_letter}\n", style="bold green")
        if atis_data.issue_time:
            text.append(f"  {atis_data.issue_time}Z\n", style="dim")
    else:
        text.append("ATIS ", style="bold cyan")
        text.append("NOT AVAILABLE\n", style="yellow")

    # Weather Section
    text.append("\nWEATHER\n", style="bold dim")

    # Wind
    if atis_data.wind_direction is not None and atis_data.wind_speed is not None:
        wind_style = "green" if atis_data.wind_speed < 15 else "yellow" if atis_data.wind_speed < 25 else "red"
        text.append(f"  Wind: {atis_data.wind_direction:03d}@{atis_data.wind_speed}", style=wind_style)
        if atis_data.wind_gust:
            text.append(f"G{atis_data.wind_gust}", style="red")
        text.append("\n")
    else:
        text.append("  Wind: CALM\n", style="green")

    # Visibility
    vis_style = "green" if atis_data.visibility_sm >= 3 else "yellow" if atis_data.visibility_sm >= 1 else "red"
    text.append(f"  Vis: {atis_data.visibility_sm}SM\n", style=vis_style)

    # Ceiling
    if atis_data.ceiling_ft:
        ceil_style = "green" if atis_data.ceiling_ft >= 1000 else "yellow" if atis_data.ceiling_ft >= 500 else "red"
        text.append(f"  Ceil: {atis_data.ceiling_ft}ft\n", style=ceil_style)
    if atis_data.sky_conditions:
        text.append(f"  Sky: {atis_data.sky_conditions}\n", style="dim")

    # Weather phenomena
    if atis_data.weather_phenomena:
        text.append(f"  Wx: {atis_data.weather_phenomena}\n", style="yellow")

    # Altimeter
    if atis_data.altimeter_inhg:
        text.append(f"  Alt: {atis_data.altimeter_inhg:.2f}\n", style="white")

    # Runway Configuration
    text.append("\nRUNWAYS\n", style="bold dim")
    if atis_data.arrival_runways:
        text.append(f"  Arr: {', '.join(atis_data.arrival_runways)}\n", style="cyan")
    if atis_data.departure_runways:
        text.append(f"  Dep: {', '.join(atis_data.departure_runways)}\n", style="green")

    # Approaches
    if atis_data.approaches_in_use:
        for rwy, app_type in atis_data.approaches_in_use[:3]:
            text.append(f"  {rwy}: {app_type}\n", style="dim")

    # NOTAMs
    if atis_data.active_notams > 0:
        text.append(f"\nNOTAMs: {atis_data.active_notams}\n", style="yellow")

    # D-ATIS status
    if atis_data.d_atis_available:
        text.append("\nD-ATIS ", style="green dim")
        text.append("AVAIL\n", style="green")

    return Panel(
        text,
        title=f"ATIS (7110.65 2-9)",
        border_style="cyan",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# RUNWAY CONFIGURATION PANEL (7110.65 3-5-1)
# =============================================================================


@dataclass
class RunwayConfigData:
    """Data for runway configuration panel.

    Displays active runway configuration per FAA 7110.65 3-5-1.
    """

    # Current configuration
    config_name: str = ""
    config_reason: str = ""
    effective_since: str = ""

    # Runways
    arrival_runways: list[str] = None
    departure_runways: list[str] = None

    # Wind
    wind_direction: Optional[int] = None
    wind_speed: Optional[int] = None
    tailwind_component: float = 0.0
    crosswind_component: float = 0.0

    # Thresholds
    max_tailwind_kt: float = 10.0
    max_crosswind_kt: float = 15.0

    # Curfew status
    curfew_active: bool = False
    curfew_name: str = ""
    prohibited_runways: list[str] = None

    # Pending changes
    pending_change: bool = False
    pending_config_name: str = ""
    pending_reason: str = ""

    # History
    config_changes_today: int = 0

    def __post_init__(self):
        if self.arrival_runways is None:
            self.arrival_runways = []
        if self.departure_runways is None:
            self.departure_runways = []
        if self.prohibited_runways is None:
            self.prohibited_runways = []


def create_runway_config_panel(
    config_data: Optional[RunwayConfigData] = None,
) -> Panel:
    """Create runway configuration panel.

    Displays active runway configuration per FAA 7110.65 3-5-1.

    Args:
        config_data: Optional RunwayConfigData with current configuration

    Returns:
        Rich Panel with runway configuration display
    """
    text = Text()

    if config_data is None:
        config_data = RunwayConfigData()

    # Current Configuration Header
    if config_data.config_name:
        text.append(f"{config_data.config_name}\n", style="bold green")
        if config_data.config_reason:
            text.append(f"  ({config_data.config_reason})\n", style="dim")
    else:
        text.append("CONFIG UNKNOWN\n", style="yellow")

    # Active Runways
    text.append("\nACTIVE RUNWAYS\n", style="bold dim")
    if config_data.arrival_runways:
        text.append(f"  ARR: ", style="dim")
        text.append(f"{', '.join(config_data.arrival_runways)}\n", style="cyan bold")
    if config_data.departure_runways:
        text.append(f"  DEP: ", style="dim")
        text.append(f"{', '.join(config_data.departure_runways)}\n", style="green bold")

    # Wind Components
    text.append("\nWIND COMPONENTS\n", style="bold dim")
    if config_data.wind_direction is not None:
        text.append(f"  Dir: {config_data.wind_direction:03d}° ", style="white")
        text.append(f"@ {config_data.wind_speed}kt\n", style="white")

    # Tailwind check
    tw_style = "green" if config_data.tailwind_component < config_data.max_tailwind_kt else "red"
    text.append(f"  Tail: {config_data.tailwind_component:.0f}kt ", style=tw_style)
    text.append(f"(max {config_data.max_tailwind_kt:.0f})\n", style="dim")

    # Crosswind check
    xw_style = "green" if config_data.crosswind_component < config_data.max_crosswind_kt else "yellow"
    text.append(f"  Xwind: {config_data.crosswind_component:.0f}kt ", style=xw_style)
    text.append(f"(max {config_data.max_crosswind_kt:.0f})\n", style="dim")

    # Curfew Status
    if config_data.curfew_active:
        text.append("\nCURFEW ", style="bold yellow")
        text.append(f"{config_data.curfew_name}\n", style="yellow")
        if config_data.prohibited_runways:
            text.append(f"  Prohibited: {', '.join(config_data.prohibited_runways)}\n", style="red")

    # Pending Change
    if config_data.pending_change:
        text.append("\nPENDING CHANGE\n", style="bold magenta")
        text.append(f"  → {config_data.pending_config_name}\n", style="magenta")
        text.append(f"  ({config_data.pending_reason})\n", style="dim")

    # Statistics
    text.append("\n─" * 14 + "\n", style="dim")
    text.append(f"Changes today: {config_data.config_changes_today}", style="dim")

    return Panel(
        text,
        title="Runway Config (7110.65 3-5-1)",
        border_style="green",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# DEICING PANEL (AC 120-60B)
# =============================================================================


@dataclass
class DeicingData:
    """Data for de-icing operations panel.

    Displays de-icing status per FAA AC 120-60B.
    """

    # Current operations (callsign, fluid_type, holdover_min, phase)
    active_deicing: list[tuple[str, str, float, str]] = None

    # Queue
    deice_queue: list[tuple[str, str, float]] = None  # (callsign, aircraft_type, wait_min)
    queue_length: int = 0

    # Pad status
    pads_available: int = 0
    pads_total: int = 0
    pad_status: list[tuple[str, str, str]] = None  # (pad_id, status, occupant)

    # Weather conditions
    oat_celsius: Optional[float] = None
    precipitation_type: str = ""
    precipitation_rate: str = ""

    # Holdover tracking
    aircraft_with_hot: list[tuple[str, float, float]] = None  # (callsign, remaining_min, pct)
    hot_expirations_soon: int = 0  # Aircraft with <5min HOT remaining

    # Fluid inventory
    type_i_gallons: float = 0.0
    type_iv_gallons: float = 0.0

    # Statistics
    aircraft_deiced_today: int = 0
    avg_deice_time_min: float = 0.0

    def __post_init__(self):
        if self.active_deicing is None:
            self.active_deicing = []
        if self.deice_queue is None:
            self.deice_queue = []
        if self.pad_status is None:
            self.pad_status = []
        if self.aircraft_with_hot is None:
            self.aircraft_with_hot = []


def create_deicing_panel(
    deicing_data: Optional[DeicingData] = None,
) -> Panel:
    """Create de-icing operations panel.

    Displays de-icing operations per FAA AC 120-60B.

    Args:
        deicing_data: Optional DeicingData with current de-icing status

    Returns:
        Rich Panel with de-icing display
    """
    text = Text()

    if deicing_data is None:
        deicing_data = DeicingData()

    # Weather conditions header
    text.append("CONDITIONS\n", style="bold dim")
    if deicing_data.oat_celsius is not None:
        temp_style = "cyan" if deicing_data.oat_celsius > 0 else "blue"
        text.append(f"  OAT: {deicing_data.oat_celsius:.1f}°C\n", style=temp_style)
    if deicing_data.precipitation_type:
        text.append(f"  Precip: {deicing_data.precipitation_type}\n", style="white")
        if deicing_data.precipitation_rate:
            text.append(f"  Rate: {deicing_data.precipitation_rate}\n", style="dim")

    # Pad status
    text.append("\nDE-ICE PADS ", style="bold dim")
    text.append(f"({deicing_data.pads_available}/{deicing_data.pads_total})\n", style="white")
    for pad_id, status, occupant in deicing_data.pad_status[:3]:
        status_style = "green" if status == "AVAIL" else "yellow" if status == "BUSY" else "red"
        text.append(f"  {pad_id}: ", style="dim")
        text.append(f"{status}", style=status_style)
        if occupant:
            text.append(f" {occupant}", style="white")
        text.append("\n")

    # Active de-icing
    if deicing_data.active_deicing:
        text.append("\nACTIVE\n", style="bold yellow")
        for callsign, fluid, hot_min, phase in deicing_data.active_deicing[:3]:
            text.append(f"  {callsign:<8} ", style="yellow")
            text.append(f"{fluid} ", style="cyan")
            text.append(f"HOT:{hot_min:.0f}m\n", style="white")

    # Queue
    if deicing_data.queue_length > 0:
        text.append(f"\nQUEUE ({deicing_data.queue_length})\n", style="bold dim")
        for callsign, ac_type, wait in deicing_data.deice_queue[:3]:
            text.append(f"  {callsign:<8} ", style="dim")
            text.append(f"{ac_type} ", style="white")
            text.append(f"wait:{wait:.0f}m\n", style="dim")

    # HOT expiration warnings
    if deicing_data.hot_expirations_soon > 0:
        text.append(f"\nHOT EXPIRING: {deicing_data.hot_expirations_soon}\n", style="bold red")
        for callsign, remaining, pct in deicing_data.aircraft_with_hot[:2]:
            if remaining < 5:
                text.append(f"  {callsign} {remaining:.0f}min ", style="red")
                text.append(f"({pct:.0f}%)\n", style="dim")

    # Statistics
    text.append("\n─" * 14 + "\n", style="dim")
    text.append(f"Today: {deicing_data.aircraft_deiced_today} ", style="dim")
    text.append(f"Avg: {deicing_data.avg_deice_time_min:.0f}m", style="dim")

    return Panel(
        text,
        title="De-Icing (AC 120-60B)",
        border_style="blue",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# PUSHBACK PANEL (IATA AHM)
# =============================================================================


@dataclass
class PushbackData:
    """Data for pushback operations panel.

    Displays pushback and tug operations.
    """

    # Active pushbacks (callsign, gate, phase, elapsed_sec, pct_complete)
    active_pushbacks: list[tuple[str, str, str, float, float]] = None

    # Queue
    pushback_queue: list[tuple[str, str, float]] = None  # (callsign, gate, wait_min)
    queue_length: int = 0

    # Tug fleet
    tugs_available: int = 0
    tugs_total: int = 0
    tugs_in_use: int = 0

    # Tug assignments (tug_id, callsign, status)
    tug_assignments: list[tuple[str, str, str]] = None

    # Engine starts
    pending_engine_starts: int = 0
    engines_starting: list[tuple[str, int, int]] = None  # (callsign, engine_num, total_engines)

    # Statistics
    pushbacks_completed_today: int = 0
    avg_pushback_time_min: float = 0.0
    avg_wait_time_min: float = 0.0

    def __post_init__(self):
        if self.active_pushbacks is None:
            self.active_pushbacks = []
        if self.pushback_queue is None:
            self.pushback_queue = []
        if self.tug_assignments is None:
            self.tug_assignments = []
        if self.engines_starting is None:
            self.engines_starting = []


def create_pushback_panel(
    pushback_data: Optional[PushbackData] = None,
) -> Panel:
    """Create pushback operations panel.

    Displays pushback and tug operations per IATA AHM.

    Args:
        pushback_data: Optional PushbackData with current pushback status

    Returns:
        Rich Panel with pushback display
    """
    text = Text()

    if pushback_data is None:
        pushback_data = PushbackData()

    # Tug Fleet Status
    text.append("TUG FLEET ", style="bold dim")
    avail_style = "green" if pushback_data.tugs_available > 0 else "red"
    text.append(f"{pushback_data.tugs_available}", style=avail_style)
    text.append(f"/{pushback_data.tugs_total}\n", style="dim")

    # Active Pushbacks
    if pushback_data.active_pushbacks:
        text.append("\nACTIVE\n", style="bold green")
        for callsign, gate, phase, elapsed, pct in pushback_data.active_pushbacks[:4]:
            phase_style = "yellow" if "PUSH" in phase else "green" if "COMPLETE" in phase else "cyan"
            text.append(f"  {callsign:<8} ", style="white")
            text.append(f"{gate:<4} ", style="dim")
            text.append(f"{phase[:8]:<8} ", style=phase_style)
            # Progress bar
            filled = int(pct / 10)
            text.append("█" * filled, style="green")
            text.append("░" * (10 - filled), style="dim")
            text.append("\n")
    else:
        text.append("\nNo active pushbacks\n", style="dim")

    # Queue
    if pushback_data.queue_length > 0:
        text.append(f"\nQUEUE ({pushback_data.queue_length})\n", style="bold dim")
        for callsign, gate, wait in pushback_data.pushback_queue[:3]:
            wait_style = "white" if wait < 5 else "yellow" if wait < 10 else "red"
            text.append(f"  {callsign:<8} ", style="dim")
            text.append(f"{gate:<4} ", style="white")
            text.append(f"wait:{wait:.0f}m\n", style=wait_style)

    # Engine Starts
    if pushback_data.engines_starting:
        text.append("\nENGINE START\n", style="bold cyan")
        for callsign, eng_num, total in pushback_data.engines_starting[:2]:
            text.append(f"  {callsign} ", style="cyan")
            text.append(f"Eng {eng_num}/{total}\n", style="white")

    # Statistics
    text.append("\n─" * 14 + "\n", style="dim")
    text.append(f"Today: {pushback_data.pushbacks_completed_today} ", style="dim")
    text.append(f"Avg: {pushback_data.avg_pushback_time_min:.1f}m", style="dim")

    return Panel(
        text,
        title="Pushback (IATA AHM)",
        border_style="yellow",
        padding=(0, 1),
        expand=True,
    )


# =============================================================================
# ENVIRONMENT CONTROL PANEL
# =============================================================================


@dataclass
class EnvironmentData:
    """Data for environment control panel."""

    # Weather
    wind_direction: int = 280
    wind_speed_kt: int = 10
    visibility_sm: float = 10.0
    ceiling_ft: int = 25000
    precipitation: Optional[str] = None
    flight_rules: str = "VFR"

    # Traffic
    arrivals_spawned: int = 0
    departures_spawned: int = 0
    emergencies_active: int = 0
    total_aircraft: int = 0

    # Operations
    closed_runways: list[tuple[str, str]] = None  # (runway_id, reason)
    ground_stops: list[str] = None  # Airport codes
    failed_equipment: list[str] = None

    # Menu state
    current_menu: str = "main"
    edit_mode: bool = False
    feedback_message: Optional[str] = None

    def __post_init__(self):
        if self.closed_runways is None:
            self.closed_runways = []
        if self.ground_stops is None:
            self.ground_stops = []
        if self.failed_equipment is None:
            self.failed_equipment = []


def create_environment_panel(
    env_data: Optional[EnvironmentData] = None,
) -> Panel:
    """Create environment control panel.

    Interactive panel for injecting changes into the simulation.

    Args:
        env_data: Optional EnvironmentData with current state

    Returns:
        Rich Panel with environment controls
    """
    text = Text()

    if env_data is None:
        env_data = EnvironmentData()

    menu = env_data.current_menu

    # Show feedback message if present
    if env_data.feedback_message:
        text.append(f">> {env_data.feedback_message}\n\n", style="bold green")

    if menu == "main":
        # Main menu
        text.append("ENVIRONMENT CONTROL\n", style="bold cyan")
        text.append("=" * 20 + "\n\n", style="dim")

        # Weather summary
        text.append("[1] ", style="bold yellow")
        text.append("Weather     ", style="white")
        wind = f"{env_data.wind_direction:03d}/{env_data.wind_speed_kt}kt"
        fr_color = {
            "VFR": "green",
            "MVFR": "yellow",
            "IFR": "orange1",
            "LIFR": "red",
        }.get(env_data.flight_rules, "white")
        text.append(f"{wind} ", style="cyan")
        text.append(f"{env_data.flight_rules}\n", style=fr_color)

        # Traffic summary
        text.append("[2] ", style="bold yellow")
        text.append("Traffic     ", style="white")
        text.append(f"{env_data.arrivals_spawned} arr / {env_data.departures_spawned} dep", style="cyan")
        if env_data.emergencies_active > 0:
            text.append(f" [!{env_data.emergencies_active}]", style="bold red")
        text.append("\n")

        # Operations summary
        text.append("[3] ", style="bold yellow")
        text.append("Operations  ", style="white")
        if env_data.closed_runways:
            text.append(f"{len(env_data.closed_runways)} RWY closed", style="red")
        elif env_data.ground_stops:
            text.append("GS active", style="orange1")
        else:
            text.append("All runways open", style="green")
        text.append("\n")

        # Navigation hint
        text.append("\n─" * 10 + "\n", style="dim")
        text.append("Keys: ", style="dim")
        text.append("1-3", style="cyan")
        text.append(" Select | ", style="dim")
        text.append("Q", style="cyan")
        text.append(" Back", style="dim")

    elif menu == "weather":
        # Weather submenu
        text.append("WEATHER CONTROL\n", style="bold cyan")
        text.append("─" * 16 + "\n\n", style="dim")

        # Current conditions
        text.append("[W] Wind        ", style="yellow")
        text.append(f"{env_data.wind_direction:03d}/{env_data.wind_speed_kt}kt\n", style="cyan")

        text.append("[S] Speed       ", style="yellow")
        text.append(f"{env_data.wind_speed_kt}kt\n", style="cyan")

        text.append("[V] Visibility  ", style="yellow")
        text.append(f"{env_data.visibility_sm}SM\n", style="cyan")

        text.append("[C] Ceiling     ", style="yellow")
        ceil_str = "UNL" if env_data.ceiling_ft >= 25000 else f"{env_data.ceiling_ft}ft"
        text.append(f"{ceil_str}\n", style="cyan")

        text.append("[P] Precip      ", style="yellow")
        text.append(f"{env_data.precipitation or 'NONE'}\n", style="cyan")

        # Quick sets
        text.append("\nQuick Sets:\n", style="bold dim")
        text.append("[F] VFR  ", style="green")
        text.append("[M] MVFR  ", style="yellow")
        text.append("[I] IFR  ", style="orange1")
        text.append("[L] LIFR\n", style="red")

        # Edit mode hint
        if env_data.edit_mode:
            text.append("\n", style="")
            text.append("←/→ ", style="bold cyan")
            text.append("to adjust, ", style="dim")
            text.append("Enter/Q ", style="cyan")
            text.append("to finish", style="dim")
        else:
            text.append("\n─" * 8 + "\n", style="dim")
            text.append("Q ", style="cyan")
            text.append("Back", style="dim")

    elif menu == "traffic":
        # Traffic submenu
        text.append("TRAFFIC CONTROL\n", style="bold cyan")
        text.append("─" * 15 + "\n\n", style="dim")

        # Current status
        text.append(f"Active: {env_data.total_aircraft} aircraft\n", style="dim")
        text.append(f"Spawned: {env_data.arrivals_spawned} arr / {env_data.departures_spawned} dep\n\n", style="dim")

        # Options
        text.append("[A] ", style="bold yellow")
        text.append("Spawn Arrival  ", style="white")
        text.append("(JFK B738)\n", style="dim")

        text.append("[D] ", style="bold yellow")
        text.append("Spawn Departure  ", style="white")
        text.append("(JFK→LAX)\n", style="dim")

        text.append("[E] ", style="bold yellow")
        text.append("Trigger Emergency  ", style="white")
        if env_data.emergencies_active > 0:
            text.append(f"({env_data.emergencies_active} active)\n", style="red")
        else:
            text.append("(random)\n", style="dim")

        text.append("\n─" * 8 + "\n", style="dim")
        text.append("Q ", style="cyan")
        text.append("Back", style="dim")

    elif menu == "operations":
        # Operations submenu
        text.append("OPERATIONS CONTROL\n", style="bold cyan")
        text.append("─" * 18 + "\n\n", style="dim")

        # Runway status
        text.append("[R] ", style="bold yellow")
        text.append("Toggle Runway 4L  ", style="white")
        if any(rwy == "4L" for rwy, _ in env_data.closed_runways):
            text.append("CLOSED\n", style="red")
        else:
            text.append("OPEN\n", style="green")

        # Ground stop
        text.append("[G] ", style="bold yellow")
        text.append("Ground Stop LGA   ", style="white")
        if "LGA" in env_data.ground_stops:
            text.append("ACTIVE\n", style="red")
        else:
            text.append("OFF\n", style="green")

        # Equipment
        text.append("[X] ", style="bold yellow")
        text.append("Toggle ILS        ", style="white")
        if "ILS" in env_data.failed_equipment:
            text.append("FAILED\n", style="red")
        else:
            text.append("OK\n", style="green")

        # Status section
        if env_data.closed_runways:
            text.append("\nClosed Runways:\n", style="bold red")
            for rwy, reason in env_data.closed_runways[:3]:
                text.append(f"  {rwy}: {reason}\n", style="red")

        if env_data.ground_stops:
            text.append("\nGround Stops:\n", style="bold orange1")
            for apt in env_data.ground_stops[:3]:
                text.append(f"  {apt}\n", style="orange1")

        text.append("\n─" * 9 + "\n", style="dim")
        text.append("Q ", style="cyan")
        text.append("Back", style="dim")

    return Panel(
        text,
        title="Environment Control",
        border_style="magenta",
        padding=(0, 1),
        expand=True,
    )
