"""
Comprehensive tests for aircraft turnaround management.

Tests cover:
- Enum definitions (TurnaroundPhase, ActivityType, ActivityStatus, DeicingCondition)
- TurnaroundActivity dataclass and methods
- Turnaround class and methods
- Factory functions for creating turnarounds
- De-icing functions and duration calculations
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from atcsim.ground.turnaround import (
    # Enums
    TurnaroundPhase,
    ActivityType,
    ActivityStatus,
    DeicingCondition,
    # Classes
    TurnaroundActivity,
    Turnaround,
    # Factory functions
    create_standard_turnaround,
    create_quick_turnaround,
    create_passenger_scaled_turnaround,
    # De-icing functions
    get_aircraft_size_category,
    create_deicing_activity,
    add_deicing_to_turnaround,
    get_holdover_time,
    # Constants
    DEICING_DURATIONS,
    TYPE_IV_HOLDOVER_TIMES,
)


# =============================================================================
# Enum Tests
# =============================================================================

class TestTurnaroundPhase:
    """Test TurnaroundPhase enum."""

    def test_all_phases_exist(self):
        """Test that all expected phases exist."""
        expected_phases = [
            "INBOUND",
            "TAXI_IN",
            "BLOCK_IN",
            "DEPLANING",
            "SERVICING",
            "BOARDING",
            "DOORS_CLOSED",
            "PUSHBACK",
            "TAXI_OUT",
            "COMPLETED",
            "CANCELLED",
        ]

        for phase in expected_phases:
            assert hasattr(TurnaroundPhase, phase), f"Missing phase: {phase}"

    def test_phase_values_are_unique(self):
        """Test that all phase values are unique."""
        values = [phase.value for phase in TurnaroundPhase]
        assert len(values) == len(set(values)), "Phase values are not unique"


class TestActivityType:
    """Test ActivityType enum."""

    def test_all_activity_types_exist(self):
        """Test that all 20 expected activity types exist."""
        expected_types = [
            # Passenger handling (2)
            "DEPLANING",
            "BOARDING",
            # Cabin services (4)
            "CLEANING",
            "CATERING",
            "LAVATORY_SERVICE",
            "WATER_SERVICE",
            # Ramp services (5)
            "FUELING",
            "CARGO_UNLOAD",
            "CARGO_LOAD",
            "BAGGAGE_UNLOAD",
            "BAGGAGE_LOAD",
            # Technical (4)
            "GROUND_POWER",
            "PRECONDITIONED_AIR",
            "MAINTENANCE_CHECK",
            "CREW_CHANGE",
            # Winter operations (3)
            "DEICING_TYPE_I",
            "DEICING_TYPE_IV",
            "DEICING_COMBINED",
            # Other (2)
            "CUSTOMS_INSPECTION",
            "SECURITY_SCREENING",
        ]

        assert len(expected_types) == 20, "Expected 20 activity types"

        for activity_type in expected_types:
            assert hasattr(ActivityType, activity_type), f"Missing type: {activity_type}"

    def test_activity_type_count(self):
        """Test that exactly 20 activity types exist."""
        assert len(ActivityType) == 20, f"Expected 20 activity types, got {len(ActivityType)}"


class TestActivityStatus:
    """Test ActivityStatus enum."""

    def test_all_statuses_exist(self):
        """Test that all expected statuses exist."""
        expected_statuses = [
            "PENDING",
            "WAITING",
            "IN_PROGRESS",
            "COMPLETED",
            "DELAYED",
            "CANCELLED",
        ]

        for status in expected_statuses:
            assert hasattr(ActivityStatus, status), f"Missing status: {status}"


class TestDeicingCondition:
    """Test DeicingCondition enum."""

    def test_all_conditions_exist(self):
        """Test that all weather conditions exist."""
        expected_conditions = [
            "NONE",
            "FROST",
            "LIGHT_SNOW",
            "MODERATE_SNOW",
            "HEAVY_SNOW",
            "FREEZING_RAIN",
            "ICE",
        ]

        for condition in expected_conditions:
            assert hasattr(DeicingCondition, condition), f"Missing condition: {condition}"


# =============================================================================
# TurnaroundActivity Tests
# =============================================================================

class TestTurnaroundActivityCreation:
    """Test TurnaroundActivity creation and defaults."""

    def test_creation_with_defaults(self, turnaround_activity):
        """Test activity creation with default values."""
        assert turnaround_activity.id is not None
        assert len(turnaround_activity.id) > 0
        assert turnaround_activity.activity_type == ActivityType.DEPLANING
        assert turnaround_activity.status == ActivityStatus.PENDING
        assert turnaround_activity.scheduled_start is None
        assert turnaround_activity.scheduled_end is None
        assert turnaround_activity.actual_start is None
        assert turnaround_activity.actual_end is None
        assert turnaround_activity.progress_percent == 0.0
        assert turnaround_activity.dependencies == []

    def test_creation_with_custom_values(self):
        """Test activity creation with custom values."""
        activity = TurnaroundActivity(
            activity_type=ActivityType.FUELING,
            planned_duration_minutes=15.0,
            minimum_duration_minutes=10.0,
            maximum_duration_minutes=20.0,
            requires_ground_power=True,
            notes="Test fueling",
        )

        assert activity.activity_type == ActivityType.FUELING
        assert activity.planned_duration_minutes == 15.0
        assert activity.minimum_duration_minutes == 10.0
        assert activity.maximum_duration_minutes == 20.0
        assert activity.requires_ground_power is True
        assert activity.notes == "Test fueling"

    def test_unique_ids(self):
        """Test that each activity gets a unique ID."""
        activity1 = TurnaroundActivity()
        activity2 = TurnaroundActivity()
        assert activity1.id != activity2.id


class TestTurnaroundActivityProperties:
    """Test TurnaroundActivity properties."""

    def test_is_pending_when_status_pending(self, turnaround_activity):
        """Test is_pending returns True for PENDING status."""
        turnaround_activity.status = ActivityStatus.PENDING
        assert turnaround_activity.is_pending is True

    def test_is_pending_when_status_waiting(self, turnaround_activity):
        """Test is_pending returns True for WAITING status."""
        turnaround_activity.status = ActivityStatus.WAITING
        assert turnaround_activity.is_pending is True

    def test_is_pending_when_status_in_progress(self, turnaround_activity):
        """Test is_pending returns False for IN_PROGRESS status."""
        turnaround_activity.status = ActivityStatus.IN_PROGRESS
        assert turnaround_activity.is_pending is False

    def test_is_active_when_in_progress(self, turnaround_activity):
        """Test is_active returns True for IN_PROGRESS status."""
        turnaround_activity.status = ActivityStatus.IN_PROGRESS
        assert turnaround_activity.is_active is True

    def test_is_active_when_not_in_progress(self, turnaround_activity):
        """Test is_active returns False for non-IN_PROGRESS status."""
        turnaround_activity.status = ActivityStatus.COMPLETED
        assert turnaround_activity.is_active is False

    def test_is_complete_when_completed(self, turnaround_activity):
        """Test is_complete returns True for COMPLETED status."""
        turnaround_activity.status = ActivityStatus.COMPLETED
        assert turnaround_activity.is_complete is True

    def test_is_complete_when_not_completed(self, turnaround_activity):
        """Test is_complete returns False for non-COMPLETED status."""
        turnaround_activity.status = ActivityStatus.PENDING
        assert turnaround_activity.is_complete is False

    def test_is_delayed_when_status_delayed(self, turnaround_activity):
        """Test is_delayed returns True when status is DELAYED."""
        turnaround_activity.status = ActivityStatus.DELAYED
        assert turnaround_activity.is_delayed is True

    def test_is_delayed_when_actual_after_scheduled(self, turnaround_activity, base_time):
        """Test is_delayed returns True when actual end is after scheduled end."""
        turnaround_activity.scheduled_end = base_time
        turnaround_activity.actual_end = base_time + timedelta(minutes=10)
        assert turnaround_activity.is_delayed is True

    def test_is_delayed_when_on_time(self, turnaround_activity, base_time):
        """Test is_delayed returns False when on time."""
        turnaround_activity.scheduled_end = base_time + timedelta(minutes=10)
        turnaround_activity.actual_end = base_time
        assert turnaround_activity.is_delayed is False

    def test_delay_minutes_when_delayed(self, turnaround_activity, base_time):
        """Test delay_minutes calculation when activity is delayed."""
        turnaround_activity.scheduled_end = base_time
        turnaround_activity.actual_end = base_time + timedelta(minutes=15)
        assert turnaround_activity.delay_minutes == 15.0

    def test_delay_minutes_when_on_time(self, turnaround_activity, base_time):
        """Test delay_minutes returns 0 when on time."""
        turnaround_activity.scheduled_end = base_time + timedelta(minutes=10)
        turnaround_activity.actual_end = base_time
        assert turnaround_activity.delay_minutes == 0.0

    def test_delay_minutes_without_scheduled_end(self, turnaround_activity):
        """Test delay_minutes returns 0 when no scheduled end."""
        turnaround_activity.scheduled_end = None
        assert turnaround_activity.delay_minutes == 0.0


class TestTurnaroundActivityMethods:
    """Test TurnaroundActivity methods."""

    def test_start_sets_status_and_time(self, turnaround_activity):
        """Test start() sets status to IN_PROGRESS and records actual_start."""
        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_now = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
            mock_dt.now.return_value = mock_now

            turnaround_activity.start()

            assert turnaround_activity.status == ActivityStatus.IN_PROGRESS
            assert turnaround_activity.actual_start == mock_now

    def test_complete_sets_status_and_time(self, turnaround_activity):
        """Test complete() sets status to COMPLETED and records actual_end."""
        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_now = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
            mock_dt.now.return_value = mock_now

            turnaround_activity.complete()

            assert turnaround_activity.status == ActivityStatus.COMPLETED
            assert turnaround_activity.actual_end == mock_now
            assert turnaround_activity.progress_percent == 100.0

    def test_complete_calculates_duration(self, turnaround_activity):
        """Test complete() calculates actual_duration_minutes."""
        start_time = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
        end_time = datetime(2025, 1, 15, 12, 10, 0, tzinfo=timezone.utc)

        turnaround_activity.actual_start = start_time

        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_dt.now.return_value = end_time

            turnaround_activity.complete()

            assert turnaround_activity.actual_duration_minutes == 10.0

    def test_update_progress_valid_value(self, turnaround_activity):
        """Test update_progress() with valid percentage."""
        turnaround_activity.update_progress(50.0)
        assert turnaround_activity.progress_percent == 50.0

    def test_update_progress_clamps_to_max(self, turnaround_activity):
        """Test update_progress() clamps to 100.0."""
        turnaround_activity.update_progress(150.0)
        assert turnaround_activity.progress_percent == 100.0

    def test_update_progress_clamps_to_min(self, turnaround_activity):
        """Test update_progress() clamps to 0.0."""
        turnaround_activity.update_progress(-10.0)
        assert turnaround_activity.progress_percent == 0.0

    def test_update_progress_completes_at_100(self, turnaround_activity):
        """Test update_progress() calls complete() when reaching 100%."""
        turnaround_activity.update_progress(100.0)
        assert turnaround_activity.status == ActivityStatus.COMPLETED

    def test_cancel_sets_status(self, turnaround_activity):
        """Test cancel() sets status to CANCELLED."""
        turnaround_activity.cancel()
        assert turnaround_activity.status == ActivityStatus.CANCELLED

    def test_cancel_with_reason(self, turnaround_activity):
        """Test cancel() stores reason in notes."""
        turnaround_activity.cancel(reason="Flight cancelled")
        assert turnaround_activity.status == ActivityStatus.CANCELLED
        assert turnaround_activity.notes == "Flight cancelled"


# =============================================================================
# Turnaround Tests
# =============================================================================

class TestTurnaroundCreation:
    """Test Turnaround creation and initialization."""

    def test_creation_with_defaults(self):
        """Test turnaround creation with default values."""
        turnaround = Turnaround()

        assert turnaround.id is not None
        assert turnaround.callsign == ""
        assert turnaround.aircraft_id == ""
        assert turnaround.aircraft_type == ""
        assert turnaround.gate == ""
        assert turnaround.phase == TurnaroundPhase.INBOUND
        assert turnaround.activities == {}
        assert turnaround.activity_order == []
        assert turnaround.is_delayed is False
        assert turnaround.delay_minutes == 0.0

    def test_creation_with_parameters(self):
        """Test turnaround creation with custom parameters."""
        turnaround = Turnaround(
            callsign="TEST123",
            aircraft_type="B738",
            gate="A1",
            terminal="A",
            arriving_flight="AA100",
            departing_flight="AA200",
            minimum_ground_time_minutes=45.0,
        )

        assert turnaround.callsign == "TEST123"
        assert turnaround.aircraft_type == "B738"
        assert turnaround.gate == "A1"
        assert turnaround.terminal == "A"
        assert turnaround.arriving_flight == "AA100"
        assert turnaround.departing_flight == "AA200"
        assert turnaround.minimum_ground_time_minutes == 45.0


class TestTurnaroundProperties:
    """Test Turnaround properties."""

    def test_is_active_during_block_in(self):
        """Test is_active returns True during BLOCK_IN phase."""
        turnaround = Turnaround(phase=TurnaroundPhase.BLOCK_IN)
        assert turnaround.is_active is True

    def test_is_active_during_servicing(self):
        """Test is_active returns True during SERVICING phase."""
        turnaround = Turnaround(phase=TurnaroundPhase.SERVICING)
        assert turnaround.is_active is True

    def test_is_active_during_boarding(self):
        """Test is_active returns True during BOARDING phase."""
        turnaround = Turnaround(phase=TurnaroundPhase.BOARDING)
        assert turnaround.is_active is True

    def test_is_active_when_inbound(self):
        """Test is_active returns False during INBOUND phase."""
        turnaround = Turnaround(phase=TurnaroundPhase.INBOUND)
        assert turnaround.is_active is False

    def test_is_complete_when_completed(self):
        """Test is_complete returns True when phase is COMPLETED."""
        turnaround = Turnaround(phase=TurnaroundPhase.COMPLETED)
        assert turnaround.is_complete is True

    def test_is_complete_when_not_completed(self):
        """Test is_complete returns False when not in COMPLETED phase."""
        turnaround = Turnaround(phase=TurnaroundPhase.BOARDING)
        assert turnaround.is_complete is False

    def test_progress_percent_no_activities(self):
        """Test progress_percent returns 0 when no activities."""
        turnaround = Turnaround()
        assert turnaround.progress_percent == 0.0

    def test_progress_percent_with_activities(self):
        """Test progress_percent calculation with multiple activities."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(progress_percent=50.0)
        activity2 = TurnaroundActivity(progress_percent=100.0)
        activity3 = TurnaroundActivity(progress_percent=25.0)

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)
        turnaround.add_activity(activity3)

        expected = (50.0 + 100.0 + 25.0) / 3
        assert turnaround.progress_percent == expected

    def test_activities_remaining_all_incomplete(self):
        """Test activities_remaining returns all when none complete."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.PENDING)
        activity2 = TurnaroundActivity(status=ActivityStatus.IN_PROGRESS)

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        assert len(turnaround.activities_remaining) == 2

    def test_activities_remaining_some_complete(self):
        """Test activities_remaining excludes completed activities."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.COMPLETED)
        activity2 = TurnaroundActivity(status=ActivityStatus.PENDING)
        activity3 = TurnaroundActivity(status=ActivityStatus.IN_PROGRESS)

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)
        turnaround.add_activity(activity3)

        remaining = turnaround.activities_remaining
        assert len(remaining) == 2
        assert activity1 not in remaining
        assert activity2 in remaining
        assert activity3 in remaining

    def test_critical_path_delay_no_delays(self):
        """Test critical_path_delay returns 0 when no delays."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.COMPLETED)
        activity2 = TurnaroundActivity(status=ActivityStatus.COMPLETED)

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        assert turnaround.critical_path_delay == 0.0

    def test_critical_path_delay_with_delays(self, base_time):
        """Test critical_path_delay returns maximum delay."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(
            scheduled_end=base_time,
            actual_end=base_time + timedelta(minutes=10)
        )
        activity2 = TurnaroundActivity(
            scheduled_end=base_time,
            actual_end=base_time + timedelta(minutes=25)
        )

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        assert turnaround.critical_path_delay == 25.0


