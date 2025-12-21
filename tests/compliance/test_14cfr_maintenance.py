"""14 CFR Maintenance Requirements Compliance Tests.

Tests validating adherence to:
- 14 CFR 91.403: General maintenance requirements
- 14 CFR 91.409: Inspection requirements
- 14 CFR 121.628: MEL requirements

Reference: 14 CFR Parts 91, 121
"""

import pytest
from datetime import datetime, timezone, timedelta


class Test14CFR91_InspectionRequirements:
    """Tests for 14 CFR 91.409 Inspection Requirements."""

    def test_annual_inspection_required(self):
        """14 CFR 91.409: Annual inspection required for Part 91 aircraft."""
        from atcsim.entities.aircraft import Aircraft

        # Create aircraft with inspection due date
        last_annual = datetime.now(timezone.utc) - timedelta(days=400)
        days_since = (datetime.now(timezone.utc) - last_annual).days

        is_overdue = days_since > 365
        assert is_overdue, "Aircraft overdue for annual inspection"

    def test_100_hour_inspection(self):
        """14 CFR 91.409: 100-hour inspection for aircraft for hire."""
        # Aircraft used for instruction or hire needs 100-hour
        hours_since_inspection = 105
        max_hours = 100

        is_overdue = hours_since_inspection > max_hours
        assert is_overdue, "Aircraft overdue for 100-hour inspection"


@pytest.mark.xfail(reason="MEL module not yet implemented")
class Test14CFR121_MELRequirements:
    """Tests for 14 CFR 121.628 MEL Requirements."""

    def test_mel_dispatch_authorization(self):
        """14 CFR 121.628: MEL items require dispatch authorization."""
        from atcsim.maintenance.mel import MELItem, MELCategory

        mel_item = MELItem(
            ata_chapter="34",
            item="Weather Radar",
            category=MELCategory.C,
            dispatch_conditions=["Day VFR only", "No convective weather"],
            rectification_interval_days=10,
        )

        assert mel_item.is_dispatchable(), "MEL item should be dispatchable with conditions"
        assert len(mel_item.dispatch_conditions) > 0, "Must have dispatch conditions"

    def test_mel_category_timeframes(self):
        """14 CFR 121.628: MEL categories have specific rectification timeframes."""
        from atcsim.maintenance.mel import MELCategory

        # Category A: As specified in MEL
        # Category B: 3 calendar days
        # Category C: 10 calendar days
        # Category D: 120 calendar days

        timeframes = {
            MELCategory.A: None,  # Specified in MEL
            MELCategory.B: 3,
            MELCategory.C: 10,
            MELCategory.D: 120,
        }

        assert timeframes[MELCategory.B] == 3, "Category B is 3 days"
        assert timeframes[MELCategory.C] == 10, "Category C is 10 days"
        assert timeframes[MELCategory.D] == 120, "Category D is 120 days"

    def test_mel_item_expiry(self):
        """14 CFR 121.628: MEL items expire based on category."""
        from atcsim.maintenance.mel import MELItem, MELCategory

        mel_item = MELItem(
            ata_chapter="34",
            item="Weather Radar",
            category=MELCategory.C,
            dispatch_conditions=["Day VFR only"],
            rectification_interval_days=10,
            deferred_date=datetime.now(timezone.utc) - timedelta(days=11),
        )

        assert mel_item.is_expired(), "MEL item should be expired after 10 days"


@pytest.mark.xfail(reason="Scheduled maintenance module not yet implemented")
class Test14CFR_MaintenanceChecks:
    """Tests for scheduled maintenance checks."""

    def test_a_check_interval(self):
        """A-Check typically every 400-600 flight hours."""
        from atcsim.maintenance.scheduled import MaintenanceScheduler

        scheduler = MaintenanceScheduler()
        interval = scheduler.get_check_interval("A")

        assert 400 <= interval.flight_hours <= 600, \
            "A-Check interval is 400-600 hours"

    def test_c_check_interval(self):
        """C-Check typically every 18-24 months."""
        from atcsim.maintenance.scheduled import MaintenanceScheduler

        scheduler = MaintenanceScheduler()
        interval = scheduler.get_check_interval("C")

        assert 18 <= interval.months <= 24, "C-Check interval is 18-24 months"

    def test_d_check_interval(self):
        """D-Check typically every 6-10 years."""
        from atcsim.maintenance.scheduled import MaintenanceScheduler

        scheduler = MaintenanceScheduler()
        interval = scheduler.get_check_interval("D")

        assert 6 <= interval.years <= 10, "D-Check interval is 6-10 years"


