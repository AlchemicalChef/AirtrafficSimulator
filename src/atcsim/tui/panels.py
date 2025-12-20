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
    max_display: int = 8,
) -> Panel:
    """
    Create the ground operations panel.

    Shows active turnarounds with gate, aircraft, activity, and time remaining.

    Args:
        turnaround_manager: Optional turnaround manager for live data
        max_display: Maximum number of operations to display

    Returns:
        Rich Panel with ground ops status
    """
    text = Text()

    if turnaround_manager:
        all_ops = turnaround_manager.get_active_operations()
        ops = all_ops[:max_display]

        if not ops:
            text.append("No active turnarounds", style="dim")
        else:
            # Header
            text.append("Gate  Aircraft  Activity    Time\n", style="bold dim")
            text.append("─" * 32 + "\n", style="dim")

            for i, op in enumerate(ops):
                gate = op.get('gate', '?')[:5]
                reg = op.get('registration', '?')[:8]
                activity = op.get('activity', '?')[:11]
                remaining = op.get('remaining_min', 0)

                # Color based on time remaining
                time_style = "green"
                if remaining <= 5:
                    time_style = "yellow"
                if remaining <= 2:
                    time_style = "red"

                text.append(f"{gate:<5} ", style="cyan")
                text.append(f"{reg:<8} ", style="magenta")
                text.append(f"{activity:<11} ", style="white")
                text.append(f"{remaining:3}m", style=time_style)

                if i < len(ops) - 1:
                    text.append("\n")

            # Show count if more ops exist
            if len(all_ops) > max_display:
                text.append(f"\n... +{len(all_ops) - max_display} more", style="dim")
    else:
        text.append("No ground data", style="dim")

    return Panel(
        text,
        title="Ground Ops",
        border_style="green",
        padding=(0, 1),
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
) -> Layout:
    """
    Create the combined side panels layout.

    Stacks controller, crew, and ground ops panels vertically.

    Args:
        controllers: List of controller agents
        crew_scheduler: Optional crew scheduler
        turnaround_manager: Optional turnaround manager

    Returns:
        Rich Layout containing all side panels
    """
    layout = Layout()

    # Use fixed sizes to prevent jumping
    layout.split_column(
        Layout(create_controller_panel(controllers), name="controllers", size=8),
        Layout(create_crew_panel(crew_scheduler), name="crew", size=5),
        Layout(create_ground_ops_panel(turnaround_manager), name="ground", size=15),
    )

    return layout