class TestTurnaroundMethods:
    """Test Turnaround methods."""

    def test_add_activity(self):
        """Test add_activity() adds to activities dict and order list."""
        turnaround = Turnaround()
        activity = TurnaroundActivity()

        turnaround.add_activity(activity)

        assert activity.id in turnaround.activities
        assert turnaround.activities[activity.id] == activity
        assert activity.id in turnaround.activity_order

    def test_get_activity_exists(self):
        """Test get_activity() returns activity when it exists."""
        turnaround = Turnaround()
        activity = TurnaroundActivity()
        turnaround.add_activity(activity)

        result = turnaround.get_activity(activity.id)
        assert result == activity

    def test_get_activity_not_exists(self):
        """Test get_activity() returns None when activity doesn't exist."""
        turnaround = Turnaround()
        result = turnaround.get_activity("nonexistent")
        assert result is None

    def test_get_activities_by_type(self):
        """Test get_activities_by_type() filters correctly."""
        turnaround = Turnaround()

        fueling = TurnaroundActivity(activity_type=ActivityType.FUELING)
        cleaning = TurnaroundActivity(activity_type=ActivityType.CLEANING)
        fueling2 = TurnaroundActivity(activity_type=ActivityType.FUELING)

        turnaround.add_activity(fueling)
        turnaround.add_activity(cleaning)
        turnaround.add_activity(fueling2)

        fueling_activities = turnaround.get_activities_by_type(ActivityType.FUELING)
        assert len(fueling_activities) == 2
        assert fueling in fueling_activities
        assert fueling2 in fueling_activities
        assert cleaning not in fueling_activities

    def test_get_ready_activities_no_dependencies(self):
        """Test get_ready_activities() returns pending activities without dependencies."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.PENDING)
        activity2 = TurnaroundActivity(status=ActivityStatus.PENDING)

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        ready = turnaround.get_ready_activities()
        assert len(ready) == 2

    def test_get_ready_activities_with_met_dependencies(self):
        """Test get_ready_activities() when dependencies are met."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.COMPLETED)
        activity2 = TurnaroundActivity(
            status=ActivityStatus.PENDING,
            dependencies=[activity1.id]
        )

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        ready = turnaround.get_ready_activities()
        assert len(ready) == 1
        assert activity2 in ready

    def test_get_ready_activities_with_unmet_dependencies(self):
        """Test get_ready_activities() excludes activities with unmet dependencies."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.PENDING)
        activity2 = TurnaroundActivity(
            status=ActivityStatus.PENDING,
            dependencies=[activity1.id]
        )

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        ready = turnaround.get_ready_activities()
        assert len(ready) == 1
        assert activity1 in ready
        assert activity2 not in ready

    def test_start_activity_success(self):
        """Test start_activity() starts activity when dependencies met."""
        turnaround = Turnaround()
        activity = TurnaroundActivity(status=ActivityStatus.PENDING)
        turnaround.add_activity(activity)

        result = turnaround.start_activity(activity.id)

        assert result is True
        assert activity.status == ActivityStatus.IN_PROGRESS

    def test_start_activity_with_unmet_dependencies(self):
        """Test start_activity() fails when dependencies not met."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.PENDING)
        activity2 = TurnaroundActivity(
            status=ActivityStatus.PENDING,
            dependencies=[activity1.id]
        )

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        result = turnaround.start_activity(activity2.id)

        assert result is False
        assert activity2.status == ActivityStatus.WAITING

    def test_start_activity_nonexistent(self):
        """Test start_activity() returns False for nonexistent activity."""
        turnaround = Turnaround()
        result = turnaround.start_activity("nonexistent")
        assert result is False

    def test_complete_activity_success(self):
        """Test complete_activity() completes activity."""
        turnaround = Turnaround()
        activity = TurnaroundActivity(status=ActivityStatus.IN_PROGRESS)
        turnaround.add_activity(activity)

        result = turnaround.complete_activity(activity.id)

        assert result is True
        assert activity.status == ActivityStatus.COMPLETED

    def test_complete_activity_updates_phase_when_all_done(self):
        """Test complete_activity() updates phase when all activities complete."""
        turnaround = Turnaround()

        activity1 = TurnaroundActivity(status=ActivityStatus.COMPLETED)
        activity2 = TurnaroundActivity(status=ActivityStatus.IN_PROGRESS)

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        turnaround.complete_activity(activity2.id)

        assert turnaround.phase == TurnaroundPhase.DOORS_CLOSED

    def test_complete_activity_nonexistent(self):
        """Test complete_activity() returns False for nonexistent activity."""
        turnaround = Turnaround()
        result = turnaround.complete_activity("nonexistent")
        assert result is False

    def test_block_in_records_time(self):
        """Test block_in() records actual arrival time."""
        turnaround = Turnaround()

        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_now = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
            mock_dt.now.return_value = mock_now

            turnaround.block_in()

            assert turnaround.actual_arrival == mock_now
            assert turnaround.phase == TurnaroundPhase.BLOCK_IN

    def test_block_in_calculates_delay(self, base_time):
        """Test block_in() calculates arrival delay."""
        turnaround = Turnaround(scheduled_arrival=base_time)

        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            delayed_time = base_time + timedelta(minutes=20)
            mock_dt.now.return_value = delayed_time

            turnaround.block_in()

            assert turnaround.delay_minutes == 20.0
            assert turnaround.is_delayed is True

    def test_block_in_no_delay_when_on_time(self, base_time):
        """Test block_in() doesn't set delay when on time."""
        turnaround = Turnaround(scheduled_arrival=base_time + timedelta(minutes=30))

        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_dt.now.return_value = base_time

            turnaround.block_in()

            assert turnaround.is_delayed is False

    def test_block_out_records_time(self):
        """Test block_out() records actual departure time."""
        turnaround = Turnaround()

        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_now = datetime(2025, 1, 15, 13, 0, 0, tzinfo=timezone.utc)
            mock_dt.now.return_value = mock_now

            turnaround.block_out()

            assert turnaround.actual_departure == mock_now
            assert turnaround.phase == TurnaroundPhase.PUSHBACK

    def test_update_phase(self):
        """Test update_phase() changes the phase."""
        turnaround = Turnaround()
        turnaround.update_phase(TurnaroundPhase.BOARDING)
        assert turnaround.phase == TurnaroundPhase.BOARDING

    def test_calculate_estimated_departure_no_arrival(self, base_time):
        """Test calculate_estimated_departure() returns estimated when no arrival."""
        turnaround = Turnaround(estimated_departure=base_time)
        result = turnaround.calculate_estimated_departure()
        assert result == base_time

    def test_calculate_estimated_departure_with_remaining_activities(self):
        """Test calculate_estimated_departure() calculates from remaining time."""
        turnaround = Turnaround()
        turnaround.actual_arrival = datetime.now(timezone.utc)

        activity1 = TurnaroundActivity(
            planned_duration_minutes=20.0,
            progress_percent=50.0,
            status=ActivityStatus.IN_PROGRESS
        )
        activity2 = TurnaroundActivity(
            planned_duration_minutes=30.0,
            progress_percent=0.0,
            status=ActivityStatus.PENDING
        )

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)

        with patch('atcsim.ground.turnaround.datetime') as mock_dt:
            mock_now = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
            mock_dt.now.return_value = mock_now

            result = turnaround.calculate_estimated_departure()

            # Should be current time + max remaining time (30.0 minutes)
            expected = mock_now + timedelta(minutes=30.0)
            assert result == expected

    def test_get_status_summary(self, base_time):
        """Test get_status_summary() returns correct structure."""
        turnaround = Turnaround(
            callsign="TEST123",
            gate="A1",
            phase=TurnaroundPhase.BOARDING,
            is_delayed=True,
            delay_minutes=15.0,
            estimated_departure=base_time,
        )

        activity1 = TurnaroundActivity(
            status=ActivityStatus.COMPLETED,
            progress_percent=100.0
        )
        activity2 = TurnaroundActivity(
            status=ActivityStatus.IN_PROGRESS,
            progress_percent=50.0
        )
        activity3 = TurnaroundActivity(
            status=ActivityStatus.PENDING,
            progress_percent=0.0
        )

        turnaround.add_activity(activity1)
        turnaround.add_activity(activity2)
        turnaround.add_activity(activity3)

        summary = turnaround.get_status_summary()

        assert summary["callsign"] == "TEST123"
        assert summary["gate"] == "A1"
        assert summary["phase"] == "BOARDING"
        assert summary["progress_percent"] == 50.0
        assert summary["activities_total"] == 3
        assert summary["activities_complete"] == 1
        assert summary["activities_in_progress"] == 1
        assert summary["is_delayed"] is True
        assert summary["delay_minutes"] == 15.0
        assert summary["estimated_departure"] == base_time.isoformat()


