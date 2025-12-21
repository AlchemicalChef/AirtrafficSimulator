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
) -> Layout:
    """
    Create the combined side panels layout.

    Stacks controller, crew, ground ops, and FAA compliance panels vertically.

    Args:
        controllers: List of controller agents
        crew_scheduler: Optional crew scheduler
        turnaround_manager: Optional turnaround manager
        validation: Optional validation collector for FAA compliance

    Returns:
        Rich Layout containing all side panels
    """
    layout = Layout()

    # Use fixed sizes to prevent jumping
    layout.split_column(
        Layout(create_controller_panel(controllers), name="controllers", size=7),
        Layout(create_crew_panel(crew_scheduler), name="crew", size=4),
        Layout(create_ground_ops_panel(turnaround_manager), name="ground", size=10),
        Layout(create_faa_compliance_panel(validation), name="faa", size=10),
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