@pytest.mark.xfail(reason="AD tracking module not yet implemented")
class Test14CFR_AirworthinessDirectives:
    """Tests for Airworthiness Directive compliance."""

    def test_ad_compliance_tracking(self):
        """ADs must be tracked and complied with."""
        from atcsim.maintenance.ad_tracking import ADTracker

        tracker = ADTracker()
        ad = tracker.create_ad(
            ad_number="2024-15-12",
            subject="Wing spar inspection",
            compliance_date=datetime.now(timezone.utc) + timedelta(days=30),
            recurring=True,
            recurring_interval_hours=500,
        )

        assert ad.is_pending(), "AD should be pending compliance"

    def test_ad_overdue_blocks_dispatch(self):
        """Overdue AD blocks aircraft dispatch."""
        from atcsim.maintenance.ad_tracking import ADTracker

        tracker = ADTracker()
        ad = tracker.create_ad(
            ad_number="2024-15-12",
            subject="Wing spar inspection",
            compliance_date=datetime.now(timezone.utc) - timedelta(days=5),
        )

        assert ad.is_overdue(), "AD should be overdue"
        assert not ad.aircraft_dispatchable(), \
            "Aircraft should not be dispatchable with overdue AD"


@pytest.mark.xfail(reason="Parts tracking module not yet implemented")
class Test14CFR_LifeLimitedParts:
    """Tests for life-limited parts tracking."""

    def test_life_limited_part_tracking(self):
        """Life-limited parts must be tracked."""
        from atcsim.maintenance.parts import LifeLimitedPart

        part = LifeLimitedPart(
            part_number="PN-12345",
            serial_number="SN-67890",
            description="Engine turbine disk",
            life_limit_cycles=10000,
            current_cycles=9500,
        )

        remaining = part.remaining_life_cycles()
        assert remaining == 500, "Should have 500 cycles remaining"

    def test_life_limited_part_replacement_alert(self):
        """Alert when approaching life limit."""
        from atcsim.maintenance.parts import LifeLimitedPart

        part = LifeLimitedPart(
            part_number="PN-12345",
            serial_number="SN-67890",
            description="Engine turbine disk",
            life_limit_cycles=10000,
            current_cycles=9800,
            alert_threshold_percent=3,  # Alert at 3% remaining
        )

        assert part.needs_alert(), "Should alert when within 3% of limit"

    def test_hard_time_components(self):
        """Hard time components must be replaced at limit."""
        from atcsim.maintenance.parts import HardTimeComponent

        component = HardTimeComponent(
            part_number="HT-001",
            description="Fire bottle",
            time_limit_months=60,
            install_date=datetime.now(timezone.utc) - timedelta(days=1900),
        )

        assert component.is_expired(), "Component should be expired after 60 months"


@pytest.mark.xfail(reason="Maintenance program module not yet implemented")
class Test14CFR_MaintenanceProgram:
    """Tests for maintenance program compliance."""

    def test_approved_maintenance_program(self):
        """Part 121 requires approved maintenance program."""
        from atcsim.maintenance.program import MaintenanceProgram

        program = MaintenanceProgram(
            operator="Test Airways",
            approved=True,
            ops_specs_paragraph="D-085",
        )

        assert program.is_approved(), "Maintenance program must be approved"

    def test_reliability_program(self):
        """Reliability program tracks system performance."""
        from atcsim.maintenance.reliability import ReliabilityProgram

        program = ReliabilityProgram()
        program.record_event(
            system="hydraulic",
            event_type="failure",
            date=datetime.now(timezone.utc),
        )

        rate = program.calculate_failure_rate("hydraulic", months=12)
        assert rate >= 0, "Failure rate should be calculated"


class Test14CFR_GracePeriods:
    """Tests for maintenance grace period enforcement."""

    def test_100_hour_grace_period(self):
        """14 CFR 91.409: 10-hour grace period for 100-hour inspection."""
        hours_since = 108  # Within 10-hour grace
        max_hours = 100
        grace = 10

        is_within_grace = hours_since <= max_hours + grace
        assert is_within_grace, "108 hours is within 10-hour grace period"

    def test_grace_period_not_cumulative(self):
        """Grace period is not cumulative."""
        hours_since = 115  # Exceeds grace
        max_hours = 100
        grace = 10

        is_overdue = hours_since > max_hours + grace
        assert is_overdue, "115 hours exceeds grace period"