# =============================================================================
# Factory Function Tests
# =============================================================================

class TestCreateStandardTurnaround:
    """Test create_standard_turnaround() factory function."""

    def test_creates_turnaround_with_parameters(self, standard_turnaround):
        """Test factory creates turnaround with correct parameters."""
        assert standard_turnaround.callsign == "TEST123"
        assert standard_turnaround.gate == "A1"
        assert standard_turnaround.aircraft_type == "B738"
        assert standard_turnaround.planned_ground_time_minutes == 60.0

    def test_creates_all_standard_activities(self, standard_turnaround):
        """Test factory creates all expected activities."""
        activity_types = [a.activity_type for a in standard_turnaround.activities.values()]

        expected_types = [
            ActivityType.DEPLANING,
            ActivityType.CLEANING,
            ActivityType.CATERING,
            ActivityType.FUELING,
            ActivityType.BAGGAGE_UNLOAD,
            ActivityType.BAGGAGE_LOAD,
            ActivityType.LAVATORY_SERVICE,
            ActivityType.WATER_SERVICE,
            ActivityType.BOARDING,
        ]

        for expected in expected_types:
            assert expected in activity_types

    def test_creates_dependencies_correctly(self, standard_turnaround):
        """Test factory creates correct activity dependencies."""
        deplaning = standard_turnaround.get_activities_by_type(ActivityType.DEPLANING)[0]
        cleaning = standard_turnaround.get_activities_by_type(ActivityType.CLEANING)[0]
        boarding = standard_turnaround.get_activities_by_type(ActivityType.BOARDING)[0]

        # Cleaning depends on deplaning
        assert deplaning.id in cleaning.dependencies

        # Boarding depends on cleaning (among others)
        assert cleaning.id in boarding.dependencies

    def test_adds_customs_for_international(self):
        """Test factory adds customs inspection for international flights."""
        turnaround = create_standard_turnaround(
            "TEST123", "A1", "B738", is_international=True
        )

        customs_activities = turnaround.get_activities_by_type(ActivityType.CUSTOMS_INSPECTION)
        assert len(customs_activities) == 1

    def test_no_customs_for_domestic(self, standard_turnaround):
        """Test factory doesn't add customs for domestic flights."""
        customs_activities = standard_turnaround.get_activities_by_type(ActivityType.CUSTOMS_INSPECTION)
        assert len(customs_activities) == 0

    def test_aircraft_type_affects_deplaning_duration(self):
        """Test deplaning duration varies by aircraft type."""
        turnaround_738 = create_standard_turnaround("TEST1", "A1", "B738")
        turnaround_777 = create_standard_turnaround("TEST2", "A2", "B777")

        deplaning_738 = turnaround_738.get_activities_by_type(ActivityType.DEPLANING)[0]
        deplaning_777 = turnaround_777.get_activities_by_type(ActivityType.DEPLANING)[0]

        # Narrowbody should be faster
        assert deplaning_738.planned_duration_minutes < deplaning_777.planned_duration_minutes


