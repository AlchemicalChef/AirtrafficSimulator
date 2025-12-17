"""
Tests for NOTAM pipeline module.

Tests the NOTAM parser, cache, service, and briefing classes.
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

from atcsim.data.pipelines.notams import (
    NOTAMType,
    NOTAMCategory,
    NOTAMScope,
    NOTAMPurpose,
    RunwayCondition,
    NOTAMLocation,
    RunwayStatus,
    NOTAM,
    NOTAMParser,
    NOTAMCache,
    NOTAMService,
    NOTAMBriefing,
)


class TestNOTAMEnums:
    """Tests for NOTAM enum classes."""

    def test_notam_type_values(self):
        """Test NOTAMType enum values."""
        assert NOTAMType.NEW.value == "N"
        assert NOTAMType.REPLACE.value == "R"
        assert NOTAMType.CANCEL.value == "C"
        assert NOTAMType.FDC.value == "FDC"
        assert NOTAMType.GPS.value == "GPS"

    def test_notam_category_exists(self):
        """Test NOTAMCategory enum members."""
        assert NOTAMCategory.AERODROME is not None
        assert NOTAMCategory.RUNWAY is not None
        assert NOTAMCategory.TAXIWAY is not None
        assert NOTAMCategory.NAV is not None
        assert NOTAMCategory.COMM is not None
        assert NOTAMCategory.TFR is not None
        assert NOTAMCategory.SID is not None
        assert NOTAMCategory.STAR is not None
        assert NOTAMCategory.IAP is not None

    def test_notam_scope_values(self):
        """Test NOTAMScope enum values."""
        assert NOTAMScope.AIRPORT.value == "A"
        assert NOTAMScope.ENROUTE.value == "E"
        assert NOTAMScope.NAV_WARNING.value == "W"

    def test_notam_purpose_values(self):
        """Test NOTAMPurpose enum values."""
        assert NOTAMPurpose.IFR.value == "I"
        assert NOTAMPurpose.VFR.value == "V"
        assert NOTAMPurpose.IFR_VFR.value == "B"

    def test_runway_condition_values(self):
        """Test RunwayCondition enum values."""
        assert RunwayCondition.DRY.value == 1
        assert RunwayCondition.WET.value == 3
        assert RunwayCondition.ICE.value == 7
        assert RunwayCondition.COMPACTED_SNOW.value == 8


class TestNOTAMLocation:
    """Tests for NOTAMLocation dataclass."""

    def test_location_creation(self):
        """Test location creation."""
        loc = NOTAMLocation(
            facility_id="KJFK",
            latitude=40.6413,
            longitude=-73.7781,
            radius_nm=5.0,
        )

        assert loc.facility_id == "KJFK"
        assert loc.latitude == 40.6413
        assert loc.longitude == -73.7781
        assert loc.radius_nm == 5.0

    def test_location_defaults(self):
        """Test location default values."""
        loc = NOTAMLocation()

        assert loc.facility_id == ""
        assert loc.latitude is None
        assert loc.longitude is None
        assert loc.radius_nm is None
        assert loc.lower_altitude_ft is None
        assert loc.upper_altitude_ft is None

    def test_location_with_altitudes(self):
        """Test location with altitude limits."""
        loc = NOTAMLocation(
            facility_id="KJFK",
            lower_altitude_ft=0,
            upper_altitude_ft=10000,
        )

        assert loc.lower_altitude_ft == 0
        assert loc.upper_altitude_ft == 10000


class TestRunwayStatus:
    """Tests for RunwayStatus dataclass."""

    def test_runway_status_creation(self):
        """Test runway status creation."""
        status = RunwayStatus(
            runway_id="04L/22R",
            is_closed=True,
            condition=RunwayCondition.ICE,
            braking_action="POOR",
        )

        assert status.runway_id == "04L/22R"
        assert status.is_closed is True
        assert status.condition == RunwayCondition.ICE
        assert status.braking_action == "POOR"

    def test_runway_status_defaults(self):
        """Test runway status default values."""
        status = RunwayStatus()

        assert status.runway_id == ""
        assert status.is_closed is False
        assert status.condition is None
        assert status.braking_action is None

    def test_runway_status_contamination(self):
        """Test runway status with contamination."""
        status = RunwayStatus(
            runway_id="13L",
            condition=RunwayCondition.WET_SNOW,
            contamination_coverage=75,
            contamination_depth_inches=0.5,
        )

        assert status.contamination_coverage == 75
        assert status.contamination_depth_inches == 0.5


class TestNOTAM:
    """Tests for NOTAM dataclass."""

    @pytest.fixture
    def active_notam(self):
        """Create an active NOTAM."""
        now = datetime.now(timezone.utc)
        return NOTAM(
            notam_id="A0001/24",
            notam_type=NOTAMType.NEW,
            category=NOTAMCategory.RUNWAY,
            location=NOTAMLocation(facility_id="KJFK"),
            text="RWY 04L/22R CLSD",
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )

    @pytest.fixture
    def expired_notam(self):
        """Create an expired NOTAM."""
        now = datetime.now(timezone.utc)
        return NOTAM(
            notam_id="A0002/24",
            text="OLD NOTAM",
            effective_start=now - timedelta(days=2),
            effective_end=now - timedelta(days=1),
        )

    @pytest.fixture
    def future_notam(self):
        """Create a future NOTAM."""
        now = datetime.now(timezone.utc)
        return NOTAM(
            notam_id="A0003/24",
            text="FUTURE NOTAM",
            effective_start=now + timedelta(days=1),
            effective_end=now + timedelta(days=2),
        )

    def test_notam_creation(self, active_notam):
        """Test NOTAM creation."""
        assert active_notam.notam_id == "A0001/24"
        assert active_notam.notam_type == NOTAMType.NEW
        assert active_notam.category == NOTAMCategory.RUNWAY

    def test_is_active_true(self, active_notam):
        """Test is_active for current NOTAM."""
        assert active_notam.is_active is True

    def test_is_active_expired(self, expired_notam):
        """Test is_active for expired NOTAM."""
        assert expired_notam.is_active is False

    def test_is_active_future(self, future_notam):
        """Test is_active for future NOTAM."""
        assert future_notam.is_active is False

    def test_is_runway_closure_from_status(self):
        """Test runway closure detection from status."""
        notam = NOTAM(
            text="RWY 04L CLSD",
            runway_status=RunwayStatus(runway_id="04L", is_closed=True),
        )
        assert notam.is_runway_closure is True

    def test_is_runway_closure_from_text(self):
        """Test runway closure detection from text."""
        notam = NOTAM(text="!KJFK RWY 13L/31R CLSD FOR MAINT")
        assert notam.is_runway_closure is True

    def test_is_runway_closure_not_closed(self):
        """Test non-closure runway NOTAM."""
        notam = NOTAM(text="!KJFK RWY 04L/22R ALS U/S")
        assert notam.is_runway_closure is False

    def test_is_airport_closure_true(self):
        """Test airport closure detection."""
        notam1 = NOTAM(text="!KTEB AD CLSD FOR SNOW REMOVAL")
        assert notam1.is_airport_closure is True

        notam2 = NOTAM(text="!KTEB AIRPORT CLOSED")
        assert notam2.is_airport_closure is True

    def test_is_airport_closure_false(self):
        """Test non-airport closure."""
        notam = NOTAM(text="!KJFK RWY 04L CLSD")
        assert notam.is_airport_closure is False

    def test_affects_ifr(self):
        """Test IFR flight affected."""
        ifr_notam = NOTAM(purpose=NOTAMPurpose.IFR)
        assert ifr_notam.affects_ifr() is True
        assert ifr_notam.affects_vfr() is False

    def test_affects_vfr(self):
        """Test VFR flight affected."""
        vfr_notam = NOTAM(purpose=NOTAMPurpose.VFR)
        assert vfr_notam.affects_vfr() is True
        assert vfr_notam.affects_ifr() is False

    def test_affects_both(self):
        """Test both IFR and VFR affected."""
        both_notam = NOTAM(purpose=NOTAMPurpose.IFR_VFR)
        assert both_notam.affects_ifr() is True
        assert both_notam.affects_vfr() is True

    def test_tfr_notam(self):
        """Test TFR NOTAM properties."""
        notam = NOTAM(
            is_tfr=True,
            tfr_type="VIP",
            text="TFR DUE TO VIP MOVEMENT",
        )
        assert notam.is_tfr is True
        assert notam.tfr_type == "VIP"


class TestNOTAMParser:
    """Tests for NOTAMParser class."""

    def test_parse_basic_notam(self):
        """Test parsing a basic NOTAM."""
        raw = "!KJFK A0001/24 NOTAMN RWY 04L/22R CLSD"
        notam = NOTAMParser.parse(raw)

        assert notam.notam_id == "A0001/24"
        assert notam.notam_type == NOTAMType.NEW

    def test_parse_notamr(self):
        """Test parsing a replacement NOTAM."""
        raw = "NOTAMR A0002/24"
        notam = NOTAMParser.parse(raw)

        assert notam.notam_type == NOTAMType.REPLACE

    def test_parse_notamc(self):
        """Test parsing a cancellation NOTAM."""
        raw = "NOTAMC A0003/24"
        notam = NOTAMParser.parse(raw)

        assert notam.notam_type == NOTAMType.CANCEL

    def test_parse_runway_category(self):
        """Test NOTAM is categorized as runway."""
        raw = "!KJFK RWY 04L ALS U/S"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.RUNWAY

    def test_parse_taxiway_category(self):
        """Test NOTAM is categorized as taxiway."""
        raw = "!KJFK TWY A CLSD"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.TAXIWAY

    def test_parse_nav_category(self):
        """Test NOTAM is categorized as navigation."""
        raw = "!KJFK JFK VOR OTS FOR MAINT"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.NAV

    def test_parse_comm_category(self):
        """Test NOTAM is categorized as communications."""
        raw = "!KJFK TWR FREQ 118.3 U/S"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.COMM

    def test_parse_lighting_category(self):
        """Test NOTAM is categorized as lighting."""
        # Note: Parser checks RWY before PAPI, so use a NOTAM without RWY
        raw = "!KJFK PAPI 04L U/S"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.LIGHTING

    def test_parse_tfr(self):
        """Test TFR detection."""
        raw = "!FDC 4/1234 TFR AIRSPACE POTOMAC RIVER"
        notam = NOTAMParser.parse(raw)

        assert notam.is_tfr is True
        assert notam.category == NOTAMCategory.TFR

    def test_parse_runway_status_closed(self):
        """Test runway status parsing for closure."""
        raw = "!KJFK RWY 04L CLSD FOR MAINT"
        notam = NOTAMParser.parse(raw)

        assert notam.runway_status is not None
        assert notam.runway_status.is_closed is True
        assert "04L" in notam.runway_status.runway_id

    def test_parse_runway_status_braking_action(self):
        """Test runway braking action parsing."""
        raw = "!KJFK RWY 04L BRAKING ACTION POOR"
        notam = NOTAMParser.parse(raw)

        assert notam.runway_status is not None
        assert notam.runway_status.braking_action == "POOR"

    def test_parse_runway_status_braking_good(self):
        """Test runway braking action good."""
        raw = "!KJFK RWY 13L BRAKING ACTION GOOD"
        notam = NOTAMParser.parse(raw)

        assert notam.runway_status is not None
        assert notam.runway_status.braking_action == "GOOD"

    def test_parse_runway_status_braking_fair(self):
        """Test runway braking action fair."""
        raw = "!KLGA RWY 22 BRAKING ACTION FAIR"
        notam = NOTAMParser.parse(raw)

        assert notam.runway_status is not None
        assert notam.runway_status.braking_action == "FAIR"

    def test_parse_runway_status_braking_nil(self):
        """Test runway braking action nil."""
        raw = "!KEWR RWY 04R BRAKING ACTION NIL"
        notam = NOTAMParser.parse(raw)

        assert notam.runway_status is not None
        assert notam.runway_status.braking_action == "NIL"

    def test_decode_abbreviations(self):
        """Test NOTAM abbreviation decoding."""
        raw = "!KJFK AD CLSD H24"
        notam = NOTAMParser.parse(raw)

        assert "aerodrome" in notam.decoded_text.lower()
        assert "closed" in notam.decoded_text.lower()
        assert "24 hours" in notam.decoded_text.lower()

    def test_parse_location_facility(self):
        """Test location facility extraction."""
        raw = "!KJFK RWY 04L U/S"
        notam = NOTAMParser.parse(raw)

        assert notam.location.facility_id == "KJFK"

    def test_parse_sid_category(self):
        """Test SID NOTAM categorization."""
        raw = "!FDC KENNEDY SID AMEND"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.SID

    def test_parse_star_category(self):
        """Test STAR NOTAM categorization."""
        raw = "!FDC KENNEDY STAR ARRIVAL CHANGE"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.STAR

    def test_parse_approach_category(self):
        """Test approach NOTAM categorization."""
        # Use IAP directly as it's a unique keyword for instrument approach procedures
        raw = "!FDC KJFK IAP CHANGED"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.IAP

    def test_parse_obstacle_category(self):
        """Test obstacle NOTAM categorization."""
        raw = "!KJFK OBST CRANE ERECTED 100FT AGL"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.OBSTACLE

    def test_parse_fuel_category(self):
        """Test fuel NOTAM categorization."""
        raw = "!KTEB FUEL JET A NOT AVBL"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.FUEL

    def test_parse_empty_string(self):
        """Test parsing empty string."""
        notam = NOTAMParser.parse("")
        assert notam.text == ""
        assert notam.category == NOTAMCategory.OTHER


class TestNOTAMCache:
    """Tests for NOTAMCache class."""

    @pytest.fixture
    def cache(self):
        """Create NOTAM cache."""
        return NOTAMCache()

    @pytest.fixture
    def sample_notams(self):
        """Create sample NOTAMs."""
        now = datetime.now(timezone.utc)
        return [
            NOTAM(
                notam_id="A0001/24",
                text="RWY 04L CLSD",
                effective_start=now - timedelta(hours=1),
                effective_end=now + timedelta(hours=24),
            ),
            NOTAM(
                notam_id="A0002/24",
                text="VOR U/S",
                effective_start=now - timedelta(hours=2),
                effective_end=now + timedelta(hours=12),
            ),
        ]

    def test_cache_creation(self, cache):
        """Test cache creation."""
        assert cache.ttl_sec == 1800
        assert len(cache.notams) == 0

    def test_set_and_get_notams(self, cache, sample_notams):
        """Test setting and getting NOTAMs."""
        cache.set_notams("KJFK", sample_notams)
        result = cache.get_notams("KJFK")

        assert len(result) == 2

    def test_get_notams_case_insensitive(self, cache, sample_notams):
        """Test NOTAMs retrieval is case insensitive."""
        cache.set_notams("KJFK", sample_notams)
        result = cache.get_notams("kjfk")

        assert len(result) == 2

    def test_get_notams_not_found(self, cache):
        """Test getting NOTAMs for unknown facility."""
        result = cache.get_notams("KXYZ")
        assert len(result) == 0

    def test_get_notams_filters_inactive(self, cache):
        """Test inactive NOTAMs are filtered."""
        now = datetime.now(timezone.utc)
        notams = [
            NOTAM(
                notam_id="A0001/24",
                text="ACTIVE",
                effective_start=now - timedelta(hours=1),
                effective_end=now + timedelta(hours=24),
            ),
            NOTAM(
                notam_id="A0002/24",
                text="EXPIRED",
                effective_start=now - timedelta(days=2),
                effective_end=now - timedelta(days=1),
            ),
        ]
        cache.set_notams("KJFK", notams)
        result = cache.get_notams("KJFK")

        assert len(result) == 1
        assert result[0].text == "ACTIVE"

    def test_get_notams_expired_cache(self, cache, sample_notams):
        """Test expired cache returns empty."""
        cache.set_notams("KJFK", sample_notams)

        # Make cache expired
        for notam in cache.notams["KJFK"]:
            notam.fetched_at = datetime.now(timezone.utc) - timedelta(seconds=2000)

        result = cache.get_notams("KJFK")
        assert len(result) == 0

    def test_clear_cache(self, cache, sample_notams):
        """Test clearing cache."""
        cache.set_notams("KJFK", sample_notams)
        cache.set_notams("KLGA", sample_notams)

        cache.clear()

        assert len(cache.notams) == 0


class TestNOTAMService:
    """Tests for NOTAMService class."""

    @pytest.fixture
    def service(self):
        """Create NOTAM service."""
        return NOTAMService()

    def test_service_creation(self, service):
        """Test service creation."""
        assert service.cache is not None
        assert service.poll_interval_sec == 1800
        assert len(service.facilities) == 0

    def test_add_facility(self, service):
        """Test adding facility."""
        service.add_facility("KJFK")
        assert "KJFK" in service.facilities

    def test_add_facility_uppercase(self, service):
        """Test facility is uppercased."""
        service.add_facility("kjfk")
        assert "KJFK" in service.facilities

    def test_add_facility_no_duplicates(self, service):
        """Test no duplicate facilities."""
        service.add_facility("KJFK")
        service.add_facility("KJFK")
        assert len(service.facilities) == 1

    def test_remove_facility(self, service):
        """Test removing facility."""
        service.add_facility("KJFK")
        service.add_facility("KLGA")
        service.remove_facility("KJFK")

        assert "KJFK" not in service.facilities
        assert "KLGA" in service.facilities

    def test_remove_facility_not_found(self, service):
        """Test removing non-existent facility."""
        service.add_facility("KJFK")
        service.remove_facility("KXYZ")  # Should not raise
        assert "KJFK" in service.facilities

    @pytest.mark.asyncio
    async def test_get_notams(self, service):
        """Test getting NOTAMs."""
        notams = await service.get_notams("KJFK")

        # Service returns sample NOTAMs
        assert len(notams) >= 1
        await service.close()

    @pytest.mark.asyncio
    async def test_get_notams_uses_cache(self, service):
        """Test get_notams uses cache."""
        # First call populates cache
        notams1 = await service.get_notams("KJFK")

        # Second call should use cache
        notams2 = await service.get_notams("KJFK", use_cache=True)

        assert len(notams1) == len(notams2)
        await service.close()

    @pytest.mark.asyncio
    async def test_get_route_notams(self, service):
        """Test getting NOTAMs for a route."""
        notams = await service.get_route_notams("KJFK", "KLAX")

        assert "KJFK" in notams
        assert "KLAX" in notams
        await service.close()

    @pytest.mark.asyncio
    async def test_get_route_notams_with_fixes(self, service):
        """Test getting route NOTAMs with fixes."""
        notams = await service.get_route_notams(
            "KJFK",
            "KLAX",
            route_fixes=["KORD", "KDEN"],
        )

        assert "KJFK" in notams
        assert "KLAX" in notams
        assert "KORD" in notams
        assert "KDEN" in notams
        await service.close()

    def test_get_runway_closures(self, service):
        """Test getting runway closures."""
        # Populate cache with closure NOTAM
        now = datetime.now(timezone.utc)
        notam = NOTAM(
            text="RWY 04L CLSD",
            runway_status=RunwayStatus(runway_id="04L", is_closed=True),
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )
        service.cache.set_notams("KJFK", [notam])

        closures = service.get_runway_closures("KJFK")
        assert len(closures) == 1

    def test_get_tfrs(self, service):
        """Test getting TFRs."""
        now = datetime.now(timezone.utc)
        tfr = NOTAM(
            is_tfr=True,
            text="TFR VIP",
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )
        regular = NOTAM(
            text="RWY U/S",
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )
        service.cache.set_notams("KJFK", [tfr, regular])

        tfrs = service.get_tfrs()
        assert len(tfrs) == 1
        assert tfrs[0].is_tfr is True

    def test_is_airport_open_true(self, service):
        """Test airport open when no closure NOTAM."""
        now = datetime.now(timezone.utc)
        notam = NOTAM(
            text="RWY U/S",
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )
        service.cache.set_notams("KJFK", [notam])

        assert service.is_airport_open("KJFK") is True

    def test_is_airport_open_false(self, service):
        """Test airport closed when closure NOTAM exists."""
        now = datetime.now(timezone.utc)
        notam = NOTAM(
            text="AD CLSD FOR SNOW REMOVAL",
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )
        service.cache.set_notams("KJFK", [notam])

        assert service.is_airport_open("KJFK") is False

    def test_get_closed_runways(self, service):
        """Test getting closed runway IDs."""
        now = datetime.now(timezone.utc)
        notam = NOTAM(
            text="RWY 04L CLSD",
            runway_status=RunwayStatus(runway_id="04L", is_closed=True),
            effective_start=now - timedelta(hours=1),
            effective_end=now + timedelta(hours=24),
        )
        service.cache.set_notams("KJFK", [notam])

        closed = service.get_closed_runways("KJFK")
        assert "04L" in closed

    @pytest.mark.asyncio
    async def test_start_stop_polling(self, service):
        """Test starting and stopping polling."""
        service.add_facility("KJFK")

        await service.start_polling()
        assert service._polling is True
        assert service._poll_task is not None

        await service.stop_polling()
        assert service._polling is False
        await service.close()

    @pytest.mark.asyncio
    async def test_close(self, service):
        """Test service close."""
        await service.close()
        # Should not raise


class TestNOTAMBriefing:
    """Tests for NOTAMBriefing class."""

    @pytest.fixture
    def briefing(self):
        """Create a sample briefing."""
        now = datetime.now(timezone.utc)
        return NOTAMBriefing(
            departure="KJFK",
            arrival="KLAX",
            departure_notams=[
                NOTAM(
                    notam_id="A0001/24",
                    text="RWY 04L CLSD",
                    decoded_text="Runway 04L closed",
                ),
            ],
            arrival_notams=[
                NOTAM(
                    notam_id="A0010/24",
                    text="ILS RWY 25L NA",
                    decoded_text="ILS runway 25L not available",
                ),
            ],
            departure_runway_closures=["04L"],
        )

    def test_briefing_creation(self, briefing):
        """Test briefing creation."""
        assert briefing.departure == "KJFK"
        assert briefing.arrival == "KLAX"
        assert len(briefing.departure_notams) == 1
        assert len(briefing.arrival_notams) == 1

    def test_briefing_defaults(self):
        """Test briefing default values."""
        briefing = NOTAMBriefing(departure="KJFK", arrival="KLAX")

        assert len(briefing.departure_notams) == 0
        assert len(briefing.arrival_notams) == 0
        assert len(briefing.enroute_notams) == 0
        assert len(briefing.tfrs) == 0
        assert briefing.has_significant_notams is False

    def test_generate_text_basic(self, briefing):
        """Test text generation."""
        text = briefing.generate_text()

        assert "NOTAM BRIEFING" in text
        assert "KJFK" in text
        assert "KLAX" in text
        assert "DEPARTURE" in text
        assert "ARRIVAL" in text

    def test_generate_text_with_closures(self, briefing):
        """Test text generation includes closures."""
        text = briefing.generate_text()

        assert "CLOSED RUNWAYS" in text
        assert "04L" in text

    def test_generate_text_with_tfrs(self):
        """Test text generation with TFRs."""
        briefing = NOTAMBriefing(
            departure="KJFK",
            arrival="KLAX",
            tfrs=[
                NOTAM(
                    is_tfr=True,
                    text="TFR VIP MOVEMENT AREA CLOSED",
                ),
            ],
        )
        text = briefing.generate_text()

        assert "TEMPORARY FLIGHT RESTRICTIONS" in text
        assert "TFR" in text

    def test_generate_text_no_notams(self):
        """Test text generation with no NOTAMs."""
        briefing = NOTAMBriefing(departure="KJFK", arrival="KLAX")
        text = briefing.generate_text()

        assert "No significant NOTAMs" in text

    def test_generate_text_with_enroute(self):
        """Test text generation with enroute NOTAMs."""
        briefing = NOTAMBriefing(
            departure="KJFK",
            arrival="KLAX",
            enroute_notams=[
                NOTAM(
                    text="AIRSPACE RESTRICTED",
                    decoded_text="Airspace restricted above FL350",
                ),
            ],
        )
        text = briefing.generate_text()

        assert "ENROUTE" in text


class TestNOTAMParserEdgeCases:
    """Edge case tests for NOTAM parser."""

    def test_parse_apron_category(self):
        """Test apron/ramp NOTAM categorization."""
        raw = "!KJFK APRON AREA A CLSD"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.APRON

    def test_parse_ramp_category(self):
        """Test ramp NOTAM categorization."""
        raw = "!KLGA RAMP 1 CLSD FOR CONSTRUCTION"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.APRON

    def test_parse_aerodrome_category(self):
        """Test aerodrome NOTAM categorization."""
        raw = "!KTEB AERODROME BIRDS IN VICINITY"
        notam = NOTAMParser.parse(raw)

        assert notam.category == NOTAMCategory.AERODROME

    def test_parse_ils_as_nav(self):
        """Test ILS categorized as NAV."""
        # Note: Parser checks RWY first, so use without RWY
        raw = "!KJFK ILS LOC 04L U/S"
        notam = NOTAMParser.parse(raw)

        # ILS could be NAV or IAP - depends on context
        assert notam.category in (NOTAMCategory.NAV, NOTAMCategory.IAP)

    def test_decode_multiple_abbreviations(self):
        """Test decoding multiple abbreviations."""
        raw = "!KJFK RWY 04L CLSD BTN 0800-1700 EXC SAT SUN"
        notam = NOTAMParser.parse(raw)

        decoded = notam.decoded_text.lower()
        assert "runway" in decoded
        assert "closed" in decoded
        assert "between" in decoded
        assert "except" in decoded

    def test_parse_non_runway_not_runway_status(self):
        """Test non-runway NOTAM has no runway status."""
        raw = "!KJFK VOR OTS"
        notam = NOTAMParser.parse(raw)

        assert notam.runway_status is None


class TestNOTAMServiceIntegration:
    """Integration tests for NOTAM service."""

    @pytest.mark.asyncio
    async def test_full_workflow(self):
        """Test complete NOTAM workflow."""
        service = NOTAMService()

        # Add facilities
        service.add_facility("KJFK")
        service.add_facility("KLGA")

        # Get NOTAMs
        jfk_notams = await service.get_notams("KJFK")
        assert len(jfk_notams) >= 1

        lga_notams = await service.get_notams("KLGA")
        assert len(lga_notams) >= 1

        # Get route NOTAMs
        route_notams = await service.get_route_notams("KJFK", "KLGA")
        assert "KJFK" in route_notams
        assert "KLGA" in route_notams

        await service.close()

    @pytest.mark.asyncio
    async def test_briefing_workflow(self):
        """Test NOTAM briefing generation."""
        service = NOTAMService()

        # Get NOTAMs for route
        jfk_notams = await service.get_notams("KJFK")
        lax_notams = await service.get_notams("KLAX")

        # Create briefing
        briefing = NOTAMBriefing(
            departure="KJFK",
            arrival="KLAX",
            departure_notams=jfk_notams,
            arrival_notams=lax_notams,
        )

        # Generate text
        text = briefing.generate_text()
        assert "KJFK" in text
        assert "KLAX" in text

        await service.close()
