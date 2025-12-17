"""
Comprehensive tests for crew scheduling and Part 117 compliance.

Tests cover:
- Part 117 constants validation
- CrewBase timezone handling
- FDP limit calculation by start time and segment count
- Augmented crew extensions by facility class
- Crew registration and management
- Legality checking (all failure modes)
- Duty cycle state transitions
- Fatigue management
- Query methods for available crew

Target: ~35 test cases with thorough coverage of Part 117 compliance logic.
"""

import pytest
from datetime import datetime, timezone, timedelta

from atcsim.agents.crew_scheduling import (
    CrewScheduler,
    CrewDutyState,
    CrewBase,
    CrewStatus,
    RestFacilityClass,
    FatigueRiskLevel,
    LegalityCheckResult,
    create_crew_member,
    create_crew_base,
    get_max_fdp_minutes,
    get_augmented_extension_minutes,
    calculate_required_rest,
    # Constants
    MIN_REST_PERIOD_MINUTES,
    REDUCED_REST_PERIOD_MINUTES,
    MIN_REST_PRIOR_TO_FDP,
    MAX_FLIGHT_TIME_7_DAY,
    MAX_FLIGHT_TIME_28_DAY,
    MAX_FLIGHT_TIME_365_DAY,
    MAX_FLIGHT_TIME_UNAUGMENTED,
    MAX_FLIGHT_TIME_AUGMENTED_CLASS_1,
    MAX_FLIGHT_TIME_AUGMENTED_CLASS_2,
    MAX_FLIGHT_TIME_AUGMENTED_CLASS_3,
)


# =============================================================================
# Test Part 117 Constants
# =============================================================================

class TestPart117Constants:
    """Test Part 117 regulatory constants are correctly defined."""

    def test_rest_period_constants(self):
        """TC-CREW-001: Verify rest period constants match Part 117."""
        assert MIN_REST_PERIOD_MINUTES == 600  # 10 hours
        assert REDUCED_REST_PERIOD_MINUTES == 540  # 9 hours
        assert MIN_REST_PRIOR_TO_FDP == 480  # 8 hours

    def test_cumulative_flight_time_limits(self):
        """TC-CREW-002: Verify cumulative flight time limits match Part 117."""
        assert MAX_FLIGHT_TIME_7_DAY == 4200  # 70 hours
        assert MAX_FLIGHT_TIME_28_DAY == 6000  # 100 hours
        assert MAX_FLIGHT_TIME_365_DAY == 72000  # 1200 hours

    def test_flight_time_per_fdp_limits(self):
        """TC-CREW-003: Verify per-FDP flight time limits match Part 117."""
        assert MAX_FLIGHT_TIME_UNAUGMENTED == 540  # 9 hours
        assert MAX_FLIGHT_TIME_AUGMENTED_CLASS_1 == 780  # 13 hours
        assert MAX_FLIGHT_TIME_AUGMENTED_CLASS_2 == 720  # 12 hours
        assert MAX_FLIGHT_TIME_AUGMENTED_CLASS_3 == 660  # 11 hours


# =============================================================================
# Test CrewBase Timezone Handling
# =============================================================================

class TestCrewBase:
    """Test CrewBase timezone conversion and local time handling."""

    def test_crew_base_creation(self, jfk_base: CrewBase):
        """TC-CREW-004: Create crew base with timezone offset."""
        assert jfk_base.code == "JFK"
        assert jfk_base.name == "John F. Kennedy International"
        assert jfk_base.timezone_offset == -240  # -4 hours in minutes

    def test_local_time_conversion(self, jfk_base: CrewBase):
        """TC-CREW-005: Convert UTC time to local time at base."""
        utc_time = datetime(2025, 6, 15, 16, 0, 0, tzinfo=timezone.utc)  # 4pm UTC
        local_time = jfk_base.local_time(utc_time)

        # Should be 12pm local (UTC-4)
        assert local_time.hour == 12
        assert local_time.minute == 0

    def test_local_hour_calculation(self, jfk_base: CrewBase, lax_base: CrewBase):
        """TC-CREW-006: Calculate local hour for FDP limit lookup."""
        utc_time = datetime(2025, 6, 15, 12, 0, 0, tzinfo=timezone.utc)  # Noon UTC

        # JFK: noon UTC = 8am local (UTC-4)
        assert jfk_base.local_hour(utc_time) == 8

        # LAX: noon UTC = 5am local (UTC-7)
        assert lax_base.local_hour(utc_time) == 5

    def test_positive_timezone_offset(self, dxb_base: CrewBase):
        """TC-CREW-007: Handle positive timezone offsets correctly."""
        utc_time = datetime(2025, 6, 15, 20, 0, 0, tzinfo=timezone.utc)  # 8pm UTC
        local_time = dxb_base.local_time(utc_time)

        # Should be midnight local (UTC+4)
        assert local_time.hour == 0
        assert local_time.day == 16  # Next day


