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
    runway_ops: Optional[RunwayOpsData] = None,
    compliance_ops: Optional["ComplianceOpsData"] = None,
) -> Layout:
    """
    Create the combined side panels layout.

    Stacks controller, crew, ground ops, FAA compliance, runway ops,
    and compliance operations panels.

    Args:
        controllers: List of controller agents
        crew_scheduler: Optional crew scheduler
        turnaround_manager: Optional turnaround manager
        validation: Optional validation collector for FAA compliance
        runway_ops: Optional runway operations data
        compliance_ops: Optional extended compliance operations data

    Returns:
        Rich Layout containing all side panels
    """
    layout = Layout()

    # Use fixed sizes to prevent jumping
    layout.split_column(
        Layout(create_controller_panel(controllers), name="controllers", size=6),
        Layout(create_crew_panel(crew_scheduler), name="crew", size=4),
        Layout(create_ground_ops_panel(turnaround_manager), name="ground", size=8),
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
