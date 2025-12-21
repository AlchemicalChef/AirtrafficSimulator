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
class FAAComplianceMetrics:
    """
    FAA 7110.65 compliance metrics tracking.

    Tracks adherence to key regulatory requirements.
    """

    # Readback validation (FAA 7110.65 2-1-20)
    readbacks_validated: int = 0
    readbacks_correct: int = 0
    readbacks_partial: int = 0
    readbacks_incorrect: int = 0

    # CRAFT clearance compliance (FAA 7110.65 3-1-2)
    craft_clearances_issued: int = 0
    craft_clearances_complete: int = 0
    craft_clearances_incomplete: int = 0

    # Speed limit compliance (FAR 91.117)
    speed_validations: int = 0
    speed_violations: int = 0

    # Separation standards (FAA 7110.65 Chapter 5)
    separation_checks: int = 0
    rvsm_violations: int = 0
    diagonal_separation_checks: int = 0
    diagonal_separation_violations: int = 0

    # RVR-dependent separation (FAA 7110.65 3-9/3-10)
    rvr_separation_checks: int = 0
    rvr_separation_violations: int = 0

    # Emergency procedures (FAA 7110.65 Chapter 10)
    lost_comms_events: int = 0
    medical_emergencies: int = 0
    fuel_emergencies: int = 0

    # Weather transitions (FAA 7110.65 5-4-9)
    vmc_to_imc_transitions: int = 0
    special_vfr_clearances: int = 0

    @property
    def readback_accuracy(self) -> float:
        """Calculate readback accuracy rate."""
        if self.readbacks_validated == 0:
            return 1.0
        return self.readbacks_correct / self.readbacks_validated

    @property
    def craft_compliance_rate(self) -> float:
        """Calculate CRAFT clearance compliance rate."""
        if self.craft_clearances_issued == 0:
            return 1.0
        return self.craft_clearances_complete / self.craft_clearances_issued

    @property
    def speed_compliance_rate(self) -> float:
        """Calculate speed limit compliance rate."""
        if self.speed_validations == 0:
            return 1.0
        return (self.speed_validations - self.speed_violations) / self.speed_validations

    @property
    def overall_compliance_score(self) -> float:
        """Calculate overall FAA compliance score (0.0 - 1.0)."""
        scores = [
            self.readback_accuracy,
            self.craft_compliance_rate,
            self.speed_compliance_rate,
        ]
        if self.separation_checks > 0:
            sep_rate = (self.separation_checks - self.rvsm_violations - self.diagonal_separation_violations) / self.separation_checks
            scores.append(sep_rate)

        return sum(scores) / len(scores) if scores else 1.0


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
    faa_compliance: FAAComplianceMetrics = field(default_factory=FAAComplianceMetrics)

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

    # =========================================================================
    # FAA COMPLIANCE RECORDING METHODS
    # =========================================================================

    def record_readback(
        self,
        is_correct: bool,
        is_partial: bool = False,
    ) -> None:
        """Record a readback validation event (FAA 7110.65 2-1-20)."""
        fc = self.metrics.faa_compliance
        fc.readbacks_validated += 1
        if is_correct:
            fc.readbacks_correct += 1
        elif is_partial:
            fc.readbacks_partial += 1
        else:
            fc.readbacks_incorrect += 1

    def record_craft_clearance(
        self,
        is_complete: bool,
    ) -> None:
        """Record a CRAFT clearance issuance (FAA 7110.65 3-1-2)."""
        fc = self.metrics.faa_compliance
        fc.craft_clearances_issued += 1
        if is_complete:
            fc.craft_clearances_complete += 1
        else:
            fc.craft_clearances_incomplete += 1

    def record_speed_validation(
        self,
        is_violation: bool,
    ) -> None:
        """Record a speed limit validation (FAR 91.117)."""
        fc = self.metrics.faa_compliance
        fc.speed_validations += 1
        if is_violation:
            fc.speed_violations += 1

    def record_separation_check(
        self,
        check_type: str,
        is_violation: bool,
    ) -> None:
        """
        Record a separation check.

        Args:
            check_type: "RVSM", "DIAGONAL", "RVR", or "STANDARD"
            is_violation: Whether separation was violated
        """
        fc = self.metrics.faa_compliance
        fc.separation_checks += 1

        if check_type == "RVSM" and is_violation:
            fc.rvsm_violations += 1
        elif check_type == "DIAGONAL":
            fc.diagonal_separation_checks += 1
            if is_violation:
                fc.diagonal_separation_violations += 1
        elif check_type == "RVR":
            fc.rvr_separation_checks += 1
            if is_violation:
                fc.rvr_separation_violations += 1

    def record_lost_comms(self) -> None:
        """Record a lost communications event (FAA 7110.65 10-6)."""
        self.metrics.faa_compliance.lost_comms_events += 1

    def record_medical_emergency(self) -> None:
        """Record a medical emergency (FAA 7110.65 10-4)."""
        self.metrics.faa_compliance.medical_emergencies += 1

    def record_fuel_emergency(self) -> None:
        """Record a fuel emergency."""
        self.metrics.faa_compliance.fuel_emergencies += 1

    def record_weather_transition(self) -> None:
        """Record a VMC to IMC transition (FAA 7110.65 5-4-9)."""
        self.metrics.faa_compliance.vmc_to_imc_transitions += 1

    def record_special_vfr(self) -> None:
        """Record a Special VFR clearance (FAA 7110.65 5-4-8)."""
        self.metrics.faa_compliance.special_vfr_clearances += 1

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
            "faa_compliance": {
                "overall_score": self.metrics.faa_compliance.overall_compliance_score,
                "readback_accuracy": self.metrics.faa_compliance.readback_accuracy,
                "craft_compliance": self.metrics.faa_compliance.craft_compliance_rate,
                "speed_compliance": self.metrics.faa_compliance.speed_compliance_rate,
                "readbacks": {
                    "validated": self.metrics.faa_compliance.readbacks_validated,
                    "correct": self.metrics.faa_compliance.readbacks_correct,
                    "partial": self.metrics.faa_compliance.readbacks_partial,
                    "incorrect": self.metrics.faa_compliance.readbacks_incorrect,
                },
                "separation": {
                    "checks": self.metrics.faa_compliance.separation_checks,
                    "rvsm_violations": self.metrics.faa_compliance.rvsm_violations,
                    "diagonal_violations": self.metrics.faa_compliance.diagonal_separation_violations,
                    "rvr_violations": self.metrics.faa_compliance.rvr_separation_violations,
                },
                "emergencies": {
                    "lost_comms": self.metrics.faa_compliance.lost_comms_events,
                    "medical": self.metrics.faa_compliance.medical_emergencies,
                    "fuel": self.metrics.faa_compliance.fuel_emergencies,
                },
                "weather": {
                    "vmc_to_imc": self.metrics.faa_compliance.vmc_to_imc_transitions,
                    "special_vfr": self.metrics.faa_compliance.special_vfr_clearances,
                },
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

        # FAA Compliance section
        faa = summary.get('faa_compliance', {})
        lines.extend([
            "FAA 7110.65 COMPLIANCE",
            f"  Overall Score: {faa.get('overall_score', 1.0):.1%}",
            f"  Readback Accuracy: {faa.get('readback_accuracy', 1.0):.1%}",
            f"  CRAFT Compliance: {faa.get('craft_compliance', 1.0):.1%}",
            f"  Speed Compliance: {faa.get('speed_compliance', 1.0):.1%}",
        ])

        sep = faa.get('separation', {})
        if sep.get('checks', 0) > 0:
            lines.append(f"  Separation Checks: {sep.get('checks', 0)}")
            if sep.get('rvsm_violations', 0) > 0:
                lines.append(f"    RVSM Violations: {sep.get('rvsm_violations', 0)}")
            if sep.get('diagonal_violations', 0) > 0:
                lines.append(f"    Diagonal Violations: {sep.get('diagonal_violations', 0)}")
            if sep.get('rvr_violations', 0) > 0:
                lines.append(f"    RVR Violations: {sep.get('rvr_violations', 0)}")

        emerg = faa.get('emergencies', {})
        if any(emerg.values()):
            lines.append("  Emergencies Handled:")
            if emerg.get('lost_comms', 0) > 0:
                lines.append(f"    Lost Comms: {emerg.get('lost_comms', 0)}")
            if emerg.get('medical', 0) > 0:
                lines.append(f"    Medical: {emerg.get('medical', 0)}")
            if emerg.get('fuel', 0) > 0:
                lines.append(f"    Fuel: {emerg.get('fuel', 0)}")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)