class TestCreateQuickTurnaround:
    """Test create_quick_turnaround() factory function."""

    def test_creates_turnaround_with_reduced_ground_time(self, quick_turnaround):
        """Test quick turnaround has reduced ground time."""
        assert quick_turnaround.planned_ground_time_minutes == 35.0
        assert quick_turnaround.minimum_ground_time_minutes == 25.0

    def test_uses_minimum_durations(self, quick_turnaround):
        """Test quick turnaround uses minimum durations for activities."""
        for activity in quick_turnaround.activities.values():
            assert activity.planned_duration_minutes == activity.minimum_duration_minutes


class TestCreatePassengerScaledTurnaround:
    """Test create_passenger_scaled_turnaround() factory function."""

    def test_creates_turnaround_with_scaled_durations(self):
        """Test passenger-scaled turnaround creates activities with scaled durations."""
        turnaround = create_passenger_scaled_turnaround(
            callsign="TEST123",
            gate="A1",
            aircraft_type="B738",
            passenger_count=150,
        )

        assert turnaround.callsign == "TEST123"
        assert turnaround.gate == "A1"
        assert len(turnaround.activities) > 0

    def test_estimates_passengers_from_load_factor(self):
        """Test passenger count estimation when not provided."""
        turnaround = create_passenger_scaled_turnaround(
            callsign="TEST123",
            gate="A1",
            aircraft_type="B738",
            passenger_count=0,
            load_factor=0.85,
        )

        # Should have created activities with estimated passenger count
        assert len(turnaround.activities) > 0

    def test_adds_customs_for_international(self):
        """Test passenger-scaled turnaround adds customs for international."""
        turnaround = create_passenger_scaled_turnaround(
            callsign="TEST123",
            gate="A1",
            aircraft_type="B738",
            passenger_count=150,
            is_international=True,
        )

        customs_activities = turnaround.get_activities_by_type(ActivityType.CUSTOMS_INSPECTION)
        assert len(customs_activities) == 1