# =============================================================================
# Test FDP Limit Calculations
# =============================================================================

class TestFDPLimits:
    """Test get_max_fdp_minutes() by start time and segment count."""

    def test_early_morning_start_single_segment(self):
        """TC-CREW-008: FDP limit for early morning start (0000-0459), 1 segment."""
        # Early morning (2am)
        assert get_max_fdp_minutes(2, 1) == 540  # 9 hours

    def test_early_morning_start_multiple_segments(self):
        """TC-CREW-009: FDP limit for early morning start, multiple segments."""
        assert get_max_fdp_minutes(3, 2) == 540  # 9 hours
        assert get_max_fdp_minutes(3, 3) == 510  # 8.5 hours
        assert get_max_fdp_minutes(4, 4) == 480  # 8 hours (4+)

    def test_morning_start_limits(self):
        """TC-CREW-010: FDP limit for morning start (0500-1259)."""
        assert get_max_fdp_minutes(7, 1) == 780  # 13 hours
        assert get_max_fdp_minutes(7, 2) == 750  # 12.5 hours
        assert get_max_fdp_minutes(7, 3) == 720  # 12 hours
        assert get_max_fdp_minutes(7, 5) == 690  # 11.5 hours (4+)

    def test_afternoon_start_limits(self):
        """TC-CREW-011: FDP limit for afternoon start (1300-1659)."""
        assert get_max_fdp_minutes(14, 1) == 720  # 12 hours
        assert get_max_fdp_minutes(14, 2) == 690  # 11.5 hours
        assert get_max_fdp_minutes(14, 3) == 660  # 11 hours
        assert get_max_fdp_minutes(14, 6) == 630  # 10.5 hours (4+)

    def test_evening_start_limits(self):
        """TC-CREW-012: FDP limit for evening start (1700-2359)."""
        assert get_max_fdp_minutes(19, 1) == 660  # 11 hours
        assert get_max_fdp_minutes(19, 2) == 630  # 10.5 hours
        assert get_max_fdp_minutes(19, 3) == 600  # 10 hours
        assert get_max_fdp_minutes(19, 7) == 570  # 9.5 hours (4+)

    def test_boundary_hours(self):
        """TC-CREW-013: Test boundary hours between time periods."""
        # Boundary at hour 5 (early morning -> morning)
        assert get_max_fdp_minutes(4, 1) == 540
        assert get_max_fdp_minutes(5, 1) == 780

        # Boundary at hour 13 (morning -> afternoon)
        assert get_max_fdp_minutes(12, 1) == 780
        assert get_max_fdp_minutes(13, 1) == 720

        # Boundary at hour 17 (afternoon -> evening)
        assert get_max_fdp_minutes(16, 1) == 720
        assert get_max_fdp_minutes(17, 1) == 660


# =============================================================================
# Test Augmented Extensions
# =============================================================================

class TestAugmentedExtensions:
    """Test get_augmented_extension_minutes() by facility class."""

    def test_class_1_extension(self):
        """TC-CREW-014: Class 1 rest facility provides 3-hour extension."""
        assert get_augmented_extension_minutes(RestFacilityClass.CLASS_1) == 180

    def test_class_2_extension(self):
        """TC-CREW-015: Class 2 rest facility provides 2-hour extension."""
        assert get_augmented_extension_minutes(RestFacilityClass.CLASS_2) == 120

    def test_class_3_extension(self):
        """TC-CREW-016: Class 3 rest facility provides 1-hour extension."""
        assert get_augmented_extension_minutes(RestFacilityClass.CLASS_3) == 60

    def test_no_rest_facility(self):
        """TC-CREW-017: No rest facility provides no extension."""
        assert get_augmented_extension_minutes(RestFacilityClass.NONE) == 0


# =============================================================================
# Test CrewScheduler Registration
# =============================================================================

