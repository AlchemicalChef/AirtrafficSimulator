"""
Validation Metrics Collector for demo simulations.

Collects and aggregates performance metrics from all agents
to validate system behavior and display human factors effects.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.agents.pilot import PilotAgent
    from atcsim.agents.controller import ControllerAgent

logger = logging.getLogger(__name__)


@dataclass
class PilotMetrics:
    """Aggregated metrics for a pilot agent."""

    callsign: str
    clearances_received: int = 0
    clearances_complied: int = 0
    readbacks_correct: int = 0
    readbacks_total: int = 0
    tcas_tas_received: int = 0
    tcas_ras_received: int = 0
    tcas_responses_correct: int = 0
    weather_deviations: int = 0
    errors_made: int = 0
    fatigue_level: str = "NORMAL"

    @property
    def compliance_rate(self) -> float:
        """Calculate clearance compliance rate."""
        if self.clearances_received == 0:
            return 1.0
        return self.clearances_complied / self.clearances_received

    @property
    def readback_accuracy(self) -> float:
        """Calculate readback accuracy rate."""
        if self.readbacks_total == 0:
            return 1.0
        return self.readbacks_correct / self.readbacks_total

    @property
    def tcas_response_rate(self) -> float:
        """Calculate TCAS response rate."""
        total_ra = self.tcas_ras_received
        if total_ra == 0:
            return 1.0
        return self.tcas_responses_correct / total_ra


@dataclass
class ControllerMetrics:
    """Aggregated metrics for a controller agent."""

    position_id: str
    facility: str
    clearances_issued: int = 0
    requests_handled: int = 0
    handoffs_initiated: int = 0
    handoffs_accepted: int = 0
    conflicts_detected: int = 0
    conflicts_resolved: int = 0
    safety_alerts: int = 0
    workload_samples: int = 0
    workload_sum: float = 0.0
    peak_aircraft: int = 0
    current_aircraft: int = 0
    fatigue_level: str = "NORMAL"
    experience_level: str = "STANDARD"

    @property
    def average_workload(self) -> float:
        """Calculate average workload level."""
        if self.workload_samples == 0:
            return 0.0
        return self.workload_sum / self.workload_samples

    @property
    def conflict_resolution_rate(self) -> float:
        """Calculate conflict resolution rate."""
        if self.conflicts_detected == 0:
            return 1.0
        return self.conflicts_resolved / self.conflicts_detected


@dataclass
class SafetyMetrics:
    """Aggregate safety metrics across all agents."""

    conflicts_by_severity: dict[str, int] = field(
        default_factory=lambda: {"NONE": 0, "ADVISORY": 0, "CAUTION": 0, "WARNING": 0, "VIOLATION": 0}
    )
    separation_violations: int = 0
    tcas_ras_total: int = 0
    tcas_ras_successful: int = 0
    near_misses: int = 0
    emergencies_declared: int = 0
    diversions: int = 0
    go_arounds: int = 0

    @property
    def tcas_success_rate(self) -> float:
        """Calculate TCAS RA success rate."""
        if self.tcas_ras_total == 0:
            return 1.0
        return self.tcas_ras_successful / self.tcas_ras_total


@dataclass
class HumanFactorsMetrics:
    """Human factors tracking across the simulation."""

    # Fatigue tracking by hour
    fatigue_by_hour: dict[int, dict[str, int]] = field(
        default_factory=lambda: {
            1: {"RESTED": 0, "NORMAL": 0, "FATIGUED": 0, "EXHAUSTED": 0},
            2: {"RESTED": 0, "NORMAL": 0, "FATIGUED": 0, "EXHAUSTED": 0},
            3: {"RESTED": 0, "NORMAL": 0, "FATIGUED": 0, "EXHAUSTED": 0},
            4: {"RESTED": 0, "NORMAL": 0, "FATIGUED": 0, "EXHAUSTED": 0},
        }
    )

    # Error correlation
    errors_at_fatigue_level: dict[str, int] = field(
        default_factory=lambda: {"RESTED": 0, "NORMAL": 0, "FATIGUED": 0, "EXHAUSTED": 0}
    )

    # Workload impact
    workload_samples_by_hour: dict[int, list[float]] = field(
        default_factory=lambda: {1: [], 2: [], 3: [], 4: []}
    )


@dataclass
class ValidationMetrics:
    """Complete validation metrics for a demo run."""

    start_time: datetime = field(default_factory=datetime.now)
    duration_seconds: float = 0.0

    # Per-agent metrics
    pilot_metrics: dict[str, PilotMetrics] = field(default_factory=dict)
    controller_metrics: dict[str, ControllerMetrics] = field(default_factory=dict)

    # Aggregate metrics
    safety: SafetyMetrics = field(default_factory=SafetyMetrics)
    human_factors: HumanFactorsMetrics = field(default_factory=HumanFactorsMetrics)

    # Hourly summaries
    hourly_aircraft_count: dict[int, int] = field(
        default_factory=lambda: {1: 0, 2: 0, 3: 0, 4: 0}
    )
    hourly_clearances: dict[int, int] = field(
        default_factory=lambda: {1: 0, 2: 0, 3: 0, 4: 0}
    )
    hourly_conflicts: dict[int, int] = field(
        default_factory=lambda: {1: 0, 2: 0, 3: 0, 4: 0}
    )


class ValidationCollector:
    """
    Collects validation metrics from all simulation agents.

    Provides methods to:
    - Collect metrics from pilot and controller agents
    - Track safety events
    - Monitor human factors degradation
    - Generate hourly and final reports
    """

    def __init__(self):
        """Initialize the validation collector."""
        self.metrics = ValidationMetrics()
        self._current_hour = 1
        self._sim_seconds = 0.0

    def update_time(self, sim_seconds: float) -> None:
        """Update simulation time for hourly tracking."""
        self._sim_seconds = sim_seconds
        self.metrics.duration_seconds = sim_seconds
        self._current_hour = min(4, int(sim_seconds / 3600) + 1)

    def collect_pilot_metrics(
        self,
        pilot: "PilotAgent",
    ) -> None:
        """
        Collect metrics from a pilot agent.

        Args:
            pilot: PilotAgent to collect from
        """
        callsign = pilot.callsign

        if callsign not in self.metrics.pilot_metrics:
            self.metrics.pilot_metrics[callsign] = PilotMetrics(callsign=callsign)

        pm = self.metrics.pilot_metrics[callsign]

        # Get pilot statistics
        stats = pilot.get_statistics()

        pm.clearances_received = stats.get("clearances_received", 0)
        pm.clearances_complied = stats.get("clearances_complied", 0)
        pm.readbacks_correct = stats.get("readbacks_correct", 0)
        pm.readbacks_total = stats.get("readbacks_total", 0)
        pm.tcas_tas_received = stats.get("traffic_advisories", 0)
        pm.tcas_ras_received = stats.get("resolution_advisories", 0)
        pm.tcas_responses_correct = stats.get("ra_compliances", 0)
        pm.weather_deviations = stats.get("weather_deviations_requested", 0)
        pm.errors_made = stats.get("errors_made", 0)
        pm.fatigue_level = stats.get("fatigue_level", "NORMAL")

        # Track errors by fatigue
        if pm.errors_made > 0:
            self.metrics.human_factors.errors_at_fatigue_level[pm.fatigue_level] += 1

    def collect_controller_metrics(
        self,
        controller: "ControllerAgent",
    ) -> None:
        """
        Collect metrics from a controller agent.

        Args:
            controller: ControllerAgent to collect from
        """
        position_id = controller.position_id

        if position_id not in self.metrics.controller_metrics:
            self.metrics.controller_metrics[position_id] = ControllerMetrics(
                position_id=position_id,
                facility=controller.facility,
            )

        cm = self.metrics.controller_metrics[position_id]

        # Get controller statistics
        stats = controller.get_statistics()

        cm.clearances_issued = stats.get("clearances_issued", 0)
        cm.requests_handled = stats.get("requests_processed", 0)
        cm.handoffs_initiated = stats.get("handoffs_initiated", 0)
        cm.handoffs_accepted = stats.get("handoffs_accepted", 0)
        cm.conflicts_detected = stats.get("conflicts_detected", 0)
        cm.conflicts_resolved = stats.get("conflicts_resolved", 0)
        cm.safety_alerts = stats.get("safety_alerts_processed", 0)
        cm.current_aircraft = len(controller.tracked_aircraft)
        cm.peak_aircraft = max(cm.peak_aircraft, cm.current_aircraft)
        cm.fatigue_level = stats.get("fatigue_level", "NORMAL")
        cm.experience_level = stats.get("experience_level", "STANDARD")

        # Track workload
        workload = stats.get("workload_level", 0.5)
        cm.workload_samples += 1
        cm.workload_sum += workload

        # Track hourly workload
        if self._current_hour in self.metrics.human_factors.workload_samples_by_hour:
            self.metrics.human_factors.workload_samples_by_hour[self._current_hour].append(
                workload
            )

    def record_conflict(
        self,
        severity: str,
        resolved: bool = False,
    ) -> None:
        """Record a conflict event."""
        if severity in self.metrics.safety.conflicts_by_severity:
            self.metrics.safety.conflicts_by_severity[severity] += 1

        if severity in ("WARNING", "VIOLATION"):
            self.metrics.hourly_conflicts[self._current_hour] += 1

        if severity == "VIOLATION":
            self.metrics.safety.separation_violations += 1

    def record_tcas_ra(
        self,
        successful: bool,
    ) -> None:
        """Record a TCAS RA event."""
        self.metrics.safety.tcas_ras_total += 1
        if successful:
            self.metrics.safety.tcas_ras_successful += 1

    def record_emergency(
        self,
        emergency_type: str,
    ) -> None:
        """Record an emergency event."""
        self.metrics.safety.emergencies_declared += 1
        if emergency_type == "DIVERT":
            self.metrics.safety.diversions += 1
        elif emergency_type == "GO_AROUND":
            self.metrics.safety.go_arounds += 1

    def update_hourly_counts(
        self,
        aircraft_count: int,
        clearances: int,
    ) -> None:
        """Update hourly aggregate counts."""
        self.metrics.hourly_aircraft_count[self._current_hour] = aircraft_count
        self.metrics.hourly_clearances[self._current_hour] += clearances

    def get_hourly_summary(self, hour: int) -> dict[str, Any]:
        """Get summary for a specific hour."""
        if hour < 1 or hour > 4:
            return {}

        # Aggregate pilot metrics
        pilots_active = len(self.metrics.pilot_metrics)
        total_compliance = sum(
            pm.compliance_rate for pm in self.metrics.pilot_metrics.values()
        )
        avg_compliance = total_compliance / pilots_active if pilots_active > 0 else 1.0

        total_readback = sum(
            pm.readback_accuracy for pm in self.metrics.pilot_metrics.values()
        )
        avg_readback = total_readback / pilots_active if pilots_active > 0 else 1.0

        # Aggregate controller metrics
        controllers_active = len(self.metrics.controller_metrics)
        total_workload = sum(
            cm.average_workload for cm in self.metrics.controller_metrics.values()
        )
        avg_workload = total_workload / controllers_active if controllers_active > 0 else 0.0

        return {
            "hour": hour,
            "aircraft_count": self.metrics.hourly_aircraft_count.get(hour, 0),
            "clearances_issued": self.metrics.hourly_clearances.get(hour, 0),
            "conflicts": self.metrics.hourly_conflicts.get(hour, 0),
            "pilot_compliance_rate": avg_compliance,
            "pilot_readback_accuracy": avg_readback,
            "controller_avg_workload": avg_workload,
        }

    def get_final_summary(self) -> dict[str, Any]:
        """Get final validation summary."""
        # Aggregate all pilot metrics
        total_pilots = len(self.metrics.pilot_metrics)
        if total_pilots > 0:
            avg_compliance = sum(
                pm.compliance_rate for pm in self.metrics.pilot_metrics.values()
            ) / total_pilots
            avg_readback = sum(
                pm.readback_accuracy for pm in self.metrics.pilot_metrics.values()
            ) / total_pilots
            avg_tcas = sum(
                pm.tcas_response_rate for pm in self.metrics.pilot_metrics.values()
            ) / total_pilots
        else:
            avg_compliance = avg_readback = avg_tcas = 1.0

        # Aggregate all controller metrics
        total_controllers = len(self.metrics.controller_metrics)
        if total_controllers > 0:
            avg_workload = sum(
                cm.average_workload for cm in self.metrics.controller_metrics.values()
            ) / total_controllers
            total_clearances = sum(
                cm.clearances_issued for cm in self.metrics.controller_metrics.values()
            )
            peak_aircraft = max(
                cm.peak_aircraft for cm in self.metrics.controller_metrics.values()
            )
        else:
            avg_workload = 0.0
            total_clearances = 0
            peak_aircraft = 0

        return {
            "duration_seconds": self.metrics.duration_seconds,
            "duration_hours": self.metrics.duration_seconds / 3600,
            "pilots": {
                "count": total_pilots,
                "avg_compliance_rate": avg_compliance,
                "avg_readback_accuracy": avg_readback,
                "avg_tcas_response_rate": avg_tcas,
            },
            "controllers": {
                "count": total_controllers,
                "avg_workload": avg_workload,
                "total_clearances": total_clearances,
                "peak_aircraft": peak_aircraft,
            },
            "safety": {
                "separation_violations": self.metrics.safety.separation_violations,
                "tcas_ras": self.metrics.safety.tcas_ras_total,
                "tcas_success_rate": self.metrics.safety.tcas_success_rate,
                "emergencies": self.metrics.safety.emergencies_declared,
                "conflicts_by_severity": self.metrics.safety.conflicts_by_severity,
            },
            "human_factors": {
                "errors_by_fatigue": self.metrics.human_factors.errors_at_fatigue_level,
            },
            "hourly": {
                hour: self.get_hourly_summary(hour)
                for hour in range(1, 5)
            },
        }

    def format_summary_text(self) -> str:
        """Format a text summary for display."""
        summary = self.get_final_summary()

        lines = [
            "=" * 60,
            "VALIDATION SUMMARY",
            "=" * 60,
            f"Duration: {summary['duration_hours']:.1f} hours",
            "",
            "PILOT PERFORMANCE",
            f"  Pilots: {summary['pilots']['count']}",
            f"  Compliance Rate: {summary['pilots']['avg_compliance_rate']:.1%}",
            f"  Readback Accuracy: {summary['pilots']['avg_readback_accuracy']:.1%}",
            f"  TCAS Response Rate: {summary['pilots']['avg_tcas_response_rate']:.1%}",
            "",
            "CONTROLLER PERFORMANCE",
            f"  Controllers: {summary['controllers']['count']}",
            f"  Avg Workload: {summary['controllers']['avg_workload']:.2f}",
            f"  Total Clearances: {summary['controllers']['total_clearances']}",
            f"  Peak Aircraft: {summary['controllers']['peak_aircraft']}",
            "",
            "SAFETY METRICS",
            f"  Separation Violations: {summary['safety']['separation_violations']}",
            f"  TCAS RAs: {summary['safety']['tcas_ras']}",
            f"  TCAS Success Rate: {summary['safety']['tcas_success_rate']:.1%}",
            f"  Emergencies: {summary['safety']['emergencies']}",
            "",
            "CONFLICTS BY SEVERITY",
        ]

        for severity, count in summary['safety']['conflicts_by_severity'].items():
            if count > 0:
                lines.append(f"  {severity}: {count}")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)