# =============================================================================
# De-icing Function Tests
# =============================================================================

class TestGetAircraftSizeCategory:
    """Test get_aircraft_size_category() function."""

    def test_narrowbody_b737(self):
        """Test B737 classified as narrowbody."""
        assert get_aircraft_size_category("B738") == "narrowbody"

    def test_narrowbody_a320(self):
        """Test A320 classified as narrowbody."""
        assert get_aircraft_size_category("A320") == "narrowbody"

    def test_widebody_b777(self):
        """Test B777 classified as widebody."""
        assert get_aircraft_size_category("B77W") == "widebody"

    def test_widebody_a330(self):
        """Test A330 classified as widebody."""
        assert get_aircraft_size_category("A333") == "widebody"

    def test_widebody_b787(self):
        """Test B787 classified as widebody."""
        assert get_aircraft_size_category("B788") == "widebody"

    def test_super_a380(self):
        """Test A380 classified as super."""
        assert get_aircraft_size_category("A380") == "super"

    def test_case_insensitive(self):
        """Test classification is case-insensitive."""
        assert get_aircraft_size_category("b738") == "narrowbody"
        assert get_aircraft_size_category("a380") == "super"

    def test_unknown_type_defaults_to_narrowbody(self):
        """Test unknown aircraft types default to narrowbody."""
        assert get_aircraft_size_category("UNKNOWN") == "narrowbody"


