r"""
Maintenance state machine implementing TLA+ actions.

This module provides state transition functions that implement
the actions defined in MaintenanceScheduling.tla:
- LogFlight: Record a completed flight
- CompleteACheck/CCheck/DCheck: Complete maintenance checks
- SendToMaintenance: Put aircraft in maintenance
- GroundAircraft: Ground aircraft due to compliance issue
- AdvanceDay: Advance simulation time

These actions maintain the safety invariants when used correctly.

References:
- MaintenanceScheduling.tla specification
- 14 CFR 121.367: Maintenance programs
r"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, auto
from typing import List, Optional, Tuple

from atcsim.maintenance.check_types import CheckType, get_check_interval
from atcsim.maintenance.tracker import MaintenanceRecord, DispatchStatus
from atcsim.maintenance.mel import MELItem, MELCategory, MELTracker
from atcsim.maintenance.airworthiness import AirworthinessDirective
from atcsim.maintenance.compliance_checker import ComplianceChecker


logger = logging.getLogger(__name__)


# =============================================================================
# Action Results
# =============================================================================

class ActionResult(Enum):
    """Result of a state machine action.r"""
    SUCCESS = auto()
    PRECONDITION_FAILED = auto()
    SAFETY_VIOLATION = auto()
    INVALID_STATE = auto()


@dataclass
class ActionOutcome:
    """Outcome of a state machine action.r"""
    result: ActionResult
    message: str
    previous_state: Optional[DispatchStatus] = None
    new_state: Optional[DispatchStatus] = None


# =============================================================================
# Maintenance State Machine
# =============================================================================

class MaintenanceStateMachine:
    r"""
    State machine implementing TLA+ maintenance actions.

    This class provides methods that correspond to the TLA+ actions
    in MaintenanceScheduling.tla, ensuring safety invariants are
    maintained during state transitions.
    r"""

    def __init__(self, compliance_checker: Optional[ComplianceChecker] = None):
        self.compliance_checker = compliance_checker or ComplianceChecker()

    # -------------------------------------------------------------------------
    # TLA+ Action: LogFlight
    # -------------------------------------------------------------------------

    def log_flight(
        self,
        record: MaintenanceRecord,
        flight_hours: float,
        flight_cycles: int = 1,
        mel_items: Optional[List[MELItem]] = None,
        open_ads: Optional[List[AirworthinessDirective]] = None,
    ) -> ActionOutcome:
        r"""
        LogFlight(ac, hours) ==
            /\ dispatchStatus[ac] = "AVAILABLE"
            /\ CanDispatch(ac)
            /\ hours > 0
            /\ aircraftHours' = [aircraftHours EXCEPT ![ac] = @ + hours]
            /\ aircraftCycles' = [aircraftCycles EXCEPT ![ac] = @ + 1]
            /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = @ + hours]
            /\ hoursSinceCCheck' = [hoursSinceCCheck EXCEPT ![ac] = @ + hours]
            /\ hoursSinceDCheck' = [hoursSinceDCheck EXCEPT ![ac] = @ + hours]

        Record a completed flight, incrementing all hour/cycle counters.

        Args:
            record: Aircraft maintenance record to update
            flight_hours: Duration of flight in hours
            flight_cycles: Number of cycles (takeoff/landing pairs), default 1
            mel_items: List of MEL items for dispatch check
            open_ads: List of open ADs for dispatch check

        Returns:
            ActionOutcome with result and updated state
        r"""
        mel_items = mel_items or []
        open_ads = open_ads or []

        # Precondition: dispatchStatus[ac] = "AVAILABLE"
        if record.dispatch_status != DispatchStatus.AVAILABLE:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message=f"Aircraft must be AVAILABLE to log flight, is {record.dispatch_status.name}",
                previous_state=record.dispatch_status,
            )

        # Precondition: CanDispatch(ac)
        can_dispatch, reasons = self.compliance_checker.can_dispatch(
            record, mel_items, open_ads
        )
        if not can_dispatch:
            return ActionOutcome(
                result=ActionResult.SAFETY_VIOLATION,
                message=f"Aircraft cannot dispatch: {'; '.join(reasons)}",
                previous_state=record.dispatch_status,
            )

        # Precondition: hours > 0
        if flight_hours <= 0:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message="Flight hours must be positive",
            )

        # Apply state changes
        record.total_airframe_hours += flight_hours
        record.total_cycles += flight_cycles
        record.hours_since_a_check += flight_hours
        record.hours_since_c_check += flight_hours
        record.hours_since_d_check += flight_hours

        # Update engine hours if tracked
        for engine in record.engines:
            engine.hours_since_overhaul += flight_hours
            engine.cycles_since_overhaul += flight_cycles

        # Update landing gear cycles if tracked
        if record.landing_gear:
            record.landing_gear.cycles_since_overhaul += flight_cycles

        record.last_flight_date = datetime.now()

        logger.info(
            f"{record.tail_number}: Logged flight {flight_hours:.1f}h, "
            f"total now {record.total_airframe_hours:.1f}h / {record.total_cycles} cycles"
        )

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message=f"Flight logged: {flight_hours:.1f}h, {flight_cycles} cycle(s)",
            previous_state=record.dispatch_status,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # TLA+ Action: CompleteACheck
    # -------------------------------------------------------------------------

    def complete_a_check(self, record: MaintenanceRecord) -> ActionOutcome:
        r"""
        CompleteACheck(ac) ==
            /\ dispatchStatus[ac] = "IN_MAINTENANCE"
            /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = 0]
            /\ daysSinceACheck' = [daysSinceACheck EXCEPT ![ac] = 0]
            /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "AVAILABLE"]

        Complete an A-check, resetting A-check counters only.
        r"""
        # Precondition: dispatchStatus[ac] = "IN_MAINTENANCE"
        if record.dispatch_status != DispatchStatus.IN_MAINTENANCE:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message=f"Aircraft must be IN_MAINTENANCE, is {record.dispatch_status.name}",
                previous_state=record.dispatch_status,
            )

        previous_state = record.dispatch_status

        # Reset A-check counters only
        record.hours_since_a_check = 0.0
        record.days_since_a_check = 0
        record.last_a_check_date = datetime.now()

        # Return to service
        record.dispatch_status = DispatchStatus.AVAILABLE
        record.is_airworthy = True

        logger.info(f"{record.tail_number}: A-check completed, returned to service")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message="A-check completed, aircraft returned to service",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # TLA+ Action: CompleteCCheck
    # -------------------------------------------------------------------------

    def complete_c_check(self, record: MaintenanceRecord) -> ActionOutcome:
        r"""
        CompleteCCheck(ac) ==
            /\ dispatchStatus[ac] = "IN_MAINTENANCE"
            /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = 0]
            /\ hoursSinceCCheck' = [hoursSinceCCheck EXCEPT ![ac] = 0]
            /\ daysSinceACheck' = [daysSinceACheck EXCEPT ![ac] = 0]
            /\ daysSinceCCheck' = [daysSinceCCheck EXCEPT ![ac] = 0]
            /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "AVAILABLE"]

        Complete a C-check, resetting both A-check and C-check counters.
        Per check hierarchy, C-check encompasses A-check work.
        r"""
        if record.dispatch_status != DispatchStatus.IN_MAINTENANCE:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message=f"Aircraft must be IN_MAINTENANCE, is {record.dispatch_status.name}",
                previous_state=record.dispatch_status,
            )

        previous_state = record.dispatch_status

        # Reset A-check and C-check counters (C-check includes A-check work)
        record.hours_since_a_check = 0.0
        record.hours_since_c_check = 0.0
        record.days_since_a_check = 0
        record.days_since_c_check = 0
        record.last_a_check_date = datetime.now()
        record.last_c_check_date = datetime.now()

        # Return to service
        record.dispatch_status = DispatchStatus.AVAILABLE
        record.is_airworthy = True

        logger.info(f"{record.tail_number}: C-check completed, returned to service")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message="C-check completed, aircraft returned to service",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # TLA+ Action: CompleteDCheck
    # -------------------------------------------------------------------------

    def complete_d_check(self, record: MaintenanceRecord) -> ActionOutcome:
        r"""
        CompleteDCheck(ac) ==
            /\ dispatchStatus[ac] = "IN_MAINTENANCE"
            /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = 0]
            /\ hoursSinceCCheck' = [hoursSinceCCheck EXCEPT ![ac] = 0]
            /\ hoursSinceDCheck' = [hoursSinceDCheck EXCEPT ![ac] = 0]
            /\ daysSinceACheck' = [daysSinceACheck EXCEPT ![ac] = 0]
            /\ daysSinceCCheck' = [daysSinceCCheck EXCEPT ![ac] = 0]
            /\ daysSinceDCheck' = [daysSinceDCheck EXCEPT ![ac] = 0]
            /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "AVAILABLE"]

        Complete a D-check, resetting ALL check counters.
        D-check is comprehensive and encompasses all lower checks.
        r"""
        if record.dispatch_status != DispatchStatus.IN_MAINTENANCE:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message=f"Aircraft must be IN_MAINTENANCE, is {record.dispatch_status.name}",
                previous_state=record.dispatch_status,
            )

        previous_state = record.dispatch_status

        # Reset ALL check counters (D-check is comprehensive)
        record.hours_since_a_check = 0.0
        record.hours_since_c_check = 0.0
        record.hours_since_d_check = 0.0
        record.days_since_a_check = 0
        record.days_since_c_check = 0
        record.days_since_d_check = 0
        record.last_a_check_date = datetime.now()
        record.last_c_check_date = datetime.now()
        record.last_d_check_date = datetime.now()

        # Return to service
        record.dispatch_status = DispatchStatus.AVAILABLE
        record.is_airworthy = True

        logger.info(f"{record.tail_number}: D-check completed, returned to service")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message="D-check completed, aircraft returned to service",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )

    def complete_check(
        self,
        record: MaintenanceRecord,
        check_type: CheckType,
    ) -> ActionOutcome:
        """Complete a maintenance check of the specified type.r"""
        if check_type == CheckType.A_CHECK:
            return self.complete_a_check(record)
        elif check_type == CheckType.C_CHECK:
            return self.complete_c_check(record)
        elif check_type == CheckType.D_CHECK:
            return self.complete_d_check(record)
        else:
            return ActionOutcome(
                result=ActionResult.INVALID_STATE,
                message=f"Unknown check type: {check_type}",
            )

    # -------------------------------------------------------------------------
    # TLA+ Action: SendToMaintenance
    # -------------------------------------------------------------------------

    def send_to_maintenance(self, record: MaintenanceRecord) -> ActionOutcome:
        r"""
        SendToMaintenance(ac) ==
            /\ dispatchStatus[ac] \in {"AVAILABLE", "AOG", "GROUNDED"}
            /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "IN_MAINTENANCE"]

        Send aircraft to maintenance facility.
        r"""
        valid_states = {
            DispatchStatus.AVAILABLE,
            DispatchStatus.AOG,
            DispatchStatus.GROUNDED_AD,
            DispatchStatus.GROUNDED_CHECK_DUE,
            DispatchStatus.MEL_RESTRICTED,
        }

        if record.dispatch_status not in valid_states:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message=f"Cannot send to maintenance from {record.dispatch_status.name}",
                previous_state=record.dispatch_status,
            )

        previous_state = record.dispatch_status
        record.dispatch_status = DispatchStatus.IN_MAINTENANCE

        logger.info(f"{record.tail_number}: Sent to maintenance")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message="Aircraft sent to maintenance",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # TLA+ Action: GroundAircraft
    # -------------------------------------------------------------------------

    def ground_aircraft(
        self,
        record: MaintenanceRecord,
        reason: str,
        mel_items: Optional[List[MELItem]] = None,
        open_ads: Optional[List[AirworthinessDirective]] = None,
    ) -> ActionOutcome:
        r"""
        GroundAircraft(ac) ==
            /\ dispatchStatus[ac] = "AVAILABLE"
            /\ (CheckOverdue(ac) \/ HasGroundingAD(ac) \/ MELExpired(ac))
            /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "GROUNDED"]

        Ground an aircraft due to compliance issue.
        r"""
        mel_items = mel_items or []
        open_ads = open_ads or []

        if record.dispatch_status != DispatchStatus.AVAILABLE:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message=f"Aircraft must be AVAILABLE to ground, is {record.dispatch_status.name}",
                previous_state=record.dispatch_status,
            )

        # Verify there's a valid grounding reason
        check_overdue = self.compliance_checker.check_overdue(record)
        has_grounding_ad = self.compliance_checker.has_grounding_ad(record, open_ads)
        mel_expired = self.compliance_checker.mel_expired(record, mel_items)

        if not (check_overdue or has_grounding_ad or mel_expired):
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message="No valid grounding reason (check, AD, or MEL issue)",
                previous_state=record.dispatch_status,
            )

        previous_state = record.dispatch_status

        # Determine appropriate grounded status
        if has_grounding_ad:
            record.dispatch_status = DispatchStatus.GROUNDED_AD
        elif check_overdue:
            record.dispatch_status = DispatchStatus.GROUNDED_CHECK_DUE
        else:
            record.dispatch_status = DispatchStatus.AOG

        record.is_airworthy = False

        logger.warning(f"{record.tail_number}: GROUNDED - {reason}")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message=f"Aircraft grounded: {reason}",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # TLA+ Action: Return to Service
    # -------------------------------------------------------------------------

    def return_to_service(
        self,
        record: MaintenanceRecord,
        mel_items: Optional[List[MELItem]] = None,
        open_ads: Optional[List[AirworthinessDirective]] = None,
    ) -> ActionOutcome:
        r"""
        Return aircraft to service after maintenance or grounding cleared.
        Verifies all safety invariants before allowing return.
        r"""
        mel_items = mel_items or []
        open_ads = open_ads or []

        if record.dispatch_status == DispatchStatus.AVAILABLE:
            return ActionOutcome(
                result=ActionResult.PRECONDITION_FAILED,
                message="Aircraft already AVAILABLE",
                previous_state=record.dispatch_status,
            )

        # Verify can dispatch
        can_dispatch, reasons = self.compliance_checker.can_dispatch(
            record, mel_items, open_ads
        )

        if not can_dispatch:
            # Allow return with MEL restrictions
            if len(reasons) == 1 and "MEL" in reasons[0] and not self.compliance_checker.mel_expired(record, mel_items):
                previous_state = record.dispatch_status
                record.dispatch_status = DispatchStatus.MEL_RESTRICTED
                record.is_airworthy = True
                logger.info(f"{record.tail_number}: Returned to service with MEL restrictions")
                return ActionOutcome(
                    result=ActionResult.SUCCESS,
                    message="Aircraft returned to service with MEL restrictions",
                    previous_state=previous_state,
                    new_state=record.dispatch_status,
                )

            return ActionOutcome(
                result=ActionResult.SAFETY_VIOLATION,
                message=f"Cannot return to service: {'; '.join(reasons)}",
                previous_state=record.dispatch_status,
            )

        previous_state = record.dispatch_status
        record.dispatch_status = DispatchStatus.AVAILABLE
        record.is_airworthy = True

        logger.info(f"{record.tail_number}: Returned to service")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message="Aircraft returned to service",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # TLA+ Action: AdvanceDay
    # -------------------------------------------------------------------------

    def advance_day(
        self,
        record: MaintenanceRecord,
        mel_items: Optional[List[MELItem]] = None,
    ) -> ActionOutcome:
        r"""
        AdvanceDay ==
            /\ daysSinceACheck' = [ac \in Aircraft |-> daysSinceACheck[ac] + 1]
            /\ daysSinceCCheck' = [ac \in Aircraft |-> daysSinceCCheck[ac] + 1]
            /\ daysSinceDCheck' = [ac \in Aircraft |-> daysSinceDCheck[ac] + 1]
            /\ melItems' = [ac \in Aircraft |->
                            {[item EXCEPT !.daysRemaining = @ - 1]
                             : item \in melItems[ac]}]

        Advance simulation by one day, updating calendar-based counters.
        r"""
        mel_items = mel_items or []

        # Increment days since checks
        record.days_since_a_check += 1
        record.days_since_c_check += 1
        record.days_since_d_check += 1

        # Decrement MEL days remaining (handled by MELItem.days_remaining property)
        expired_count = 0
        for item in mel_items:
            if item.aircraft_tail == record.tail_number and item.is_active:
                if item.is_expired():
                    expired_count += 1

        message = f"Day advanced. Days since A:{record.days_since_a_check} C:{record.days_since_c_check} D:{record.days_since_d_check}"

        if expired_count > 0:
            message += f". WARNING: {expired_count} MEL item(s) expired!"

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message=message,
            previous_state=record.dispatch_status,
            new_state=record.dispatch_status,
        )

    # -------------------------------------------------------------------------
    # Batch Operations
    # -------------------------------------------------------------------------

    def advance_days(
        self,
        record: MaintenanceRecord,
        days: int,
        mel_items: Optional[List[MELItem]] = None,
    ) -> ActionOutcome:
        """Advance simulation by multiple days.r"""
        mel_items = mel_items or []

        record.days_since_a_check += days
        record.days_since_c_check += days
        record.days_since_d_check += days

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message=f"Advanced {days} days",
            previous_state=record.dispatch_status,
            new_state=record.dispatch_status,
        )

    def set_aog(self, record: MaintenanceRecord, reason: str) -> ActionOutcome:
        """Set aircraft to AOG (Aircraft On Ground) status.r"""
        previous_state = record.dispatch_status
        record.dispatch_status = DispatchStatus.AOG
        record.is_airworthy = False

        logger.warning(f"{record.tail_number}: AOG - {reason}")

        return ActionOutcome(
            result=ActionResult.SUCCESS,
            message=f"Aircraft AOG: {reason}",
            previous_state=previous_state,
            new_state=record.dispatch_status,
        )
