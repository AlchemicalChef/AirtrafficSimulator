"""
Centralized Dispatch Checking Service.

Aggregates all dispatch eligibility checks including:
- Aircraft maintenance status (per 14 CFR 121.363)
- Airworthiness Directive compliance (per 14 CFR 39)
- Life-Limited Parts status (per 14 CFR 43.10)
- MEL deferrals (per 14 CFR 121.628)

This service integrates with the simulation to prevent dispatch of
aircraft with maintenance deficiencies.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft
    from atcsim.maintenance.ad_tracking import ADTracker
    from atcsim.maintenance.parts import PartsTracker
    from atcsim.maintenance.mel import MELTracker
    from atcsim.atc.congestion_monitor import CongestionMonitor

logger = logging.getLogger(__name__)


class DispatchBlockReason(Enum):
    """Reason why dispatch is blocked."""

    NONE = auto()
    NO_REGISTRATION = auto()  # 14 CFR 91.203
    MAINTENANCE_CHECK_DUE = auto()
    AD_OVERDUE = auto()
    PART_AT_LIMIT = auto()
    MEL_EXPIRED = auto()
    AOG = auto()
    IN_MAINTENANCE = auto()
    FERRY_ONLY = auto()
    FUEL_INSUFFICIENT = auto()
    DESTINATION_GROUND_STOP = auto()
    DESTINATION_CONGESTED = auto()


@dataclass
class DispatchCheckResult:
    """Result of a dispatch eligibility check."""

    can_dispatch: bool
    registration: str  # Physical aircraft ID (e.g., "N12345")
    callsign: str  # Radio callsign (e.g., "AAL123")
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Blocking reasons if not dispatchable
    block_reasons: list[DispatchBlockReason] = field(default_factory=list)
    block_details: list[str] = field(default_factory=list)

    # Individual check results
    aircraft_check_passed: bool = True
    ad_check_passed: bool = True
    parts_check_passed: bool = True
    mel_check_passed: bool = True
    congestion_check_passed: bool = True

    # Congestion-related delay (minutes)
    dispatch_delay_minutes: int = 0
    dispatch_delay_reason: str = ""

    # Warnings (can still dispatch but with limitations)
    warnings: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        """Allow using result as boolean."""
        return self.can_dispatch

    def summary(self) -> str:
        """Get human-readable summary."""
        if self.can_dispatch:
            if self.warnings:
                return f"{self.callsign}: DISPATCH OK with warnings - {', '.join(self.warnings)}"
            return f"{self.callsign}: DISPATCH OK"
        return f"{self.callsign}: DISPATCH BLOCKED - {', '.join(self.block_details)}"


class DispatchChecker:
    """
    Centralized dispatch checking service.

    Aggregates checks from multiple sources:
    - Aircraft.can_dispatch() - per-aircraft maintenance record
    - ADTracker.can_dispatch() - fleet-wide AD compliance
    - PartsTracker.can_dispatch() - life-limited parts status
    - MELTracker - MEL deferral status

    Per 14 CFR 121.363: The certificate holder is responsible for
    airworthiness of each aircraft it operates.
    """

    def __init__(
        self,
        ad_tracker: Optional["ADTracker"] = None,
        parts_tracker: Optional["PartsTracker"] = None,
        mel_tracker: Optional["MELTracker"] = None,
        congestion_monitor: Optional["CongestionMonitor"] = None,
        require_registration: bool = True,
    ):
        """
        Initialize dispatch checker.

        Args:
            ad_tracker: Optional AD compliance tracker
            parts_tracker: Optional parts tracking system
            mel_tracker: Optional MEL deferral tracker
            congestion_monitor: Optional congestion monitor for flow control
            require_registration: Block aircraft without registration per 14 CFR 91.203
                                  (default: True per regulations)
        """
        self._ad_tracker = ad_tracker
        self._parts_tracker = parts_tracker
        self._mel_tracker = mel_tracker
        self._congestion_monitor = congestion_monitor
        self._require_registration = require_registration

        # Statistics
        self.total_checks = 0
        self.blocks_issued = 0
        self.delays_issued = 0
        self.block_reasons_count: dict[DispatchBlockReason, int] = {}

    def set_ad_tracker(self, tracker: "ADTracker") -> None:
        """Set the AD tracker after initialization."""
        self._ad_tracker = tracker
        logger.info("DispatchChecker: AD tracker configured")

    def set_parts_tracker(self, tracker: "PartsTracker") -> None:
        """Set the parts tracker after initialization."""
        self._parts_tracker = tracker
        logger.info("DispatchChecker: Parts tracker configured")

    def set_mel_tracker(self, tracker: "MELTracker") -> None:
        """Set the MEL tracker after initialization."""
        self._mel_tracker = tracker
        logger.info("DispatchChecker: MEL tracker configured")

    def set_congestion_monitor(self, monitor: "CongestionMonitor") -> None:
        """Set the congestion monitor after initialization."""
        self._congestion_monitor = monitor
        logger.info("DispatchChecker: Congestion monitor configured")

    def check_dispatch(
        self,
        aircraft: "Aircraft",
        check_fuel: bool = False,
        check_congestion: bool = True,
    ) -> DispatchCheckResult:
        """
        Perform comprehensive dispatch check on an aircraft.

        Args:
            aircraft: Aircraft to check
            check_fuel: Whether to check fuel requirements
            check_congestion: Whether to check destination congestion

        Returns:
            DispatchCheckResult with detailed status
        """
        self.total_checks += 1

        # Get registration - required per 14 CFR 91.203
        registration = getattr(aircraft, 'registration', '') or ''

        result = DispatchCheckResult(
            can_dispatch=True,
            registration=registration,
            callsign=aircraft.callsign,
        )

        # 0. Check registration exists (14 CFR 91.203 - required for legal ops)
        if not registration:
            if self._require_registration:
                # Strict mode: block per regulations
                result.can_dispatch = False
                result.block_reasons.append(DispatchBlockReason.NO_REGISTRATION)
                result.block_details.append(
                    "No registration - 14 CFR 91.203 requires valid registration"
                )
            else:
                # Permissive mode: warn only
                result.warnings.append(
                    "No registration - 14 CFR 91.203 requires valid registration"
                )

        # 1. Check aircraft maintenance record
        self._check_aircraft_status(aircraft, result)

        # 2. Check AD compliance (fleet-wide tracker)
        self._check_ad_compliance(aircraft, result)

        # 3. Check parts status (fleet-wide tracker)
        self._check_parts_status(aircraft, result)

        # 4. Check MEL deferrals
        self._check_mel_status(aircraft, result)

        # 5. Optional fuel check
        if check_fuel:
            self._check_fuel_requirements(aircraft, result)

        # 6. Check destination congestion (per 7110.65 5-4)
        if check_congestion:
            self._check_destination_congestion(aircraft, result)

        # Update statistics
        if not result.can_dispatch:
            self.blocks_issued += 1
            for reason in result.block_reasons:
                self.block_reasons_count[reason] = (
                    self.block_reasons_count.get(reason, 0) + 1
                )
            logger.warning(
                f"DispatchChecker: {result.callsign} blocked - {result.block_details}"
            )
        elif result.warnings:
            logger.info(
                f"DispatchChecker: {result.callsign} cleared with warnings"
            )

        return result

    def _check_aircraft_status(
        self,
        aircraft: "Aircraft",
        result: DispatchCheckResult,
    ) -> None:
        """Check aircraft's own maintenance status."""
        can_dispatch, issues = aircraft.can_dispatch()

        if not can_dispatch:
            result.can_dispatch = False
            result.aircraft_check_passed = False

            # Map issues to block reasons
            for issue in issues:
                if "AOG" in issue:
                    result.block_reasons.append(DispatchBlockReason.AOG)
                elif "maintenance" in issue.lower():
                    result.block_reasons.append(DispatchBlockReason.IN_MAINTENANCE)
                elif "Airworthiness" in issue or "AD" in issue:
                    result.block_reasons.append(DispatchBlockReason.AD_OVERDUE)
                elif "check" in issue.lower():
                    result.block_reasons.append(DispatchBlockReason.MAINTENANCE_CHECK_DUE)
                elif "Ferry" in issue:
                    result.block_reasons.append(DispatchBlockReason.FERRY_ONLY)
                else:
                    result.block_reasons.append(DispatchBlockReason.MAINTENANCE_CHECK_DUE)

                result.block_details.append(issue)

        elif issues:
            # Can dispatch but with warnings
            result.warnings.extend(issues)

    def _check_ad_compliance(
        self,
        aircraft: "Aircraft",
        result: DispatchCheckResult,
    ) -> None:
        """Check Airworthiness Directive compliance."""
        if self._ad_tracker is None:
            return  # No tracker configured

        if not result.registration:
            return  # Can't check ADs without knowing the physical aircraft

        can_dispatch, ad_issues = self._ad_tracker.can_dispatch(result.registration)

        if not can_dispatch:
            result.can_dispatch = False
            result.ad_check_passed = False
            result.block_reasons.append(DispatchBlockReason.AD_OVERDUE)

            for issue in ad_issues:
                result.block_details.append(f"AD: {issue}")

    def _check_parts_status(
        self,
        aircraft: "Aircraft",
        result: DispatchCheckResult,
    ) -> None:
        """Check life-limited parts and hard-time components."""
        if self._parts_tracker is None:
            return  # No tracker configured

        if not result.registration:
            return  # Can't check parts without knowing the physical aircraft

        can_dispatch, part_issues = self._parts_tracker.can_dispatch(result.registration)

        if not can_dispatch:
            result.can_dispatch = False
            result.parts_check_passed = False
            result.block_reasons.append(DispatchBlockReason.PART_AT_LIMIT)

            for issue in part_issues:
                result.block_details.append(f"Part: {issue}")

        # Also check for parts approaching limits (warnings)
        attention = self._parts_tracker.get_parts_needing_attention(result.registration)
        if attention.get("approaching"):
            for part in attention["approaching"]:
                if hasattr(part, "part_number"):
                    result.warnings.append(
                        f"Part {part.part_number} approaching limit"
                    )

    def _check_mel_status(
        self,
        aircraft: "Aircraft",
        result: DispatchCheckResult,
    ) -> None:
        """Check MEL deferral status."""
        if self._mel_tracker is None:
            return  # No tracker configured

        if not result.registration:
            return  # Can't check MEL without knowing the physical aircraft

        # Check for expired MEL items
        if hasattr(self._mel_tracker, "get_expired_items"):
            expired = self._mel_tracker.get_expired_items(result.registration)
            if expired:
                result.can_dispatch = False
                result.mel_check_passed = False
                result.block_reasons.append(DispatchBlockReason.MEL_EXPIRED)

                for item in expired:
                    result.block_details.append(
                        f"MEL: {item.description} expired"
                    )

        # Check for active MEL items (warnings)
        if hasattr(self._mel_tracker, "get_active_items"):
            active = self._mel_tracker.get_active_items(result.registration)
            if active:
                for item in active:
                    result.warnings.append(
                        f"MEL active: {item.description}"
                    )

    def _check_fuel_requirements(
        self,
        aircraft: "Aircraft",
        result: DispatchCheckResult,
    ) -> None:
        """Check fuel requirements for dispatch."""
        if not hasattr(aircraft, "fuel_state") or aircraft.fuel_state is None:
            return

        fuel = aircraft.fuel_state

        # Check if fuel is below minimum
        if hasattr(fuel, "current_lbs") and hasattr(fuel, "min_landing_lbs"):
            if fuel.current_lbs < fuel.min_landing_lbs:
                result.can_dispatch = False
                result.block_reasons.append(DispatchBlockReason.FUEL_INSUFFICIENT)
                result.block_details.append(
                    f"Fuel {fuel.current_lbs} lbs below minimum {fuel.min_landing_lbs} lbs"
                )

    def _check_destination_congestion(
        self,
        aircraft: "Aircraft",
        result: DispatchCheckResult,
    ) -> None:
        """
        Check destination airport congestion.

        Per FAA 7110.65 5-4 Traffic Management, dispatchers should
        consider destination congestion and ground delay programs.
        """
        if self._congestion_monitor is None:
            return  # No monitor configured

        # Need destination airport
        destination = getattr(aircraft, "destination", None)
        if not destination:
            return

        origin = getattr(aircraft, "origin", None) or ""

        # Get dispatch delay from congestion monitor
        delay_min, reason = self._congestion_monitor.get_dispatch_delay(
            origin, destination
        )

        if delay_min < 0:
            # Ground stop in effect - block dispatch
            result.can_dispatch = False
            result.congestion_check_passed = False
            result.block_reasons.append(DispatchBlockReason.DESTINATION_GROUND_STOP)
            result.block_details.append(reason)
            logger.info(
                f"DispatchChecker: {result.callsign} blocked - {reason}"
            )

        elif delay_min > 0:
            # Delay required but can dispatch
            result.dispatch_delay_minutes = delay_min
            result.dispatch_delay_reason = reason
            self.delays_issued += 1

            if delay_min >= 60:
                # Significant delay - add warning
                result.warnings.append(
                    f"EDCT delay: +{delay_min}min due to {reason}"
                )
                logger.info(
                    f"DispatchChecker: {result.callsign} assigned {delay_min}min delay"
                )

            # If delay is very high, consider blocking
            if delay_min >= 120:
                result.can_dispatch = False
                result.congestion_check_passed = False
                result.block_reasons.append(DispatchBlockReason.DESTINATION_CONGESTED)
                result.block_details.append(
                    f"Excessive delay: {delay_min}min - {reason}"
                )

    def can_dispatch_quick(self, aircraft: "Aircraft") -> bool:
        """
        Quick dispatch check returning only boolean.

        Use this for high-frequency checks in simulation loops.
        """
        return self.check_dispatch(aircraft).can_dispatch

    def get_blocking_aircraft(
        self,
        aircraft_list: list["Aircraft"],
    ) -> list[DispatchCheckResult]:
        """
        Get all aircraft that cannot dispatch.

        Args:
            aircraft_list: List of aircraft to check

        Returns:
            List of DispatchCheckResults for blocked aircraft
        """
        blocked = []
        for ac in aircraft_list:
            result = self.check_dispatch(ac)
            if not result.can_dispatch:
                blocked.append(result)
        return blocked

    def get_statistics(self) -> dict:
        """Get dispatch checker statistics."""
        return {
            "total_checks": self.total_checks,
            "blocks_issued": self.blocks_issued,
            "delays_issued": self.delays_issued,
            "block_rate": (
                self.blocks_issued / self.total_checks
                if self.total_checks > 0
                else 0.0
            ),
            "delay_rate": (
                self.delays_issued / self.total_checks
                if self.total_checks > 0
                else 0.0
            ),
            "reasons": {
                reason.name: count
                for reason, count in self.block_reasons_count.items()
            },
        }


# Factory function
def create_dispatch_checker(
    ad_tracker: Optional["ADTracker"] = None,
    parts_tracker: Optional["PartsTracker"] = None,
    mel_tracker: Optional["MELTracker"] = None,
    congestion_monitor: Optional["CongestionMonitor"] = None,
    require_registration: bool = True,
) -> DispatchChecker:
    """
    Create a dispatch checker with optional trackers.

    Args:
        ad_tracker: Optional AD compliance tracker
        parts_tracker: Optional parts tracking system
        mel_tracker: Optional MEL deferral tracker
        congestion_monitor: Optional congestion monitor for flow control
        require_registration: Block aircraft without registration per 14 CFR 91.203
                              (default: True per regulations)

    Returns:
        Configured DispatchChecker instance
    """
    return DispatchChecker(
        ad_tracker=ad_tracker,
        parts_tracker=parts_tracker,
        mel_tracker=mel_tracker,
        congestion_monitor=congestion_monitor,
        require_registration=require_registration,
    )