class TestCreateDeicingActivity:
    """Test create_deicing_activity() function."""

    def test_raises_error_for_none_condition(self):
        """Test function raises error for NONE condition."""
        with pytest.raises(ValueError):
            create_deicing_activity("B738", DeicingCondition.NONE)

    def test_creates_type_i_without_anti_ice(self):
        """Test creates Type I activity when anti-ice not included."""
        activity = create_deicing_activity(
            "B738",
            DeicingCondition.FROST,
            include_anti_ice=False
        )

        assert activity.activity_type == ActivityType.DEICING_TYPE_I

    def test_creates_combined_with_anti_ice(self):
        """Test creates combined activity when anti-ice included."""
        activity = create_deicing_activity(
            "B738",
            DeicingCondition.FROST,
            include_anti_ice=True
        )

        assert activity.activity_type == ActivityType.DEICING_COMBINED

    def test_durations_vary_by_aircraft_size(self):
        """Test de-icing durations vary by aircraft size."""
        narrowbody = create_deicing_activity("B738", DeicingCondition.FROST)
        widebody = create_deicing_activity("B77W", DeicingCondition.FROST)
        super_jet = create_deicing_activity("A380", DeicingCondition.FROST)

        assert narrowbody.planned_duration_minutes < widebody.planned_duration_minutes
        assert widebody.planned_duration_minutes < super_jet.planned_duration_minutes

    def test_durations_vary_by_condition_severity(self):
        """Test de-icing durations vary by condition severity."""
        frost = create_deicing_activity("B738", DeicingCondition.FROST)
        snow = create_deicing_activity("B738", DeicingCondition.MODERATE_SNOW)
        ice = create_deicing_activity("B738", DeicingCondition.ICE)

        assert frost.planned_duration_minutes < snow.planned_duration_minutes
        assert snow.planned_duration_minutes < ice.planned_duration_minutes

    def test_adds_time_for_anti_ice(self):
        """Test combined de-icing adds time for Type IV application."""
        type_i = create_deicing_activity("B738", DeicingCondition.FROST, include_anti_ice=False)
        combined = create_deicing_activity("B738", DeicingCondition.FROST, include_anti_ice=True)

        assert combined.planned_duration_minutes > type_i.planned_duration_minutes

    def test_sets_dependency_when_provided(self):
        """Test sets boarding dependency when provided."""
        boarding_id = "test-boarding-id"
        activity = create_deicing_activity(
            "B738",
            DeicingCondition.FROST,
            boarding_activity_id=boarding_id
        )

        assert boarding_id in activity.dependencies

    def test_includes_notes(self):
        """Test activity includes descriptive notes."""
        activity = create_deicing_activity("B738", DeicingCondition.HEAVY_SNOW)

        assert "HEAVY_SNOW" in activity.notes
        assert "B738" in activity.notes