class TestCrewSchedulerRegistration:
    """Test register_crew() and register_base()."""

    def test_register_crew(self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState):
        """TC-CREW-018: Register a crew member successfully."""
        crew_scheduler.register_crew(rested_crew)

        retrieved = crew_scheduler.get_crew(rested_crew.crew_id)
        assert retrieved is not None
        assert retrieved.crew_id == rested_crew.crew_id
        assert retrieved.name == "John Smith"

    def test_register_multiple_crew(self, crew_scheduler: CrewScheduler, jfk_base: CrewBase):
        """TC-CREW-019: Register multiple crew members."""
        crew1 = create_crew_member("Crew One", "CAPTAIN", jfk_base, "c1")
        crew2 = create_crew_member("Crew Two", "FIRST_OFFICER", jfk_base, "c2")

        crew_scheduler.register_crew(crew1)
        crew_scheduler.register_crew(crew2)

        all_crew = crew_scheduler.get_all_crew()
        assert len(all_crew) == 2

    def test_register_base(self, crew_scheduler: CrewScheduler, dxb_base: CrewBase):
        """TC-CREW-020: Register a crew base."""
        crew_scheduler.register_base(dxb_base)

        retrieved = crew_scheduler.get_base("DXB")
        assert retrieved is not None
        assert retrieved.code == "DXB"
        assert retrieved.name == "Dubai International"

    def test_unregister_crew(self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState):
        """TC-CREW-021: Unregister a crew member."""
        crew_scheduler.register_crew(rested_crew)

        removed = crew_scheduler.unregister_crew(rested_crew.crew_id)
        assert removed is not None
        assert removed.crew_id == rested_crew.crew_id

        # Should no longer be retrievable
        assert crew_scheduler.get_crew(rested_crew.crew_id) is None


# =============================================================================
# Test Legality Checking - All Failure Modes
# =============================================================================