class TestAddDeicingToTurnaround:
    """Test add_deicing_to_turnaround() function."""

    def test_returns_none_for_no_deicing(self, standard_turnaround):
        """Test returns None when condition is NONE."""
        result = add_deicing_to_turnaround(
            standard_turnaround,
            DeicingCondition.NONE
        )

        assert result is None

    def test_adds_deicing_activity(self, standard_turnaround):
        """Test adds de-icing activity to turnaround."""
        initial_count = len(standard_turnaround.activities)

        deicing = add_deicing_to_turnaround(
            standard_turnaround,
            DeicingCondition.FROST
        )

        assert deicing is not None
        assert len(standard_turnaround.activities) == initial_count + 1
        assert deicing.id in standard_turnaround.activities

    def test_depends_on_boarding(self, standard_turnaround):
        """Test de-icing activity depends on boarding."""
        boarding = standard_turnaround.get_activities_by_type(ActivityType.BOARDING)[0]

        deicing = add_deicing_to_turnaround(
            standard_turnaround,
            DeicingCondition.FROST
        )

        assert boarding.id in deicing.dependencies

    def test_updates_minimum_ground_time(self, standard_turnaround):
        """Test adds de-icing time to minimum ground time."""
        initial_ground_time = standard_turnaround.minimum_ground_time_minutes

        deicing = add_deicing_to_turnaround(
            standard_turnaround,
            DeicingCondition.FROST
        )

        expected = initial_ground_time + deicing.planned_duration_minutes
        assert standard_turnaround.minimum_ground_time_minutes == expected