class TestLegalityChecking:
    """Test check_legality() for all violation conditions."""

    def test_crew_not_found(self, crew_scheduler: CrewScheduler):
        """TC-CREW-022: Legality check fails for non-existent crew."""
        result = crew_scheduler.check_legality("nonexistent-crew", 120)

        assert not result.is_legal
        assert "not found" in result.violations[0].lower()

    def test_invalid_status_resting(self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState):
        """TC-CREW-023: Crew in RESTING status cannot be assigned to flight."""
        crew_scheduler.register_crew(rested_crew)

        result = crew_scheduler.check_legality(rested_crew.crew_id, 120)

        assert not result.is_legal
        assert any("invalid status" in v.lower() for v in result.violations)

    def test_invalid_status_flying(self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState):
        """TC-CREW-024: Crew already FLYING cannot be assigned to another flight."""
        on_duty_crew.status = CrewStatus.FLYING
        crew_scheduler.register_crew(on_duty_crew)

        result = crew_scheduler.check_legality(on_duty_crew.crew_id, 120)

        assert not result.is_legal
        assert any("invalid status" in v.lower() for v in result.violations)

    def test_fatigue_declared(self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState):
        """TC-CREW-025: Crew with fatigue declaration cannot fly."""
        on_duty_crew.has_declared_fatigue = True
        crew_scheduler.register_crew(on_duty_crew)

        result = crew_scheduler.check_legality(on_duty_crew.crew_id, 120)

        assert not result.is_legal
        assert any("fatigue" in v.lower() for v in result.violations)

    def test_fdp_exceeded(self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState):
        """TC-CREW-026: Flight duration exceeds remaining FDP."""
        on_duty_crew.fdp_remaining_minutes = 60
        crew_scheduler.register_crew(on_duty_crew)

        # Try to assign 2-hour flight with only 1 hour FDP remaining
        result = crew_scheduler.check_legality(on_duty_crew.crew_id, 120)

        assert not result.is_legal
        assert any("fdp exceeded" in v.lower() for v in result.violations)

    def test_flight_time_exceeded(self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState):
        """TC-CREW-027: Flight duration exceeds remaining flight time in FDP."""
        on_duty_crew.fdp_remaining_minutes = 600  # Plenty of FDP
        on_duty_crew.flight_time_remaining_minutes = 60  # But only 1 hour flight time left
        crew_scheduler.register_crew(on_duty_crew)

        result = crew_scheduler.check_legality(on_duty_crew.crew_id, 120)

        assert not result.is_legal
        assert any("flight time exceeded" in v.lower() for v in result.violations)

    def test_insufficient_rest(self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState):
        """TC-CREW-028: Crew with insufficient rest cannot fly."""
        rested_crew.status = CrewStatus.ON_DUTY  # Make eligible for assignment
        rested_crew.rest_duration_minutes = 300  # Only 5 hours rest (need 10)
        rested_crew.fdp_remaining_minutes = 600
        crew_scheduler.register_crew(rested_crew)

        result = crew_scheduler.check_legality(rested_crew.crew_id, 120)

        assert not result.is_legal
        assert any("insufficient rest" in v.lower() for v in result.violations)

    def test_7day_limit_exceeded(
        self, crew_scheduler: CrewScheduler, crew_near_7day_limit: CrewDutyState
    ):
        """TC-CREW-029: Flight would exceed 7-day cumulative limit."""
        crew_near_7day_limit.status = CrewStatus.ON_DUTY
        crew_near_7day_limit.fdp_remaining_minutes = 600
        crew_scheduler.register_crew(crew_near_7day_limit)

        # Crew has 68 hours, trying to add 3 hours (limit is 70)
        result = crew_scheduler.check_legality(crew_near_7day_limit.crew_id, 180)

        assert not result.is_legal
        assert any("7-day limit exceeded" in v.lower() for v in result.violations)

    def test_28day_limit_exceeded(
        self, crew_scheduler: CrewScheduler, crew_near_28day_limit: CrewDutyState
    ):
        """TC-CREW-030: Flight would exceed 28-day cumulative limit."""
        crew_near_28day_limit.status = CrewStatus.ON_DUTY
        crew_near_28day_limit.fdp_remaining_minutes = 600
        crew_scheduler.register_crew(crew_near_28day_limit)

        # Crew has 98 hours, trying to add 3 hours (limit is 100)
        result = crew_scheduler.check_legality(crew_near_28day_limit.crew_id, 180)

        assert not result.is_legal
        assert any("28-day limit exceeded" in v.lower() for v in result.violations)

    def test_legal_flight_assignment(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-031: Crew meets all requirements and is legal to fly."""
        crew_scheduler.register_crew(on_duty_crew)

        # 2-hour flight, crew has 10 hours FDP remaining, well within limits
        result = crew_scheduler.check_legality(on_duty_crew.crew_id, 120)

        assert result.is_legal
        assert len(result.violations) == 0

    def test_warnings_low_fdp_buffer(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-032: Warning generated when FDP buffer is low."""
        on_duty_crew.fdp_remaining_minutes = 135  # 2:15 remaining
        crew_scheduler.register_crew(on_duty_crew)

        # 2-hour flight leaves only 15 minutes buffer
        result = crew_scheduler.check_legality(on_duty_crew.crew_id, 120)

        assert result.is_legal
        assert any("30 minutes" in w.lower() for w in result.warnings)

    def test_warnings_approaching_7day_limit(
        self, crew_scheduler: CrewScheduler, crew_near_7day_limit: CrewDutyState
    ):
        """TC-CREW-033: Warning when approaching 7-day limit."""
        crew_near_7day_limit.status = CrewStatus.ON_DUTY
        crew_near_7day_limit.fdp_remaining_minutes = 600
        crew_scheduler.register_crew(crew_near_7day_limit)

        # 1-hour flight - legal but close to 7-day limit (68 + 1 = 69/70)
        result = crew_scheduler.check_legality(crew_near_7day_limit.crew_id, 60)

        assert result.is_legal
        assert any("approaching 7-day limit" in w.lower() for w in result.warnings)


# =============================================================================
# Test Duty Cycle State Transitions
# =============================================================================

class TestDutyCycle:
    """Test report_for_duty(), assign_to_flight(), begin_flight(), complete_flight()."""

    def test_report_for_duty_success(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, base_time: datetime
    ):
        """TC-CREW-034: Crew reports for duty successfully."""
        crew_scheduler.register_crew(rested_crew)

        success = crew_scheduler.report_for_duty(rested_crew.crew_id, planned_segments=2)

        assert success
        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        assert crew.status == CrewStatus.ON_DUTY
        assert crew.duty_start_time is not None
        assert crew.fdp_remaining_minutes > 0
        assert crew.segments_today == 0

    def test_report_for_duty_insufficient_rest(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState
    ):
        """TC-CREW-035: Cannot report for duty with insufficient rest."""
        rested_crew.rest_duration_minutes = 300  # Only 5 hours
        crew_scheduler.register_crew(rested_crew)

        success = crew_scheduler.report_for_duty(rested_crew.crew_id)

        assert not success
        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        assert crew.status == CrewStatus.RESTING  # Still resting

    def test_report_for_duty_with_fatigue_declaration(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState
    ):
        """TC-CREW-036: Cannot report for duty with active fatigue declaration."""
        rested_crew.has_declared_fatigue = True
        crew_scheduler.register_crew(rested_crew)

        success = crew_scheduler.report_for_duty(rested_crew.crew_id)

        assert not success

    def test_assign_to_flight_success(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-037: Assign crew to flight successfully."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.assign_to_flight(
            on_duty_crew.crew_id, "AA100", 180
        )

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.assigned_flight == "AA100"
        assert crew.assigned_flight_duration_minutes == 180

    def test_assign_to_flight_already_assigned(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-038: Cannot assign crew already assigned to another flight."""
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA100", 180)

        # Try to assign to another flight
        success = crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA200", 90)

        assert not success

    def test_begin_flight_success(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-039: Begin flight successfully."""
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA100", 180)

        success = crew_scheduler.begin_flight(on_duty_crew.crew_id)

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.status == CrewStatus.FLYING

    def test_begin_flight_without_assignment(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-040: Cannot begin flight without assignment."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.begin_flight(on_duty_crew.crew_id)

        assert not success

    def test_complete_flight_updates_times(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-041: Complete flight updates all time tracking."""
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA100", 180)
        crew_scheduler.begin_flight(on_duty_crew.crew_id)

        initial_fdp = on_duty_crew.fdp_remaining_minutes
        initial_ft = on_duty_crew.flight_time_remaining_minutes
        initial_7day = on_duty_crew.flight_time_7_day

        success = crew_scheduler.complete_flight(on_duty_crew.crew_id)

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.status == CrewStatus.ON_DUTY
        assert crew.assigned_flight is None
        assert crew.fdp_remaining_minutes == initial_fdp - 180
        assert crew.flight_time_remaining_minutes == initial_ft - 180
        assert crew.flight_time_7_day == initial_7day + 180
        assert crew.segments_today == 1
        assert crew.flights_completed == 1

    def test_complete_flight_updates_fatigue_risk(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-042: Complete flight updates fatigue risk level."""
        on_duty_crew.fdp_remaining_minutes = 200  # Will be 20 min after flight
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA100", 180)
        crew_scheduler.begin_flight(on_duty_crew.crew_id)

        crew_scheduler.complete_flight(on_duty_crew.crew_id)

        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.fatigue_risk_level == FatigueRiskLevel.HIGH

    def test_end_duty_success(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-043: End duty and begin rest successfully."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.end_duty(on_duty_crew.crew_id)

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.status == CrewStatus.RESTING
        assert crew.rest_duration_minutes == 0
        assert crew.last_rest_end is not None

    def test_end_duty_with_flight_assignment(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-044: Cannot end duty while assigned to flight."""
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA100", 180)

        success = crew_scheduler.end_duty(on_duty_crew.crew_id)

        assert not success


# =============================================================================
# Test Fatigue Management
# =============================================================================

class TestFatigueManagement:
    """Test declare_fatigue() and remove_from_duty()."""

    def test_declare_fatigue_on_duty(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-045: Crew can declare fatigue while on duty."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.declare_fatigue(on_duty_crew.crew_id, "feeling unwell")

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.has_declared_fatigue
        assert crew.fatigue_risk_level == FatigueRiskLevel.HIGH

    def test_declare_fatigue_increments_metric(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-046: Fatigue declaration increments metrics."""
        crew_scheduler.register_crew(on_duty_crew)

        initial_metrics = crew_scheduler.get_metrics()
        initial_count = initial_metrics["fatigue_declarations"]

        crew_scheduler.declare_fatigue(on_duty_crew.crew_id)

        updated_metrics = crew_scheduler.get_metrics()
        assert updated_metrics["fatigue_declarations"] == initial_count + 1

    def test_declare_fatigue_while_resting(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState
    ):
        """TC-CREW-047: Cannot declare fatigue while resting."""
        crew_scheduler.register_crew(rested_crew)

        success = crew_scheduler.declare_fatigue(rested_crew.crew_id)

        assert not success

    def test_remove_from_duty_after_fatigue(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-048: Remove crew from duty after fatigue declaration."""
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.declare_fatigue(on_duty_crew.crew_id)

        success = crew_scheduler.remove_from_duty(on_duty_crew.crew_id)

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.status == CrewStatus.RESTING
        assert not crew.has_declared_fatigue  # Cleared on removal

    def test_remove_from_duty_clears_assignment(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-049: Remove from duty clears flight assignment."""
        crew_scheduler.register_crew(on_duty_crew)
        crew_scheduler.assign_to_flight(on_duty_crew.crew_id, "AA100", 180)
        crew_scheduler.declare_fatigue(on_duty_crew.crew_id)

        crew_scheduler.remove_from_duty(on_duty_crew.crew_id)

        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.assigned_flight is None

    def test_remove_from_duty_without_fatigue_declaration(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-050: Cannot remove from duty without fatigue declaration."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.remove_from_duty(on_duty_crew.crew_id)

        assert not success


# =============================================================================
# Test Augmented Operations
# =============================================================================

class TestAugmentedOperations:
    """Test configure_augmented() for extended operations."""

    def test_configure_augmented_class_1(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-051: Configure Class 1 augmented operations."""
        crew_scheduler.register_crew(on_duty_crew)
        initial_fdp = on_duty_crew.fdp_remaining_minutes

        success = crew_scheduler.configure_augmented(
            on_duty_crew.crew_id, RestFacilityClass.CLASS_1
        )

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.is_augmented
        assert crew.rest_facility_class == RestFacilityClass.CLASS_1
        assert crew.fdp_remaining_minutes == initial_fdp + 180  # +3 hours
        assert crew.flight_time_remaining_minutes == MAX_FLIGHT_TIME_AUGMENTED_CLASS_1

    def test_configure_augmented_class_2(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-052: Configure Class 2 augmented operations."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.configure_augmented(
            on_duty_crew.crew_id, RestFacilityClass.CLASS_2
        )

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.rest_facility_class == RestFacilityClass.CLASS_2
        assert crew.flight_time_remaining_minutes == MAX_FLIGHT_TIME_AUGMENTED_CLASS_2

    def test_configure_augmented_class_3(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-053: Configure Class 3 augmented operations."""
        crew_scheduler.register_crew(on_duty_crew)
        initial_fdp = on_duty_crew.fdp_remaining_minutes

        success = crew_scheduler.configure_augmented(
            on_duty_crew.crew_id, RestFacilityClass.CLASS_3
        )

        assert success
        crew = crew_scheduler.get_crew(on_duty_crew.crew_id)
        assert crew.fdp_remaining_minutes == initial_fdp + 60  # +1 hour
        assert crew.flight_time_remaining_minutes == MAX_FLIGHT_TIME_AUGMENTED_CLASS_3

    def test_configure_augmented_requires_facility(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-054: Cannot configure augmented with no rest facility."""
        crew_scheduler.register_crew(on_duty_crew)

        success = crew_scheduler.configure_augmented(
            on_duty_crew.crew_id, RestFacilityClass.NONE
        )

        assert not success

    def test_configure_augmented_already_configured(
        self, crew_scheduler: CrewScheduler, augmented_crew: CrewDutyState
    ):
        """TC-CREW-055: Cannot reconfigure already augmented crew."""
        crew_scheduler.register_crew(augmented_crew)

        success = crew_scheduler.configure_augmented(
            augmented_crew.crew_id, RestFacilityClass.CLASS_2
        )

        assert not success

    def test_augmented_crew_long_haul_legality(
        self, crew_scheduler: CrewScheduler, augmented_crew: CrewDutyState, long_haul_flight: dict
    ):
        """TC-CREW-056: Augmented crew is legal for long-haul flight."""
        crew_scheduler.register_crew(augmented_crew)

        # 12-hour flight - illegal for unaugmented, legal for Class 1 augmented
        result = crew_scheduler.check_legality(
            augmented_crew.crew_id, long_haul_flight["duration_minutes"]
        )

        assert result.is_legal

    def test_report_for_duty_with_augmentation(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, base_time: datetime
    ):
        """TC-CREW-057: Report for duty then configure augmentation."""
        crew_scheduler.register_crew(rested_crew)
        crew_scheduler.report_for_duty(rested_crew.crew_id)

        # Now configure augmentation
        success = crew_scheduler.configure_augmented(
            rested_crew.crew_id, RestFacilityClass.CLASS_1
        )

        assert success


# =============================================================================
# Test Query Methods
# =============================================================================

class TestQueryMethods:
    """Test get_available_crew() and get_crew_needing_rest()."""

    def test_get_available_crew_basic(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-058: Get available crew for a flight."""
        crew_scheduler.register_crew(on_duty_crew)

        available = crew_scheduler.get_available_crew(120)

        assert len(available) == 1
        assert available[0].crew_id == on_duty_crew.crew_id

    def test_get_available_crew_filters_resting(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-059: Available crew excludes resting crew."""
        crew_scheduler.register_crew(rested_crew)  # RESTING
        crew_scheduler.register_crew(on_duty_crew)  # ON_DUTY

        available = crew_scheduler.get_available_crew(120)

        assert len(available) == 1
        assert available[0].crew_id == on_duty_crew.crew_id

    def test_get_available_crew_filters_illegal(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState, fatigued_crew: CrewDutyState
    ):
        """TC-CREW-060: Available crew excludes crew not legal to fly."""
        crew_scheduler.register_crew(on_duty_crew)  # Legal
        crew_scheduler.register_crew(fatigued_crew)  # Only 90 min FDP remaining

        # 2-hour flight - fatigued crew is illegal
        available = crew_scheduler.get_available_crew(120)

        assert len(available) == 1
        assert available[0].crew_id == on_duty_crew.crew_id

    def test_get_available_crew_by_base(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState, augmented_crew: CrewDutyState
    ):
        """TC-CREW-061: Get available crew filtered by base."""
        crew_scheduler.register_crew(on_duty_crew)  # JFK base
        crew_scheduler.register_crew(augmented_crew)  # LAX base

        # Filter for JFK only
        available = crew_scheduler.get_available_crew(120, base_code="JFK")

        assert len(available) == 1
        assert available[0].crew_id == on_duty_crew.crew_id

    def test_get_crew_needing_rest(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState, fatigued_crew: CrewDutyState
    ):
        """TC-CREW-062: Get crew members approaching FDP limits."""
        crew_scheduler.register_crew(on_duty_crew)  # 600 min remaining
        crew_scheduler.register_crew(fatigued_crew)  # 90 min remaining

        needing_rest = crew_scheduler.get_crew_needing_rest()

        # Only fatigued crew (< 120 minutes remaining)
        assert len(needing_rest) == 1
        assert needing_rest[0].crew_id == fatigued_crew.crew_id

    def test_get_resting_crew(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-063: Get all resting crew members."""
        crew_scheduler.register_crew(rested_crew)  # RESTING
        crew_scheduler.register_crew(on_duty_crew)  # ON_DUTY

        resting = crew_scheduler.get_resting_crew()

        assert len(resting) == 1
        assert resting[0].crew_id == rested_crew.crew_id

    def test_get_crew_by_base(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState, augmented_crew: CrewDutyState
    ):
        """TC-CREW-064: Get all crew at a specific base."""
        crew_scheduler.register_crew(on_duty_crew)  # JFK
        crew_scheduler.register_crew(augmented_crew)  # LAX

        jfk_crew = crew_scheduler.get_crew_by_base("JFK")

        assert len(jfk_crew) == 1
        assert jfk_crew[0].crew_id == on_duty_crew.crew_id


# =============================================================================
# Test Integration Scenarios
# =============================================================================

class TestIntegrationScenarios:
    """Test complete duty cycles and realistic scenarios."""

    def test_complete_duty_cycle(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, crew_flights: list
    ):
        """TC-CREW-065: Complete duty cycle from rest to rest."""
        crew_scheduler.register_crew(rested_crew)

        # 1. Report for duty
        assert crew_scheduler.report_for_duty(rested_crew.crew_id, planned_segments=4)

        # 2. Fly all four legs
        for flight in crew_flights:
            # Assign
            assert crew_scheduler.assign_to_flight(
                rested_crew.crew_id,
                flight["flight_id"],
                flight["duration_minutes"]
            )

            # Begin
            assert crew_scheduler.begin_flight(rested_crew.crew_id)

            # Complete
            assert crew_scheduler.complete_flight(rested_crew.crew_id)

        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        assert crew.segments_today == 4
        assert crew.flights_completed == 4

        # 3. End duty
        assert crew_scheduler.end_duty(rested_crew.crew_id)
        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        assert crew.status == CrewStatus.RESTING

    def test_time_accumulation_across_duty_periods(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, base_time: datetime
    ):
        """TC-CREW-066: Cumulative times accumulate across multiple duty periods."""
        crew_scheduler.register_crew(rested_crew)

        # First duty period
        crew_scheduler.report_for_duty(rested_crew.crew_id)
        crew_scheduler.assign_to_flight(rested_crew.crew_id, "AA100", 180)
        crew_scheduler.begin_flight(rested_crew.crew_id)
        crew_scheduler.complete_flight(rested_crew.crew_id)
        crew_scheduler.end_duty(rested_crew.crew_id)

        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        assert crew.flight_time_7_day == 180
        assert crew.flight_time_28_day == 180

        # Second duty period (after sufficient rest)
        crew.rest_duration_minutes = MIN_REST_PERIOD_MINUTES + 60
        crew_scheduler.update_time(base_time + timedelta(hours=12))

        crew_scheduler.report_for_duty(rested_crew.crew_id)
        crew_scheduler.assign_to_flight(rested_crew.crew_id, "AA200", 120)
        crew_scheduler.begin_flight(rested_crew.crew_id)
        crew_scheduler.complete_flight(rested_crew.crew_id)

        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        assert crew.flight_time_7_day == 300  # 180 + 120
        assert crew.flight_time_28_day == 300

    def test_fdp_calculation_based_on_local_time(
        self, crew_scheduler: CrewScheduler, rested_crew: CrewDutyState, base_time: datetime
    ):
        """TC-CREW-067: FDP limits calculated based on local report time."""
        crew_scheduler.register_crew(rested_crew)

        # Base time is 12:00 UTC, which is 08:00 local at JFK (UTC-4)
        # Morning start (0500-1259) should give longer FDP
        crew_scheduler.report_for_duty(rested_crew.crew_id, planned_segments=1)

        crew = crew_scheduler.get_crew(rested_crew.crew_id)
        # Morning start with 1 segment = 780 minutes (13 hours)
        assert crew.fdp_remaining_minutes == 780

    def test_metrics_tracking(
        self, crew_scheduler: CrewScheduler, on_duty_crew: CrewDutyState
    ):
        """TC-CREW-068: Scheduler tracks metrics correctly."""
        crew_scheduler.register_crew(on_duty_crew)

        # Perform some operations
        crew_scheduler.check_legality(on_duty_crew.crew_id, 120)
        crew_scheduler.check_legality(on_duty_crew.crew_id, 60)

        metrics = crew_scheduler.get_metrics()

        assert metrics["total_crew"] == 1
        assert metrics["legality_checks"] >= 2
        assert metrics["status_counts"]["ON_DUTY"] == 1


# =============================================================================
# Test Utility Functions
# =============================================================================

class TestUtilityFunctions:
    """Test utility functions for rest calculation and validation."""

    def test_calculate_required_rest_base(self):
        """TC-CREW-069: Calculate base required rest period."""
        rest = calculate_required_rest(600)  # 10-hour duty

        assert rest == MIN_REST_PERIOD_MINUTES  # 10 hours

    def test_calculate_required_rest_extended_duty(self):
        """TC-CREW-070: Additional rest for long duty periods."""
        rest = calculate_required_rest(780)  # 13-hour duty

        # Base 600 + 60 for >12 hours
        assert rest == 660

    def test_calculate_required_rest_timezone_crossing(self):
        """TC-CREW-071: Additional rest for time zone crossings."""
        rest = calculate_required_rest(600, crossed_time_zones=5)

        # Base 600 + 120 for >= 4 time zones
        assert rest == 720

    def test_crew_duty_state_to_fatigue_level(self, on_duty_crew: CrewDutyState):
        """TC-CREW-072: Convert crew duty state to fatigue level."""
        from atcsim.agents.human_factors import FatigueLevel

        # Well-rested crew
        on_duty_crew.rest_duration_minutes = 720
        on_duty_crew.fdp_remaining_minutes = 600
        assert on_duty_crew.to_fatigue_level() == FatigueLevel.RESTED

        # Normal fatigue
        on_duty_crew.rest_duration_minutes = 500
        on_duty_crew.fdp_remaining_minutes = 300
        assert on_duty_crew.to_fatigue_level() == FatigueLevel.NORMAL

        # Fatigued
        on_duty_crew.fdp_remaining_minutes = 90
        assert on_duty_crew.to_fatigue_level() == FatigueLevel.FATIGUED

        # Exhausted
        on_duty_crew.fdp_remaining_minutes = 30
        assert on_duty_crew.to_fatigue_level() == FatigueLevel.EXHAUSTED