class TestGetHoldoverTime:
    """Test get_holdover_time() function."""

    def test_frost_holdover_time(self):
        """Test holdover time for frost condition."""
        assert get_holdover_time(DeicingCondition.FROST) == 120

    def test_light_snow_holdover_time(self):
        """Test holdover time for light snow."""
        assert get_holdover_time(DeicingCondition.LIGHT_SNOW) == 45

    def test_moderate_snow_holdover_time(self):
        """Test holdover time for moderate snow."""
        assert get_holdover_time(DeicingCondition.MODERATE_SNOW) == 25

    def test_heavy_snow_holdover_time(self):
        """Test holdover time for heavy snow."""
        assert get_holdover_time(DeicingCondition.HEAVY_SNOW) == 15

    def test_freezing_rain_holdover_time(self):
        """Test holdover time for freezing rain."""
        assert get_holdover_time(DeicingCondition.FREEZING_RAIN) == 20

    def test_ice_holdover_time(self):
        """Test holdover time for ice."""
        assert get_holdover_time(DeicingCondition.ICE) == 30

    def test_default_holdover_time_for_unknown(self):
        """Test returns default for unknown condition."""
        # This tests the .get() default behavior
        assert get_holdover_time(DeicingCondition.NONE) == 30


# =============================================================================
# Constants Tests
# =============================================================================

class TestDeicingDurations:
    """Test DEICING_DURATIONS constant structure."""

    def test_has_all_aircraft_categories(self):
        """Test duration table has all aircraft categories."""
        assert "narrowbody" in DEICING_DURATIONS
        assert "widebody" in DEICING_DURATIONS
        assert "super" in DEICING_DURATIONS

    def test_has_all_conditions_for_narrowbody(self):
        """Test narrowbody has durations for all relevant conditions."""
        conditions = [
            DeicingCondition.FROST,
            DeicingCondition.LIGHT_SNOW,
            DeicingCondition.MODERATE_SNOW,
            DeicingCondition.HEAVY_SNOW,
            DeicingCondition.FREEZING_RAIN,
            DeicingCondition.ICE,
        ]

        for condition in conditions:
            assert condition in DEICING_DURATIONS["narrowbody"]

    def test_duration_tuples_have_three_values(self):
        """Test all durations are tuples of (min, planned, max)."""
        for category in DEICING_DURATIONS.values():
            for condition, durations in category.items():
                assert len(durations) == 3
                assert durations[0] <= durations[1] <= durations[2]


class TestTypeIVHoldoverTimes:
    """Test TYPE_IV_HOLDOVER_TIMES constant."""

    def test_has_all_relevant_conditions(self):
        """Test holdover times defined for all relevant conditions."""
        conditions = [
            DeicingCondition.FROST,
            DeicingCondition.LIGHT_SNOW,
            DeicingCondition.MODERATE_SNOW,
            DeicingCondition.HEAVY_SNOW,
            DeicingCondition.FREEZING_RAIN,
            DeicingCondition.ICE,
        ]

        for condition in conditions:
            assert condition in TYPE_IV_HOLDOVER_TIMES

    def test_holdover_times_are_positive(self):
        """Test all holdover times are positive integers."""
        for hot in TYPE_IV_HOLDOVER_TIMES.values():
            assert hot > 0
            assert isinstance(hot, int)
